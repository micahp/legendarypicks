import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { requestJson } from './apiClient.cjs';
import { randomId } from './deviceId';
import { CFP_ROUNDS, CFP_POINTS, cfpDraw, participants, validate, select, modelBracket } from './bracketEngine.cjs';

// Native CFB Bracket Challenge (the 2026 CFP bracket). Mirrors pages/brackets/index.tsx:
// pick the 11 games, fill from seeds or the model, submit an entry, pick a pool, read the leaderboard.
// Not ported yet: team scouting reports and the path-to-victory scenario analysis.
const BASE = '/brackets/cfp-2026';
const pct = value => (value === null || value === undefined ? '—' : (value * 100).toFixed(1) + '%');
const when = value => {
  const time = value ? Date.parse(value) : NaN;
  return Number.isFinite(time) ? new Date(time).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : null;
};

export default function NativeBracket() {
  const [tournament, setTournament] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(null);
  const [proj, setProj] = useState(null);
  const [viewProjected, setViewProjected] = useState(false);
  const [viewOfficial, setViewOfficial] = useState(false);
  const [picks, setPicks] = useState({});
  const [readyKey, setReadyKey] = useState('');
  const [round, setRound] = useState(0);
  const [groups, setGroups] = useState([]);
  const [group, setGroup] = useState('');
  const [groupName, setGroupName] = useState('');
  const [privateGroup, setPrivateGroup] = useState(true);
  const [alias, setAlias] = useState('');
  const [entry, setEntry] = useState('');
  const [board, setBoard] = useState(null);
  const [busy, setBusy] = useState(false);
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
        if (data.state === 'official') {
          requestJson(BASE + '/groups').then(list => live && setGroups(Array.isArray(list) ? list : [])).catch(() => {});
        }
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
  const editable = ready && !locked && !entry && !busy && !viewOfficial;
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

  // Restore this bracket's saved draft and any submitted entry for it.
  useEffect(() => {
    if (!key || !active) return;
    let cancelled = false;
    (async () => {
      let restored = {};
      let savedEntry = '';
      try {
        const saved = JSON.parse((await AsyncStorage.getItem(key)) || '{}');
        validate(cfpDraw(active.teams), saved);
        restored = saved;
      } catch {
        setNotice('Draft could not be restored.');
      }
      try {
        savedEntry = (await AsyncStorage.getItem(key + ':entry')) || '';
      } catch {
        savedEntry = '';
      }
      if (cancelled) return;
      setPicks(restored);
      setEntry(savedEntry);
      setReadyKey(key);
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    if (!key || readyKey !== key) return;
    AsyncStorage.setItem(key, JSON.stringify(picks)).catch(() => setNotice('Local draft saving unavailable.'));
  }, [key, readyKey, picks]);

  // Leaderboard for the chosen pool, once the field is official.
  useEffect(() => {
    if (!official) { setBoard(null); return undefined; }
    let live = true;
    const params = new URLSearchParams();
    if (group) params.set('group', group);
    if (entry) params.set('entry', entry);
    const get = () => requestJson(BASE + '/leaderboard?' + params).then(x => live && setBoard(x)).catch(e => {
      if (live) { setBoard(null); setNotice(e.message); }
    });
    get();
    const timer = setInterval(get, 30000);
    return () => { live = false; clearInterval(timer); };
  }, [official, group, entry, revision]);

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

  const submit = async () => {
    setBusy(true);
    setNotice(null);
    try {
      validate(draw, picks, true);
      const body = { name: alias.trim(), picks, group: group || null };
      // Same request ID for the same bracket and name, so a retry cannot create a second entry.
      const requestKey = key + ':submission:' + JSON.stringify(body);
      let requestId = await AsyncStorage.getItem(requestKey);
      if (!requestId) {
        requestId = randomId();
        await AsyncStorage.setItem(requestKey, requestId);
      }
      const created = await requestJson(BASE + '/entries', { method: 'POST', body: { ...body, requestId } });
      setEntry(created.id);
      await AsyncStorage.setItem(key + ':entry', created.id);
    } catch (submitError) {
      setNotice(submitError.message);
    } finally {
      setBusy(false);
    }
  };

  const createGroup = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const created = await requestJson(BASE + '/groups', { method: 'POST', body: { name: groupName, private: privateGroup } });
      setGroup(created.id);
      setGroupName('');
      setGroups(await requestJson(BASE + '/groups'));
    } catch (groupError) {
      setNotice(groupError.message);
    } finally {
      setBusy(false);
    }
  };

  const newEntry = async () => {
    setEntry('');
    await AsyncStorage.removeItem(key + ':entry').catch(() => {});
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
      {!loaded && <ActivityIndicator color="#22c55e" />}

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
              {entry ? <Action label="New entry" onPress={newEntry} /> : null}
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
                            <Text style={[styles.teamName, picked && styles.teamNameOn]}>{team.seed} {team.name}</Text>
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

          {official && (
            <View style={styles.card}>
              <Text style={styles.player}>Competition</Text>
              {!locked && active.writesEnabled ? (
                <>
                  <View style={styles.chips}>
                    <Chip label="Global challenge" on={!group} onPress={() => setGroup('')} />
                    {groups.map(g => <Chip key={g.id} label={g.name} on={group === g.id} onPress={() => setGroup(g.id)} />)}
                  </View>
                  <TextInput value={groupName} onChangeText={setGroupName} placeholder="New group name" placeholderTextColor="#52525b" maxLength={60} style={styles.input} />
                  <View style={styles.row}>
                    <Chip label={privateGroup ? 'Unlisted (invite only)' : 'Listed'} on={privateGroup} onPress={() => setPrivateGroup(v => !v)} />
                    <Action label="Create group" disabled={busy || !groupName.trim()} onPress={createGroup} />
                  </View>
                  <TextInput value={alias} onChangeText={setAlias} placeholder="Display name" placeholderTextColor="#52525b" maxLength={40} style={styles.input} />
                  <Action label="Submit bracket" disabled={!complete || !alias.trim() || !editable} onPress={submit} />
                  <Text style={styles.faint}>No account. Submitted entries are final; names are not verified. Picks are hidden until lock.</Text>
                </>
              ) : (
                <Text style={styles.message}>{active.writesEnabled ? 'Entries are locked.' : 'Anonymous submissions are not enabled.'}</Text>
              )}
              {entry ? <Text style={styles.streakWin}>Entry submitted. Picks are revealed at lock.</Text> : null}
            </View>
          )}

          {board && (
            <View style={styles.card}>
              <Text style={styles.player}>{board.group?.name || 'Global'} leaderboard</Text>
              <Text style={styles.message}>{board.entryCount} entries · {board.locked ? `${board.perfectCount} perfect` : 'Picks revealed at lock'}</Text>
              {(board.standings || []).slice(0, 25).map(row => (
                <View key={row.id} style={styles.row}>
                  <Text style={styles.message}>{row.rank}. {row.name}{row.id === entry ? ' (you)' : ''}</Text>
                  <Text style={styles.teamName}>{row.score}</Text>
                </View>
              ))}
              {board.path && (
                <Text style={styles.faint}>Outright winning paths: {board.path.soleWins} · Tied: {board.path.tiedWins} · Max {board.path.maxPossible} pts</Text>
              )}
            </View>
          )}

          <View style={styles.card}>
            <Text style={styles.player}>Beat the model</Text>
            {model
              ? <Text style={styles.message}>{model.id} · frozen {model.asOf}</Text>
              : <Text style={styles.message}>No approved tournament-wide model forecast. The higher-seed benchmark is not the model.</Text>}
          </View>
        </>
      )}
    </ScrollView>
  );
}

function Action({ label, onPress, disabled }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled }} disabled={!!disabled}
      onPress={onPress} style={[styles.action, disabled && styles.disabled]}>
      <Text style={styles.actionText}>{label}</Text>
    </Pressable>
  );
}

function Toggle({ label, on, onPress }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.action, on && styles.chipOn]}>
      <Text style={styles.actionText}>{label}</Text>
    </Pressable>
  );
}

function Chip({ label, on, onPress }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress} style={[styles.chip, on && styles.chipOn]}>
      <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  page: { padding: 16, gap: 12 },
  card: { backgroundColor: '#18181b', borderRadius: 12, padding: 14, gap: 10 },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  kicker: { color: '#4ade80', fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  title: { color: '#e5e5e5', fontSize: 24, fontWeight: '700' },
  player: { color: '#e5e5e5', fontSize: 16, fontWeight: '700' },
  teamName: { color: '#e5e5e5', fontSize: 15, fontWeight: '600' },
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
