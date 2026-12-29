import React, { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import { sportGroups, leagueFilter, addLeagueParam } from './propsLogic.cjs';
import NativePropsSlate from './NativePropsSlate';
import NativePropsBoard from './NativePropsBoard';
import NativePropsPlayer from './NativePropsPlayer';
import SportIcon from './SportIcon';
import { themedSheet, useTint } from './themed';

// Native Props. Mirrors pages/props.tsx: sport and competition filters, five tabs,
// and a date bar on the Props board. Slate is today's games; Props is one market for one date.
const TABS = [
  ['slate', 'Slate'],
  ['props', 'Props'],
  ['performance', 'Performance'],
  ['matchups', 'Matchups'],
  ['model', 'Model'],
];
const todayKey = () => {
  const d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
};

export default function NativeProps() {
  const styles = useStyles();
  const [tab, setTab] = useState('slate');
  const [navGroups, setNavGroups] = useState([]);
  const [navError, setNavError] = useState(false);
  const [sportKey, setSportKey] = useState('all');
  const [competition, setCompetition] = useState('all');
  const [date, setDate] = useState(todayKey());
  const [slateDates, setSlateDates] = useState([]);
  const [sharedQuery, setSharedQuery] = useState('');
  const [sharedPlayer, setSharedPlayer] = useState(null);
  const today = todayKey();

  useEffect(() => {
    getJson('/navigation/sports').then(payload => {
      setNavGroups(sportGroups(Array.isArray(payload?.props) ? payload.props : []));
    }).catch(() => setNavError(true));
  }, []);

  const league = leagueFilter(sportKey, competition, navGroups);
  const selectedSport = navGroups.find(g => g.key === sportKey);

  // The dates this league has a slate on, so the arrows never step onto an empty day.
  useEffect(() => {
    const controller = new AbortController();
    const params = addLeagueParam(new URLSearchParams({ summary: '1' }), league);
    getJson('/props/slate?' + params, { signal: controller.signal }).then(games => {
      const dates = Array.from(new Set((Array.isArray(games) ? games : []).map(g => g.date))).sort();
      setSlateDates(dates);
      if (dates.length) setDate(dates.includes(today) ? today : dates[0]);
    }).catch(() => {});
    return () => controller.abort();
  }, [league, today]);

  const at = slateDates.indexOf(date);
  const atFirst = !slateDates.length || date <= slateDates[0];
  const atLast = !slateDates.length || date >= slateDates[slateDates.length - 1];
  const shift = delta => {
    if (!slateDates.length) return;
    if (at === -1) {
      const forward = slateDates.find(d => d > date);
      const back = [...slateDates].reverse().find(d => d < date);
      const target = delta > 0 ? (forward ?? back) : (back ?? forward);
      if (target) setDate(target);
      return;
    }
    const next = slateDates[at + delta];
    if (next) setDate(next);
  };

  const controls = (
    <>
      {/* Page title, as on the web page's heading row. */}
      <Text style={styles.pageTitle}>Props</Text>
      {/* Page tabs first; the sport and competition filters apply to whichever tab is open. */}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.tabRail} contentContainerStyle={styles.tabs}>
        {TABS.map(([key, label]) => (
          <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: tab === key }} onPress={() => setTab(key)}
            style={[styles.tab, tab === key && styles.tabOn]}>
            <Text style={[styles.tabText, tab === key && styles.tabTextOn]}>{label}</Text>
          </Pressable>
        ))}
      </ScrollView>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRail} contentContainerStyle={styles.chips}>
        <Chip label="All" sport="all" on={sportKey === 'all'} onPress={() => { setSportKey('all'); setCompetition('all'); }} />
        {navGroups.map(g => (
          <Chip key={g.key} label={g.label} sport={g.key} on={sportKey === g.key} onPress={() => { setSportKey(g.key); setCompetition('all'); }} />
        ))}
      </ScrollView>
      {selectedSport && selectedSport.competitions.length > 1 && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRail} contentContainerStyle={styles.chips}>
          <Chip label="All" sport={selectedSport.key} on={competition === 'all'} onPress={() => setCompetition('all')} />
          {selectedSport.competitions.map(c => (
            <Chip key={c.league} label={c.league.toUpperCase()} sport={c.league} on={competition === c.league} onPress={() => setCompetition(c.league)} />
          ))}
        </ScrollView>
      )}
      {navError && <Text style={styles.muted}>Sport filters are unavailable; showing the complete board.</Text>}

      {(tab === 'slate' || tab === 'props') && (
        <View style={styles.dateBar}>
          <Pressable accessibilityRole="button" accessibilityLabel="Previous slate date" disabled={atFirst} onPress={() => shift(-1)}
            style={[styles.arrow, atFirst && styles.disabled]}><Text style={styles.arrowText}>‹</Text></Pressable>
          <View style={styles.dateCenter}>
            <Text style={styles.dateText}>{new Date(date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })}</Text>
            {date !== today && (
              <Pressable onPress={() => setDate(slateDates.includes(today) ? today : (slateDates.find(d => d >= today) ?? today))}>
                <Text style={styles.link}>Jump to today</Text>
              </Pressable>
            )}
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel="Next slate date" disabled={atLast} onPress={() => shift(1)}
            style={[styles.arrow, atLast && styles.disabled]}><Text style={styles.arrowText}>›</Text></Pressable>
        </View>
      )}
    </>
  );

  return (
    <View style={styles.screen}>
      {tab !== 'props' && controls}
      <View style={styles.body}>
        {tab === 'slate' && <NativePropsSlate league={league} date={date} onPlayer={player => { setSharedPlayer(player); setTab('performance'); }} />}
        {tab === 'props' && <NativePropsBoard controls={controls} league={league} date={date} />}
        {(tab === 'performance' || tab === 'matchups' || tab === 'model') && (
          <NativePropsPlayer view={tab} query={sharedQuery} setQuery={setSharedQuery} player={sharedPlayer} setPlayer={setSharedPlayer} />
        )}
      </View>
    </View>
  );
}

function Chip({ label, on, onPress, sport }) {
  const styles = useStyles();
  const tint = useTint();
  const color = tint(on ? '#bbf7d0' : '#a1a1aa');
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.chip, on && styles.chipOn]}>
      <View style={styles.chipInner}>
        {sport && <SportIcon sport={sport} size={16} color={color} />}
        <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
      </View>
    </Pressable>
  );
}

const useStyles = themedSheet({
  screen: { flex: 1 },
  body: { flex: 1 },
  // flexGrow 0: a horizontal ScrollView defaults to flexGrow 1 and would share the screen with the board.
  chipRail: { flexGrow: 0, flexShrink: 0 },
  chipInner: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  chips: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingVertical: 6 },
  chip: { paddingHorizontal: 12, minHeight: 34, justifyContent: 'center', borderRadius: 17, backgroundColor: '#18181b' },
  chipOn: { backgroundColor: '#14532d' },
  chipText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  chipTextOn: { color: '#bbf7d0' },
  pageTitle: { color: '#fafafa', fontSize: 30, fontWeight: '800', paddingHorizontal: 16, paddingTop: 16, paddingBottom: 4 },
  tabRail: { flexGrow: 0, flexShrink: 0, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: '#27272a' },
  tabs: { paddingHorizontal: 8 },
  tab: { paddingHorizontal: 14, minHeight: 44, justifyContent: 'center', borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabOn: { borderBottomColor: '#22c55e' },
  tabText: { color: '#71717a', fontSize: 15, fontWeight: '600' },
  tabTextOn: { color: '#e5e5e5' },
  dateBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 12, paddingVertical: 8 },
  dateCenter: { minWidth: 180, alignItems: 'center' },
  dateText: { color: '#e5e5e5', fontSize: 14, fontWeight: '700' },
  arrow: { width: 40, height: 40, borderRadius: 10, backgroundColor: '#18181b', alignItems: 'center', justifyContent: 'center' },
  arrowText: { color: '#d4d4d8', fontSize: 22 },
  disabled: { opacity: 0.3 },
  link: { color: '#22c55e', fontSize: 12, fontWeight: '600', paddingVertical: 4 },
  muted: { color: '#71717a', fontSize: 12, paddingHorizontal: 16 },
});
