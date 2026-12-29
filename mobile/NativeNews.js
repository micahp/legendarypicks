import React, { useEffect, useState, useContext } from 'react';
import { ActivityIndicator, Image, Pressable, ScrollView, SectionList, StyleSheet, Text, View } from 'react-native';
import { Theme } from './ui';
import { getJson } from './apiClient.cjs';
import { gameStories, gameStoryLabel, gameStoryPath, feedKey, mergeFeed, recapPicture } from './gameStoryFeed.cjs';
import RecapPicture from './RecapPicture';
import SportIcon from './SportIcon';

const leagueOrder = ['nfl', 'mlb', 'nba', 'nhl', 'mls', 'ncaaf', 'ufc', 'tennis', 'esports'];
const label = key => ({ home: 'All leagues', tennis: 'Tennis', esports: 'Esports', wc: 'FIFA World Cup' }[key] || key?.toUpperCase());
const list = value => Array.isArray(value) ? value : [];
const time = value => Date.parse(value) || 0;
const dateLabel = value => time(value) ? new Date(value).toLocaleDateString() : null;
const unique = (rows, field) => rows.filter((row, index) => rows.findIndex(candidate => candidate[field] === row[field]) === index);

export function GameStoryDetail({ story, navigate }) {
  const c = useContext(Theme), styles = makeStyles(c);
  const [article, setArticle] = useState(null);
  const [error, setError] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setArticle(null); setError(false);
    getJson(gameStoryPath(story), {signal:controller.signal}).then(value => {
      if (value?.id !== story.id || typeof value.body !== 'string' || !value.body.trim()) throw Error('Story unavailable');
      if (!controller.signal.aborted) setArticle(value);
    }).catch(() => {if (!controller.signal.aborted) setError(true);});
    return () => controller.abort();
  }, [story.id, revision]);
  return <ScrollView contentContainerStyle={styles.detail}>
    <Text style={styles.muted}>{label(story.league)} · {gameStoryLabel(story)}</Text>
    <Text accessibilityRole="header" style={styles.articleTitle}>{article?.title || story.title}</Text>
    {story.kind === 'recap' && <RecapPicture picture={recapPicture(article || story)} height={220} muted={styles.muted} />}
    <Text style={styles.muted}>Legendary Picks · {dateLabel(article?.story_time || story.story_time)}</Text>
    {article ? <Text style={styles.articleBody}>{article.body}</Text> : error ?
      <Pressable accessibilityRole="button" onPress={()=>setRevision(n=>n+1)}><Text style={styles.link}>Story no longer available or failed to load. Try again.</Text></Pressable> :
      <ActivityIndicator color={c.action} />}
    <Pressable accessibilityRole="button" style={styles.gameLink}
      onPress={()=>navigate('/game/'+encodeURIComponent(story.league)+'/'+encodeURIComponent(story.game_id))}>
      <Text style={styles.link}>View matchup & scores</Text>
    </Pressable>
  </ScrollView>;
}

export default function NativeNews({ onStory, openExternal, active=true }) {
  const c = useContext(Theme), styles = makeStyles(c);
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [pulling, setPulling] = useState(false);
  const [revision, setRevision] = useState(0);
  const [league, setLeague] = useState('home');
  const [gameData, setGameData] = useState({});
  const [editorial, setEditorial] = useState(null);
  const [editorialError, setEditorialError] = useState(false);
  const [gameError, setGameError] = useState(false);
  const [gameLoading, setGameLoading] = useState(false);
  const [clock, setClock] = useState(Date.now());
  useEffect(() => {
    if (!active) return;
    setClock(Date.now());
    const timer=setInterval(()=>setClock(Date.now()),30000);
    return ()=>clearInterval(timer);
  }, [active]);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    setLoading(true);
    setError(false);
    getJson('/news', { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) setData(value);
    }).catch(() => {
      if (!controller.signal.aborted) setError(true);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [revision, active]);

  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    setGameError(false); setGameLoading(true);
    const query = league === 'home' ? [''] : league === 'tennis' ? ['atp','wta'] : [league];
    Promise.all(query.map(key=>getJson('/news/game-stories?limit=20'+(key?'&league='+encodeURIComponent(key):''),{signal:controller.signal})))
      .then(results=>{
        if (results.some(result=>!Array.isArray(result?.stories))) throw Error('Invalid game feed');
        if (!controller.signal.aborted) setGameData(old=>({...old,[league]:{
          stories:results.flatMap(result=>result.stories), leagues:results.flatMap(result=>list(result.leagues))
        }}));
      }).catch(()=>{if (!controller.signal.aborted) {setGameError(true);setGameData(old=>({...old,[league]:null}));}})
      .finally(()=>{if (!controller.signal.aborted) setGameLoading(false);});
    return ()=>controller.abort();
  }, [league, revision, active]);
  useEffect(() => {
    if (!active) return;
    const controller = new AbortController();
    setEditorial(null);
    setEditorialError(false);
    getJson('/news/editorial' + (league === 'home' ? '' : '?league=' + encodeURIComponent(league)),
      {signal: controller.signal}).then(value => {
      if (!Array.isArray(value?.featured) || !Array.isArray(value?.latest) || !Array.isArray(value?.leagues))
        throw Error('Invalid editorial feed');
      if (!controller.signal.aborted) setEditorial({league, ...value});
    }).catch(() => { if (!controller.signal.aborted) setEditorialError(true); });
    return () => controller.abort();
  }, [league, revision, active]);
  const leagues = data?.leagues || {};
  const allKeys = [...new Set([...Object.keys(leagues), ...list(editorial?.leagues), ...list(gameData.home?.leagues), ...list(gameData[league]?.leagues), ...(league==='home'?[]:[league])].filter(key => key !== 'unclassified')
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
  const gameCards = gameStories(gameData[selected],clock);
  const featured = mergeFeed(conversations, gameCards);
  const sections = [
    { title: 'Featured', kind: 'featured', data: editorial?.league === selected ? editorial.featured : [] },
    { title: 'Latest news', kind: 'article', data: editorial?.league === selected ? editorial.latest : [] },
    { title: 'News & analysis', kind: 'conversation', data: featured },
    // Backward compatibility while a client or server is upgraded independently.
    { title: 'More news', kind: 'article', data: editorialError ? articles : [] },
  ].filter(section => section.data.length);
  useEffect(() => { if (!loading && !gameLoading) setPulling(false); }, [loading, gameLoading]);
  const refresh = () => { setPulling(true); setRevision(value => value + 1); };

  return (
    <View style={styles.root}>
      <View style={styles.root}>
        <Text accessibilityRole="header" style={styles.heading}>News</Text>
        <View>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.tabs}>
            {tabs.map(key => (
              <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: key === selected }}
                style={[styles.tab, key === selected && styles.active]} onPress={() => setLeague(key)}>
                <View style={styles.tabInner}>
                  <SportIcon sport={key} size={18} color={c.fg} />
                  <Text style={styles.text}>{label(key)}</Text>
                </View>
              </Pressable>
            ))}
          </ScrollView>
        </View>
        {error && <Pressable accessibilityRole="button" onPress={refresh} style={styles.row}>
          <Text style={styles.text}>Unable to load news. Try again.</Text>
        </Pressable>}
        {editorialError && <Pressable accessibilityRole="button" onPress={refresh} style={styles.row}>
          <Text style={styles.muted}>Featured news unavailable. Try again.</Text>
        </Pressable>}
        {gameError && <Pressable accessibilityRole="button" onPress={refresh} style={styles.row}><Text style={styles.muted}>Game stories unavailable. Try again.</Text></Pressable>}
        <SectionList sections={sections} keyExtractor={item => item.conv_id || item.kind ? feedKey(item) : 'article:'+item.id}
          refreshing={pulling} onRefresh={refresh} stickySectionHeadersEnabled={false}
          ListEmptyComponent={loading || gameLoading || (!editorial && !editorialError) ? <ActivityIndicator color={c.action} /> : !error
            ? <Text style={styles.muted}>No news available for {label(selected)}.</Text> : null}
          renderSectionHeader={({ section }) => <Text accessibilityRole="header" style={styles.section}>{section.title}</Text>}
          renderItem={({ item, section, index }) => {
            const conversation = section.kind === 'conversation';
            const isFeatured = section.kind === 'featured';
            const isLead = isFeatured && index === 0;
            return (
              <Pressable accessibilityRole={conversation ? 'button' : 'link'} style={[styles.row, isLead && styles.lead]}
                onPress={() => conversation ? onStory(item) : openExternal(item.url)}>
                {isFeatured && !!item.image_url && <Image source={{uri:item.image_url}} resizeMode="cover"
                  style={isLead ? styles.leadImage : styles.featureImage} />}
                {item.kind === 'recap' && <RecapPicture picture={recapPicture(item)} muted={styles.muted} />}
                <Text style={styles.muted}>{[label(item.league), item.kind ? gameStoryLabel(item) : item.source, item.source_count > 1 && !conversation ? item.source_count + ' sources' : null, dateLabel(item.story_time || item.published)].filter(Boolean).join(' · ')}</Text>
                <Text style={isLead ? styles.articleTitle : styles.text}>{item.title || item.headline}</Text>
                {isFeatured && !!item.image_source && item.image_source !== item.source && <Text style={styles.muted}>Image: {item.image_source}</Text>}
                {isFeatured && !!item.summary && <Text numberOfLines={isLead ? 4 : 2} style={styles.muted}>{item.summary}</Text>}
                {conversation && !!(item.excerpt || item.narrative || item.paragraph) && <Text numberOfLines={3} style={styles.muted}>{item.excerpt || item.narrative || item.paragraph}</Text>}
                {!!item.kind && <Text style={styles.link}>Legendary Picks</Text>}
                {!conversation && !!item.key_player && <Text style={styles.link}>{item.key_player}</Text>}
              </Pressable>
            );
          }} />
      </View>

    </View>
  );
}

export function ConversationDetail({ story, openExternal }) {
  const c = useContext(Theme), styles = makeStyles(c);
  return (<ScrollView key={story.conv_id} contentContainerStyle={styles.detail}>
        <Text style={styles.muted}>{[label(story.league), dateLabel(story.story_time || story.generated_at)].filter(Boolean).join(' · ')}</Text>
        <Text accessibilityRole="header" style={styles.heading}>{story.title}</Text>
        {!!story.narrative && <Text style={styles.text}>{story.narrative}</Text>}
        {!!story.paragraph && <Text style={styles.muted}>{story.paragraph}</Text>}
        {list(story.sources).map((source, index) => <Pressable key={index} accessibilityRole="link"
          onPress={() => openExternal(source.url)} style={styles.row}>
          <Text style={styles.link}>{source.headline || source.source}</Text>
          {!!source.headline && <Text style={styles.muted}>{source.source}</Text>}
        </Pressable>)}
      </ScrollView>);
}

const makeStyles = c => StyleSheet.create({
  root: { flex: 1 },
  hidden: { display: 'none' },
  heading: { fontSize: 27, fontWeight: '800', color: c.fg, paddingHorizontal: 16, paddingVertical: 8 },
  tabs: { paddingHorizontal: 16, paddingBottom: 12, gap: 8 },
  tab: { minHeight: 44, justifyContent: 'center', borderRadius: 22, paddingHorizontal: 14, backgroundColor: c.surface },
  active: { backgroundColor: c.tint },
  // League tab: the web News tab's sport icon before the name.
  tabInner: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  section: { color: c.muted, fontSize: 14, fontWeight: '700', margin: 16 },
  row: { padding: 14, marginHorizontal: 16, marginBottom: 8, borderRadius: 12, backgroundColor: c.surface, gap: 5 },
  text: { color: c.fg, fontSize: 16, fontWeight: '600' },
  muted: { color: c.muted, fontSize: 14, lineHeight: 21 },
  detail: { paddingHorizontal: 16, paddingBottom: 24, gap: 12 },
  articleTitle: {fontSize: 28, fontWeight:'800', color:c.fg, lineHeight:34},
  articleBody: {fontSize:17, color:c.fg, lineHeight:26},
  gameLink: {minHeight:44, justifyContent:'center', borderTopWidth:StyleSheet.hairlineWidth, borderTopColor:c.line, marginTop:12},
  link: { color: c.action, fontSize: 15 },
  lead: {padding:16, gap:10},
  leadImage: {width:"100%", aspectRatio:16/9, borderRadius:8},
  featureImage: {width:"100%", aspectRatio:2.8, borderRadius:8},
});

