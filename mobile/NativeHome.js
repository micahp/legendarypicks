import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { API_BASE, getJson } from './apiClient.cjs';
import { bracketLine, crowdShare, heroFight, pickProgress } from './forYou.cjs';
import { SAMPLE_DISCOVER, SAMPLE_PEOPLE, SAMPLE_SCOPES } from './previewContent.cjs';
import TabIcon from './TabIcon';
import { Bar, SkeletonCard } from './Skeleton';
import { sectionState } from './skeletonSpec.cjs';
import { loadCard, loadCrowd, loadPool, savePick } from './ufcData';

// For You. One live block (the UFC main event pick, with the real crowd split),
// then the people, discovery and fan blocks, which are labeled previews until
// follows, communities and polls have an API.
const C = { bg: '#0f0f11', panel: '#18181b', line: '#27272a', text: '#e5e5e5', muted: '#9ca3af', faint: '#71717a', green: '#22c55e' };
const lastName = name => String(name || '').trim().split(/\s+/).slice(-1)[0] || name;
const kickerDay = (lockAt, now) => {
  if (!Number.isFinite(lockAt)) return '';
  const day = new Date(lockAt), today = new Date(now);
  if (day.toDateString() === today.toDateString()) return 'Tonight';
  return day.toLocaleDateString(undefined, { weekday: 'long' });
};

function Preview({ label = 'Preview' }) {
  return <Text style={s.preview}>{label}</Text>;
}

// Loading previews: same footprint as the card they stand in for, bars only,
// the way the web's QuietCard and skeletons do it. They never show a number.
function HeroSkeleton() {
  return (
    <SkeletonCard label="Loading the main event pick" style={s.panel}>
      <Bar width="45%" height={11} />
      <Bar width="75%" height={24} radius={6} />
      <View style={s.sides}>
        {[0, 1].map(i => (
          <View key={i} style={[s.side, s.sideSkeleton]}>
            <Bar width="70%" height={18} />
            <Bar width="45%" height={13} />
          </View>
        ))}
      </View>
      <View style={s.hairline} />
      <View style={s.linkRow}><Bar width="50%" height={15} /><Bar width="25%" height={13} /></View>
    </SkeletonCard>
  );
}

function LinkRowSkeleton({ label }) {
  return (
    <SkeletonCard label={label} style={s.linkRow}>
      <Bar width="55%" height={15} />
      <Bar width="18%" height={14} />
    </SkeletonCard>
  );
}

function BracketSkeleton() {
  return (
    <SkeletonCard label="Loading the Bracket Challenge" style={s.panel}>
      <Bar width="32%" height={11} />
      <View style={s.linkRow}>
        <View style={s.flexText}>
          <Bar width="80%" height={15} />
          <Bar width="60%" height={12} style={s.barGap} />
        </View>
        <Bar width={44} height={14} />
      </View>
    </SkeletonCard>
  );
}

function CrowdSkeleton() {
  return (
    <SkeletonCard label="Loading what other fans picked" style={s.split}>
      <View style={s.rowBetween}><Bar width="30%" height={13} /><Bar width="30%" height={13} /></View>
      <Bar height={6} radius={3} />
      <Bar width="35%" height={12} />
    </SkeletonCard>
  );
}

export default function NativeHome({ navigate, openSheet = () => {}, refreshToken = 0 }) {
  const [refresh, setRefresh] = useState(0);
  const [card, setCard] = useState(null);
  const [cardError, setCardError] = useState(null);
  const [pool, setPool] = useState({ ready: false, pending: true, failed: false });
  const [bracket, setBracket] = useState({ data: null, status: null, pending: true });
  const [crowd, setCrowd] = useState({ data: null, pending: false, failed: false });
  const [busy, setBusy] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [scope, setScope] = useState('today');
  const [vote, setVote] = useState(null);
  const [showWhy, setShowWhy] = useState(false);
  const [clock, setClock] = useState(Date.now());

  useEffect(() => { const id = setInterval(() => setClock(Date.now()), 30000); return () => clearInterval(id); }, []);

  useEffect(() => {
    const controller = new AbortController();
    setBusy(true); setCardError(null); setSaveError(null);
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
    ]).then(([cardResult]) => {
      if (controller.signal.aborted) return;
      if (cardResult.status === 'rejected') setCardError('The UFC card could not be loaded. Pull to refresh.');
      setBusy(false);
    });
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
  const heroState = sectionState({ hasData: !!card, pending: busy, failed: !!cardError });
  const bracketState = sectionState({ hasData: !!bracketInfo, pending: bracket.pending, failed: false });
  const date = new Date(clock);
  const scopeInfo = SAMPLE_SCOPES.find(item => item.id === scope);

  return (
    <ScrollView style={s.root} contentContainerStyle={s.content}
      refreshControl={<RefreshControl refreshing={busy && !!card} onRefresh={() => setRefresh(x => x + 1)} tintColor={C.green} />}>
      <View style={s.header}>
        <View style={s.mark}><Text style={s.markText}>LP</Text></View>
        <View style={s.headerActions}>
          <Pressable accessibilityRole="button" accessibilityLabel="Explore" onPress={() => openSheet('explore')} style={s.iconButton}>
            <TabIcon name="search" color={C.text} size={22} />
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel="Profile" onPress={() => openSheet('profile')} style={s.iconButton}>
            <TabIcon name="profile" color={C.text} size={22} />
          </Pressable>
        </View>
      </View>
      <Text style={s.date}>{date.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</Text>
      <Text style={s.title}>For You</Text>
      {!API_BASE && <Text style={s.warning}>Invalid API base. Configure a valid HTTPS API URL.</Text>}

      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
        {SAMPLE_SCOPES.map(item => (
          <Pressable key={item.id} accessibilityRole="button" accessibilityState={{ selected: scope === item.id }}
            onPress={() => setScope(item.id)} style={[s.chip, scope === item.id && s.chipOn]}>
            <Text style={[s.chipText, scope === item.id && s.chipTextOn]}>{item.label}</Text>
          </Pressable>
        ))}
      </ScrollView>
      {scopeInfo && !scopeInfo.live && (
        <Text style={s.muted}>{scopeInfo.label} feeds aren't built yet, so this shows the same as Today.</Text>
      )}

      {/* The one live block: pick the main event. */}
      {heroState === 'loading' && <HeroSkeleton />}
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
          <View style={s.hairline} />
          <Pressable accessibilityRole="button" onPress={() => navigate('/leagues/ufc?tab=predict')} style={s.linkRow}>
            <Text style={s.body}>Pick the rest of the card</Text>
            <Text style={s.muted}>{progress.picked} of {progress.total} picked ›</Text>
          </Pressable>
          {pool.pending && !pool.ready && <LinkRowSkeleton label="Checking for a lineup slate" />}
          {pool.ready && (
            <Pressable accessibilityRole="button" onPress={() => navigate('/leagues/ufc?tab=lineup')} style={s.linkRow}>
              <Text style={s.body}>Build a lineup from your picks</Text>
              <Text style={s.link}>Lineup ›</Text>
            </Pressable>
          )}
        </View>
      )}
      {!hero && card && !busy && (
        <View style={s.panel}>
          <Text style={s.kicker}>UFC</Text>
          <Text style={s.body}>No UFC fights are open for picks this week.</Text>
        </View>
      )}
      {cardError && <Text style={s.warning}>{cardError}</Text>}

      {bracketState === 'loading' && <BracketSkeleton />}
      {bracketInfo && (
        <View style={s.panel}>
          <Text style={s.kicker}>MORE TO PLAY</Text>
          <Pressable accessibilityRole="button" onPress={() => navigate('/brackets')} style={s.linkRow}>
            <View style={s.flexText}>
              <Text style={s.body}>College football Bracket Challenge</Text>
              <Text style={bracketInfo.live ? s.muted : s.faint}>{bracketInfo.text}</Text>
            </View>
            <Text style={s.link}>Open ›</Text>
          </Pressable>
        </View>
      )}

      <View style={s.sectionHead}><Text style={s.heading}>Your people</Text><Preview label="Sample" /></View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.people}>
        {SAMPLE_PEOPLE.map(person => (
          <View key={person.id} style={s.person} accessible accessibilityLabel={person.name + ', sample'}>
            <View style={s.avatar}><Text style={s.avatarText}>{person.initials}</Text></View>
            <Text style={s.personName} numberOfLines={1}>{person.name}</Text>
            <Text style={s.faint} numberOfLines={1}>{person.note}</Text>
          </View>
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

      <Pressable accessibilityRole="button" onPress={() => navigate('/leagues/ufc?tab=boards')} style={s.panel}>
        <Text style={s.cardTitle}>Play against people from home</Text>
        <Text style={s.muted}>One lineup, scored on a board for everyone and for each place you choose to represent.</Text>
        <Text style={s.link}>See the boards ›</Text>
      </Pressable>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  content: { padding: 20, gap: 14, paddingBottom: 32 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  mark: { width: 34, height: 34, borderRadius: 10, backgroundColor: C.green, alignItems: 'center', justifyContent: 'center' },
  markText: { color: C.bg, fontWeight: '900', fontSize: 14 },
  headerActions: { flexDirection: 'row', gap: 4 },
  iconButton: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  date: { color: C.muted, fontSize: 14, marginTop: 4 },
  title: { color: C.text, fontSize: 34, fontWeight: '800', marginTop: -8 },
  chips: { gap: 8, paddingRight: 8 },
  chip: { minHeight: 36, paddingHorizontal: 14, borderRadius: 18, borderWidth: 1, borderColor: C.line, justifyContent: 'center' },
  chipOn: { backgroundColor: C.text, borderColor: C.text },
  chipText: { color: C.muted, fontSize: 14, fontWeight: '600' },
  chipTextOn: { color: C.bg },
  panel: { backgroundColor: C.panel, borderRadius: 20, padding: 18, gap: 12 },
  kicker: { color: C.green, fontSize: 11, fontWeight: '700', letterSpacing: 0.8, flexShrink: 1 },
  heroTitle: { color: C.text, fontSize: 24, fontWeight: '800' },
  sides: { flexDirection: 'row', gap: 10 },
  side: { flex: 1, borderRadius: 14, borderWidth: 1, borderColor: C.line, padding: 14, gap: 4 },
  sideSkeleton: { gap: 8 },
  barGap: { marginTop: 4 },
  sideOn: { borderColor: C.green, backgroundColor: '#12301d' },
  sideName: { color: C.text, fontSize: 18, fontWeight: '700' },
  sideNameOn: { color: '#bbf7d0' },
  dim: { opacity: 0.6 },
  split: { gap: 6 },
  bar: { flexDirection: 'row', height: 6, borderRadius: 3, overflow: 'hidden', backgroundColor: C.line },
  barHome: { backgroundColor: C.green },
  barAway: { backgroundColor: '#52525b' },
  hairline: { height: StyleSheet.hairlineWidth, backgroundColor: C.line },
  linkRow: { minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 },
  flexText: { flex: 1, gap: 2 },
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
