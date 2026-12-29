import React, { useContext } from 'react';
import { Pressable, Text, View } from 'react-native';
import Svg, { Line, Rect, Text as SvgText } from 'react-native-svg';
import { Theme } from '../ui';
import TeamLogo from '../TeamLogo';
import { LEAGUE_LABEL, appPath, num, rateText, stampCT, windowResult } from '../homeEdition.cjs';

// The website's FREE RESEARCH card (components/HomeEdition/ResearchChart.tsx), the card the
// website shows beside the lead: the last five games against tonight's line, L5/L10/L20 and
// Explore prop history. Same rule as the web: green cleared the line, grey stayed under it.

export const homeColors = c => ({
  card: c.dark ? c.surface : c.bg,          // white bordered cards in light, as the web's
  sunk: c.dark ? '#27272A' : c.surface,
  pos: c.dark ? '#22C55E' : '#16A34A',
  kicker: c.brand,
  accent: c.action,
  onAccent: c.on,
});

export function LineBars({ bars, line, height = 170 }) {
  const c = useContext(Theme), k = homeColors(c);
  const shown = (bars || []).slice(0, 5);
  if (!shown.length || !Number.isFinite(line)) return null;
  const top = Math.max(line * 1.3, ...shown.map(b => b.value)) || 1;
  const W = 340, H = height, padL = 4, padR = 34, padT = 22, padB = 24;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const slot = plotW / shown.length;
  const bw = Math.min(46, slot * 0.66);
  const y = v => padT + plotH - (Math.max(0, v) / top) * plotH;
  return (
    <Svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} accessibilityLabel={`Last ${shown.length} games against a line of ${num(line)}`}>
      <Line x1={padL} x2={W - padR} y1={padT + plotH} y2={padT + plotH} stroke={c.line} strokeWidth="1" />
      {shown.map((b, i) => {
        const x = padL + slot * i + (slot - bw) / 2;
        return (
          <React.Fragment key={`${b.date}-${i}`}>
            <Rect x={x} y={y(b.value)} width={bw} height={Math.max(1, padT + plotH - y(b.value))} rx="2"
              fill={b.cleared ? k.pos : c.muted} fillOpacity={b.cleared ? 1 : 0.5} />
            <SvgText x={x + bw / 2} y={y(b.value) - 5} textAnchor="middle" fill={c.fg} fontSize="12" fontWeight="800">{num(b.value)}</SvgText>
            <SvgText x={x + bw / 2} y={H - 6} textAnchor="middle" fill={c.muted} fontSize="11" fontWeight="600">{b.opponent}</SvgText>
          </React.Fragment>
        );
      })}
      <Line x1={padL} x2={W - padR + 2} y1={y(line)} y2={y(line)} stroke={k.pos} strokeWidth="1.5" strokeDasharray="5 4" />
      <SvgText x={W - padR + 5} y={y(line) + 4} fill={k.pos} fontSize="11" fontWeight="700">{num(line)}</SvgText>
    </Svg>
  );
}

export function Windows({ windows, league, size = 'lg' }) {
  const c = useContext(Theme);
  if (!windows || !windows.length) return null;
  return (
    <View style={{ flexDirection: 'row' }}>
      {windows.map((w, i) => {
        const { pct, graded, pushes } = windowResult(w, league);
        return (
          <View key={w.games} style={{ flex: 1, alignItems: 'center', paddingHorizontal: 6, borderLeftWidth: i ? 1 : 0, borderColor: c.line }}>
            <Text style={{ color: c.muted, fontSize: size === 'lg' ? 13 : 11 }}>Last {w.games}</Text>
            <Text style={{ color: c.fg, fontSize: size === 'lg' ? 28 : 18, fontWeight: '900', fontVariant: ['tabular-nums'] }}>{rateText(pct)}</Text>
            <Text style={{ color: c.muted, fontSize: 11, fontVariant: ['tabular-nums'] }}>{w.cleared}/{graded}{pushes > 0 ? ` · ${pushes} ${pushes === 1 ? "push" : "pushes"}` : ""}</Text>
          </View>
        );
      })}
    </View>
  );
}

export default function ResearchCard({ card, navigate, kicker = 'FREE RESEARCH' }) {
  const c = useContext(Theme), k = homeColors(c);
  if (!card) return null;
  const path = appPath(card.history);
  return (
    <View style={{ backgroundColor: k.card, borderColor: c.line, borderWidth: 1, borderRadius: 18, padding: 18, gap: 4 }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text style={{ color: k.kicker, fontSize: 12, fontWeight: '900', letterSpacing: 0.8 }}>{kicker}</Text>
        <Text style={{ color: c.muted, fontSize: 11, fontWeight: '600' }}>{LEAGUE_LABEL[card.league] || card.league}</Text>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 }}>
        <TeamLogo league={card.league} team={{ abbrev: card.team }} size={22} />
        <Text style={{ color: c.muted, fontSize: 13, fontWeight: '800' }}>{card.team}</Text>
        <Text numberOfLines={1} style={{ color: c.fg, fontSize: 24, fontWeight: '900', letterSpacing: -0.5, flexShrink: 1 }}>{card.player}</Text>
      </View>
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 12 }}>
        <Text style={{ color: c.muted, fontSize: 14, flexShrink: 1 }}>{card.market_label} · {card.provider}</Text>
        <Text style={{ color: c.fg, fontSize: 30, fontWeight: '900', fontVariant: ['tabular-nums'] }}>{num(card.line)}</Text>
      </View>
      <View style={{ marginTop: 8 }}><LineBars bars={card.chart} line={card.line} /></View>
      <View style={{ borderTopWidth: 1, borderColor: c.line, paddingTop: 12, marginTop: 4 }}><Windows windows={card.windows} league={card.league} /></View>
      <Text style={{ color: c.muted, fontSize: 11, lineHeight: 15, marginTop: 6 }}>
        Every past game read against today's {num(card.line)}. Line captured {stampCT(card.captured_at)}.
      </Text>
      {path && (
        <Pressable accessibilityRole="button" onPress={() => navigate(path)}
          style={{ marginTop: 12, minHeight: 46, borderRadius: 12, backgroundColor: k.accent, alignItems: 'center', justifyContent: 'center' }}>
          <Text style={{ color: k.onAccent, fontSize: 14, fontWeight: '800' }}>Explore prop history →</Text>
        </Pressable>
      )}
    </View>
  );
}
