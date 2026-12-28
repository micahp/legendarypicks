import React, { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Bar, SkeletonCard } from './Skeleton';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { themedSheet } from './themed';

// Native UFC Pick'em. Mirrors components/Leagues/PredictTab.tsx and
// hooks/useUfcPredictData.ts: pick a winner, optionally a method, see the crowd split.
const METHODS = ['KO/TKO', 'SUB', 'DEC'];
const EMPTY_RECORD = { wins: 0, losses: 0, voids: 0, streak: 0 };

const isLocked = fight => fight.state !== 'pre' || fight.lockAt == null || fight.lockAt <= Date.now();
const fightTime = value => {
  if (!value) return 'Time TBD';
  const time = new Date(value);
  return Number.isNaN(time.getTime()) ? 'Time TBD' : time.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
};
const cardDate = value => {
  if (!value) return 'Date to be announced';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? 'Date to be announced'
    : date.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
};

export default function NativeUfcPicks({ onBuildLineup, reloadKey = 0 }) {
  const styles = useStyles();
  const [fights, setFights] = useState([]);
  const [myPicks, setMyPicks] = useState([]);
  const [record, setRecord] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [crowd, setCrowd] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [submittingKey, setSubmittingKey] = useState(null);
  const [draftMethods, setDraftMethods] = useState({});
  const [revision, setRevision] = useState(0);
  const crowdInFlight = useRef(new Set());

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setLoading(true);
    setError(null);
    setActionError(null);
    (async () => {
      try {
        const deviceId = await getDeviceId();
        const [upcoming, picks] = await Promise.all([
          requestJson('/ufc/upcoming', { signal }).catch(() => { throw new Error('Unable to load the upcoming UFC card.'); }),
          requestJson('/ufc/picks/me', { headers: { 'X-Device-Id': deviceId }, signal }).catch(() => null),
        ]);
        if (signal.aborted) return;
        setFights(Array.isArray(upcoming.fights) ? upcoming.fights : []);
        setMyPicks(Array.isArray(picks?.picks) ? picks.picks : []);
        setRecord(picks ? (picks.record || EMPTY_RECORD) : null);
        setLoaded(true);
        if (!picks) setActionError('Unable to load your UFC picks.');
      } catch (loadError) {
        if (!signal.aborted) setError(loadError.message || 'Unable to load UFC picks.');
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    })();
    return () => controller.abort();
  }, [revision, reloadKey]);

  const fetchCrowd = async fightKey => {
    if (crowdInFlight.current.has(fightKey)) return;
    crowdInFlight.current.add(fightKey);
    try {
      const data = await requestJson('/ufc/crowd?fightKey=' + encodeURIComponent(fightKey));
      setCrowd(current => ({ ...current, [fightKey]: data }));
    } catch {
      // Leave the split out; the next change to the pick list retries it.
    } finally {
      crowdInFlight.current.delete(fightKey);
    }
  };

  useEffect(() => {
    if (fights.length === 0) return;
    const current = new Set(fights.map(fight => fight.fightKey));
    myPicks
      .map(pick => pick.fightKey)
      .filter(key => current.has(key) && !(key in crowd))
      .forEach(key => { fetchCrowd(key); });
  }, [fights, myPicks, crowd]);

  const loadPicks = async deviceId => {
    const data = await requestJson('/ufc/picks/me', { headers: { 'X-Device-Id': deviceId } });
    setMyPicks(Array.isArray(data.picks) ? data.picks : []);
    setRecord(data.record || EMPTY_RECORD);
  };

  const submitPick = async (fightKey, side, method) => {
    setSubmittingKey(fightKey);
    setActionError(null);
    try {
      const deviceId = await getDeviceId();
      await requestJson('/ufc/picks', {
        method: 'POST',
        headers: { 'X-Device-Id': deviceId },
        body: { fightKey, side, method },
      });
      setCrowd(current => {
        const next = { ...current };
        delete next[fightKey];
        return next;
      });
      await loadPicks(deviceId);
      return true;
    } catch (submitError) {
      setActionError(submitError.message || 'Unable to save this pick.');
      return false;
    } finally {
      setSubmittingKey(null);
    }
  };

  // Same rule as the web: once a pick exists, a method tap re-saves it; before that it is a draft.
  const chooseMethod = (fight, pick, method) => {
    const selected = pick ? pick.method : (draftMethods[fight.fightKey] ?? null);
    const next = selected === method ? null : method;
    if (!pick) {
      setDraftMethods(current => ({ ...current, [fight.fightKey]: next }));
      return;
    }
    submitPick(fight.fightKey, pick.side, next);
  };

  const picksByFight = new Map(myPicks.map(pick => [pick.fightKey, pick]));
  const pickedCount = fights.filter(fight => picksByFight.has(fight.fightKey)).length;
  const currentKeys = new Set(fights.map(fight => fight.fightKey));
  const historyPicks = myPicks
    .filter(pick => !currentKeys.has(pick.fightKey))
    .sort((a, b) => (b.settledAt || b.createdAt) - (a.settledAt || a.createdAt));
  const segments = [];
  fights.forEach(fight => {
    const name = fight.cardSegment || 'Fight Card';
    let group = segments.find(segment => segment.name === name);
    if (!group) {
      group = { name, fights: [] };
      segments.push(group);
    }
    group.fights.push(fight);
  });

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <View style={styles.header}>
        <View style={styles.headerText}>
          <Text style={styles.title}>UFC Pick'em</Text>
          <Text style={styles.message}>Pick each winner. Method calls are an optional bonus.</Text>
        </View>
        {!loaded && !error ? (
          <SkeletonCard label="Loading your pick record" style={[styles.recordBox, styles.recordSkeleton]}>
            <Bar width={52} height={20} />
            <Bar width={80} height={13} />
          </SkeletonCard>
        ) : (
          <View style={styles.recordBox} accessibilityLabel="UFC pick record">
            <Text style={styles.recordText}>{record ? `${record.wins}–${record.losses}` : '—'}</Text>
            {record?.streak > 0 && <Text style={styles.streakWin}>W{record.streak}</Text>}
            {record?.streak < 0 && <Text style={styles.streakLoss}>L{-record.streak}</Text>}
            <Text style={styles.message}>{!record ? 'Record unavailable' : record.voids > 0 ? `${record.voids} void${record.voids === 1 ? '' : 's'}` : 'Winner record'}</Text>
          </View>
        )}
      </View>

      {(error || actionError) && <Text style={styles.alert}>{error || actionError}</Text>}

      {loading && !loaded && <CardSkeleton />}

      {loaded && !error && fights.length === 0 && (
        <View style={styles.card}><Text style={styles.message}>No upcoming UFC card</Text></View>
      )}

      {loaded && !error && segments.length > 0 && (
        <View style={styles.cardHeading}>
          <Text style={styles.heading}>{fights[0].event}</Text>
          <Text style={styles.message}>{cardDate(fights[0].date)}</Text>
          <View style={styles.progressRow}>
            <Text style={styles.message}>{pickedCount} of {fights.length} picked</Text>
          </View>
          <View style={styles.bar}>
            <View style={[styles.barHome, { flex: pickedCount }]} />
            <View style={{ flex: fights.length - pickedCount }} />
          </View>
        </View>
      )}

      {loaded && !error && segments.map(segment => (
        <View key={segment.name} style={styles.segment}>
          <Text style={styles.segmentLabel}>{segment.name.toUpperCase()}</Text>
          {segment.fights.map(fight => {
            const pick = picksByFight.get(fight.fightKey);
            const selectedMethod = pick ? pick.method : (draftMethods[fight.fightKey] ?? null);
            const locked = isLocked(fight);
            const submitting = submittingKey === fight.fightKey;
            const disabled = locked || submitting;
            return (
              <View key={fight.fightKey} style={styles.card}>
                <View style={styles.row}>
                  <Text style={styles.message}>{fightTime(fight.date)}</Text>
                  <Text style={locked ? styles.locked : styles.message}>{locked ? 'Locked' : 'Pick winner'}</Text>
                </View>
                <View style={styles.fighters}>
                  {[['home', fight.home], ['away', fight.away]].map(([side, fighter]) => {
                    const selected = pick?.side === side;
                    return (
                      <Pressable key={side} accessibilityRole="button" accessibilityState={{ selected, disabled }}
                        disabled={disabled}
                        onPress={() => submitPick(fight.fightKey, side, selectedMethod)}
                        style={[styles.fighter, selected && styles.fighterOn, disabled && styles.disabled]}>
                        <Text style={[styles.fighterName, selected && styles.fighterNameOn]}>{fighter.name}</Text>
                        <Text style={styles.message}>{fighter.record || 'Record unavailable'}</Text>
                      </Pressable>
                    );
                  })}
                </View>
                <View style={styles.methods}>
                  <Text style={styles.message}>Method (optional)</Text>
                  {METHODS.map(method => {
                    const on = selectedMethod === method;
                    return (
                      <Pressable key={method} accessibilityRole="button" accessibilityState={{ selected: on, disabled }}
                        disabled={disabled}
                        onPress={() => chooseMethod(fight, pick, method)}
                        style={[styles.method, on && styles.methodOn, disabled && styles.disabled]}>
                        <Text style={[styles.methodText, on && styles.methodTextOn]}>{method}</Text>
                      </Pressable>
                    );
                  })}
                </View>
                {pick && <Crowd fight={fight} split={crowd[fight.fightKey]} />}
              </View>
            );
          })}
        </View>
      ))}

      {loaded && !error && fights.length > 0 && onBuildLineup && (
        <View style={styles.card}>
          <Text style={styles.heading}>Turn your picks into a lineup</Text>
          <Text style={styles.message}>Your winners start a six-fighter lineup under the salary cap. The optimizer can fill the rest.</Text>
          <Pressable accessibilityRole="button" onPress={onBuildLineup} style={styles.cta}>
            <Text style={styles.ctaText}>Build my lineup</Text>
          </Pressable>
        </View>
      )}

      {loaded && historyPicks.length > 0 && (
        <View style={styles.segment}>
          <Text style={styles.segmentLabel}>PICK HISTORY</Text>
          <View style={styles.card}>
            {historyPicks.map(pick => (
              <View key={pick.fightKey} style={styles.historyRow}>
                <View style={styles.historyText}>
                  <Text style={styles.fighterName}>{pick.fighterName}</Text>
                  <Text style={styles.message}>
                    vs {pick.opponentName}{pick.method ? ` · ${pick.method}` : ''}
                    {pick.methodResult === 'win' ? ' ✓' : ''}{pick.methodResult === 'loss' ? ' ✕' : ''}
                  </Text>
                </View>
                <HistoryResult pick={pick} />
              </View>
            ))}
          </View>
        </View>
      )}
    </ScrollView>
  );
}

// Loading previews in the web's style: the card's own footprint, zinc-800 bars, no numbers.
function FightSkeleton() {
  const styles = useStyles();
  return (
    <View style={styles.card}>
      <View style={styles.row}><Bar width={90} height={13} /><Bar width={70} height={13} /></View>
      <View style={styles.fighters}>
        <Bar width={null} height={62} radius={10} style={styles.flex} />
        <Bar width={null} height={62} radius={10} style={styles.flex} />
      </View>
      <View style={styles.methods}>
        <Bar width={110} height={13} />
        {[0, 1, 2].map(i => <Bar key={i} width={64} height={36} radius={8} />)}
      </View>
    </View>
  );
}

function CardSkeleton() {
  const styles = useStyles();
  return (
    <SkeletonCard label="Loading the UFC card" style={styles.page0}>
      <View style={styles.cardHeading}>
        <Bar width="60%" height={20} radius={6} />
        <Bar width="35%" height={13} style={styles.barGap} />
        <Bar width="25%" height={13} style={styles.barGap} />
        <Bar height={6} radius={3} style={styles.barGap} />
      </View>
      <View style={styles.segment}>
        <Bar width={90} height={12} />
        <FightSkeleton />
        <FightSkeleton />
        <FightSkeleton />
      </View>
    </SkeletonCard>
  );
}

function CrowdSkeleton() {
  const styles = useStyles();
  return (
    <SkeletonCard label="Loading the crowd split" style={styles.crowd}>
      <Bar width={110} height={13} />
      <View style={styles.row}><Bar width="35%" height={13} /><Bar width="35%" height={13} /></View>
      <Bar height={6} radius={3} />
    </SkeletonCard>
  );
}

function Crowd({ fight, split }) {
  const styles = useStyles();
  if (!split) return <CrowdSkeleton />;
  if (split.total === 0 || split.shareHome === null) return <Text style={styles.faint}>Waiting for the first crowd pick.</Text>;
  const home = Math.round(split.shareHome * 100);
  const away = 100 - home;
  return (
    <View style={styles.crowd}>
      <View style={styles.row}>
        <Text style={styles.message}>Crowd · {split.total} {split.total === 1 ? 'pick' : 'picks'}</Text>
      </View>
      <View style={styles.row}>
        <Text style={styles.message}>{fight.home.name} {home}%</Text>
        <Text style={styles.message}>{away}% {fight.away.name}</Text>
      </View>
      <View style={styles.bar}>
        <View style={[styles.barHome, { flex: Math.max(home, 0) }]} />
        <View style={[styles.barAway, { flex: Math.max(away, 0) }]} />
      </View>
    </View>
  );
}

function HistoryResult({ pick }) {
  const styles = useStyles();
  if (pick.result === 'win') return <Text style={styles.streakWin}>Won +{(pick.points ?? 0).toFixed(1)}</Text>;
  if (pick.result === 'loss') return <Text style={styles.streakLoss}>Lost</Text>;
  if (pick.result === 'void') return <Text style={styles.message}>Void</Text>;
  return <Text style={styles.faint}>Pending</Text>;
}

const useStyles = themedSheet({
  page: { padding: 16, gap: 12 },
  header: { flexDirection: 'row', justifyContent: 'space-between', gap: 12, backgroundColor: '#18181b', borderRadius: 12, padding: 14 },
  headerText: { flex: 1, gap: 4 },
  recordBox: { alignItems: 'flex-end' },
  recordSkeleton: { gap: 6 },
  page0: { gap: 12 },
  flex: { flex: 1 },
  barGap: { marginTop: 4 },
  recordText: { color: '#e5e5e5', fontSize: 20, fontWeight: '700' },
  title: { color: '#e5e5e5', fontSize: 22, fontWeight: '700' },
  heading: { color: '#e5e5e5', fontSize: 20, fontWeight: '700' },
  cardHeading: { gap: 2 },
  segment: { gap: 8 },
  segmentLabel: { color: '#71717a', fontSize: 12, fontWeight: '700', letterSpacing: 1 },
  card: { backgroundColor: '#18181b', borderRadius: 12, padding: 14, gap: 10 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  fighters: { flexDirection: 'row', gap: 8 },
  fighter: { flex: 1, borderRadius: 10, borderWidth: 1, borderColor: '#3f3f46', backgroundColor: '#27272a', padding: 12, gap: 4 },
  fighterOn: { borderColor: '#22c55e', backgroundColor: '#14532d' },
  fighterName: { color: '#e5e5e5', fontSize: 15, fontWeight: '700' },
  fighterNameOn: { color: '#bbf7d0' },
  methods: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  method: { minHeight: 36, paddingHorizontal: 10, justifyContent: 'center', borderRadius: 8, borderWidth: 1, borderColor: '#3f3f46', backgroundColor: '#27272a' },
  methodOn: { borderColor: '#22c55e', backgroundColor: '#14532d' },
  methodText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  methodTextOn: { color: '#bbf7d0' },
  crowd: { gap: 6, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingTop: 10 },
  bar: { flexDirection: 'row', height: 6, borderRadius: 3, overflow: 'hidden', backgroundColor: '#27272a' },
  barHome: { backgroundColor: '#22c55e' },
  barAway: { backgroundColor: '#71717a' },
  historyRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: 8 },
  historyText: { flex: 1, gap: 2 },
  message: { color: '#9ca3af', fontSize: 13 },
  faint: { color: '#52525b', fontSize: 13 },
  locked: { color: '#fbbf24', fontSize: 13, fontWeight: '600' },
  streakWin: { color: '#4ade80', fontSize: 14, fontWeight: '700' },
  streakLoss: { color: '#f87171', fontSize: 14, fontWeight: '700' },
  alert: { color: '#f87171', backgroundColor: '#2a1214', borderRadius: 10, padding: 12, fontSize: 14 },
  disabled: { opacity: 0.5 },
  progressRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 6 },
  cta: { minHeight: 48, borderRadius: 12, backgroundColor: '#22c55e', alignItems: 'center', justifyContent: 'center' },
  ctaText: { color: '#0f0f11', fontSize: 15, fontWeight: '700' },
});
