import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { API_BASE, getJson } from './apiClient.cjs';
import { HOME_PATHS, bracketAction, editionLead, eligibleFights, readJson } from './homeData.cjs';
import { appPath, editionFeed } from './homeEdition.cjs';
import { bracketLine, crowdShare, heroFight, pickProgress } from './forYou.cjs';
import { Bar, SkeletonCard } from './Skeleton';
import { loadCard, loadCrowd, loadPool, savePick } from './ufcData';
import { themedSheet, useTint } from './themed';
import LeadStory from './LeadStory';
import ScoreStrip from './HomeEdition/ScoreStrip';
import { fromEdition } from './HomeEdition/scoreStrip.cjs';
import ResearchCard from './HomeEdition/ResearchCard';
import { AroundTheLeagues, Discoveries, FreeResearchToday, ResearchToday, TodayStories, TodaysGames, TrendingResearch } from './HomeEdition/Sections';

// Home: the website's homepage edition first, in the website's phone order (pages/index.tsx):
// score strip, lead, its free research card, free research today, research today's props,
// previews, discoveries, trending, today's games, around the leagues, final scores. Then the
// app's own places to play: the competition cards, the main event pick, fighters, the reader's
// places and schools (`children`) and their people.
const C = { bg: '#0f0f11', panel: '#18181b', line: '#27272a', text: '#e5e5e5', muted: '#9ca3af', faint: '#71717a', green: '#22c55e' };
const lastName = name => String(name || '').trim().split(/\s+/).slice(-1)[0] || name;
const kickerDay = (lockAt, now) => {
  if (!Number.isFinite(lockAt)) return '';
  const day = new Date(lockAt), today = new Date(now);
  if (day.toDateString() === today.toDateString()) return 'Tonight';
  return day.toLocaleDateString(undefined, { weekday: 'long' });
};


function Section({ title, link, onPress, children }) {
  const s = useStyles();
  return (
    <View style={s.section}>
      <View style={s.rowBetween}>
        <Text accessibilityRole="header" style={s.heading}>{title}</Text>
        {link && <Pressable accessibilityRole="button" onPress={onPress} style={s.touch}><Text style={s.link}>{link}</Text></Pressable>}
      </View>
      {children}
    </View>
  );
}

function Action({ label, onPress, secondary = false }) {
  const s = useStyles();
  return (
    <Pressable accessibilityRole="button" onPress={onPress} style={[s.action, secondary && s.actionSecondary]}>
      <Text style={[s.actionText, secondary && s.link]}>{label}</Text>
    </Pressable>
  );
}

// Loading previews: same footprint as the card they stand in for, bars only,
// the way the web's QuietCard and skeletons do it. They never show a number.
function CrowdSkeleton() {
  const s = useStyles();
  return (
    <SkeletonCard label="Loading what other fans picked" style={s.split}>
      <View style={s.rowBetween}><Bar width="30%" height={13} /><Bar width="30%" height={13} /></View>
      <Bar height={6} radius={3} />
      <Bar width="35%" height={12} />
    </SkeletonCard>
  );
}

export default function NativeHome({ navigate, openSheet = () => {}, refreshToken = 0, onPersonalize, people, openPlayer, children }) {
  const s = useStyles();
  const tint = useTint();
  const [refresh, setRefresh] = useState(0);
  const [card, setCard] = useState(null);
  const [pool, setPool] = useState({ ready: false, pending: true, failed: false });
  const [bracket, setBracket] = useState({ data: null, status: null, pending: true });
  const [crowd, setCrowd] = useState({ data: null, pending: false, failed: false });
  const [busy, setBusy] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [data, setData] = useState({});
  const [failed, setFailed] = useState({});
  const [feedBusy, setFeedBusy] = useState(true);
  const [clock, setClock] = useState(Date.now());

  useEffect(() => { const id = setInterval(() => setClock(Date.now()), 30000); return () => clearInterval(id); }, []);

  useEffect(() => {
    const controller = new AbortController();
    setBusy(true); setSaveError(null);
    setPool(prev => ({ ...prev, pending: true }));
    setBracket(prev => ({ ...prev, pending: true }));
    Promise.allSettled([
      loadCard(controller.signal).then(value => { if (!controller.signal.aborted) setCard(value); }),
      loadPool(controller.signal)
        .then(slate => { if (!controller.signal.aborted) setPool({ ready: !!slate, pending: false, failed: false }); })
        .catch(() => { if (!controller.signal.aborted) setPool(prev => ({ ...prev, pending: false, failed: !prev.ready })); }),
      getJson('/brackets/cfp-2026', { signal: controller.signal })
        .then(data => { if (!controller.signal.aborted) setBracket({ data, status: null, pending: false }); })
        .catch(error => { if (!controller.signal.aborted) setBracket({ data: null, status: error.status || 'error', pending: false }); }),
    ]).then(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [refresh, refreshToken]);

  // The homepage edition. It fails on its own and keeps what is on screen.
  useEffect(() => {
    const controller = new AbortController();
    setFeedBusy(true);
    readJson(HOME_PATHS.edition, fetch, controller.signal)
      .then(value => { if (!controller.signal.aborted) { setData({ edition: value }); setFailed({}); } })
      .catch(() => { if (!controller.signal.aborted) setFailed({ edition: true }); })
      .finally(() => { if (!controller.signal.aborted) setFeedBusy(false); });
    return () => controller.abort();
  }, [refresh, refreshToken]);

  const hero = heroFight(card?.fights, clock);
  const myPick = hero ? card.picks.find(p => p.fightKey === hero.fightKey) : null;
  const progress = pickProgress(card?.fights, card?.picks);

  const refreshCrowd = useCallback(fightKey => {
    setCrowd(prev => ({ ...prev, pending: true, failed: false }));
    loadCrowd(fightKey)
      .then(data => setCrowd({ data, pending: false, failed: false }))
      .catch(() => setCrowd({ data: null, pending: false, failed: true }));
  }, []);
  useEffect(() => {
    setCrowd({ data: null, pending: false, failed: false });
    if (hero && myPick) refreshCrowd(hero.fightKey);
  }, [hero?.fightKey, myPick?.side, refreshCrowd]);

  const pick = async side => {
    if (!hero || saving || myPick?.side === side) return;
    setSaving(true); setSaveError(null);
    try {
      // Same rule as the picks screen: a method already chosen stays with the pick.
      await savePick(hero.fightKey, side, myPick?.method ?? null);
      setCard(await loadCard());
    } catch (error) {
      setSaveError(error.message || 'Your pick could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  const split = crowdShare(crowd.data);
  const bracketInfo = bracketLine(bracket.data, bracket.status);
  const openFights = eligibleFights(card, clock);
  const fights = openFights.filter(f => f.fightKey !== hero?.fightKey);
  const lead = editionLead(data.edition);
  const feed = editionFeed(data.edition);

  return (
    <ScrollView style={s.root} contentContainerStyle={s.content}
      refreshControl={<RefreshControl refreshing={(busy || feedBusy) && !!card} onRefresh={() => setRefresh(x => x + 1)} tintColor={tint(C.green)} />}>
      {!API_BASE && <Text style={s.warning}>Invalid API base. Configure a valid HTTPS API URL.</Text>}
      {failed.edition && <Text style={s.warning}>Today's edition could not be loaded. Pull to refresh.</Text>}
      {!feed && !failed.edition && feedBusy && <Text style={s.muted}>Loading today's edition…</Text>}

      {feed && <ScoreStrip cells={feed.scoreboard.map(fromEdition)} inset={20} onPress={cell => { const path = appPath(cell.link); if (path) navigate(path); }} />}

      {lead && (
        <LeadStory lead={lead} onPress={() => lead.playerId ? navigate('/player/' + encodeURIComponent(lead.playerId)) : navigate('/props')} />
      )}

      {feed && (
        <View style={s.edition}>
          <ResearchCard card={feed.card} navigate={navigate} />
          <FreeResearchToday cards={feed.freeCards} navigate={navigate} onAll={() => navigate('/props')} />
          <ResearchToday research={feed.research} navigate={navigate} />
          <TodayStories stories={feed.previews} games={feed.scoreboard} navigate={navigate} />
          <Discoveries leads={feed.discoveries} games={feed.scoreboard} navigate={navigate} />
          <TrendingResearch items={feed.trending} navigate={navigate} />
          <TodaysGames games={feed.live} navigate={navigate} />
          <AroundTheLeagues items={feed.around} navigate={navigate} />
          <TodayStories stories={feed.recaps} games={feed.scoreboard} navigate={navigate} title="Final scores" />
        </View>
      )}

      <Section title="Get in the game">
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.rail}>
          {openFights.length > 0 && (
            <View style={s.gameCard}>
              <Text style={s.kicker}>UFC · FIGHT WEEK</Text>
              <Text style={s.cardTitle}>{openFights[0].event || 'Upcoming UFC card'}</Text>
              <Text style={s.muted}>{progress.picked} of {progress.total} fights picked</Text>
              <Action label="Make your picks" onPress={() => navigate('/leagues/ufc?tab=predict')} />
              {pool.ready && <Action secondary label="Build a lineup" onPress={() => navigate('/leagues/ufc?tab=lineup')} />}
            </View>
          )}
          <View style={s.gameCard}>
            <Text style={s.kicker}>COLLEGE FOOTBALL</Text>
            <Text style={s.cardTitle}>Bracket Challenge</Text>
            <Text style={s.muted}>{bracketInfo?.text || 'Loading the bracket…'}</Text>
            <Action label={bracketAction(bracket.data) || 'Open bracket'} onPress={() => navigate('/brackets')} />
          </View>
        </ScrollView>
      </Section>

      {/* Pick the main event. */}
      {hero && (
        <View style={s.panel}>
          <Text style={s.kicker}>{[hero.event, kickerDay(hero.lockAt, clock)].filter(Boolean).join(' · ').toUpperCase()}</Text>
          <Text style={s.heroTitle}>{/main/i.test(hero.cardSegment || '') ? 'Who takes the main event?' : 'Who wins this one?'}</Text>
          <View style={s.sides}>
            {[['home', hero.home], ['away', hero.away]].map(([side, fighter]) => {
              const on = myPick?.side === side;
              return (
                <Pressable key={side} accessibilityRole="button" accessibilityLabel={fighter.name}
                  accessibilityState={{ selected: on, disabled: saving }}
                  disabled={saving} onPress={() => pick(side)} style={[s.side, on && s.sideOn, saving && s.dim]}>
                  <Text style={[s.sideName, on && s.sideNameOn]} numberOfLines={1}>{lastName(fighter.name)}</Text>
                  <Text style={s.muted}>{on ? 'Your pick ✓' : fighter.record || 'Record unavailable'}</Text>
                </Pressable>
              );
            })}
          </View>
          {saveError && <Text style={s.warning}>{saveError}</Text>}
          {myPick && !split && (crowd.pending || (!crowd.data && !crowd.failed)) && <CrowdSkeleton />}
          {myPick && !split && crowd.failed && <Text style={s.faint}>What other fans picked isn't available right now.</Text>}
          {myPick && !split && crowd.data && !crowd.pending && <Text style={s.faint}>You are the first fan to pick this fight.</Text>}
          {myPick && split && (
            <View style={s.split}>
              <View style={s.rowBetween}>
                <Text style={s.muted}>{lastName(hero.home.name)} {split.home}%</Text>
                <Text style={s.muted}>{split.away}% {lastName(hero.away.name)}</Text>
              </View>
              <View style={s.bar}>
                <View style={[s.barHome, { flex: split.home }]} />
                <View style={[s.barAway, { flex: split.away }]} />
              </View>
              <Text style={s.faint}>{split.total} {split.total === 1 ? 'fan has' : 'fans have'} picked</Text>
            </View>
          )}
        </View>
      )}

      {children}

      {fights.length > 0 && (
        <Section title="Fighters to watch" link="Fight card" onPress={() => navigate('/leagues/ufc?tab=predict')}>
          {fights.slice(0, 4).map(f => (
            <Pressable accessibilityRole="button" key={f.fightKey} style={s.game} onPress={() => navigate('/leagues/ufc?tab=predict')}>
              <Text style={s.kicker}>{f.cardSegment || 'Upcoming fight'}</Text>
              <Text style={s.body}>{f.away.name} vs. {f.home.name}</Text>
            </Pressable>
          ))}
        </Section>
      )}

      <View style={s.sectionHead}>
        <Text style={s.heading}>Your people</Text>
        {onPersonalize && <Pressable accessibilityRole="button" onPress={onPersonalize} style={s.touch}><Text style={s.link}>Personalize</Text></Pressable>}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.people}>
        {people.map(person => (
          <Pressable key={person.id} style={s.person} accessibilityRole="button" onPress={() => openPlayer(person)}>
            <View style={s.avatar}><Text style={s.avatarText}>{person.name.split(/\s+/).slice(0, 2).map(word => word[0]).join('')}</Text></View>
            <Text style={s.personName} numberOfLines={1}>{person.name}</Text>
          </Pressable>
        ))}
        <Pressable accessibilityRole="button" onPress={() => openSheet('explore')} style={s.person}>
          <View style={[s.avatar, s.avatarAdd]}><Text style={s.addText}>+</Text></View>
          <Text style={s.personName}>Find more</Text>
        </Pressable>
      </ScrollView>

      {openFights.length > 0 && (
        <Pressable accessibilityRole="button" onPress={() => navigate('/leagues/ufc?tab=boards')} style={s.panel}>
          <Text style={s.cardTitle}>Play against people from home</Text>
          <Text style={s.muted}>One lineup, scored on a board for everyone and for each place you choose to represent.</Text>
          <Text style={s.link}>See the boards ›</Text>
        </Pressable>
      )}
    </ScrollView>
  );
}

const useStyles = themedSheet({
  matchTeam: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8 },
  matchTeamName: { flexShrink: 1 },
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 20, gap: 14, paddingBottom: 32 },
  date: { color: C.muted, fontSize: 14, marginTop: 4 },
  title: { color: C.text, fontSize: 34, fontWeight: '800', marginTop: -8 },
  section: { gap: 10, marginTop: 8 },
  edition: { gap: 28, marginTop: 6, marginBottom: 12 },
  game: { padding: 14, backgroundColor: C.panel, borderRadius: 14, gap: 6 },
  story: { paddingVertical: 12, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: C.line, gap: 5 },
  rail: { gap: 12, paddingRight: 8 },
  gameCard: { width: 285, padding: 18, borderRadius: 20, backgroundColor: '#202520', gap: 10 },
  action: { backgroundColor: C.green, minHeight: 44, borderRadius: 10, padding: 9, alignItems: 'center', justifyContent: 'center' },
  actionSecondary: { backgroundColor: 'transparent', borderWidth: 1, borderColor: '#3f5343' },
  actionText: { color: C.bg, fontSize: 14, fontWeight: '700' },
  panel: { backgroundColor: C.panel, borderRadius: 20, padding: 18, gap: 12 },
  kicker: { color: C.green, fontSize: 11, fontWeight: '700', letterSpacing: 0.8, flexShrink: 1 },
  heroTitle: { color: C.text, fontSize: 24, fontWeight: '800' },
  sides: { flexDirection: 'row', gap: 10 },
  side: { flex: 1, borderRadius: 14, borderWidth: 1, borderColor: C.line, padding: 14, gap: 4 },
  sideOn: { borderColor: C.green, backgroundColor: '#12301d' },
  sideName: { color: C.text, fontSize: 18, fontWeight: '700' },
  sideNameOn: { color: '#bbf7d0' },
  dim: { opacity: 0.6 },
  split: { gap: 6 },
  bar: { flexDirection: 'row', height: 6, borderRadius: 3, overflow: 'hidden', backgroundColor: C.line },
  barHome: { backgroundColor: C.green },
  barAway: { backgroundColor: '#52525b' },
  rowBetween: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  sectionHead: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 8 },
  heading: { color: C.text, fontSize: 20, fontWeight: '700' },
  people: { gap: 16, paddingRight: 8 },
  person: { width: 76, alignItems: 'center', gap: 4 },
  avatar: { width: 64, height: 64, borderRadius: 32, backgroundColor: '#27272a', alignItems: 'center', justifyContent: 'center' },
  avatarText: { color: C.text, fontSize: 20, fontWeight: '700' },
  avatarAdd: { backgroundColor: 'transparent', borderWidth: 1, borderColor: C.line, borderStyle: 'dashed' },
  addText: { color: C.muted, fontSize: 26 },
  personName: { color: C.text, fontSize: 12, fontWeight: '600', textAlign: 'center' },
  cardTitle: { color: C.text, fontSize: 20, fontWeight: '700' },
  vote: { flex: 1, minHeight: 44, borderRadius: 12, borderWidth: 1, borderColor: C.line, alignItems: 'center', justifyContent: 'center' },
  voteText: { color: C.text, fontSize: 15, fontWeight: '600' },
  touch: { minHeight: 44, justifyContent: 'center', alignSelf: 'flex-start' },
  body: { color: C.text, fontSize: 15, fontWeight: '500', flexShrink: 1 },
  link: { color: C.green, fontSize: 14, fontWeight: '600' },
  muted: { color: C.muted, fontSize: 13, lineHeight: 19 },
  faint: { color: C.faint, fontSize: 12 },
  preview: { color: C.faint, fontSize: 11, fontWeight: '600', borderWidth: 1, borderColor: C.line, borderRadius: 6, paddingHorizontal: 6, paddingVertical: 2, overflow: 'hidden' },
  warning: { color: '#fbbf24', fontSize: 13 },
});
