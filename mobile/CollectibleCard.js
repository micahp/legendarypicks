import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Animated, Easing, Linking, Modal, Pressable, Share, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Image } from 'expo-image';
import Svg, { Circle, Defs, Line, LinearGradient, Path, Polygon, RadialGradient, Rect, Stop, Text as SvgText } from 'react-native-svg';
import { editorialUri } from './homeData.cjs';
import { footer, headline, matchup, cardDate, nameLines, rarityHeadline, shareMessage, shareUrl, timeline } from './collectibles.cjs';

// Earned collectible cards (docs/specifications/EARNED-COLLECTIBLES.md). The card is drawn
// here, not from a picture: a holo foil frame with a moving shine, team colors, the library's
// free photo when one exists (else a big number), the ribbon and the matchup. No team or league
// logos. It flips in 3D to a back with the pick's timeline, its rarity and the fan's signature.
// Motion uses React Native's Animated with the native driver; no extra packages.

export const LIME = '#C8FF2E';
const INK = '#07080b';
const RATIO = 1.4; // height / width, a trading card

const hex = (value, fallback) => (typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback);
function shade(color, amount) {
  const c = hex(color, '#1f2937').slice(1);
  const n = [0, 2, 4].map(i => parseInt(c.slice(i, i + 2), 16));
  const out = n.map(v => Math.max(0, Math.min(255, Math.round(amount < 0 ? v * (1 + amount) : v + (255 - v) * amount))));
  return '#' + out.map(v => v.toString(16).padStart(2, '0')).join('');
}
// Two team colors that read on dark: a team whose main color is near black (VGK gold is fine,
// LA black is not) keeps its second color for the accent.
function palette(card) {
  const main = hex(card.color, '#1e293b');
  const alt = hex(card.altColor, '#94a3b8');
  const lum = c => { const v = [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const accent = lum(alt) > 0.08 && alt.toLowerCase() !== '#ffffff' ? alt : (lum(main) > 0.15 ? main : LIME);
  return { main, alt, accent, deep: shade(main, -0.55) };
}

// The moving shine across the foil. One loop per card, native driver.
function useShine(duration = 3200) {
  const t = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(t, { toValue: 1, duration, easing: Easing.inOut(Easing.quad), useNativeDriver: true }),
      Animated.delay(900),
      Animated.timing(t, { toValue: 0, duration: 0, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [t, duration]);
  return t;
}

function Shine({ width, height, t, strength = 0.55 }) {
  const band = width * 0.55;
  const translateX = t.interpolate({ inputRange: [0, 1], outputRange: [-band * 1.6, width + band] });
  return (
    <Animated.View pointerEvents="none" style={[StyleSheet.absoluteFill, { overflow: 'hidden', borderRadius: width * 0.06 }]}>
      <Animated.View style={{ position: 'absolute', top: -height * 0.25, width: band, height: height * 1.5, transform: [{ translateX }, { rotate: '18deg' }] }}>
        <Svg width={band} height={height * 1.5}>
          <Defs>
            <LinearGradient id="shine" x1="0" y1="0" x2="1" y2="0">
              <Stop offset="0" stopColor="#fff" stopOpacity="0" />
              <Stop offset="0.45" stopColor="#ffffff" stopOpacity={strength * 0.6} />
              <Stop offset="0.5" stopColor="#ffffff" stopOpacity={strength} />
              <Stop offset="0.55" stopColor="#ffffff" stopOpacity={strength * 0.6} />
              <Stop offset="1" stopColor="#fff" stopOpacity="0" />
            </LinearGradient>
          </Defs>
          <Rect width={band} height={height * 1.5} fill="url(#shine)" />
        </Svg>
      </Animated.View>
    </Animated.View>
  );
}

// The prismatic frame: chrome with rainbow foil and fine sparkle, drawn once per size.
function HoloFrame({ width, height, id }) {
  const r = width * 0.06;
  const dots = useMemo(() => {
    const out = [];
    let seed = 7;
    const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    for (let i = 0; i < 90; i++) {
      const edge = rand();
      const x = edge < 0.5 ? rand() * width : (rand() < 0.5 ? rand() * width * 0.05 : width - rand() * width * 0.05);
      const y = edge < 0.5 ? (rand() < 0.5 ? rand() * height * 0.035 : height - rand() * height * 0.035) : rand() * height;
      out.push({ x, y, r: 0.6 + rand() * 1.4, o: 0.35 + rand() * 0.6 });
    }
    return out;
  }, [width, height]);
  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill}>
      <Defs>
        <LinearGradient id={id + 'foil'} x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor="#f4f6fb" />
          <Stop offset="0.14" stopColor="#9ad7ff" />
          <Stop offset="0.28" stopColor="#e7c6ff" />
          <Stop offset="0.42" stopColor="#ffffff" />
          <Stop offset="0.56" stopColor="#ffd7a1" />
          <Stop offset="0.7" stopColor="#a5fff0" />
          <Stop offset="0.84" stopColor="#c9d1e3" />
          <Stop offset="1" stopColor="#f7e8ff" />
        </LinearGradient>
        <LinearGradient id={id + 'edge'} x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor="#ffffff" stopOpacity="0.9" />
          <Stop offset="1" stopColor="#5b6478" stopOpacity="0.9" />
        </LinearGradient>
      </Defs>
      <Rect x="0" y="0" width={width} height={height} rx={r} fill={`url(#${id}foil)`} />
      <Rect x="1" y="1" width={width - 2} height={height - 2} rx={r} fill="none" stroke={`url(#${id}edge)`} strokeWidth="1.5" />
      {dots.map((d, i) => <Circle key={i} cx={d.x} cy={d.y} r={d.r} fill="#ffffff" opacity={d.o} />)}
    </Svg>
  );
}

// Ice and glass shards behind the photo, in the team's colors.
function Shards({ width, height, color, accent, id }) {
  const w = width, h = height;
  return (
    <Svg width={w} height={h} style={StyleSheet.absoluteFill}>
      <Defs>
        <RadialGradient id={id + 'glow'} cx="0.5" cy="0.38" r="0.7">
          <Stop offset="0" stopColor={shade(color, 0.35)} />
          <Stop offset="0.55" stopColor={color} />
          <Stop offset="1" stopColor={shade(color, -0.6)} />
        </RadialGradient>
        <LinearGradient id={id + 'streak'} x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={accent} stopOpacity="0.95" />
          <Stop offset="1" stopColor={accent} stopOpacity="0" />
        </LinearGradient>
      </Defs>
      <Rect width={w} height={h} fill={`url(#${id}glow)`} />
      <Polygon points={`${w * 0.62},0 ${w},0 ${w},${h * 0.34}`} fill={`url(#${id}streak)`} opacity="0.85" />
      <Polygon points={`0,${h * 0.56} ${w * 0.22},${h * 0.44} ${w * 0.08},${h * 0.8}`} fill={`url(#${id}streak)`} opacity="0.7" />
      <Polygon points={`${w * 0.74},${h * 0.5} ${w},${h * 0.4} ${w},${h * 0.72}`} fill={`url(#${id}streak)`} opacity="0.6" />
      <Polygon points={`${w * 0.05},${h * 0.08} ${w * 0.3},${h * 0.02} ${w * 0.16},${h * 0.3}`} fill="#ffffff" opacity="0.08" />
      <Polygon points={`${w * 0.7},${h * 0.18} ${w * 0.95},${h * 0.26} ${w * 0.78},${h * 0.42}`} fill="#dff6ff" opacity="0.1" />
      <Polygon points={`${w * 0.2},${h * 0.32} ${w * 0.42},${h * 0.2} ${w * 0.36},${h * 0.48}`} fill="#ffffff" opacity="0.06" />
      <Line x1={w * 0.1} y1={h * 0.9} x2={w * 0.9} y2={h * 0.05} stroke="#ffffff" strokeOpacity="0.07" strokeWidth="1" />
      <Line x1={0} y1={h * 0.65} x2={w} y2={h * 0.15} stroke="#ffffff" strokeOpacity="0.05" strokeWidth="1" />
    </Svg>
  );
}

function Fade({ width, height, color, id }) {
  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <LinearGradient id={id + 'fade'} x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0" stopColor={INK} stopOpacity="0" />
          <Stop offset="0.5" stopColor={color} stopOpacity="0.05" />
          <Stop offset="0.78" stopColor={shade(color, -0.55)} stopOpacity="0.85" />
          <Stop offset="1" stopColor={shade(color, -0.75)} stopOpacity="1" />
        </LinearGradient>
      </Defs>
      <Rect width={width} height={height} fill={`url(#${id}fade)`} />
    </Svg>
  );
}

function Mark({ size, color = LIME }) {
  return <Text style={{ color, fontSize: size, fontWeight: '900', fontStyle: 'italic', letterSpacing: -size * 0.08, includeFontPadding: false }}>LP</Text>;
}

function Ribbon({ text, width, color }) {
  const h = width * 0.11;
  return (
    <View style={{ height: h, justifyContent: 'center', alignSelf: 'stretch', marginHorizontal: -width * 0.02 }}>
      <Svg width="100%" height={h} style={StyleSheet.absoluteFill} viewBox={`0 0 100 ${h}`} preserveAspectRatio="none">
        <Polygon points={`3,0 100,0 97,${h} 0,${h}`} fill={color} />
        <Polygon points={`3,0 100,0 99.5,${h * 0.18} 2.6,${h * 0.18}`} fill="#ffffff" opacity="0.25" />
      </Svg>
      <Text numberOfLines={1} adjustsFontSizeToFit style={{ color: INK, fontSize: h * 0.56, fontWeight: '900', fontStyle: 'italic', textAlign: 'center', letterSpacing: 0.5, paddingHorizontal: 10 }}>
        {String(text || '').toUpperCase()}
      </Text>
    </View>
  );
}

// With no free photo, the card's art is the number (or team code) in outlined foil type.
function BigNumber({ text, width, height }) {
  if (!text) return null;
  const size = width * (text.length > 2 ? 0.5 : 0.78);
  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <LinearGradient id="numfoil" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor="#ffffff" stopOpacity="0.95" />
          <Stop offset="0.5" stopColor="#bfe9ff" stopOpacity="0.6" />
          <Stop offset="1" stopColor="#ffffff" stopOpacity="0.9" />
        </LinearGradient>
      </Defs>
      <SvgText x={width / 2 + 6} y={height * 0.56 + 6} fontSize={size} fontWeight="900" fontStyle="italic" textAnchor="middle"
        fill="#000000" fillOpacity="0.35">{text}</SvgText>
      <SvgText x={width / 2} y={height * 0.56} fontSize={size} fontWeight="900" fontStyle="italic" textAnchor="middle"
        fill="#ffffff" fillOpacity="0.1" stroke="url(#numfoil)" strokeWidth={Math.max(2, width * 0.012)}>{text}</SvgText>
    </Svg>
  );
}

// Pack art credits its reference photo and says it is AI artwork; a file photo from another team
// or from college says so ("File photo · with the Minnesota Wild · Nov 7, 2024").
function photoCredit(photo) {
  if (photo.disclosure) return photo.credit;
  return [photo.archive_caption, `Photo: ${photo.credit}`].filter(Boolean).join(' · ');
}

function photoFor(card) {
  const uri = card.photo && editorialUri(card.photo.url);
  return uri ? { uri, focal: card.photo.focal || { x: 50, y: 30 } } : null;
}

export function CardFront({ card, width }) {
  const height = width * RATIO;
  const pad = width * 0.045;
  const innerW = width - pad * 2, innerH = height - pad * 2;
  const id = 'f' + (card.code || 'x').replace(/[^a-z0-9]/gi, '');
  const pal = palette(card);
  const t = useShine();
  const [broken, setBroken] = useState(false);
  const photo = !broken && photoFor(card);
  const names = nameLines(card);
  const big = card.subject === 'team' ? (card.team || '') : (card.jersey ? String(card.jersey) : '');
  const ribbonColor = card.kind === 'game_night' || card.kind === 'welcome' ? '#dfe6f2' : (pal.accent === LIME ? LIME : pal.accent);
  return (
    <View style={{ width, height, borderRadius: width * 0.06, shadowColor: '#000', shadowOpacity: 0.55, shadowRadius: 18, shadowOffset: { width: 0, height: 12 }, elevation: 14 }}>
      <HoloFrame width={width} height={height} id={id} />
      <View style={{ position: 'absolute', left: pad, top: pad, width: innerW, height: innerH, borderRadius: width * 0.045, overflow: 'hidden', backgroundColor: pal.deep }}>
        <Shards width={innerW} height={innerH} color={pal.main} accent={pal.accent} id={id} />
        {photo ? (
          <Image source={{ uri: photo.uri }} contentFit="cover" cachePolicy="disk" accessible={false}
            contentPosition={{ left: `${photo.focal.x}%`, top: `${photo.focal.y}%` }} onError={() => setBroken(true)}
            style={{ position: 'absolute', left: 0, right: 0, top: innerH * 0.06, bottom: innerH * 0.2 }} />
        ) : (
          <BigNumber text={big} width={innerW} height={innerH} />
        )}
        <Fade width={innerW} height={innerH} color={pal.main} id={id} />
        <View style={{ position: 'absolute', top: innerW * 0.05, left: innerW * 0.06 }}><Mark size={innerW * 0.13} /></View>
        {!!card.jersey && card.subject !== 'team' && (
          <Text style={{ position: 'absolute', top: innerW * 0.03, right: innerW * 0.06, color: '#fff', fontSize: innerW * 0.15, fontWeight: '900', fontStyle: 'italic',
            textShadowColor: 'rgba(0,0,0,0.6)', textShadowRadius: 6, includeFontPadding: false }}>{card.jersey}</Text>
        )}
        <View style={{ position: 'absolute', left: innerW * 0.06, right: innerW * 0.06, bottom: innerH * 0.035, gap: innerH * 0.008 }}>
          {!!names.first && <Text numberOfLines={1} adjustsFontSizeToFit style={[st.nameFirst, { fontSize: innerW * 0.1 }]}>{names.first.toUpperCase()}</Text>}
          <Text numberOfLines={1} adjustsFontSizeToFit style={[st.nameLast, { fontSize: innerW * 0.17 }]}>{names.last.toUpperCase()}</Text>
          <Ribbon text={card.ribbon} width={innerW} color={ribbonColor} />
          <Text numberOfLines={1} adjustsFontSizeToFit style={[st.footer, { fontSize: innerW * 0.05 }]}>{footer(card)}</Text>
        </View>
      </View>
      <Shine width={width} height={height} t={t} />
    </View>
  );
}

function Divider() {
  return <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: 'rgba(255,255,255,0.28)', alignSelf: 'stretch' }} />;
}

function TeamChip({ abbrev, color }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <View style={{ width: 12, height: 12, borderRadius: 6, backgroundColor: hex(color, '#64748b'), borderWidth: 1.5, borderColor: 'rgba(255,255,255,0.7)' }} />
      <Text style={st.backTeam}>{abbrev}</Text>
    </View>
  );
}

export function CardBack({ card, width }) {
  const height = width * RATIO;
  const pad = width * 0.045;
  const innerW = width - pad * 2, innerH = height - pad * 2;
  const id = 'b' + (card.code || 'x').replace(/[^a-z0-9]/gi, '');
  const pal = palette(card);
  const t = useShine(4200);
  const rows = timeline(card);
  const rare = rarityHeadline(card);
  const ownColor = pal.main;
  return (
    <View style={{ width, height, borderRadius: width * 0.06 }}>
      <HoloFrame width={width} height={height} id={id} />
      <View style={{ position: 'absolute', left: pad, top: pad, width: innerW, height: innerH, borderRadius: width * 0.045, overflow: 'hidden', backgroundColor: '#0c1324' }}>
        <Svg width={innerW} height={innerH} style={StyleSheet.absoluteFill}>
          <Defs>
            <LinearGradient id={id + 'bk'} x1="0" y1="0" x2="1" y2="1">
              <Stop offset="0" stopColor={shade(ownColor, -0.35)} />
              <Stop offset="0.5" stopColor="#0b1222" />
              <Stop offset="1" stopColor={shade(ownColor, -0.55)} />
            </LinearGradient>
          </Defs>
          <Rect width={innerW} height={innerH} fill={`url(#${id}bk)`} />
          <Polygon points={`0,0 ${innerW * 0.28},0 0,${innerH * 0.22}`} fill={pal.accent} opacity="0.75" />
          <Polygon points={`${innerW},${innerH} ${innerW * 0.7},${innerH} ${innerW},${innerH * 0.8}`} fill={pal.accent} opacity="0.75" />
          {[0.12, 0.3, 0.5, 0.7, 0.88].map(f => <Line key={f} x1={0} y1={innerH * f} x2={innerW} y2={innerH * (f - 0.25)} stroke="#ffffff" strokeOpacity="0.04" />)}
        </Svg>
        <View style={{ flex: 1, alignItems: 'center', paddingHorizontal: innerW * 0.08, paddingTop: innerH * 0.04, paddingBottom: innerH * 0.035, justifyContent: 'space-between' }}>
          <Mark size={innerW * 0.11} />
          <Text numberOfLines={1} adjustsFontSizeToFit style={[st.backTitle, { fontSize: innerW * 0.115 }]}>{String(card.ribbon || '').toUpperCase()}</Text>
          <Text numberOfLines={1} adjustsFontSizeToFit style={[st.backName, { fontSize: innerW * 0.075 }]}>{card.name}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
            <TeamChip abbrev={card.away} color={card.away === card.team ? card.color : null} />
            <Text style={{ color: 'rgba(255,255,255,0.6)', fontSize: 13 }}>vs</Text>
            <TeamChip abbrev={card.home} color={card.home === card.team ? card.color : null} />
          </View>
          <Text style={[st.backDate, { fontSize: innerW * 0.045 }]}>{cardDate(card.gameDate)}</Text>
          <Divider />
          <View style={{ alignSelf: 'stretch', gap: 8, paddingHorizontal: innerW * 0.02 }}>
            {rows.map((row, i) => (
              <View key={row.label} style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <View style={{ width: 12, alignItems: 'center' }}>
                  <View style={{ width: 11, height: 11, borderRadius: 6, backgroundColor: LIME }} />
                  {i < rows.length - 1 && <View style={{ position: 'absolute', top: 11, width: 2, height: 18, backgroundColor: LIME }} />}
                </View>
                <Text style={[st.backTime, { fontSize: innerW * 0.055 }]}>{row.time}</Text>
                <Text style={[st.backLabel, { fontSize: innerW * 0.058 }]}>{row.label}</Text>
              </View>
            ))}
            {!!card.statLine && !rows.some(r => r.label === card.statLine) && (
              <Text style={[st.backLabel, { fontSize: innerW * 0.056, textAlign: 'center' }]}>{card.statLine}</Text>
            )}
          </View>
          <Divider />
          {rare ? (
            <View style={{ alignItems: 'center' }}>
              {!!rare.big && <Text style={[st.rareBig, { fontSize: innerW * 0.2 }]}>{rare.big}</Text>}
              <Text style={[st.rareText, { fontSize: innerW * (rare.big ? 0.055 : 0.07) }]}>{rare.text}</Text>
            </View>
          ) : <Text style={[st.rareText, { fontSize: innerW * 0.055 }]}>{card.kind === 'standard' ? 'From your standard pack' : card.kind === 'game_night' ? 'From your game pack' : card.kind === 'welcome' ? 'From your free welcome pack' : 'Earned on Legendary Picks'}</Text>}
          <Divider />
          <Text numberOfLines={1} adjustsFontSizeToFit style={[st.signature, { fontSize: innerW * 0.11 }]}>@{String(card.signature || 'LP fan').replace(/\s+/g, '').toLowerCase()}</Text>
          {!!card.photo?.credit && <Text numberOfLines={1} adjustsFontSizeToFit style={st.credit}>{photoCredit(card.photo)}</Text>}
        </View>
      </View>
      <Shine width={width} height={height} t={t} strength={0.3} />
    </View>
  );
}

// Tap to flip, with a small bob while it sits, and a pop when it first appears.
export function FlipCard({ card, width, flipped, onFlip, entrance = true }) {
  const turn = useRef(new Animated.Value(flipped ? 1 : 0)).current;
  const pop = useRef(new Animated.Value(entrance ? 0 : 1)).current;
  const bob = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.spring(turn, { toValue: flipped ? 1 : 0, friction: 7, tension: 40, useNativeDriver: true }).start();
  }, [flipped, turn]);
  useEffect(() => {
    if (entrance) Animated.spring(pop, { toValue: 1, friction: 5, tension: 60, useNativeDriver: true }).start();
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(bob, { toValue: 1, duration: 1800, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
      Animated.timing(bob, { toValue: 0, duration: 1800, easing: Easing.inOut(Easing.sin), useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [entrance, pop, bob]);
  const front = turn.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '180deg'] });
  const back = turn.interpolate({ inputRange: [0, 1], outputRange: ['180deg', '360deg'] });
  const scale = pop.interpolate({ inputRange: [0, 1], outputRange: [0.55, 1] });
  const spin = pop.interpolate({ inputRange: [0, 1], outputRange: ['-14deg', '0deg'] });
  const lift = bob.interpolate({ inputRange: [0, 1], outputRange: [0, -6] });
  const face = { position: 'absolute', top: 0, left: 0, backfaceVisibility: 'hidden' };
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={flipped ? 'Show the front of the card' : 'Flip the card'} onPress={onFlip}>
      <Animated.View style={{ width, height: width * RATIO, opacity: pop, transform: [{ translateY: lift }, { scale }, { rotateZ: spin }] }}>
        <Animated.View style={[face, { transform: [{ perspective: 1200 }, { rotateY: front }] }]}>
          <CardFront card={card} width={width} />
        </Animated.View>
        <Animated.View style={[face, { transform: [{ perspective: 1200 }, { rotateY: back }] }]}>
          <CardBack card={card} width={width} />
        </Animated.View>
      </Animated.View>
    </Pressable>
  );
}

// Ice shards and sparks around the viewer, like the mockup's background.
export function IceField({ width, height }) {
  const shards = useMemo(() => {
    let seed = 11;
    const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    return Array.from({ length: 26 }, () => {
      const x = rand() < 0.5 ? rand() * width * 0.22 : width - rand() * width * 0.22;
      const y = rand() * height;
      const s = 10 + rand() * 34;
      return { pts: `${x},${y} ${x + s * 0.6},${y - s} ${x + s},${y + s * 0.2} ${x + s * 0.3},${y + s * 0.7}`, o: 0.08 + rand() * 0.22 };
    });
  }, [width, height]);
  return (
    <Svg width={width} height={height} style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <RadialGradient id="icebg" cx="0.5" cy="0.42" r="0.75">
          <Stop offset="0" stopColor="#1c2c4a" />
          <Stop offset="0.6" stopColor="#0a1020" />
          <Stop offset="1" stopColor="#040509" />
        </RadialGradient>
      </Defs>
      <Rect width={width} height={height} fill="url(#icebg)" />
      {shards.map((s, i) => <Polygon key={i} points={s.pts} fill="#bfe3ff" opacity={s.o} stroke="#ffffff" strokeOpacity={s.o} strokeWidth="0.6" />)}
    </Svg>
  );
}

function Burst({ size }) {
  const t = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.timing(t, { toValue: 1, duration: 900, easing: Easing.out(Easing.cubic), useNativeDriver: true }).start();
  }, [t]);
  const sparks = Array.from({ length: 14 }, (_, i) => (i / 14) * Math.PI * 2);
  return (
    <View pointerEvents="none" style={{ position: 'absolute', width: size, height: size, alignItems: 'center', justifyContent: 'center' }}>
      {sparks.map((a, i) => (
        <Animated.View key={i} style={{ position: 'absolute', width: 6, height: 6, borderRadius: 3, backgroundColor: i % 2 ? LIME : '#ffffff',
          opacity: t.interpolate({ inputRange: [0, 0.2, 1], outputRange: [0, 1, 0] }),
          transform: [{ translateX: t.interpolate({ inputRange: [0, 1], outputRange: [0, Math.cos(a) * size * 0.5] }) },
            { translateY: t.interpolate({ inputRange: [0, 1], outputRange: [0, Math.sin(a) * size * 0.5] }) }] }} />
      ))}
    </View>
  );
}

export function PrimaryButton({ label, onPress, icon, style }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [st.primary, pressed && { opacity: 0.85, transform: [{ scale: 0.98 }] }, style]}>
      {icon}
      <Text style={st.primaryText}>{label}</Text>
    </Pressable>
  );
}

export function GhostButton({ label, onPress, style }) {
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => [st.ghost, pressed && { opacity: 0.7 }, style]}>
      <Text style={st.ghostText}>{label}</Text>
    </Pressable>
  );
}

function PlayIcon() {
  return <Svg width={18} height={18} viewBox="0 0 18 18"><Path d="M4 2 L16 9 L4 16 Z" fill={INK} /></Svg>;
}
export function ShareIcon({ color = '#fff' }) {
  return (
    <Svg width={20} height={22} viewBox="0 0 20 22">
      <Path d="M10 14 V2 M5 6.5 L10 1.5 L15 6.5" stroke={color} strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <Path d="M6 9 H3 V20 H17 V9 H14" stroke={color} strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export async function shareCard(card) {
  const message = shareMessage(card);
  if (!message) return;
  try {
    await Share.share({ message, url: shareUrl(card) });
  } catch {
    // The share sheet was dismissed or is unavailable; nothing else to do.
  }
}

// Full-screen viewer: "You called it!", the card, tap to flip, Watch goal and Share.
export default function CardViewer({ card, visible, onClose, title }) {
  const { width, height } = useWindowDimensions();
  const [flipped, setFlipped] = useState(false);
  useEffect(() => { if (visible) setFlipped(false); }, [visible, card && card.code]);
  if (!card) return null;
  const cardWidth = Math.min(width * 0.78, (height - 300) / RATIO, 380);
  const clip = card.clip && card.clip.url;
  return (
    <Modal visible={visible} animationType="fade" onRequestClose={onClose} statusBarTranslucent>
      <View style={{ flex: 1, backgroundColor: INK }}>
        <IceField width={width} height={height} />
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 18, paddingHorizontal: 22 }}>
          <Text accessibilityRole="header" numberOfLines={1} adjustsFontSizeToFit style={st.viewerTitle}>{(title || headline(card)).toUpperCase()}</Text>
          <View style={{ alignItems: 'center', justifyContent: 'center' }}>
            {visible && <Burst size={cardWidth * 1.5} />}
            <FlipCard card={card} width={cardWidth} flipped={flipped} onFlip={() => setFlipped(f => !f)} />
          </View>
          <Text style={st.hint}>{flipped ? 'Tap to flip back' : 'Tap to flip'}</Text>
          {!flipped ? (
            <View style={{ flexDirection: 'row', gap: 12, alignSelf: 'stretch' }}>
              {clip ? <PrimaryButton label="Watch goal" icon={<PlayIcon />} onPress={() => Linking.openURL(clip).catch(() => {})} style={{ flex: 1 }} />
                : <PrimaryButton label="Share card" icon={<ShareIcon color={INK} />} onPress={() => shareCard(card)} style={{ flex: 1 }} />}
              {clip && (
                <Pressable accessibilityRole="button" accessibilityLabel="Share card" onPress={() => shareCard(card)} style={st.iconButton}>
                  <ShareIcon />
                </Pressable>
              )}
            </View>
          ) : (
            <View style={{ gap: 12, alignSelf: 'stretch' }}>
              <PrimaryButton label="Share card" icon={<ShareIcon color={INK} />} onPress={() => shareCard(card)} />
              <GhostButton label="Back to game" onPress={onClose} />
            </View>
          )}
          {!flipped && <GhostButton label="Back to game" onPress={onClose} style={{ borderWidth: 0, minHeight: 36 }} />}
        </View>
      </View>
    </Modal>
  );
}

export { RATIO, palette, matchup };

const st = StyleSheet.create({
  nameFirst: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic', letterSpacing: -0.5, includeFontPadding: false,
    textShadowColor: 'rgba(0,0,0,0.7)', textShadowRadius: 8, textShadowOffset: { width: 0, height: 2 } },
  nameLast: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic', letterSpacing: -1.5, includeFontPadding: false, marginTop: -4,
    textShadowColor: 'rgba(0,0,0,0.75)', textShadowRadius: 10, textShadowOffset: { width: 0, height: 3 } },
  footer: { color: 'rgba(255,255,255,0.9)', fontWeight: '700', textAlign: 'center', letterSpacing: 1.2 },
  backTitle: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic', letterSpacing: -0.5, textAlign: 'center' },
  backName: { color: '#ffffff', fontWeight: '700', textAlign: 'center' },
  backTeam: { color: '#ffffff', fontWeight: '900', fontStyle: 'italic', fontSize: 22 },
  backDate: { color: 'rgba(255,255,255,0.8)', fontWeight: '700', letterSpacing: 3 },
  backTime: { color: '#ffffff', fontWeight: '600', width: 78, fontVariant: ['tabular-nums'] },
  backLabel: { color: '#ffffff', fontWeight: '600', flex: 1 },
  rareBig: { color: LIME, fontWeight: '900', fontStyle: 'italic', letterSpacing: -1, includeFontPadding: false },
  rareText: { color: '#ffffff', fontWeight: '600', textAlign: 'center' },
  signature: { color: 'rgba(255,255,255,0.85)', fontStyle: 'italic', fontWeight: '300', fontFamily: undefined, letterSpacing: 0.5 },
  credit: { color: 'rgba(255,255,255,0.45)', fontSize: 9, textAlign: 'center' },
  viewerTitle: { color: '#ffffff', fontSize: 46, fontWeight: '900', fontStyle: 'italic', letterSpacing: -1.5, textAlign: 'center',
    textShadowColor: 'rgba(0,0,0,0.6)', textShadowRadius: 12 },
  hint: { color: 'rgba(255,255,255,0.85)', fontSize: 16, fontWeight: '500' },
  primary: { flexDirection: 'row', gap: 10, alignItems: 'center', justifyContent: 'center', minHeight: 58, borderRadius: 14, backgroundColor: LIME, paddingHorizontal: 18 },
  primaryText: { color: INK, fontSize: 20, fontWeight: '900' },
  ghost: { minHeight: 52, borderRadius: 14, borderWidth: 1.5, borderColor: 'rgba(255,255,255,0.3)', alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(0,0,0,0.35)' },
  ghostText: { color: '#ffffff', fontSize: 18, fontWeight: '700' },
  iconButton: { width: 58, minHeight: 58, borderRadius: 14, borderWidth: 1.5, borderColor: 'rgba(255,255,255,0.35)', alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(0,0,0,0.35)' },
});
