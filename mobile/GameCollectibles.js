import React, { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Animated, Easing, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import Svg, { Circle, Path } from 'react-native-svg';
import { requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import { useAuth } from './AuthContext';
import { Theme } from './ui';
import CardViewer, { CardFront, LIME } from './CollectibleCard';
import PackOpening, { SealedPack } from './PackOpening';
import { bannerLine, clockTime, gameCards, nextGoalState, packSubtitle, pickResultText, sealedPacks } from './collectibles.cjs';

// The collectibles part of a game page (docs/specifications/EARNED-COLLECTIBLES.md):
//  - NHL, live: pick the next goal scorer; the pick locks at the tap.
//  - The scoring timeline, with the goal you called marked.
//  - "You called it!" with the card, and "Game pack earned" when a perfect night earned one.
// The server grades every pick on a schedule; this view only reloads.

const INK = '#07080b';

function useOptionalAuth() {
  try { return useAuth(); } catch { return { status: 'signedOut', token: null }; }
}

export function useLpHeaders() {
  const auth = useOptionalAuth();
  const token = auth.status === 'signedIn' ? auth.token : null;
  return useCallback(async () => {
    const deviceId = await getDeviceId();
    return token ? { 'X-Device-Id': deviceId, Authorization: 'Bearer ' + token } : { 'X-Device-Id': deviceId };
  }, [token]);
}

export function useOpenPack() {
  const headers = useLpHeaders();
  return useCallback(async code => requestJson('/collectibles/packs/' + encodeURIComponent(code) + '/open', { method: 'POST', headers: await headers() }), [headers]);
}

function Check({ size = 22 }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 26 26">
      <Circle cx="13" cy="13" r="12" fill={LIME} />
      <Path d="M7.5 13.5 L11.5 17.5 L18.5 9.5" stroke={INK} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

function Pulse({ children }) {
  const t = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(t, { toValue: 1, duration: 900, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      Animated.timing(t, { toValue: 0, duration: 900, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [t]);
  return <Animated.View style={{ transform: [{ scale: t.interpolate({ inputRange: [0, 1], outputRange: [1, 1.04] }) }] }}>{children}</Animated.View>;
}

function NextGoalPicker({ options, onPick, saving, s }) {
  const [team, setTeam] = useState(0);
  const teams = options.teams || [];
  const shown = teams[team] || { skaters: [] };
  return (
    <View style={s.panel}>
      <Text style={s.kicker}>NEXT GOAL SCORER</Text>
      <Text style={s.title}>Who scores next?</Text>
      <Text style={s.muted}>Your pick locks when you tap. Call it right and the card is yours.</Text>
      <View style={s.segment}>
        {teams.map((t, i) => (
          <Pressable key={t.abbrev} accessibilityRole="tab" accessibilityState={{ selected: i === team }} onPress={() => setTeam(i)}
            style={[s.segmentItem, i === team && { backgroundColor: t.color || '#27272a' }]}>
            <Text style={[s.segmentText, i === team && { color: '#fff' }]}>{t.abbrev}</Text>
          </Pressable>
        ))}
      </View>
      <View style={{ gap: 6 }}>
        {shown.skaters.slice(0, 10).map(p => (
          <Pressable key={p.athleteId} accessibilityRole="button" disabled={!!saving} onPress={() => onPick(p)}
            style={({ pressed }) => [s.skater, pressed && { opacity: 0.7 }]}>
            <Text style={s.jersey}>{p.jersey || '–'}</Text>
            <View style={{ flex: 1 }}>
              <Text style={s.skaterName}>{p.name}</Text>
              <Text style={s.mutedSmall}>{p.position} · {p.seasonGoals} goals this season{p.shots ? ` · ${p.shots} shots tonight` : ''}</Text>
            </View>
            {saving === p.athleteId ? <ActivityIndicator color={LIME} /> : <Text style={s.pickText}>Pick</Text>}
          </Pressable>
        ))}
      </View>
    </View>
  );
}

function Timeline({ goals, picks, s }) {
  if (!goals.length) return null;
  const called = new Set(picks.filter(p => p.result === 'win').map(p => p.goalPlayId));
  return (
    <View style={s.panel}>
      <Text style={s.heading}>SCORING TIMELINE</Text>
      {goals.map(g => {
        const mine = called.has(g.playId);
        return (
          <View key={g.playId} style={[s.goalRow, mine && s.goalMine]}>
            <Text style={s.goalPeriod}>{g.period}</Text>
            <Text style={s.goalClock}>{g.clock}</Text>
            <Text style={s.goalTeam}>{g.team}</Text>
            <Text style={[s.goalScorer, mine && s.won]} numberOfLines={1}>{g.scorer || 'Goal'}</Text>
            {mine && <Check size={18} />}
          </View>
        );
      })}
    </View>
  );
}

export default function GameCollectibles({ league, gameId, state, active }) {
  const c = useContext(Theme);
  const s = makeStyles(c);
  const headers = useLpHeaders();
  const openPack = useOpenPack();
  const nhl = league === 'nhl';
  const started = state === 'in' || state === 'Live' || state === 'post' || state === 'Final';
  const [options, setOptions] = useState(null);
  const [collection, setCollection] = useState(null);
  const [saving, setSaving] = useState(null);
  const [notice, setNotice] = useState('');
  const [viewing, setViewing] = useState(null);
  const [packOpen, setPackOpen] = useState(null);
  const seen = useRef(new Set());
  const loaded = useRef(false);

  const load = useCallback(async () => {
    let h;
    try { h = await headers(); } catch { return; }
    const q = 'league=' + encodeURIComponent(league) + '&gameId=' + encodeURIComponent(gameId);
    const [opt, mine] = await Promise.allSettled([
      nhl && started ? requestJson('/sports/live-picks/options?' + q, { headers: h }) : Promise.resolve(null),
      requestJson('/collectibles/me?' + q, { headers: h }),
    ]);
    if (opt.status === 'fulfilled') setOptions(opt.value);
    if (mine.status === 'fulfilled') {
      setCollection(mine.value);
      // A card that arrived while the page is open opens itself once, like the mockup's reveal.
      const list = gameCards(mine.value, league, gameId);
      const fresh = list.find(card => card.kind === 'called_it' && !seen.current.has(card.code));
      if (loaded.current && fresh) setViewing(fresh);
      list.forEach(card => seen.current.add(card.code));
      loaded.current = true;
    }
  }, [headers, league, gameId, nhl, started]);

  useEffect(() => { if (active !== false) load(); }, [load, active]);
  useEffect(() => {
    if (active === false || !(state === 'in' || state === 'Live')) return;
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [load, active, state]);

  const pick = async (player) => {
    setSaving(player.athleteId);
    setNotice('');
    try {
      await requestJson('/sports/live-picks', { method: 'POST', headers: await headers(), body: { league, gameId, athleteId: player.athleteId } });
      await load();
    } catch (error) {
      setNotice(error.message || 'Could not lock the pick');
    } finally {
      setSaving(null);
    }
  };

  const cards = gameCards(collection, league, gameId);
  const packs = sealedPacks(collection);
  const ng = nextGoalState(nhl && started ? options : null);
  const picks = (options && options.picks) || [];
  if (!nhl && !cards.length && !packs.length) return null;
  const latest = cards[0];

  return (
    <View style={{ gap: 12 }}>
      {packs.map(p => (
        <Pressable key={p.code} accessibilityRole="button" onPress={() => setPackOpen(p)} style={s.banner}>
          <SealedPack pack={p} width={72} />
          <View style={{ flex: 1, gap: 6 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Check /><Text style={s.bannerTitle}>{p.kind === 'welcome' ? 'Welcome pack' : 'Game pack earned'}</Text></View>
            <Text style={s.bannerLine}>{packSubtitle(p)}</Text>
            <Pulse><View style={s.cta}><Text style={s.ctaText}>Open pack</Text></View></Pulse>
          </View>
        </Pressable>
      ))}
      {latest && (
        <Pressable accessibilityRole="button" onPress={() => setViewing(latest)} style={s.banner}>
          <View style={{ transform: [{ rotate: '-6deg' }] }}><CardFront card={latest} width={84} /></View>
          <View style={{ flex: 1, gap: 6 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}><Check /><Text style={s.bannerTitle}>{latest.kind === 'standard' ? 'Standard pack' : 'You called it!'}</Text></View>
            <Text style={s.bannerLine}>{bannerLine(latest)}</Text>
            <View style={s.cta}><Text style={s.ctaText}>View card</Text></View>
          </View>
        </Pressable>
      )}
      {cards.length > 1 && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 10 }}>
          {cards.slice(1).map(card => (
            <Pressable key={card.code} accessibilityRole="button" accessibilityLabel={card.name} onPress={() => setViewing(card)}>
              <CardFront card={card} width={86} />
            </Pressable>
          ))}
        </ScrollView>
      )}
      {nhl && started && ng.kind === 'open' && options && <NextGoalPicker options={options} onPick={pick} saving={saving} s={s} />}
      {nhl && ng.kind === 'locked' && (
        <View style={s.panel}>
          <Text style={s.kicker}>NEXT GOAL SCORER</Text>
          <Text style={s.title}>{ng.pick.athleteName} <Text style={s.mutedBig}>#{ng.pick.jersey} {ng.pick.team}</Text></Text>
          <Text style={s.muted}>Locked at {clockTime(ng.pick.lockedAt)}. Graded on the next goal, after any review.</Text>
        </View>
      )}
      {!!notice && <Text style={s.notice}>{notice}</Text>}
      {picks.some(p => p.settledAt) && (
        <View style={s.panel}>
          <Text style={s.heading}>YOUR NEXT-GOAL PICKS</Text>
          {picks.filter(p => p.settledAt).map(p => (
            <View key={p.id} style={s.goalRow}>
              <Text style={s.goalClock}>{clockTime(p.lockedAt)}</Text>
              <Text style={[s.goalScorer, { flex: 1 }]} numberOfLines={1}>{p.athleteName}</Text>
              <Text style={[s.result, p.result === 'win' && s.won]}>{pickResultText(p)}</Text>
            </View>
          ))}
        </View>
      )}
      {nhl && options && <Timeline goals={options.goals || []} picks={picks} s={s} />}
      <CardViewer card={viewing} visible={!!viewing} onClose={() => setViewing(null)} />
      <PackOpening pack={packOpen} visible={!!packOpen} openPack={openPack} onOpened={() => load()} onClose={() => { setPackOpen(null); load(); }} />
    </View>
  );
}

const makeStyles = c => { const accent = c.dark ? LIME : '#3F6212'; return StyleSheet.create({
  panel: { padding: 14, borderRadius: 14, backgroundColor: c.surface, gap: 8 },
  kicker: { color: accent, fontSize: 12, fontWeight: '900', letterSpacing: 1.2 },
  title: { color: c.fg, fontSize: 20, fontWeight: '800' },
  heading: { color: c.fg, fontSize: 15, fontWeight: '900', fontStyle: 'italic', letterSpacing: 0.6 },
  muted: { color: c.muted, fontSize: 14, lineHeight: 20 },
  mutedBig: { color: c.muted, fontSize: 16, fontWeight: '600' },
  mutedSmall: { color: c.muted, fontSize: 12 },
  segment: { flexDirection: 'row', gap: 8 },
  segmentItem: { flex: 1, alignItems: 'center', paddingVertical: 9, borderRadius: 10, backgroundColor: c.line },
  segmentText: { color: c.fg, fontWeight: '900', fontStyle: 'italic', fontSize: 16 },
  skater: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 8, paddingHorizontal: 6, borderRadius: 10 },
  jersey: { width: 34, fontSize: 20, fontWeight: '900', fontStyle: 'italic', textAlign: 'center', color: c.fg },
  skaterName: { color: c.fg, fontSize: 16, fontWeight: '700' },
  pickText: { color: accent, fontWeight: '900', fontSize: 15 },
  goalRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 7, paddingHorizontal: 6, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: c.line },
  goalMine: { borderLeftWidth: 3, borderLeftColor: accent },
  goalPeriod: { color: c.fg, width: 30, fontWeight: '600' },
  goalClock: { color: c.fg, width: 64, fontVariant: ['tabular-nums'] },
  goalTeam: { color: c.muted, width: 42, fontWeight: '800' },
  goalScorer: { color: c.fg, fontWeight: '700', flex: 1 },
  result: { color: c.muted, fontWeight: '700' },
  won: { color: accent },
  banner: { flexDirection: 'row', alignItems: 'center', gap: 16, padding: 14, borderRadius: 16, backgroundColor: '#111317', borderWidth: 1, borderColor: '#23262d' },
  bannerTitle: { color: LIME, fontSize: 22, fontWeight: '900', fontStyle: 'italic' },
  bannerLine: { color: '#ffffff', fontSize: 16, fontWeight: '600' },
  cta: { backgroundColor: LIME, borderRadius: 12, paddingVertical: 11, alignItems: 'center' },
  ctaText: { color: INK, fontSize: 18, fontWeight: '900' },
  notice: { color: c.dark ? '#fca5a5' : '#B91C1C' },
}); };
