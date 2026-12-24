import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { View } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { Theme, T, Item, Button, horizontal, wrap } from './ui';
import {
  SOURCES, EMPTY, leagueLabel, matchKeyFor, mergePicks, overallRecord, phoneOnlyPicks,
  pickState, sideForTeam, stateLabel, teamForSide,
} from './pickRecord.cjs';

// One shared copy of the person's picks for Home, Play, Profile and the game screen. The
// server locks and grades picks; this loads them, sends new ones and reloads.
const Context = createContext(null);

export function PickRecordProvider({ phonePicks, children }) {
  const [state, setState] = useState({ status: 'loading', picks: [], failed: [] });
  const sentPhonePicks = useRef(false);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    let deviceId;
    try { deviceId = await getDeviceId(); }
    catch { setState(old => ({ ...old, status: 'error' })); return; }
    const results = await Promise.allSettled(SOURCES.map(source =>
      requestJson(source.path, { headers: { 'X-Device-Id': deviceId } })));
    if (ticket !== latest.current) return;
    const bodies = {}, failed = [];
    results.forEach((result, i) => {
      if (result.status === 'fulfilled') bodies[SOURCES[i].id] = result.value;
      else failed.push(SOURCES[i].id);
    });
    const picks = mergePicks(bodies);
    setState({ status: failed.length === SOURCES.length ? 'error' : 'ready', picks, failed });

    // Picks the older app saved only on this phone: send the ones for games that have not
    // started yet, once, so they get graded too. The server refuses anything already locked.
    if (!sentPhonePicks.current && failed.indexOf('sports') === -1) {
      sentPhonePicks.current = true;
      const { send } = phoneOnlyPicks(phonePicks, picks);
      if (send.length) {
        await Promise.allSettled(send.map(entry => requestJson('/sports/picks', {
          method: 'POST', headers: { 'X-Device-Id': deviceId },
          body: { league: entry.game.league, matchKey: matchKeyFor(entry.game), side: sideForTeam(entry.game, entry.team) },
        })));
        reload();
      }
    }
  }, [phonePicks]);

  useEffect(() => { reload(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const choose = useCallback(async (game, team) => {
    const side = sideForTeam(game, team), matchKey = matchKeyFor(game);
    if (!side || !matchKey) throw new Error('This game cannot take a pick.');
    const deviceId = await getDeviceId();
    try {
      await requestJson('/sports/picks', { method: 'POST', headers: { 'X-Device-Id': deviceId }, body: { league: game.league, matchKey, side } });
    } catch (error) {
      if (error.status === 404) throw new Error('Picks for this game open on its game day.');
      if (error.status === 409) throw new Error('Picks are closed for this game.');
      throw new Error('Your pick was not saved. Try again.');
    }
    await reload();
  }, [reload]);

  const value = useMemo(() => ({
    ...state,
    record: state.status === 'ready' ? overallRecord(state.picks) : EMPTY,
    reload,
    choose,
  }), [state, reload, choose]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function usePickRecord() {
  return useContext(Context) || { status: 'loading', picks: [], failed: [], record: EMPTY, reload: () => {}, choose: async () => {} };
}

// Reload when a screen comes into view, so a result graded while the app was open shows up.
export function useReloadWhenActive(active) {
  const { reload } = usePickRecord();
  const was = useRef(active);
  useEffect(() => {
    if (active && !was.current) reload();
    was.current = active;
  }, [active, reload]);
}

function stateColor(state, c) {
  if (state === 'won') return c.action;
  if (state === 'lost') return c.live;
  return c.muted;
}

export function PickState({ pick, now = Date.now() }) {
  const c = useContext(Theme);
  const state = pickState(pick, now);
  return <T bold size={14} color={stateColor(state, c)}>{stateLabel(state)}</T>;
}

const when = time => (Number.isFinite(time)
  ? new Date(time).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })
  : 'Date to be announced');

export function PickRow({ pick, now }) {
  const chosen = teamForSide(pick);
  return (
    <Item
      title={chosen ? `${chosen}` : `${pick.teamA} vs ${pick.teamB}`}
      subtitle={`${leagueLabel(pick.league)}${pick.title ? ' · ' + pick.title : ''} · ${pick.teamA} vs ${pick.teamB} · ${when(pick.lockAt)}`}
      trailing={<PickState pick={pick} now={now} />}
    />
  );
}

export function RecordNumbers({ record }) {
  const c = useContext(Theme);
  const cells = [['Wins', record.wins], ['Losses', record.losses]];
  if (record.voids) cells.push(['No result', record.voids]);
  return (
    <View style={[horizontal, { gap: 28 }]}>
      {cells.map(([label, value]) => (
        <View key={label}>
          <T bold size={30}>{value}</T>
          <T size={13} color={c.muted}>{label}</T>
        </View>
      ))}
    </View>
  );
}

// Leagues whose games take a pick through /api/sports/picks (the server's own list).
const PICK_LEAGUES = new Set(['nfl', 'nba', 'ncaaf', 'nhl', 'mlb', 'mls', 'lcup', 'wc', 'atp', 'wta']);

// The pick on the game detail page: Who wins? before tip-off, Your pick and its result after.
export function GamePick({ game }) {
  const c = useContext(Theme);
  const record = usePickRecord();
  const [saving, setSaving] = useState(null);
  const [notice, setNotice] = useState("");
  if (!PICK_LEAGUES.has(game.league)) return null;
  const key = matchKeyFor(game);
  const pick = record.picks.find((x) => x.key === key);
  const chosen = pick && teamForSide(pick);
  const upcoming = game.state === "Scheduled" && !game.dayOnly && game.time > Date.now();
  if (!upcoming && !pick) return null;
  if (!upcoming)
    return (
      <View style={{ gap: 6 }}>
        <T size={22} bold>Your pick</T>
        <View style={horizontal}>
          <T size={18} bold style={{ flex: 1 }}>{chosen}</T>
          <PickState pick={pick} />
        </View>
      </View>
    );
  const choose = async (team) => {
    if (Date.now() >= game.time) return setNotice("Picks are closed for this game.");
    setSaving(team);
    setNotice("");
    try {
      await record.choose(game, team);
    } catch (error) {
      setNotice(error.message);
    } finally {
      setSaving(null);
    }
  };
  return (
    <View style={{ gap: 8 }}>
      <T size={22} bold>Who wins?</T>
      <T color={c.muted}>
        {chosen
          ? "You picked " + chosen + ". You can change it until the game starts."
          : "Your pick locks when the game starts. The result goes on your record."}
      </T>
      <View style={wrap}>
        {game.teams.map((team) => (
          <Button
            key={team}
            label={saving === team ? "Saving…" : team}
            selected={chosen === team}
            onPress={() => !saving && choose(team)}
          />
        ))}
      </View>
      {!!notice && <T color={c.live}>{notice}</T>}
    </View>
  );
}
