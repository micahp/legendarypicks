import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AppState, Pressable, RefreshControl, ScrollView, Text, View } from 'react-native';
import { API_BASE, getJson } from './apiClient.cjs';
import { HOME_PATHS, bracketAction, eligibleFights, readJson } from './homeData.cjs';
import { appPath, editionFeed, withLiveScores } from './homeEdition.cjs';
import { personalizeFeed } from './discovery.cjs';
import { bracketLine, crowdShare, heroFight, pickProgress } from './forYou.cjs';
import { Bar, SkeletonCard } from './Skeleton';
import { loadCard, loadCrowd, loadPool, savePick } from './ufcData';
import { themedSheet, useTint } from './themed';
import { usePickRecord, useReloadWhenActive } from './PickRecord';
import { homeSummary, recordText, summaryText } from './pickRecord.cjs';
import { homeLead } from './homeLead.cjs';
import { logOnce } from './participation';
import ScoreStrip from './HomeEdition/ScoreStrip';
import { fromEdition } from './HomeEdition/scoreStrip.cjs';
import FeaturedGames from './HomeEdition/FeaturedGames';
import { Discoveries, FreeResearchToday, ResearchToday, TodayStories, TrendingResearch } from './HomeEdition/Sections';
import { AroundTheLeagues, Band, Completed, ForYou, TopStories, Upcoming } from './HomeEdition/Feed';
import { RECENT_POLL_MS, aroundTheLeagues, areas, followedTeams, forYou, games, newsLeagues, recentlySettled, stripGames, topStories } from './homeFeed.cjs';
import { requestJson } from './apiClient.cjs';
import { useLpHeaders } from './GameCollectibles';

// Home, mobile first, in the December 30 order (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md,
// docs/design/homepage/LP-Home-Mobile.png, the logic in homeFeed.cjs): the live strip (live games
// only), Featured Props, Top Stories, For You, Upcoming, Completed Games and Around the Leagues,
// with a 10 px band between groups. Then the research and stories the edition also carries, and
// the app's own places to play: the competition cards, the main event pick, fighters, the reader's
// places and schools (`children`) and their people. The full schedule stays under Scores.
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

// The member's current competition status, when there is an actionable item.
function LeadCard({ lead, onPicks, navigate, openDfs }) {
  const s = useStyles();
  if (!lead) return null;
  // Picks buttons open Predict on the card's own league, never a default one.
  const go = lead.action === 'dfs' ? openDfs
    : (lead.action === 'play' || lead.action === 'record') && onPicks ? () => onPicks(lead.league)
    : () => navigate('/scores');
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
      <Action label="See your record" onPress={onPicks ? () => onPicks() : () => {}} />
      <Action secondary label="Pick a game" onPress={() => navigate('/scores')} />
    </View>
  );
}

export default function NativeHome({ navigate, openSheet = () => {}, refreshToken = 0, onPersonalize, people, openPlayer, active, onPicks, openDfs, prefs, activity, children }) {
  const s = useStyles();
  const myPicks = usePickRecord();
  const latestPicks = React.useRef(myPicks);
  latestPicks.current = myPicks;
  const [settlement, recheck] = useState(0);
  useReloadWhenActive(active);
  // A corrected final re-grades a recent pick on the server: read picks and cards again while
  // one is recent, and whenever the app comes back to the foreground.
  const watching = myPicks.status === 'ready' && recentlySettled(myPicks.picks);
  useEffect(() => {
    if (!active) return;
    const again = () => { latestPicks.current.reload(); recheck(n => n + 1); };
    const sub = AppState.addEventListener('change', state => { if (state === 'active') again(); });
    const timer = watching ? setInterval(() => { if (AppState.currentState === 'active') again(); }, RECENT_POLL_MS) : null;
    return () => { sub.remove(); if (timer) clearInterval(timer); };
  }, [active, watching]);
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
  const [clock, setClock] = useState(Date.now());
  const [clips, setClips] = useState([]);
  const [editorial, setEditorial] = useState(null);
  const [cards, setCards] = useState([]);
  const [gameCrowd, setGameCrowd] = useState({});
  const [filter, setFilter] = useState('All');
  const lpHeaders = useLpHeaders();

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
      .then(value => { if (!controller.signal.aborted) { setData(prev => ({ edition: prev.edition?.day === value.day ? { ...value, scoreboard: prev.edition.scoreboard } : value })); setFailed({}); } })
      .catch(() => { if (!controller.signal.aborted) setFailed({ edition: true }); })
      .finally(() => { if (!controller.signal.aborted) setFeedBusy(false); });
    return () => controller.abort();
  }, [refresh, refreshToken]);

  // Only the scores change during the day. Never hold up the daily edition for them.
  const editionDay = data.edition?.day;
  useEffect(() => {
    if (!active || !editionDay) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer;
    let prior = new Set((data.edition?.scoreboard || []).filter(g => g.state === 'post').map(g => g.league + ':' + g.game_id));
    async function readScores() {
      try {
        const live = await readJson(HOME_PATHS.live, fetch, signal);
        if (signal.aborted) return;
        if (!signal.aborted && live?.day >= editionDay) setClips(Array.isArray(live?.clips) ? live.clips : []);
        if (live?.day >= editionDay && Array.isArray(live.scoreboard)) {
          const finals = new Set(live.scoreboard.filter(g => g.state === 'post').map(g => g.league + ':' + g.game_id));
          if ([...finals].some(k => !prior.has(k)) || latestPicks.current.picks.some(p => !p.result && finals.has(p.key))) {
            latestPicks.current.reload();
            recheck(n => n + 1);
          }
          prior = finals;
        }
        if (live?.day > editionDay) {
          const edition = await readJson(HOME_PATHS.edition, fetch, signal);
          if (!signal.aborted) { setData({ edition: withLiveScores(edition, live) }); setFailed({}); }
        } else {
          setData(prev => ({ ...prev, edition: withLiveScores(prev.edition, live) }));
        }
      } catch {
        // Keep the last scores if the live feed or the next daily edition is unavailable.
      } finally {
        if (!signal.aborted) timer = setTimeout(readScores, 60000);
      }
    }
    readScores();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [active, editionDay, refresh, refreshToken]);

  // Top Stories and Around the Leagues: the editorial news, ranked over the fan's leagues. It
  // loads on its own after the edition, so news never holds up scores or props.
  const leagues = newsLeagues(prefs);
  const leagueParam = leagues.join(',');
  useEffect(() => {
    const controller = new AbortController();
    getJson('/news/editorial?leagues=' + encodeURIComponent(leagueParam), { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setEditorial(value); })
      .catch(() => { if (!controller.signal.aborted) setEditorial(prev => prev || { featured: [], latest: [] }); });
    return () => controller.abort();
  }, [leagueParam, refresh, refreshToken]);

  // The fan's earned cards, for For You and their games in Completed Games.
  useEffect(() => {
    if (!active) return;
    let live = true;
    lpHeaders().then(h => requestJson('/collectibles/me', { headers: h }))
      .then(value => { if (live) setCards(Array.isArray(value?.cards) ? value.cards : []); })
      .catch(() => {});
    return () => { live = false; };
  }, [active, lpHeaders, refresh, refreshToken, settlement]);

  const places = useMemo(() => areas(prefs), [prefs]);
  const edition = data.edition;
  const gameFeed = useMemo(() => (edition ? games(edition, clips) : null), [edition, clips]);
  const picksList = useMemo(() => (myPicks.status === 'ready' ? myPicks.picks : []), [myPicks.status, myPicks.picks]);
  const forYouState = useMemo(() => (gameFeed ? forYou({ feed: gameFeed, picks: picksList, cards, places, filter, now: clock }) : null),
    [gameFeed, picksList, cards, places, filter, clock]);
  const top = useMemo(() => topStories(editorial, { leagues, now: clock }), [editorial, leagueParam, clock]);
  const around = useMemo(() => aroundTheLeagues(editorial, edition?.around, top, { now: clock }), [editorial, edition, top, clock]);
  const strip = useMemo(() => stripGames(edition?.scoreboard, {
    pickKeys: new Set(picksList.filter(p => !p.result).map(p => p.key)),
    teams: new Set([...followedTeams(people), ...places.flatMap(a => a.teams)]),
  }), [edition, picksList, people, places]);

  // What other fans picked, for the games whose pick the fan sees: once per refresh, never per card.
  const crowdKeys = useMemo(() => {
    const keys = new Set(picksList.map(p => p.key));
    const shown = [...(forYouState?.groups.flat() || []).filter(i => i.kind === 'live').map(i => `${i.game.league}:${i.game.game_id}`),
      ...(gameFeed?.completed || []).slice(0, 6).map(i => i.key).filter(k => keys.has(k))];
    return [...new Set(shown)].slice(0, 6).sort().join('|');
  }, [forYouState, gameFeed, picksList]);
  useEffect(() => {
    if (!crowdKeys) return;
    const controller = new AbortController();
    Promise.allSettled(crowdKeys.split('|').map(key => {
      const league = key.split(':')[0];
      return getJson(`/sports/crowd?league=${encodeURIComponent(league)}&matchKey=${encodeURIComponent(key)}`, { signal: controller.signal })
        .then(counts => [key, counts]);
    })).then(results => {
      if (controller.signal.aborted) return;
      setGameCrowd(prev => ({ ...prev, ...Object.fromEntries(results.filter(r => r.status === 'fulfilled').map(r => r.value)) }));
    });
    return () => controller.abort();
  }, [crowdKeys, refresh, refreshToken]);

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
  // The shared edition, ordered inside each section by the fan's leagues, follows and activity.
  const feed = prefs ? personalizeFeed(editionFeed(data.edition), prefs, activity) : editionFeed(data.edition);

  return (
    <ScrollView style={s.root} contentContainerStyle={s.content}
      refreshControl={<RefreshControl refreshing={(busy || feedBusy) && !!card} onRefresh={() => setRefresh(x => x + 1)} tintColor={tint(C.green)} />}>
      {!API_BASE && <Text style={s.warning}>Invalid API base. Configure a valid HTTPS API URL.</Text>}
      {failed.edition && <Text style={s.warning}>Today's edition could not be loaded. Pull to refresh.</Text>}
      {!feed && !failed.edition && feedBusy && <Text style={s.muted}>Loading today's edition…</Text>}

      {feed && strip.length > 0 && <ScoreStrip cells={strip.map(fromEdition)} inset={20} onPress={cell => { const path = appPath(cell.link); if (path) navigate(path); }} />}

      {feed && <FeaturedGames slides={feed.featuredGames} fallbackCard={feed.freeCards[0]} navigate={navigate} />}

      {feed && gameFeed && (
        <View>
          {[
            top.length > 0 && <TopStories key="top" stories={top} />,
            forYouState && (forYouState.groups.length > 0 || forYouState.empty) && (
              <ForYou key="for-you" state={forYouState} crowd={gameCrowd} onFilter={setFilter} onPersonalize={onPersonalize} navigate={navigate} />),
            gameFeed.upcoming.length > 0 && (
              <Upcoming key="upcoming" items={gameFeed.upcoming} picks={picksList} choose={myPicks.choose} navigate={navigate} now={clock} />),
            gameFeed.completed.length > 0 && (
              <Completed active={active} key="completed" items={gameFeed.completed} picks={picksList} cards={cards} crowd={gameCrowd} navigate={navigate} onPicks={onPicks} />),
            around.length > 0 && <AroundTheLeagues key="around" items={around} navigate={navigate} />,
          ].filter(Boolean).map((group, i) => <React.Fragment key={group.key}>{i > 0 && <Band />}{group}</React.Fragment>)}
        </View>
      )}

      {feed && (
        <View style={s.edition}>
          <Band />
          <FreeResearchToday cards={feed.freeCards} navigate={navigate} onAll={() => navigate('/props')} />
          <ResearchToday research={feed.research} navigate={navigate} />
          <TodayStories stories={gameFeed ? gameFeed.unmatched.filter(x => x.kind !== 'recap') : feed.previews} games={feed.scoreboard} navigate={navigate} />
          <Discoveries leads={feed.discoveries} games={feed.scoreboard} navigate={navigate} />
          <TrendingResearch items={feed.trending} navigate={navigate} />
        </View>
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

      {/* A finite feed: say so at the end instead of loading more. */}
      <View style={s.caughtUp}>
        <Text style={s.cardTitle}>You're caught up</Text>
        <Text style={s.muted}>{lead && lead.kind === 'next' ? `Next up: ${lead.title}, ${lead.detail.toLowerCase()}.` : 'New stories and results land here as they happen.'}</Text>
      </View>
    </ScrollView>
  );
}

const useStyles = themedSheet({
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 20, gap: 14, paddingBottom: 32 },
  section: { gap: 10, marginTop: 8 },
  edition: { gap: 28, marginTop: 6, marginBottom: 12 },
  game: { padding: 14, backgroundColor: C.panel, borderRadius: 14, gap: 6 },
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
  touch: { minHeight: 44, justifyContent: 'center', alignSelf: 'flex-start' },
  body: { color: C.text, fontSize: 15, fontWeight: '500', flexShrink: 1 },
  link: { color: C.green, fontSize: 14, fontWeight: '600' },
  muted: { color: C.muted, fontSize: 13, lineHeight: 19 },
  faint: { color: C.faint, fontSize: 12 },
  warning: { color: '#fbbf24', fontSize: 13 },
});
