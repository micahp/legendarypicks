import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { requestJson } from './apiClient.cjs';
import CompetitionPanel from './CompetitionPanel';
import TeamLogo from './TeamLogo';
import { CFP_ROUNDS, CFP_POINTS, cfpDraw, participants, validate, select, modelBracket } from './bracketEngine.cjs';
import { themedSheet, useTint } from './themed';

// Native CFB Bracket Challenge (the 2026 CFP bracket). Mirrors pages/brackets/index.tsx:
// pick the 11 games, fill from seeds or the model, and compete through an account.
// Not ported yet: team scouting reports and the path-to-victory scenario analysis.
const BASE = '/brackets/cfp-2026';
const pct = value => (value === null || value === undefined ? '—' : (value * 100).toFixed(1) + '%');
const when = value => {
  const time = value ? Date.parse(value) : NaN;
  return Number.isFinite(time) ? new Date(time).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : null;
};

export default function NativeBracket() {
  const styles = useStyles();
  const tint = useTint();
  const [tournament, setTournament] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(null);
  const [proj, setProj] = useState(null);
  const [viewProjected, setViewProjected] = useState(false);
  const [viewOfficial, setViewOfficial] = useState(false);
  const [picks, setPicks] = useState({});
  const [readyKey, setReadyKey] = useState('');
  const [round, setRound] = useState(0);
  const [notice, setNotice] = useState(null);
  const [revision, setRevision] = useState(0);

  // Poll the tournament every 30 seconds, like the web page.
  useEffect(() => {
    let live = true;
    const load = async () => {
      try {
        const data = await requestJson(BASE);
        if (!live) return;
        setTournament(data);
        setError(null);
        if (data.state === 'official' && data.projectedAvailable) {
          requestJson(BASE + '/projected').then(p => live && setProj(p)).catch(() => {});
        } else {
          setProj(null);
        }
      } catch (loadError) {
        if (live) setError(loadError.status === 404 ? 'The bracket challenge is not available in the app yet.' : (loadError.message || 'Bracket unavailable.'));
      } finally {
        if (live) setLoaded(true);
      }
    };
    load();
    const timer = setInterval(load, 30000);
    return () => { live = false; clearInterval(timer); };
  }, [revision]);

  const active = viewProjected && proj ? proj : (tournament && tournament.state !== 'awaiting_field' ? tournament : null);
  const teamsKey = active ? active.teams.map(t => t.id + ':' + t.seed).join(',') : '';
  const draw = useMemo(() => {
    if (!active) return [];
    try {
      return cfpDraw(active.teams);
    } catch (drawError) {
      return [];
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active?.id, teamsKey]);
  const by = useMemo(() => Object.fromEntries((active?.teams || []).map(t => [t.id, t])), [active?.id, teamsKey]);
  const key = active ? `lp-bracket:${active.id}:${active.teams.map(t => t.id).join(',')}` : '';
  const official = active?.state === 'official';
  const locked = official && !active.entriesOpen;
  const ready = !!key && readyKey === key;
  const editable = ready && !locked && !viewOfficial;
  const model = active?.model;
  const probability = (g, a, b) => {
    const p = model?.probabilities;
    if (!p) return undefined;
    const direct = p[`${g.id}|${a}|${b}`];
    if (direct !== undefined) return direct;
    const reverse = p[`${g.id}|${b}|${a}`];
    return reverse === undefined ? undefined : 1 - reverse;
  };
  const complete = draw.length > 0 && Object.keys(picks).length === draw.length;
  const results = active?.results || {};
  const shown = viewOfficial ? results : picks;

  // Restore the local bracket draft.
  useEffect(() => {
    if (!key || !active) return;
    let cancelled = false;
    (async () => {
      let restored = {};
      try {
        const saved = JSON.parse((await AsyncStorage.getItem(key)) || '{}');
        validate(cfpDraw(active.teams), saved);
        restored = saved;
      } catch {
        setNotice('Draft could not be restored.');
      }
      if (cancelled) return;
      setPicks(restored);
      setReadyKey(key);
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    if (!key || readyKey !== key) return;
    AsyncStorage.setItem(key, JSON.stringify(picks)).catch(() => setNotice('Local draft saving unavailable.'));
  }, [key, readyKey, picks]);

  const choose = (gameId, team) => {
    try {
      setPicks(old => select(draw, old, gameId, team));
      setNotice(null);
    } catch (pickError) {
      setNotice(pickError.message);
    }
  };
  const fillHigher = () => {
    try {
      setPicks(modelBracket(draw, (_, a, b) => (by[a].seed < by[b].seed ? 1 : 0)));
    } catch (fillError) {
      setNotice(fillError.message);
    }
  };
  const fillModel = () => {
    try {
      setPicks(modelBracket(draw, probability));
    } catch (fillError) {
      setNotice(fillError.message);
    }
  };

  const roundGames = draw.filter(g => g.round === round);
  const name = id => (id && by[id] ? by[id].name : 'Winner TBD');

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <View style={styles.card}>
        <Text style={styles.kicker}>NCAAF · POSTSEASON</Text>
        <Text style={styles.title}>Bracket Challenge</Text>
        <Text style={styles.message}>2026–27 College Football Playoff</Text>
      </View>

      {notice && <Text style={styles.warn}>{notice}</Text>}
      {!loaded && <ActivityIndicator color={tint('#22c55e')} />}

      {loaded && !active && (
        <View style={styles.card}>
          {error
            ? <Text style={styles.message}>{error}</Text>
            : <Text style={styles.message}>The projected bracket publishes with each CFP ranking release; official competition opens when the verified field is published.</Text>}
          <Pressable accessibilityRole="button" onPress={() => setRevision(x => x + 1)} style={styles.touch}>
            <Text style={styles.link}>Try again</Text>
          </Pressable>
        </View>
      )}

      {active && (
        <>
          {active.state === 'projected' && (
            <View style={styles.card}>
              <Text style={styles.kicker}>PROJECTED BRACKET</Text>
              <Text style={styles.message}>Preliminary draft only. Picks are saved on this phone and are not competition entries.</Text>
            </View>
          )}
          <Text style={styles.message}>
            {official
              ? (locked ? 'Entries locked' : `Locks ${when(active.lockAt) || 'soon'}`)
              : active.state === 'projected' ? 'Projected field · no submission or forecasts' : 'Practice only · no official teams, submissions or forecasts'}
          </Text>

          <View style={styles.row}>
            {proj && official && (
              <Toggle label={viewProjected ? 'View official field' : 'View projected draft'} on={viewProjected} onPress={() => setViewProjected(v => !v)} />
            )}
            {official && (
              <Toggle label={viewOfficial ? 'View my bracket' : 'View official bracket'} on={viewOfficial} onPress={() => setViewOfficial(v => !v)} />
            )}
          </View>

          <View style={styles.card}>
            <Text style={styles.message}>{Object.keys(picks).length} / {draw.length || 11} picks</Text>
            <View style={styles.bar}><View style={[styles.barFill, { width: `${(Object.keys(picks).length / (draw.length || 11)) * 100}%` }]} /></View>
            <View style={styles.row}>
              <Action label="Fill higher seeds" disabled={!editable} onPress={fillHigher} />
              {model && <Action label="Fill model picks" disabled={!editable} onPress={fillModel} />}
              <Action label="Reset" disabled={!editable} onPress={() => setPicks({})} />
            </View>
          </View>

          <View style={styles.chips}>
            {CFP_ROUNDS.map((label, index) => (
              <Pressable key={label} accessibilityRole="button" accessibilityState={{ selected: round === index }}
                onPress={() => setRound(index)} style={[styles.chip, round === index && styles.chipOn]}>
                <Text style={[styles.chipText, round === index && styles.chipTextOn]}>{label} · {CFP_POINTS[index]} pts</Text>
              </Pressable>
            ))}
          </View>

          {roundGames.map(game => {
            const pair = participants(game, shown);
            const won = results[game.id];
            return (
              <View key={game.id} style={styles.card}>
                {pair.map((teamId, j) => {
                  const team = teamId ? by[teamId] : null;
                  const picked = shown[game.id] === teamId && !!teamId;
                  const pickable = editable && pair.every(Boolean) && !!teamId;
                  return (
                    <Pressable key={j} accessibilityRole="button" accessibilityState={{ selected: picked, disabled: !pickable }}
                      disabled={!pickable} onPress={() => choose(game.id, teamId)}
                      style={[styles.team, picked && styles.teamOn, !pickable && styles.disabled]}>
                      {team
                        ? <>
                            <View style={styles.teamHeading}>
                              <TeamLogo league="ncaaf" team={team} />
                              <Text style={[styles.teamName, picked && styles.teamNameOn]}>{team.seed} {team.name}</Text>
                            </View>
                            <Text style={styles.faint}>{team.record || ''}{team.committeeRank ? ` · No. ${team.committeeRank}` : ''}{won === teamId ? ' · Won' : ''}</Text>
                          </>
                        : <Text style={styles.faint}>Winner of an earlier game</Text>}
                    </Pressable>
                  );
                })}
                {won && <Text style={styles.faint}>Actual winner: {name(won)}</Text>}
              </View>
            );
          })}

          {official && ready && !viewProjected && <CompetitionPanel key={active.id}
            tournamentId={active.id} teams={active.teams} picks={picks} setPicks={setPicks} complete={complete} locked={locked} />}


        </>
      )}
    </ScrollView>
  );
}

function Action({ label, onPress, disabled }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }} disabled={!!disabled}
      onPress={onPress} style={[styles.action, disabled && styles.disabled]}>
      <Text style={styles.actionText}>{label}</Text>
    </Pressable>
  );
}

function Toggle({ label, on, onPress }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.action, on && styles.chipOn]}>
      <Text style={styles.actionText}>{label}</Text>
    </Pressable>
  );
}

function Chip({ label, on, onPress }) {
  const styles = useStyles();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.chip, on && styles.chipOn]}>
      <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

const useStyles = themedSheet({
  page: { padding: 16, gap: 12 },
  card: { backgroundColor: '#18181b', borderRadius: 12, padding: 14, gap: 10 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  kicker: { color: '#4ade80', fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  title: { color: '#e5e5e5', fontSize: 24, fontWeight: '700' },
  player: { color: '#e5e5e5', fontSize: 16, fontWeight: '700' },
  teamHeading: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  teamName: { color: '#e5e5e5', fontSize: 15, fontWeight: '600', flexShrink: 1 },
  teamNameOn: { color: '#bbf7d0' },
  message: { color: '#9ca3af', fontSize: 14 },
  faint: { color: '#71717a', fontSize: 12 },
  link: { color: '#22c55e', fontSize: 15, fontWeight: '600' },
  streakWin: { color: '#4ade80', fontSize: 14, fontWeight: '700' },
  warn: { color: '#fbbf24', backgroundColor: '#2a2010', borderRadius: 10, padding: 10, fontSize: 13 },
  touch: { minHeight: 44, justifyContent: 'center' },
  bar: { height: 6, borderRadius: 3, backgroundColor: '#27272a', overflow: 'hidden' },
  barFill: { height: 6, backgroundColor: '#22c55e' },
  action: { minHeight: 40, paddingHorizontal: 12, justifyContent: 'center', borderRadius: 8, borderWidth: 1, borderColor: '#3f3f46', backgroundColor: '#27272a' },
  actionText: { color: '#d4d4d8', fontSize: 14, fontWeight: '600' },
  chip: { paddingHorizontal: 12, minHeight: 36, justifyContent: 'center', borderRadius: 18, backgroundColor: '#18181b', borderWidth: 1, borderColor: '#27272a' },
  chipOn: { backgroundColor: '#14532d', borderColor: '#22c55e' },
  chipText: { color: '#a1a1aa', fontSize: 13, fontWeight: '600' },
  chipTextOn: { color: '#bbf7d0' },
  team: { borderRadius: 10, borderWidth: 1, borderColor: '#3f3f46', backgroundColor: '#27272a', padding: 12, gap: 4 },
  teamOn: { borderColor: '#22c55e', backgroundColor: '#14532d' },
  input: { borderWidth: 1, borderColor: '#3f3f46', borderRadius: 8, padding: 10, color: '#e5e5e5', backgroundColor: '#0a0a0b' },
  disabled: { opacity: 0.5 },
});
