import React, { useContext, useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import { HomeReel } from '../NativeWatch';
import { Theme } from '../ui';
import TeamLogo from '../TeamLogo';
import { teamColor } from '../teamColors.cjs';
import { LEAGUE_LABEL, ago, appPath, clockCT, num, providerShort, windowSummary, rateText } from '../homeEdition.cjs';
import { crowdLine, duration, linkable, pickResult, playLine, sourceName } from '../homeFeed.cjs';
import { homeColors } from './ResearchCard';
import { Picture } from './Sections';

// The December 30 Home groups for the app (docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md,
// docs/design/homepage/LP-Home-Mobile.png): Top Stories, For You, Upcoming, Completed Games and
// Around the Leagues. One continuous surface: no panels, item borders or thin rules; a 10 px band
// between groups. Verified reels play inline, other clips keep their publisher links.

const FIRST = 3;
const label = league => LEAGUE_LABEL[league] || ({ ncaaf: 'College football', mls: 'MLS', ufc: 'UFC', atp: 'Tennis', wta: 'Tennis' })[league] || String(league || '').toUpperCase();
const open = url => url && /^https:\/\//.test(url) && Linking.openURL(url).catch(() => {});

function useColors() {
  const c = useContext(Theme);
  return { c, k: homeColors(c) };
}

// The section break: 10 px, edge to edge. Black in dark mode, the recessed neutral in light.
export function Band({ inset = 20 }) {
  const { c } = useColors();
  return <View accessible={false} style={{ height: 10, marginHorizontal: -inset, backgroundColor: c.dark ? '#000000' : c.line }} />;
}

function Heading({ title, right, onRight }) {
  const { c, k } = useColors();
  return (
    <View style={styles.headingRow}>
      <Text accessibilityRole="header" style={[styles.heading, { color: c.fg }]}>{title}</Text>
      {!!right && (onRight
        ? <Pressable accessibilityRole="button" onPress={onRight} style={styles.touch}><Text style={[styles.action, { color: k.accent }]}>{right}</Text></Pressable>
        : <Text style={{ color: c.muted, fontSize: 14, fontWeight: '700' }}>{right}</Text>)}
    </View>
  );
}

function Arrow({ title, onPress, align }) {
  const { k } = useColors();
  if (!onPress) return null;
  return (
    <Pressable accessibilityRole="link" onPress={onPress} style={[styles.touch, align === 'right' && { alignSelf: 'flex-end' }]}>
      <Text style={[styles.action, { color: k.accent }]}>{title}  →</Text>
    </Pressable>
  );
}

const score = v => (v === null || v === undefined || v === '' ? null : num(Number(v)));

// LAC 112   FINAL   106 IND, or EDM 3  • 3rd 2:14  3 SEA, or CHI  AT  ATL.
function ScoreRow({ g, big = false }) {
  const { c } = useColors();
  const show = g.state !== 'pre';
  const size = big ? 30 : 24;
  const middle = g.state === 'pre' ? 'AT' : g.state === 'in' ? (g.status_detail || 'Live') : (/^Final/.test(g.status_detail || '') ? g.status_detail.toUpperCase() : 'FINAL');
  const side = (t, right) => (
    <View style={[styles.side, right && { flexDirection: 'row-reverse' }]}>
      <TeamLogo league={g.league} team={{ abbrev: t.abbrev, name: t.name }} size={big ? 34 : 30} />
      <Text style={{ color: c.fg, fontSize: 17, fontWeight: '800' }}>{t.abbrev}</Text>
      {show && score(t.score) !== null && <Text style={{ color: c.fg, fontSize: size, fontWeight: '900', fontVariant: ['tabular-nums'] }}>{score(t.score)}</Text>}
    </View>
  );
  return (
    <View accessible accessibilityLabel={`${g.away.name || g.away.abbrev} ${show ? score(g.away.score) ?? '' : ''} at ${g.home.name || g.home.abbrev} ${show ? score(g.home.score) ?? '' : ''}, ${middle}`}
      style={styles.scoreRow}>
      {side(g.away, false)}
      <Text numberOfLines={1} style={{ color: g.state === 'in' ? c.live : c.muted, fontSize: 13, fontWeight: '800', flexShrink: 1 }}>
        {g.state === 'in' ? `• ${middle}` : middle}
      </Text>
      {side(g.home, true)}
    </View>
  );
}

// A clip from a publisher: its poster when it has an https one, otherwise the teams' colors,
// with the source and duration. Opens on the publisher's page.
// A clip with the verified score at its play underneath, live and final alike.
function ClipLink(props) {
  const { c } = useColors();
  const line = linkable(props.clip) ? playLine(props.g, props.clip.play_score) : null;
  const body = <ClipBody {...props} />;
  if (!line) return body;
  return <View style={{ gap: 4 }}>{body}<Text style={{ color: c.muted, fontSize: 13 }}>{line}</Text></View>;
}

function ClipBody({ clip, g, height = 200, compact = false }) {
  const { c, k } = useColors();
  const [broken, setBroken] = useState(false);
  const reel = useContext(Reel);
  if (!linkable(clip)) return null;
  const poster = /^https:\/\//.test(clip.poster || '') && !broken ? clip.poster : null;
  const time = duration(clip.duration);
  const what = clip.kind === 'compilation' ? 'Game highlights' : 'Play';
  const tag = `Watch on ${sourceName(clip)} ↗`;
  const picture = (
    <View style={{ height: compact ? 72 : height, width: compact ? 120 : undefined, borderRadius: 12, overflow: 'hidden' }}>
      {poster
        ? <Image source={{ uri: poster }} contentFit="cover" cachePolicy="disk" onError={() => setBroken(true)} accessible={false} style={StyleSheet.absoluteFill} />
        : <View style={[StyleSheet.absoluteFill, { flexDirection: 'row' }]}>
          <View style={{ flex: 1, backgroundColor: teamColor(g.league, g.away.abbrev) }} />
          <View style={{ flex: 1, backgroundColor: teamColor(g.league, g.home.abbrev) }} />
        </View>}
      {!!time && <Text style={styles.duration}>{time}</Text>}
    </View>
  );
  if (reel && clip.playback?.kind === 'youtube' && /^[a-zA-Z0-9_-]{11}$/.test(clip.playback.id)) {
    const id = clip.playback.id;
    const failure = reel.failed[id];
    if (reel.playing === id && failure) {
      return <View style={{ gap: 8 }}>
        <View style={{ height: compact ? 72 : height, borderRadius: 12, backgroundColor: k.sunk, alignItems: 'center', justifyContent: 'center', padding: 16, gap: 10 }}>
          <Text style={{ color: c.muted, fontSize: 14, textAlign: 'center' }}>{failure === 'refused' ? "The publisher doesn't allow this video to play in the app." : 'This clip could not play here.'}</Text>
          <View style={{ flexDirection: 'row', gap: 18 }}>
            {failure === 'failed' && <Pressable accessibilityRole="button" onPress={() => reel.retry(id)}><Text style={{ color: c.fg, fontWeight: '700' }}>Retry</Text></Pressable>}
            <Pressable accessibilityRole="link" onPress={() => open(clip.source_url)}><Text style={{ color: c.fg, fontWeight: '700' }}>{tag}</Text></Pressable>
          </View>
        </View>
        <Pressable onPress={() => reel.play(null)}><Text style={{ color: c.fg }}>Close</Text></Pressable>
      </View>;
    }
    return reel.playing === id ? <View style={{ gap: 8 }}>
      <HomeReel key={id + ':' + (reel.attempt[id] || 0)} videoId={id} title={clip.headline} onFailed={why => reel.fail(id, why)} />
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <Pressable onPress={() => open(clip.source_url)}><Text style={{ color: c.fg }}>{tag}</Text></Pressable>
        <Pressable onPress={() => reel.play(null)}><Text style={{ color: c.fg }}>Close</Text></Pressable>
      </View>
    </View> : <Pressable accessibilityRole="button" onPress={() => reel.play(id)}>
      {picture}<Text style={{ color: c.fg }}>▶ {clip.headline}</Text>
    </Pressable>;
  }
  if (compact) {
    return (
      <Pressable accessibilityRole="link" accessibilityLabel={`${clip.headline}, ${what.toLowerCase()} on ${sourceName(clip)}`} onPress={() => open(clip.source_url)} style={styles.clipRow}>
        {picture}
        <View style={{ flex: 1, minWidth: 0, gap: 4 }}>
          <Text numberOfLines={2} style={{ color: c.fg, fontSize: 16, fontWeight: '800', lineHeight: 21 }}>{clip.headline}</Text>
          <Text style={{ color: c.muted, fontSize: 13 }}>{[what, tag].filter(Boolean).join(' · ')}</Text>
        </View>
      </Pressable>
    );
  }
  return (
    <Pressable accessibilityRole="link" accessibilityLabel={`${clip.headline}, ${what.toLowerCase()} on ${sourceName(clip)}`} onPress={() => open(clip.source_url)} style={{ gap: 8 }}>
      {picture}
      <Text style={{ color: c.muted, fontSize: 13, fontWeight: '700' }}>{what} · {tag}</Text>
    </Pressable>
  );
}

// ------------------------------------------------------------------------------ Top Stories

export function TopStories({ stories }) {
  const { c } = useColors();
  if (!stories.length) return null;
  return (
    <View style={styles.group}>
      <Heading title="Top Stories" />
      {stories.map(s => (
        <Pressable key={s.id} accessibilityRole="link" onPress={() => open(s.url)} style={styles.storyRow}>
          {!!s.image_url && <StoryImage uri={s.image_url} />}
          <View style={{ flex: 1, minWidth: 0, gap: 6 }}>
            <Text numberOfLines={3} style={{ color: c.fg, fontSize: 17, fontWeight: '800', lineHeight: 22 }}>{s.headline}</Text>
            <Text style={{ color: c.muted, fontSize: 13 }}>{[label(s.league), s.source, ago(s.published)].filter(Boolean).join('  ·  ')}</Text>
          </View>
        </Pressable>
      ))}
    </View>
  );
}

function StoryImage({ uri, width = 120, height = 84 }) {
  const { c } = useColors();
  const [broken, setBroken] = useState(false);
  if (broken) return null;
  return <Image source={{ uri }} contentFit="cover" cachePolicy="disk" onError={() => setBroken(true)} accessible={false}
    style={{ width, height, borderRadius: 10, backgroundColor: c.line }} />;
}

// ------------------------------------------------------------------------------ For You

function Pill({ title, on, onPress }) {
  const { c, k } = useColors();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={onPress}
      style={{ borderRadius: 999, paddingHorizontal: 14, paddingVertical: 9, backgroundColor: on ? c.fg : k.sunk }}>
      <Text style={{ color: on ? c.bg : c.fg, fontSize: 14, fontWeight: '800' }}>{title}</Text>
    </Pressable>
  );
}

export function ForYou({ state, crowd, onFilter, onPersonalize, navigate }) {
  const { c } = useColors();
  if (!state || (!state.groups.length && !state.empty)) return null;
  return (
    <View style={styles.group}>
      <Heading title="For You" right={onPersonalize ? 'Personalize' : null} onRight={onPersonalize} />
      {state.filters.length > 1 && (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
          {state.filters.map(f => <Pill key={f} title={f === 'All' ? 'All' : state.labels[f] || label(f)} on={state.filter === f} onPress={() => onFilter(f)} />)}
        </ScrollView>
      )}
      {state.empty && <Text style={{ color: c.muted, fontSize: 15 }}>Nothing here right now. Try All.</Text>}
      {state.groups.flat().map(item => item.kind === 'earned'
        ? <Earned key={item.key} item={item} navigate={navigate} />
        : <LiveMoment key={item.key} item={item} counts={crowd[`${item.game.league}:${item.game.game_id}`]} navigate={navigate} />)}
    </View>
  );
}

function Earned({ item, navigate }) {
  const { c, k } = useColors();
  const card = item.card;
  return (
    <View style={{ gap: 6 }}>
      <Text style={[styles.kicker, { color: k.kicker }]}>{['You earned a card', card.ribbon].filter(Boolean).join(' · ').toUpperCase()}</Text>
      <Text style={{ color: c.fg, fontSize: 22, fontWeight: '900', lineHeight: 27 }}>
        {card.subject === 'team' ? `You called the ${card.teamName || card.team || card.name} win` : `You called it on ${card.name}`}
      </Text>
      {!!card.statLine && <Text style={{ color: c.muted, fontSize: 15 }}>{card.statLine}</Text>}
      {!!card.rarity?.text && <Text style={{ color: c.muted, fontSize: 15 }}>{card.rarity.text}</Text>}
      <Arrow title="See your collection" onPress={() => navigate('/collection')} />
    </View>
  );
}

function LiveMoment({ item, counts, navigate }) {
  const { c } = useColors();
  const g = item.game;
  const path = appPath(g.link);
  const picks = counts && Number.isFinite(counts.total) && counts.total > 0 ? `${counts.total.toLocaleString('en-US')} ${counts.total === 1 ? 'pick' : 'picks'}` : null;
  return (
    <View style={{ gap: 10 }}>
      <ScoreRow g={g} />
      {item.clip && <ClipLink clip={item.clip} g={g} />}
      {item.clip && <Text style={{ color: c.fg, fontSize: 20, fontWeight: '900', lineHeight: 25 }}>{item.clip.headline}</Text>}
      {item.pick && <Text style={{ color: c.muted, fontSize: 16 }}>Your pick · {item.pick.name} to win{item.pick.standing ? ` · ${item.pick.standing}` : ''}</Text>}
      {!!item.why && <Text style={{ color: c.muted, fontSize: 15 }}>{item.why}</Text>}
      <View style={styles.linksRow}>
        <Arrow title="Game community" onPress={path ? () => navigate(path) : null} />
        {!!picks && <Text style={{ color: c.muted, fontSize: 14, fontWeight: '700' }}>{picks}</Text>}
      </View>
    </View>
  );
}

// ------------------------------------------------------------------------------ Upcoming

const PICK_LEAGUES = ['nfl', 'nba', 'ncaaf', 'nhl', 'mlb', 'mls', 'wc', 'lcup'];

export function Upcoming({ items, picks, choose, navigate, now = Date.now() }) {
  const [more, setMore] = useState(false);
  if (!items.length) return null;
  const shown = more ? items : items.slice(0, FIRST);
  return (
    <View style={styles.group}>
      <Heading title="Upcoming" right={items[0].game.start_time ? `${clockCT(items[0].game.start_time)} CT` : null} />
      <View style={{ gap: 28 }}>
        {shown.map((item, i) => <UpcomingGame key={item.key} item={item} first={i === 0} picks={picks} choose={choose} navigate={navigate} now={now} />)}
      </View>
      <MoreToggle count={items.length} more={more} setMore={setMore} />
    </View>
  );
}

function MoreToggle({ count, more, setMore, first = FIRST }) {
  const { k } = useColors();
  if (count <= first) return null;
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: more }} onPress={() => setMore(!more)} style={styles.touch}>
      <Text style={[styles.action, { color: k.accent }]}>{more ? 'Show fewer' : `Show ${count - first} more`}</Text>
    </Pressable>
  );
}

function UpcomingGame({ item, first, picks, choose, navigate, now }) {
  const { c, k } = useColors();
  const g = item.game, l = item.lead, f = l?.featured;
  const headline = l?.headline || item.preview?.title || null;
  const body = l?.body || item.preview?.excerpt || '';
  const path = appPath(g.link);
  const w = f ? windowSummary(item.card?.windows?.length ? item.card.windows : f.windows, g.league) : null;
  const start = Date.parse(g.start_time || '');
  const pick = picks.find(p => p.key === `${g.league}:${g.game_id}`);
  const canPick = choose && PICK_LEAGUES.includes(g.league) && Number.isFinite(start) && start > now && !g.stale;
  const [saving, setSaving] = useState(null);
  const [notice, setNotice] = useState('');
  const teams = [g.away.name || g.away.abbrev, g.home.name || g.home.abbrev];
  const chosen = pick ? (pick.side === 'A' ? pick.teamA : pick.side === 'B' ? pick.teamB : null) : null;
  const save = async team => {
    if (saving) return;
    setSaving(team); setNotice('');
    try {
      await choose({ league: g.league, game_id: g.game_id, teams, time: start }, team);
      setNotice(`Saved: ${team}. You can change it until the game starts.`);
    } catch (e) {
      setNotice(e.message || 'Your pick was not saved. Try again.');
    } finally {
      setSaving(null);
    }
  };
  return (
    <View style={{ gap: 10 }}>
      {!first && <Text style={{ color: c.muted, fontSize: 13, fontWeight: '800' }}>{label(g.league)} · {clockCT(g.start_time)} CT</Text>}
      <ScoreRow g={g} />
      {!!headline && <Text style={{ color: c.fg, fontSize: 20, fontWeight: '900', lineHeight: 25 }}>{headline}</Text>}
      {!!body && <Text numberOfLines={3} style={{ color: c.muted, fontSize: 16, lineHeight: 22 }}>{body}</Text>}
      {f && (
        <Text style={{ color: c.muted, fontSize: 14 }}>
          <Text style={{ color: c.fg, fontWeight: '800' }}>{f.player} · {f.market_label} {num(f.line)}</Text>
          {` · ${providerShort(f.provider)}`}{w ? ` · L5 ${rateText(w.pct5)} · L${w.longest} ${rateText(w.pctLong)}` : ''}
        </Text>
      )}
      {canPick && (
        <View style={{ gap: 8 }}>
          <Text style={{ color: c.fg, fontSize: 15, fontWeight: '800' }}>Who wins?</Text>
          <View style={{ flexDirection: 'row', gap: 8, flexWrap: 'wrap' }}>
            {teams.map(team => (
              <Pill key={team} title={saving === team ? 'Saving…' : team} on={chosen === team} onPress={() => save(team)} />
            ))}
          </View>
          {!!notice && <Text style={{ color: /saved:/i.test(notice) ? c.muted : c.live, fontSize: 13 }}>{notice}</Text>}
        </View>
      )}
      <View style={styles.linksRow}>
        <Arrow title={l || item.preview ? 'Read game preview' : 'Game'} onPress={path ? () => navigate(path) : null} />
        {f && <Arrow title="View props" onPress={() => navigate('/props')} align="right" />}
      </View>
      {!!f?.player_id && (
        <Pressable accessibilityRole="link" onPress={() => { const p = appPath(l.links?.history); if (p) navigate(p); }} style={styles.touch}>
          <Text style={[styles.action, { color: k.accent }]}>Prop history  →</Text>
        </Pressable>
      )}
    </View>
  );
}

// ------------------------------------------------------------------------------ Completed Games

const Reel = React.createContext(null);
export function Completed({ items, picks, cards, crowd, navigate, onPicks, active = true }) {
  const [playing, play] = useState(null);
  const [failed, setFailed] = useState({});
  const [attempt, setAttempt] = useState({});
  React.useEffect(() => { if (!active) play(null); }, [active]);
  const fail = (id, why) => setFailed(f => ({ ...f, [id]: why }));
  const retry = id => { setFailed(f => ({ ...f, [id]: null })); setAttempt(a => ({ ...a, [id]: (a[id] || 0) + 1 })); };
  const [more, setMore] = useState(false);
  if (!items.length) return null;
  const shown = more ? items : items.slice(0, FIRST);
  return (
    <View style={styles.group}>
      <Heading title="Completed Games" />
      <View style={{ gap: 32 }}>
        <Reel.Provider value={{ playing: active ? playing : null, play, failed, attempt, fail, retry }}>
        {shown.map(item => <CompletedGame key={item.key} item={item} picks={picks} cards={cards} counts={crowd[item.key]} navigate={navigate} onPicks={onPicks} />)}
        </Reel.Provider>
      </View>
      <MoreToggle count={items.length} more={more} setMore={setMore} />
    </View>
  );
}

function CompletedGame({ item, picks, cards, counts, navigate, onPicks }) {
  const { c, k } = useColors();
  const g = item.game;
  const path = appPath(g.link);
  const playable = item.clips.filter(linkable);
  const lead = playable[0] || null;
  const others = playable.slice(1, 4);
  const headline = item.recap?.title || item.lead?.current?.headline || null;
  const pick = picks.find(p => p.key === item.key);
  const result = pickResult(pick);
  const card = cards.find(x => x && x.league === g.league && String(x.gameId) === String(g.game_id) && x.status !== 'void');
  const prop = item.lead?.featured;
  const resolution = item.lead?.current?.resolution;
  return (
    <View style={{ gap: 10 }}>
      <ScoreRow g={g} big />
      {lead ? <ClipLink clip={lead} g={g} />
        : item.recap?.image ? <View style={{ borderRadius: 12, overflow: 'hidden' }}><Picture image={item.recap.image} league={g.league} game={g} /></View> : null}
      {!!headline && <Text style={{ color: c.fg, fontSize: 22, fontWeight: '900', lineHeight: 27 }}>{headline}</Text>}
      {!!item.recap?.excerpt && <Text numberOfLines={3} style={{ color: c.muted, fontSize: 16, lineHeight: 22 }}>{item.recap.excerpt}</Text>}
      <Text style={{ color: c.muted, fontSize: 13 }}>{[label(g.league), item.recap ? 'Recap' : null, item.recap?.story_time ? ago(item.recap.story_time) : null].filter(Boolean).join('  ·  ')}</Text>
      {others.map(clip => <ClipLink key={`${clip.provider}:${clip.clip_id}`} clip={clip} g={g} compact />)}
      <View style={styles.linksRow}>
        <Arrow title="Box score" onPress={path ? () => navigate(path) : null} />
        <Arrow title="Game community" onPress={path ? () => navigate(path) : null} align="right" />
      </View>
      {prop && (
        <Text style={{ color: c.muted, fontSize: 14 }}>
          Pregame prop · <Text style={{ color: c.fg, fontWeight: '800' }}>{resolution?.text || `${prop.player} · ${prop.market_label} ${num(prop.line)}`}</Text>{resolution ? '' : ' · Result pending'}
        </Text>
      )}
      {pick && (
        <View style={{ gap: 6 }}>
          <Text style={[styles.kicker, { color: result === 'Lost' ? c.muted : k.kicker }]}>{['Your pick', result || 'Waiting for the grade'].join('  ·  ').toUpperCase()}</Text>
          <Text style={{ color: c.fg, fontSize: 20, fontWeight: '900' }}>{pick.side === 'A' ? pick.teamA : pick.side === 'B' ? pick.teamB : 'Draw'} to win</Text>
          {!!crowdLine(pick, counts, g) && <Text style={{ color: c.muted, fontSize: 15 }}>{crowdLine(pick, counts, g)}</Text>}
          <Arrow title="View your picks" onPress={onPicks ? () => onPicks(g.league) : null} />
        </View>
      )}
      {card && (
        <Pressable accessibilityRole="link" onPress={() => navigate('/collection')} style={styles.touch}>
          <Text style={[styles.action, { color: k.accent }]}>You earned a card{card.ribbon ? ` · ${card.ribbon}` : ''}  →</Text>
        </Pressable>
      )}
    </View>
  );
}

// ------------------------------------------------------------------------------ Around the Leagues

export function AroundTheLeagues({ items, navigate }) {
  const { c } = useColors();
  const [more, setMore] = useState(false);
  if (!items.length) return null;
  const shown = more ? items : items.slice(0, 4);
  return (
    <View style={styles.group}>
      <Heading title="Around the Leagues" right="News" onRight={() => navigate('/news')} />
      {shown.map(it => (
        <Pressable key={it.key} accessibilityRole="link" onPress={() => open(it.url)} style={styles.storyRow}>
          {!!it.image && <StoryImage uri={it.image} />}
          <View style={{ flex: 1, minWidth: 0, gap: 6 }}>
            <Text numberOfLines={3} style={{ color: c.fg, fontSize: 17, fontWeight: '800', lineHeight: 22 }}>{it.headline}</Text>
            <Text style={{ color: c.muted, fontSize: 13 }}>{[label(it.league), String(it.source || '').replace(/^espn-.*$/, 'ESPN'), ago(it.published)].filter(Boolean).join('  ·  ')}</Text>
          </View>
        </Pressable>
      ))}
      <MoreToggle count={items.length} more={more} setMore={setMore} first={4} />
    </View>
  );
}

const styles = StyleSheet.create({
  group: { gap: 16, paddingVertical: 16 },
  headingRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 12 },
  heading: { fontSize: 30, fontWeight: '900', letterSpacing: -0.9, flexShrink: 1 },
  action: { fontSize: 15, fontWeight: '800' },
  kicker: { fontSize: 13, fontWeight: '900', letterSpacing: 1 },
  touch: { minHeight: 36, justifyContent: 'center' },
  linksRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' },
  scoreRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  side: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  storyRow: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  clipRow: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  duration: { position: 'absolute', right: 8, bottom: 8, color: '#fff', fontSize: 12, fontWeight: '800', backgroundColor: 'rgba(0,0,0,0.65)', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, overflow: 'hidden' },
});
