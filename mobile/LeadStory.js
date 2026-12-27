import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import TeamLogo from './TeamLogo';
import { teamColor } from './teamColors.cjs';

// The homepage lead on Home, the same story the website leads with (GET /home/edition).
// The picture is the library's image for the phone slot, placed at its focal point in a band
// above the headline; with none (or if it fails to load) the card shows the team logo on the
// team color. The card stays dark in both themes, like the website's lead.
const LABEL = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'College football', mlb: 'MLB' };

function Shade({ id, stops }) {
  return (
    // width and height are set as well as absoluteFill: without them the web build draws the
    // svg at its 150px default, so the shade covered only the top of the card.
    <Svg width="100%" height="100%" style={StyleSheet.absoluteFill} pointerEvents="none">
      <Defs>
        <LinearGradient id={id} x1="0" y1="0" x2={stops.diagonal ? '1' : '0'} y2="1">
          {stops.list.map(([offset, color, opacity]) => <Stop key={offset} offset={offset} stopColor={color} stopOpacity={opacity} />)}
        </LinearGradient>
      </Defs>
      <Rect width="100%" height="100%" fill={`url(#${id})`} />
    </Svg>
  );
}

export default function LeadStory({ lead, onPress }) {
  const [broken, setBroken] = useState(null);
  const image = lead.image && broken !== lead.image.uri ? lead.image : null;
  const color = teamColor(lead.league, lead.team);
  const kicker = [LABEL[lead.league] || lead.league.toUpperCase(), lead.frozen ? 'Before the game' : 'Pregame'].join(' / ');
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={lead.headline} onPress={onPress}
      style={[s.card, image && s.cardWithBand, { backgroundColor: image ? '#0b0b0d' : color }]}>
      {image ? (
        // The picture gets its own band above the text, so a long headline never covers the
        // athlete's face. The band fades into the card's dark ground at its foot.
        <View style={s.band}>
          <Image source={{ uri: image.uri }} recyclingKey={image.uri} cachePolicy="disk" contentFit="cover"
            contentPosition={{ left: `${image.focal.x}%`, top: `${image.focal.y}%` }}
            onError={() => setBroken(image.uri)} accessible={false} style={StyleSheet.absoluteFill} />
          <Shade id="leadPhoto" stops={{ list: [['0', '#0b0b0d', 0], ['0.7', '#0b0b0d', 0], ['1', '#0b0b0d', 1]] }} />
          {(image.testOnly || image.disclosure) && (
            <Text style={[s.badge, image.testOnly && s.badgeTest]}>{[image.testOnly ? 'Test only' : null, image.disclosure].filter(Boolean).join(' · ')}</Text>
          )}
        </View>
      ) : (
        <Shade id="leadTeam" stops={{ diagonal: true, list: [['0', color, 1], ['0.35', color, 1], ['1', '#0b0b0d', 1]] }} />
      )}
      <View style={[s.body, image && s.bodyUnderBand]}>
        {!image && <View style={s.logo}><TeamLogo league={lead.league} team={{ abbrev: lead.team }} size={72} onDark /></View>}
        <Text style={s.kicker}>{kicker.toUpperCase()}</Text>
        <Text accessibilityRole="header" style={s.headline}>{lead.headline}</Text>
        {!!lead.body && <Text style={s.text} numberOfLines={4}>{lead.header ? lead.header.split(' · ')[0] + '. ' : ''}{lead.body}</Text>}
        <Text style={s.link}>Explore the research ›</Text>
      </View>
    </Pressable>
  );
}

// Plain StyleSheet on purpose: the lead is a dark panel with white type in both themes.
const s = StyleSheet.create({
  card: { minHeight: 380, borderRadius: 20, overflow: 'hidden', justifyContent: 'flex-end' },
  cardWithBand: { justifyContent: 'flex-start' },
  body: { padding: 20, gap: 10 },
  band: { width: '100%', aspectRatio: 4 / 3 },
  bodyUnderBand: { paddingTop: 8 },
  logo: { marginBottom: 6 },
  kicker: { color: 'rgba(255,255,255,0.85)', fontSize: 12, fontWeight: '800', letterSpacing: 0.8 },
  headline: { color: '#FFF', fontSize: 30, lineHeight: 33, fontWeight: '900', letterSpacing: -0.5 },
  text: { color: 'rgba(255,255,255,0.88)', fontSize: 15, lineHeight: 21 },
  link: { color: '#FFF', fontSize: 15, fontWeight: '800', marginTop: 2 },
  badgeTest: { backgroundColor: 'rgba(185,28,28,0.92)' },
  badge: { position: 'absolute', bottom: 10, right: 12, backgroundColor: 'rgba(0,0,0,0.55)', color: '#FFF', fontSize: 11, fontWeight: '700', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, overflow: 'hidden' },
});
