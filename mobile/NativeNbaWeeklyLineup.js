import React, { useContext, useEffect, useState } from 'react';
import { Pressable, View, ScrollView } from 'react-native';
import Storage from 'expo-sqlite/kv-store';
import Svg, { Line, Polyline, Circle } from 'react-native-svg';
import { Theme, T, Button, Item, Search, Segments, horizontal, wrap, content } from './ui';
import {
  ROUTE, SLOTS, WEIGHTS, route, previewEnabled,
  initialState, serialize, complete, addPlayer, removePlayer, filterPlayers,
} from './nbaWeeklyPreview.cjs';
import { getJson, requestJson } from './apiClient.cjs';
import { getDeviceId } from './deviceId';
import {
  CURRENT_PATH, ENTRY_PATH, livePath, leaderboardPath, playerPath, toServerPicks, normalizeEntry, normalizeCurrent,
  normalizeLive, normalizeLeaderboard, normalizeBreakdown, pointsLabel, reasonLabel, statLine, contestStateLabel,
} from './nbaWeeklyContest.cjs';
import { POOL_PATH, LINEUP_KEY, normalizePool, lockLabel, rosterLabel, sortOutLast, isOut, injuryTag, injuryDetail } from './nbaWeeklyPool.cjs';

export const NBA_PREVIEW_ENABLED = previewEnabled(typeof __DEV__ !== 'undefined' && __DEV__, process.env.EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW);
export { ROUTE as NBA_PREVIEW_ROUTE };

// The lineup screens use the real weekly pool from the LP API. A submitted lineup is a server entry
// keyed to this device (X-Device-Id), so no sign-in is needed. The draft being built stays on this
// device until it is submitted. Live scoring, the player breakdown and the leaderboard come from the
// server's stored game stats.
export function useNbaWeeklyPreview(enabled) {
  const [poolState,setPoolState] = useState({status:enabled?'loading':'off',pool:null,error:null});
  const [attempt,setAttempt] = useState(0);
  const [device,setDevice] = useState(null);
  const [contests,setContests] = useState({status:enabled?'loading':'off',data:null,error:null});
  const [contestAttempt,setContestAttempt] = useState(0);
  useEffect(()=>{ if(enabled)getDeviceId().then(setDevice).catch(()=>setContests({status:'error',data:null,error:'Could not read this device id.'})); },[enabled]);
  useEffect(()=>{
    if(!enabled)return undefined;
    const controller=new AbortController();
    setPoolState(old=>({...old,status:'loading',error:null}));
    getJson(POOL_PATH,{signal:controller.signal,maxAgeMs:300000})
      .then(value=>setPoolState({status:'ready',pool:normalizePool(value),error:null}))
      .catch(error=>{if(!controller.signal.aborted)setPoolState({status:'error',pool:null,error:error?.status===404?'Lineups open when the week\'s NBA games are published.':'Could not load this week\'s NBA players. Check the connection and try again.'});});
    return ()=>controller.abort();
  },[enabled,attempt]);
  useEffect(()=>{
    if(!enabled||!device)return undefined;
    const controller=new AbortController();
    requestJson(CURRENT_PATH,{headers:{'X-Device-Id':device},signal:controller.signal})
      .then(value=>setContests({status:'ready',data:normalizeCurrent(value),error:null}))
      .catch(()=>{if(!controller.signal.aborted)setContests(old=>({...old,status:'error',error:'Could not load your saved lineup.'}));});
    return ()=>controller.abort();
  },[enabled,device,contestAttempt]);
  const pool=poolState.pool;
  function load() {
    if (!enabled || !pool) return { state:{draft:{},submitted:null}, error:null };
    try { return { state:initialState(JSON.parse(Storage.getItemSync(LINEUP_KEY)||'null'),pool), error:null }; }
    catch { return { state:initialState(null,pool), error:'Could not read your draft from this device.' }; }
  }
  const [record,setRecord] = useState(load);
  useEffect(()=>{setRecord(load());},[pool]);
  const entry=contests.data?.open?.entry||null;
  const submitted=entry&&pool&&complete(entry.picks,pool)?entry.picks:null;
  function save(next) {
    if(!enabled||!pool)return false;
    try { Storage.setItemSync(LINEUP_KEY,JSON.stringify(serialize({draft:next.draft,submitted:null},pool))); }
    catch { setRecord(old=>({...old,error:'Could not save your draft on this device. Try again.'}));return false; }
    setRecord({state:{...next,submitted},error:null});return true;
  }
  async function submit(picks) {
    if(!device)return {ok:false,error:'This device has no id yet. Try again.'};
    try {
      const saved=normalizeEntry(await requestJson(ENTRY_PATH,{method:'PUT',headers:{'X-Device-Id':device},body:{picks:toServerPicks(picks)}}));
      setContests(old=>old.data?{...old,data:{...old.data,open:{...old.data.open,entry:saved}}}:old);
      setContestAttempt(n=>n+1);
      return {ok:true,entry:saved};
    } catch (error) {
      return {ok:false,error:error?.status===423?'This week\'s lineups are locked.':error?.message||'Could not submit your lineup. Try again.'};
    }
  }
  return {...record,state:{...record.state,submitted},entry,device,contests:contests.data,contestStatus:contests.status,
    contestError:contests.error,reloadContests:()=>setContestAttempt(n=>n+1),pool,poolStatus:poolState.status,
    poolError:poolState.error,retryPool:()=>setAttempt(n=>n+1),save,submit,retry:()=>setRecord(load())};
}

// One per-device read (no cache: scores and entries change). Reload re-asks the server.
function useRemote(path,device,normalize) {
  const [state,setState]=useState({status:'loading',data:null,error:null,code:null});
  const [n,setN]=useState(0);
  useEffect(()=>{
    if(!path||!device)return undefined;
    const controller=new AbortController();
    setState(old=>({...old,status:'loading'}));
    requestJson(path,{headers:{'X-Device-Id':device},signal:controller.signal})
      .then(value=>setState({status:'ready',data:normalize(value),error:null,code:null}))
      .catch(error=>{if(!controller.signal.aborted)setState({status:'error',data:null,error:error?.message||'Could not load.',code:error?.status||null});});
    return ()=>controller.abort();
  },[path,device,n]);
  return {...state,reload:()=>setN(x=>x+1)};
}

const numeric = {fontVariant:['tabular-nums']};
const title = {fontSize:32};
function Panel({children,style}) {
  const c=useContext(Theme);
  return <View style={[{backgroundColor:c.surface,borderRadius:16,padding:14,gap:8},style]}>{children}</View>;
}
function Top({heading,subtitle}) {
  const c=useContext(Theme);
  return <View style={{gap:5}}><T bold size={32} style={title}>{heading}</T>{!!subtitle&&<T size={14} color={c.muted}>{subtitle}</T>}</View>;
}
function RealNotice({record}) {
  const c=useContext(Theme),pool=record.pool;
  return <View style={{gap:7}}><T size={13} bold color={c.muted}>REAL NBA PLAYERS · REAL SCORING</T>
    <T size={13} color={c.muted}>{rosterLabel(pool?.roster)}. {pool?.injuryReport?'Injury status from the NBA official injury report.':'Injury status not available.'} Submitted lineups are saved to Legendary Picks for this device and lock at the first tip-off.</T>
    {record.error&&<><T color={c.live} accessibilityRole="alert">{record.error}</T><Button label="Retry device storage" plain onPress={record.retry}/></>}
  </View>;
}
function Loading({state,label,retry}) {
  const c=useContext(Theme);
  if(state.status==='error')return <><T color={c.live} accessibilityRole="alert">{state.code===404?state.error:`${label} ${state.error}`}</T><Button primary label="Try again" onPress={retry}/></>;
  return <T color={c.muted}>Loading {label.toLowerCase()}…</T>;
}
function InjuryTag({player}) {
  const c=useContext(Theme),tag=injuryTag(player);
  if(!tag)return null;
  const out=tag==='OUT';
  return <View accessibilityLabel={`Injury status: ${player.injury.status}`} style={{borderRadius:6,paddingHorizontal:6,paddingVertical:2,backgroundColor:out?c.live:c.tint}}><T size={11} bold color={out?c.bg:c.action}>{tag}</T></View>;
}
function weekSubtitle(record,lead){return `${lead?lead+' · ':''}NBA · Week ${record.pool?.week.label||''}`;}
function PoolGate({record,heading}) {
  const c=useContext(Theme);
  if(record.poolStatus==='ready'&&record.pool)return null;
  return <><Top heading={heading} subtitle="NBA · This week"/>
    {record.poolStatus==='error'
      ?<><T color={c.live} accessibilityRole="alert">{record.poolError}</T><Button primary label="Try again" onPress={record.retryPool}/></>
      :<T color={c.muted}>Loading this week's NBA players…</T>}</>;
}
function Avatar({player,size=39}) {
  const c=useContext(Theme);const initials=player?.name?.split(' ').slice(0,2).map(n=>n[0]).join('')||'+';
  return <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{width:size,height:size,borderRadius:size/2,backgroundColor:c.tint,alignItems:'center',justifyContent:'center'}}><T color={c.action} bold size={size<36?11:14}>{initials}</T></View>;
}
function RosterStrip({pool,picks,active,onChoose}) {
  const c=useContext(Theme);
  return <View style={{flexDirection:'row',gap:6}}>{SLOTS.map(s=>{
    const p=pool.byId.get(picks[s.id]);const selected=active===s.id;
    return <Pressable key={s.id} accessibilityRole="button" accessibilityState={{selected,disabled:!onChoose}} disabled={!onChoose} accessibilityLabel={`${s.id}: ${p?.name||'empty'}`} onPress={()=>onChoose?.(s)} style={{flex:1,minHeight:77,alignItems:'center',justifyContent:'center',gap:4,borderRadius:12,backgroundColor:selected?c.tint:c.surface,borderWidth:selected?1:0,borderColor:c.action,paddingVertical:6}}>
      <T size={12} bold color={selected?c.action:c.muted}>{s.id}</T><Avatar player={p} size={34}/><T size={10} numberOfLines={1} color={isOut(p)?c.live:c.muted} bold={isOut(p)}>{p?(isOut(p)?'OUT':p.name.split(' ').at(-1)):'Empty'}</T>
    </Pressable>;
  })}</View>;
}
function RosterRows({pool,picks}) {
  const c=useContext(Theme);
  return <Panel><T bold size={18}>Starting five</T>{SLOTS.map(s=>{
    const p=pool.byId.get(picks[s.id]);return <Item key={s.id} leading={<Avatar player={p}/>} title={p?.name||`${s.id} · Open slot`} subtitle={p?`${s.id} · ${p.eligible_positions.join('/')} · ${p.team}${injuryTag(p)?` · ${injuryDetail(p)}`:''}`:'No player selected'} trailing={injuryTag(p)?<InjuryTag player={p}/>:<T style={numeric} bold>{p?`${p.games.length} G`:'—'}</T>}/>;
  })}<T color={c.muted} size={12}>Games this week. No LP projection yet.</T></Panel>;
}
function Hub({record,open}) {
  const c=useContext(Theme),{draft,submitted}=record.state,pool=record.pool,live=record.contests?.live;
  const count=Object.keys(draft).length,entry=record.entry;
  const livePanel=live&&<Panel style={{gap:10}}><T size={18} bold>{live.final?'Final results':'Live week'} · {live.label}</T>
    <T color={c.muted} size={14}>{!live.entry?'You have no lineup in this week.':live.final?`${live.entry.name}'s week is final.`:`${live.entry.name} is locked in. Scores update from finished and live games.`}</T>
    {live.entry&&<Button primary label={live.final?'View final results':'View live lineup'} onPress={()=>open(route('live',{contest:live.contestId}))}/>}
    <Button plain label="Leaderboard" onPress={()=>open(route('leaderboard',{contest:live.contestId}))}/></Panel>;
  if(!pool&&live)return <><Top heading="Weekly lineup" subtitle={`NBA · ${live.final?'Final week':'Live week'} ${live.label}`}/>{livePanel}
    <Panel><T bold size={18}>Next week</T><T size={14} color={c.muted}>{record.poolStatus==='error'?record.poolError:'Loading next week\'s NBA players…'}</T>{record.poolStatus==='error'&&<Button plain label="Try again" onPress={record.retryPool}/>}</Panel></>;
  if(!pool)return <><PoolGate record={record} heading="Weekly lineup"/>{livePanel}</>;
  const locked=pool.week.locked||entry?.locked;
  return <>
    <Top heading="Weekly lineup" subtitle={weekSubtitle(record)}/><RealNotice record={record}/>
    {livePanel}
    <Panel style={{gap:12}}><T bold size={18}>Your lineup</T><T size={14} color={c.muted}>{submitted?`Submitted as ${entry.name}`:`${count} of 5 selected`} · {locked?'Locked':`Lock ${lockLabel(pool.week.locksAt)}`}</T>
      <RosterStrip pool={pool} picks={submitted||draft}/>
      {!locked&&<Button primary label={submitted?'View your lineup':count?'Continue lineup':'Create lineup'} onPress={()=>open(route(submitted?'roster':'create'))}/>}
      {submitted&&<Button plain label={locked?'View live lineup':'Edit lineup'} onPress={()=>open(locked?route('live',{contest:entry.contestId}):route('create'))}/>}
      {submitted&&!locked&&<Button plain label="Leaderboard" onPress={()=>open(route('leaderboard',{contest:entry.contestId}))}/>}
    </Panel>
    <Item title="Scoring and lineup rules" subtitle="How individual games contribute to the weekly total" onPress={()=>open(route('rules'))}/>
  </>;
}
function Create({record,open}) {
  const c=useContext(Theme),{draft}=record.state,pool=record.pool;
  const [query,setQuery]=useState(''),[position,setPosition]=useState('All'),[slot,setSlot]=useState(null),[notice,setNotice]=useState('');
  if(!pool)return <ScrollView contentContainerStyle={content}><PoolGate record={record} heading="Create lineup"/></ScrollView>;
  const selected=Object.keys(draft).length;
  const rows=sortOutLast(filterPlayers(query,position,pool).sort((a,b)=>b.games.length-a.games.length||a.name.localeCompare(b.name)));
  const selectSlot=s=>{setSlot(s.id);setPosition(s.position);setNotice('');};
  function choose(p){
    const result=addPlayer(draft,p.id,slot,pool);
    if(result.error){setNotice(result.error);return;}
    if(record.save({...record.state,draft:result.picks})){setNotice('');setSlot(null);setPosition('All');}
  }
  function remove(s){if(record.save({...record.state,draft:removePlayer(draft,s,pool)}))setNotice('');}
  return <View style={{flex:1}}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[content,{paddingBottom:18}]}>
    <Top heading="Create lineup" subtitle={weekSubtitle(record,`${selected} of 5 selected`)}/><RealNotice record={record}/>
    <RosterStrip pool={pool} picks={draft} active={slot} onChoose={selectSlot}/>
    {slot&&<View style={[horizontal,{justifyContent:'space-between'}]}><T color={c.muted} size={14}>{draft[slot]?`Replace ${pool.byId.get(draft[slot]).name}`:`Choose ${slot}`}</T>{draft[slot]&&<Button plain label="Remove" onPress={()=>remove(slot)}/>}</View>}
    <Search placeholder="Search players or teams" value={query} onChangeText={setQuery}/>
    <Segments options={['All','G','F','C']} value={position} choose={v=>{setPosition(v);setSlot(null);setNotice('');}}/>
    {!!notice&&<T size={14} color={c.live} accessibilityRole="alert">{notice}</T>}
    <Panel style={{gap:0}}>
      <View style={[horizontal,{paddingBottom:8}]}><T bold size={13} color={c.muted} style={{flex:1}}>Player</T><T size={12} color={c.muted}>Games</T></View>
      {rows.length?rows.map(p=>{
        const picked=SLOTS.find(s=>draft[s.id]===p.id);
        const eligible=!!picked||!addPlayer(draft,p.id,slot,pool).error;
        return <View key={p.id} style={[horizontal,{borderTopWidth:1,borderColor:c.line,paddingVertical:12,gap:8}]}>
          <View style={{opacity:isOut(p)?.55:1}}><Avatar player={p} size={34}/></View><View style={{flex:1,minWidth:0,gap:3}}><View style={[horizontal,{gap:6}]}><T bold size={14} color={isOut(p)?c.muted:c.fg} style={{flexShrink:1}}>{p.name}</T>{injuryTag(p)&&<InjuryTag player={p}/>}</View><T size={12} color={c.muted}>{p.eligible_positions.join('/')} · {p.team}{picked?` · ${picked.id}`:''}</T>{p.injury&&p.injury.status!=='Available'&&<T size={11} color={c.muted} numberOfLines={1}>{injuryDetail(p)}</T>}</View>
          <T bold size={14} style={[numeric,{width:27,textAlign:'right'}]}>{p.games.length}</T>
          <Pressable accessibilityRole="button" accessibilityLabel={`${picked?'Remove':'Add'} ${p.name}`} accessibilityState={{disabled:!eligible,selected:!!picked}} disabled={!eligible} onPress={()=>picked?remove(picked.id):choose(p)} style={{width:42,minHeight:44,borderRadius:12,alignItems:'center',justifyContent:'center',backgroundColor:picked?c.tint:c.bg,opacity:eligible?1:.4}}><T bold size={22} color={c.action}>{picked?'✓':'+'}</T></Pressable>
        </View>;
      }):<T color={c.muted} style={{paddingVertical:12}}>No players match your search.</T>}
    </Panel>
    </ScrollView>
    <View style={{paddingHorizontal:20,paddingVertical:10,gap:7,borderTopWidth:1,borderColor:c.line,backgroundColor:c.bg}}>
      <Button primary label={`Review lineup (${selected}/5)`} disabled={!complete(draft,pool)} onPress={()=>open(route('review'))}/>
      {!complete(draft,pool)&&<T size={12} color={c.muted}>Select two guards, two forwards, and one center.</T>}
    </View>
  </View>;
}
function Review({record,open}) {
  const c=useContext(Theme),pool=record.pool,[busy,setBusy]=useState(false),[error,setError]=useState('');
  if(!pool)return <PoolGate record={record} heading="Review lineup"/>;
  const picks=record.state.draft,valid=complete(picks,pool);
  const games=SLOTS.reduce((n,s)=>n+(pool.byId.get(picks[s.id])?.games.length||0),0);
  async function submit(){
    setBusy(true);setError('');
    const result=await record.submit(picks);
    setBusy(false);
    if(result.ok)open(route('roster'));else setError(result.error);
  }
  return <><Top heading="Review lineup" subtitle={weekSubtitle(record)}/><RealNotice record={record}/><RosterRows pool={pool} picks={picks}/>
    <Panel><T color={c.muted} size={14}>Player-games this week</T><T size={36} bold style={numeric}>{games}</T><T color={c.muted} size={13}>Lock: {lockLabel(pool.week.locksAt)}. You can change your lineup until then.</T></Panel>
    {!!error&&<T color={c.live} accessibilityRole="alert">{error}</T>}
    <Button primary label={busy?'Submitting…':record.entry?'Update lineup':'Submit lineup'} disabled={!valid||busy} onPress={submit}/>
    <Button plain label="Edit selections" onPress={()=>open(route('create'))}/></>;
}
function Roster({record,open}) {
  const c=useContext(Theme),pool=record.pool,entry=record.entry;
  if(!pool)return <PoolGate record={record} heading="Your lineup"/>;
  const picks=record.state.submitted;
  if(!complete(picks,pool))return <><Top heading="Your lineup" subtitle={weekSubtitle(record)}/><RealNotice record={record}/><T color={c.muted}>{record.contestStatus==='loading'?'Loading your lineup…':'No lineup submitted for this week.'}</T>{record.contestError&&<Button plain label="Try again" onPress={record.reloadContests}/>}<Button primary label="Create lineup" onPress={()=>open(route('create'))}/></>;
  const locked=pool.week.locked||entry?.locked;
  return <><Top heading="Your lineup" subtitle={weekSubtitle(record)}/><RealNotice record={record}/>
    <View style={{gap:3}}><T color={c.action} bold>Submitted to Legendary Picks</T><T size={13} color={c.muted}>{entry.name} · saved {new Date(entry.updatedAt).toLocaleString('en-US',{timeZone:'America/New_York',weekday:'short',hour:'numeric',minute:'2-digit'})} ET{entry.revision>1?` · edit ${entry.revision-1}`:''}</T></View>
    <RosterStrip pool={pool} picks={picks}/><RosterRows pool={pool} picks={picks}/>
    <Panel><T size={13} color={c.muted}>{locked?'Locked. Scores update as games finish.':`Locks ${lockLabel(pool.week.locksAt)}. Until then you can change it; after that the server keeps it as submitted.`}</T></Panel>
    {locked?<Button primary label="View live lineup" onPress={()=>open(route('live',{contest:entry.contestId}))}/>:<Button plain label="Edit lineup" onPress={()=>open(route('create'))}/>}
    <Button plain label="Leaderboard" onPress={()=>open(route('leaderboard',{contest:entry.contestId}))}/></>;
}
function contestFor(record,screen){return screen.contest||record.contests?.live?.contestId||record.entry?.contestId||record.contests?.open?.contestId||null;}
function Trend({timeline}) {
  const c=useContext(Theme),known=timeline.filter(d=>d.points!=null);
  if(!known.length)return <T size={13} color={c.muted}>No finished games yet.</T>;
  const all=known.map(d=>d.points),max=Math.max(10,...all),min=Math.min(0,...all),scale=max-min||1;
  const coords=known.map(d=>({x:12+timeline.indexOf(d)*49.3,y:100-86*(d.points-min)/scale}));
  return <View accessibilityLabel={`Cumulative fantasy points: ${known.map(d=>`${d.day} ${pointsLabel(d.points)}`).join(', ')}`} accessible>
    <Svg viewBox="0 0 320 110" width="100%" height={110}>
      {[14,57,100].map(y=><Line key={y} x1="12" x2="308" y1={y} y2={y} stroke={c.line} strokeWidth="1"/>)}
      <Polyline points={coords.map(p=>`${p.x},${p.y}`).join(' ')} fill="none" stroke={c.action} strokeWidth="3" strokeLinejoin="round"/>
      {coords.map((p,i)=><Circle key={i} cx={p.x} cy={p.y} r="3.5" fill={c.action}/>)}
    </Svg><View style={{flexDirection:'row',justifyContent:'space-between'}}>{['M','T','W','T','F','S','S'].map((d,i)=><T key={i} size={12} color={c.muted}>{d}</T>)}</View>
  </View>;
}
function stateColor(c,state){return state==='live'?c.live:['missing_stats','stale','unknown','postponed','suspended'].includes(state)?c.live:c.muted;}
function Live({record,open,screen}) {
  const c=useContext(Theme),contest=contestFor(record,screen);
  const live=useRemote(contest&&livePath(contest),record.device,normalizeLive);
  if(live.status!=='ready')return <><Top heading="Live lineup"/><Loading state={live} label="Your live lineup." retry={live.reload}/></>;
  const d=live.data,final=d.contest.state==='final';
  return <><Top heading={final?'Final lineup':'Live lineup'} subtitle={`${d.entry.name} · NBA · ${contestStateLabel(d.contest)}`}/>
    <Panel style={{gap:10}}><View style={[horizontal,{alignItems:'flex-start',justifyContent:'space-between'}]}><View style={{flex:1}}><T color={c.muted} size={13}>Fantasy points</T><T bold size={44} style={numeric}>{pointsLabel(d.points)}</T></View><View style={{alignItems:'flex-end'}}><T color={c.muted} size={13}>{final?'Final rank':'Rank'}</T><T bold size={30} style={numeric}>{d.rank||'—'}<T size={15} color={c.muted}> / {d.entries}</T></T></View></View>
      <Trend timeline={d.timeline}/><T size={13} color={c.muted}>{d.counts.final||0} finished · {d.counts.live||0} live · {d.counts.upcoming||0} upcoming player-games{d.counts.unavailable?` · ${d.counts.unavailable} waiting on stats`:''}</T>
      {!d.rank&&d.contest.state!=='open'&&<T size={12} color={c.muted}>Ranks show once every entered player's stats are in.</T>}</Panel>
    <Panel><T size={18} bold>Player contributions</T>{d.slots.map(s=>{
      const liveGame=s.games.find(g=>g.state==='live'),waiting=s.games.find(g=>['missing_stats','stale','unknown'].includes(g.state));
      const tag=liveGame?'LIVE':waiting?'Waiting':s.gamesLeft?`${s.gamesLeft} left`:'Final';
      return <Item key={s.slot} leading={<Avatar player={s.player}/>} title={s.player.name} subtitle={`${s.slot} · ${s.player.team} · ${s.gamesFinal} final${s.gamesLive?` · ${s.gamesLive} live`:''}${s.gamesLeft?` · ${s.gamesLeft} left`:''}`} trailing={<View style={{alignItems:'flex-end',gap:3}}><T bold style={numeric}>{pointsLabel(s.points)}</T><T color={liveGame||waiting?c.live:c.muted} size={12}>{tag}</T></View>} onPress={()=>open(route('player',{id:s.player.id,contest:d.contest.id}))}/>;
    })}</Panel>
    <T size={12} color={c.muted}>Stats from ESPN box scores, updated {new Date(d.contest.asOf).toLocaleString('en-US',{timeZone:'America/New_York',weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})} ET.</T>
    <Button primary label="View leaderboard" onPress={()=>open(route('leaderboard',{contest:d.contest.id}))}/><Button plain label="Refresh" onPress={live.reload}/><Button plain label="How scoring works" onPress={()=>open(route('rules'))}/>
  </>;
}
function PlayerDetail({record,screen}) {
  const c=useContext(Theme),contest=contestFor(record,screen);
  const detail=useRemote(contest&&playerPath(screen.id,contest),record.device,normalizeBreakdown);
  if(detail.status!=='ready')return <><Top heading="Player"/><Loading state={detail} label="This player's games." retry={detail.reload}/></>;
  const d=detail.data;
  return <><Top heading={d.player.name} subtitle={`${d.player.eligible_positions.join('/')} · ${d.player.team} · ${pointsLabel(d.points)} FP this week`}/>
    <Panel><T bold size={18}>Game-by-game scoring</T>{d.games.map(g=><View key={g.id} style={{gap:6,borderTopWidth:1,borderColor:c.line,paddingVertical:12}}>
      <View style={[horizontal,{justifyContent:'space-between'}]}><View style={{flex:1}}><T bold>{g.day} · {g.away?'at':'vs'} {g.opponent}</T>
        <T size={13} color={stateColor(c,g.state)}>{g.label}{g.teamScore!=null&&g.state!=='scheduled'?` · ${g.teamScore}-${g.opponentScore}`:''}{g.minutes&&g.minutes!=='0'?` · ${g.minutes} min`:''}</T>
        {g.reason&&<T size={12} color={c.muted}>{reasonLabel(g.reason)}</T>}</View>
        <T bold style={numeric}>{g.points==null?'—':`${pointsLabel(g.points)} FP`}</T></View>
      {g.stats&&<T size={13} color={c.muted}>{statLine(g.stats)}</T>}</View>)}</Panel>
    <T size={12} color={c.muted}>PTS 1 · REB 1.2 · AST 1.5 · STL 3 · BLK 3 · TO -1. A player who did not play scores 0 for that game.</T></>;
}
function Leaders({record,screen}) {
  const c=useContext(Theme),contest=contestFor(record,screen);
  const board=useRemote(contest&&leaderboardPath(contest),record.device,normalizeLeaderboard);
  if(board.status!=='ready')return <><Top heading="Weekly leaderboard"/><Loading state={board} label="The leaderboard." retry={board.reload}/></>;
  const d=board.data;
  return <><Top heading="Weekly leaderboard" subtitle={`NBA · ${contestStateLabel(d.contest)} · ${d.total} lineups`}/>
    {d.withheld&&<T size={13} color={c.muted}>{d.withheld}.</T>}
    <Panel><View style={[horizontal,{paddingBottom:8}]}><T size={13} color={c.muted} style={{width:34}}>Rank</T><T size={13} color={c.muted} style={{flex:1}}>Lineup</T><T size={13} color={c.muted}>FP</T></View>
      {d.rows.map(r=><View key={r.id} style={[horizontal,{borderTopWidth:1,borderColor:c.line,paddingVertical:14,paddingHorizontal:6,borderRadius:8,backgroundColor:r.you?c.tint:c.surface}]}><T bold style={[numeric,{width:28}]}>{r.rank||'—'}</T><T bold={r.you} color={r.you?c.action:c.fg} style={{flex:1}}>{r.name}{r.you?' (you)':''}</T><T bold style={numeric}>{pointsLabel(r.points)}</T></View>)}</Panel>
    {d.finalized&&<T size={12} color={c.muted}>Final standings recorded{d.finalized.revision>1?` (revision ${d.finalized.revision}, after a stat correction)`:''}.</T>}
    <Button plain label="Refresh" onPress={board.reload}/></>;
}
function Rules() {
  const c=useContext(Theme);
  return <><Top heading="Scoring rules" subtitle="NBA weekly lineup"/><Panel><T bold size={18}>Fantasy points</T>{Object.entries(WEIGHTS).map(([k,w])=><Item key={k} title={({PTS:'Points',REB:'Rebounds',AST:'Assists',STL:'Steals',BLK:'Blocks',TO:'Turnovers'})[k]} trailing={<T bold style={numeric}>{w/10}</T>}/>)}</Panel><T color={c.muted}>Two guards, two forwards and one center. Players with multiple eligible positions can fill any one matching slot, but cannot be selected twice. Every game a player's team plays this week counts once. Lineups lock at the week's first tip-off. Ranks are held while any entered player's stats are missing, and a player who did not play scores 0.</T></>;
}
export default function NativeNbaWeeklyLineup({screen,record,open}) {
  if(!NBA_PREVIEW_ENABLED)return null;
  const props={screen,record,open};
  switch(screen.stage){case 'create':return <Create {...props}/>;case 'review':return <Review {...props}/>;case 'roster':return <Roster {...props}/>;case 'live':return <Live {...props}/>;case 'player':return <PlayerDetail {...props}/>;case 'leaderboard':return <Leaders {...props}/>;case 'rules':return <Rules {...props}/>;default:return <Hub {...props}/>;}
}
