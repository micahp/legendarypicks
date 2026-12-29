import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import SportIcon from './SportIcon';
import TeamLogo from './TeamLogo';
import {
  EMPTY_RECORD, predictSportGroups, dayLabel, timeLabel, groupMatchesByDay, isLocked, recordForTitle,
  adaptUfcSlate, normalizeUfcPicks, normalizeUfcCrowd, pickSideName, pickTeams, crowdFavorite, settledPicks, leagueQuery,
} from './predictLogic.cjs';
import { themedSheet, useTint } from './themed';
import { usePickRecord } from './PickRecord';
import { liveText, finalText } from './pickRecord.cjs';
import { logEvent } from './participation';

// Native Predict, mirroring pages/predict.tsx: sport and competition menus, esports title rail,
// matches grouped by day, pick buttons, crowd split for picks you made, your record, and history.
const GROUPS = predictSportGroups();

const groupFor = league => GROUPS.find(g => g.competitions.some(c => c.league === league));

export default function NativePredict({ navigate, initialLeague }) {
  const styles = useStyles();
  const tint = useTint();
  // Picks go to the account when signed in, and the shared record (Home, Profile) reloads after each one.
  const shared = usePickRecord();
  // Opens on the league asked for, else on the league of your latest pick, else esports as before.
  const latest = [...(shared.picks || [])].sort((a, b) => (b.startTime || 0) - (a.startTime || 0))[0];
  const startLeague = groupFor(initialLeague) ? initialLeague : latest && groupFor(latest.league) ? latest.league : null;
  const startGroup = groupFor(startLeague);
  const [sportKey, setSportKey] = useState(startGroup ? startGroup.key : 'esports');
  const [competition, setCompetition] = useState(startGroup && startGroup.competitions.length > 1 ? startLeague : undefined);
  const [title, setTitle] = useState(undefined);
  const [menuOpen, setMenuOpen] = useState(false);
  const [slate, setSlate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);
  const [myPicks, setMyPicks] = useState([]);
  const [apiRecord, setApiRecord] = useState(EMPTY_RECORD);
  const [crowd, setCrowd] = useState({});
  const [submittingKey, setSubmittingKey] = useState(null);
  const [notice, setNotice] = useState(null);
  const requestedCrowd = useRef(new Set());

  const group = GROUPS.find(g => g.key === sportKey) || GROUPS[0];
  const selectedLeagues = competition ? [competition] : group.competitions.map(c => c.league);
  const isEsports = group.key === 'esports';
  const isUfc = selectedLeagues.length === 1 && selectedLeagues[0] === 'ufc';
  const sportLabel = competition ? competition.toUpperCase() : group.label;
  const leagueKey = selectedLeagues.join(',');

  // Slate for the selected sport, competition, and esports title.
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setFetchError(null);
    setSlate(null);
    setCrowd({});
    requestedCrowd.current = new Set();
    const path = isEsports
      ? '/esports/predict' + (title ? `?title=${encodeURIComponent(title)}` : '')
      : isUfc ? '/ufc/upcoming' : `/sports/predict?${leagueQuery(selectedLeagues)}`;
    requestJson(path, { signal: controller.signal })
      .then(body => { if (!controller.signal.aborted) setSlate(isUfc ? adaptUfcSlate(body) : body); })
      .catch(error => { if (!controller.signal.aborted) setFetchError(error.message || 'Failed to load predict slate'); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sportKey, competition, title, leagueKey, reloadTick]);

  const pickHeaders = async () => (shared.headers ? shared.headers() : { 'X-Device-Id': await getDeviceId() });

  const loadPicks = async (signal) => {
    const path = isEsports ? '/esports/picks/me' : isUfc ? '/ufc/picks/me' : `/sports/picks/me?${leagueQuery(selectedLeagues)}`;
    const data = await requestJson(path, { headers: await pickHeaders(), signal });
    if (signal && signal.aborted) return;
    setMyPicks(isUfc ? normalizeUfcPicks(data) : (data.picks || []));
    setApiRecord(data.record || EMPTY_RECORD);
  };

  useEffect(() => {
    const controller = new AbortController();
    setMyPicks([]);
    setApiRecord(EMPTY_RECORD);
    loadPicks(controller.signal).catch(() => { if (!controller.signal.aborted) setMyPicks([]); });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sportKey, competition, leagueKey]);

  // Crowd split for each pick you made, fetched once per pick.
  useEffect(() => {
    for (const pick of myPicks) {
      const key = pick.matchKey;
      if (requestedCrowd.current.has(key)) continue;
      requestedCrowd.current.add(key);
      const endpoint = isEsports ? `/esports/crowd?matchKey=${encodeURIComponent(key)}`
        : isUfc ? `/ufc/crowd?fightKey=${encodeURIComponent(key)}`
        : `/sports/crowd?league=${encodeURIComponent(pick.league || '')}&matchKey=${encodeURIComponent(key)}`;
      requestJson(endpoint).then(value => {
        if (!value) return;
        const shaped = isUfc ? normalizeUfcCrowd(value) : value;
        setCrowd(current => ({ ...current, [key]: shaped }));
      }).catch(() => {});
    }
  }, [myPicks, isEsports, isUfc]);

  const makePick = async (match, side) => {
    setSubmittingKey(match.matchKey);
    setNotice(null);
    try {
      const path = isUfc ? '/ufc/picks' : isEsports ? '/esports/picks' : '/sports/picks';
      const body = isUfc
        ? { fightKey: match.matchKey, side: side === 'A' ? 'away' : 'home', method: null }
        : isEsports ? { matchKey: match.matchKey, side, lockAt: match.startTime }
        : { league: match.league, matchKey: match.matchKey, side };
      await requestJson(path, { method: 'POST', headers: await pickHeaders(), body });
      logEvent('pick_made', 'predict');
      await loadPicks();
      shared.reload();
    } catch (error) {
      setNotice(error.message || 'Your pick was not saved. Try again.');
    } finally {
      setSubmittingKey(null);
    }
  };

  const allEsports = isEsports && slate?.selected_title?.slug === 'all';
  const selectedLabel = isEsports && slate ? slate.selected_title.label : sportLabel;
  const record = useMemo(
    () => (isEsports && slate && !allEsports ? recordForTitle(myPicks, slate.selected_title.label) : apiRecord),
    [isEsports, slate, allEsports, myPicks, apiRecord],
  );
  const hasRecord = record.wins + record.losses + record.voids > 0;
  const settled = useMemo(
    () => settledPicks(myPicks, { isEsports, titleLabel: slate?.selected_title?.label, allEsports }),
    [myPicks, isEsports, slate, allEsports],
  );
  const days = useMemo(() => groupMatchesByDay(slate?.matches || []), [slate]);
  const selectedTitle = slate?.titles?.find(t => t.slug === slate.selected_title?.slug);

  const chooseSport = g => {
    if (g.key === sportKey) {
      if (g.competitions.length > 1) setMenuOpen(true);
      return;
    }
    setSportKey(g.key);
    setCompetition(undefined);
    setTitle(undefined);
  };

  return (
    <ScrollView contentContainerStyle={styles.pad} keyboardShouldPersistTaps="handled">
      <View style={styles.header}>
        <View style={styles.headerCopy}>
          <View style={styles.titleRow}>
            <Text style={styles.title}>Predict</Text>
            <View style={styles.sportBadge}><Text style={styles.sportBadgeText}>{sportLabel}</Text></View>
          </View>
          <Text style={styles.subtitle}>Pick winners across every sport. Track your record.</Text>
        </View>
        <View style={styles.recordBox}>
          {!hasRecord ? (
            <Text style={styles.muted}>Make your first pick</Text>
          ) : (
            <Text style={styles.record}>
              {record.wins}–{record.losses}
              {record.streak > 0 ? <Text style={styles.streakWin}>  W{record.streak}</Text> : null}
              {record.streak < 0 ? <Text style={styles.streakLoss}>  L{-record.streak}</Text> : null}
            </Text>
          )}
        </View>
      </View>

      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.rail} contentContainerStyle={styles.railContent}>
        {GROUPS.map(g => {
          const active = g.key === group.key;
          const hasMenu = g.competitions.length > 1;
          const label = active && competition ? competition.toUpperCase() : g.label;
          return (
            <Pressable key={g.key} accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ selected: active, expanded: active && menuOpen }}
              onPress={() => chooseSport(g)} style={[styles.sportChip, active && styles.sportChipOn]}>
              <SportIcon sport={active && competition ? competition : g.key} size={16} color={tint(active ? '#6ee7b7' : '#a1a1aa')} />
              <Text style={[styles.sportChipText, active && styles.sportChipTextOn]}>{label}</Text>
              {hasMenu && active ? <Text style={styles.caret}>▾</Text> : null}
            </Pressable>
          );
        })}
      </ScrollView>

      {isEsports && slate?.titles?.length > 0 && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.rail} contentContainerStyle={styles.railContent}>
          <Pill label="All Esports" on={allEsports} onPress={() => setTitle('all')} />
          {slate.titles.map(t => (
            <Pill key={t.slug} label={`${t.live_count > 0 ? '● ' : ''}${t.label}${t.match_count > 0 ? ' · ' + t.match_count : ''}`}
              on={slate.selected_title.slug === t.slug} onPress={() => setTitle(t.slug)} />
          ))}
        </ScrollView>
      )}

      {fetchError && (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{fetchError}</Text>
          <Pressable accessibilityRole="button" onPress={() => setReloadTick(t => t + 1)}><Text style={styles.retry}>Retry</Text></Pressable>
        </View>
      )}
      {!fetchError && slate?.error ? <Text style={styles.amber}>{slate.error}</Text> : null}
      {notice ? <Text style={styles.errorText}>{notice}</Text> : null}

      <Text style={styles.sectionLabel}>{selectedLabel} matches</Text>
      {loading ? (
        <ActivityIndicator color={tint('#22c55e')} style={styles.pad24} />
      ) : !fetchError && slate && slate.matches.length === 0 ? (
        <Text style={styles.muted}>
          {slate.building ? `Still loading the latest ${selectedLabel} slate — check back in a moment.` : `No open ${selectedLabel} games in the stored slate right now.`}
          {selectedTitle?.next_start ? ` Next match ${new Date(selectedTitle.next_start).toLocaleString()}.` : ''}
        </Text>
      ) : !fetchError && slate ? (
        days.map(day => (
          <View key={day.key} style={styles.day}>
            <Text style={styles.dayTitle}>{dayLabel(day.startTime)}</Text>
            {day.matches.map(match => {
              const existing = myPicks.find(p => p.matchKey === match.matchKey);
              const locked = isLocked(match);
              const fav = existing ? crowdFavorite(match, crowd[match.matchKey]) : null;
              return (
                <View key={match.matchKey} style={styles.card}>
                  <View style={styles.cardTop}>
                    <Text style={styles.time}>
                      {match.live ? <Text style={styles.live}>LIVE</Text> : timeLabel(match.startTime)}
                      {allEsports ? <Text style={styles.matchTitle}>  {match.title}</Text> : null}
                    </Text>
                    <Pressable accessibilityRole="link" onPress={() => navigate && navigate(isEsports ? '/esports' : '/scores')}>
                      <Text style={styles.watch}>{isEsports ? 'Watch' : 'Scores'} ↗</Text>
                    </Pressable>
                  </View>
                  <View style={styles.teams}>
                    <TeamLine league={isEsports ? (match.title === 'Call of Duty' ? 'cod' : 'esports') : match.league}
                      name={match.teamA} logo={match.logoA} seed={match.seedA} />
                    <Text style={styles.vs}>vs</Text>
                    <TeamLine league={isEsports ? (match.title === 'Call of Duty' ? 'cod' : 'esports') : match.league}
                      name={match.teamB} logo={match.logoB} seed={match.seedB} align="right" />
                  </View>
                  <View style={styles.actions}>
                    {existing ? (
                      <>
                        <Text style={styles.muted}>You picked <Text style={styles.picked}>{pickSideName(existing.side, match)}</Text></Text>
                        {liveText(existing) ? <Text style={styles.standing}>{liveText(existing)}</Text>
                          : !locked && match.startTime ? <Text style={styles.crowdSmall}>Locks at {timeLabel(match.startTime)}</Text> : null}
                        {fav && fav.tooFew ? <Text style={styles.crowdSmall}>Be the first to pick this one.</Text> : null}
                        {fav && !fav.tooFew ? (
                          <View style={styles.crowdBox}>
                            <View style={styles.crowdLine}>
                              <Text style={styles.crowdSmall}>Fans favor <Text style={styles.crowdName}>{fav.name}</Text></Text>
                              <Text style={styles.crowdPct}>{fav.pct}%</Text>
                            </View>
                            <View style={styles.bar}><View style={[styles.barFill, { width: `${fav.pct}%` }]} /></View>
                          </View>
                        ) : null}
                      </>
                    ) : locked ? (
                      <Text style={styles.muted}>{match.live ? 'Picks closed — game in progress.' : 'Picks closed.'}</Text>
                    ) : (
                      <View style={styles.pickRow}>
                        <PickButton disabled={submittingKey === match.matchKey} label={`Pick ${match.teamA}`} onPress={() => makePick(match, 'A')} />
                        {match.allowDraw ? <PickButton disabled={submittingKey === match.matchKey} label="Pick Draw" onPress={() => makePick(match, 'D')} /> : null}
                        <PickButton disabled={submittingKey === match.matchKey} label={`Pick ${match.teamB}`} onPress={() => makePick(match, 'B')} />
                      </View>
                    )}
                  </View>
                </View>
              );
            })}
          </View>
        ))
      ) : null}

      <Text style={[styles.sectionLabel, styles.historyLabel]}>History</Text>
      {settled.length === 0 ? (
        <Text style={styles.muted}>No history yet.</Text>
      ) : settled.map(pick => {
        const names = pickTeams(pick);
        return (
          <View key={`${pick.league || sportKey}:${pick.matchKey}`} style={styles.historyRow}>
            <View style={styles.historyCopy}>
              <Text style={styles.historyName}>
                {pickSideName(pick.side, names)}
                <Text style={styles.muted}> · {isEsports ? names.title : String(pick.league || '').toUpperCase()}</Text>
              </Text>
              {finalText(pick) ? <Text style={styles.crowdSmall}>{finalText(pick)}</Text> : null}
            </View>
            {pick.result === 'win' ? <Text style={styles.won}>Won +{(pick.points ?? 0).toFixed(1)}</Text> : null}
            {pick.result === 'loss' ? <Text style={styles.lost}>Lost</Text> : null}
            {pick.result === 'void' ? <Text style={styles.muted}>Void</Text> : null}
          </View>
        );
      })}

      <Modal transparent visible={menuOpen} animationType="fade" onRequestClose={() => setMenuOpen(false)}>
        <Pressable style={styles.scrim} onPress={() => setMenuOpen(false)}>
          <View style={styles.menu}>
            <Text style={styles.menuTitle}>{group.label}</Text>
            {[undefined, ...group.competitions.map(c => c.league)].map(league => {
              const on = league ? competition === league : !competition;
              return (
                <Pressable key={league || 'all'} accessibilityRole="menuitem" accessibilityState={{ selected: on }}
                  onPress={() => { setCompetition(league); setTitle(undefined); setMenuOpen(false); }} style={styles.menuItem}>
                  <View style={styles.menuRow}>
                    <SportIcon sport={league ?? group.key} size={16} color={tint(on ? '#6ee7b7' : '#d4d4d8')} />
                    <Text style={[styles.menuText, on && styles.menuTextOn]}>{league ? league.toUpperCase() : `All ${group.label}`}</Text>
                  </View>
                </Pressable>
              );
            })}
          </View>
        </Pressable>
      </Modal>
    </ScrollView>
  );
}

function TeamLine({ league, name, logo, seed, align }) {
  const styles = useStyles();
  return (
    <View style={[styles.teamLine, align === 'right' && styles.teamLineRight]}>
      <TeamLogo league={league} team={{ name, logo }} />
      <Text style={styles.teamName} numberOfLines={2}>{seed ? `(${seed}) ` : ''}{name}</Text>
    </View>
  );
}

function PickButton({ label, onPress, disabled }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} disabled={disabled} onPress={onPress}
      style={[styles.pickButton, disabled && styles.disabled]}>
      <Text style={styles.pickText} numberOfLines={1}>{label}</Text>
    </Pressable>
  );
}

function Pill({ label, on, onPress }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.pill, on && styles.pillOn]}>
      <Text style={[styles.pillText, on && styles.pillTextOn]}>{label}</Text>
    </Pressable>
  );
}

const useStyles = themedSheet({
  pad: { padding: 16, gap: 10 },
  standing: { color: '#6ee7b7', fontSize: 13, fontWeight: '700' },
  historyCopy: { flex: 1, gap: 2 },
  pad24: { marginVertical: 24 },
  header: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  headerCopy: { flex: 1, gap: 4 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  title: { color: '#fafafa', fontSize: 30, fontWeight: '800' },
  sportBadge: { borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(34,197,94,0.3)', backgroundColor: 'rgba(34,197,94,0.1)', paddingHorizontal: 8, paddingVertical: 2 },
  sportBadgeText: { color: '#4ade80', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1 },
  subtitle: { color: '#71717a', fontSize: 13 },
  recordBox: { alignItems: 'flex-end', paddingTop: 6 },
  record: { color: '#f4f4f5', fontSize: 18, fontWeight: '700', fontVariant: ['tabular-nums'] },
  streakWin: { color: '#22c55e' },
  streakLoss: { color: '#ff3d71' },
  rail: { flexGrow: 0, flexShrink: 0 },
  railContent: { gap: 8, paddingVertical: 4 },
  sportChip: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 36, paddingHorizontal: 12, borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.6)' },
  sportChipOn: { borderColor: 'rgba(16,185,129,0.4)', backgroundColor: 'rgba(16,185,129,0.15)' },
  sportChipText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  sportChipTextOn: { color: '#6ee7b7' },
  caret: { color: '#6ee7b7', fontSize: 9 },
  pill: { paddingHorizontal: 12, minHeight: 32, justifyContent: 'center', borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.6)' },
  pillOn: { borderColor: 'rgba(16,185,129,0.4)', backgroundColor: 'rgba(16,185,129,0.15)' },
  pillText: { color: '#71717a', fontSize: 12, fontWeight: '500' },
  pillTextOn: { color: '#6ee7b7' },
  errorBox: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(239,68,68,0.3)', backgroundColor: 'rgba(239,68,68,0.1)', padding: 12 },
  errorText: { color: '#fca5a5', fontSize: 13, flexShrink: 1 },
  retry: { color: '#fecaca', fontWeight: '700' },
  amber: { color: '#fcd34d', fontSize: 13, borderRadius: 10, backgroundColor: 'rgba(245,158,11,0.1)', padding: 12 },
  sectionLabel: { color: '#71717a', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.5, marginTop: 12 },
  historyLabel: { marginTop: 24 },
  muted: { color: '#71717a', fontSize: 13 },
  day: { gap: 10, marginTop: 6 },
  dayTitle: { color: '#e4e4e7', fontSize: 14, fontWeight: '600' },
  card: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.4)', padding: 14, gap: 10 },
  cardTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  time: { color: '#71717a', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.2, flexShrink: 1 },
  live: { color: '#ff3d71' },
  matchTitle: { color: '#a1a1aa' },
  watch: { color: '#71717a', fontSize: 11, fontWeight: '700', textTransform: 'uppercase' },
  teams: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  teamLine: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8 },
  teamLineRight: { justifyContent: 'flex-end' },
  teamName: { color: '#f4f4f5', fontSize: 14, fontWeight: '600', flexShrink: 1 },
  vs: { color: '#52525b', fontSize: 12 },
  actions: { gap: 8 },
  pickRow: { flexDirection: 'row', gap: 8 },
  pickButton: { flex: 1, minHeight: 44, justifyContent: 'center', borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: '#3f3f46', backgroundColor: 'rgba(39,39,42,0.6)', paddingHorizontal: 8 },
  pickText: { color: '#e4e4e7', fontSize: 13, fontWeight: '600', textAlign: 'center' },
  disabled: { opacity: 0.5 },
  picked: { color: '#fafafa', fontWeight: '700' },
  crowdBox: { gap: 6 },
  crowdLine: { flexDirection: 'row', justifyContent: 'space-between' },
  crowdSmall: { color: '#71717a', fontSize: 11 },
  crowdName: { color: '#d4d4d8' },
  crowdPct: { color: '#71717a', fontSize: 11, fontVariant: ['tabular-nums'] },
  bar: { height: 6, borderRadius: 999, backgroundColor: '#27272a', overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: '#a1a1aa' },
  historyRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: 'rgba(39,39,42,0.6)' },
  historyName: { color: '#d4d4d8', fontSize: 13, flexShrink: 1 },
  won: { color: '#22c55e', fontSize: 13, fontWeight: '600', fontVariant: ['tabular-nums'] },
  lost: { color: '#ff3d71', fontSize: 13, fontWeight: '600' },
  scrim: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'center', padding: 32 },
  menu: { backgroundColor: '#18181b', borderRadius: 14, padding: 8 },
  menuTitle: { color: '#71717a', fontSize: 11, fontWeight: '700', padding: 10, textTransform: 'uppercase' },
  menuItem: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 12, borderRadius: 10 },
  // Menu row: the web competition menu's sport icon before the name.
  menuRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  menuText: { color: '#d4d4d8', fontSize: 15, fontWeight: '600' },
  menuTextOn: { color: '#6ee7b7' },
});
