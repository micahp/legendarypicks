import * as Notifications from 'expo-notifications';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, BackHandler, Linking, Modal, Platform, Pressable,
  ScrollView, StatusBar, StyleSheet, Text, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import NativeHome from './NativeHome';
import NativeNews from './NativeNews';
import NativeScores from './NativeScores';
import NativeScoreDetail from './NativeScoreDetail';
import NativeProps from './NativeProps';
import NativePredict from './NativePredict';
import NativeEsports from './NativeEsports';
import NativeUfc from './NativeUfc';
import NativeBracket from './NativeBracket';
import NativePwhl from './NativePwhl';
import TabIcon from './TabIcon';
import { ufcTabFor, isNativeBracket, nativePathFor } from './nativeRoutes.cjs';
import { HOME, classifyNavigation, classifyUrl } from './navigation.cjs';

import { TABS, SHEETS, pathOf, tabForUrl, isRoot, destination, nativeHome, SHELL_SCRIPT, readRouteMessage, navigationScript } from './tabs.cjs';

const BG = '#0f0f11';
const FG = '#e5e5e5';
const ACCENT = '#22c55e';

function Shell() {
  const web = useRef(null);
  const current = useRef(HOME);
  const canBack = useRef(false);
  const ready = useRef(false);
  // What is on screen now (a native path, or a website URL) and the screens to return to on Back.
  const shown = useRef('/');
  const stack = useRef([]);
  const [route, setRoute] = useState(HOME);
  const [sheet, setSheet] = useState(null);
  const [showHome, setShowHome] = useState(true);
  const [showNews, setShowNews] = useState(false);
  const [newsStarted, setNewsStarted] = useState(false);
  const [story, setStory] = useState(null);
  const [showScores, setShowScores] = useState(false);
  const [scoresStarted, setScoresStarted] = useState(false);
  const [scoreDetail, setScoreDetail] = useState(null);
  const [showProps, setShowProps] = useState(false);
  const [propsStarted, setPropsStarted] = useState(false);
  const [showPredict, setShowPredict] = useState(false);
  const [predictStarted, setPredictStarted] = useState(false);
  const [showEsports, setShowEsports] = useState(false);
  const [esportsStarted, setEsportsStarted] = useState(false);
  const [showUfc, setShowUfc] = useState(false);
  const [ufcStarted, setUfcStarted] = useState(false);
  const [ufcRoute, setUfcRoute] = useState({ tab: 'predict' });
  const [showPwhl, setShowPwhl] = useState(false);
  const [showBracket, setShowBracket] = useState(false);
  const [bracketStarted, setBracketStarted] = useState(false);
  const [webStarted, setWebStarted] = useState(false);
  const [homeRefresh, setHomeRefresh] = useState(0);
  const [backAvailable, setBackAvailable] = useState(false);
  // Number of screens on the back stack; the Back bar only shows for a drilled-in screen, not a root tab.
  const [depth, setDepth] = useState(0);
  const [uri, setUri] = useState(nativeHome());
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const source = useMemo(() => ({ uri }), [uri]);

  const observeRoute = useCallback((url) => {
    if (classifyUrl(url) !== 'internal') return;
    if (pathOf(url) === '/') setShowHome(true);
    if (url !== current.current) {
      canBack.current = true;
      setBackAvailable(true);
    }
    current.current = url;
    shown.current = url;
    setRoute(url);
  }, []);

  const show = useCallback((path, selectedStory = null) => {
    shown.current = path;
    // UFC picks and optimizer are native. Other UFC tabs still use the web.
    const pwhl = path === '/leagues/pwhl';
    setShowPwhl(pwhl);
    if (pwhl) {
      setShowHome(false); setShowNews(false); setShowScores(false);
      setShowProps(false); setShowPredict(false); setShowEsports(false);
      setShowUfc(false); setShowBracket(false); setSheet(null);
      return;
    }
    const ufc = ufcTabFor(path);
    setShowUfc(!!ufc);
    const bracket = isNativeBracket(path);
    setShowBracket(bracket);
    if (bracket) {
      setShowNews(false);
      setShowScores(false);
      setShowProps(false); setShowPredict(false); setShowEsports(false);
      setShowUfc(false);
      setSheet(null);
      setShowHome(false);
      setBracketStarted(true);
      return;
    }
    if (ufc) {
      setShowNews(false);
      setShowScores(false);
      setShowProps(false); setShowPredict(false); setShowEsports(false);
      setSheet(null);
      setShowHome(false);
      setUfcStarted(true);
      setUfcRoute({ tab: ufc });
      return;
    }
    // Game rows open the native score detail, not the website game page.
    if (/^\/game\/(nba|nfl|ncaaf|nhl|ufc)\/[A-Za-z0-9_.%-]+$/.test(path)) {
      setShowNews(false);
      setShowProps(false); setShowPredict(false); setShowEsports(false);
      setSheet(null);
      setShowHome(false);
      setShowScores(true);
      setScoresStarted(true);
      setScoreDetail({ path, game: selectedStory });
      return;
    }
    setShowScores(path === '/scores');
    setShowProps(path === '/props');
    setShowPredict(path === '/predict');
    setShowEsports(path === '/esports');
    if (path === '/esports') {
      setShowNews(false);
      setSheet(null);
      setShowHome(false);
      setEsportsStarted(true);
      return;
    }
    if (path === '/predict') {
      setShowNews(false);
      setSheet(null);
      setShowHome(false);
      setPredictStarted(true);
      return;
    }
    if (path === '/props') {
      setShowNews(false);
      setSheet(null);
      setShowHome(false);
      setPropsStarted(true);
      return;
    }
    if (path === '/scores') {
      setShowNews(false);
      setSheet(null);
      setScoresStarted(true);
      setScoreDetail(null);
      return;
    }
    setShowNews(path === '/news');
    if (path === '/news') {
      setSheet(null);
      setNewsStarted(true);
      setStory(selectedStory);
      return;
    }
    if (path === '/') { setSheet(null); setShowHome(true); return; }
    // A website URL (a page reached from the WebView) restores that page.
    if (/^https:\/\//.test(path)) {
      setShowHome(false);
      setSheet(null);
      setWebStarted(true);
      if (uri !== path) {
        ready.current = false;
        setError(false);
        setLoading(true);
        setUri(path);
      }
      return;
    }
    const target = destination(path);
    if (!target) return;
    setSheet(null);
    setShowHome(false);
    if (!webStarted) {
      ready.current = false;
      setUri(target + (target.includes('?') ? '&' : '?') + 'lpNativeShell=1');
      setWebStarted(true);
      return;
    }
    if (!error && ready.current && pathOf(current.current) === path && current.current.split(/[?#]/).length === 1) {
      web.current?.injectJavaScript('window.scrollTo(0,0);true;');
      return;
    }
    if (!error && ready.current && web.current) {
      web.current.injectJavaScript(navigationScript(path));
    } else {
      ready.current = false;
      setError(false);
      setLoading(true);
      setUri(target);
      if (error || target === uri) {
        canBack.current = false;
        setBackAvailable(false);
        setAttempt(n => n + 1);
      }
    }
  }, [error, uri, webStarted]);

  // Flow navigation (buttons, web links, detail rows) pushes the screen it came from, so Back returns to it.
  const navigate = useCallback((path, arg = null) => {
    if (shown.current && (shown.current !== path || arg)) stack.current.push(shown.current);
    show(path, arg);
    setDepth(stack.current.length);
  }, [show]);

  // The tab bar and its sheets switch to a top-level screen and clear the back stack.
  const goRoot = useCallback((path) => {
    stack.current = [];
    setDepth(0);
    show(path);
  }, [show]);

  const lastNotification = useRef(null);
  useEffect(() => {
    const open = response => {
      const id = response?.notification?.request?.identifier;
      if (!id || lastNotification.current === id) return;
      lastNotification.current = id;
      if (response?.notification?.request?.content?.data?.screen === 'brackets') navigate('/brackets');
    };
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    Notifications.getLastNotificationResponseAsync().then(open).catch(() => {});
    return () => sub.remove();
  }, [navigate]);

  const back = useCallback(() => {
    if (stack.current.length) {
      show(stack.current.pop());
      setDepth(stack.current.length);
      return true;
    }
    if (showScores) {
      if (scoreDetail) setScoreDetail(null);
      else { setShowScores(false); setShowHome(true); }
      return true;
    }
    if (showEsports) {
      setShowEsports(false);
      setShowHome(true);
      return true;
    }
    if (showPredict) {
      setShowPredict(false); setShowEsports(false);
      setShowHome(true);
      return true;
    }
    if (showProps) {
      setShowProps(false); setShowPredict(false); setShowEsports(false);
      setShowHome(true);
      return true;
    }
    if (showUfc) {
      setShowUfc(false);
      setShowHome(true);
      return true;
    }
    if (showPwhl) { setShowPwhl(false); setShowHome(true); return true; }
    if (showBracket) {
      setShowBracket(false);
      setShowHome(true);
      return true;
    }
    if (showNews) {
      if (story) setStory(null);
      else { setShowNews(false); setShowHome(true); }
      return true;
    }
    if (showHome) return false;
    if (!web.current || !backAvailable) { setShowHome(true); return true; }
    setError(false);
    if (canBack.current) web.current.goBack();
    else web.current.injectJavaScript('history.back();true;');
    return true;
  }, [show, backAvailable, showHome, showNews, story, showScores, scoreDetail, showProps, showPredict, showEsports, showUfc, showBracket, showPwhl]);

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
    if (request.isTopFrame !== false) {
      const native = nativePathFor(request.url);
      if (native) {
        navigate(native);
        return false;
      }
    }
    const decision = classifyNavigation(request);
    if (decision === 'external') openExternal(request.url);
    return decision === 'allow';
  }, [navigate, openExternal]);

  const openWindow = useCallback(({ nativeEvent }) => {
    const target = nativeEvent.targetUrl;
    const native = nativePathFor(target);
    if (native) {
      navigate(native);
      return;
    }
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
  }, [navigate, openExternal, uri]);

  const fail = useCallback(() => {
    ready.current = false;
    setLoading(false);
    setError(true);
  }, []);

  const retry = useCallback(() => {
    if (showHome) { setHomeRefresh(x=>x+1); return; }
    if (error) {
      ready.current = false;
      setUri(classifyUrl(current.current) === 'internal' ? current.current : HOME);
      canBack.current = false;
      setBackAvailable(false);
      setError(false);
      setLoading(true);
      setAttempt(n => n + 1);
    } else {
      web.current?.reload();
    }
  }, [error, showHome]);

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar barStyle="light-content" />
      {(depth > 0 || (showNews && !!story)) && (showNews || showScores || showProps || showPredict || showEsports || showUfc || showBracket || showPwhl) && <View style={styles.detailBar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Go back" onPress={back} style={styles.backAction}>
          <Text style={styles.backLabel}>‹ Back</Text>
        </Pressable>
      </View>}
      {!showHome && !showNews && !showScores && !showProps && !showPredict && !showEsports && !showUfc && !showBracket && !showPwhl && (
        <View style={styles.detailBar}>
          <Pressable accessibilityRole="button" accessibilityLabel="Go back" onPress={back} style={styles.backAction}>
            <Text style={styles.backLabel}>‹ Back</Text>
          </Pressable>
          <Text style={styles.message}>Web tool</Text>
        </View>
      )}
      <View style={[styles.content,(!showHome || showNews || showScores || showProps || showPredict || showEsports || showUfc) && {display:'none'}]}><NativeHome navigate={navigate} openSheet={setSheet} refreshToken={homeRefresh}/></View>
      {newsStarted && <View style={[styles.content, !showNews && {display:'none'}]}>
        <NativeNews story={story} onStory={setStory} openExternal={openExternal} navigate={navigate} active={showNews} />
      </View>}
      {propsStarted && <View style={[styles.content, !showProps && {display:'none'}]}>
        <NativeProps />
      </View>}
      {predictStarted && <View style={[styles.content, !showPredict && {display:'none'}]}>
        <NativePredict navigate={navigate} />
      </View>}
      {esportsStarted && <View style={[styles.content, !showEsports && {display:'none'}]}>
        <NativeEsports navigate={navigate} />
      </View>}
      {ufcStarted && <View style={[styles.content, !showUfc && {display:'none'}]}>
        <NativeUfc route={ufcRoute} />
      </View>}
      {showPwhl && <View style={styles.content}><NativePwhl /></View>}
      {bracketStarted && <View style={[styles.content, !showBracket && {display:'none'}]}>
        <NativeBracket />
      </View>}
      {scoresStarted && <View style={[styles.content, !showScores && {display:'none'}]}>
        <View style={[styles.content, scoreDetail && {display:'none'}]}>
          <NativeScores active={showScores && !scoreDetail}
            openGame={(path, game) => navigate(path, game)} />
        </View>
        {showScores && scoreDetail && <NativeScoreDetail key={scoreDetail.path} {...scoreDetail} />}
      </View>}
      {webStarted && <View style={[styles.content,(showHome || showNews || showScores || showProps || showPredict || showEsports || showUfc || showBracket || showPwhl) && {display:'none'}]}>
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
          injectedJavaScriptBeforeContentLoaded={SHELL_SCRIPT}
          injectedJavaScript={SHELL_SCRIPT}
          onMessage={({ nativeEvent }) => {
            const url = readRouteMessage(nativeEvent);
            if (url) observeRoute(url);
          }}
          onNavigationStateChange={state => {
            observeRoute(state.url);
            canBack.current = state.canGoBack;
            setBackAvailable(state.canGoBack);
          }}
          onLoadStart={({ nativeEvent }) => {
            ready.current = false;
            observeRoute(nativeEvent.url);
            setLoading(true);
            setError(false);
          }}
          onLoad={({ nativeEvent }) => {
            ready.current = true;
            observeRoute(nativeEvent.url);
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
      </View>}
      <View style={styles.tabBar} accessibilityRole="tablist">
        {TABS.map(tab => {
          const selected = sheet ? tab.sheet === sheet : (showScores ? tab.id === 'scores' : showProps ? tab.id === 'props' : showNews ? tab.id === 'home' : (showEsports || showPwhl) ? tab.id === 'profile' : (showUfc || showBracket || showPredict) ? tab.id === 'compete' : showHome ? tab.id === 'home' : tabForUrl(route) === tab.id);
          return (
            <Pressable key={tab.id} accessibilityRole="tab" accessibilityLabel={tab.label}
              accessibilityState={{ selected }}
              onPress={() => tab.path ? goRoot(tab.path) : setSheet(tab.sheet)}
              style={styles.tab}>
              <TabIcon name={tab.icon} color={selected ? ACCENT : '#a1a1aa'} />
              <Text style={[styles.tabLabel, selected && styles.selected]}>{tab.label}</Text>
            </Pressable>
          );
        })}
      </View>
      <Modal visible={!!sheet} animationType="slide" transparent onRequestClose={() => setSheet(null)}>
        <SafeAreaView style={styles.modalRoot} edges={['bottom', 'left', 'right']}>
          <Pressable accessibilityRole="button" accessibilityLabel="Close"
            style={styles.scrim} onPress={() => setSheet(null)} />
          <View style={styles.sheet} accessibilityViewIsModal>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetTitle}>{SHEETS[sheet]?.title}</Text>
              <Pressable accessibilityRole="button" onPress={() => setSheet(null)} style={styles.backAction}>
                <Text style={styles.backLabel}>Done</Text>
              </Pressable>
            </View>
            <ScrollView keyboardShouldPersistTaps="handled">
            {SHEETS[sheet]?.note && <Text style={styles.sheetNote}>{SHEETS[sheet].note}</Text>}
            {(SHEETS[sheet]?.items || []).map(item => (
              <Pressable key={item.path} accessibilityRole="button" onPress={() => goRoot(item.path)} style={styles.menuRow}>
                <View style={styles.menuCopy}>
                  <Text style={styles.menuTitle}>{item.label}</Text>
                  <Text style={styles.menuDescription}>{item.description}</Text>
                </View>
                <Text accessible={false} style={styles.chevron}>›</Text>
              </Pressable>
            ))}
            {sheet === 'profile' && (
              <Pressable accessibilityRole="button" onPress={() => { setSheet(null); retry(); }} style={styles.menuRow}>
                <Text style={styles.menuTitle}>Refresh page</Text>
              </Pressable>
            )}
            </ScrollView>
          </View>
        </SafeAreaView>
      </Modal>
    </SafeAreaView>
  );
}

export default function App() {
  return <SafeAreaProvider><Shell /></SafeAreaProvider>;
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
  tabBar: { flexDirection: 'row', backgroundColor: BG, paddingTop: 5, paddingBottom: 3,
    borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a' },
  tab: { flex: 1, minHeight: 52, alignItems: 'center', justifyContent: 'center', gap: 2 },
  tabLabel: { color: '#a1a1aa', fontSize: 11, fontWeight: '600' },
  selected: { color: ACCENT },
  detailBar: { minHeight: 40, flexDirection:'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 12 },
  backAction: { minHeight: 44, minWidth: 48, justifyContent: 'center', paddingHorizontal: 6 },
  backLabel: { color: ACCENT, fontSize: 16, fontWeight: '600' },
  modalRoot: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.55)' },
  scrim: { flex: 1 },
  sheet: { backgroundColor: '#18181b', borderTopLeftRadius: 24, borderTopRightRadius: 24,
    paddingHorizontal: 20, paddingBottom: 12, maxHeight: '85%' },
  sheetHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 8 },
  sheetTitle: { color: FG, fontSize: 24, fontWeight: '700' },
  sheetNote: { color: '#a1a1aa', fontSize: 15, lineHeight: 22, paddingVertical: 16 },
  menuRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    minHeight: 64, paddingVertical: 10, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#27272a' },
  menuCopy: { flex: 1, gap: 4 },
  menuTitle: { color: FG, fontSize: 17, fontWeight: '600' },
  menuDescription: { color: '#a1a1aa', fontSize: 13 },
  chevron: { color: '#a1a1aa', fontSize: 24, marginLeft: 12 },
});
