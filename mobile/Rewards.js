import React, { useContext, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { Theme } from './ui';
import { requestJson } from './apiClient.cjs';
import { useLpHeaders } from './GameCollectibles';

export default function Rewards({ wallet, onRedeemed, expanded = false }) {
  const c = useContext(Theme);
  const headers = useLpHeaders();
  const [show, toggle] = useState(expanded);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (!wallet) return null;
  const { balance, free, price, sequence, achievements, earned, bonus, spent } = wallet;
  const cost = free ? 0 : price;
  const unlocked = achievements.filter(a => a.earned).length;
  async function redeem() {
    if (busy || balance < cost) return;
    setBusy(true);
    setError('');
    try {
      const result = await requestJson('/collectibles/standard', {
        method: 'POST', headers: await headers(), body: { sequence, cost },
      });
      onRedeemed(result);
    } catch (e) {
      setError(e.message || 'Could not load your pack. Try again.');
    } finally { setBusy(false); }
  }
  const row = { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 10 };
  const muted = { color: c.muted, fontSize: 13, lineHeight: 19 };
  const bold = { color: c.fg, fontSize: 16, fontWeight: '800' };
  return <View style={{ backgroundColor: c.surface, padding: 15, borderRadius: 14, gap: 12 }}>
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: show }} onPress={() => toggle(!show)} style={row}>
      <View style={{ gap: 3, flex: 1 }}>
        <Text style={{ ...bold, fontSize: 20 }}>{balance} <Text style={{ color: c.brand }}>$LGNDRY</Text></Text>
        <Text style={muted}>{unlocked}/{achievements.length} achievements</Text>
      </View>
      <Text style={{ color: c.action, fontWeight: '700' }}>{show ? 'Close ↑' : free ? 'Free pack ↓' : 'Rewards ↓'}</Text>
    </Pressable>
    {show && <>
      <Text style={muted}>This device · {earned} from picks + {bonus} bonus − {spent} spent. Each point earns 10 $LGNDRY. Your record stays intact.</Text>
      <View style={{ gap: 5 }}>
        <Text style={bold}>Standard pack</Text>
        <Text style={muted}>Three team cards from wins in the past seven days.</Text>
      </View>
      <Pressable accessibilityRole="button" disabled={busy || balance < cost} onPress={redeem}
        style={{ padding: 13, borderRadius: 10, alignItems: 'center', backgroundColor: balance < cost ? c.tint : c.action }}>
        <Text style={{ fontWeight: '800', color: balance < cost ? c.action : c.on }}>
          {busy ? 'Getting pack…' : free ? 'Claim free pack' : balance < price ? (price - balance) + ' more for a ' + price + ' $LGNDRY pack' : 'Redeem for ' + price + ' $LGNDRY'}
        </Text>
      </Pressable>
      {!!error && <Text accessibilityRole="alert" style={{ color: c.live }}>{error}</Text>}
      <Text style={{ ...bold, marginTop: 4 }}>Achievements</Text>
      {achievements.map(a => <View key={a.name} style={row}>
        <View style={{ flex: 1 }}>
          <Text style={{ ...bold, fontSize: 15 }}>{a.name}</Text>
          <Text style={muted}>{a.detail}{a.reward ? ' · ' + a.reward : ''}</Text>
        </View>
        <Text style={{ color: a.earned ? c.brand : c.muted, fontWeight: '700' }}>{a.earned ? '✓ Earned' : a.progress + '/' + a.target}</Text>
      </View>)}
    </>}
  </View>;
}
