import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { Theme } from './ui';
import { previewHeading } from './homeEdition.cjs';
import { teamColor } from './teamColors.cjs';
import TeamLogo from './TeamLogo';

const LABEL = { nfl: 'NFL', nba: 'NBA', nhl: 'NHL', ncaaf: 'College football', mlb: 'MLB' };
const GAME_STATE = { pre: 'Pregame', in: 'Live', post: 'Final' };

export default function LeadStory({ lead, line, onPress }) {
  const [broken, setBroken] = useState(null);
  const [creditOpen, setCreditOpen] = useState(false);
  const image = lead.image && broken !== lead.image.uri ? lead.image : null;
  // The photo's date and the credit its license requires open from the small "i".
  const credit = image && [image.caption, image.credit !== image.disclosure ? image.credit : null].filter(Boolean).join(' · ');
  const c = React.useContext(Theme);
  const heading = previewHeading(lead.headline, line);
  const kicker = [LABEL[lead.league] || lead.league.toUpperCase(), GAME_STATE[lead.state], !lead.frozen && heading.day].filter(Boolean).join(' / ');
  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
        <TeamLogo league={lead.league} team={{ abbrev: lead.team }} size={24} />
        <Text style={{ color: c.muted, fontSize: 12, fontWeight: '800', letterSpacing: 0.6 }}>{kicker.toUpperCase()}</Text>
      </View>
      {image && (
        <View style={{ borderRadius: 12, aspectRatio: 2.2, overflow: 'hidden', backgroundColor: image.headshot ? teamColor(lead.league, lead.team) : c.surface }}>
          <Pressable accessibilityRole="button" accessibilityLabel={lead.headline} onPress={onPress} style={StyleSheet.absoluteFill}>
            <Image source={{ uri: image.uri }} recyclingKey={image.uri} cachePolicy="disk" contentFit={image.headshot ? 'contain' : 'cover'}
              contentPosition={image.headshot ? 'bottom' : { left: `${image.focal.x}%`, top: `${image.focal.y}%` }}
              onError={() => setBroken(image.uri)} accessible={false} style={StyleSheet.absoluteFill} />
          </Pressable>
          {(image.testOnly || image.disclosure) && (
            <Text style={[s.badge, image.testOnly && s.badgeTest]}>{[image.testOnly ? 'Test only' : null, image.disclosure].filter(Boolean).join(' · ')}</Text>
          )}
          {!!credit && (
            <Pressable accessibilityRole="button" accessibilityLabel={creditOpen ? credit + '. Hide photo credit' : 'Photo credit'}
              hitSlop={8} onPress={() => setCreditOpen(open => !open)} style={s.info}>
              <Text style={creditOpen ? s.credit : s.infoMark}>{creditOpen ? credit : 'i'}</Text>
            </Pressable>
          )}
        </View>
      )}
      <Pressable accessibilityRole="button" onPress={onPress} style={{ gap: 8 }}>
        <Text accessibilityRole="header" style={{ color: c.fg, fontSize: 22, lineHeight: 27, fontWeight: '800', letterSpacing: -0.4 }}>{heading.title}</Text>
        {!!lead.body && <Text style={{ color: c.muted, fontSize: 15, lineHeight: 21 }}>{lead.header ? lead.header.split(' · ')[0] + '. ' : ''}{lead.body}</Text>}
        <Text style={{ color: c.action, fontSize: 15, fontWeight: '800' }}>Open game →</Text>
      </Pressable>
    </View>
  );
}

const s = StyleSheet.create({
  badgeTest: { backgroundColor: 'rgba(185,28,28,0.92)' },
  info: { position: 'absolute', top: 8, right: 8, maxWidth: '80%', padding: 4 },
  infoMark: { width: 24, height: 24, borderRadius: 12, overflow: 'hidden', backgroundColor: 'rgba(0,0,0,0.45)', color: 'rgba(255,255,255,0.9)', fontSize: 13, lineHeight: 24, fontStyle: 'italic', fontWeight: '700', textAlign: 'center' },
  credit: { backgroundColor: 'rgba(0,0,0,0.75)', color: '#FFF', fontSize: 11, lineHeight: 15, fontWeight: '600', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, overflow: 'hidden' },
  badge: { position: 'absolute', top: 12, left: 12, backgroundColor: 'rgba(0,0,0,0.55)', color: '#FFF', fontSize: 11, fontWeight: '700', paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, overflow: 'hidden' },
});
