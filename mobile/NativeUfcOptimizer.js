import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator, Linking, Modal, Pressable, ScrollView, Share, Switch, StyleSheet, Text, TextInput, View,
} from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { File } from 'expo-file-system';
import { requestJson } from './apiClient.cjs';
import {
  UFC_DK_SALARY_CAP, lineupsToCsv, optimizeUfcLineups, parseDraftKingsMmaCsv, selectNextDraftKingsSlate,
} from './ufcOptimizer.cjs';
import { themedSheet, useTint } from './themed';

// Native UFC lineup optimizer. Mirrors components/Leagues/UfcOptimizerTab.tsx,
// UfcFighterOverlay.tsx and UfcSlateRail.tsx. The optimizer itself is ufcOptimizer.cjs.
const LINEUP_COUNTS = [1, 2, 3, 5, 10, 20, 50, 100, 150];
const MIN_UNIQUE = [1, 2, 3, 4];
const MAX_EXPOSURE = [25, 50, 75, 100];
const SORTS = [['game_time', 'Card order'], ['salary', 'Salary'], ['value', 'Value / $1K'], ['projection', 'Target']];

const money = value => '$' + value.toLocaleString('en-US');
const score = value => (value === null || value === undefined ? '—' : value.toFixed(2));
const valueOf = fighter => (fighter.target === null ? null : fighter.target / (fighter.salary / 1000));
const shown = value => (value === null || value === undefined || value === '' ? '—' : String(value));
const lastName = name => name.trim().split(/\s+/).slice(-1)[0] || name;
const fightTime = value => {
  if (!value) return 'Time unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Time unavailable' : date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
};
const timeRank = value => {
  const time = value ? new Date(value).getTime() : NaN;
  return Number.isNaN(time) || !value ? Number.MAX_SAFE_INTEGER : time;
};

// Two-fighter games, in kickoff order (same as buildUfcSlateFights on web).
function buildFights(fighters) {
  const groups = new Map();
  fighters.forEach(fighter => groups.set(fighter.gameInfo, [...(groups.get(fighter.gameInfo) || []), fighter]));
  return [...groups.entries()]
    .filter(([, pair]) => pair.length === 2)
    .map(([key, pair], order) => ({ key, fighters: pair, startTime: pair[0].startTime || pair[1].startTime || null, order }))
    .sort((a, b) => timeRank(a.startTime) - timeRank(b.startTime) || a.order - b.order);
}

// What the publisher left out of this pool (port of describePoolExclusions).
function describePoolExclusions(payload) {
  if (!payload) return null;
  const parts = [];
  const fight = count => (count === 1 ? '1 bout' : `${count} bouts`);
  const fighter = count => (count === 1 ? '1 fighter' : `${count} fighters`);
  if (payload.excluded_cancelled_fights) parts.push(`${fight(payload.excluded_cancelled_fights)} cancelled`);
  if (payload.excluded_unpriced_fights) parts.push(`${fight(payload.excluded_unpriced_fights)} not priced on both sides`);
  if (payload.excluded_unmatched_fighters) parts.push(`${fighter(payload.excluded_unmatched_fighters)} priced with no bout`);
  if (payload.excluded_unavailable_fighters) parts.push(`${fighter(payload.excluded_unavailable_fighters)} out`);
  return parts.length ? `Excluded by the publisher: ${parts.join(', ')}.` : null;
}

const copySlate = slate => ({ ...slate, fighters: slate.fighters.map(fighter => ({ ...fighter })) });
const withoutId = (set, id) => { const next = new Set(set); next.delete(id); return next; };
const withId = (set, id) => { const next = new Set(set); next.add(id); return next; };

export default function NativeUfcOptimizer() {
  const styles = useStyles();
  const tint = useTint();
  const [slate, setSlate] = useState(null);
  const [sourceName, setSourceName] = useState('');
  const [poolLoading, setPoolLoading] = useState(true);
  const [poolError, setPoolError] = useState(null);
  const [poolExclusions, setPoolExclusions] = useState(null);
  const [importError, setImportError] = useState(null);
  const [csvText, setCsvText] = useState('');
  const [showPaste, setShowPaste] = useState(false);
  const [lockedIds, setLockedIds] = useState(new Set());
  const [excludedIds, setExcludedIds] = useState(new Set());
  const [lineupCount, setLineupCount] = useState(2);
  const [minUnique, setMinUnique] = useState(1);
  const [maxExposure, setMaxExposure] = useState(100);
  const [search, setSearch] = useState('');
  const [selectedFight, setSelectedFight] = useState(null);
  const [sortMode, setSortMode] = useState('game_time');
  const [overlayId, setOverlayId] = useState(null);
  const [targetText, setTargetText] = useState({});
  const [lineups, setLineups] = useState([]);
  const [buildMessage, setBuildMessage] = useState(null);
  const [revision, setRevision] = useState(0);
  const manualImport = useRef(false);

  // The published pool for the next lock time. A CSV the user imported wins over a late response.
  useEffect(() => {
    const controller = new AbortController();
    setPoolLoading(true);
    requestJson('/ufc/draftkings-pool', { signal: controller.signal }).then(data => {
      if (manualImport.current || controller.signal.aborted) return;
      const selected = data?.slate ? selectNextDraftKingsSlate([data.slate]) : null;
      setSlate(selected ? copySlate(selected) : null);
      setSourceName(selected?.sourceName || '');
      setPoolExclusions(selected ? describePoolExclusions(data) : null);
      setPoolError(null);
    }).catch(() => {
      if (controller.signal.aborted) return;
      setPoolExclusions(null);
      setPoolError('Current DraftKings pool availability could not be verified.');
    }).finally(() => {
      if (!controller.signal.aborted) setPoolLoading(false);
    });
    return () => controller.abort();
  }, [revision]);

  const clearBuild = () => {
    setLineups([]);
    setBuildMessage(null);
  };

  const loadCsv = (contents, name) => {
    try {
      const parsed = parseDraftKingsMmaCsv(contents);
      manualImport.current = true;
      parsed.sourceName = name;
      setSlate(parsed);
      setSourceName(name);
      setPoolLoading(false);
      setPoolError(null);
      setPoolExclusions(null);
      setLockedIds(new Set());
      setExcludedIds(new Set());
      setTargetText({});
      setSelectedFight(null);
      setSortMode('game_time');
      setOverlayId(null);
      clearBuild();
      setImportError(null);
      setShowPaste(false);
    } catch (error) {
      setImportError(error.message || 'Unable to read that DraftKings CSV.');
    }
  };

  const importFile = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: ['text/csv', 'text/comma-separated-values', 'text/plain'],
        copyToCacheDirectory: true,
      });
      if (result.canceled || !result.assets?.[0]) return;
      const asset = result.assets[0];
      const text = await new File(asset.uri).text();
      loadCsv(text, asset.name || 'DraftKings CSV');
    } catch {
      setImportError('That file could not be read. Try pasting the CSV instead.');
    }
  };

  const updateTarget = (fighterId, rawValue) => {
    const trimmed = rawValue.trim();
    const parsed = trimmed === '' ? null : Number(trimmed);
    const target = parsed !== null && Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
    setTargetText(current => ({ ...current, [fighterId]: rawValue }));
    setSlate(current => current && {
      ...current,
      fighters: current.fighters.map(fighter => (fighter.id === fighterId ? { ...fighter, target } : fighter)),
    });
    clearBuild();
  };

  const setLocked = (id, enabled) => {
    setLockedIds(current => (enabled ? withId(current, id) : withoutId(current, id)));
    if (enabled) setExcludedIds(current => withoutId(current, id));
    clearBuild();
  };

  const setExcluded = (id, enabled) => {
    setExcludedIds(current => (enabled ? withId(current, id) : withoutId(current, id)));
    if (enabled) setLockedIds(current => withoutId(current, id));
    clearBuild();
  };

  const fighters = slate?.fighters || [];
  const names = useMemo(() => new Map(fighters.map(fighter => [fighter.id, fighter.name])), [slate]);
  const fights = useMemo(() => buildFights(fighters), [slate]);

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const order = new Map();
    fights.forEach((fight, fightIndex) => fight.fighters.forEach((fighter, fighterIndex) => order.set(fighter.id, fightIndex * 2 + fighterIndex)));
    return fighters
      .filter(fighter => !selectedFight || fighter.gameInfo === selectedFight)
      .filter(fighter => !needle || fighter.name.toLowerCase().includes(needle))
      .sort((a, b) => {
        const aTarget = a.target ?? -Infinity;
        const bTarget = b.target ?? -Infinity;
        if (sortMode === 'game_time') return (order.get(a.id) ?? Infinity) - (order.get(b.id) ?? Infinity);
        if (sortMode === 'salary') return b.salary - a.salary || bTarget - aTarget;
        if (sortMode === 'value') return (valueOf(b) ?? -Infinity) - (valueOf(a) ?? -Infinity) || bTarget - aTarget;
        return bTarget - aTarget || b.salary - a.salary || a.name.localeCompare(b.name);
      });
  }, [slate, search, selectedFight, sortMode, fights]);

  const overlay = fighters.find(fighter => fighter.id === overlayId) || null;
  const opponent = overlay?.opponentId ? fighters.find(fighter => fighter.id === overlay.opponentId) || null : null;

  const build = () => {
    if (!slate) return;
    if (slate.unresolvedMatchups > 0) {
      setLineups([]);
      setBuildMessage(`${slate.unresolvedMatchups} fighters do not resolve to a two-fighter matchup. Re-export the DraftKings MMA slate before building.`);
      return;
    }
    const result = optimizeUfcLineups(slate.fighters, {
      count: lineupCount,
      lockedIds: [...lockedIds],
      excludedIds: [...excludedIds],
      minUnique,
      maxExposurePercent: maxExposure,
    });
    setLineups(result.lineups);
    setBuildMessage(result.error);
  };

  const exportLineups = () => {
    if (!lineups.length) return;
    Share.share({ title: 'ufc-draftkings-lineups.csv', message: lineupsToCsv(lineups) }).catch(() => {});
  };

  const sourceNote = slate && (slate.source === 'rotowire_snapshot'
    ? 'Salary, projection, odds, record, and measurements are the August 25 RotoWire snapshot.'
    : slate.source === 'rotowire_live'
      ? 'Salary, projection, odds, record, and measurements are from the current RotoWire DraftKings pool.'
      : 'Salary and DK FPPG came from the imported DraftKings CSV; other details may be unavailable.');

  return (
    <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
      <View style={styles.card}>
        <Text style={styles.title}>UFC Lineup Optimizer</Text>
        <Text style={styles.message}>
          {slate
            ? `Build six-fighter lineups under the $${UFC_DK_SALARY_CAP.toLocaleString('en-US')} salary cap.`
            : poolLoading ? 'Checking the current DraftKings MMA pool…' : 'No current DraftKings MMA pool is available yet. Import a pool when DraftKings publishes it.'}
        </Text>
        <View style={styles.row}>
          <Pressable accessibilityRole="button" onPress={importFile} style={styles.primary}>
            <Text style={styles.primaryText}>{slate ? 'Change slate' : 'Import DraftKings CSV'}</Text>
          </Pressable>
          <Pressable accessibilityRole="button" onPress={() => setShowPaste(current => !current)} style={styles.secondary}>
            <Text style={styles.secondaryText}>Paste CSV</Text>
          </Pressable>
        </View>
        {showPaste && (
          <View style={styles.gap}>
            <TextInput value={csvText} onChangeText={setCsvText} multiline autoCapitalize="none" autoCorrect={false}
              placeholder="Name,ID,Salary,Game Info,AvgPointsPerGame" placeholderTextColor={tint('#52525b')}
              style={styles.csv} accessibilityLabel="DraftKings CSV contents" />
            <Pressable accessibilityRole="button" onPress={() => loadCsv(csvText, 'Pasted DraftKings CSV')} style={styles.secondary}>
              <Text style={styles.secondaryText}>Load pasted slate</Text>
            </Pressable>
          </View>
        )}
        {importError && <Text style={styles.alert}>{importError}</Text>}
        {poolError && <Text style={styles.warn}>{poolError}</Text>}
        {!slate && !poolLoading && (
          <Pressable accessibilityRole="button" onPress={() => setRevision(x => x + 1)} style={styles.touch}>
            <Text style={styles.link}>Check again</Text>
          </Pressable>
        )}
        {poolLoading && <ActivityIndicator color={tint('#22c55e')} />}
      </View>

      {slate && (
        <>
          <View style={styles.card}>
            <Text style={styles.player}>{sourceName}</Text>
            <Text style={styles.message}>{fighters.length} fighters · {slate.fightCount} fights</Text>
            {sourceNote && <Text style={styles.faint}>{sourceNote}</Text>}
            {poolExclusions && <Text style={styles.warn}>{poolExclusions}</Text>}
            <Text style={styles.faint}>
              {slate.source !== 'draftkings_csv'
                ? `${fighters.filter(f => f.fppg === null).length} fighters have no published projection and stay out until you enter a target.`
                : 'Target starts as DraftKings FPPG. It is editable and is not labeled or treated as a projection.'}
            </Text>

            <Choice label="Lineups" options={LINEUP_COUNTS} value={lineupCount} format={String}
              onChange={value => { setLineupCount(value); clearBuild(); }} />
            <Choice label="Min unique" options={MIN_UNIQUE} value={minUnique} format={String}
              onChange={value => { setMinUnique(value); clearBuild(); }} />
            <Choice label="Max exposure" options={MAX_EXPOSURE} value={maxExposure} format={value => value + '%'}
              onChange={value => { setMaxExposure(value); clearBuild(); }} />
            <Pressable accessibilityRole="button" onPress={build} style={styles.primary}>
              <Text style={styles.primaryText}>Build {lineupCount}</Text>
            </Pressable>
            <Text style={styles.faint}>Locked fighters can exceed the exposure limit. Exposure applies to every other fighter across this build.</Text>
            {buildMessage && <Text style={styles.warn}>{buildMessage}</Text>}
          </View>

          <Text style={styles.label}>FIGHTS</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
            <Chip label="All fights" on={!selectedFight} onPress={() => setSelectedFight(null)} />
            {fights.map(fight => (
              <Chip key={fight.key} label={`${lastName(fight.fighters[0].name)} vs ${lastName(fight.fighters[1].name)} · ${fightTime(fight.startTime)}`}
                on={selectedFight === fight.key} onPress={() => setSelectedFight(fight.key)} />
            ))}
          </ScrollView>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
            {SORTS.map(([key, label]) => (
              <Chip key={key} label={label} on={sortMode === key} onPress={() => setSortMode(key)} />
            ))}
          </ScrollView>

          {lineups.length > 0 && (
            <View style={styles.card}>
              <View style={styles.row}>
                <View style={styles.flex}>
                  <Text style={styles.player}>Optimized lineups</Text>
                  <Text style={styles.faint}>Ranked by your target score.</Text>
                </View>
                <Pressable accessibilityRole="button" onPress={exportLineups} style={styles.secondary}>
                  <Text style={styles.secondaryText}>Export CSV</Text>
                </Pressable>
              </View>
              {lineups.map((lineup, index) => (
                <View key={lineup.signature} style={styles.lineup}>
                  <View style={styles.row}>
                    <Text style={styles.player}>Lineup {index + 1}</Text>
                    <Text style={styles.faint}>{money(lineup.salary)} · {money(UFC_DK_SALARY_CAP - lineup.salary)} left</Text>
                  </View>
                  <Text style={styles.link}>{lineup.target.toFixed(2)} target</Text>
                  {lineup.fighters.map(fighter => (
                    <Text key={fighter.id} style={styles.message}>{fighter.name} · {money(fighter.salary)} · {score(fighter.target)}</Text>
                  ))}
                </View>
              ))}
            </View>
          )}

          <View style={styles.card}>
            <Text style={styles.player}>Fighter pool{selectedFight ? ` · ${visible.length}` : ''}</Text>
            <Text style={styles.faint}>Lock, exclude, or edit the score the optimizer maximizes.</Text>
            <TextInput value={search} onChangeText={setSearch} placeholder="Find fighter" placeholderTextColor={tint('#52525b')}
              autoCorrect={false} accessibilityLabel="Find fighter" style={styles.search} />
            {visible.map(fighter => {
              const locked = lockedIds.has(fighter.id);
              const excluded = excludedIds.has(fighter.id);
              const draft = targetText[fighter.id];
              return (
                <View key={fighter.id} style={[styles.fighterRow, excluded && styles.faded]}>
                  <Pressable accessibilityRole="button" onPress={() => setOverlayId(fighter.id)}>
                    <Text style={styles.fighterName}>{fighter.name}</Text>
                    <Text style={styles.faint}>vs {fighter.opponentId ? names.get(fighter.opponentId) || 'Unresolved' : 'Unresolved'}</Text>
                  </Pressable>
                  <View style={styles.row}>
                    <Text style={styles.message}>{money(fighter.salary)}</Text>
                    <Text style={styles.message}>FPPG {score(fighter.fppg)}</Text>
                    <Text style={styles.message}>Value {score(valueOf(fighter))}</Text>
                  </View>
                  <View style={styles.row}>
                    <Text style={styles.message}>Target</Text>
                    <TextInput value={draft ?? (fighter.target === null ? '' : String(fighter.target))}
                      onChangeText={text => updateTarget(fighter.id, text)} keyboardType="decimal-pad"
                      accessibilityLabel={`Target for ${fighter.name}`} style={styles.target} />
                    <Text style={styles.message}>Lock</Text>
                    <Switch value={locked} onValueChange={value => setLocked(fighter.id, value)}
                      accessibilityLabel={`Lock ${fighter.name}`} trackColor={{ true: tint('#22c55e', 'fill') }} />
                    <Text style={styles.message}>Exclude</Text>
                    <Switch value={excluded} onValueChange={value => setExcluded(fighter.id, value)}
                      accessibilityLabel={`Exclude ${fighter.name}`} trackColor={{ true: tint('#ef4444', 'fill') }} />
                  </View>
                </View>
              );
            })}
          </View>
        </>
      )}

      <Modal visible={!!overlay} animationType="slide" transparent onRequestClose={() => setOverlayId(null)}>
        {overlay && (
          <View style={styles.modalBackdrop}>
            <ScrollView style={styles.modal} contentContainerStyle={styles.modalContent}>
              <Pressable accessibilityRole="button" onPress={() => setOverlayId(null)} style={styles.touch}>
                <Text style={styles.link}>Close</Text>
              </Pressable>
              <Text style={styles.title}>{overlay.name}</Text>
              <Text style={styles.message}>vs {opponent?.name || 'Opponent unavailable'} · {fightTime(overlay.startTime)}</Text>
              <View style={styles.grid}>
                <Stat label="Salary" value={money(overlay.salary)} />
                <Stat label={slate.metricLabel} value={overlay.fppg === null ? '—' : overlay.fppg.toFixed(2)} />
                <Stat label="Value / $1K" value={valueOf(overlay) === null ? '—' : valueOf(overlay).toFixed(2)} />
                <Stat label="Moneyline" value={shown(overlay.moneyline)} />
              </View>
              <View style={styles.grid}>
                <Stat label="Record" value={shown(overlay.record)} />
                <Stat label="Age" value={shown(overlay.age)} />
                <Stat label="Height" value={shown(overlay.height)} />
                <Stat label="Reach" value={shown(overlay.reach)} />
                <Stat label="Class" value={shown(overlay.weightClass)} />
                <Stat label="Opponent ML" value={shown(opponent?.moneyline)} />
              </View>
              <Text style={styles.label}>OPTIMIZATION TARGET</Text>
              <TextInput value={targetText[overlay.id] ?? (overlay.target === null ? '' : String(overlay.target))}
                onChangeText={text => updateTarget(overlay.id, text)} keyboardType="decimal-pad"
                accessibilityLabel={`Target for ${overlay.name}`} style={styles.target} />
              <View style={styles.row}>
                <Pressable accessibilityRole="button" onPress={() => setLocked(overlay.id, !lockedIds.has(overlay.id))}
                  style={[styles.secondary, lockedIds.has(overlay.id) && styles.onGreen]}>
                  <Text style={styles.secondaryText}>{lockedIds.has(overlay.id) ? 'Locked' : 'Lock fighter'}</Text>
                </Pressable>
                <Pressable accessibilityRole="button" onPress={() => setExcluded(overlay.id, !excludedIds.has(overlay.id))}
                  style={[styles.secondary, excludedIds.has(overlay.id) && styles.onRed]}>
                  <Text style={styles.secondaryText}>{excludedIds.has(overlay.id) ? 'Excluded' : 'Exclude fighter'}</Text>
                </Pressable>
              </View>
              <Text style={styles.faint}>{sourceNote}</Text>
              {slate.sourceUrl && /^https:\/\//.test(slate.sourceUrl) && (
                <Pressable accessibilityRole="link" onPress={() => Linking.openURL(slate.sourceUrl).catch(() => {})} style={styles.touch}>
                  <Text style={styles.link}>View source</Text>
                </Pressable>
              )}
            </ScrollView>
          </View>
        )}
      </Modal>
    </ScrollView>
  );
}

function Choice({ label, options, value, format, onChange }) {
  const styles = useStyles();
  return (
    <View style={styles.gap}>
      <Text style={styles.label}>{label.toUpperCase()}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
        {options.map(option => (
          <Chip key={option} label={format(option)} on={value === option} onPress={() => onChange(option)} />
        ))}
      </ScrollView>
    </View>
  );
}

function Chip({ label, on, onPress }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress}
      style={[styles.chip, on && styles.chipOn]}>
      <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

function Stat({ label, value }) {
  const styles = useStyles();
  return (
    <View style={styles.stat}>
      <Text style={styles.label}>{label.toUpperCase()}</Text>
      <Text style={styles.statValue}>{value}</Text>
    </View>
  );
}

const useStyles = themedSheet({
  page: { padding: 16, gap: 12 },
  card: { backgroundColor: '#18181b', borderRadius: 12, padding: 14, gap: 10 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10 },
  flex: { flex: 1, gap: 2 },
  gap: { gap: 8 },
  title: { color: '#e5e5e5', fontSize: 22, fontWeight: '700' },
  player: { color: '#e5e5e5', fontSize: 16, fontWeight: '700' },
  fighterName: { color: '#e5e5e5', fontSize: 15, fontWeight: '600' },
  message: { color: '#9ca3af', fontSize: 13 },
  faint: { color: '#71717a', fontSize: 12 },
  label: { color: '#71717a', fontSize: 11, fontWeight: '700', letterSpacing: 0.8 },
  link: { color: '#22c55e', fontSize: 15, fontWeight: '600' },
  touch: { minHeight: 44, justifyContent: 'center' },
  primary: { backgroundColor: '#16a34a', borderRadius: 10, paddingHorizontal: 16, minHeight: 44, justifyContent: 'center' },
  primaryText: { color: '#fff', fontSize: 15, fontWeight: '700' },
  secondary: { borderWidth: 1, borderColor: '#3f3f46', borderRadius: 10, paddingHorizontal: 14, minHeight: 44, justifyContent: 'center' },
  secondaryText: { color: '#d4d4d8', fontSize: 14, fontWeight: '600' },
  onGreen: { borderColor: '#22c55e', backgroundColor: '#14532d' },
  onRed: { borderColor: '#ef4444', backgroundColor: '#450a0a' },
  csv: { minHeight: 120, borderWidth: 1, borderColor: '#3f3f46', borderRadius: 8, padding: 10, color: '#d4d4d8', fontFamily: 'monospace', fontSize: 12, textAlignVertical: 'top', backgroundColor: '#0a0a0b' },
  search: { borderWidth: 1, borderColor: '#3f3f46', borderRadius: 8, padding: 10, color: '#e5e5e5', backgroundColor: '#0a0a0b' },
  target: { minWidth: 80, borderWidth: 1, borderColor: '#3f3f46', borderRadius: 8, padding: 8, color: '#e5e5e5', textAlign: 'right', backgroundColor: '#0a0a0b', fontVariant: ['tabular-nums'] },
  chips: { gap: 8 },
  chip: { paddingHorizontal: 12, minHeight: 36, justifyContent: 'center', borderRadius: 18, backgroundColor: '#18181b', borderWidth: 1, borderColor: '#27272a' },
  chipOn: { backgroundColor: '#14532d', borderColor: '#22c55e' },
  chipText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  chipTextOn: { color: '#bbf7d0' },
  lineup: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingTop: 10, gap: 4 },
  fighterRow: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingTop: 10, gap: 8 },
  faded: { opacity: 0.4 },
  alert: { color: '#f87171', backgroundColor: '#2a1214', borderRadius: 10, padding: 10, fontSize: 13 },
  warn: { color: '#fbbf24', backgroundColor: '#2a2010', borderRadius: 10, padding: 10, fontSize: 13 },
  modalBackdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.7)', justifyContent: 'flex-end' },
  modal: { maxHeight: '92%', backgroundColor: '#18181b', borderTopLeftRadius: 16, borderTopRightRadius: 16 },
  modalContent: { padding: 20, gap: 14 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  stat: { width: '47%', borderWidth: 1, borderColor: '#27272a', borderRadius: 10, padding: 10, gap: 4 },
  statValue: { color: '#e5e5e5', fontSize: 15, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
