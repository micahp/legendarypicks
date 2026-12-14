import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, SectionList, StyleSheet, Text, View } from 'react-native';
import { getJson } from './apiClient.cjs';

const leagueOrder = ['nfl', 'mlb', 'nba', 'nhl', 'mls', 'ncaaf', 'ufc', 'tennis', 'esports'];
const label = key => ({ home: 'All leagues', tennis: 'Tennis', esports: 'Esports', wc: 'FIFA World Cup' }[key] || key?.toUpperCase());
const list = value => Array.isArray(value) ? value : [];
const time = value => Date.parse(value) || 0;
const dateLabel = value => time(value) ? new Date(value).toLocaleDateString() : null;
const unique = (rows, field) => rows.filter((row, index) => rows.findIndex(candidate => candidate[field] === row[field]) === index);

export default function NativeNews({ story, onStory, openExternal }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  // Pull-to-refresh spinner. Separate from `loading` so a first load shows one spinner, not two.
  const [pulling, setPulling] = useState(false);
  const [revision, setRevision] = useState(0);
  const [league, setLeague] = useState('home');
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    getJson('/news', { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) setData(value);
    }).catch(() => {
      if (!controller.signal.aborted) setError(true);
    }).finally(() => {
      if (!controller.signal.aborted) { setLoading(false); setPulling(false); }
    });
    return () => controller.abort();
  }, [revision]);

  const leagues = data?.leagues || {};
  const allKeys = [...new Set(Object.keys(leagues).filter(key => key !== 'unclassified')
    .map(key => ['atp', 'wta'].includes(key) ? 'tennis' : key))];
  const tabs = ['home', ...leagueOrder.filter(key => allKeys.includes(key)),
    ...allKeys.filter(key => !leagueOrder.includes(key)).sort()];
  const selected = tabs.includes(league) ? league : 'home';
  const feeds = selected === 'home' ? Object.values(leagues)
    : selected === 'tennis' ? [leagues.atp, leagues.wta] : [leagues[selected]];
  const conversations = unique((selected === 'home' ? list(data?.conversations).filter(row => row.league !== 'esports')
    : feeds.flatMap(feed => list(feed?.conversations))).filter(row => row?.conv_id), 'conv_id')
    .sort((a, b) => time(b.story_time || b.generated_at) - time(a.story_time || a.generated_at));
  const articles = unique(feeds.flatMap(feed => [...list(feed?.narratives), ...list(feed?.granular)])
    .filter(row => row?.id != null && (selected !== 'home' || row.league !== 'esports')), 'id')
    .sort((a, b) => time(b.published) - time(a.published));
  const sections = [
    { title: selected === 'home' ? 'Conversations across leagues' : 'Conversations', kind: 'conversation', data: conversations },
    { title: 'More news', kind: 'article', data: articles },
  ].filter(section => section.data.length);
  const refresh = () => { setPulling(true); setRevision(value => value + 1); };

  return (
    <View style={styles.root}>
      <View style={[styles.root, story && styles.hidden]}>
        <Text accessibilityRole="header" style={styles.heading}>News</Text>
        <View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabs}>
            {tabs.map(key => (
              <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: key === selected }}
                style={[styles.tab, key === selected && styles.active]} onPress={() => setLeague(key)}>
                <Text style={styles.text}>{label(key)}</Text>
              </Pressable>
            ))}
          </ScrollView>
        </View>
        {error && <Pressable accessibilityRole="button" onPress={() => setRevision(value => value + 1)} style={styles.row}>
          <Text style={styles.text}>Unable to load news. Try again.</Text>
        </Pressable>}
        <SectionList sections={sections} keyExtractor={item => String(item.conv_id ?? item.id)}
          refreshing={pulling} onRefresh={refresh} stickySectionHeadersEnabled={false}
          ListEmptyComponent={loading ? <ActivityIndicator color="#22c55e" /> : !error
            ? <Text style={styles.muted}>No news available for {label(selected)}.</Text> : null}
          renderSectionHeader={({ section }) => <Text accessibilityRole="header" style={styles.section}>{section.title}</Text>}
          renderItem={({ item, section }) => {
            const conversation = section.kind === 'conversation';
            return (
              <Pressable accessibilityRole={conversation ? 'button' : 'link'} style={styles.row}
                onPress={() => conversation ? onStory(item) : openExternal(item.url)}>
                <Text style={styles.muted}>{[label(item.league), item.source, dateLabel(item.story_time || item.published)].filter(Boolean).join(' · ')}</Text>
                <Text style={styles.text}>{item.title || item.headline}</Text>
                {conversation && !!item.narrative && <Text numberOfLines={2} style={styles.muted}>{item.narrative}</Text>}
                {!conversation && !!item.key_player && <Text style={styles.link}>{item.key_player}</Text>}
              </Pressable>
            );
          }} />
      </View>
      {story && <ScrollView key={story.conv_id} contentContainerStyle={styles.detail}>
        <Text style={styles.muted}>{[label(story.league), dateLabel(story.story_time || story.generated_at)].filter(Boolean).join(' · ')}</Text>
        <Text accessibilityRole="header" style={styles.heading}>{story.title}</Text>
        {!!story.narrative && <Text style={styles.text}>{story.narrative}</Text>}
        {!!story.paragraph && <Text style={styles.muted}>{story.paragraph}</Text>}
        {list(story.sources).map((source, index) => <Pressable key={index} accessibilityRole="link"
          onPress={() => openExternal(source.url)} style={styles.row}>
          <Text style={styles.link}>{source.headline || source.source}</Text>
          {!!source.headline && <Text style={styles.muted}>{source.source}</Text>}
        </Pressable>)}
      </ScrollView>}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  hidden: { display: 'none' },
  heading: { fontSize: 27, fontWeight: '800', color: '#e5e5e5', paddingHorizontal: 16, paddingVertical: 8 },
  tabs: { paddingHorizontal: 16, paddingBottom: 12, gap: 8 },
  tab: { minHeight: 44, justifyContent: 'center', borderRadius: 22, paddingHorizontal: 14, backgroundColor: '#18181b' },
  active: { backgroundColor: '#14532d' },
  section: { color: '#9ca3af', fontSize: 14, fontWeight: '700', margin: 16 },
  row: { padding: 14, marginHorizontal: 16, marginBottom: 8, borderRadius: 12, backgroundColor: '#18181b', gap: 5 },
  text: { color: '#e5e5e5', fontSize: 16, fontWeight: '600' },
  muted: { color: '#9ca3af', fontSize: 14, lineHeight: 21 },
  detail: { paddingHorizontal: 16, paddingBottom: 24, gap: 12 },
  link: { color: '#4ade80', fontSize: 15 },
});
