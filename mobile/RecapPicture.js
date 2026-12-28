import React, { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { teamColor } from './teamColors.cjs';

// NFL recap picture on News and Home (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md): the
// free photo chosen for the headline with its label and credit, or LP's own score graphic when
// there is none or the photo fails to load. The graphic needs no logo and no remote file.
export function ScoreGraphic({ fallback, height = 120 }) {
  const color = side => side.color || teamColor(fallback.league, side.abbrev);
  const team = (side, which) => (
    <View style={[s.side, fallback.winner && fallback.winner !== which && s.dim]}>
      <Text style={s.abbrev}>{side.abbrev}</Text>
      <Text style={s.score}>{side.score}</Text>
    </View>
  );
  return (
    <View accessibilityRole="image" testID="score-graphic"
      accessibilityLabel={`Final: ${fallback.away.name} ${fallback.away.score}, ${fallback.home.name} ${fallback.home.score}`}
      style={[s.graphic, { height }]}>
      <View style={[StyleSheet.absoluteFill, s.split]}>
        <View style={[s.half, { backgroundColor: color(fallback.away) }]} />
        <View style={[s.half, { backgroundColor: color(fallback.home) }]} />
      </View>
      <View style={s.row}>{team(fallback.away, 'away')}<Text style={s.final}>FINAL</Text>{team(fallback.home, 'home')}</View>
      {!!fallback.stat && <Text style={s.stat} numberOfLines={2}>{fallback.stat}</Text>}
    </View>
  );
}

export default function RecapPicture({ picture, height = 180, muted }) {
  const [broken, setBroken] = useState(null);
  if (!picture) return null;
  const image = picture.image && broken !== picture.image.id ? picture.image : null;
  if (!image) return picture.fallback ? <ScoreGraphic fallback={picture.fallback} height={height * 0.7} /> : null;
  const open = url => url && Linking.openURL(url).catch(() => {});
  return (
    <View>
      <View style={[s.photo, { height }]}>
        <Image source={{ uri: image.uri }} recyclingKey={image.uri} cachePolicy="disk" contentFit="cover"
          contentPosition={{ left: `${image.focal.x}%`, top: `${image.focal.y}%` }} accessibilityLabel={image.alt}
          onError={() => setBroken(image.id)} style={StyleSheet.absoluteFill} />
        {!!image.caption && <Text style={s.caption}>{image.caption}</Text>}
      </View>
      <Pressable accessibilityRole="link" onPress={() => open(image.source || image.license)}>
        <Text style={[s.credit, muted]}>
          Photo: {image.credit}{image.licenseName ? ` (${image.licenseName})` : ''}{image.changes ? `. ${image.changes}` : ''}
        </Text>
      </Pressable>
    </View>
  );
}

const s = StyleSheet.create({
  graphic: { borderRadius: 8, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', marginBottom: 8 },
  split: { flexDirection: 'row' },
  half: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 24 },
  side: { alignItems: 'center' },
  dim: { opacity: 0.7 },
  abbrev: { color: '#FFF', fontSize: 20, fontWeight: '900' },
  score: { color: '#FFF', fontSize: 32, fontWeight: '900', fontVariant: ['tabular-nums'] },
  final: { color: 'rgba(255,255,255,0.8)', fontSize: 11, fontWeight: '800', letterSpacing: 1.5 },
  stat: { color: 'rgba(255,255,255,0.92)', fontSize: 12, fontWeight: '600', marginTop: 4, paddingHorizontal: 12, textAlign: 'center' },
  photo: { borderRadius: 8, overflow: 'hidden', backgroundColor: '#111' },
  caption: { position: 'absolute', top: 8, left: 8, backgroundColor: 'rgba(0,0,0,0.6)', color: '#FFF', fontSize: 10,
    fontWeight: '700', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, overflow: 'hidden' },
  credit: { fontSize: 11, color: '#8a8a8f', marginTop: 4, marginBottom: 6 },
});
