import Mobile from "./Mobile";
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, BackHandler, Linking, Platform, Pressable,
  StatusBar, StyleSheet, Text, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import { HOME, classifyNavigation, classifyUrl } from './navigation.cjs';

const BG = '#0f0f11';
const FG = '#e5e5e5';
const ACCENT = '#22c55e';

export function Shell({initial=HOME}) {
  const web = useRef(null);
  const current = useRef(initial);
  const canBack = useRef(false);
  const [backAvailable, setBackAvailable] = useState(false);
  const [uri, setUri] = useState(initial);
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const source = useMemo(() => ({ uri }), [uri]);

  const back = useCallback(() => {
    if (!canBack.current || !web.current) return false;
    setError(false);
    web.current.goBack();
    return true;
  }, []);

  useEffect(() => {
    if (Platform.OS !== 'android') return undefined;
    const subscription = BackHandler.addEventListener('hardwareBackPress', back);
    return () => subscription.remove();
  }, [back]);

  const openExternal = useCallback((url) => {
    if (classifyUrl(url) !== 'external') return;
    Linking.openURL(url).catch(() =>
      Alert.alert('Could not open link', 'Please try again.'));
  }, []);

  const shouldStart = useCallback((request) => {
    const decision = classifyNavigation(request);
    if (decision === 'external') openExternal(request.url);
    return decision === 'allow';
  }, [openExternal]);

  const openWindow = useCallback(({ nativeEvent }) => {
    const target = nativeEvent.targetUrl;
    const kind = classifyUrl(target);
    if (kind === 'external') openExternal(target);
    if (kind === 'internal') {
      // A target=_blank LP link should remain in the same WebView.
      if (target === current.current) return;
      setError(false);
      setLoading(true);
      if (target === uri) {
        // The source prop may already equal the target even after SPA navigation.
        web.current?.injectJavaScript('window.location.assign(' + JSON.stringify(target) + '); true;');
      } else {
        setUri(target);
      }
    }
  }, [openExternal, uri]);

  const fail = useCallback(() => {
    setLoading(false);
    setError(true);
  }, []);

  const retry = useCallback(() => {
    if (error) {
      setUri(classifyUrl(current.current) === 'internal' ? current.current : HOME);
      canBack.current = false;
      setBackAvailable(false);
      setError(false);
      setLoading(true);
      setAttempt(n => n + 1);
    } else {
      web.current?.reload();
    }
  }, [error]);

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar barStyle="light-content" />
      <View style={styles.content}>
        <WebView
          key={attempt}
          ref={web}
          source={source}
          style={styles.web}
          originWhitelist={['*']}
          onShouldStartLoadWithRequest={shouldStart}
          onOpenWindow={openWindow}
          setSupportMultipleWindows
          javaScriptEnabled
          domStorageEnabled
          incognito={false}
          mixedContentMode="never"
          allowFileAccess={false}
          allowFileAccessFromFileURLs={false}
          allowUniversalAccessFromFileURLs={false}
          allowsInlineMediaPlayback
          allowsFullscreenVideo
          mediaPlaybackRequiresUserAction
          allowsBackForwardNavigationGestures
          pullToRefreshEnabled={Platform.OS === 'ios'}
          automaticallyAdjustContentInsets={false}
          contentInsetAdjustmentBehavior="never"
          onNavigationStateChange={state => {
            if (classifyUrl(state.url) === 'internal') current.current = state.url;
            canBack.current = state.canGoBack;
            setBackAvailable(state.canGoBack);
          }}
          onLoadStart={({ nativeEvent }) => {
            if (classifyUrl(nativeEvent.url) === 'internal') current.current = nativeEvent.url;
            setLoading(true);
            setError(false);
          }}
          onLoadEnd={() => setLoading(false)}
          onError={fail}
          onHttpError={({ nativeEvent }) => {
            if (nativeEvent.url === current.current && nativeEvent.statusCode >= 400) fail();
          }}
          onContentProcessDidTerminate={fail}
          onRenderProcessGone={fail}
        />
        {loading && !error && (
          <View pointerEvents="none" style={styles.loading}>
            <ActivityIndicator color={ACCENT} accessibilityLabel="Loading Legendary Picks" />
          </View>
        )}
        {error && (
          <View style={styles.error}>
            <Text style={styles.heading}>Unable to load Legendary Picks</Text>
            <Text style={styles.message}>Check your connection and try again.</Text>
            <Pressable accessibilityRole="button" onPress={retry} style={styles.retry}>
              <Text style={styles.retryText}>Try again</Text>
            </Pressable>
          </View>
        )}
      </View>
      <View style={styles.toolbar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Go back"
          accessibilityState={{ disabled: !backAvailable }} disabled={!backAvailable}
          onPress={back} style={styles.action}>
          <Text style={[styles.label, !backAvailable && styles.disabled]}>‹ Back</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel="Refresh page"
          onPress={retry} style={styles.action}>
          <Text style={styles.label}>Refresh ↻</Text>
        </Pressable>
      </View>
    </SafeAreaView>
  );
}

export default function App() {
  return <SafeAreaProvider><Mobile ShellComponent={Shell} /></SafeAreaProvider>;
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: BG },
  content: { flex: 1 },
  web: { flex: 1, backgroundColor: BG },
  loading: { position: 'absolute', right: 12, top: 12, padding: 8,
    borderRadius: 20, backgroundColor: BG },
  error: { ...StyleSheet.absoluteFillObject, backgroundColor: BG, alignItems: 'center',
    justifyContent: 'center', padding: 24, gap: 12 },
  heading: { color: FG, fontSize: 20, fontWeight: '700', textAlign: 'center' },
  message: { color: '#9ca3af', fontSize: 16, textAlign: 'center' },
  retry: { backgroundColor: ACCENT, paddingHorizontal: 24, minHeight: 48,
    justifyContent: 'center', borderRadius: 8 },
  retryText: { color: BG, fontWeight: '700', fontSize: 16 },
  toolbar: { flexDirection: 'row', justifyContent: 'space-between',
    borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a', paddingHorizontal: 12 },
  action: { minHeight: 44, minWidth: 70, justifyContent: 'center', alignItems: 'center' },
  label: { color: FG, fontSize: 14, fontWeight: '600' },
  disabled: { color: '#71717a' },
});
