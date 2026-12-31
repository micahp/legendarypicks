import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Image, Linking, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { WebView } from 'react-native-webview';
import { requestJson } from './apiClient.cjs';
import { PLAYER_ORIGIN, columnsFor, embedSrc, playerDocument, reelDocument, reelFailure, sourceLabel, statusLabel, verifiedLabel, watchView } from './watchLogic.cjs';
import { themedSheet, useTint } from './themed';
import { track } from './discoveryEvents';
import { sportOfCompetition } from './discovery.cjs';

// Native Watch, the app's copy of the website's /watch page: free official broadcasts verified to
// play here. It shows only what /api/watch/broadcasts publishes; nothing is guessed or substituted.
export default function NativeWatch() {
  const styles = useStyles();
  const tint = useTint();
  const { width } = useWindowDimensions();
  const [payload, setPayload] = useState(null);
  const [error, setError] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const scroll = useRef(null);
  const [selected, setSelected] = useState(null);
  const controllerRef = useRef(null);

  const load = useCallback(async () => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    try {
      const data = await requestJson('/watch/broadcasts', { signal: controller.signal });
      if (controller.signal.aborted) return;
      setPayload(data);
      setError(false);
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      if (!controller.signal.aborted) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
    return () => controllerRef.current?.abort();
  }, [load]);

  const refresh = () => { setRefreshing(true); load(); };
  const view = watchView({ payload, error });
  const rows = view.kind === 'list' ? view.broadcasts : [];
  const current = rows.find(row => row.id === selected) || rows[0];
  const multiple = rows.length > 1;
  const wide = multiple && columnsFor(width) > 1;

  return (
    <ScrollView ref={scroll}
      contentContainerStyle={styles.pad}
      refreshControl={Platform.OS === 'web' ? undefined : <RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={tint('#22c55e')} />}
    >
      <View style={styles.page}>
        <Text style={styles.title} accessibilityRole="header">Watch</Text>

        {view.kind === 'loading' ? <ActivityIndicator color={tint('#22c55e')} style={styles.spinner} /> : null}

        {view.kind === 'error' ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>Verified broadcasts are unavailable right now. Nothing has been substituted.</Text>
            <Pressable accessibilityRole="button" onPress={load}><Text style={styles.retry}>Retry</Text></Pressable>
          </View>
        ) : null}

        {view.kind === 'empty' ? (
          <View style={styles.empty}>
            <Text style={styles.muted}>No verified embeddable broadcasts are on the board right now.</Text>
          </View>
        ) : null}

        {current && (
          <View style={[styles.list, wide && styles.wide]}>
            <View style={[styles.card, wide ? styles.main : styles.center]}>
              <Player key={current.videoId} broadcast={current} styles={styles} />
              <View style={styles.details}>
                <BroadcastLine row={current} styles={styles} />
                <Text accessibilityRole="header" accessibilityLiveRegion="polite" style={styles.cardTitle}>{current.title}</Text>
                <Text style={styles.footnote}>{current.publisher || sourceLabel(current.sourceId)} · {verifiedLabel(current.checkedAt)}</Text>
              </View>
            </View>
            {multiple && (
              <View style={[styles.queue, wide && styles.side]}>
                <Text accessibilityRole="header" style={styles.heading}>Broadcasts</Text>
                {rows.map(row => (
                  <Pressable key={row.id} accessibilityRole="button" accessibilityState={{ selected: current.id === row.id }}
                    style={[styles.row, current.id === row.id && styles.selected]}
                    onPress={() => {
                      // A deliberate tap on a broadcast is a watch start. The embedded player
                      // reports no progress, so autoplay and background time never count.
                      if (row.id !== selected) track({ action: 'watch', sport: sportOfCompetition(row.competition), surface: 'watch', content: String(row.id).slice(0, 80) });
                      setSelected(row.id);
                      scroll.current?.scrollTo({ y: 0, animated: true });
                    }}>
                    <Image style={styles.thumb} source={{ uri: `https://i.ytimg.com/vi/${row.videoId}/mqdefault.jpg` }} />
                    <View style={styles.copy}>
                      <BroadcastLine row={row} styles={styles} />
                      <Text style={styles.rowTitle}>{row.title}</Text>
                    </View>
                  </Pressable>
                ))}
              </View>
            )}
          </View>
        )}
      </View>
    </ScrollView>
  );
}

function BroadcastLine({ row, styles }) {
  const start = row.status === 'upcoming' && row.startsAt ? new Date(row.startsAt).toLocaleString() : '';
  return (
    <Text style={styles.footnote}>
      <Text style={row.status === 'live' ? styles.live : styles.status}>
        {row.status === 'ended' ? 'Replay' : statusLabel(row.status)}
      </Text>
      {start ? ' · ' + start : ''}{row.competition ? ' · ' + row.competition : ''}
    </Text>
  );
}

// A Home highlight. Unlike the Watch page's player it reports a failure, with YouTube's error
// code, through onFailed('refused' | 'failed'), so Home can show the publisher link instead.
export function HomeReel({ videoId, title, onFailed }) {
  const styles = useStyles();
  if (Platform.OS === 'web') return <Player broadcast={{ videoId, title, competition: "Game highlights" }} styles={styles} />;
  const html = reelDocument(videoId, title);
  if (!html) return null;
  return (
    <View style={styles.player}>
      <WebView
        originWhitelist={['*']}
        source={{ html, baseUrl: PLAYER_ORIGIN }}
        style={styles.webview}
        allowsInlineMediaPlayback
        mediaPlaybackRequiresUserAction={false}
        allowsFullscreenVideo
        setSupportMultipleWindows={false}
        onMessage={event => { const why = reelFailure(event.nativeEvent.data); if (why) onFailed?.(why); }}
        onError={() => onFailed?.('failed')}
        onShouldStartLoadWithRequest={request => {
          if (request.isTopFrame === false || request.url.startsWith('about:') || request.url.startsWith(PLAYER_ORIGIN)) return true;
          if (/^https:\/\/(www\.|m\.)?youtube\.com\/|^https:\/\/youtu\.be\//.test(request.url)) Linking.openURL(request.url);
          return false;
        }}
      />
    </View>
  );
}

function Player({ broadcast, styles }) {
  const title = `${broadcast.title} — ${broadcast.competition}`;
  if (Platform.OS === 'web') {
    const origin = typeof window !== 'undefined' ? window.location.origin : PLAYER_ORIGIN;
    return (
      <View style={styles.player}>
        {React.createElement('iframe', {
          src: embedSrc(broadcast.videoId, origin),
          title,
          allow: 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share',
          allowFullScreen: true,
          style: { position: 'absolute', inset: 0, width: '100%', height: '100%', border: 0 },
        })}
      </View>
    );
  }
  const src = embedSrc(broadcast.videoId);
  return (
    <View style={styles.player}>
      <WebView
        originWhitelist={['*']}
        source={{ html: playerDocument(src, title), baseUrl: PLAYER_ORIGIN }}
        style={styles.webview}
        allowsInlineMediaPlayback
        allowsFullscreenVideo
        setSupportMultipleWindows={false}
        onShouldStartLoadWithRequest={request => {
          if (request.isTopFrame === false || request.url.startsWith('about:') || request.url.startsWith(PLAYER_ORIGIN)) return true;
          // Tapping the YouTube logo or title opens YouTube itself instead of replacing the player.
          if (/^https:\/\/(www\.|m\.)?youtube\.com\/|^https:\/\/youtu\.be\//.test(request.url)) Linking.openURL(request.url);
          return false;
        }}
      />
    </View>
  );
}

const useStyles = themedSheet({
  pad: { padding: 16, paddingBottom: 32 },
  page: { width: '100%', maxWidth: 1200, alignSelf: 'center', gap: 18 },
  title: { color: '#fafafa', fontSize: 30, fontWeight: '900' },
  spinner: { marginVertical: 32 },
  errorBox: { gap: 10, borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(245,158,11,0.3)', backgroundColor: 'rgba(245,158,11,0.1)', padding: 14 },
  errorText: { color: '#fcd34d', fontSize: 14, lineHeight: 20 },
  retry: { color: '#fcd34d', fontWeight: '700' },
  empty: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.6)', padding: 18 },
  muted: { color: '#a1a1aa', fontSize: 14, lineHeight: 20 },
  list: { gap: 16 },
  wide: { flexDirection: 'row', alignItems: 'flex-start' },
  main: { flex: 1 },
  center: { alignSelf: 'center' },
  card: { width: '100%', maxWidth: 896, alignSelf: 'flex-start', borderRadius: 12, overflow: 'hidden', backgroundColor: '#18181b' },
  details: { padding: 16, gap: 6 },
  cardTitle: { color: '#fafafa', fontSize: 22, fontWeight: '900' },
  status: { color: '#34d399', fontWeight: '700' },
  live: { color: '#f87171', fontWeight: '700' },
  queue: { padding: 10, borderRadius: 12, backgroundColor: '#18181b' },
  side: { width: 330 },
  heading: { color: '#fafafa', fontSize: 18, fontWeight: '900', margin: 6 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 8, borderRadius: 8 },
  selected: { backgroundColor: '#27272a' },
  thumb: { width: 96, aspectRatio: 16 / 9, borderRadius: 6, backgroundColor: '#000' },
  copy: { flex: 1, gap: 4 },
  rowTitle: { color: '#fafafa', fontSize: 14, fontWeight: '700' },
  player: { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000' },
  webview: { flex: 1, backgroundColor: '#000' },
  footnote: { color: '#a1a1aa', fontSize: 12 },
});
