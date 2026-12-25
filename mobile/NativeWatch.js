import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { WebView } from 'react-native-webview';
import { requestJson } from './apiClient.cjs';
import { PLAYER_ORIGIN, columnsFor, embedSrc, playerDocument, sourceLabel, startLabel, statusLabel, verifiedLabel, watchView } from './watchLogic.cjs';
import { themedSheet, useTint } from './themed';

// Native Watch, the app's copy of the website's /watch page: free official broadcasts verified to
// play here. It shows only what /api/watch/broadcasts publishes; nothing is guessed or substituted.
export default function NativeWatch() {
  const styles = useStyles();
  const tint = useTint();
  const { width } = useWindowDimensions();
  const [payload, setPayload] = useState(null);
  const [error, setError] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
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
  const columns = columnsFor(width);

  return (
    <ScrollView
      contentContainerStyle={styles.pad}
      refreshControl={Platform.OS === 'web' ? undefined : <RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={tint('#22c55e')} />}
    >
      <View style={styles.page}>
        <View style={styles.header}>
          <View style={styles.headerCopy}>
            <Text style={styles.kicker}>Official broadcasts</Text>
            <Text style={styles.title} accessibilityRole="header">Watch</Text>
            <Text style={styles.lede}>Free official broadcasts verified to play here. No link-outs and no guessed streams.</Text>
          </View>
          {view.kind === 'list' && view.live > 0 ? (
            <View style={styles.liveBadge}><Text style={styles.liveBadgeText}>● Live</Text></View>
          ) : null}
        </View>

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

        {view.kind === 'list' ? (
          <View style={styles.list}>
            {view.note ? <Text style={styles.muted}>{view.note}</Text> : null}
            <View style={[styles.grid, columns > 1 && styles.gridWide]}>
              {view.broadcasts.map(broadcast => (
                <View key={broadcast.id} style={[styles.card, columns > 1 && styles.cardWide]}>
                  <View style={styles.cardTop}>
                    <View style={styles.cardCopy}>
                      <Text style={styles.competition}>{broadcast.competition}</Text>
                      <Text style={styles.cardTitle}>{broadcast.title}</Text>
                      {startLabel(broadcast) ? <Text style={styles.starts}>{startLabel(broadcast)}</Text> : null}
                    </View>
                    <Text style={[styles.status, styles[`status_${broadcast.status}`]]}>{statusLabel(broadcast.status)}</Text>
                  </View>
                  <Player broadcast={broadcast} styles={styles} />
                  <Text style={styles.footnote}>{verifiedLabel(broadcast.checkedAt)} · {sourceLabel(broadcast.sourceId, broadcast.publisher)}</Text>
                </View>
              ))}
            </View>
          </View>
        ) : null}
      </View>
    </ScrollView>
  );
}

function Player({ broadcast, styles }) {
  const title = `${broadcast.title}, ${broadcast.competition}`;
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
  header: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  headerCopy: { flex: 1, gap: 4 },
  kicker: { color: '#34d399', fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 2 },
  title: { color: '#fafafa', fontSize: 30, fontWeight: '800' },
  lede: { color: '#a1a1aa', fontSize: 14, lineHeight: 20, maxWidth: 640 },
  liveBadge: { borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(239,68,68,0.3)', backgroundColor: 'rgba(239,68,68,0.1)', paddingHorizontal: 10, paddingVertical: 4 },
  liveBadgeText: { color: '#f87171', fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1 },
  spinner: { marginVertical: 32 },
  errorBox: { gap: 10, borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(245,158,11,0.3)', backgroundColor: 'rgba(245,158,11,0.1)', padding: 14 },
  errorText: { color: '#fcd34d', fontSize: 14, lineHeight: 20 },
  retry: { color: '#fcd34d', fontWeight: '700' },
  empty: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.6)', padding: 18 },
  muted: { color: '#a1a1aa', fontSize: 14, lineHeight: 20 },
  list: { gap: 14 },
  grid: { gap: 18 },
  gridWide: { flexDirection: 'row', flexWrap: 'wrap', gap: 20 },
  card: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.7)', padding: 14, gap: 12 },
  cardWide: { flexBasis: 0, flexGrow: 1, minWidth: 420, maxWidth: '49%', padding: 18 },
  cardTop: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10 },
  cardCopy: { flexGrow: 1, flexShrink: 1, flexBasis: 200, gap: 4 },
  competition: { color: '#71717a', fontSize: 10, fontWeight: '600', textTransform: 'uppercase', letterSpacing: 1.6 },
  cardTitle: { color: '#f4f4f5', fontSize: 18, fontWeight: '700' },
  starts: { color: '#fcd34d', fontSize: 14 },
  status: { borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, paddingHorizontal: 8, paddingVertical: 2, fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1, overflow: 'hidden' },
  status_live: { color: '#f87171', borderColor: 'rgba(239,68,68,0.3)', backgroundColor: 'rgba(239,68,68,0.1)' },
  status_upcoming: { color: '#fcd34d', borderColor: 'rgba(245,158,11,0.3)', backgroundColor: 'rgba(245,158,11,0.1)' },
  status_ended: { color: '#a1a1aa', borderColor: '#3f3f46', backgroundColor: 'rgba(39,39,42,0.7)' },
  player: { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000', borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', overflow: 'hidden' },
  webview: { flex: 1, backgroundColor: '#000' },
  footnote: { color: '#71717a', fontSize: 12 },
});
