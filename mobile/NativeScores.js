import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, SectionList, StyleSheet, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';
import { dayBuckets, dayKey } from './homeData.cjs';
import stations from './radio-listen.json';
import NativeRadioButton from './NativeRadioButton';
import SportIcon from './SportIcon';
import TeamLogo from './TeamLogo';
import { themedSheet, useTint } from './themed';

const leagues = ['nba', 'mlb', 'nhl', 'pwhl', 'nfl', 'unl', 'friendlies', 'lcup', 'mls', 'ligamx', 'ncaaf', 'atp', 'wta', 'cod', 'ufc', 'wc'];
const sports = {
  All: leagues,
  Basketball: ['nba'],
  Baseball: ['mlb'],
  Hockey: ['nhl', 'pwhl'],
  Football: ['nfl', 'ncaaf'],
  Soccer: ['unl', 'friendlies', 'lcup', 'mls', 'ligamx', 'wc'],
  Tennis: ['atp', 'wta'],
  MMA: ['ufc'],
  Esports: ['cod'],
};
const detailLeagues = new Set(['nba', 'nhl', 'mlb', 'nfl', 'ncaaf', 'wc', 'lcup', 'mls']);
const leaguePriority = ['nba', 'mlb', 'nhl', 'pwhl', 'nfl', 'unl', 'friendlies', 'lcup', 'mls', 'ligamx', 'ncaaf', 'cod', 'wc', 'atp', 'wta', 'ufc'];
const soccerLeagues = new Set(sports.Soccer);
const finishLabels = { Submission: 'SUB', Decision: 'DEC', Draw: 'DRAW', 'No Contest': 'NC' };

function teamLabel(team, tennis) {
  const participant = team.participant;
  const name = (participant?.state === 'named' ? participant.clubName : participant?.label)
    || team.label || team.name || team.abbrev || 'Participant unavailable';
  const display = tennis ? name : team.nickname ? [team.abbrev, team.nickname].filter(Boolean).join(' ') : team.abbrev || name;
  return tennis && Number.isInteger(team.seed) && team.seed > 0 ? '(' + team.seed + ') ' + display : display;
}

function gameRadio(league, home, away) {
  const key = String(league || '').toLowerCase();
  const aliases = { nhl: { UTAH: 'UTA' }, nba: { UTA: 'UTAH' } };
  for (const team of [home, away]) {
    const code = aliases[key]?.[team?.abbrev] || team?.abbrev;
    const station = stations[key]?.[code];
    if (station?.stream) return { ...station, display: key === 'nhl' ? station.label.replace(/ audio$/, ' radio') : station.label };
  }
  return null;
}

function tennisSets(game) {
  if (Array.isArray(game.home.sets) && Array.isArray(game.away.sets)) {
    const count = Math.max(game.home.sets.length, game.away.sets.length);
    return Array.from({ length: count }, (_, i) => [game.home.sets[i], game.away.sets[i]]);
  }
  if (Array.isArray(game.sets)) return game.sets.map(set => [
    set?.home_score ?? set?.homeScore ?? set?.home,
    set?.away_score ?? set?.awayScore ?? set?.away,
  ]);
  return Array.isArray(game.set_scores) ? game.set_scores : [];
}

function rowStatus(game, league, status) {
  const detail = game.status_detail || game.statusDetail;
  const published = game.status;
  if (status === 'LIVE') {
    const phase = detail && !/^(live|in progress)$/i.test(detail) ? detail : null;
    return phase ? 'LIVE · ' + phase : 'LIVE';
  }
  if (status === 'FINAL') {
    const special = [detail, published].find(value => typeof value === 'string'
      && /postpon|cancel|abandon|susp|walkover|retired|pens|aet|shootout|final\//i.test(value));
    return special || (soccerLeagues.has(league) ? 'Full time' : 'Final');
  }
  if (league === 'ufc' && !/postpon|cancel|abandon/i.test(detail || published || '')) return null;
  if (/postpon|cancel|abandon|delay/i.test(detail || published || '')) return detail || published;
  if (game.date_precision !== 'day' && typeof game.date === 'string'
    && /T/.test(game.date) && Number.isFinite(Date.parse(game.date))) {
    return new Date(game.date).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  }
  return detail || published || 'Time unavailable';
}

function GameRow({ item, section, index, openGame, blackouts }) {
  const s = useStyles();
  const { league } = section;
  const destination = gameDestination(league, item);
  const Row = destination ? Pressable : View;
  const action = destination ? { accessibilityRole: 'button', onPress: () => openGame(destination, item) } : {};
  const status = ['LIVE', 'FINAL', 'SCHEDULED'].includes(item.status) ? item.status
    : item.state === 'in' ? 'LIVE' : item.state === 'post' ? 'FINAL' : 'SCHEDULED';
  const caption = rowStatus(item, league, status);
  const played = status !== 'SCHEDULED' && !/postpon|cancel|abandon|walkover/i.test(caption || '');
  const tennis = league === 'atp' || league === 'wta';
  const sets = played && tennis ? tennisSets(item) : [];
  const final = played && status === 'FINAL' && !/susp|retired/i.test(caption || '');
  const winner = final && (soccerLeagues.has(league) || league === 'ufc'
    ? item.home.winner === true ? 'home' : item.away.winner === true ? 'away' : null
    : item.home.score != null && item.away.score != null && Number(item.home.score) !== Number(item.away.score)
      ? Number(item.home.score) > Number(item.away.score) ? 'home' : 'away' : null);
  const method = item.outcome_method ?? item.outcomeMethod;
  const round = item.outcome_round ?? item.outcomeRound;
  const clock = item.outcome_clock ?? item.outcomeClock;
  const finish = final && league === 'ufc' && method
    ? [finishLabels[method] || method, round ? 'R' + round : '', clock].filter(Boolean).join(' · ') : null;
  const slug = item.season_slug ?? item.seasonSlug;
  const type = item.season_type ?? item.seasonType;
  const preseason = slug ? String(slug).toLowerCase() === 'preseason'
    : type != null && type !== '' ? Number(type) === 1 : String(item.stage).toLowerCase() === 'preseason';
  const radio = status !== 'FINAL' ? gameRadio(league, item.home, item.away) : null;
  const blackout = !!blackouts[item.game_id];
  return (
    <Row {...action} style={[s.card, index > 0 && s.separator]}>
      {!!caption && <Text style={[s.meta, status === 'LIVE' && s.live]}>{caption}</Text>}
      {['home', 'away'].map((side, column) => {
        const team = item[side];
        const dimmed = !!winner && winner !== side;
        const pending = ['pending', 'unavailable'].includes(team.participant?.state);
        return <View key={side} style={s.team}>
          <TeamLogo league={league} team={team} />
          <Text style={[s.teamName, (dimmed || pending) && s.meta]}>{teamLabel(team, tennis)}</Text>
          {sets.length > 0 ? sets.map((set, i) => <Text key={i} style={[s.score, s.set]}>
            {set?.[column] ?? '—'}
          </Text>) : played && league !== 'ufc' && !pending
            ? <Text style={[s.score, dimmed && s.meta]}>{team.score ?? '—'}</Text>
            : finish && side === winner ? <Text style={s.score}>{finish}</Text> : null}
        </View>;
      })}
      {!!finish && !winner && <Text style={s.meta}>{finish}</Text>}
      {preseason && <Text style={s.meta}>Preseason</Text>}
      {radio && <NativeRadioButton stream={radio.stream} station={radio.display}
        live={status === 'LIVE'} blackout={blackout} />}
    </Row>
  );
}

function gameDestination(league, game) {
  if (league === 'cod') {
    const id = game.detail_game_id ?? game.detailGameId;
    return id == null || id === '' ? null : '/game/call-of-duty/' + encodeURIComponent(String(id));
  }
  return detailLeagues.has(league) ? '/game/' + league + '/' + encodeURIComponent(String(game.game_id)) : null;
}

function groupGames(games) {
  const groups = new Map();
  for (const game of games) {
    const event = game.event;
    const segment = game.card_segment;
    const title = event && segment ? [event, segment].join(' · ') : segment || game.subtitle || event || '';
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title).push(game);
  }
  return groups;
}
const labels = { all: 'All leagues', pwhl: 'PWHL', wc: 'World Cup', lcup: 'Leagues Cup', cod: 'Call of Duty', friendlies: 'Friendlies' };
const label = name => labels[name] || name.toUpperCase();
const states = { in: 0, pre: 1, post: 2 };
const localDay = value => {
  if (typeof value !== 'string') return null;
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? dayKey(date) : null;
};

async function getLeagueGames(league, day, signal) {
  const buckets = dayBuckets(new Date(day + 'T12:00:00'));
  const responses = await Promise.allSettled(buckets.map(bucket =>
    getJson('/' + league + '/games?date=' + bucket, { signal })));
  const games = new Map();
  let failed = 0;
  responses.forEach((response, index) => {
    if (response.status !== 'fulfilled' || !Array.isArray(response.value)) {
      failed++;
      return;
    }
    for (const game of response.value) {
      if (!game?.game_id || !game.home || !game.away) continue;
      const gameDay = localDay(game.date) || buckets[index];
      if (gameDay !== day && !(day === dayKey(new Date()) && game.state === 'in')) continue;
      games.set(game.game_id, game);
    }
  });
  return { league, failed, total: buckets.length, games: [...games.values()].sort((a, b) =>
    (states[a.state] ?? 3) - (states[b.state] ?? 3) || (Date.parse(a.date) || 0) - (Date.parse(b.date) || 0)) };
}

export default function NativeScores({ active, openGame }) {
  const s = useStyles();
  const tint = useTint();
  const [sport, setSport] = useState('All');
  const [day, setDay] = useState(() => dayKey(new Date()));
  const [liveOnly, setLiveOnly] = useState(false);
  const [board, setBoard] = useState(null);
  const [revision, setRevision] = useState(0);
  const [jump, setJump] = useState(0);
  const [jumpError, setJumpError] = useState(false);
  const [liveGames, setLiveGames] = useState([]);
  const [blackouts, setBlackouts] = useState({});
  const today = dayKey(new Date());
  const selection = sport + ':' + day;
  const results = board?.selection === selection ? board.results : null;
  const refreshing = !results || board.revision !== revision;
  const refresh = () => setRevision(value => value + 1);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const load = async () => {
      const responses = await Promise.allSettled(sports[sport].map(key =>
        getLeagueGames(key, dayKey(new Date()), undefined)));
      if (!cancelled) setLiveGames(responses.flatMap(result =>
        result.status === 'fulfilled' ? result.value.games : []).filter(game => game.state === 'in'));
    };
    load();
    const timer = setInterval(load, 30000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [active, sport]);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    const load = () => getJson('/radio/blackouts', { maxAgeMs: 120000 }).then(data => {
      if (!cancelled) setBlackouts(Object.fromEntries(Object.entries(data.games || {})
        .map(([id, game]) => [id, !!game.blackout])));
    }).catch(() => {});
    load();
    const timer = setInterval(load, 120000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [active]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    const keys = sports[sport];
    let timer;
    async function load() {
      const next = await Promise.all(keys.map(key => getLeagueGames(key, day, controller.signal)));
      if (controller.signal.aborted) return;
      setBoard({ selection, revision, results: next });
      if (day === dayKey(new Date())) timer = setTimeout(load, 30000);
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [active, day, revision, selection, sport]);

  useEffect(() => {
    if (!jump || !active) return;
    const controller = new AbortController();
    const keys = sports[sport];
    Promise.allSettled(keys.map(key => getJson('/' + key + '/schedule-dates?anchor=' + day,
      { signal: controller.signal, maxAgeMs: 60000 }))).then(responses => {
      if (controller.signal.aborted) return;
      const field = jump < 0 ? 'past_event_starts' : 'future_event_starts';
      const dates = responses.flatMap(result => result.status === 'fulfilled' && Array.isArray(result.value?.[field])
        ? result.value[field] : []).map(localDay).filter(value => value && (jump < 0 ? value < day : value > day)).sort();
      const target = jump < 0 ? dates.at(-1) : dates[0];
      setJump(0);
      if (target) setDay(target);
      else {
        const neighbor = new Date(day + 'T12:00:00');
        neighbor.setDate(neighbor.getDate() + jump);
        setDay(dayKey(neighbor));
        setJumpError(responses.every(result => result.status === 'rejected'));
      }
    });
    return () => controller.abort();
  }, [active, day, jump, sport]);

  const sections = (results || []).flatMap(section => Array.from(
    groupGames(liveOnly ? section.games.filter(game => game.state === 'in') : section.games),
    ([group, data]) => ({ key: section.league + ':' + group, league: section.league, group, data }),
  )).sort((a, b) => leaguePriority.indexOf(a.league) - leaguePriority.indexOf(b.league));
  const unavailable = results?.some(section => section.failed);
  return <View style={s.root}>
    <Text accessibilityRole="header" style={s.title}>Scoreboard</Text>
    <View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.controls}>
        {Object.keys(sports).map(key => <Pressable key={key} accessibilityRole="button"
          accessibilityState={{ selected: sport === key }} style={[s.button, sport === key && s.selected]}
          onPress={() => { setJump(0); setJumpError(false); setSport(key); }}>
          <View style={s.pill}>
            <SportIcon sport={key} size={16} color={tint('#e5e5e5')} />
            <Text style={s.text}>{key}</Text>
          </View>
        </Pressable>)}
      </ScrollView>
    </View>
    <View style={s.controls}>
      <Pressable accessibilityRole="button" accessibilityLabel="Previous game day" disabled={!!jump}
        style={s.button} onPress={() => { setJumpError(false); setJump(-1); }}><Text style={s.text}>‹</Text></Pressable>
      <Text style={s.text}>{new Date(day + 'T12:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</Text>
      <Pressable accessibilityRole="button" accessibilityLabel="Next game day" disabled={!!jump}
        style={s.button} onPress={() => { setJumpError(false); setJump(1); }}><Text style={s.text}>›</Text></Pressable>
      {day !== today && <Pressable accessibilityRole="button" style={s.button}
        onPress={() => { setJump(0); setJumpError(false); setDay(today); }}><Text style={s.text}>Today</Text></Pressable>}
      {(liveGames.length > 0 || liveOnly) && <Pressable accessibilityRole="button" accessibilityState={{ selected: liveOnly }}
        style={[s.button, liveOnly && s.liveSelected]} onPress={() => {
          if (liveOnly) setLiveOnly(false);
          else { setDay(today); setLiveOnly(true); }
        }}><Text style={[s.text, s.liveText]}>● Live {liveGames.length > 0 ? liveGames.length : ''}</Text></Pressable>}
    </View>
    {!!jump && <ActivityIndicator color={tint('#22c55e')} />}
    {jumpError && <Text style={s.notice}>Schedule lookup unavailable. Showing the adjacent day.</Text>}
    {unavailable && <Pressable accessibilityRole="button" onPress={refresh}><Text style={s.notice}>Some scores are unavailable. Tap to retry.</Text></Pressable>}
    <SectionList sections={sections} refreshing={refreshing} onRefresh={refresh}
      keyExtractor={item => String(item.game_id)} stickySectionHeadersEnabled={false}
      ListEmptyComponent={!refreshing && <Text style={s.notice}>{liveOnly ? 'No live games found.' : 'No games found for this day.'}</Text>}
      renderSectionHeader={({ section }) => <Text accessibilityRole="header" style={s.section}>
        {[label(section.league), section.group].filter(Boolean).join(' · ')}
      </Text>}
      renderItem={row => <GameRow {...row} openGame={openGame} blackouts={blackouts} />}
    />
  </View>;
}

const useStyles = themedSheet({
  root: { flex: 1 },
  title: { color: '#e5e5e5', fontSize: 27, fontWeight: '800', margin: 16 },
  controls: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, paddingBottom: 8, gap: 8 },
  button: { backgroundColor: '#18181b', borderRadius: 22, paddingHorizontal: 12, minHeight: 44, justifyContent: 'center' },
  selected: { backgroundColor: '#14532d' },
  // Sport pill: the web scoreboard's icon before the name.
  pill: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  text: { color: '#e5e5e5', fontWeight: '600' },
  section: { color: '#9ca3af', fontWeight: '700', marginHorizontal: 16, marginTop: 12,
    padding: 14, borderTopLeftRadius: 12, borderTopRightRadius: 12, backgroundColor: '#18181b' },
  notice: { color: '#9ca3af', marginHorizontal: 16, marginVertical: 8 },
  card: { marginHorizontal: 16, padding: 14, gap: 6, backgroundColor: '#18181b' },
  separator: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a' },
  meta: { color: '#9ca3af' },
  team: { flexDirection: 'row', gap: 12, alignItems: 'center' },
  teamName: { color: '#e5e5e5', fontSize: 16, flex: 1 },
  score: { color: '#e5e5e5', fontWeight: '600', fontVariant: ['tabular-nums'] },
  set: { minWidth: 20, textAlign: 'right' },
  live: { color: '#f87171', fontWeight: '700' },
  liveText: { color: '#f87171' },
  liveSelected: { backgroundColor: '#3f1518' },
});
