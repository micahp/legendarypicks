import React, { useEffect, useState, useContext } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Theme } from './ui';
import { getJson } from './apiClient.cjs';

// game is null when the detail is opened by a link (Home, web); the detail then loads from the path alone.
export default function NativeScoreDetail({ path, game: gameProp }) {
  const c = useContext(Theme), s = makeStyles(c);
  const game = gameProp || {};
  const [, , league, id] = path.split('/');
  const cod = league === 'call-of-duty';
  const endpoint = cod ? '/cod/' + id + '/context' : '/' + league + '/game/' + id + '/detail';
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  const refresh = () => setRevision(value => value + 1);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    getJson(endpoint, { signal: controller.signal }).then(data => {
      if (!data || typeof data !== 'object' || data.game_id == null) throw new Error('Game details unavailable');
      if (!controller.signal.aborted) setDetail(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError(true);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [endpoint, revision]);

  const status = detail?.status_detail || detail?.status || game.status_detail || game.status;
  const played = (cod && detail ? detail.live || detail.finished : ['in', 'post'].includes(detail?.state ?? game.state))
    && !/postpon|cancel|abandon/i.test(String(status || ''));
  const score = detail?.live_score || detail?.final_score;
  const teams = cod && Array.isArray(detail?.teams) ? detail.teams.map(team => ({
    name: team.name, score: team.score,
  })) : ['away', 'home'].map(side => ({
    name: detail?.context?.[side + '_team'] || game[side]?.name || 'Participant unavailable',
    score: score?.[side] ?? game[side]?.score,
  }));
  const context = detail?.context;
  const venue = [context?.venue_name, context?.venue_city].filter(Boolean).join(' · ');
  return <ScrollView style={s.root} contentContainerStyle={s.content}
    refreshControl={<RefreshControl refreshing={loading} onRefresh={refresh} tintColor={c.action} />}>
    <Text accessibilityRole="header" style={s.title}>Matchup</Text>
    {!!status && <Text style={s.muted}>{status}</Text>}
    <View style={s.group}>
      {teams.map((team, index) => <View key={index} style={s.row}>
        <Text style={s.team}>{team.name}</Text>
        {played && <Text style={s.score}>{team.score ?? '—'}</Text>}
      </View>)}
    </View>
    {!!venue && <Text style={s.muted}>{venue}</Text>}
    {cod && !!detail?.event?.tournament && <Text style={s.muted}>{detail.event.tournament}</Text>}
    {error && <Pressable accessibilityRole="button" onPress={refresh} style={s.row}>
      <Text style={s.retry}>Unable to load matchup details. Try again.</Text>
    </Pressable>}
  </ScrollView>;
}

const makeStyles = c => StyleSheet.create({
  root: { flex: 1 },
  content: { padding: 16, gap: 12 },
  title: { fontSize: 27, fontWeight: '800', color: c.fg },
  group: { padding: 14, borderRadius: 12, backgroundColor: c.surface, gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', minHeight: 30, gap: 12 },
  team: { flex: 1, fontSize: 17, fontWeight: '600', color: c.fg },
  score: { fontSize: 18, fontWeight: '700', fontVariant: ['tabular-nums'], color: c.fg },
  muted: { color: c.muted },
  retry: { color: c.action, paddingVertical: 10 },
});
