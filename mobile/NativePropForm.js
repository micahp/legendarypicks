import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import { themedSheet, useTint } from './themed';

// Recent form under a player's props. UFC shows fights (FightForm.tsx); soccer shows matches (MatchForm.tsx).
const SOCCER = new Set(['lcup', 'ligamx', 'mls', 'soccer']);
const dateLabel = value => {
  const d = new Date(String(value || '') + 'T12:00:00');
  return Number.isNaN(d.getTime()) ? (value || '') : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
};
const stat = value => (value === null || value === undefined ? '—' : value);
// Same finish rule as FightForm.tsx: round and time only show for these methods.
const isFinish = method => ['KO/TKO', 'SUB', 'DQ'].includes(String(method || '').toUpperCase());

// hasHistory: soccer shows its form only when the player has no prop history (MarketSlateBoard.tsx); UFC always shows it.
// Whether a recent-form panel applies for this league and history state.
export function formApplies(league, hasHistory = false) {
  return league === 'ufc' || (SOCCER.has(league) && !hasHistory);
}

export default function RecentForm({ league, playerId, name, hasHistory = false }) {
  if (!formApplies(league, hasHistory)) return null;
  return <FormPanel soccer={SOCCER.has(league)} playerId={playerId} name={name} />;
}

// UFC form is open by default and loads on mount (FightForm.tsx); soccer form is collapsed until opened (MatchForm.tsx).
function FormPanel({ soccer, playerId, name }) {
  const styles = useStyles();
  const tint = useTint();
  const [open, setOpen] = useState(!soccer);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  const load = () => {
    let live = true;
    setLoading(true);
    setError(false);
    getJson(soccer ? `/soccer/player/${playerId}/form` : `/ufc/fighter/${playerId}/form`)
      .then(d => { if (live) setData(d); })
      .catch(() => { if (live) setError(true); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  };

  useEffect(() => {
    if (!open || data || loading) return undefined;
    return load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, playerId]);

  const toggle = () => setOpen(v => !v);

  const items = soccer ? (data?.matches || []) : (data?.fights || []);
  return (
    <View style={styles.panel}>
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={toggle} style={styles.head}>
        <Text style={styles.headText}>{soccer ? 'Last 5 matches' : 'Recent fights'}</Text>
        <Text style={styles.muted}>{open ? '▾' : '▸'}</Text>
      </Pressable>
      {open && (
        loading || (!data && !error) ? <ActivityIndicator color={tint('#22c55e')} /> :
        error ? <Text style={styles.muted}>{name ? name + ': ' : ''}recent form could not be loaded.</Text> :
        items.length === 0 ? <Text style={styles.muted}>{soccer ? 'No completed matches are available yet.' : 'No completed UFC fights are available.'}</Text> :
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row}>
          {soccer
            ? items.map((m, i) => (
              <View key={m.event_id || i} style={styles.card}>
                <Text style={styles.cardTitle} numberOfLines={1}>{m.matchup || '—'}</Text>
                <Text style={styles.muted}>{dateLabel(m.date)}</Text>
                {!m.minutes
                  ? <Text style={styles.muted}>Did not play</Text>
                  : <Text style={styles.stats}>Sh {stat(m.shots)} · SOT {stat(m.shots_on_target)} · Tkl {stat(m.tackles)} · Pas {stat(m.passes_attempted)} · Clr {stat(m.clearances)} · Min {stat(m.minutes)}</Text>}
              </View>
            ))
            : items.map((f, i) => (
              <View key={f.fight_id || i} style={[styles.card, f.result === 'W' ? styles.win : f.result === 'L' ? styles.loss : null]}>
                <Text style={styles.cardTitle}>{f.result} · {f.method}</Text>
                <Text style={styles.muted} numberOfLines={1}>{f.opponent}</Text>
                <Text style={styles.muted}>{dateLabel(f.date)}{isFinish(f.method) && f.round && f.time ? ` · Round ${f.round} · ${f.time}` : ''}</Text>
              </View>
            ))}
        </ScrollView>
      )}
    </View>
  );
}

const useStyles = themedSheet({
  panel: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingTop: 8, gap: 8 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', minHeight: 36 },
  headText: { color: '#d4d4d8', fontSize: 13, fontWeight: '700' },
  row: { gap: 8 },
  card: { width: 150, borderRadius: 10, borderWidth: 1, borderColor: '#27272a', backgroundColor: '#0a0a0b', padding: 10, gap: 4 },
  win: { borderColor: '#14532d' },
  loss: { borderColor: '#7f1d1d' },
  cardTitle: { color: '#e5e5e5', fontSize: 12, fontWeight: '700' },
  stats: { color: '#a1a1aa', fontSize: 11 },
  muted: { color: '#71717a', fontSize: 12 },
});
