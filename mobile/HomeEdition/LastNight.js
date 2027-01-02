import React, { useContext, useEffect, useState } from 'react';
import { Linking, Pressable, Text, View } from 'react-native';
import { Theme } from '../ui';
import Rewards from '../Rewards';
import TeamLogo from '../TeamLogo';
import { requestJson } from '../apiClient.cjs';
import { useLpHeaders, useOpenPack } from '../GameCollectibles';
import PackOpening, { SealedPack } from '../PackOpening';
import { sealedPacks } from '../collectibles.cjs';
import { gameKey, headline } from '../homeMorning.cjs';

export default function LastNight({ model, navigate, onPicks, active, refresh }) {
  const c = useContext(Theme);
  const headers = useLpHeaders();
  const openPack = useOpenPack();
  const [wallet, setWallet] = useState(null);
  const [revision, reload] = useState(0);
  const [packs, setPacks] = useState([]);
  const [selected, select] = useState(null);
  const [expanded, expand] = useState(false);
  const { phase, finals, record, graded } = model;
  const first = gameKey(finals[0] || {});
  useEffect(() => { expand(false); }, [phase, first]);
  useEffect(() => {
    if (!active) return;
    let current = true;
    headers().then(h => requestJson('/collectibles/me', { headers: h }))
      .then(data => { if (current) { setPacks(sealedPacks(data)); setWallet(data.rewards); } })
      .catch(() => { if (current) { setPacks([]); setWallet(null); } });
    return () => { current = false; };
  }, [active, headers, refresh, first, revision]);
  const n = phase === 'morning' ? 2 : phase === 'transition' ? 1 : 0;
  const row = { flexDirection: 'row', alignItems: 'center', gap: 10 };
  const action = { color: c.action, fontWeight: '700', fontSize: 15 };
  const label = { color: c.brand, fontWeight: '800', fontSize: 12, letterSpacing: 1 };
  if (!wallet && !finals.length && !packs.length && !selected) return null;
  return <View style={{ gap: 12 }}>
    {!!finals.length && <View style={{ ...row, justifyContent: 'space-between' }}>
      <Text style={label}>LAST NIGHT</Text>
      {finals.length > n && <Pressable accessibilityRole="button" hitSlop={8} onPress={() => expand(!expanded)}>
        <Text style={action}>{expanded ? 'Show less ↑' : n ? 'All results (' + finals.length + ') ↓' : 'Recaps & results ↓'}</Text>
      </Pressable>}
    </View>}
    {finals.slice(0, expanded ? finals.length : n).map((g, i) => {
      const hero = phase === 'morning' && i === 0;
      const clip = g.highlight;
      return <View key={gameKey(g)} style={{ gap: 6 }}>
        <Pressable accessibilityRole="link" onPress={() => navigate(g.link)} style={{ ...row, backgroundColor: hero ? c.surface : undefined, padding: hero ? 16 : 0, borderRadius: 12 }}>
          <View style={{ gap: 5 }}>{[g.away,g.home].map(t => <TeamLogo key={t.abbrev} league={g.league} team={t} size={hero ? 34 : 21} />)}</View>
          <View style={{ flex: 1, gap: 4 }}>
            <Text style={{ color: c.muted, fontSize: 12, fontWeight: '600' }}>{g.league.toUpperCase()} · Final</Text>
            <Text style={{ color: c.fg, fontSize: hero ? 21 : 16, fontWeight: '800' }}>{headline(g)}</Text>
          </View>
          <Text style={action}>›</Text>
        </Pressable>
        {clip && Date.parse(clip.expires) > Date.now() && <Pressable accessibilityRole="link" onPress={() => Linking.openURL(clip.url)}>
          <Text style={action}>{clip.title} · ESPN ↗</Text></Pressable>}
      </View>;
    })}
    {(!!packs.length || (record && phase !== 'day')) && <View style={row}>
      {record && phase !== 'day' && <Pressable accessibilityRole="button" onPress={() => onPicks()} style={{ flex: 1, gap: 5 }}>
        <Text style={label}>YOUR PICKS</Text>
        <Text style={{ color: c.fg, fontSize: 18, fontWeight: '800' }}>You went {record} last night</Text>
        {phase === 'morning' && graded.slice(0,2).map(p => <Text key={p.key} style={{ color: c.muted }}>{p.result === 'win' ? '✓ Won' : '× Lost'} · {p.side === 'A' ? p.teamA : p.side === 'B' ? p.teamB : 'Draw'}</Text>)}
        <Text style={action}>View all picks →</Text>
      </Pressable>}
      {!!packs.length && <Pressable accessibilityRole="button" style={{ alignItems: 'center', gap: 5 }} onPress={() => select(packs[0])}>
        <SealedPack pack={packs[0]} width={64} /><Text style={action}>Open pack →</Text>
      </Pressable>}
    </View>}
    <Rewards wallet={wallet} onRedeemed={({ rewards, pack }) => {
      setWallet(rewards);
      setPacks(list => [pack, ...list.filter(p => p.code !== pack.code)]);
      select(pack);
    }} />
    {selected && <PackOpening visible pack={selected} openPack={openPack} onClose={() => { select(null); reload(v => v + 1); }}
      onOpened={() => setPacks(list => list.filter(p => p.code !== selected.code))} />}
  </View>;
}
