import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { API_BASE, getJson } from './apiClient.cjs';
import { feedKey, gameStories, gameStoryLabel, homeFeed, recapPicture } from './gameStoryFeed.cjs';
import RecapPicture from './RecapPicture';
import { HOME_PATHS, PREVIEW_LEAGUES, bracketAction, conversations, dayBuckets, editionLead, eligibleFights, featuredProp, gamesForToday, readJson } from './homeData.cjs';
import { bracketLine, crowdShare, heroFight, pickProgress } from './forYou.cjs';
import { SAMPLE_DISCOVER } from './previewContent.cjs';
import { Bar, SkeletonCard } from './Skeleton';
import { loadCard, loadCrowd, loadPool, savePick } from './ufcData';
import { themedSheet, useTint } from './themed';
import TeamLogo from './TeamLogo';
import LeadStory from './LeadStory';
import { usePickRecord, useReloadWhenActive } from './PickRecord';
import { homeSummary, recordText, summaryText } from './pickRecord.cjs';
import { homeLead } from './homeLead.cjs';
import { logOnce } from './participation';

// For You, one scroll of sections. The live ones are the game cards (UFC only while a
// card is open for picks), the main event pick with the real crowd split, games, fighters,
// the featured player and news. `children` are the reader's own places and schools.
const C = { bg: '#0f0f11', panel: '#18181b', line: '#27272a', text: '#e5e5e5', muted: '#9ca3af', faint: '#71717a', green: '#22c55e' };
const lastName = name => String(name || '').trim().split(/\s+/).slice(-1)[0] || name;
const kickerDay = (lockAt, now) => {
  if (!Number.isFinite(lockAt)) return '';
  const day = new Date(lockAt), today = new Date(now);
  if (day.toDateString() === today.toDateString()) return 'Tonight';
  return day.toLocaleDateString(undefined, { weekday: 'long' });
};

const dateText = value => Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' }) : '';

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

function Preview({ label = 'Preview' }) {
  const s = useStyles();
  return <Text style={s.preview}>{label}</Text>;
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

// The one card on top: the most useful thing about your competitions right now (live, fresh
// results, or the next lock). Nothing to say means no card, and Home opens on the news.
function LeadCard({ lead, onPicks, navigate, openDfs }) {
  const s = useStyles();
  if (!lead) return null;
  const go = lead.action === 'dfs' ? openDfs : lead.action === 'play' || lead.action === 'record' ? onPicks : () => navigate('/scores');
  return (
    <View style={[s.panel, s.leadPanel]}>
      <Text style={s.kicker}>{lead.kicker}</Text>
      <Text style={s.cardTitle}>{lead.title}</Text>
      {!!lead.detail && <Text style={s.muted}>{lead.detail}</Text>}
      <Action label={lead.kind === 'next' ? (lead.action === 'dfs' ? 'Build a lineup' : 'Make your picks') : 'See your picks'} onPress={go || (() => {})} />
    </View>
  );
}

// Your picks: last day's results and what is still to play, or an invitation to make one.
function PicksCard({ picks, onPicks, navigate }) {
  const s = useStyles();
  if (picks.status !== 'ready') return null;
  if (!picks.picks.length) {
    return (
      <View style={s.gameCard}>
        <Text style={s.kicker}>YOUR PICKS</Text>
        <Text style={s.cardTitle}>Pick a winner</Text>
        <Text style={s.muted}>Pick a winner in Scores. Each pick is graded after the final and goes on your record.</Text>
        <Action label="Pick a game" onPress={() => navigate('/scores')} />
      </View>
    );
  }
  const line = summaryText(homeSummary(picks.picks));
  const graded = picks.record.wins + picks.record.losses + picks.record.voids > 0;
  return (
    <View style={s.gameCard}>
      <Text style={s.kicker}>YOUR PICKS</Text>
      <Text style={s.cardTitle}>{graded ? 'Record ' + recordText(picks.record) : 'Your picks are in'}</Text>
      <Text style={s.muted}>{line || 'Nothing open right now.'}</Text>
      <Action label="See your record" onPress={onPicks || (() => {})} />
      <Action secondary label="Pick a game" onPress={() => navigate('/scores')} />
    </View>
  );
}

export default function NativeHome({ navigate, openSheet = () => {}, refreshToken = 0, onPersonalize, people, openPlayer, active, onPicks, openDfs, children }) {
  const s = useStyles();
  const myPicks = usePickRecord();
  useReloadWhenActive(active);
  // The experiment's control cohort sees the same feed without competition promotion (off by default).
  const promote = myPicks.cohort !== 'feed_only';
  const lead = promote && myPicks.status === 'ready' ? homeLead({ picks: myPicks.picks, record: myPicks.record, items: myPicks.items }) : null;
  useEffect(() => {
    if (!active) return;
    logOnce('home', 'home_seen', 'home');
    if (lead) logOnce('home-lead', 'competition_seen', 'home_lead');
    if (lead && lead.kind === 'results') logOnce('home-results', 'result_seen', 'home_lead');
  }, [active, lead && lead.kind]);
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
  const [vote, setVote] = useState(null);
  const [showWhy, setShowWhy] = useState(false);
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

  // Games, the homepage lead, featured player and news. Each source fails on its own and keeps what is on screen.
  useEffect(() => {
    const controller = new AbortController();
    const live = () => !controller.signal.aborted;
    setFeedBusy(true); setFailed({});
    const run = async (key, load) => {
      try { const value = await load(); if (live()) setData(prev => ({ ...prev, [key]: value })); }
      catch { if (live()) setFailed(prev => ({ ...prev, [key]: true })); }
    };
    // A limited preview of five leagues; full league coverage remains in Scores.
    const scoreJobs = PREVIEW_LEAGUES.flatMap(league => dayBuckets(new Date()).map(bucket => ({ league, bucket })));
    Promise.all([
      ...['featured', 'news', 'gameStories', 'edition'].map(key => run(key, () => readJson(HOME_PATHS[key], fetch, controller.signal))),
      run('games', async () => {
        const result = await Promise.allSettled(scoreJobs.map(async ({ league, bucket }) => {
          const games = await readJson('/' + league + '/games?date=' + bucket, fetch, controller.signal);
          if (!Array.isArray(games)) throw Error('Unexpected scoreboard response');
          return { league, bucket, games };
        }));
        if (live() && result.some(x => x.status === 'rejected')) setFailed(prev => ({ ...prev, games: true }));
        if (result.every(x => x.status === 'rejected')) throw Error('Scores unavailable');
        return result.filter(x => x.status === 'fulfilled').map(x => x.value);
      }),
    ]).then(() => { if (live()) setFeedBusy(false); });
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
  const date = new Date(clock);
  const openFights = eligibleFights(card, clock);
  const fights = openFights.filter(f => f.fightKey !== hero?.fightKey);
  const prop = featuredProp(data.featured, clock);
  const storyLead = editionLead(data.edition);
  const games = gamesForToday(data.games || [], date);
  const news = homeFeed(conversations(data.news), gameStories(data.gameStories, clock));

  return (
    <ScrollView style={s.root} contentContainerStyle={s.content}
      refreshControl={<RefreshControl refreshing={(busy || feedBusy) && !!card} onRefresh={() => setRefresh(x => x + 1)} tintColor={tint(C.green)} />}>
      <Text style={s.date}>{date.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</Text>
      <View style={s.rowBetween}>
        <Text accessibilityRole="header" style={s.title}>For You</Text>
        {onPersonalize && <Pressable accessibilityRole="button" onPress={onPersonalize} style={s.touch}><Text style={s.link}>Personalize</Text></Pressable>}
      </View>
      {!API_BASE && <Text style={s.warning}>Invalid API base. Configure a valid HTTPS API URL.</Text>}

      {storyLead && (
        <LeadStory lead={storyLead} onPress={() => storyLead.playerId ? navigate('/player/' + encodeURIComponent(storyLead.playerId)) : navigate('/props')} />
      )}
      <LeadCard lead={lead} onPicks={onPicks} navigate={navigate} openDfs={openDfs} />

      <Section title="Get in the game">
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.rail}>
          {promote && <PicksCard picks={myPicks} onPicks={onPicks} navigate={navigate} />}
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

      <Section title="Live & upcoming" link="All scores" onPress={() => navigate('/scores')}>
        <Text style={s.muted}>NBA, NFL, college football, NHL and UFC preview</Text>
        {failed.games && <Text style={s.warning}>Some score sources unavailable</Text>}
        {!games.length && !failed.games && <Text style={s.muted}>{feedBusy ? 'Loading games…' : 'No eligible games in this preview today.'}</Text>}
        {games.map(g => (
          <Pressable accessibilityRole="button" key={g.league + ':' + g.game_id} style={s.game}
            onPress={() => navigate('/game/' + g.league + '/' + encodeURIComponent(String(g.game_id)), g)}>
            <Text style={s.kicker}>{g.league.toUpperCase()} · {g.state === 'in' ? 'LIVE' : g.state === 'post' ? 'FINAL' : dateText(g.date) || 'Scheduled'}</Text>
            {[g.away, g.home].map((team, i) => (
              <View key={i} style={s.rowBetween}>
                <View style={s.matchTeam}>
                  <TeamLogo league={g.league} team={team} />
                  <Text style={[s.body, s.matchTeamName]}>{team.name}</Text>
                </View>
                {g.state !== 'pre' && team.score !== null && team.score !== undefined && team.score !== '' && <Text style={s.body}>{String(team.score)}</Text>}
              </View>
            ))}
          </Pressable>
        ))}
      </Section>

      {children}

      <Section title="News & analysis" link="News" onPress={() => navigate('/news')}>
        {failed.news && <Text style={s.warning}>Conversations unavailable. Pull to refresh.</Text>}
        {failed.gameStories && <Text style={s.warning}>Game stories unavailable. Pull to refresh.</Text>}
        {!news.length && !failed.news && <Text style={s.muted}>{feedBusy ? 'Loading news…' : 'No stories available.'}</Text>}
        {news.map(c => (
          <Pressable accessibilityRole="button" key={feedKey(c)} style={s.story} onPress={() => navigate('/news', c)}>
            {c.kind === 'recap' && <RecapPicture picture={recapPicture(c)} height={170} muted={s.muted} />}
            <Text style={s.kicker}>{String(c.league || 'Sports').toUpperCase()} · {c.kind ? gameStoryLabel(c) + ' · ' : ''}{new Date(c.story_time).toLocaleDateString()}</Text>
            <Text style={s.body}>{c.title}</Text>
            {typeof (c.excerpt || c.paragraph) === 'string' && <Text numberOfLines={3} style={s.muted}>{c.excerpt || c.paragraph}</Text>}
            {!!c.kind && <Text style={s.link}>Legendary Picks</Text>}
            {Number.isFinite(c.source_count) && <Text style={s.muted}>{c.source_count} sources · Open News</Text>}
          </Pressable>
        ))}
      </Section>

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

      {prop && (
        <Section title="Featured player">
          <Pressable accessibilityRole="button" style={s.game} onPress={() => navigate('/player/' + encodeURIComponent(String(prop.player_id)))}>
            <Text style={s.kicker}>{[prop.matchup.away, prop.matchup.home].filter(Boolean).join(' at ')} · {dateText(prop.matchup.start_time)}</Text>
            <Text style={s.cardTitle}>{prop.player}</Text>
            <Text style={s.muted}>{[prop.team, String(prop.market || '').replace(/_/g, ' '), prop.line != null ? 'Line ' + prop.line : null].filter(Boolean).join(' · ')}</Text>
            {Array.isArray(prop.games) && prop.games.length > 0 && <Text style={s.body}>Recent values: {prop.games.slice(-5).map(g => g.value == null ? '—' : String(g.value)).join(' · ')}</Text>}
          </Pressable>
        </Section>
      )}

      <View style={s.sectionHead}><Text style={s.heading}>Your people</Text></View>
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

      <View style={s.panel}>
        <View style={s.rowBetween}><Text style={s.kicker}>{SAMPLE_DISCOVER.reason.toUpperCase()}</Text><Preview label="Sample story" /></View>
        <Text style={s.cardTitle}>{SAMPLE_DISCOVER.title}</Text>
        <Pressable accessibilityRole="button" onPress={() => setShowWhy(x => !x)} style={s.touch}>
          <Text style={s.link}>{showWhy ? 'Hide' : 'Why this?'}</Text>
        </Pressable>
        {showWhy && <Text style={s.muted}>{SAMPLE_DISCOVER.why}</Text>}
      </View>

      {hero && (
        <View style={s.panel}>
          <View style={s.rowBetween}><Text style={s.kicker}>FAN VOICES</Text><Preview label="Preview · not saved" /></View>
          <Text style={s.body}>Does {lastName(hero.home.name)} vs. {lastName(hero.away.name)} go the distance?</Text>
          <View style={s.sides}>
            {['Yes', 'No'].map(answer => (
              <Pressable key={answer} accessibilityRole="button" accessibilityState={{ selected: vote === answer }}
                onPress={() => setVote(answer)} style={[s.vote, vote === answer && s.sideOn]}>
                <Text style={[s.voteText, vote === answer && s.sideNameOn]}>{answer}</Text>
              </Pressable>
            ))}
          </View>
          {vote && <Text style={s.faint}>Votes stay on this screen until polls have a server.</Text>}
        </View>
      )}

      {openFights.length > 0 && (
        <Pressable accessibilityRole="button" onPress={() => navigate('/leagues/ufc?tab=boards')} style={s.panel}>
          <Text style={s.cardTitle}>Play against people from home</Text>
          <Text style={s.muted}>One lineup, scored on a board for everyone and for each place you choose to represent.</Text>
          <Text style={s.link}>See the boards ›</Text>
        </Pressable>
      )}

      {/* A finite feed: say so at the end instead of loading more. */}
      <View style={s.caughtUp}>
        <Text style={s.cardTitle}>You're caught up</Text>
        <Text style={s.muted}>{lead && lead.kind === 'next' ? `Next up: ${lead.title}, ${lead.detail.toLowerCase()}.` : 'New stories and results land here as they happen.'}</Text>
      </View>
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
  game: { padding: 14, backgroundColor: C.panel, borderRadius: 14, gap: 6 },
  story: { paddingVertical: 12, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: C.line, gap: 5 },
  rail: { gap: 12, paddingRight: 8 },
  gameCard: { width: 285, padding: 18, borderRadius: 20, backgroundColor: '#202520', gap: 10 },
  action: { backgroundColor: C.green, minHeight: 44, borderRadius: 10, padding: 9, alignItems: 'center', justifyContent: 'center' },
  actionSecondary: { backgroundColor: 'transparent', borderWidth: 1, borderColor: '#3f5343' },
  actionText: { color: C.bg, fontSize: 14, fontWeight: '700' },
  panel: { backgroundColor: C.panel, borderRadius: 20, padding: 18, gap: 12 },
  leadPanel: { borderWidth: 1, borderColor: C.green },
  caughtUp: { alignItems: 'center', gap: 6, paddingVertical: 28 },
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
