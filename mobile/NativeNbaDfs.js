import React, { useContext, useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, View } from 'react-native';
import Storage from 'expo-sqlite/kv-store';
import { Theme, T, Button, Search, Segments, horizontal, content } from './ui';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import {
  ROUTE, SLOTS, TABS, route, previewEnabled, SLATES_PATH, MY_CONTESTS_PATH, poolPath, entryPath, livePath,
  leaderboardPath, draftKey, normalizePool, addBlock, addPlayer, removePlayer, remaining, avgRemaining, salaryUsed,
  openSlots, lineupProblem, cleanDraft, filterPlayers, isLocked, isOut, money, fpts, etTime, etDay, contestTab, dayLabel, matchup,
  statLine, gameLine, reasonLabel, ordinal, outWarning,
} from './nbaDfsRules.cjs';

export const NBA_PREVIEW_ENABLED = previewEnabled(typeof __DEV__ !== 'undefined' && __DEV__, process.env.EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW);
export { ROUTE as NBA_PREVIEW_ROUTE };

// NBA daily fantasy, DraftKings-style classic. Everything comes from the LP API; a lineup belongs to
// this device (X-Device-Id), so no sign-in is needed. An unsaved draft stays on this device.
export function useNbaDfs(enabled) {
  const [device, setDevice] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { if (enabled) getDeviceId().then(setDevice).catch(() => setError('Could not read this device id.')); }, [enabled]);
  return { device, error };
}

function useRemote(path, device, { needsDevice = true, every = 0 } = {}) {
  const [state, setState] = useState({ status: 'loading', data: null, error: null, code: null });
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!path || (needsDevice && !device)) return undefined;
    const controller = new AbortController();
    setState(old => ({ ...old, status: old.data ? 'refreshing' : 'loading' }));
    requestJson(path, { headers: device ? { 'X-Device-Id': device } : {}, signal: controller.signal })
      .then(value => setState({ status: 'ready', data: value, error: null, code: null }))
      .catch(e => { if (!controller.signal.aborted) setState({ status: 'error', data: null, error: e?.message || 'Could not load.', code: e?.status || null }); });
    return () => controller.abort();
  }, [path, device, n]);
  useEffect(() => {
    if (!every) return undefined;
    const id = setInterval(() => setN(x => x + 1), every);
    return () => clearInterval(id);
  }, [every]);
  return { ...state, reload: () => setN(x => x + 1) };
}

const num = { fontVariant: ['tabular-nums'] };
function Top({ heading, subtitle, small }) {
  const c = useContext(Theme);
  return <View style={{ gap: 2 }}><T bold size={small ? 22 : 30}>{heading}</T>{!!subtitle && <T size={13} color={c.muted}>{subtitle}</T>}</View>;
}
const shortTime = iso => etTime(iso).replace(' ET', '');
function Panel({ children, style }) {
  const c = useContext(Theme);
  return <View style={[{ backgroundColor: c.surface, borderRadius: 14, padding: 12, gap: 8 }, style]}>{children}</View>;
}
function Waiting({ state, label }) {
  const c = useContext(Theme);
  if (state.status === 'error') return <><T color={c.live} accessibilityRole="alert">{state.error}</T><Button primary label="Try again" onPress={state.reload} /></>;
  return <T color={c.muted}>Loading {label}…</T>;
}
function Badge({ text, strong }) {
  const c = useContext(Theme);
  return <View style={{ borderRadius: 5, paddingHorizontal: 5, paddingVertical: 1, backgroundColor: strong ? c.live : c.tint }}><T size={11} bold color={strong ? c.bg : c.action}>{text}</T></View>;
}
function Injury({ injury }) {
  if (!injury || !injury.letter) return null;
  return <Badge text={injury.letter} strong={injury.status === 'Out'} />;
}
function Tabs({ value, choose, options }) { return <Segments options={options} value={value} choose={choose} />; }

// --- lobby ------------------------------------------------------------------------------------------
function GameStrip({ games }) {
  const c = useContext(Theme);
  return <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
    {games.map(g => <View key={g.id} style={{ backgroundColor: c.bg, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 6, minWidth: 86 }}>
      <T size={12} bold>{g.away_team} @ {g.home_team}</T>
      <T size={11} color={g.state === 'live' ? c.live : c.muted}>{g.state === 'scheduled' ? etTime(g.start_at)
        : g.state === 'final' ? `Final ${g.away_score}-${g.home_score}` : g.state === 'live' ? `${g.away_score}-${g.home_score} ${g.status || 'Live'}` : g.state}</T>
    </View>)}
  </ScrollView>;
}
function SlateCard({ slate, today, open }) {
  const c = useContext(Theme), started = slate.state !== 'open';
  const status = slate.state === 'open' ? `Starts ${etTime(slate.first_lock)}` : slate.state === 'final' ? 'Final' : 'Live';
  return <Panel style={{ gap: 10 }}>
    <View style={[horizontal, { justifyContent: 'space-between' }]}>
      <View style={{ flex: 1 }}><T bold size={18}>{dayLabel(slate.day, today)}</T>
        <T size={13} color={c.muted}>Classic · {slate.games.length} games · {money(slate.salary_cap)} cap · {slate.entries} {slate.entries === 1 ? 'entry' : 'entries'}</T></View>
      <T bold size={13} color={started && slate.state !== 'final' ? c.live : c.action}>{status}</T>
    </View>
    <GameStrip games={slate.games} />
    {(slate.out_players || []).map(p => <T key={p.player_id} size={13} color={c.live}>{outWarning(p)}</T>)}
    {!started && <Button primary label={slate.entry_id ? 'Edit lineup' : 'Draft team'} onPress={() => open(route('draft', { day: slate.day }))} />}
    {started && slate.entry_id && <Button primary label={slate.state === 'final' ? 'View results' : 'View live'} onPress={() => open(route('live', { day: slate.day }))} />}
    {started && !slate.entry_id && <><T size={13} color={c.muted}>Entries closed at the first tip-off.</T><Button plain label="Leaderboard" onPress={() => open(route('live', { day: slate.day, tab: 'Leaderboard' }))} /></>}
  </Panel>;
}
function Lobby({ record, open }) {
  const c = useContext(Theme);
  const lobby = useRemote(SLATES_PATH, record.device, { every: 60000 });
  const today = lobby.data?.as_of && etDay(lobby.data.as_of);
  return <>
    <Top heading="NBA Daily Fantasy" subtitle="DraftKings-style classic · salaries from recent fantasy points" />
    <Tabs options={['Lobby', 'My Contests']} value="Lobby" choose={v => v === 'My Contests' && open(route('contests'))} />
    {lobby.status === 'loading' || lobby.status === 'error' ? <Waiting state={lobby} label="today's slates" /> : <>
      {!lobby.data.slates.length && <T color={c.muted}>No NBA contest is open right now. Slates open the day before their games.</T>}
      {lobby.data.slates.map(s => <SlateCard key={s.id} slate={s} today={today} open={open} />)}
      {lobby.data.unavailable.map(u => <T key={u.day} size={13} color={c.muted}>{dayLabel(u.day)}: {u.reason === 'started_without_contest' ? 'games started before a contest was posted.' : 'contest not posted yet.'}</T>)}
    </>}
    <Button plain label="Scoring and rules" onPress={() => open(route('rules'))} />
  </>;
}

// --- my contests ------------------------------------------------------------------------------------
function Contests({ record, open, screen }) {
  const c = useContext(Theme), [chosen, setTab] = useState(screen.tab);
  const mine = useRemote(MY_CONTESTS_PATH, record.device, { every: 60000 }), tab = chosen || contestTab(mine.data);
  const rows = mine.data ? mine.data[tab.toLowerCase()] : [];
  return <>
    <Top heading="My Contests" subtitle="NBA Daily Fantasy" />
    <Tabs options={['Lobby', 'My Contests']} value="My Contests" choose={v => v === 'Lobby' && open(route('lobby'))} />
    <Tabs options={['Upcoming', 'Live', 'Completed']} value={tab} choose={setTab} />
    {mine.status === 'loading' || mine.status === 'error' ? <Waiting state={mine} label="your contests" /> : rows.length ? rows.map(r =>
      <Pressable key={r.slate_id} accessibilityRole="button" onPress={() => open(route(tab === 'Upcoming' ? 'draft' : 'live', { day: r.day }))}
        style={[horizontal, { borderTopWidth: 1, borderColor: c.line, paddingVertical: 14 }]}>
        <View style={{ flex: 1, gap: 3 }}><T bold>NBA Classic · {dayLabel(r.day)}</T>
          <T size={13} color={c.muted}>{tab === 'Upcoming' ? `Starts ${etTime(r.first_lock)} · ${r.games} games · ${r.entries} ${r.entries === 1 ? 'entry' : 'entries'}`
            : `${ordinal(r.rank)} of ${r.entries}${tab === 'Live' ? ` · ${r.players_live} live · ${r.players_left} yet to play` : ''}`}</T></View>
        {tab !== 'Upcoming' && <T bold size={18} style={num}>{fpts(r.points)}</T>}
      </Pressable>) : <T color={c.muted}>{tab === 'Upcoming' ? 'No upcoming lineups.' : tab === 'Live' ? 'No live contests.' : 'No completed contests yet.'}</T>}
  </>;
}

// --- draft ------------------------------------------------------------------------------------------
function PlayerRow({ p, picks, pool, original, onAdd }) {
  const c = useContext(Theme);
  const picked = SLOTS.find(s => picks[s] === p.id);
  const block = picked ? null : addBlock(picks, p, pool, { original });
  const out = isOut(p), locked = isLocked(p);
  return <View style={[horizontal, { borderTopWidth: 1, borderColor: c.line, paddingVertical: 10, gap: 8, opacity: locked || (out && !picked) ? 0.5 : 1 }]}>
    <T size={12} bold color={c.muted} style={{ width: 44 }}>{p.position_label}</T>
    <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
      <View style={[horizontal, { gap: 5 }]}><T bold size={14} numberOfLines={1} style={{ flexShrink: 1 }}>{p.name}</T><Injury injury={p.injury} /></View>
      <T size={12} color={out ? c.live : c.muted} numberOfLines={1}>{out ? `Out · ${p.injury.reason || 'NBA injury report'}` : `${p.team} ${matchup(p)} ${locked ? '· Locked' : shortTime(p.start_at)}`}</T>
    </View>
    <T size={13} color={c.muted} style={[num, { width: 38, textAlign: 'right' }]}>{p.fppg == null ? '—' : p.fppg.toFixed(1)}</T>
    <T size={14} bold style={[num, { width: 62, textAlign: 'right' }]} color={!picked && block && block.startsWith('Over the cap') ? c.live : c.fg}>{money(p.salary)}</T>
    {locked || (out && !picked) ? <View style={{ width: 38 }} /> :
      <Pressable accessibilityRole="button" accessibilityLabel={`${picked ? 'Remove' : 'Add'} ${p.name}`} accessibilityState={{ disabled: !picked && !!block }}
        disabled={!picked && !!block} onPress={() => onAdd(p, picked)}
        style={{ width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: picked ? c.action : c.bg, borderWidth: 1, borderColor: c.action, opacity: !picked && block ? 0.35 : 1 }}>
        <T bold size={20} color={picked ? c.on : c.action}>{picked ? '−' : '+'}</T></Pressable>}
  </View>;
}
function LineupList({ picks, pool, original, onRemove }) {
  const c = useContext(Theme);
  return <Panel style={{ gap: 0 }}>{SLOTS.map(s => {
    const p = pool.byId.get(picks[s]), locked = p && original[s] === p.id && isLocked(p);
    return <View key={s} style={[horizontal, { borderTopWidth: s === 'PG' ? 0 : 1, borderColor: c.line, paddingVertical: 9 }]}>
      <T bold size={13} color={c.action} style={{ width: 40 }}>{s}</T>
      <View style={{ flex: 1, minWidth: 0 }}>{p ? <>
        <View style={[horizontal, { gap: 5 }]}><T bold size={14} numberOfLines={1} style={{ flexShrink: 1 }} color={isOut(p) ? c.live : c.fg}>{p.name}</T><Injury injury={p.injury} /></View>
        <T size={12} color={c.muted}>{p.position_label} · {p.team} {matchup(p)}{locked ? ' · Locked' : ''}</T></> : <T size={14} color={c.muted}>Empty</T>}</View>
      <T bold size={14} style={num}>{p ? money(p.salary) : ''}</T>
      {p && !locked ? <Pressable accessibilityRole="button" accessibilityLabel={`Remove ${p.name}`} onPress={() => onRemove(s)} style={{ width: 32, height: 32, alignItems: 'center', justifyContent: 'center' }}><T size={18} color={c.muted}>✕</T></Pressable> : <View style={{ width: 32 }} />}
    </View>;
  })}</Panel>;
}
function Draft({ record, open, screen }) {
  const c = useContext(Theme), d = screen.day;
  const poolReq = useRemote(poolPath(d), record.device, { needsDevice: false });
  const entryReq = useRemote(entryPath(d), record.device);
  const pool = useMemo(() => poolReq.data ? normalizePool(poolReq.data) : null, [poolReq.data]);
  const entry = entryReq.status === 'ready' ? entryReq.data : null;
  const original = entry?.picks || {};
  const [picks, setPicks] = useState(null);
  const [tab, setTab] = useState('All'), [query, setQuery] = useState(''), [view, setView] = useState('Players');
  const [notice, setNotice] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!pool || entryReq.status === 'loading') return;
    if (entry) { setPicks(entry.picks); return; }
    try { setPicks(cleanDraft(JSON.parse(Storage.getItemSync(draftKey(d)) || 'null'), pool)); } catch { setPicks({}); }
  }, [pool, entryReq.status]);
  if (!pool || !picks) return <ScrollView contentContainerStyle={content}><Top heading="Draft team" subtitle={`NBA Classic · ${dayLabel(d)}`} />
    <Waiting state={poolReq.status === 'error' ? poolReq : entryReq.status === 'error' && entryReq.code !== 404 ? entryReq : { status: 'loading' }} label="the player pool" /></ScrollView>;
  const closed = pool.slate.state !== 'open';
  const swapping = closed && !!entry;
  function store(next) {
    setPicks(next);
    if (!entry) try { Storage.setItemSync(draftKey(d), JSON.stringify(next)); } catch { /* the draft still lives on screen */ }
  }
  function onAdd(p, picked) {
    const result = picked ? removePlayer(picks, picked, pool, { original }) : addPlayer(picks, p, pool, { original, slot: SLOTS.includes(tab) ? tab : null });
    if (result.error) { setNotice(result.error); return; }
    setNotice(''); store(result.picks);
  }
  async function enter() {
    const problem = lineupProblem(picks, pool);
    if (problem) { setNotice(problem); setView('Lineup'); return; }
    setBusy(true); setNotice('');
    try {
      await requestJson(entryPath(d), { method: 'PUT', headers: { 'X-Device-Id': record.device }, body: { picks } });
      try { Storage.removeItem?.(draftKey(d)); } catch { /* nothing to clear */ }
      open(closed ? route('live', { day: d }) : route('contests', { tab: 'Upcoming' }));
    } catch (e) { setNotice(e?.message || 'Could not save your lineup. Try again.'); }
    setBusy(false);
  }
  const rows = filterPlayers(pool.players, tab, query).sort((a, b) => isLocked(a) - isLocked(b));
  const left = remaining(picks, pool), filled = SLOTS.length - openSlots(picks);
  return <View style={{ flex: 1 }}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[content, { paddingBottom: 18 }]}>
      <Top small heading={swapping ? 'Late swap' : entry ? 'Edit lineup' : 'Draft team'} subtitle={`NBA Classic · ${dayLabel(d)} · ${pool.slate.games.length} games · ${swapping ? 'each player locks at his tip-off' : `locks ${etTime(pool.slate.first_lock)}`}`} />
      <Panel style={[horizontal, { justifyContent: 'space-between', paddingVertical: 8 }]}>
        <View><T size={11} color={c.muted}>Rem. Salary</T><T bold size={17} style={num} color={left < 0 ? c.live : c.fg}>{money(left)}</T></View>
        <View style={{ alignItems: 'center' }}><T size={11} color={c.muted}>Players</T><T bold size={17} style={num}>{filled}/8</T></View>
        <View style={{ alignItems: 'flex-end' }}><T size={11} color={c.muted}>Avg Rem./Player</T><T bold size={17} style={num} color={left < 0 ? c.live : c.fg}>{money(avgRemaining(picks, pool))}</T></View>
      </Panel>
      {!!notice && <T size={14} color={c.live} accessibilityRole="alert">{notice}</T>}
      {view === 'Players' ? <>
        <Tabs options={TABS} value={tab} choose={setTab} />
        <Search placeholder="Search players or teams" value={query} onChangeText={setQuery} />
        <View style={[horizontal, { gap: 8 }]}><T size={11} bold color={c.muted} style={{ width: 44 }}>POS</T><T size={11} bold color={c.muted} style={{ flex: 1 }}>PLAYER</T>
          <T size={11} bold color={c.muted} style={{ width: 38, textAlign: 'right' }}>FPPG</T><T size={11} bold color={c.muted} style={{ width: 62, textAlign: 'right' }}>SALARY</T><View style={{ width: 38 }} /></View>
        <View>{rows.length ? rows.map(p => <PlayerRow key={p.id} p={p} picks={picks} pool={pool} original={original} onAdd={onAdd} />)
          : <T color={c.muted} style={{ paddingVertical: 12 }}>No players match.</T>}</View>
        <T size={11} color={c.muted}>FPPG: DraftKings points per game over each player's last {pool.salary_basis.recent_games} games played. Salaries were set before this slate opened. O, D, Q, P: NBA official injury report for this game; Out players can't be added.</T>
      </> : <><LineupList picks={picks} pool={pool} original={original} onRemove={s => onAdd(null, s)} />
        {!swapping && <Button plain label="Clear lineup" disabled={busy} onPress={() => { store({}); setNotice(''); }} />}</>}
    </ScrollView>
    <View style={[horizontal, { paddingHorizontal: 20, paddingVertical: 10, borderTopWidth: 1, borderColor: c.line, backgroundColor: c.bg }]}>
      <Button label={view === 'Players' ? `Lineup ${filled}/8` : 'Players'} selected={view !== 'Players'} onPress={() => setView(view === 'Players' ? 'Lineup' : 'Players')} />
      <Button primary style={{ flex: 1 }} disabled={busy} label={busy ? 'Saving…' : swapping ? 'Save swap' : entry ? 'Update lineup' : 'Enter lineup'} onPress={enter} />
    </View>
  </View>;
}

// --- live -------------------------------------------------------------------------------------------
function LiveRow({ s, onSwap }) {
  const c = useContext(Theme), out = s.injury?.status === 'Out';
  const waiting = ['stale', 'missing_stats', 'unknown'].includes(s.state);
  return <View style={{ borderTopWidth: 1, borderColor: c.line, paddingVertical: 10, gap: 3 }}>
    <View style={[horizontal, { gap: 8 }]}>
      <T bold size={12} color={c.action} style={{ width: 36 }}>{s.slot}</T>
      <View style={{ flex: 1, minWidth: 0 }}><View style={[horizontal, { gap: 5 }]}>
        <T bold size={14} numberOfLines={1} style={{ flexShrink: 1 }} color={out ? c.live : c.fg}>{s.name}</T><Injury injury={s.injury} />{s.bonus && <Badge text={s.bonus} />}</View>
        <T size={12} color={s.state === 'live' || waiting ? c.live : c.muted} numberOfLines={1}>{gameLine(s.game)}</T></View>
      <T bold size={18} style={[num, { minWidth: 54, textAlign: 'right' }]} color={s.points == null ? c.muted : c.fg}>{fpts(s.points)}</T>
    </View>
    <View style={[horizontal, { gap: 8 }]}>
      <View style={{ width: 36 }} />
      <T size={12} color={c.muted} style={{ flex: 1 }} numberOfLines={2}>{s.stats ? statLine(s.stats) : s.state === 'scheduled' ? 'Yet to play' : s.label}{s.reason ? ` · ${reasonLabel(s.reason)}` : ''}{s.minutes && s.minutes !== '0' ? ` · ${s.minutes} min` : ''}</T>
      <T size={12} color={c.muted} style={num}>{s.drafted_pct == null ? '' : `${s.drafted_pct}% drafted`}</T>
    </View>
    {s.swap_suggested && <View style={[horizontal, { gap: 8 }]}><View style={{ width: 36 }} /><T size={12} color={c.live} style={{ flex: 1 }}>Out for this game. Swap him before {etTime(s.game.start_at)}.</T><Button plain label="Swap" onPress={onSwap} /></View>}
  </View>;
}
function Live({ record, open, screen }) {
  const c = useContext(Theme), d = screen.day, [tab, setTab] = useState(screen.tab || 'My Lineup');
  const live = useRemote(tab === 'My Lineup' ? livePath(d) : null, record.device, { every: 60000 });
  const board = useRemote(tab === 'Leaderboard' ? leaderboardPath(d) : null, record.device, { every: 60000 });
  const swap = () => open(route('draft', { day: d }));
  return <>
    <Top heading="NBA Classic" subtitle={dayLabel(d)} />
    <Tabs options={['My Lineup', 'Leaderboard']} value={tab} choose={setTab} />
    {tab === 'My Lineup' ? (live.status === 'loading' || live.status === 'error' ? <Waiting state={live} label="your lineup" /> : (() => {
      const v = live.data, final = v.slate.state === 'final';
      return <>
        <Panel style={{ gap: 6 }}>
          <View style={[horizontal, { justifyContent: 'space-between', alignItems: 'flex-end' }]}>
            <View><T size={12} color={c.muted}>{final ? 'Final' : v.slate.state === 'open' ? 'Not started' : 'Live'} · FPTS</T><T bold size={40} style={num}>{fpts(v.points ?? 0)}</T></View>
            <View style={{ alignItems: 'flex-end' }}><T size={12} color={c.muted}>Rank</T><T bold size={26} style={num}>{ordinal(v.rank)}<T size={14} color={c.muted}> of {v.entries}</T></T></View>
          </View>
          <T size={12} color={c.muted}>{v.players_live} playing now · {v.slots.filter(s => s.state === 'scheduled').length} yet to play · {money(v.salary_used)} used</T>
          {v.ranks_withheld && v.slate.state !== 'open' && <T size={12} color={c.live}>{v.ranks_withheld}.</T>}
        </Panel>
        <View style={[horizontal, { gap: 8 }]}><T size={11} bold color={c.muted} style={{ width: 36 }}>POS</T><T size={11} bold color={c.muted} style={{ flex: 1 }}>PLAYER · GAME</T><T size={11} bold color={c.muted}>FPTS</T></View>
        <View>{v.slots.map(s => <LiveRow key={s.slot} s={s} onSwap={swap} />)}</View>
        {!final && v.players_left > 0 && <Button plain label={`Late swap (${v.players_left} not started)`} onPress={swap} />}
        <T size={11} color={c.muted}>Stats from ESPN box scores, read {new Date(v.slate.as_of).toLocaleTimeString('en-US', { timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit' })} ET. Updates every minute.</T>
      </>;
    })()) : (board.status === 'loading' || board.status === 'error' ? <Waiting state={board} label="the leaderboard" /> : <>
      <T size={13} color={c.muted}>{board.data.total} {board.data.total === 1 ? 'entry' : 'entries'}{board.data.ranks_withheld ? ` · ${board.data.ranks_withheld}` : ''}</T>
      <View>{board.data.rows.map(r => <View key={r.entry_id} style={[horizontal, { borderTopWidth: 1, borderColor: c.line, paddingVertical: 12, paddingHorizontal: 8, borderRadius: 8, backgroundColor: r.you ? c.tint : 'transparent' }]}>
        <T bold style={[num, { width: 36 }]}>{r.rank || '—'}</T>
        <View style={{ flex: 1 }}><T bold color={r.you ? c.action : c.fg}>{r.name}{r.you ? ' (you)' : ''}</T>
          <T size={12} color={c.muted}>{r.final ? 'Final' : `${r.players_live} live · ${r.players_left} yet to play`}</T></View>
        <T bold size={16} style={num}>{fpts(r.points)}</T></View>)}</View>
      {board.data.finalized && <T size={12} color={c.muted}>Final standings recorded{board.data.finalized.revision > 1 ? ` (revision ${board.data.finalized.revision}, after a stat correction)` : ''}.</T>}
    </>)}
  </>;
}

function Rules() {
  const c = useContext(Theme);
  const rows = [['Point', '+1'], ['Made 3-pointer', '+0.5'], ['Rebound', '+1.25'], ['Assist', '+1.5'], ['Steal', '+2'], ['Block', '+2'], ['Turnover', '-0.5'], ['Double-double', '+1.5'], ['Triple-double', '+3']];
  return <><Top heading="Scoring and rules" subtitle="NBA Daily Fantasy · Classic" />
    <Panel style={{ gap: 0 }}>{rows.map(([k, v]) => <View key={k} style={[horizontal, { justifyContent: 'space-between', paddingVertical: 8, borderTopWidth: k === 'Point' ? 0 : 1, borderColor: c.line }]}><T>{k}</T><T bold style={num}>{v}</T></View>)}</Panel>
    <T size={14} color={c.muted}>Eight players: PG, SG, SF, PF, C, G (PG or SG), F (SF or PF) and UTIL (anyone), under a $50,000 cap, from at least two games. A triple-double also earns the double-double bonus. You can enter until the first tip-off. After that you can still swap any player whose game hasn't started for one whose game hasn't started. Players listed Out on the NBA's injury report for that game can't be added.</T></>;
}

export default function NativeNbaDfs({ screen, record, open }) {
  const c = useContext(Theme);
  if (!NBA_PREVIEW_ENABLED) return null;
  if (record.error) return <T color={c.live}>{record.error}</T>;
  const props = { screen, record, open };
  switch (screen.stage) {
    case 'draft': return <Draft {...props} />;
    case 'contests': return <Contests {...props} />;
    case 'live': return <Live {...props} />;
    case 'rules': return <Rules />;
    default: return <Lobby {...props} />;
  }
}
