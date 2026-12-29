import React, { useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View, FlatList } from 'react-native';
import { getJson } from './apiClient.cjs';
import { groupSlateOffers, realOdds, marketLabel, nbaSeasonEndYear, addLeagueParam } from './propsLogic.cjs';
import NativePropChart from './NativePropChart';
import RecentForm from './NativePropForm';
import TeamLogo from './TeamLogo';
import { themedSheet, useTint } from './themed';

// Slate tab (SlateTab in pages/props.tsx): today's games. Tap a game for its players and offers;
// tap an offer side for that player's hit-rate chart.
export default function NativePropsSlate({ league, date, onPlayer }) {
  const styles = useStyles();
  const tint = useTint();
  const [games, setGames] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [openGame, setOpenGame] = useState(null);
  const [gameProps, setGameProps] = useState({});
  const [chart, setChart] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setOpenGame(null);
    setGameProps({});
    setChart(null);
    getJson('/props/slate?' + addLeagueParam(new URLSearchParams({ summary: '1', date }), league), { signal: controller.signal })
      .then(data => {
        if (!Array.isArray(data)) throw new Error('Slate response was not a list');
        setGames(data);
      })
      .catch(e => {
        if (controller.signal.aborted) return;
        setGames([]);
        setError('The game slate could not be loaded. Try again in a moment.');
        void e;
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [league, date]);

  const toggleGame = gameId => {
    const opening = openGame !== gameId;
    setOpenGame(opening ? gameId : null);
    setChart(null);
    if (!opening || gameProps[gameId]) return;
    setGameProps(current => ({ ...current, [gameId]: { loading: true, players: [] } }));
    getJson('/props/slate?game_id=' + gameId)
      .then(list => {
        const players = Array.isArray(list) && list[0] ? list[0].players : [];
        setGameProps(current => ({ ...current, [gameId]: { loading: false, players } }));
      })
      .catch(() => setGameProps(current => ({ ...current, [gameId]: { loading: false, players: [], failed: true } })));
  };

  const openChart = (game, player, market, line, side) => {
    const key = `${player.id}-${market}-${line}-${side}`;
    if (chart?.key === key) { setChart(null); return; }
    setChart({ key, loading: true, data: null, player });
    const params = new URLSearchParams({ player_id: String(player.id), market, line: String(line), side, league: game.league });
    const season = game.league === 'nba' ? nbaSeasonEndYear(game.date) : null;
    if (season !== null) params.set('season', String(season));
    getJson('/props/history?' + params)
      .then(d => setChart(current => (current?.key === key ? { ...current, loading: false, data: d?.games?.length ? d : null } : current)))
      .catch(() => setChart(current => (current?.key === key ? { ...current, loading: false, data: null } : current)));
  };

  if (loading) return <ActivityIndicator style={styles.pad} color={tint('#22c55e')} />;
  if (error) return <Text style={styles.muted}>{error}</Text>;
  if (!games.length) return <Text style={styles.muted}>No games with props for this selection.</Text>;

  return (
    <FlatList
      data={games}
      keyExtractor={g => String(g.game_id)}
      contentContainerStyle={styles.list}
      renderItem={({ item: game }) => {
        const info = gameProps[game.game_id];
        const open = openGame === game.game_id;
        return (
          <View style={styles.card}>
            <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }} onPress={() => toggleGame(game.game_id)}>
              <Text style={styles.league}>{String(game.league || '').toUpperCase()}{game.start_time ? ' · ' + timeOf(game.start_time) : ''}</Text>
              <View style={styles.matchup}>
                <TeamLogo league={game.league} team={{ name: game.away }} size={20} />
                <Text style={[styles.title, styles.team]} numberOfLines={1}>{game.away}</Text>
                <Text style={styles.at}>@</Text>
                <TeamLogo league={game.league} team={{ name: game.home }} size={20} />
                <Text style={[styles.title, styles.team]} numberOfLines={1}>{game.home}</Text>
              </View>
              <Text style={styles.muted}>{game.prop_count} props · {open ? 'hide' : 'show players'}</Text>
            </Pressable>
            {open && (
              info?.loading ? <ActivityIndicator color={tint('#22c55e')} /> :
              info?.failed ? <Text style={styles.muted}>Props for this game could not be loaded.</Text> :
              !info?.players?.length ? <Text style={styles.muted}>No player props posted for this game yet.</Text> :
              info.players.map(player => (
                <PlayerOffers key={player.id} game={game} player={player} chart={chart} openChart={openChart} onPlayer={onPlayer} />
              ))
            )}
          </View>
        );
      }}
    />
  );
}

function PlayerOffers({ game, player, chart, openChart, onPlayer }) {
  const styles = useStyles();
  const tint = useTint();
  const markets = useMemo(() => groupSlateOffers(player.props || []), [player.props]);
  return (
    <View style={styles.player}>
      <Pressable accessibilityRole="button" onPress={() => onPlayer && onPlayer({ id: player.id, name: player.name, team: player.team, league: game.league })}>
        <Text style={styles.playerName}>{player.name}{player.team ? ` · ${player.team}` : ''}</Text>
      </Pressable>
      {markets.map(group => group.offers.map(offer => {
        const overKey = `${player.id}-${group.market}-${offer.line}-over`;
        const underKey = `${player.id}-${group.market}-${offer.line}-under`;
        const overOdds = realOdds(offer.source, offer.over?.odds);
        const underOdds = realOdds(offer.source, offer.under?.odds);
        return (
          <View key={`${group.market}-${offer.key}`} style={styles.offer}>
            <Text style={styles.offerText}>{marketLabel(group.market)} {offer.line}</Text>
            <Text style={styles.source}>{String(offer.source || '').replace(/^rotowire:/i, '')}</Text>
            {offer.over && (
              <Pressable accessibilityRole="button" onPress={() => openChart(game, player, group.market, offer.line, 'over')}
                style={[styles.side, chart?.key === overKey && styles.sideOn]}>
                <Text style={styles.sideText}>Over {overOdds || ''}</Text>
              </Pressable>
            )}
            {offer.under && (
              <Pressable accessibilityRole="button" onPress={() => openChart(game, player, group.market, offer.line, 'under')}
                style={[styles.side, chart?.key === underKey && styles.sideOn]}>
                <Text style={styles.sideText}>Under {underOdds || ''}</Text>
              </Pressable>
            )}
            {chart?.key && (chart.key === overKey || chart.key === underKey) && (
              <View style={styles.chart}>
                {chart.loading ? <ActivityIndicator color={tint('#22c55e')} /> :
                  chart.data ? <NativePropChart data={chart.data} /> :
                  <Text style={styles.muted}>No history for this line.</Text>}
              </View>
            )}
          </View>
        );
      }))}
      <RecentForm league={game.league} playerId={player.id} name={player.name} />
    </View>
  );
}

function timeOf(value) {
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

const useStyles = themedSheet({
  pad: { marginTop: 24 },
  list: { padding: 16, gap: 12 },
  card: { backgroundColor: '#18181b', borderRadius: 12, padding: 14, gap: 10 },
  league: { color: '#a1a1aa', fontSize: 11, fontWeight: '700' },
  title: { color: '#e5e5e5', fontSize: 16, fontWeight: '700' },
  // One line: the row never wraps; a long name is shortened with an ellipsis instead.
  matchup: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  team: { flexShrink: 1, minWidth: 0 },
  at: { color: '#71717a', fontSize: 12 },
  muted: { color: '#71717a', fontSize: 12, paddingHorizontal: 16 },
  player: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingTop: 10, gap: 8 },
  playerName: { color: '#e5e5e5', fontSize: 14, fontWeight: '700' },
  offer: { gap: 6, paddingVertical: 4 },
  offerText: { color: '#d4d4d8', fontSize: 13, fontWeight: '600' },
  source: { color: '#71717a', fontSize: 11 },
  side: { minHeight: 40, justifyContent: 'center', paddingHorizontal: 12, borderRadius: 8, backgroundColor: '#27272a' },
  sideOn: { backgroundColor: '#14532d' },
  sideText: { color: '#e5e5e5', fontSize: 13, fontWeight: '600' },
  chart: { marginTop: 6 },
});
