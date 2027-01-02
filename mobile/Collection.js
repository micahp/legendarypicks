import React, { useCallback, useContext, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { Theme } from './ui';
import Rewards from './Rewards';
import CardViewer, { CardFront, LIME } from './CollectibleCard';
import PackOpening, { SealedPack } from './PackOpening';
import { useLpHeaders, useOpenPack } from './GameCollectibles';
import { packSubtitle, sealedPacks, welcomeGameLine } from './collectibles.cjs';

// Your collection: every earned card and any sealed pack (GET /api/collectibles/me).
// Includes welcome, perfect-game and redeemed Standard packs.

export default function Collection({ active }) {
  const c = useContext(Theme);
  const s = makeStyles(c);
  const { width } = useWindowDimensions();
  const headers = useLpHeaders();
  const openPack = useOpenPack();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [viewing, setViewing] = useState(null);
  const [pack, setPack] = useState(null);
  const [welcome, setWelcome] = useState(null);
  const [claiming, setClaiming] = useState(null);
  const [welcomeNote, setWelcomeNote] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const h = await headers();
      const [mine, offer] = await Promise.all([
        requestJson('/collectibles/me', { headers: h }),
        requestJson('/collectibles/welcome', { headers: h }).catch(() => null),
      ]);
      setData(mine);
      setWelcome(offer);
      setError('');
    } catch (e) {
      setError(e.message || 'Could not load your collection');
    } finally {
      setLoading(false);
    }
  }, [headers]);
  useEffect(() => { if (active !== false) load(); }, [load, active]);

  // Every fan may claim one free welcome pack from a recent NHL final (the server allows one per
  // phone and one per account). It opens straight into the rip.
  const claimWelcome = async (game) => {
    setClaiming(game.gameId);
    setWelcomeNote('');
    try {
      const made = await requestJson('/collectibles/welcome', { method: 'POST', headers: await headers(), body: { gameId: game.gameId } });
      await load();
      setPack(made);
    } catch (e) {
      setWelcomeNote(e.message || 'Could not claim the pack');
    } finally {
      setClaiming(null);
    }
  };

  const cards = ((data && data.cards) || []).filter(card => card.status !== 'void');
  const packs = sealedPacks(data);
  const cardWidth = Math.floor((width - 16 * 2 - 14) / 2);
  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={s.content}
      refreshControl={<RefreshControl refreshing={loading} onRefresh={load} tintColor={LIME} />}>
      <Text style={s.kicker}>LEGENDARY PICKS</Text>
      <Text accessibilityRole="header" style={s.title}>Your collection</Text>
      {!!data && <Text style={s.muted}>{cards.length} card{cards.length === 1 ? '' : 's'}{packs.length ? ` · ${packs.length} sealed pack${packs.length === 1 ? '' : 's'}` : ''}</Text>}
      {!!error && <Pressable accessibilityRole="button" onPress={load}><Text style={s.error}>{error} · Retry</Text></Pressable>}
      {!data && !error && <ActivityIndicator color={LIME} />}
      <Rewards expanded wallet={data?.rewards} onRedeemed={({ rewards, pack: made }) => {
        setData(prev => ({ ...prev, rewards, packs: [made, ...prev.packs.filter(p => p.code !== made.code)] }));
        setPack(made);
      }} />
      {packs.map(p => (
        <Pressable key={p.code} accessibilityRole="button" onPress={() => setPack(p)} style={s.pack}>
          <SealedPack pack={p} width={80} />
          <View style={{ flex: 1, gap: 4 }}>
            <Text style={s.packTitle}>{p.title}</Text>
            <Text style={s.mutedLight}>{p.kind === 'standard' ? '' : p.away + ' vs ' + p.home + ' · '}{packSubtitle(p)}</Text>
            <View style={s.cta}><Text style={s.ctaText}>Open pack</Text></View>
          </View>
        </Pressable>
      ))}
      {data && !cards.length && !packs.length && (
        <View style={s.empty}>
          <Text style={s.emptyTitle}>No cards yet</Text>
          <Text style={s.muted}>Call a game's winner or, in a live NHL game, the next goal scorer. Every pick you get right earns its card. Get three or more right in one game with no misses and you earn a pack.</Text>
        </View>
      )}
      {welcome && !welcome.claimed && !!(welcome.games || []).length && (
        <View style={s.welcome}>
          <Text style={s.welcomeKicker}>FREE WELCOME PACK</Text>
          <Text style={s.welcomeTitle}>Pick a game, get its 3 best players</Text>
          <Text style={s.mutedLight}>One free pack for using Legendary Picks. Choose any NHL game from the last {welcome.days} days.</Text>
          {welcome.games.slice(0, 8).map(game => (
            <Pressable key={game.gameId} accessibilityRole="button" disabled={!!claiming} onPress={() => claimWelcome(game)}
              style={({ pressed }) => [s.welcomeGame, pressed && { opacity: 0.7 }]}>
              <Text style={s.welcomeGameText}>{welcomeGameLine(game)}</Text>
              {claiming === game.gameId ? <ActivityIndicator color={LIME} /> : <Text style={s.welcomeTake}>Take this pack</Text>}
            </Pressable>
          ))}
          {!!welcomeNote && <Text style={s.error}>{welcomeNote}</Text>}
        </View>
      )}
      <View style={s.grid}>
        {cards.map(card => (
          <Pressable key={card.code} accessibilityRole="button" accessibilityLabel={`${card.name}, ${card.ribbon}`} onPress={() => setViewing(card)}>
            <CardFront card={card} width={cardWidth} />
          </Pressable>
        ))}
      </View>
      <CardViewer card={viewing} visible={!!viewing} onClose={() => setViewing(null)}
        title={viewing && viewing.kind === 'game_night' ? 'Game night' : undefined} />
      <PackOpening pack={pack} visible={!!pack} openPack={openPack} onOpened={() => load()} onClose={() => { setPack(null); load(); }} />
    </ScrollView>
  );
}

const makeStyles = c => StyleSheet.create({
  // Lime reads on dark only; a light page uses deep green for the same accent.
  content: { padding: 16, gap: 14, paddingBottom: 48 },
  kicker: { color: c.dark ? LIME : '#3F6212', fontSize: 12, fontWeight: '900', letterSpacing: 1.4 },
  title: { color: c.fg, fontSize: 30, fontWeight: '900', fontStyle: 'italic', letterSpacing: -0.5 },
  muted: { color: c.muted, fontSize: 15, lineHeight: 21 },
  mutedLight: { color: 'rgba(255,255,255,0.75)', fontSize: 14 },
  error: { color: c.dark ? '#fca5a5' : '#B91C1C' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 14 },
  pack: { flexDirection: 'row', alignItems: 'center', gap: 16, padding: 14, borderRadius: 16, backgroundColor: '#111317', borderWidth: 1, borderColor: '#23262d' },
  packTitle: { color: '#fff', fontSize: 20, fontWeight: '900', fontStyle: 'italic' },
  cta: { marginTop: 6, backgroundColor: LIME, borderRadius: 12, paddingVertical: 10, alignItems: 'center' },
  ctaText: { color: '#07080b', fontSize: 17, fontWeight: '900' },
  welcome: { padding: 16, borderRadius: 16, backgroundColor: '#111317', borderWidth: 1, borderColor: '#23262d', gap: 8 },
  welcomeKicker: { color: LIME, fontSize: 12, fontWeight: '900', letterSpacing: 1.4 },
  welcomeTitle: { color: '#fff', fontSize: 22, fontWeight: '900', fontStyle: 'italic' },
  welcomeGame: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 12,
    borderTopWidth: StyleSheet.hairlineWidth, borderColor: '#2b2f37' },
  welcomeGameText: { color: '#fff', fontSize: 16, fontWeight: '700' },
  welcomeTake: { color: LIME, fontSize: 15, fontWeight: '900' },
  empty: { padding: 16, borderRadius: 14, backgroundColor: c.surface, gap: 6 },
  emptyTitle: { color: c.fg, fontSize: 18, fontWeight: '800' },
});
