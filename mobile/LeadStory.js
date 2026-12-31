import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import TeamLogo from './TeamLogo';
import { teamColor } from './teamColors.cjs';

// The homepage lead on Home, the same story the website leads with (GET /home/edition).
// The picture is the library's approved image for the phone slot, placed at its reviewed
// focal point; with none (or if it fails to load) the card shows the team logo on the team
// color. The card stays dark in both themes, like the website's lead.
const LABEL = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'College football', mlb: 'MLB' };
const GAME_STATE = { pre: 'Pregame', in: 'Live', post: 'Final' };

function Shade({ id, stops }) {
  return (
    <Svg style={StyleSheet.absoluteFill} pointerEvents="none">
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
  const [creditOpen, setCreditOpen] = useState(false);
  const picture = lead.image && broken !== lead.image.uri ? lead.image : null;
  // A photo fills the card. A headshot is a cut-out, so it stands on the team color above the text.
  const face = picture && picture.headshot ? picture : null;
  const image = face ? null : picture;
  // The photo's date and the credit its license requires open from the small "i".
  const credit = picture && [picture.caption, picture.credit !== picture.disclosure ? picture.credit : null].filter(Boolean).join(' · ');
  const color = teamColor(lead.league, lead.team);
  const kicker = [LABEL[lead.league] || lead.league.toUpperCase(), GAME_STATE[lead.state]].filter(Boolean).join(' / ');
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={lead.headline} onPress={onPress}
      style={[s.card, { backgroundColor: image ? '#0b0b0d' : color }]}>
      {image ? (
        <>
          <Image source={{ uri: image.uri }} recyclingKey={image.uri} cachePolicy="disk" contentFit="cover"
            contentPosition={{ left: `${image.focal.x}%`, top: `${image.focal.y}%` }}
            onError={() => setBroken(image.uri)} accessible={false} style={StyleSheet.absoluteFill} />
          <Shade id="leadPhoto" stops={{ list: [['0', '#000', 0.05], ['0.45', '#000', 0.25], ['1', '#000', 0.85]] }} />
          {(image.testOnly || image.disclosure) && (
            <Text style={[s.badge, image.testOnly && s.badgeTest]}>{[image.testOnly ? 'Test only' : null, image.disclosure].filter(Boolean).join(' · ')}</Text>
          )}
        </>
      ) : (
        <Shade id="leadTeam" stops={{ diagonal: true, list: [['0', color, 1], ['0.35', color, 1], ['1', '#0b0b0d', 1]] }} />
      )}
      {face && <Image source={{ uri: face.uri }} recyclingKey={face.uri} cachePolicy="disk" contentFit="contain" contentPosition="bottom"
        onError={() => setBroken(face.uri)} accessible={false} style={s.face} />}
      <View style={s.body}>
        {!picture && <View style={s.logo}><TeamLogo league={lead.league} team={{ abbrev: lead.team }} size={72} onDark /></View>}
        <Text style={s.kicker}>{kicker.toUpperCase()}</Text>
        <Text accessibilityRole="header" style={s.headline}>{lead.headline}</Text>
        {!!lead.body && <Text style={s.text} numberOfLines={4}>{lead.header ? lead.header.split(' · ')[0] + '. ' : ''}{lead.body}</Text>}
        <Text style={s.link}>Open game ›</Text>
      </View>
      {!!credit && (
        <Pressable accessibilityRole="button" accessibilityLabel={creditOpen ? credit + '. Hide photo credit' : 'Photo credit'}
          hitSlop={8} onPress={() => setCreditOpen(open => !open)} style={s.info}>
          <Text style={creditOpen ? s.credit : s.infoMark}>{creditOpen ? credit : 'i'}</Text>
        </Pressable>
      )}
    </Pressable>
  );
}

// Plain StyleSheet on purpose: the lead is a dark panel with white type in both themes.
const s = StyleSheet.create({
  card: { minHeight: 380, borderRadius: 20, overflow: 'hidden', justifyContent: 'flex-end' },
  body: { padding: 20, gap: 10 },
  face: { width: '100%', height: 200, marginTop: 16, marginBottom: -8 },
  logo: { marginBottom: 6 },
  kicker: { color: 'rgba(255,255,255,0.85)', fontSize: 12, fontWeight: '800', letterSpacing: 0.8 },
  headline: { color: '#FFF', fontSize: 30, lineHeight: 33, fontWeight: '900', letterSpacing: -0.5 },
  text: { color: 'rgba(255,255,255,0.88)', fontSize: 15, lineHeight: 21 },
  link: { color: '#FFF', fontSize: 15, fontWeight: '800', marginTop: 2 },
  badgeTest: { backgroundColor: 'rgba(185,28,28,0.92)' },
  info: { position: 'absolute', top: 8, right: 8, maxWidth: '80%', padding: 4 },
  infoMark: { width: 24, height: 24, borderRadius: 12, overflow: 'hidden', backgroundColor: 'rgba(0,0,0,0.45)', color: 'rgba(255,255,255,0.9)', fontSize: 13, lineHeight: 24, fontStyle: 'italic', fontWeight: '700', textAlign: 'center' },
  credit: { backgroundColor: 'rgba(0,0,0,0.75)', color: '#FFF', fontSize: 11, lineHeight: 15, fontWeight: '600', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, overflow: 'hidden' },
  badge: { position: 'absolute', top: 12, left: 12, backgroundColor: 'rgba(0,0,0,0.55)', color: '#FFF', fontSize: 11, fontWeight: '700', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, overflow: 'hidden' },
});
