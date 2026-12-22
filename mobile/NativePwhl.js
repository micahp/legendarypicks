import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, View } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { themedSheet, useTint } from './themed';

export default function NativePwhl() {
  const s = useStyles();
  const tint = useTint();
  const [rows, setRows] = useState(null);
  const [team, setTeam] = useState(null);
  const [roster, setRoster] = useState(null);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let live = true;
    setError(''); setRows(null);
    requestJson('/pwhl/standings').then(r => { if (live) setRows(r); })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [revision]);
  useEffect(() => {
    if (!team) return;
    let live = true;
    setRoster(null); setError('');
    requestJson('/pwhl/teams/' + encodeURIComponent(team.id) + '/roster')
      .then(r => { if (live) setRoster(r); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [team, revision]);
  return <ScrollView contentContainerStyle={s.page}>
    <Text style={s.title}>PWHL</Text>
    {team ? <>
      <Pressable accessibilityRole="button" onPress={() => { setTeam(null); setError(''); }}><Text style={s.link}>‹ Standings</Text></Pressable>
      <Text style={s.title}>{team.name}</Text>
      {roster?.map(p => <View key={p.id} style={s.row}><Text style={s.text}>{p.number ? '#' + p.number + ' ' : ''}{p.name}</Text><Text style={s.muted}>{p.position}</Text></View>)}
    </> : <>
      <Text style={s.muted}>Standings · Select a team for its roster</Text>
      {rows?.map(r => <Pressable key={r.team_code} accessibilityRole="button" onPress={() => setTeam({ id: r.team_id, name: r.name, code: r.team_code })}
        style={s.row}><Text style={s.text}>{r.overall_rank}. {r.name}</Text><Text style={s.muted}>{r.points} pts</Text></Pressable>)}
    </>}
    {(!rows && !error) && <ActivityIndicator color={tint('#22c55e')} />}
    {!!error && <Text style={s.muted}>{error}</Text>}
    <Pressable accessibilityRole="button" onPress={() => setRevision(n => n + 1)}><Text style={s.link}>Refresh</Text></Pressable>
  </ScrollView>;
}
const useStyles = themedSheet({
  page: { padding: 16, gap: 12 }, title: { color: '#fafafa', fontSize: 24, fontWeight: '700' },
  text: { color: '#e5e5e5', fontSize: 16 }, muted: { color: '#a1a1aa' },
  link: { color: '#22c55e', paddingVertical: 12, fontWeight: '600' },
  row: { backgroundColor: '#18181b', padding: 14, borderRadius: 10, flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
});
