import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Animated, Easing, Modal, PanResponder, Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import Svg, { Circle, Defs, Line, LinearGradient, Path, Polygon, RadialGradient, Rect, Stop } from 'react-native-svg';
import { CardFront, GhostButton, LIME, PrimaryButton, RATIO } from './CollectibleCard';
import { cardDate, packSubtitle } from './collectibles.cjs';

// Game packs (docs/specifications/EARNED-COLLECTIBLES.md): earned, swipe to rip, reveal one by
// one. The pack is drawn in foil with the matchup; the server opens it (POST .../open) only when
// the fan rips it, so a pack saved for later stays sealed. Built on Animated and PanResponder.

const INK = '#07080b';
const hex = (v, f) => (typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v) ? v : f);

function Crimp({ width, height, flip }) {
  const teeth = Math.round(width / 7);
  const step = width / teeth;
  let d = `M0 ${flip ? 0 : height}`;
  for (let i = 0; i < teeth; i++) d += ` L${i * step + step / 2} ${flip ? height : 0} L${(i + 1) * step} ${flip ? 0 : height}`;
  return (
    <Svg width={width} height={height}>
      <Defs>
        <LinearGradient id={flip ? 'crb' : 'crt'} x1="0" y1="0" x2="1" y2="0">
          <Stop offset="0" stopColor="#8d96a8" /><Stop offset="0.3" stopColor="#f1f4fa" /><Stop offset="0.55" stopColor="#7e8799" />
          <Stop offset="0.8" stopColor="#e9edf5" /><Stop offset="1" stopColor="#8d96a8" />
        </LinearGradient>
      </Defs>
      <Rect width={width} height={height} fill={`url(#${flip ? 'crb' : 'crt'})`} />
      <Path d={d} stroke="#3b4252" strokeOpacity="0.5" strokeWidth="1" fill="none" />
      {Array.from({ length: teeth }, (_, i) => <Line key={i} x1={i * step} y1={0} x2={i * step} y2={height} stroke="#1f2533" strokeOpacity="0.35" strokeWidth="1" />)}
    </Svg>
  );
}

// The foil body: dark chrome with crinkle highlights, team-color slashes, the title and "3 CARDS".
function PackBody({ pack, width, height }) {
  const away = hex(pack.awayColor, '#334155'), home = hex(pack.homeColor, '#475569');
  const words = String(pack.title || 'Game Night').toUpperCase().split(' ');
  const lines = words.length > 2 ? [words.slice(0, Math.ceil(words.length / 2)).join(' '), words.slice(Math.ceil(words.length / 2)).join(' ')] : [words.join(' ')];
  return (
    <View style={{ width, height, overflow: 'hidden' }}>
      <Svg width={width} height={height} style={StyleSheet.absoluteFill}>
        <Defs>
          <LinearGradient id="chrome" x1="0" y1="0" x2="1" y2="1">
            <Stop offset="0" stopColor="#2a2f3a" /><Stop offset="0.18" stopColor="#9aa3b5" /><Stop offset="0.32" stopColor="#1c2029" />
            <Stop offset="0.5" stopColor="#d9dee8" /><Stop offset="0.62" stopColor="#252a34" /><Stop offset="0.8" stopColor="#a7b0c2" />
            <Stop offset="1" stopColor="#14171d" />
          </LinearGradient>
          <RadialGradient id="vig" cx="0.5" cy="0.45" r="0.75">
            <Stop offset="0.5" stopColor="#000" stopOpacity="0" /><Stop offset="1" stopColor="#000" stopOpacity="0.7" />
          </RadialGradient>
        </Defs>
        <Rect width={width} height={height} fill="url(#chrome)" />
        <Rect width={width} height={height} fill="#0b0d12" opacity="0.62" />
        <Polygon points={`0,${height * 0.18} ${width * 0.5},0 ${width * 0.62},0 0,${height * 0.4}`} fill={away} opacity="0.8" />
        <Polygon points={`${width},${height * 0.25} ${width},${height * 0.55} ${width * 0.3},${height * 0.62} ${width * 0.55},${height * 0.36}`} fill={home} opacity="0.75" />
        <Polygon points={`${width * 0.86},0 ${width},0 ${width * 0.34},${height * 0.58} ${width * 0.24},${height * 0.58}`} fill={LIME} opacity="0.92" />
        {[0.08, 0.22, 0.37, 0.53, 0.69, 0.84].map((f, i) => (
          <Line key={f} x1={width * f} y1={0} x2={width * (f - 0.25)} y2={height} stroke="#ffffff" strokeOpacity={i % 2 ? 0.1 : 0.18} strokeWidth={i % 2 ? 1 : 2} />
        ))}
        {[0.12, 0.3, 0.47, 0.66, 0.83].map(f => (
          <Line key={'h' + f} x1={0} y1={height * f} x2={width} y2={height * (f + 0.06)} stroke="#ffffff" strokeOpacity="0.06" />
        ))}
        <Rect width={width} height={height} fill="url(#vig)" />
      </Svg>
      <Text style={[st.mark, { top: height * 0.05, left: width * 0.1, fontSize: width * 0.15 }]}>LP</Text>
      <View style={{ position: 'absolute', left: width * 0.07, right: width * 0.07, bottom: height * 0.08, alignItems: 'center', gap: 6 }}>
        {lines.map(line => (
          <Text key={line} numberOfLines={1} adjustsFontSizeToFit style={[st.packTitle, { fontSize: width * (pack.kind === 'standard' ? 0.13 : 0.19) }]}>{line}</Text>
        ))}
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginTop: 2 }}>
          <View style={st.rule} />
          <Text style={[st.matchup, { fontSize: width * 0.085 }]}>{pack.kind === 'standard' ? 'WINNERS' : <>{pack.away} <Text style={{ fontSize: width * 0.055 }}>vs</Text> {pack.home}</>}</Text>
          <View style={st.rule} />
        </View>
        <View style={[st.tag, { paddingHorizontal: width * 0.06 }]}>
          <Text style={[st.tagText, { fontSize: width * 0.075 }]}>{pack.cardCount} CARDS</Text>
        </View>
      </View>
    </View>
  );
}

function useShine() {
  const t = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(t, { toValue: 1, duration: 2600, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      Animated.delay(700), Animated.timing(t, { toValue: 0, duration: 0, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [t]);
  return t;
}

export function SealedPack({ pack, width, ripProgress, ripped }) {
  const height = width * 1.42;
  const crimp = width * 0.07;
  const shine = useShine();
  const band = width * 0.5;
  const shineX = shine.interpolate({ inputRange: [0, 1], outputRange: [-band * 1.5, width + band] });
  // The top strip lifts, curls and flies away as the fan drags across it.
  const p = ripProgress || new Animated.Value(0);
  const stripX = p.interpolate({ inputRange: [0, 1, 2], outputRange: [0, width * 0.05, width * 1.2] });
  const stripY = p.interpolate({ inputRange: [0, 1, 2], outputRange: [0, -crimp * 1.4, -height * 0.5] });
  const stripR = p.interpolate({ inputRange: [0, 1, 2], outputRange: ['0deg', '-9deg', '38deg'] });
  const glow = p.interpolate({ inputRange: [0, 0.6, 1, 2], outputRange: [0, 0.35, 0.8, 1] });
  return (
    <View style={{ width, height }}>
      <View style={{ position: 'absolute', top: crimp * 1.6, width, height: height - crimp * 1.6, overflow: 'hidden', borderBottomLeftRadius: 4, borderBottomRightRadius: 4 }}>
        <View style={{ marginTop: -crimp * 1.6 }}>
          <PackBody pack={pack} width={width} height={height} />
        </View>
        <View style={{ position: 'absolute', bottom: 0 }}><Crimp width={width} height={crimp} flip /></View>
        <Animated.View pointerEvents="none" style={{ position: 'absolute', top: -height * 0.2, width: band, height: height * 1.4, transform: [{ translateX: shineX }, { rotate: '20deg' }] }}>
          <Svg width={band} height={height * 1.4}>
            <Defs>
              <LinearGradient id="pshine" x1="0" y1="0" x2="1" y2="0">
                <Stop offset="0" stopColor="#fff" stopOpacity="0" /><Stop offset="0.5" stopColor="#fff" stopOpacity="0.32" /><Stop offset="1" stopColor="#fff" stopOpacity="0" />
              </LinearGradient>
            </Defs>
            <Rect width={band} height={height * 1.4} fill="url(#pshine)" />
          </Svg>
        </Animated.View>
      </View>
      <Animated.View pointerEvents="none" style={{ position: 'absolute', top: crimp * 0.9, left: -width * 0.1, width: width * 1.2, height: crimp * 2.2, opacity: glow }}>
        <Svg width={width * 1.2} height={crimp * 2.2}>
          <Defs>
            <RadialGradient id="tear" cx="0.5" cy="0.5" r="0.5">
              <Stop offset="0" stopColor="#fff6c2" stopOpacity="1" /><Stop offset="0.4" stopColor="#ffb52e" stopOpacity="0.8" /><Stop offset="1" stopColor="#ff8a00" stopOpacity="0" />
            </RadialGradient>
          </Defs>
          <Rect width={width * 1.2} height={crimp * 2.2} fill="url(#tear)" />
        </Svg>
      </Animated.View>
      {!ripped && (
        <Animated.View style={{ position: 'absolute', top: 0, width, height: crimp * 1.6, overflow: 'hidden', transform: [{ translateX: stripX }, { translateY: stripY }, { rotate: stripR }] }}>
          <Crimp width={width} height={crimp * 0.9} />
          <View style={{ height: crimp * 0.7, overflow: 'hidden' }}><PackBody pack={pack} width={width} height={height} /></View>
        </Animated.View>
      )}
    </View>
  );
}

function Sparks({ origin, run, count = 18 }) {
  const t = useRef(new Animated.Value(0)).current;
  const parts = useMemo(() => Array.from({ length: count }, (_, i) => ({ a: -Math.PI * (0.1 + 0.8 * (i / count)), d: 40 + (i * 37) % 90, s: 3 + (i % 3) })), [count]);
  useEffect(() => {
    if (!run) return;
    t.setValue(0);
    Animated.timing(t, { toValue: 1, duration: 750, easing: Easing.out(Easing.quad), useNativeDriver: true }).start();
  }, [run, t]);
  return (
    <View pointerEvents="none" style={{ position: 'absolute', left: origin.x, top: origin.y }}>
      {parts.map((p, i) => (
        <Animated.View key={i} style={{ position: 'absolute', width: p.s, height: p.s, borderRadius: p.s, backgroundColor: i % 3 ? '#ffd36b' : '#ffffff',
          opacity: t.interpolate({ inputRange: [0, 0.1, 1], outputRange: [0, 1, 0] }),
          transform: [{ translateX: t.interpolate({ inputRange: [0, 1], outputRange: [0, Math.cos(p.a) * p.d] }) },
            { translateY: t.interpolate({ inputRange: [0, 1], outputRange: [0, Math.sin(p.a) * p.d] }) }] }} />
      ))}
    </View>
  );
}

function Header({ children }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, alignSelf: 'stretch' }}>
      <Text style={[st.mark, { position: 'relative', fontSize: 26 }]}>LP</Text>
      <Text style={st.brand}>LEGENDARY PICKS</Text>
      <View style={{ flex: 1 }} />
      {children}
    </View>
  );
}

function Check() {
  return (
    <Svg width={26} height={26} viewBox="0 0 26 26">
      <Circle cx="13" cy="13" r="12" fill={LIME} />
      <Path d="M7.5 13.5 L11.5 17.5 L18.5 9.5" stroke={INK} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

function Arrow({ color = INK, size = 22 }) {
  return <Svg width={size} height={size} viewBox="0 0 22 22"><Path d="M3 11 H18 M12 5 L18 11 L12 17" stroke={color} strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" /></Svg>;
}

// The whole pack flow in one modal. `openPack(code)` returns { pack, cards } from the server.
export default function PackOpening({ pack, visible, onClose, openPack, onOpened }) {
  const { width, height } = useWindowDimensions();
  const [stage, setStage] = useState('earned');
  const [cards, setCards] = useState([]);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState('');
  const [sparks, setSparks] = useState(0);
  const rip = useRef(new Animated.Value(0)).current;
  const rise = useRef(new Animated.Value(0)).current;
  const reveal = useRef(new Animated.Value(0)).current;
  const packWidth = Math.min(width * 0.78, (height - 290) / 1.42, 360);
  const cardWidth = Math.min(width * 0.74, (height - 330) / RATIO, 360);

  useEffect(() => {
    if (!visible) return;
    setStage(pack && pack.openedAt ? 'loading' : 'earned');
    setCards([]); setIndex(0); setError('');
    rip.setValue(0); rise.setValue(0); reveal.setValue(0);
    if (pack && pack.openedAt) fetchCards(false);
  }, [visible, pack && pack.code]);

  const fetchCards = async (fromRip) => {
    try {
      const result = await openPack(pack.code);
      setCards(result.cards || []);
      onOpened && onOpened(result.pack);
      if (!fromRip) { setStage('reveal'); showCard(0); }
      return result.cards || [];
    } catch (e) {
      setError(e.message || 'Could not open the pack');
      setStage('rip');
      return null;
    }
  };

  const finishRip = async () => {
    setStage('ripping');
    setSparks(n => n + 1);
    const opening = fetchCards(true);
    Animated.parallel([
      Animated.timing(rip, { toValue: 2, duration: 520, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
      Animated.sequence([Animated.delay(220), Animated.spring(rise, { toValue: 1, friction: 6, tension: 40, useNativeDriver: true })]),
    ]).start();
    const got = await opening;
    if (!got) { rip.setValue(0); rise.setValue(0); return; }
    setTimeout(() => { setStage('reveal'); showCard(0); }, 900);
  };

  const showCard = (i) => {
    setIndex(i);
    reveal.setValue(0);
    Animated.spring(reveal, { toValue: 1, friction: 6, tension: 45, useNativeDriver: true }).start();
  };

  const pan = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onMoveShouldSetPanResponder: (_, g) => Math.abs(g.dx) > 4,
    onPanResponderMove: (_, g) => rip.setValue(Math.max(0, Math.min(1, g.dx / (packWidth * 0.8)))),
    onPanResponderRelease: (_, g) => {
      if (g.dx > packWidth * 0.55 || g.vx > 0.9) finishRip();
      else Animated.spring(rip, { toValue: 0, useNativeDriver: true }).start();
    },
  }), [packWidth, pack && pack.code]);

  if (!pack) return null;
  const total = cards.length || pack.cardCount || 3;
  const current = cards[index];
  const cardsUp = rise.interpolate({ inputRange: [0, 1], outputRange: [packWidth * 0.5, -packWidth * 0.08] });
  const enter = reveal.interpolate({ inputRange: [0, 1], outputRange: [0.6, 1] });
  const enterSpin = reveal.interpolate({ inputRange: [0, 1], outputRange: ['80deg', '0deg'] });

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={{ flex: 1, backgroundColor: INK, paddingTop: 54, paddingBottom: 30, paddingHorizontal: 22 }}>
        {stage === 'earned' && (
          <View style={{ flex: 1, alignItems: 'center', gap: 14 }}>
            <Header />
            <Text accessibilityRole="header" numberOfLines={1} adjustsFontSizeToFit style={st.title}>{pack.kind === 'standard' ? 'STANDARD PACK' : pack.kind === 'welcome' ? 'YOUR WELCOME PACK' : 'GAME PACK EARNED'}</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <Check /><Text style={st.subtitle}>{packSubtitle(pack).toUpperCase()}</Text>
            </View>
            <View style={st.hr} />
            <View style={{ flex: 1, justifyContent: 'center' }}><SealedPack pack={pack} width={packWidth} /></View>
            <PrimaryButton label="OPEN PACK" onPress={() => setStage('rip')} style={{ alignSelf: 'stretch' }} />
            <Pressable accessibilityRole="button" onPress={onClose}><Text style={st.later}>SAVE FOR LATER</Text></Pressable>
          </View>
        )}
        {(stage === 'rip' || stage === 'ripping') && (
          <View style={{ flex: 1, alignItems: 'center', gap: 14 }}>
            <Header />
            <Text accessibilityRole="header" style={[st.title, { alignSelf: 'flex-start' }]}>SWIPE TO RIP</Text>
            <View style={{ flexDirection: 'row', alignItems: 'center', alignSelf: 'stretch', gap: 8 }}>
              <View style={st.dots} />
              <View style={st.arrowDot}><Arrow /></View>
            </View>
            <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }} {...(stage === 'rip' ? pan.panHandlers : {})}>
              <Animated.View style={{ position: 'absolute', flexDirection: 'row', transform: [{ translateY: cardsUp }] }}>
                {[0, 1, 2].map(i => (
                  <View key={i} style={{ width: packWidth * 0.62, height: packWidth * 0.62 * RATIO, borderRadius: 10, marginLeft: i ? -packWidth * 0.5 : 0,
                    backgroundColor: i === 1 ? hex(pack.homeColor, '#1d4ed8') : hex(pack.awayColor, '#ea580c'), borderWidth: 3, borderColor: '#e5e9f2',
                    transform: [{ rotate: `${(i - 1) * 6}deg` }] }} />
                ))}
              </Animated.View>
              <SealedPack pack={pack} width={packWidth} ripProgress={rip} />
              <Sparks origin={{ x: packWidth * 0.5, y: 0 }} run={sparks} />
            </View>
            {!!error && <Text style={st.error}>{error}. Try again.</Text>}
            <Text style={st.later}>{stage === 'rip' ? 'Drag across the top of the pack' : 'Opening…'}</Text>
          </View>
        )}
        {stage === 'loading' && <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}><Text style={st.later}>Opening…</Text></View>}
        {stage === 'reveal' && current && (
          <View style={{ flex: 1, alignItems: 'center', gap: 14 }}>
            <Header />
            <View style={{ flexDirection: 'row', alignItems: 'center', alignSelf: 'stretch', gap: 14 }}>
              <Text style={st.count}>{index + 1} OF {total}</Text>
              <View style={{ flex: 1, flexDirection: 'row', gap: 6 }}>
                {Array.from({ length: total }, (_, i) => <View key={i} style={[st.seg, i <= index && { backgroundColor: LIME }]} />)}
              </View>
              {index < total - 1 && <Pressable accessibilityRole="button" onPress={() => setStage('all')}><Text style={st.revealAll}>REVEAL ALL</Text></Pressable>}
            </View>
            <View style={st.hr} />
            <View style={{ flex: 1, justifyContent: 'center', alignItems: 'center' }}>
              {cards.slice(index + 1, index + 3).map((c, i) => (
                <View key={c.code} style={{ position: 'absolute', transform: [{ translateX: 18 + i * 14 }, { translateY: -6 - i * 6 }, { rotate: `${4 + i * 3}deg` }], opacity: 0.85 - i * 0.2 }}>
                  <View style={{ width: cardWidth, height: cardWidth * RATIO, borderRadius: cardWidth * 0.06, backgroundColor: hex(c.color, '#334155'), borderWidth: 4, borderColor: '#dfe5ef' }} />
                </View>
              ))}
              <Animated.View style={{ opacity: reveal, transform: [{ perspective: 1200 }, { scale: enter }, { rotateY: enterSpin }] }}>
                <CardFront card={current} width={cardWidth} />
              </Animated.View>
            </View>
            {!!current.statLine && <Text style={st.stat}>{current.statLine}</Text>}
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <Check /><Text style={st.subtitle}>ADDED TO COLLECTION</Text>
            </View>
            {index < total - 1
              ? <PrimaryButton label="NEXT CARD" icon={<Arrow />} onPress={() => showCard(index + 1)} style={{ alignSelf: 'stretch', flexDirection: 'row-reverse' }} />
              : <PrimaryButton label="DONE" onPress={onClose} style={{ alignSelf: 'stretch' }} />}
          </View>
        )}
        {stage === 'all' && (
          <View style={{ flex: 1, alignItems: 'center', gap: 16 }}>
            <Header />
            <Text accessibilityRole="header" numberOfLines={1} adjustsFontSizeToFit style={st.title}>{String(pack.title).toUpperCase()}</Text>
            <Text style={st.subtitle}>{pack.kind === 'standard' ? 'Three game winners' : pack.away + ' vs ' + pack.home + ' · ' + cardDate(pack.gameDate)}</Text>
            <View style={{ flex: 1, flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', alignContent: 'center', gap: 12 }}>
              {cards.map(c => <CardFront key={c.code} card={c} width={Math.min((width - 68) / 2, 170)} />)}
            </View>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <Check /><Text style={st.subtitle}>ALL {cards.length} ADDED TO COLLECTION</Text>
            </View>
            <PrimaryButton label="DONE" onPress={onClose} style={{ alignSelf: 'stretch' }} />
          </View>
        )}
      </View>
    </Modal>
  );
}

const st = StyleSheet.create({
  mark: { position: 'absolute', color: LIME, fontWeight: '900', fontStyle: 'italic', letterSpacing: -1.5, includeFontPadding: false },
  brand: { color: '#ffffff', fontSize: 17, fontWeight: '900', fontStyle: 'italic', letterSpacing: 0.5 },
  title: { color: '#ffffff', fontSize: 42, fontWeight: '900', fontStyle: 'italic', letterSpacing: -1.5 },
  subtitle: { color: '#ffffff', fontSize: 18, fontWeight: '800', letterSpacing: 0.5 },
  hr: { height: StyleSheet.hairlineWidth, backgroundColor: 'rgba(255,255,255,0.25)', alignSelf: 'stretch' },
  later: { color: 'rgba(255,255,255,0.85)', fontSize: 16, fontWeight: '700', letterSpacing: 1, paddingVertical: 6 },
  packTitle: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic', letterSpacing: -1.5, textAlign: 'center', includeFontPadding: false,
    textShadowColor: 'rgba(0,0,0,0.7)', textShadowRadius: 10, textShadowOffset: { width: 0, height: 3 } },
  matchup: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic' },
  rule: { width: 26, height: 2, backgroundColor: LIME },
  tag: { backgroundColor: LIME, paddingVertical: 4, transform: [{ skewX: '-14deg' }], marginTop: 6 },
  tagText: { color: INK, fontWeight: '900', fontStyle: 'italic' },
  dots: { flex: 1, height: 0, borderTopWidth: 3, borderStyle: 'dotted', borderColor: 'rgba(255,255,255,0.7)' },
  arrowDot: { width: 40, height: 40, borderRadius: 20, backgroundColor: LIME, alignItems: 'center', justifyContent: 'center' },
  count: { color: '#ffffff', fontSize: 22, fontWeight: '900', fontStyle: 'italic' },
  seg: { flex: 1, height: 6, borderRadius: 3, backgroundColor: 'rgba(255,255,255,0.22)' },
  revealAll: { color: '#ffffff', fontSize: 16, fontWeight: '900', letterSpacing: 0.5 },
  stat: { color: 'rgba(255,255,255,0.85)', fontSize: 15, fontWeight: '600' },
  error: { color: '#fca5a5', fontSize: 15 },
});
