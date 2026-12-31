import React, { useContext, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { Theme } from '../ui';

// The section break: 10 px, edge to edge. Black in dark mode, the recessed neutral in light.
export function Band({ inset = 20 }) {
  const c = useContext(Theme);
  return <View accessible={false} style={{ height: 10, marginHorizontal: -inset, backgroundColor: c.dark ? '#000000' : c.line }} />;
}

export function Heading({ title, right, onRight }) {
  const c = useContext(Theme);
  return (
    <View style={styles.headingRow}>
      <Text accessibilityRole="header" style={[styles.heading, { color: c.fg }]}>{title}</Text>
      {!!right && (onRight
        ? <Pressable accessibilityRole="button" onPress={onRight} style={styles.touch}><Text style={[styles.action, { color: c.action }]}>{right}</Text></Pressable>
        : <Text style={{ color: c.muted, fontSize: 14, fontWeight: '700' }}>{right}</Text>)}
    </View>
  );
}

function StoryImage({ uri, headshot, width = 120, height = 84 }) {
  const c = useContext(Theme);
  const [broken, setBroken] = useState(false);
  if (broken) return null;
  return <Image source={{ uri }} contentFit={headshot ? 'contain' : 'cover'} contentPosition={headshot ? 'bottom' : 'center'} cachePolicy="disk" onError={() => setBroken(true)} accessible={false}
    style={{ width, height, borderRadius: 10, backgroundColor: c.line }} />;
}

// A missing or failed thumbnail leaves the full text column available.
export function StoryRow({ title, meta, uri, headshot, onPress, role = 'link' }) {
  const c = useContext(Theme);
  return (
    <Pressable accessibilityRole={role} onPress={onPress} style={styles.storyRow}>
      {!!uri && <StoryImage key={uri} headshot={headshot} uri={uri} width={100} height={76} />}
      <View style={{ flex: 1, minWidth: 0, gap: 6 }}>
        <Text style={{ color: c.fg, fontSize: 17, fontWeight: '800', lineHeight: 22 }}>{title}</Text>
        <Text style={{ color: c.muted, fontSize: 13 }}>{meta.filter(Boolean).join('  ·  ')}</Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  headingRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 },
  heading: { fontSize: 24, fontWeight: '900', letterSpacing: -0.6, flexShrink: 1 },
  action: { fontSize: 15, fontWeight: '800' },
  touch: { minHeight: 36, justifyContent: 'center' },
  storyRow: { flexDirection: 'row', alignItems: 'center', gap: 14 },
});
