import React, { useEffect, useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Bar, SkeletonCard } from './Skeleton';
import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  addableFighters, lineupFromPicks, lineupStorageKey, lineupSummary, picksToPool, readSavedLineup,
} from './forYou.cjs';
import { SAMPLE_BOARDS } from './previewContent.cjs';
import { UFC_DK_ROSTER_SIZE, UFC_DK_SALARY_CAP, optimizeUfcLineups } from './ufcOptimizer.cjs';
import { loadCard, loadPool } from './ufcData';
import { themedSheet } from './themed';

// Picks -> lineup. Starts from the winners you picked, priced from the published
// DraftKings pool, and lets the existing optimizer fill the open spots.
// Saving is on this phone only: there is no lineup endpoint yet.
const C = { panel: '#18181b', line: '#27272a', text: '#e5e5e5', muted: '#9ca3af', faint: '#71717a', green: '#22c55e', neon: '#84ff00' };
const money = value => '$' + Math.round(value).toLocaleString('en-US');
const points = value => (typeof value === 'number' && Number.isFinite(value) ? value.toFixed(1) : '—');

export default function NativeUfcLineup({ onOpenPicks, onOpenOptimizer, reloadKey = 0 }) {
  const s = useStyles();
  const [slate, setSlate] = useState(null);
  const [card, setCard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [ids, setIds] = useState([]);
  const [suggested, setSuggested] = useState([]);
  const [message, setMessage] = useState(null);
  const [savedAt, setSavedAt] = useState(null);
  const [picking, setPicking] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(null); setMessage(null); setSuggested([]);
    (async () => {
      const [poolResult, cardResult] = await Promise.allSettled([loadPool(controller.signal), loadCard(controller.signal)]);
      if (controller.signal.aborted) return;
      const nextSlate = poolResult.status === 'fulfilled' ? poolResult.value : null;
      const nextCard = cardResult.status === 'fulfilled' ? cardResult.value : null;
      if (poolResult.status === 'rejected') setError('The DraftKings pool could not be loaded.');
      setSlate(nextSlate);
      setCard(nextCard);
      if (nextSlate) {
        const key = lineupStorageKey(nextSlate);
        const saved = key ? readSavedLineup(await AsyncStorage.getItem(key).catch(() => null), nextSlate.fighters) : null;
        if (controller.signal.aborted) return;
        setIds(saved || lineupFromPicks(picksToPool(nextCard?.fights, nextCard?.picks, nextSlate.fighters)));
        setSavedAt(saved ? 'earlier' : null);
      }
      setLoading(false);
    })();
    return () => controller.abort();
  }, [reloadKey]);

  const fighters = slate?.fighters || [];
  const matches = useMemo(() => picksToPool(card?.fights, card?.picks, fighters), [card, slate]);
  const pickedIds = new Set(matches.filter(m => m.fighter).map(m => m.fighter.id));
  const unmatched = matches.filter(m => !m.fighter);
  const summary = lineupSummary(ids, fighters);
  const byId = new Map(fighters.map(f => [f.id, f]));

  const change = next => { setIds(next); setSuggested([]); setSavedAt(null); setMessage(null); };
  const remove = id => change(ids.filter(x => x !== id));
  const add = id => {
    if (ids.includes(id) || ids.length >= UFC_DK_ROSTER_SIZE) return;
    setIds([...ids, id]);
    setSuggested(current => current.filter(x => x !== id));
    setSavedAt(null);
  };

  // Lock what's in the lineup and let the optimizer pick the rest by projection.
  const fill = () => {
    const result = optimizeUfcLineups(fighters, { count: 1, lockedIds: ids });
    const best = result.lineups[0];
    if (!best) { setMessage(result.error || 'The optimizer found no lineup that fits.'); return; }
    setSuggested(best.fighters.map(f => f.id).filter(id => !ids.includes(id)));
    setMessage(null);
  };

  const save = async () => {
    const key = lineupStorageKey(slate);
    if (!key) return;
    try {
      await AsyncStorage.setItem(key, JSON.stringify({ ids, savedAt: Date.now() }));
      setSavedAt('now');
    } catch {
      setMessage('The lineup could not be saved on this phone.');
    }
  };

  if (loading) return <LineupSkeleton />;

  return (
    <ScrollView contentContainerStyle={s.page}>
      <Text style={s.title}>Your lineup</Text>
      {error && <Text style={s.warning}>{error}</Text>}
      {!slate && !error && (
        <View style={s.panel}>
          <Text style={s.body}>DraftKings hasn't published a pool for this card yet.</Text>
          <Text style={s.muted}>Your picks are saved. The lineup opens when salaries are out.</Text>
          <Pressable accessibilityRole="button" onPress={onOpenPicks} style={s.touch}><Text style={s.link}>Back to picks</Text></Pressable>
        </View>
      )}

      {slate && <>
        <View style={s.panel}>
          <View style={s.rowBetween}>
            <Text style={s.body}>{money(summary.salary)} of {money(UFC_DK_SALARY_CAP)}</Text>
            <Text style={summary.overCap ? s.danger : s.muted}>
              {summary.overCap ? 'Over the cap' : summary.spotsLeft ? `${summary.spotsLeft} ${summary.spotsLeft === 1 ? 'spot' : 'spots'} left` : 'Full'}
            </Text>
          </View>
          <View style={s.bar}><View style={[s.barFill, summary.overCap && s.barOver, { width: `${summary.share * 100}%` }]} /></View>
          <Text style={s.faint}>{slate.sourceName}{summary.target !== null ? ` · ${points(summary.target)} ${slate.metricLabel || 'projected'} total` : ''}</Text>
        </View>

        <View style={s.panel}>
          {summary.fighters.map((fighter, index) => (
            <View key={fighter.id} style={[s.row, index > 0 && s.hairline]}>
              <View style={s.rowText}>
                <Text style={s.name}>{fighter.name}</Text>
                <Text style={s.muted}>
                  {[pickedIds.has(fighter.id) ? 'From your pick' : null, money(fighter.salary), `${points(fighter.target)} ${slate.metricLabel || 'projected'}`].filter(Boolean).join(' · ')}
                </Text>
              </View>
              <Pressable accessibilityRole="button" accessibilityLabel={'Remove ' + fighter.name} onPress={() => remove(fighter.id)} style={s.small}>
                <Text style={s.faintButton}>Remove</Text>
              </Pressable>
            </View>
          ))}
          {suggested.map(id => byId.get(id)).filter(Boolean).map((fighter, index) => (
            <View key={fighter.id} style={[s.row, (summary.fighters.length > 0 || index > 0) && s.hairline]}>
              <View style={s.rowText}>
                <Text style={s.name}>{fighter.name}</Text>
                <Text style={s.neonText}>Optimizer suggests · {money(fighter.salary)} · {points(fighter.target)}</Text>
              </View>
              <Pressable accessibilityRole="button" accessibilityLabel={'Add ' + fighter.name} onPress={() => add(fighter.id)} style={[s.small, s.addButton]}>
                <Text style={s.addText}>Add</Text>
              </Pressable>
            </View>
          ))}
          {Array.from({ length: Math.max(0, summary.spotsLeft - suggested.length) }).map((_, index) => (
            <Pressable key={'empty' + index} accessibilityRole="button" onPress={() => setPicking(true)}
              style={[s.row, (summary.fighters.length + suggested.length + index) > 0 && s.hairline]}>
              <Text style={s.muted}>+ Add a fighter</Text>
            </Pressable>
          ))}
        </View>

        {unmatched.length > 0 && (
          <Text style={s.muted}>
            Not in the DraftKings pool: {unmatched.map(m => m.name).join(', ')}. They count for picks, not this lineup.
          </Text>
        )}
        {matches.length === 0 && (
          <Pressable accessibilityRole="button" onPress={onOpenPicks} style={s.touch}>
            <Text style={s.link}>Make picks first and your winners start the lineup ›</Text>
          </Pressable>
        )}
        {message && <Text style={s.warning}>{message}</Text>}

        <View style={s.actions}>
          <Pressable accessibilityRole="button" onPress={fill} disabled={summary.spotsLeft === 0}
            style={[s.secondary, summary.spotsLeft === 0 && s.dim]}>
            <Text style={s.secondaryText}>Fill with optimizer</Text>
          </Pressable>
          <Pressable accessibilityRole="button" onPress={save} disabled={!summary.complete}
            style={[s.primary, !summary.complete && s.dim]}>
            <Text style={s.primaryText}>{savedAt ? 'Saved' : 'Save lineup'}</Text>
          </Pressable>
        </View>
        <Text style={s.faint}>
          {savedAt ? 'Saved on this phone for this card.' : summary.complete ? 'Saves on this phone for this card.' : `Fill all ${UFC_DK_ROSTER_SIZE} spots under the cap to save.`}
        </Text>
        <Pressable accessibilityRole="button" onPress={onOpenOptimizer} style={s.touch}>
          <Text style={s.link}>Open the full optimizer (many lineups, exposure, CSV) ›</Text>
        </Pressable>
        <AddFighterSheet visible={picking} onClose={() => setPicking(false)} ids={ids} fighters={fighters}
          onAdd={add} metricLabel={slate.metricLabel} />
      </>}

      <UfcBoards />
    </ScrollView>
  );
}

// Loading preview in the web's style: the lineup's own footprint, zinc-800 bars, no numbers.
function LineupSkeleton() {
  const s = useStyles();
  return (
    <ScrollView contentContainerStyle={s.page}>
      <Text style={s.title}>Your lineup</Text>
      <SkeletonCard label="Loading your lineup" style={s.skeleton}>
        <View style={s.panel}>
          <View style={s.rowBetween}><Bar width="45%" height={15} /><Bar width="22%" height={13} /></View>
          <Bar height={6} radius={3} />
          <Bar width="55%" height={12} style={s.skeletonFoot} />
        </View>
        <View style={s.panel}>
          {Array.from({ length: UFC_DK_ROSTER_SIZE }).map((_, index) => (
            <View key={index} style={[s.row, index > 0 && s.hairline]}>
              <View style={s.rowText}><Bar width="55%" height={16} /><Bar width="75%" height={12} /></View>
              <Bar width={64} height={14} />
            </View>
          ))}
        </View>
        <View style={s.actions}>
          <Bar width={null} height={48} radius={12} style={s.flex1} />
          <Bar width={null} height={48} radius={12} style={s.flex1} />
        </View>
      </SkeletonCard>
      <UfcBoards />
    </ScrollView>
  );
}

// One lineup, several boards. No scoring or affiliations exist yet, so ranks show a dash.
export function UfcBoards() {
  const s = useStyles();
  return (
    <View style={s.boards}>
      <View style={s.rowBetween}>
        <Text style={s.heading}>Leaderboards</Text>
        <Text style={s.preview}>Not live yet</Text>
      </View>
      <Text style={s.muted}>After the card, one lineup is ranked on every board below.</Text>
      <View style={s.panel}>
        {SAMPLE_BOARDS.map((board, index) => (
          <View key={board.id} style={[s.row, index > 0 && s.hairline]}>
            <Text style={s.name}>{board.label}</Text>
            <Text style={s.muted}>—</Text>
          </View>
        ))}
      </View>
      <Text style={s.faint}>
        Hometown and school boards are samples. When they ship you choose which ones to represent, and only those show.
      </Text>
    </View>
  );
}

// Fighter list for an empty slot.
function AddFighterSheet({ visible, onClose, ids, fighters, onAdd, metricLabel }) {
  const s = useStyles();
  const list = addableFighters(ids, fighters);
  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={s.modalRoot}>
        <Pressable accessibilityRole="button" accessibilityLabel="Close" style={s.scrim} onPress={onClose} />
        <View style={s.sheet}>
          <View style={s.rowBetween}>
            <Text style={s.heading}>Add a fighter</Text>
            <Pressable accessibilityRole="button" onPress={onClose} style={s.touch}><Text style={s.link}>Done</Text></Pressable>
          </View>
          <ScrollView>
            {list.map(({ fighter, affordable }, index) => (
              <Pressable key={fighter.id} accessibilityRole="button" disabled={!affordable}
                onPress={() => { onAdd(fighter.id); onClose(); }}
                style={[s.row, index > 0 && s.hairline, !affordable && s.dim]}>
                <View style={s.rowText}>
                  <Text style={s.name}>{fighter.name}</Text>
                  <Text style={s.muted}>{[fighter.record, `${points(fighter.target)} ${metricLabel || 'projected'}`].filter(Boolean).join(' · ')}</Text>
                </View>
                <Text style={affordable ? s.body : s.faint}>{money(fighter.salary)}</Text>
              </Pressable>
            ))}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const useStyles = themedSheet({
  page: { padding: 16, gap: 12, paddingBottom: 32 },
  skeleton: { gap: 12 },
  skeletonFoot: { marginBottom: 6 },
  flex1: { flex: 1 },
  title: { color: C.text, fontSize: 24, fontWeight: '800' },
  heading: { color: C.text, fontSize: 20, fontWeight: '700' },
  panel: { backgroundColor: C.panel, borderRadius: 16, paddingHorizontal: 14, paddingVertical: 6, gap: 8 },
  boards: { gap: 10, marginTop: 12 },
  row: { minHeight: 56, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10, paddingVertical: 8 },
  rowText: { flex: 1, gap: 2 },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10, paddingTop: 6 },
  hairline: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.line },
  name: { color: C.text, fontSize: 16, fontWeight: '600' },
  body: { color: C.text, fontSize: 15, fontWeight: '600' },
  muted: { color: C.muted, fontSize: 13 },
  faint: { color: C.faint, fontSize: 12, paddingBottom: 6 },
  neonText: { color: C.neon, fontSize: 13 },
  danger: { color: '#f87171', fontSize: 13, fontWeight: '600' },
  warning: { color: '#fbbf24', fontSize: 13 },
  link: { color: C.green, fontSize: 14, fontWeight: '600' },
  touch: { minHeight: 44, justifyContent: 'center' },
  bar: { height: 6, borderRadius: 3, backgroundColor: C.line, overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: C.green },
  barOver: { backgroundColor: '#f87171' },
  small: { minHeight: 36, minWidth: 64, paddingHorizontal: 10, alignItems: 'center', justifyContent: 'center', borderRadius: 8 },
  faintButton: { color: C.faint, fontSize: 13, fontWeight: '600' },
  addButton: { backgroundColor: C.neon },
  addText: { color: '#0f0f11', fontSize: 14, fontWeight: '700' },
  actions: { flexDirection: 'row', gap: 10 },
  primary: { flex: 1, minHeight: 48, borderRadius: 12, backgroundColor: C.green, alignItems: 'center', justifyContent: 'center' },
  primaryText: { color: '#0f0f11', fontSize: 15, fontWeight: '700' },
  secondary: { flex: 1, minHeight: 48, borderRadius: 12, borderWidth: 1, borderColor: C.line, alignItems: 'center', justifyContent: 'center' },
  secondaryText: { color: C.text, fontSize: 15, fontWeight: '600' },
  dim: { opacity: 0.45 },
  preview: { color: C.faint, fontSize: 11, fontWeight: '600', borderWidth: 1, borderColor: C.line, borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2 },
  modalRoot: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.55)' },
  scrim: { flex: 1 },
  sheet: { backgroundColor: C.panel, borderTopLeftRadius: 24, borderTopRightRadius: 24, padding: 20, maxHeight: '80%' },
});
