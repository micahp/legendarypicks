import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import {
  groupBoardRows, sortBoardEntries, realOdds, marketLabel, sourceLabel, confidenceFloor,
  nbaSeasonEndYear, addLeagueParam, formatValue, isPickem,
} from './propsLogic.cjs';
import NativePropChart from './NativePropChart';
import RecentForm, { formApplies } from './NativePropForm';
import { themedSheet, useTint } from './themed';

// Props board, matching components/Props/MarketSlateBoard.tsx: one bordered card per player and market,
// cards separated by space. Each card shows the player, the line with its odds, the hit-rate evidence,
// and the hit-rate chart. The chart is always visible, as on the web. Rows load in pages as you scroll.
const PAGE_STEP = 150;
const PAGE_SIZE = 500;
const HISTORY_BATCH = 6;
const SORTS = [
  ['line', 'Line'],
  ['odds', 'Odds'],
  ['edge', 'Edge'],
  ['hit-rate', 'Hit rate'],
  ['confidence', 'Confidence'],
];

const defaultOffer = card => card.lines.find(o => o.over) || card.lines[0];

export default function NativePropsBoard({ league, date, controls }) {
  const styles = useStyles();
  const tint = useTint();
  const [markets, setMarkets] = useState([]);
  const [market, setMarket] = useState(null);
  const [sort, setSort] = useState('line');
  const [direction, setDirection] = useState('asc');
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [history, setHistory] = useState({});
  // Alternate line chosen per card (card key -> offer key). Cards show their first over-side line until changed.
  const [selectedLine, setSelectedLine] = useState({});
  const [menuOpen, setMenuOpen] = useState(false);
  const [shown, setShown] = useState(PAGE_STEP);
  const token = useRef(0);

  // Markets that have props on this date for this league.
  useEffect(() => {
    let live = true;
    setMarket(null);
    getJson('/props/slate?' + addLeagueParam(new URLSearchParams({ summary: '1', date }), league))
      .then(games => {
        if (!live) return;
        const counts = new Map();
        for (const g of Array.isArray(games) ? games : []) {
          for (const m of g.markets || []) counts.set(m.market, (counts.get(m.market) || 0) + m.count);
        }
        const list = [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([m, n]) => ({ market: m, count: n }));
        setMarkets(list);
        setMarket(list[0]?.market || null);
      })
      .catch(() => { if (live) setMarkets([]); });
    return () => { live = false; };
  }, [league, date]);

  // Load every page of rows for this date and market, up to PAGE_SIZE per request.
  useEffect(() => {
    if (!market) { setRows([]); return undefined; }
    const current = ++token.current;
    setLoading(true);
    setError(null);
    setHistory({});
    setSelectedLine({});
    setShown(PAGE_STEP);
    const load = async () => {
      const all = [];
      for (let offset = 0; ; offset += PAGE_SIZE) {
        const params = addLeagueParam(new URLSearchParams({ date, market, limit: String(PAGE_SIZE), offset: String(offset) }), league);
        const page = await getJson('/props?' + params);
        if (!Array.isArray(page)) throw new Error('Props response was not a list');
        all.push(...page);
        if (page.length < PAGE_SIZE) break;
      }
      return all;
    };
    load().then(all => {
      if (current !== token.current) return;
      setRows(groupBoardRows(all));
    }).catch(() => {
      if (current !== token.current) return;
      setRows([]);
      setError('The props board could not be loaded. Try again in a moment.');
    }).finally(() => { if (current === token.current) setLoading(false); });
    return () => { token.current++; };
  }, [league, date, market]);

  // loaded: true once the history request has returned, even if it returned no data.
  const entries = useMemo(() => rows.map(card => {
    const offer = defaultOffer(card);
    const h = offer ? history[historyKey(card, offer.line, offer.source)] : null;
    return { card, offer, history: h?.data ?? null, loaded: !!h };
  }).filter(e => e.offer), [rows, history]);

  // Fetch history for every row in row order, six at a time. Rows are not re-queued when history arrives,
  // so the loop keeps its place. History sorts use whatever has loaded; unloaded rows sort last.
  useEffect(() => {
    let live = true;
    const queue = rows.map(card => ({ card, offer: defaultOffer(card) })).filter(p => p.offer && p.card.playerId);
    (async () => {
      for (let i = 0; i < queue.length; i += HISTORY_BATCH) {
        if (!live) return;
        const batch = queue.slice(i, i + HISTORY_BATCH);
        const results = await Promise.all(batch.map(({ card, offer }) => fetchHistory(card, offer, league, date)));
        if (!live) return;
        setHistory(current => {
          const next = { ...current };
          batch.forEach(({ card, offer }, idx) => { next[historyKey(card, offer.line, offer.source)] = { data: results[idx] }; });
          return next;
        });
      }
    })();
    return () => { live = false; };
  }, [rows, league, date]);

  const sorted = useMemo(() => sortBoardEntries(entries, sort, direction), [entries, sort, direction]);
  const visible = useMemo(() => sorted.slice(0, shown), [sorted, shown]);
  const sortLabel = (SORTS.find(([key]) => key === sort) || SORTS[0])[1];

  const header = (
    <>
      {controls}
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRail} contentContainerStyle={styles.chips}>
        {markets.map(m => (
          <Chip key={m.market} label={`${marketLabel(m.market)} · ${m.count}`} on={market === m.market} onPress={() => setMarket(m.market)} />
        ))}
      </ScrollView>
      <View style={styles.sortRow}>
        <Pressable accessibilityRole="button" accessibilityLabel={`Filter by ${sortLabel}`} onPress={() => setMenuOpen(true)} style={styles.dropdown}>
          <Text style={styles.dropLabel}>Filter by</Text>
          <Text style={styles.dropValue}>{sortLabel} ▾</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={direction === 'asc' ? 'Ascending, tap for descending' : 'Descending, tap for ascending'}
          onPress={() => setDirection(d => (d === 'asc' ? 'desc' : 'asc'))} style={styles.dropdown}>
          <Text style={styles.dropLabel}>Order</Text>
          <Text style={styles.dropValue}>{direction === 'asc' ? 'Ascending ↑' : 'Descending ↓'}</Text>
        </Pressable>
      </View>
      {loading && <ActivityIndicator style={styles.pad} color={tint('#22c55e')} />}
      {error && <Text style={styles.muted}>{error}</Text>}
      {!loading && !error && market && rows.length === 0 && <Text style={styles.muted}>No {marketLabel(market)} props posted for this date.</Text>}
      {!market && !loading && <Text style={styles.muted}>No props posted for this date.</Text>}
    </>
  );

  return (
    <View style={styles.wrap}>
      <Modal transparent visible={menuOpen} animationType="fade" onRequestClose={() => setMenuOpen(false)}>
        <Pressable style={styles.scrim} onPress={() => setMenuOpen(false)}>
          <View style={styles.menu}>
            <Text style={styles.menuTitle}>Filter by</Text>
            {SORTS.map(([key, label]) => (
              <Pressable key={key} accessibilityRole="menuitem" accessibilityState={{ selected: sort === key }}
                onPress={() => { setSort(key); setMenuOpen(false); }} style={styles.menuItem}>
                <Text style={[styles.menuText, sort === key && styles.menuTextOn]}>{label}</Text>
              </Pressable>
            ))}
          </View>
        </Pressable>
      </Modal>

      <FlatList
        ListHeaderComponent={header}
        ListHeaderComponentStyle={styles.header}
        data={visible}
        keyExtractor={e => e.card.key}
        contentContainerStyle={styles.list}
        extraData={[history, selectedLine]}
        onEndReachedThreshold={0.6}
        onEndReached={() => setShown(n => (n < sorted.length ? n + PAGE_STEP : n))}
        renderItem={({ item }) => (
          <BoardCard
            entry={item}
            selectedKey={selectedLine[item.card.key]}
            onSelect={offerKey => setSelectedLine(s => ({ ...s, [item.card.key]: offerKey }))}
            league={league}
            date={date}
          />
        )}
      />
    </View>
  );
}

function BoardCard({ entry, selectedKey, onSelect, league, date }) {
  const styles = useStyles();
  const { card, loaded, history: defaultHistory } = entry;
  const fallback = defaultOffer(card);
  const offer = card.lines.find(o => o.offerKey === selectedKey) || fallback;
  const isDefault = offer.offerKey === fallback.offerKey;

  // Alternate lines have their own history. The default line uses the board's batch history.
  const [alt, setAlt] = useState(null);
  const [lineOpen, setLineOpen] = useState(false);
  useEffect(() => {
    if (isDefault) return undefined;
    let live = true;
    fetchHistory(card, offer, league, date).then(d => { if (live) setAlt({ key: offer.offerKey, data: d }); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [card.key, offer.offerKey, isDefault, league, date]);

  const altReady = alt && alt.key === offer.offerKey;
  const h = isDefault ? defaultHistory : (altReady ? alt.data : null);
  const pending = isDefault ? !loaded : !altReady;

  // One option per distinct line, as the web's line selector does.
  const seen = new Set();
  const options = card.lines.filter(o => (seen.has(o.line) ? false : (seen.add(o.line), true)));
  const pick = isPickem(offer.source);
  const overOdds = realOdds(offer.source, offer.over?.odds);
  const underOdds = realOdds(offer.source, offer.under?.odds);

  const measured = h ? h.games.filter(g => g.hit !== null) : [];
  const conf = measured.length ? confidenceFloor(measured.filter(g => g.hit === true).length, measured.length) : null;
  const projection = h?.projection ?? null;
  const edge = projection === null ? null : projection - offer.line;
  const hasChart = !!h && h.games.length > 0;

  return (
    <View style={styles.card}>
      <View style={styles.top}>
        <View style={styles.nameRow}>
          <Text style={styles.name} numberOfLines={1}>{card.player}</Text>
          {!!card.team && <Text style={styles.team}>{card.team}</Text>}
        </View>
        <Text style={styles.matchup} numberOfLines={1}>{card.away} @ {card.home}</Text>

        <View style={styles.lineRow}>
          {options.length > 1 ? (
            <Pressable accessibilityRole="button" accessibilityLabel={`Line for ${card.player}`} accessibilityState={{ expanded: lineOpen }}
              onPress={() => setLineOpen(v => !v)} style={styles.lineToggle}>
              <Text style={styles.lineValue}>{formatValue(offer.line)}</Text>
              <Text style={styles.caret}>▾</Text>
            </Pressable>
          ) : (
            <Text style={styles.lineValue}>{formatValue(offer.line)}</Text>
          )}
          {pick ? (
            <Text style={styles.pickem}>{"pick'em · no line price"}</Text>
          ) : (
            <>
              <View style={styles.overChip}><Text style={styles.overText}>O {overOdds ?? '—'}</Text></View>
              <View style={styles.underChip}><Text style={styles.underText}>U {underOdds ?? '—'}</Text></View>
            </>
          )}
          <Text style={styles.provider}>{sourceLabel(offer.source)}</Text>
        </View>

        {lineOpen && options.length > 1 && (
          <View style={styles.optionRow}>
            {options.map(o => {
              const on = o.line === offer.line;
              return (
                <Pressable key={o.offerKey} accessibilityRole="button" accessibilityState={{ selected: on }}
                  onPress={() => { onSelect(o.offerKey); setLineOpen(false); }} style={[styles.optionChip, on && styles.optionOn]}>
                  <Text style={[styles.optionText, on && styles.optionTextOn]}>{formatValue(o.line)}</Text>
                </Pressable>
              );
            })}
          </View>
        )}
      </View>

      <View style={styles.evidence}>
        {pending ? (
          <Text style={styles.meta}>Loading history…</Text>
        ) : h ? (
          <>
            <View style={styles.rateRow}>
              <RateChip label="L5" value={h.hit_rate.l5} graded={h.raw?.hit_rate_n?.l5} pushes={h.raw?.hit_rate_pushes?.l5} required={5} />
              <RateChip label="L10" value={h.hit_rate.l10} graded={h.raw?.hit_rate_n?.l10} pushes={h.raw?.hit_rate_pushes?.l10} required={10} />
              <RateChip label="L20" value={h.hit_rate.l20} graded={h.raw?.hit_rate_n?.l20} pushes={h.raw?.hit_rate_pushes?.l20} required={20} />
            </View>
            <View style={styles.statRow}>
              <Stat label="Confidence" value={conf === null ? '—' : pct(conf)} />
              <Stat label="Projection" value={projection === null ? '—' : formatValue(projection)} />
              <Stat label="Edge" value={edge === null ? '—' : edge === 0 ? 'Even' : `${edge > 0 ? 'O' : 'U'} +${Math.abs(edge).toFixed(1)}`} strong={edge !== null && edge !== 0} />
            </View>
          </>
        ) : (
          <Text style={styles.meta}>Model evidence unavailable</Text>
        )}
      </View>

      {!pending && (
        <View style={styles.chartSection}>
          {hasChart ? (
            <NativePropChart data={h.raw} />
          ) : h?.raw?.locked ? (
            // The Pro gate (backend/entitlements.py). No purchase button or link in the app:
            // Pro is bought on the web, and a signed-in Pro account unlocks this chart.
            <Text style={styles.meta}>Full history is part of Legendary Pro. If you have Pro, sign in on Profile with the same email.</Text>
          ) : formApplies(card.league || league, hasChart) ? (
            <RecentForm league={card.league || league} playerId={card.playerId} name={card.player} hasHistory={hasChart} />
          ) : (
            <Text style={styles.meta}>No history yet.</Text>
          )}
        </View>
      )}
    </View>
  );
}

function RateChip({ label, value, graded, pushes, required }) {
  const styles = useStyles();
  const hasSample = pushes !== undefined && graded !== undefined;
  const rate = hasSample && graded + pushes < required ? '—' : pct(value);
  return (
    <View style={styles.rateChip}>
      <Text style={styles.rateText}>{label} <Text style={styles.rateValue}>{rate}</Text></Text>
      {hasSample && (
        <Text style={styles.rateText}>{graded} graded · {pushes} {pushes === 1 ? 'push' : 'pushes'}</Text>
      )}
    </View>
  );
}

function Stat({ label, value, strong }) {
  const styles = useStyles();
  return (
    <Text style={styles.statText}>
      {label} <Text style={[styles.statValue, strong && styles.statStrong]}>{value}</Text>
    </Text>
  );
}

// Loads hit-rate history for one board card's selected line and over side.
async function fetchHistory(card, offer, league, date) {
  if (!offer.over || !card.playerId) return null;
  const params = new URLSearchParams({ player_id: String(card.playerId), market: card.market, line: String(offer.line), side: 'over', league: card.league || league });
  const season = (card.league || league) === 'nba' ? nbaSeasonEndYear(date) : null;
  if (season !== null) params.set('season', String(season));
  try {
    const d = await getJson('/props/history?' + params);
    if (!d || !Array.isArray(d.games)) return null;
    return {
      games: d.games,
      hit_rate: d.hit_rate || { l5: null, l10: null, l20: null, season: null },
      projection: d.projection ?? null,
      raw: d,
    };
  } catch {
    return null;
  }
}

const historyKey = (card, line, source) => `${card.playerId}|${card.market}|${line}|${source}`;
const pct = v => (v === null || v === undefined ? '—' : Math.round(v * 100) + '%');

function Chip({ label, on, onPress }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.chip, on && styles.chipOn]}>
      <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

const useStyles = themedSheet({
  wrap: { flex: 1 },
  pad: { marginTop: 24 },
  chipRail: { flexGrow: 0, flexShrink: 0 },
  sortRow: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingVertical: 6 },
  dropdown: { flex: 1, minHeight: 44, borderRadius: 10, backgroundColor: '#18181b', paddingHorizontal: 12, justifyContent: 'center' },
  dropLabel: { color: '#71717a', fontSize: 10, fontWeight: '700', textTransform: 'uppercase' },
  dropValue: { color: '#e5e5e5', fontSize: 14, fontWeight: '600', marginTop: 2 },
  scrim: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'center', padding: 32 },
  menu: { backgroundColor: '#18181b', borderRadius: 14, padding: 8 },
  menuTitle: { color: '#71717a', fontSize: 11, fontWeight: '700', padding: 10, textTransform: 'uppercase' },
  menuItem: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 12, borderRadius: 10 },
  menuText: { color: '#d4d4d8', fontSize: 15, fontWeight: '600' },
  menuTextOn: { color: '#bbf7d0' },
  chips: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingVertical: 4 },
  chip: { paddingHorizontal: 12, minHeight: 34, justifyContent: 'center', borderRadius: 17, backgroundColor: '#18181b' },
  chipOn: { backgroundColor: '#14532d' },
  chipText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  chipTextOn: { color: '#bbf7d0' },
  muted: { color: '#71717a', fontSize: 12, paddingHorizontal: 16 },

  // List and card: space between cards (space-y-3 on the web), one bordered surface per player.
  header: { marginHorizontal: -16, paddingBottom: 4 },
  list: { paddingHorizontal: 16, paddingBottom: 16, gap: 12 },
  card: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: '#18181b', overflow: 'hidden' },
  top: { padding: 14, gap: 2 },
  nameRow: { flexDirection: 'row', alignItems: 'baseline', gap: 8 },
  name: { color: '#f4f4f5', fontSize: 15, fontWeight: '600', flexShrink: 1 },
  team: { color: '#71717a', fontSize: 12, fontWeight: '600' },
  matchup: { color: '#71717a', fontSize: 12 },

  lineRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 10 },
  lineToggle: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  lineValue: { color: '#ffffff', fontSize: 24, fontWeight: '700', fontVariant: ['tabular-nums'] },
  caret: { color: '#a1a1aa', fontSize: 14 },
  overChip: { borderRadius: 6, borderWidth: StyleSheet.hairlineWidth, borderColor: '#065f46', backgroundColor: 'rgba(6,78,59,0.4)', paddingHorizontal: 8, paddingVertical: 4 },
  overText: { color: '#6ee7b7', fontSize: 12, fontVariant: ['tabular-nums'], fontWeight: '600' },
  underChip: { borderRadius: 6, borderWidth: StyleSheet.hairlineWidth, borderColor: '#3f3f46', backgroundColor: 'rgba(39,39,42,0.7)', paddingHorizontal: 8, paddingVertical: 4 },
  underText: { color: '#d4d4d8', fontSize: 12, fontVariant: ['tabular-nums'], fontWeight: '600' },
  pickem: { color: '#71717a', fontSize: 11 },
  provider: { color: '#52525b', fontSize: 10, textTransform: 'uppercase', letterSpacing: 0.5 },

  optionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  optionChip: { paddingHorizontal: 10, minHeight: 32, justifyContent: 'center', borderRadius: 8, backgroundColor: '#27272a' },
  optionOn: { backgroundColor: '#14532d' },
  optionText: { color: '#e4e4e7', fontSize: 13, fontVariant: ['tabular-nums'], fontWeight: '600' },
  optionTextOn: { color: '#bbf7d0' },

  evidence: { paddingHorizontal: 14, paddingBottom: 12, gap: 8 },
  rateRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  rateChip: { borderRadius: 6, borderWidth: StyleSheet.hairlineWidth, borderColor: '#3f3f46', backgroundColor: 'rgba(39,39,42,0.7)', paddingHorizontal: 8, paddingVertical: 4 },
  rateText: { color: '#a1a1aa', fontSize: 12, fontVariant: ['tabular-nums'] },
  rateValue: { color: '#e4e4e7', fontWeight: '700' },
  statRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  statText: { color: '#71717a', fontSize: 12 },
  statValue: { color: '#e4e4e7', fontWeight: '700', fontVariant: ['tabular-nums'] },
  statStrong: { color: '#6ee7b7' },
  meta: { color: '#71717a', fontSize: 12 },

  // Web: bg-zinc-950/40 over the bg-zinc-900 card, which blends to about #121214.
  chartSection: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', backgroundColor: '#121214', padding: 12 },
});
