import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { View } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { useAuth } from './AuthContext';
import { Theme, T, Item, Button, horizontal, wrap } from './ui';
import {
  SOURCES, EMPTY, leagueLabel, matchKeyFor, mergePicks, overallRecord, phoneOnlyPicks,
  pickState, sideForTeam, stateLabel, teamForSide, liveText, finalText, lockText,
} from './pickRecord.cjs';
import { competitions } from './competitions.cjs';
import { logEvent } from './participation';
import { syncReminders } from './pickReminders';
import { track } from './discoveryEvents';
import { leagueOfFeed } from './discovery.cjs';

// The leagues whose next games Play offers to pick, and whose slates feed the competition list.
export const PICK_SLATE_LEAGUES = ['nba', 'nhl', 'nfl', 'ncaaf'];
const SLATE_LABELS = { nba: 'NBA', nhl: 'NHL', nfl: 'NFL', ncaaf: 'College football' };

// One shared copy of the person's picks and competitions for Home, Play, Profile and the game
// page. The server locks and grades; this loads, sends new picks and reloads.
const Context = createContext(null);

function useOptionalAuth() {
  try { return useAuth(); } catch { return { status: 'signedOut', token: null }; }
}

export function PickRecordProvider({ phonePicks, dfsEnabled = false, children }) {
  const [state, setState] = useState({ status: 'loading', picks: [], failed: [], account: false });
  const [contests, setContests] = useState({ lobby: null, mine: null, slates: [], cohort: 'off' });
  const auth = useOptionalAuth();
  const token = auth.status === 'signedIn' ? auth.token : null;
  const sentPhonePicks = useRef(false);
  const claimedFor = useRef(null);
  const latest = useRef(0);

  const headers = useCallback(async () => {
    const deviceId = await getDeviceId();
    return token ? { 'X-Device-Id': deviceId, Authorization: 'Bearer ' + token } : { 'X-Device-Id': deviceId };
  }, [token]);

  const reload = useCallback(async () => {
    const ticket = ++latest.current;
    let h;
    try { h = await headers(); }
    catch { setState(old => ({ ...old, status: 'error' })); return; }
    // After sign-in, attach this phone's guest picks to the account once.
    if (token && claimedFor.current !== token) {
      claimedFor.current = token;
      await requestJson('/sports/picks/claim', { method: 'POST', headers: h }).catch(() => {});
      // Next-goal picks, earned cards and packs follow the account too.
      await requestJson('/collectibles/claim', { method: 'POST', headers: h }).catch(() => {});
    }
    const results = await Promise.allSettled(SOURCES.map(source => requestJson(source.path, { headers: h })));
    if (ticket !== latest.current) return;
    const bodies = {}, failed = [];
    results.forEach((result, i) => {
      if (result.status === 'fulfilled') bodies[SOURCES[i].id] = result.value;
      else failed.push(SOURCES[i].id);
    });
    const picks = mergePicks(bodies);
    setState({ status: failed.length === SOURCES.length ? 'error' : 'ready', picks, failed, account: !!bodies.sports?.account });
    syncReminders(picks).catch(() => {});

    // Competitions: tonight's pick slates, and NBA fantasy where this build shows it.
    const [slateRes, lobbyRes, mineRes, cohortRes] = await Promise.allSettled([
      requestJson('/sports/predict?leagues=' + PICK_SLATE_LEAGUES.join(',')),
      dfsEnabled ? requestJson('/nba/dfs/slates', { headers: h }) : Promise.resolve(null),
      dfsEnabled ? requestJson('/nba/dfs/my-contests', { headers: h }) : Promise.resolve(null),
      requestJson('/participation/cohort', { headers: h }),
    ]);
    if (ticket !== latest.current) return;
    const matches = slateRes.status === 'fulfilled' ? slateRes.value?.matches || [] : [];
    const slates = PICK_SLATE_LEAGUES.map(league => ({
      league, label: SLATE_LABELS[league], matches: matches.filter(m => m.league === league),
    }));
    setContests({
      lobby: lobbyRes.status === 'fulfilled' ? lobbyRes.value : null,
      lobbyFailed: dfsEnabled && lobbyRes.status !== 'fulfilled',
      mine: mineRes.status === 'fulfilled' ? mineRes.value : null,
      slates,
      cohort: cohortRes.status === 'fulfilled' ? cohortRes.value?.cohort || 'off' : 'off',
    });

    // Picks the older app saved only on this phone: send the ones for games that have not
    // started yet, once, so they get graded too. The server refuses anything already locked.
    if (!sentPhonePicks.current && failed.indexOf('sports') === -1) {
      sentPhonePicks.current = true;
      const { send } = phoneOnlyPicks(phonePicks, picks);
      if (send.length) {
        await Promise.allSettled(send.map(entry => requestJson('/sports/picks', {
          method: 'POST', headers: h,
          body: { league: entry.game.league, matchKey: matchKeyFor(entry.game), side: sideForTeam(entry.game, entry.team) },
        })));
        reload();
      }
    }
  }, [phonePicks, headers, token, dfsEnabled]);

  useEffect(() => { reload(); }, [token]); // eslint-disable-line react-hooks/exhaustive-deps

  const choose = useCallback(async (game, team) => {
    const side = sideForTeam(game, team), matchKey = matchKeyFor(game);
    if (!side || !matchKey) throw new Error('This game cannot take a pick.');
    const h = await headers();
    try {
      await requestJson('/sports/picks', { method: 'POST', headers: h, body: { league: game.league, matchKey, side } });
    } catch (error) {
      if (error.status === 404) throw new Error('Picks for this game open on its game day.');
      if (error.status === 409) throw new Error('Picks are closed for this game.');
      throw new Error('Your pick was not saved. Try again.');
    }
    logEvent('pick_made', 'game');
    // Interest in the matchup for suggestions. Neither side establishes loyalty, so only the
    // sport is kept: never the side, the teams or anything about stakes.
    track({ action: 'pick', sport: leagueOfFeed(game.league)?.sport || null, surface: 'pick', content: String(matchKey).slice(0, 80) });
    await reload();
  }, [reload, headers]);

  const value = useMemo(() => {
    const items = competitions({
      lobby: contests.lobby, contests: contests.mine, slates: contests.slates, picks: state.picks,
    });
    return {
      ...state,
      record: state.status === 'ready' ? overallRecord(state.picks) : EMPTY,
      items,
      lobbyFailed: !!contests.lobbyFailed,
      myContests: contests.mine,
      cohort: contests.cohort,
      dfsEnabled,
      reload,
      headers,
      choose,
    };
  }, [state, contests, reload, choose, dfsEnabled, headers]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function usePickRecord() {
  return useContext(Context) || { status: 'loading', picks: [], failed: [], items: [], record: EMPTY, cohort: 'off', reload: () => {}, choose: async () => {} };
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
      subtitle={[`${leagueLabel(pick.league)}${pick.title ? ' · ' + pick.title : ''} · ${pick.teamA} vs ${pick.teamB} · ${when(pick.lockAt)}`,
        liveText(pick) || finalText(pick)].filter(Boolean).join('\n')}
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
        {!!(liveText(pick) || finalText(pick)) && <T color={c.muted}>{liveText(pick) || finalText(pick)}</T>}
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
          ? "Saved: " + chosen + ". You can change it until the game starts."
          : "Pick the winner. The result goes on your record."}
      </T>
      <T bold size={14} color={c.action}>{lockText(game.time)} · rules: one pick per game, graded after the final</T>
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
