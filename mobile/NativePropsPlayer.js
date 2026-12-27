import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import { marketLabel } from './propsLogic.cjs';
import { themedSheet, useTint } from './themed';

// Player views for the Performance, Matchups and Model tabs (PerformanceTab, MatchupsTab, ModelTab in pages/props.tsx).
const UFC_NOTE = 'UFC players are shown with recent fights on the Props board.';
const STAT_ORDER = ['PTS', 'REB', 'AST', 'PRA', 'PR', 'PA', 'RA', 'STL', 'BLK', '3PM', 'TOV', 'MIN'];

export default function NativePropsPlayer({ view, query, setQuery, player, setPlayer }) {
  const styles = useStyles();
  const tint = useTint();
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchFailed, setSearchFailed] = useState(false);

  // Debounced search: at least two characters, 250 ms after the last keystroke.
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) { setResults([]); setSearching(false); setSearchFailed(false); return undefined; }
    const controller = new AbortController();
    setSearching(true);
    setSearchFailed(false);
    const timer = setTimeout(() => {
      getJson('/players/search?q=' + encodeURIComponent(q), { signal: controller.signal })
        .then(list => { setResults(Array.isArray(list) ? list.slice(0, 25) : []); })
        .catch(() => { if (!controller.signal.aborted) { setResults([]); setSearchFailed(true); } })
        .finally(() => { if (!controller.signal.aborted) setSearching(false); });
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [query]);

  return (
    <ScrollView contentContainerStyle={styles.pad} keyboardShouldPersistTaps="handled">
      <TextInput
        value={query}
        onChangeText={setQuery}
        placeholder="Search a player"
        placeholderTextColor={tint('#52525b')}
        autoCorrect={false}
        autoCapitalize="none"
        style={styles.input}
        accessibilityLabel="Search a player"
      />
      {searching && <ActivityIndicator color={tint('#22c55e')} />}
      {searchFailed && <Text style={styles.muted}>Search is unavailable right now.</Text>}
      {!searching && query.trim().length >= 2 && results.length === 0 && !searchFailed && (
        <Text style={styles.muted}>No players match.</Text>
      )}
      {results.map(p => (
        <Pressable key={`${p.id}-${p.league}`} accessibilityRole="button" onPress={() => { setPlayer({ id: p.id, name: p.name, team: p.team, league: p.league }); setQuery(''); }}
          style={styles.result}>
          <Text style={styles.resultName}>{p.name}</Text>
          <Text style={styles.muted}>{[p.team, String(p.league || '').toUpperCase()].filter(Boolean).join(' · ')}</Text>
        </Pressable>
      ))}

      {!player && query.trim().length < 2 && <Text style={styles.muted}>{hint(view)}</Text>}

      {player && (
        <View style={styles.selected}>
          <Text style={styles.selectedName}>{player.name}</Text>
          <Text style={styles.muted}>{[player.team, String(player.league || '').toUpperCase()].filter(Boolean).join(' · ')}</Text>
          {player.league === 'ufc' && <Text style={styles.muted}>{UFC_NOTE}</Text>}
          {view === 'performance' && <Performance player={player} />}
          {view === 'matchups' && <Matchups player={player} />}
          {view === 'model' && <Model player={player} />}
        </View>
      )}
    </ScrollView>
  );
}

function hint(view) {
  if (view === 'performance') return 'Search a player to see hit rates by market and their season stats.';
  if (view === 'matchups') return 'Search a player to see averages against each opponent.';
  return 'Search a player to see model projections and check a line.';
}

function Performance({ player }) {
  const styles = useStyles();
  const tint = useTint();
  const [rows, setRows] = useState(null);
  const [stats, setStats] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    setRows(null);
    setFailed(false);
    getJson(`/props/player/${player.id}/performance`).then(d => { if (live) setRows(Array.isArray(d?.performance) ? d.performance : []); })
      .catch(() => { if (live) setFailed(true); });
    setStats(null);
    if (player.league) {
      getJson(`/player/${player.id}/stats?league=${encodeURIComponent(player.league)}`)
        .then(d => { if (live) setStats(d); }).catch(() => { if (live) setStats({ stats: null, message: 'Season stats could not be loaded.' }); });
    }
    return () => { live = false; };
  }, [player.id, player.league]);

  if (failed) return <Text style={styles.muted}>Performance could not be loaded.</Text>;
  if (!rows) return <ActivityIndicator color={tint('#22c55e')} />;
  return (
    <View style={styles.section}>
      {stats && <StatsBlock stats={stats} />}
      {rows.length === 0 ? <Text style={styles.muted}>No settled props yet for this player.</Text> : (
        <View>
          <View style={styles.trHead}>
            <Text style={[styles.th, styles.market]}>Market</Text>
            <Text style={styles.th}>L5</Text><Text style={styles.th}>L10</Text><Text style={styles.th}>L20</Text>
            <Text style={styles.th}>Season</Text><Text style={styles.th}>Wtd</Text>
          </View>
          {rows.map((r, i) => (
            <View key={`${r.market}-${r.side}-${i}`} style={styles.tr}>
              <Text style={[styles.td, styles.market]}>{marketLabel(r.market)} {r.side}</Text>
              <Text style={styles.td}>{pct(r.hit_rate_l5)}</Text>
              <Text style={styles.td}>{pct(r.hit_rate_l10)}</Text>
              <Text style={styles.td}>{pct(r.hit_rate_l20)}</Text>
              <Text style={styles.td}>{pct(r.hit_rate_season)}</Text>
              <Text style={styles.td}>{pct(r.hit_rate_weighted)}</Text>
            </View>
          ))}
          <Text style={styles.muted}>How to read this: hit rate is the share of finished games where the player cleared that game's last pregame line. Each game counts once; alternate and in-game lines never count. Small samples move a lot.</Text>
        </View>
      )}
    </View>
  );
}

function StatsBlock({ stats }) {
  const styles = useStyles();
  const values = stats?.stats;
  if (!values || typeof values !== 'object' || Object.keys(values).length === 0) {
    return <Text style={styles.muted}>{stats?.message ? stats.message : 'Season stats are not available for this player.'}</Text>;
  }
  const entries = Object.entries(values).filter(([, v]) => v !== null && typeof v !== 'object').slice(0, 12);
  return (
    <View style={styles.statGrid}>
      {entries.map(([k, v]) => (
        <View key={k} style={styles.statBox}>
          <Text style={styles.statLabel}>{k}</Text>
          <Text style={styles.statValue}>{typeof v === 'number' ? Number(v).toFixed(v % 1 ? 1 : 0) : String(v)}</Text>
        </View>
      ))}
    </View>
  );
}

function Matchups({ player }) {
  const styles = useStyles();
  const tint = useTint();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    setData(null);
    setFailed(false);
    getJson(`/player/${player.id}/matchups`).then(d => { if (live) setData(d); }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [player.id]);
  if (failed) return <Text style={styles.muted}>Matchups could not be loaded.</Text>;
  if (!data) return <ActivityIndicator color={tint('#22c55e')} />;
  const list = Array.isArray(data.matchups) ? data.matchups : [];
  if (!list.length) return <Text style={styles.muted}>No matchup history yet.</Text>;
  const keys = orderedKeys(list.flatMap(m => Object.keys(m.avg || {}))).slice(0, 6);
  return (
    <View style={styles.section}>
      <View style={styles.trHead}>
        <Text style={[styles.th, styles.market]}>Opponent</Text>
        <Text style={styles.th}>G</Text>
        {keys.map(k => <Text key={k} style={styles.th}>{k}</Text>)}
      </View>
      {list.map(m => (
        <View key={m.opponent} style={styles.tr}>
          <Text style={[styles.td, styles.market]}>{m.opponent}</Text>
          <Text style={styles.td}>{m.games}</Text>
          {keys.map(k => <Text key={k} style={styles.td}>{m.avg?.[k] == null ? '—' : Number(m.avg[k]).toFixed(1)}</Text>)}
        </View>
      ))}
    </View>
  );
}

function Model({ player }) {
  const styles = useStyles();
  const tint = useTint();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [statKey, setStatKey] = useState('');
  const [line, setLine] = useState('');
  const [probe, setProbe] = useState(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    let live = true;
    setData(null);
    setFailed(false);
    setStatKey('');
    setProbe(null);
    getJson(`/projections/player/${player.id}`).then(d => { if (live) setData(d); }).catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [player.id]);

  if (failed) return <Text style={styles.muted}>Projections could not be loaded.</Text>;
  if (!data) return <ActivityIndicator color={tint('#22c55e')} />;
  const projections = data.projections || {};
  const keys = orderedKeys(Object.keys(projections));
  if (!keys.length) return <Text style={styles.muted}>No projections for this player yet.</Text>;

  const check = () => {
    const key = statKey || keys[0];
    if (line === '') return;
    setChecking(true);
    getJson(`/projections/player/${player.id}?market=${encodeURIComponent(key)}&line=${encodeURIComponent(line)}`)
      .then(d => setProbe(d?.projections?.[key]?.prob_over || null))
      .catch(() => setProbe(null))
      .finally(() => setChecking(false));
  };

  return (
    <View style={styles.section}>
      <View style={styles.trHead}>
        <Text style={[styles.th, styles.market]}>Stat</Text>
        <Text style={styles.th}>Proj</Text><Text style={styles.th}>Median</Text>
        <Text style={styles.th}>Range</Text><Text style={styles.th}>L5</Text>
        <Text style={styles.th}>Season</Text><Text style={styles.th}>Trend</Text>
      </View>
      {keys.map(k => {
        const p = projections[k];
        return (
          <View key={k} style={styles.tr}>
            <Text style={[styles.td, styles.market]}>{k}</Text>
            <Text style={styles.td}>{fixed(p.projection)}</Text>
            <Text style={styles.td}>{fixed(p.median)}</Text>
            <Text style={styles.td}>{fixed(p.floor)}–{fixed(p.ceiling)}</Text>
            <Text style={styles.td}>{fixed(p.l5_avg)}</Text>
            <Text style={styles.td}>{fixed(p.season_avg)}</Text>
            <Text style={styles.td}>{p.trend || '—'}</Text>
          </View>
        );
      })}

      <View style={styles.checker}>
        <Text style={styles.th}>Check a line</Text>
        <View style={styles.chipRow}>
          {keys.map(k => (
            <Pressable key={k} accessibilityRole="button" accessibilityState={{ selected: (statKey || keys[0]) === k }} onPress={() => { setStatKey(k); setProbe(null); }}
              style={[styles.chip, (statKey || keys[0]) === k && styles.chipOn]}>
              <Text style={[styles.chipText, (statKey || keys[0]) === k && styles.chipTextOn]}>{k}</Text>
            </Pressable>
          ))}
        </View>
        <View style={styles.checkRow}>
          <TextInput value={line} onChangeText={v => { setLine(v.replace(/[^0-9.]/g, '')); setProbe(null); }} keyboardType="decimal-pad"
            placeholder="Line, e.g. 24.5" placeholderTextColor={tint('#52525b')} style={[styles.input, styles.checkInput]} accessibilityLabel="Line" />
          <Pressable accessibilityRole="button" onPress={check} disabled={line === '' || checking} style={[styles.go, (line === '' || checking) && styles.disabled]}>
            <Text style={styles.goText}>{checking ? 'Checking…' : 'Check'}</Text>
          </Pressable>
        </View>
        {probe && (
          <Text style={styles.muted}>
            Over {probe.line}: {probe.over} of {probe.n} games ({Math.round(probe.p_over * 100)}%){probe.push ? `, ${probe.push} pushed` : ''}
          </Text>
        )}
      </View>
    </View>
  );
}

function orderedKeys(keys) {
  const unique = [...new Set(keys)];
  return unique.sort((a, b) => {
    const ia = STAT_ORDER.indexOf(a);
    const ib = STAT_ORDER.indexOf(b);
    if (ia !== -1 || ib !== -1) return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    return a.localeCompare(b);
  });
}

const pct = v => (v === null || v === undefined ? '—' : Math.round(v * 100) + '%');
const fixed = v => (v === null || v === undefined ? '—' : Number(v).toFixed(1));

const useStyles = themedSheet({
  pad: { padding: 16, gap: 12 },
  input: { minHeight: 44, borderRadius: 10, backgroundColor: '#18181b', color: '#e5e5e5', paddingHorizontal: 12, fontSize: 15 },
  result: { paddingVertical: 10, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: '#27272a' },
  resultName: { color: '#e5e5e5', fontSize: 15, fontWeight: '600' },
  selected: { gap: 10 },
  selectedName: { color: '#e5e5e5', fontSize: 18, fontWeight: '700' },
  section: { gap: 8 },
  muted: { color: '#71717a', fontSize: 12 },
  trHead: { flexDirection: 'row', paddingVertical: 6, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: '#3f3f46' },
  tr: { flexDirection: 'row', paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: '#27272a' },
  th: { color: '#71717a', fontSize: 11, fontWeight: '700', flex: 1, textAlign: 'right' },
  td: { color: '#d4d4d8', fontSize: 12, flex: 1, textAlign: 'right', fontVariant: ['tabular-nums'] },
  market: { flex: 2, textAlign: 'left' },
  statGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  statBox: { width: '31%', backgroundColor: '#18181b', borderRadius: 10, padding: 8 },
  statLabel: { color: '#71717a', fontSize: 10, fontWeight: '700' },
  statValue: { color: '#e5e5e5', fontSize: 15, fontWeight: '700' },
  checker: { gap: 8, marginTop: 8 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: { paddingHorizontal: 10, minHeight: 30, justifyContent: 'center', borderRadius: 8, backgroundColor: '#27272a' },
  chipOn: { backgroundColor: '#14532d' },
  chipText: { color: '#a1a1aa', fontSize: 12, fontWeight: '600' },
  chipTextOn: { color: '#bbf7d0' },
  checkRow: { flexDirection: 'row', gap: 8, alignItems: 'center' },
  checkInput: { flex: 1 },
  go: { minHeight: 44, paddingHorizontal: 16, borderRadius: 10, backgroundColor: '#14532d', justifyContent: 'center' },
  goText: { color: '#bbf7d0', fontWeight: '700' },
  disabled: { opacity: 0.4 },
});
