import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import { themedSheet, useTint } from './themed';

// Native port of components/Props/PropChart.tsx: one bar per game against the line,
// green for a hit and red for a miss, with value, opponent and date under each bar.
// Filters match the web: window (L5/L10/L20/Season), venue (All/Home/Away), vs opponent,
// and for NFL the teammate-availability filter ("without" a teammate who missed games).
const WINDOWS = [['l5', 'L5'], ['l10', 'L10'], ['l20', 'L20'], ['season', 'S']];
const BAR_W = 34;
const GAP = 6;
const CHART_H = 72;
const PAD_TOP = 16;
const GREEN = '#34d399';
const RED = '#f87171';

const shortDate = iso => {
  const d = new Date(iso + 'T12:00:00');
  return Number.isNaN(d.getTime()) ? iso : `${d.getMonth() + 1}/${d.getDate()}`;
};
const pctText = value => (value === null || value === undefined ? '—' : Math.round(value * 100) + '%');

export default function NativePropChart({ data: base, initialWindow = 'l10' }) {
  const styles = useStyles();
  const tint = useTint();
  const [win, setWin] = useState(initialWindow);
  const [venue, setVenue] = useState('all');
  const [vsOpp, setVsOpp] = useState(false);
  const [teammates, setTeammates] = useState([]);
  const [without, setWithout] = useState(null);
  const [filtered, setFiltered] = useState(null);
  const [filterLoading, setFilterLoading] = useState(false);
  const [filterFailed, setFilterFailed] = useState(false);

  const seriesKey = `${base.player_id}:${base.market}:${base.side}:${base.line}`;
  useEffect(() => {
    setWin(initialWindow);
    setVenue('all');
    setVsOpp(false);
    setWithout(null);
    setFiltered(null);
    setFilterFailed(false);
  }, [seriesKey, initialWindow]);

  // Teammates who missed games. NFL only, as on the web.
  useEffect(() => {
    setTeammates([]);
    if (base.league !== 'nfl' || !base.player_id) return undefined;
    let live = true;
    getJson(`/props/player/${base.player_id}/teammates-out`).then(d => {
      if (live) setTeammates(Array.isArray(d?.teammates) ? d.teammates : []);
    }).catch(() => { if (live) setTeammates([]); });
    return () => { live = false; };
  }, [seriesKey, base.league]);

  // The history for the selected teammate.
  useEffect(() => {
    if (without === null) { setFiltered(null); setFilterFailed(false); return undefined; }
    let live = true;
    setFilterLoading(true);
    setFilterFailed(false);
    const params = new URLSearchParams({
      player_id: String(base.player_id), market: base.market, line: String(base.line),
      side: base.side, league: base.league, without: String(without),
    });
    if (base.season !== undefined) params.set('season', String(base.season));
    getJson('/props/history?' + params).then(d => {
      if (!live) return;
      if (!Array.isArray(d?.games)) throw new Error('no games');
      setFiltered(d);
    }).catch(() => { if (live) { setFiltered(null); setFilterFailed(true); } })
      .finally(() => { if (live) setFilterLoading(false); });
    return () => { live = false; };
  }, [without, seriesKey]);

  const data = without !== null && filtered && !filterLoading ? filtered : base;

  const opponents = useMemo(() => {
    const seen = new Set();
    return data.games.filter(g => {
      if (!g.opponent || seen.has(g.opponent)) return false;
      seen.add(g.opponent);
      return true;
    }).map(g => g.opponent);
  }, [data]);

  const displayGames = useMemo(() => {
    let games = data.games;
    if ((data.league === 'nba' || data.league === 'nfl') && win === 'season' && data.season !== undefined) {
      games = games.filter(g => g.season === data.season);
    }
    if (venue === 'home') games = games.filter(g => g.home === true);
    else if (venue === 'away') games = games.filter(g => g.home === false);
    if (vsOpp && opponents.length > 0) games = games.filter(g => g.opponent === opponents[0]);
    const maxGames = win === 'l5' ? 5 : win === 'l10' ? 10 : win === 'l20' ? 20 : games.length;
    if (data.league === 'nba' && win !== 'season') {
      const selected = [];
      let played = 0;
      for (const game of games) {
        selected.push(game);
        if (game.status === 'played' || (!game.status && game.value !== null)) played += 1;
        if (played >= maxGames) break;
      }
      return selected.reverse();
    }
    return games.slice(0, maxGames).reverse();
  }, [data, win, venue, vsOpp, opponents]);

  // A window only reports a hit rate when it has its full sample; otherwise a dash, as on the web.
  const hitRate = useMemo(() => {
    if (!displayGames.length) return null;
    const required = win === 'l5' ? 5 : win === 'l10' ? 10 : win === 'l20' ? 20 : 0;
    const windowGames = data.league === 'nba'
      ? displayGames.filter(g => g.status === 'played' || (!g.status && g.value !== null)).length
      : displayGames.length;
    const measured = displayGames.filter(g => g.value !== null && g.hit !== null
      && (data.league !== 'nba' || g.status === 'played' || !g.status));
    if (windowGames < required || !measured.length) return null;
    return measured.filter(g => g.hit === true).length / measured.length;
  }, [displayGames, win, data.league]);

  const measured = displayGames.filter(g => g.value !== null && (data.league !== 'nba' || g.status === 'played' || !g.status));
  const nflPushes = data.league === 'nfl' ? measured.filter(g => g.hit === null).length : 0;
  const average = measured.length ? measured.reduce((sum, g) => sum + g.value, 0) / measured.length : null;

  const values = measured.map(g => g.value);
  const maxVal = values.length ? Math.max(data.line, ...values) : data.line;
  const minVal = values.length ? Math.min(0, ...values) : 0;
  const range = maxVal - minVal || 1;
  const chartW = displayGames.length * (BAR_W + GAP) - GAP;
  const lineY = PAD_TOP + CHART_H * (1 - (data.line - minVal) / range);
  const isHit = value => (data.side === 'over' ? value >= data.line : value <= data.line);
  const isDefault = win === initialWindow && venue === 'all' && !vsOpp && without === null;
  const reset = () => { setWin(initialWindow); setVenue('all'); setVsOpp(false); setWithout(null); };
  const selectedName = teammates.find(t => t.player_id === without)?.name ?? `player ${without}`;

  return (
    <View style={styles.wrap}>
      <View style={styles.headline}>
        <Text style={styles.muted}>{data.market.replace(/_/g, ' ')}</Text>
        <Text style={styles.line}>Line {data.line}</Text>
        {data.projection !== null && data.projection !== undefined && (
          <Text style={styles.muted}>Proj {Number(data.projection).toFixed(1)}</Text>
        )}
        <Text style={hitRate === null ? styles.muted : hitRate >= 0.5 ? styles.good : styles.bad}>
          {pctText(hitRate)} <Text style={styles.muted}>({win === 'season' ? 'season' : win.toUpperCase()})</Text>
        </Text>
        {data.league === 'nfl' && (
          <Text style={styles.muted}>{measured.length - nflPushes} graded · {nflPushes} {nflPushes === 1 ? 'push' : 'pushes'}</Text>
        )}
      </View>

      {data.league === 'nba' && <Text style={styles.legend}>● DNP · ● Stat data missing</Text>}

      <View style={styles.chips}>
        {WINDOWS.map(([key, label]) => (
          <Chip key={key} label={label} on={win === key} onPress={() => setWin(key)} />
        ))}
        <Chip label="All" on={venue === 'all'} onPress={() => setVenue('all')} />
        <Chip label="Home" on={venue === 'home'} onPress={() => setVenue('home')} />
        <Chip label="Away" on={venue === 'away'} onPress={() => setVenue('away')} />
        {opponents.length > 0 && <Chip label={'vs ' + opponents[0]} on={vsOpp} onPress={() => setVsOpp(v => !v)} />}
        {!isDefault && <Chip label="Reset filters" on={false} onPress={reset} />}
      </View>

      {teammates.length > 0 && (
        <View style={styles.wrapInner}>
          <Text style={styles.muted}>Without a teammate who missed games</Text>
          <View style={styles.chips}>
            <Chip label="Everyone" on={without === null} onPress={() => setWithout(null)} />
            {teammates.map(t => (
              <Chip key={t.player_id} label={`${t.name} (${t.games_out})`} on={without === t.player_id} onPress={() => setWithout(t.player_id)} />
            ))}
          </View>
          {without !== null && filterLoading && <ActivityIndicator color={tint('#22c55e')} />}
          {without !== null && filterFailed && <Text style={styles.bad}>Could not load the sample without {selectedName}.</Text>}
          {without !== null && filtered && !filterLoading && (
            <Text style={styles.muted}>
              {filtered.n_games ?? filtered.games.length} games without {selectedName}
              {filtered.n_excluded_unknown ? ` · ${filtered.n_excluded_unknown} excluded (unknown)` : ''}
            </Text>
          )}
        </View>
      )}

      {displayGames.length === 0 ? (
        <Text style={styles.muted}>No games match these filters.</Text>
      ) : (
        <>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            <View style={{ width: chartW + 26 }}>
              <View style={{ height: CHART_H + PAD_TOP + 6, width: chartW + 26 }}>
                <View style={[styles.baseline, { top: PAD_TOP + CHART_H, width: chartW }]} />
                <View style={[styles.lineRule, { top: lineY, width: chartW }]} />
                <Text style={[styles.lineLabel, { top: lineY - 8, left: chartW + 4 }]}>{data.line}</Text>
                {displayGames.map((g, i) => {
                  const x = i * (BAR_W + GAP);
                  if (g.status === 'dnp' || g.value === null || g.value === undefined) {
                    return (
                      <View key={i} style={[styles.marker, { left: x + BAR_W / 2 - 4, top: PAD_TOP + CHART_H - 6, backgroundColor: tint(g.status === 'dnp' ? '#71717a' : '#f59e0b', 'fill') }]} />
                    );
                  }
                  const color = data.league === 'nfl' && g.hit === null
                    ? '#a1a1aa' : isHit(g.value) ? GREEN : RED;
                  const barH = Math.max(3, CHART_H * (g.value - minVal) / range);
                  return (
                    <View key={i} style={[styles.bar, { left: x, top: PAD_TOP + CHART_H - barH, height: barH, backgroundColor: tint(color, 'fill') }]} />
                  );
                })}
              </View>
              <View style={styles.labels}>
                {displayGames.map((g, i) => (
                  <View key={i} style={[styles.labelCol, { width: BAR_W, marginRight: i === displayGames.length - 1 ? 0 : GAP }]}>
                    <Text style={styles.value}>{g.status === 'dnp' ? 'DNP' : g.value === null || g.value === undefined ? '—' : g.value}</Text>
                    <Text style={styles.opp} numberOfLines={1}>{g.home === false ? '@' : ''}{g.opponent || '—'}</Text>
                    <Text style={styles.date}>{shortDate(g.date)}</Text>
                  </View>
                ))}
              </View>
            </View>
          </ScrollView>
          {average !== null && (
            <Text style={styles.avg}>
              <Text style={styles.avgNum}>{average.toFixed(1)}</Text> avg last {measured.length} played
            </Text>
          )}
        </>
      )}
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

const useStyles = themedSheet({
  wrap: { gap: 10 },
  wrapInner: { gap: 6 },
  headline: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10 },
  line: { color: '#e5e5e5', fontSize: 14, fontWeight: '700' },
  good: { color: '#34d399', fontSize: 14, fontWeight: '700' },
  bad: { color: '#f87171', fontSize: 13, fontWeight: '600' },
  muted: { color: '#71717a', fontSize: 12 },
  legend: { color: '#71717a', fontSize: 11 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, minHeight: 32, justifyContent: 'center', borderRadius: 8, backgroundColor: '#27272a' },
  chipOn: { backgroundColor: '#3f3f46' },
  chipText: { color: '#a1a1aa', fontSize: 12, fontWeight: '600' },
  chipTextOn: { color: '#e5e5e5' },
  baseline: { position: 'absolute', left: 0, height: 1.5, backgroundColor: '#3f3f46' },
  lineRule: { position: 'absolute', left: 0, height: 1, backgroundColor: '#d4d4d8', opacity: 0.8 },
  lineLabel: { position: 'absolute', color: '#d4d4d8', fontSize: 10, fontWeight: '700' },
  bar: { position: 'absolute', width: BAR_W, borderRadius: 6 },
  marker: { position: 'absolute', width: 8, height: 8, borderRadius: 4 },
  labels: { flexDirection: 'row', marginTop: 4 },
  labelCol: { alignItems: 'center' },
  value: { color: '#a1a1aa', fontSize: 11, fontWeight: '700', fontVariant: ['tabular-nums'] },
  opp: { color: '#a1a1aa', fontSize: 10, maxWidth: BAR_W + 8 },
  date: { color: '#a1a1aa', fontSize: 10, fontVariant: ['tabular-nums'] },
  avg: { color: '#a1a1aa', fontSize: 11, textAlign: 'center' },
  avgNum: { color: '#e5e5e5', fontWeight: '700' },
});
