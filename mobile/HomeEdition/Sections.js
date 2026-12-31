import React, { useContext, useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import { Image } from 'expo-image';
import Svg, { Path, Rect } from 'react-native-svg';
import { Theme } from '../ui';
import TeamLogo from '../TeamLogo';
import { teamColor } from '../teamColors.cjs';
import { API_BASE, editorialUri, headshotUri } from '../homeData.cjs';
import { LEAGUE_LABEL, ago, appPath, clockCT, gameStatus, num, providerShort, rateText, windowResult, windowSummary } from '../homeEdition.cjs';
import { LineBars, homeColors } from './ResearchCard';

// The sections under the website's lead (components/HomeEdition/Sections.tsx and
// ResearchSection.tsx), drawn for the app from the same edition. Each returns nothing when its
// piece is empty, as on the website.

const PRO_MONTHLY = '$9.99';
const siteUrl = path => (API_BASE ? API_BASE.replace(/\/api$/, '') + path : null);

function useHome() {
  const c = useContext(Theme);
  return { c, k: homeColors(c) };
}

export function SectionTitle({ title, more, onMore }) {
  const { c, k } = useHome();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', gap: 12, marginBottom: 10 }}>
      <Text accessibilityRole="header" style={{ color: c.fg, fontSize: 22, fontWeight: '900', letterSpacing: -0.5, flexShrink: 1 }}>{title}</Text>
      {more && onMore && (
        <Pressable accessibilityRole="button" onPress={onMore} style={{ minHeight: 32, justifyContent: 'center' }}>
          <Text style={{ color: k.accent, fontSize: 14, fontWeight: '800' }}>{more} →</Text>
        </Pressable>
      )}
    </View>
  );
}

function Card({ children, style, onPress }) {
  const { c, k } = useHome();
  const base = { backgroundColor: k.card, borderColor: c.line, borderWidth: 1, borderRadius: 18, overflow: 'hidden' };
  return onPress
    ? <Pressable accessibilityRole="button" onPress={onPress} style={[base, style]}>{children}</Pressable>
    : <View style={[base, style]}>{children}</View>;
}

function Row({ children, first, onPress }) {
  const { c } = useHome();
  const style = { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, paddingVertical: 12, borderTopWidth: first ? 0 : StyleSheet.hairlineWidth, borderColor: c.line };
  return onPress ? <Pressable accessibilityRole="button" onPress={onPress} style={style}>{children}</Pressable> : <View style={style}>{children}</View>;
}

function Kicker({ parts }) {
  const { c } = useHome();
  return <Text style={{ color: c.muted, fontSize: 11, fontWeight: '800', letterSpacing: 0.8 }}>{parts.filter(Boolean).join(' · ').toUpperCase()}</Text>;
}

function Lock() {
  const { c } = useHome();
  return (
    <Svg width={16} height={16} viewBox="0 0 24 24" fill="none" stroke={c.muted} strokeWidth={2} accessibilityLabel="Pro">
      <Rect x="5" y="11" width="14" height="10" rx="2" /><Path d="M8 11V8a4 4 0 018 0v3" />
    </Svg>
  );
}

// A story's picture: the library image, or the two teams' logos on their colors (never a bare color).
const gameOf = (games, league, id) => games.find(g => g.league === league && String(g.game_id) === String(id));
function storyTeams(story) {
  const parts = String(story.title || '').replace(/:.*$/, '').split(/ vs\. | defeats | at /);
  return parts.length === 2 ? [{ name: parts[0].trim() }, { name: parts[1].trim() }] : null;
}
function Picture({ image, league, game, names }) {
  const { c } = useHome();
  const [broken, setBroken] = useState(false);
  const headshot = headshotUri(image);
  const uri = headshot || (image && editorialUri(image.url));
  if (uri && !broken) {
    const f = image.focal || {};
    return (
      <View style={{ aspectRatio: 16 / 9, backgroundColor: c.line }}>
        <Image source={{ uri }} contentFit={headshot ? 'contain' : 'cover'} cachePolicy="disk" onError={() => setBroken(true)} accessible={false}
          contentPosition={headshot ? 'bottom' : { left: `${f.x ?? 50}%`, top: `${f.y ?? 35}%` }} style={StyleSheet.absoluteFill} />
        {image.disclosure ? <Text style={styles.disclosure}>{image.disclosure}</Text> : null}
      </View>
    );
  }
  const teams = game ? [{ abbrev: game.away.abbrev, name: game.away.name }, { abbrev: game.home.abbrev, name: game.home.name }] : names;
  if (!teams) return null;
  const away = game ? teamColor(league, game.away.abbrev) : null, home = game ? teamColor(league, game.home.abbrev) : null;
  return (
    <View style={{ height: 112, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 22, backgroundColor: game ? undefined : homeColors(c).sunk }}>
      {game && <View style={[StyleSheet.absoluteFill, { flexDirection: 'row' }]}><View style={{ flex: 1, backgroundColor: away }} /><View style={{ flex: 1, backgroundColor: home }} /></View>}
      <TeamLogo league={league} team={teams[0]} size={60} onDark={!!game} />
      <Text style={{ color: game ? 'rgba(255,255,255,0.85)' : c.muted, fontSize: 13, fontWeight: '900' }}>{game && game.state !== 'pre' ? 'VS' : 'AT'}</Text>
      <TeamLogo league={league} team={teams[1]} size={60} onDark={!!game} />
    </View>
  );
}

// Free research today: the free cards as a compact list.
export function FreeResearchToday({ cards, navigate, onAll }) {
  const { c } = useHome();
  if (!cards.length) return null;
  return (
    <View>
      <SectionTitle title="Free research today" more="All props" onMore={onAll} />
      <Card>
        {cards.map((r, i) => {
          const w = windowSummary(r.windows, r.league), path = appPath(r.history);
          return (
            <Row key={`${r.player_id}:${r.market}`} first={i === 0} onPress={path ? () => navigate(path) : null}>
              <TeamLogo league={r.league} team={{ abbrev: r.team }} size={22} />
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text numberOfLines={1} style={{ color: c.fg, fontSize: 15, fontWeight: '800' }}>{r.player}</Text>
                <Text numberOfLines={1} style={{ color: c.muted, fontSize: 12 }}>{r.market_label} · {num(r.line)} · {providerShort(r.provider)}</Text>
              </View>
              {w && (
                <View style={{ alignItems: 'flex-end' }}>
                  <Text style={{ color: c.fg, fontSize: 15, fontWeight: '900', fontVariant: ['tabular-nums'] }}>{rateText(w.pct5)}</Text>
                  <Text style={{ color: c.muted, fontSize: 10, fontVariant: ['tabular-nums'] }}>L5 · L{w.longest} {rateText(w.pctLong)}</Text>
                </View>
              )}
            </Row>
          );
        })}
      </Card>
    </View>
  );
}

// Research today's props: the board's first rows; the line always shows, the windows only on
// free rows (the rest are Legendary Pro). Search lives on the Props tab.
export function ResearchToday({ research, navigate }) {
  const { c, k } = useHome();
  if (!research) return null;
  const cell = (r, n) => {
    if (!r.free || !Array.isArray(r.windows) || !r.windows.length) return <View style={styles.cell}><Lock /></View>;
    const w = r.windows.find(x => x.games === n);
    return <Text style={[styles.cell, { color: c.fg, fontWeight: '800' }]}>{rateText(w && windowResult(w, r.league).pct)}</Text>;
  };
  const pro = siteUrl('/pro');
  return (
    <View>
      <SectionTitle title="Research today's props" more="Search" onMore={() => navigate('/props')} />
      <Card>
        <View style={{ flexDirection: 'row', paddingHorizontal: 14, paddingVertical: 8, borderBottomWidth: 1, borderColor: c.line }}>
          {['PLAYER', 'LINE', 'L5', 'L10', 'L20'].map((h, i) => (
            <Text key={h} style={[i ? styles.cell : { flex: 1 }, { color: c.muted, fontSize: 11, fontWeight: '800' }]}>{h}</Text>
          ))}
        </View>
        {research.rows.map((r, i) => {
          const path = appPath(r.history);
          return (
            <Pressable key={`${r.league}:${r.player_id}:${r.market}`} accessibilityRole="button" disabled={!path} onPress={() => path && navigate(path)}
              style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 14, paddingVertical: 11, borderTopWidth: i ? StyleSheet.hairlineWidth : 0, borderColor: c.line }}>
              <View style={{ flex: 1, minWidth: 0 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                  <Text numberOfLines={1} style={{ color: c.fg, fontSize: 14, fontWeight: '800', flexShrink: 1 }}>{r.player}</Text>
                  {r.free && <Text style={{ color: k.accent, fontSize: 10, fontWeight: '900' }}>FREE</Text>}
                </View>
                <Text numberOfLines={1} style={{ color: c.muted, fontSize: 11 }}><Text style={{ color: c.fg, fontWeight: '600' }}>{r.market_label}</Text> · {LEAGUE_LABEL[r.league] || r.league} · {r.matchup}</Text>
              </View>
              <Text style={[styles.cell, { color: c.fg, fontWeight: '800' }]}>{num(r.line)}</Text>
              {cell(r, 5)}{cell(r, 10)}{cell(r, 20)}
            </Pressable>
          );
        })}
      </Card>
      {research.total > research.rows.length && (
        <Text style={{ color: c.muted, fontSize: 12, marginTop: 8 }}>Showing {research.rows.length} of {research.total} lines. Search to find any player.</Text>
      )}
      <View style={{ marginTop: 14, borderRadius: 18, backgroundColor: k.sunk, padding: 18, gap: 8 }}>
        <Text style={{ color: c.fg, fontSize: 18, fontWeight: '900' }}>Unlock complete player research</Text>
        <Text style={{ color: c.muted, fontSize: 13, lineHeight: 18 }}>Historical performance, sportsbook comparisons, advanced filters and matchup analysis.</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 4 }}>
          <Text style={{ color: c.fg, fontSize: 22, fontWeight: '900' }}>{PRO_MONTHLY}<Text style={{ color: c.muted, fontSize: 13, fontWeight: '600' }}>/month</Text></Text>
          {pro && (
            <Pressable accessibilityRole="link" onPress={() => Linking.openURL(pro)} style={{ minHeight: 44, borderRadius: 12, backgroundColor: k.accent, paddingHorizontal: 14, justifyContent: 'center' }}>
              <Text style={{ color: k.onAccent, fontSize: 14, fontWeight: '800' }}>Explore Legendary Pro →</Text>
            </Pressable>
          )}
        </View>
      </View>
    </View>
  );
}

// Today's stories (previews) and Final scores (recaps): News game stories, first one large.
export function TodayStories({ stories, games, navigate, title = "Today's stories" }) {
  const { c } = useHome();
  if (!stories.length) return null;
  return (
    <View>
      <SectionTitle title={title} more="News" onMore={() => navigate('/news')} />
      <View style={{ gap: 12 }}>
        {stories.slice(0, 4).map((s, i) => {
          const path = appPath(s.link) || `/game/${s.league}/${s.game_id}`;
          const f = s.lead && s.lead.featured;
          return (
            <Card key={s.id} onPress={() => navigate(path)}>
              <Picture image={s.image} league={s.league} game={gameOf(games, s.league, s.game_id)} names={storyTeams(s)} />
              <View style={{ padding: 14, gap: 6 }}>
                <Kicker parts={[LEAGUE_LABEL[s.league] || s.league, s.kind === 'recap' ? 'Recap' : 'Preview', ago(s.story_time)]} />
                <Text style={{ color: c.fg, fontSize: i === 0 ? 22 : 17, fontWeight: '900', lineHeight: i === 0 ? 27 : 21 }}>{s.title}</Text>
                {!!s.excerpt && <Text numberOfLines={3} style={{ color: c.muted, fontSize: 13, lineHeight: 18 }}>{s.excerpt}</Text>}
                <Text style={{ color: c.muted, fontSize: 12, fontWeight: '600' }}>
                  {f && f.player ? `Featured prop · ${f.player} · ${f.market_label || ''} ${f.line !== undefined ? num(f.line) : ''}` : 'Game story'}
                </Text>
              </View>
            </Card>
          );
        })}
      </View>
    </View>
  );
}

// Statistical discoveries: the other games' leads, each with its last-five chart.
export function Discoveries({ leads, games, navigate }) {
  const { c, k } = useHome();
  if (!leads.length) return null;
  return (
    <View>
      <SectionTitle title="Statistical discoveries" />
      <View style={{ gap: 12 }}>
        {leads.map(l => {
          const f = l.featured, w = windowSummary(f.windows, l.league);
          const history = appPath(l.links && l.links.history), share = appPath(l.links && l.links.share);
          return (
            <Card key={`${l.league}:${l.game_id}`}>
              <Picture image={l.images && l.images.story} league={l.league} game={gameOf(games, l.league, l.game_id)} />
              <View style={{ padding: 14, gap: 6 }}>
                <Kicker parts={[LEAGUE_LABEL[l.league] || l.league, l.current ? l.current.phase : l.frozen ? 'Before the game' : `${clockCT(l.start_time)} CT`]} />
                <Pressable disabled={!share} onPress={() => share && navigate(share)}>
                  <Text style={{ color: c.fg, fontSize: 17, fontWeight: '900', lineHeight: 21 }}>{l.headline}</Text>
                </Pressable>
                <LineBars bars={f.chart} line={f.line} height={130} />
                <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1 }}>
                    <TeamLogo league={l.league} team={{ abbrev: f.team }} size={18} />
                    <Text numberOfLines={1} style={{ color: c.muted, fontSize: 12, flexShrink: 1 }}>{f.market_label} · {providerShort(f.provider)}</Text>
                  </View>
                  {w && <Text style={{ color: c.fg, fontSize: 12, fontWeight: '800', fontVariant: ['tabular-nums'] }}>L5 {rateText(w.pct5)} · L{w.longest} {rateText(w.pctLong)}</Text>}
                </View>
                {(history || share) && (
                  <Pressable accessibilityRole="button" onPress={() => navigate(history || share)} style={{ minHeight: 36, justifyContent: 'center' }}>
                    <Text style={{ color: k.accent, fontSize: 14, fontWeight: '800' }}>Explore {String(f.player).split(' ').slice(-1)[0]}'s history →</Text>
                  </Pressable>
                )}
              </View>
            </Card>
          );
        })}
      </View>
    </View>
  );
}

// Trending research: research opened most today. Hidden until people open research.
export function TrendingResearch({ items, navigate }) {
  const { c, k } = useHome();
  if (!items.length) return null;
  return (
    <View>
      <SectionTitle title="Trending research" />
      <Card>
        {items.map((t, i) => {
          const path = appPath(t.history);
          return (
            <Row key={`${t.player_id}:${t.market}`} first={i === 0} onPress={path ? () => navigate(path) : null}>
              {t.team ? <TeamLogo league={t.league} team={{ abbrev: t.team }} size={22} /> : null}
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text numberOfLines={1} style={{ color: c.fg, fontSize: 15, fontWeight: '800' }}>{t.player || `Player ${t.player_id}`}</Text>
                <Text numberOfLines={1} style={{ color: c.muted, fontSize: 12 }}>{t.market_label}{t.line != null ? ` · ${num(t.line)}` : ''} · opened {t.opens} {t.opens === 1 ? 'time' : 'times'} today</Text>
              </View>
              {t.free ? <Text style={{ color: k.accent, fontSize: 10, fontWeight: '900' }}>FREE</Text> : <Lock />}
            </Row>
          );
        })}
      </Card>
    </View>
  );
}

// Today's games: the games that have not finished (finals are in Final scores).
export function TodaysGames({ games, navigate }) {
  const { c } = useHome();
  if (!games.length) return null;
  return (
    <View>
      <SectionTitle title="Today's games" more="Scores" onMore={() => navigate('/scores')} />
      <Card>
        {games.map((g, i) => {
          const st = gameStatus(g);
          return (
            <Row key={`${g.league}:${g.game_id}`} first={i === 0} onPress={() => navigate(`/game/${g.league}/${encodeURIComponent(String(g.game_id))}`)}>
              <Text style={{ width: 44, color: c.muted, fontSize: 10, fontWeight: '900' }}>{LEAGUE_LABEL[g.league] || g.league}</Text>
              <View style={{ flex: 1, minWidth: 0, gap: 4 }}>
                {[g.away, g.home].map(t => (
                  <View key={t.abbrev} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <TeamLogo league={g.league} team={{ abbrev: t.abbrev }} size={18} />
                    <Text numberOfLines={1} style={{ color: c.fg, fontSize: 14, fontWeight: '600', flex: 1 }}>{t.nickname || t.name || t.abbrev}</Text>
                    {g.state !== 'pre' && t.score != null && <Text style={{ color: c.fg, fontSize: 14, fontWeight: '800', fontVariant: ['tabular-nums'] }}>{num(t.score)}</Text>}
                  </View>
                ))}
              </View>
              <Text style={{ width: 76, textAlign: 'right', fontSize: 12, color: st.live ? c.live : c.muted, fontWeight: st.live ? '800' : '400' }}>{st.text}</Text>
            </Row>
          );
        })}
      </Card>
    </View>
  );
}

// Around the leagues: injury, trade and staff items from the news store, last 48 hours.
export function AroundTheLeagues({ items, navigate }) {
  const { c } = useHome();
  if (!items.length) return null;
  const label = { injury: 'Injury', trade: 'Transaction', staff: 'Staff' };
  return (
    <View>
      <SectionTitle title="Around the leagues" more="News" onMore={() => navigate('/news')} />
      <Card>
        {items.map((it, i) => (
          <Row key={it.url} first={i === 0} onPress={() => Linking.openURL(it.url)}>
            <Text style={{ width: 44, color: c.muted, fontSize: 10, fontWeight: '900', alignSelf: 'flex-start', marginTop: 3 }}>{LEAGUE_LABEL[it.league] || it.league}</Text>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={{ color: c.fg, fontSize: 14, fontWeight: '700', lineHeight: 19 }}>{it.headline}</Text>
              <Text style={{ color: c.muted, fontSize: 11, marginTop: 3 }}>{label[it.layer] || it.layer} · {String(it.source || '').replace(/-.*/, '').toUpperCase()} · {ago(it.published)}</Text>
            </View>
          </Row>
        ))}
      </Card>
    </View>
  );
}

const styles = StyleSheet.create({
  cell: { width: 44, textAlign: 'right', fontSize: 13, fontVariant: ['tabular-nums'], alignItems: 'flex-end' },
  disclosure: { position: 'absolute', top: 8, right: 8, color: '#fff', fontSize: 10, fontWeight: '700', backgroundColor: 'rgba(0,0,0,0.55)', paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, overflow: 'hidden' },
});
