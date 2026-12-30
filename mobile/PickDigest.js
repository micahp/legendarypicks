import React, { useEffect, useState } from 'react';
import { Linking, Modal, Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { themedSheet } from './themed';

function Source({ fact, s }) {
  if (!fact?.source || !/^https:\/\//i.test(fact.url || '')) return null;
  return <Text accessibilityRole="link" style={s.link}
    onPress={() => Linking.openURL(fact.url).catch(() => {})}>{fact.source} ↗</Text>;
}

export default function PickDigest({ match }) {
  const s = useStyles();
  const [open, setOpen] = useState(false);
  const [compare, setCompare] = useState(false);
  const [expired, setExpired] = useState(false);
  const { digest: d, startTime } = match;
  useEffect(() => {
    setExpired(startTime <= Date.now());
    const timer = setTimeout(() => setExpired(true), Math.max(0, startTime - Date.now()));
    return () => clearTimeout(timer);
  }, [startTime]);
  if (expired || !d?.sections?.length) return null;
  const close = () => { setOpen(false); setCompare(false); };
  const label = d.ai ? 'AI digest' : 'Matchup digest';
  return <>
    <Pressable style={s.card} accessibilityRole="button" accessibilityHint="Read matchup research"
      onPress={() => { if (startTime > Date.now()) setOpen(true); }}>
      <View style={s.row}><Text style={s.tag}>✦  {label}</Text><Text style={s.meta}>Read  ›</Text></View>
      <Text style={s.headline} numberOfLines={3}>{d.headline}</Text>
    </Pressable>
    {open && <Modal visible transparent animationType="slide" onRequestClose={close}>
      <View style={s.backdrop}>
        <Pressable accessibilityLabel="Dismiss digest" onPress={close} style={{ flex: 1 }} />
        <SafeAreaView edges={['bottom']} style={s.sheet} accessibilityViewIsModal>
          <View style={s.row}>
            <Text style={s.tag}>✦  {label}</Text>
            <Pressable accessibilityRole="button" onPress={close} hitSlop={10}><Text style={s.link}>Done</Text></Pressable>
          </View>
          <ScrollView contentContainerStyle={s.content}>
            <Text style={s.meta}>{match.teamA} vs {match.teamB}</Text>
            <Text accessibilityRole="header" style={s.title}>{d.headline}</Text>
            {d.sections.map((part, i) => <View key={i} style={s.group}>
              <Text style={s.headline}>{part.title}</Text>
              <Text style={s.body}>{part.text}</Text>
              <Source fact={part} s={s} />
              {part.refs?.map(n => <Source key={n} fact={d.evidence[n]} s={s} />)}
            </View>)}
            <Text style={s.meta}>{d.ai ? 'Generated' : 'Scoreboard updated'} {new Date(d.asOf).toLocaleString()} · LP scoreboard{d.ai ? ' · AI can make mistakes' : ''}</Text>
            {d.preview && <View style={s.group}>
              <Pressable accessibilityRole="button" accessibilityState={{ expanded: compare }} onPress={() => setCompare(!compare)}>
                <Text style={s.link}>{compare ? 'Hide LP preview  −' : 'Compare with LP preview  +'}</Text>
              </Pressable>
              {compare && <Text style={s.body}>{d.preview}</Text>}
            </View>}
          </ScrollView>
          <Pressable accessibilityRole="button" style={s.back} onPress={close}>
            <Text style={s.headline}>Back to picks</Text>
          </Pressable>
        </SafeAreaView>
      </View>
    </Modal>}
  </>;
}

const useStyles = themedSheet({
  card: { marginTop: 14, padding: 14, backgroundColor: '#18181b', borderRadius: 15, gap: 6 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  tag: { color: '#6ee7b7', fontSize: 14, fontWeight: '600' },
  meta: { color: '#a1a1aa', fontSize: 13, lineHeight: 19 },
  headline: { color: '#fafafa', fontSize: 16, lineHeight: 22, fontWeight: '700' },
  title: { color: '#fafafa', fontSize: 25, lineHeight: 31, fontWeight: '800' },
  body: { color: '#e4e4e7', fontSize: 16, lineHeight: 24 },
  backdrop: { flex: 1, backgroundColor: 'rgba(0,0,0,0.48)', justifyContent: 'flex-end' },
  sheet: { maxHeight: '87%', backgroundColor: '#18181b', paddingTop: 20, paddingHorizontal: 20,
    borderTopLeftRadius: 24, borderTopRightRadius: 24 },
  content: { paddingVertical: 18, gap: 16 },
  group: { gap: 6 },
  link: { color: '#6ee7b7', fontSize: 15, lineHeight: 23, fontWeight: '600' },
  back: { alignItems: 'center', padding: 14, borderRadius: 24, backgroundColor: '#27272a', marginBottom: 8 },
});
