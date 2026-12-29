import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { WebView } from 'react-native-webview';
import { requestJson } from './apiClient.cjs';
import { predictPath } from './nativeRoutes.cjs';
import {
  PARENT_HOST, buildBroadcastViews, clockLabel, fmtCountdown, fmtViewers, groupByLocalDay, liveMatchKey,
  playableSources, playerDocument, splitSchedule, watchLabel,
} from './esportsLogic.cjs';
import { themedSheet, useTint } from './themed';
import TeamLogo from './TeamLogo';

// Native Esports, live watch only: the broadcasts on air now, their embedded players, Up Next, and
// the rest of the live board. The league desk, MSI and EWC modules and the upcoming schedule stay on the web.
const POLL_MS = 10_000;
const PLAYER_BASE = `https://${PARENT_HOST}`;

export default function NativeEsports({ navigate }) {
  const styles = useStyles();
  const tint = useTint();
  const [upcoming, setUpcoming] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [reloadTick, setReloadTick] = useState(0);
  const [selectedKey, setSelectedKey] = useState(null);
  const [sourceByKey, setSourceByKey] = useState({});
  const [scheduleTab, setScheduleTab] = useState('scheduled');
  const [now, setNow] = useState(() => Date.now());
  const controllerRef = useRef(null);

  // Poll the live feed. The clock ticks every second so countdowns and handoffs stay current.
  useEffect(() => {
    let alive = true;
    const load = async () => {
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      try {
        const data = await requestJson('/esports/upcoming', { signal: controller.signal });
        if (!alive) return;
        setUpcoming(data);
        setLoadError(null);
      } catch (error) {
        if (alive && !controller.signal.aborted) setLoadError(error.message || 'Could not load live matches.');
      } finally {
        if (alive) setLoaded(true);
      }
    };
    load();
    const poll = setInterval(load, POLL_MS);
    const clock = setInterval(() => setNow(Date.now()), 1000);
    return () => {
      alive = false;
      clearInterval(poll);
      clearInterval(clock);
      controllerRef.current?.abort();
    };
  }, [reloadTick]);

  const slate = useMemo(() => upcoming?.matches ?? [], [upcoming]);
  const broadcasts = useMemo(() => {
    const liveMatches = slate.filter(m => m.live);
    return buildBroadcastViews(slate, liveMatches, Math.max(now, Date.now()));
  }, [slate, now]);

  // Promoted broadcast, or the top-ranked one. A stale selection falls back to the top one.
  const featured = broadcasts.find(b => b.key === selectedKey) ?? broadcasts[0];
  const grid = broadcasts.filter(b => b.key !== featured?.key);
  const featuredSources = featured ? playableSources(featured.watch) : [];
  const chosenIndex = featured ? (sourceByKey[featured.key] ?? 0) : 0;
  const activeSource = featuredSources[Math.min(chosenIndex, Math.max(0, featuredSources.length - 1))];

  const onAir = broadcasts.length;
  const { scheduled, results } = useMemo(() => splitSchedule(slate), [slate]);
  const scheduleDays = useMemo(() => groupByLocalDay(scheduled, 'asc', now), [scheduled, now]);
  const resultDays = useMemo(() => groupByLocalDay(results, 'desc', now), [results, now]);


  return (
    <ScrollView contentContainerStyle={styles.pad}>
      <View style={styles.header}>
        <View style={styles.titleRow}>
          <Text style={styles.title}>Esports</Text>
          {onAir > 0 ? <View style={styles.liveBadge}><Text style={styles.liveBadgeText}>● Live</Text></View> : null}
        </View>
        <Pressable accessibilityRole="button" onPress={() => navigate && navigate(predictPath('esports'))} style={styles.picksButton}>
          <Text style={styles.picksText}>Make Picks</Text>
        </Pressable>
      </View>

      {!loaded ? (
        <ActivityIndicator color={tint('#22c55e')} style={styles.spinner} />
      ) : loadError && !upcoming ? (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{loadError}</Text>
          <Pressable accessibilityRole="button" onPress={() => setReloadTick(t => t + 1)}><Text style={styles.retry}>Retry</Text></Pressable>
        </View>
      ) : null}

      {loaded && upcoming && !loadError && upcoming.error ? <Text style={styles.amber}>{upcoming.error}</Text> : null}
      {loaded && loadError && upcoming ? <Text style={styles.amber}>Live feed is out of date. Retrying.</Text> : null}

      {loaded && upcoming && onAir === 0 ? (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle}>Nothing on air right now</Text>
          <Text style={styles.muted}>Live broadcasts appear here as soon as a stream is confirmed online.</Text>
        </View>
      ) : null}

      {featured ? (
        <View style={styles.featured}>
          <Text style={styles.eyebrow}>
            {featured.state === 'live' ? <Text style={styles.live}>LIVE · </Text> : null}
            {featured.match.title} · {featured.match.league}
            {featured.watch?.viewers != null ? ` · ${fmtViewers(featured.watch.viewers)} watching` : ''}
          </Text>
          <Text style={styles.stateLabel}>
            {featured.state === 'starting' ? 'Starting soon' : featured.match.finished ? 'Final' : null}
          </Text>
          <MatchTeams match={featured.match} />

          {activeSource ? (
            <View>
              <View style={styles.player}>
                <WebView
                  key={activeSource.src}
                  originWhitelist={['*']}
                  source={{ html: playerDocument(activeSource.src), baseUrl: PLAYER_BASE }}
                  style={styles.webview}
                  allowsInlineMediaPlayback
                  allowsFullscreenVideo
                  mediaPlaybackRequiresUserAction={false}
                  setSupportMultipleWindows={false}
                  onShouldStartLoadWithRequest={request => (
                    request.isTopFrame === false || request.url.startsWith('about:') || request.url.startsWith(PLAYER_BASE)
                  )}
                />
              </View>
              {featuredSources.length > 1 ? (
                <View style={styles.sources}>
                  <Text style={styles.sourcesLabel}>Stream</Text>
                  {featuredSources.map((s, i) => (
                    <Pressable key={s.platform} accessibilityRole="button" onPress={() => setSourceByKey(old => ({ ...old, [featured.key]: i }))}>
                      <Text style={[styles.sourceChip, i === chosenIndex && styles.sourceChipOn]}>{watchLabel(s.platform)}</Text>
                    </Pressable>
                  ))}
                  <Text style={styles.sourcesHint}>Won't play? Switch source.</Text>
                </View>
              ) : null}
            </View>
          ) : (
            <Pressable accessibilityRole="link" onPress={() => featured.watch?.url && Linking.openURL(featured.watch.url)} style={styles.noStream}>
              <Text style={styles.muted}>
                {featured.watch ? `No stream embedded · ${watchLabel(featured.watch.platform)} ↗` : 'No stream available'}
              </Text>
            </Pressable>
          )}

          {featured.upNext ? (
            <View style={styles.upNext}>
              <View style={styles.upNextCopy}>
                <Text style={styles.upNextLabel}>Up Next</Text>
                <EsportsTeam match={featured.upNext} side="A" style={styles.upNextTeam} size={18} />
                <EsportsTeam match={featured.upNext} side="B" style={styles.upNextTeam} size={18} />
              </View>
              {featured.upNext.startTime ? (
                <View style={styles.countdown}>
                  <Text style={styles.countdownValue}>{fmtCountdown(featured.upNext.startTime - now)}</Text>
                  <Text style={styles.countdownLabel}>to start</Text>
                </View>
              ) : null}
            </View>
          ) : null}
        </View>
      ) : null}

      {grid.length > 0 ? (
        <View style={styles.grid}>
          <Text style={styles.sectionLabel}>Also on air · {grid.length} more</Text>
          {grid.map(b => (
            <View key={b.key} style={styles.card}>
              <View style={styles.cardTop}>
                <Text style={styles.eyebrowSmall} numberOfLines={1}>
                  {b.state === 'live' ? <Text style={styles.live}>LIVE · </Text> : null}
                  {b.match.title}{b.watch?.viewers != null ? ` · ${fmtViewers(b.watch.viewers)} watching` : ''}
                </Text>
                {b.state === 'starting' ? <Text style={styles.stateSmall}>Starting soon</Text> : null}
              </View>
              <MatchTeams match={b.match} compact />
              <View style={styles.cardActions}>
                {b.upNext ? <Text style={styles.muted}>Up Next · {b.upNext.teamA} vs {b.upNext.teamB}</Text> : <View />}
                {isPlayable(b.watch) ? (
                  <Pressable accessibilityRole="button" accessibilityLabel={`Watch ${b.match.teamA} vs ${b.match.teamB}`} onPress={() => setSelectedKey(b.key)}>
                    <Text style={styles.watchLink}>Watch in player ↑</Text>
                  </Pressable>
                ) : null}
              </View>
            </View>
          ))}
        </View>
      ) : null}

      {loaded && upcoming ? (
        <View style={styles.schedule}>
          <Text style={styles.sectionTitle}>Schedule & Results</Text>
          {upcoming.error ? <Text style={styles.muted}>Schedule unavailable right now — retrying.</Text> : null}
          {!upcoming.error && upcoming.building && slate.length === 0 ? (
            <View style={styles.building}>
              <ActivityIndicator color={tint('#ef4444')} />
              <Text style={styles.muted}>Building the board. Pulling live matches, schedule, and results.</Text>
            </View>
          ) : null}
          {!upcoming.error && !(upcoming.building && slate.length === 0) && slate.length === 0 ? (
            <Text style={styles.muted}>No upcoming esports matches on the board right now.</Text>
          ) : null}
          {!upcoming.error && slate.length > 0 ? (
            <>
              <View style={styles.tabs}>
                {[['scheduled', 'Scheduled', scheduled.length], ['results', 'Results', results.length]].map(([key, label, count]) => (
                  <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: scheduleTab === key }} onPress={() => setScheduleTab(key)}
                    style={[styles.tab, scheduleTab === key && styles.tabOn]}>
                    <Text style={[styles.tabText, scheduleTab === key && styles.tabTextOn]}>{label} {count}</Text>
                  </Pressable>
                ))}
              </View>
              <View style={styles.daysBox}>
                {(scheduleTab === 'results' ? resultDays : scheduleDays).length === 0 ? (
                  <Text style={styles.muted}>{scheduleTab === 'results' ? 'No finished matches yet.' : 'No scheduled matches right now.'}</Text>
                ) : (scheduleTab === 'results' ? resultDays : scheduleDays).map(day => (
                  <View key={day.label + day.matches[0]?.startTime} style={styles.day}>
                    <Text style={styles.dayTitle}>{day.label}</Text>
                    {day.matches.map((m, i) => (
                      <ScheduleRow key={`${liveMatchKey(m)}:${i}`} m={m} />
                    ))}
                  </View>
                ))}
              </View>
            </>
          ) : null}
          <Text style={styles.footnote}>Every off-board esports match on the board (LoL, Valorant, CS2, Dota, Rainbow Six, King of Glory), soonest first, priced by the Bovada favorite.</Text>
        </View>
      ) : null}
    </ScrollView>
  );
}

// One scheduled or finished match, as on the web's Schedule & Results list.
function ScheduleRow({ m }) {
  const styles = useStyles();
  const finished = !!m.finished;
  const edge = m.model?.edge;
  const strongEdge = edge && Math.abs(edge) >= 4;
  const lineClass = (side) => finished && m.winner === side ? styles.rowWin : finished ? styles.rowLose : null;
  return (
    <View style={styles.row}>
      <View style={styles.rowTime}>
        {m.canceled ? <Text style={styles.dim}>Canceled</Text>
          : finished ? <Text style={styles.dim}>Final</Text>
          : <Text style={styles.dim}>{clockLabel(m.startTime)}</Text>}
      </View>
      <View style={styles.rowMain}>
        <View style={styles.rowTeamLine}>
          <EsportsTeam match={m} side="A" style={[styles.rowTeam, lineClass('a')]} size={20} />
          {finished && m.score ? <Text style={styles.rowScore}>{m.score.a ?? '–'}</Text> : null}
        </View>
        <Text style={styles.vs}>v</Text>
        <View style={styles.rowTeamLine}>
          <EsportsTeam match={m} side="B" style={[styles.rowTeam, lineClass('b')]} size={20} />
          {finished && m.score ? <Text style={styles.rowScore}>{m.score.b ?? '–'}</Text> : null}
        </View>
        <View style={styles.meta}>
          <Text style={styles.metaText} numberOfLines={1}>{m.title} · {m.league}</Text>
          {m.model ? (
            <Text style={[styles.edgeChip, strongEdge && styles.edgeChipOn]}>
              {strongEdge ? `EDGE ${m.model.favName} +${Math.abs(edge).toFixed(0)}` : 'model ≈ market'}
            </Text>
          ) : null}
          {m.watch && !finished ? (
            <Pressable accessibilityRole="link" onPress={() => Linking.openURL(m.watch.url)}>
              <Text style={styles.watchLink}>{watchLabel(m.watch.platform)} ↗</Text>
            </Pressable>
          ) : null}
        </View>
      </View>
      {!finished && m.favorite && m.favorite.pct >= 55 ? (
        <View style={styles.fav}>
          <Text style={styles.favName} numberOfLines={1}>{m.favorite.name}</Text>
          <Text style={styles.favPct}>{m.favorite.pct}%</Text>
        </View>
      ) : null}
    </View>
  );
}

function isPlayable(watch) {
  return playableSources(watch).length > 0;
}

function EsportsTeam({ match, side, style, size }) {
  const styles = useStyles();
  const team = { name: match['team' + side], logo: match['logo' + side] };
  const league = match.title === 'Call of Duty' ? 'cod' : 'esports';
  return (
    <View style={styles.teamIdentity}>
      <TeamLogo league={league} team={team} size={size} />
      <Text style={style} numberOfLines={1}>{team.name}</Text>
    </View>
  );
}

function MatchTeams({ match, compact = false }) {
  const styles = useStyles();
  const scoreA = match.score?.a;
  const scoreB = match.score?.b;
  return (
    <View style={[styles.teams, compact && styles.teamsCompact]}>
      <View style={styles.teamRow}>
        <EsportsTeam match={match} side="A" size={compact ? 20 : 26}
          style={[styles.teamName, compact && styles.teamNameCompact, match.finished && match.winner === 'b' && styles.dim]} />
        {match.score ? <Text style={styles.score}>{scoreA ?? '–'}</Text> : null}
      </View>
      <View style={styles.teamRow}>
        <EsportsTeam match={match} side="B" size={compact ? 20 : 26}
          style={[styles.teamName, compact && styles.teamNameCompact, match.finished && match.winner === 'a' && styles.dim]} />
        {match.score ? <Text style={styles.score}>{scoreB ?? '–'}</Text> : null}
      </View>
    </View>
  );
}

const useStyles = themedSheet({
  pad: { padding: 16, gap: 14 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  title: { color: '#fafafa', fontSize: 30, fontWeight: '800' },
  liveBadge: { borderRadius: 999, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(239,68,68,0.3)', backgroundColor: 'rgba(239,68,68,0.1)', paddingHorizontal: 8, paddingVertical: 2 },
  liveBadgeText: { color: '#f87171', fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1 },
  picksButton: { borderRadius: 10, backgroundColor: '#10b981', paddingHorizontal: 14, paddingVertical: 9 },
  picksText: { color: '#09090b', fontSize: 14, fontWeight: '800' },
  spinner: { marginVertical: 32 },
  errorBox: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: 'rgba(239,68,68,0.3)', backgroundColor: 'rgba(239,68,68,0.1)', padding: 12 },
  errorText: { color: '#fca5a5', fontSize: 13, flexShrink: 1 },
  retry: { color: '#fecaca', fontWeight: '700' },
  amber: { color: '#fcd34d', fontSize: 13, borderRadius: 10, backgroundColor: 'rgba(245,158,11,0.1)', padding: 12 },
  empty: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.4)', padding: 18, gap: 6 },
  emptyTitle: { color: '#e4e4e7', fontSize: 16, fontWeight: '700' },
  muted: { color: '#71717a', fontSize: 13 },
  featured: { gap: 10 },
  eyebrow: { color: '#a1a1aa', fontSize: 11, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.2 },
  eyebrowSmall: { color: '#a1a1aa', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.1, flexShrink: 1 },
  live: { color: '#f87171' },
  stateLabel: { color: '#71717a', fontSize: 10, textTransform: 'uppercase', letterSpacing: 1.2 },
  stateSmall: { color: '#71717a', fontSize: 10, textTransform: 'uppercase' },
  teams: { gap: 6 },
  teamsCompact: { gap: 4 },
  teamRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  teamIdentity: { flexGrow: 1, flexShrink: 1, flexDirection: 'row', alignItems: 'center', gap: 7 },
  teamName: { color: '#f4f4f5', fontSize: 17, fontWeight: '700', flexShrink: 1 },
  teamNameCompact: { fontSize: 14 },
  dim: { color: '#71717a' },
  score: { color: '#f4f4f5', fontSize: 17, fontWeight: '800', fontVariant: ['tabular-nums'] },
  player: { width: '100%', aspectRatio: 16 / 9, backgroundColor: '#000', borderRadius: 10, overflow: 'hidden' },
  webview: { flex: 1, backgroundColor: '#000' },
  sources: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8 },
  sourcesLabel: { color: '#52525b', fontSize: 10, textTransform: 'uppercase', letterSpacing: 1 },
  sourceChip: { color: '#71717a', fontSize: 11, textTransform: 'uppercase', paddingHorizontal: 6, paddingVertical: 2 },
  sourceChipOn: { color: '#34d399' },
  sourcesHint: { color: '#3f3f46', fontSize: 10 },
  noStream: { borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', padding: 14 },
  upNext: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, borderRadius: 10, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', padding: 12 },
  upNextCopy: { flex: 1, gap: 2 },
  upNextLabel: { color: '#71717a', fontSize: 10, textTransform: 'uppercase', letterSpacing: 1.2 },
  upNextTeam: { color: '#d4d4d8', fontSize: 14, fontWeight: '600' },
  countdown: { alignItems: 'flex-end' },
  countdownValue: { color: '#a1a1aa', fontSize: 16, fontWeight: '700', fontVariant: ['tabular-nums'] },
  countdownLabel: { color: '#52525b', fontSize: 9, textTransform: 'uppercase', letterSpacing: 1 },
  grid: { gap: 10, marginTop: 6 },
  sectionLabel: { color: '#71717a', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.5 },
  card: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.4)', padding: 14, gap: 10 },
  cardTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  cardActions: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  watchLink: { color: '#34d399', fontSize: 11, fontWeight: '700', textTransform: 'uppercase' },
  schedule: { gap: 12, marginTop: 10 },
  sectionTitle: { color: '#fafafa', fontSize: 20, fontWeight: '800' },
  building: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  tabs: { flexDirection: 'row', alignSelf: 'flex-start', gap: 4, borderRadius: 10, backgroundColor: 'rgba(24,24,27,0.6)', padding: 4 },
  tab: { borderRadius: 8, paddingHorizontal: 12, paddingVertical: 7 },
  tabOn: { backgroundColor: '#27272a' },
  tabText: { color: '#71717a', fontSize: 12, fontWeight: '600' },
  tabTextOn: { color: '#f4f4f5' },
  daysBox: { borderRadius: 12, borderWidth: StyleSheet.hairlineWidth, borderColor: '#27272a', backgroundColor: 'rgba(24,24,27,0.4)', padding: 14, gap: 16 },
  day: { gap: 4 },
  dayTitle: { color: '#71717a', fontSize: 10, fontWeight: '700', textTransform: 'uppercase', letterSpacing: 1.5, marginBottom: 4 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 10, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: 'rgba(39,39,42,0.7)' },
  rowTime: { width: 64 },
  liveSmall: { color: '#f87171', fontSize: 11, fontWeight: '700' },
  rowMain: { flex: 1, minWidth: 0, gap: 2 },
  rowTeamLine: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  rowTeam: { color: '#e4e4e7', fontSize: 14, fontWeight: '600', flexShrink: 1 },
  rowWin: { color: '#fafafa' },
  rowLose: { color: '#71717a' },
  rowScore: { color: '#e4e4e7', fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
  vs: { color: '#52525b', fontSize: 11 },
  meta: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginTop: 2 },
  metaText: { color: '#52525b', fontSize: 10, textTransform: 'uppercase', letterSpacing: 0.8, flexShrink: 1 },
  edgeChip: { color: '#71717a', fontSize: 10, paddingHorizontal: 4 },
  edgeChipOn: { color: '#fcd34d', backgroundColor: 'rgba(245,158,11,0.1)', borderRadius: 4 },
  dim: { color: '#71717a', fontSize: 11 },
  fav: { alignItems: 'flex-end', maxWidth: 96 },
  favName: { color: '#a1a1aa', fontSize: 11, fontWeight: '500' },
  favPct: { color: '#6ee7b7', fontSize: 12, fontVariant: ['tabular-nums'], marginTop: 4 },
  footnote: { color: '#52525b', fontSize: 11, lineHeight: 16 },
});
