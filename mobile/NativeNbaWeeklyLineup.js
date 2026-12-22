import React, { useContext, useState } from 'react';
import { Pressable, View, ScrollView } from 'react-native';
import Storage from 'expo-sqlite/kv-store';
import Svg, { Line, Polyline, Circle } from 'react-native-svg';
import { Theme, T, Button, Item, Search, Segments, horizontal, wrap, content } from './ui';
import {
  ROUTE, SLOTS, WEEK, POOL, EXAMPLE, WEIGHTS, STORAGE_KEY, route, previewEnabled,
  initialState, serialize, complete, addPlayer, removePlayer, filterPlayers,
  points, projectedTenths, score, leaderboard, playerGames,
} from './nbaWeeklyPreview.cjs';

export const NBA_PREVIEW_ENABLED = previewEnabled(typeof __DEV__ !== 'undefined' && __DEV__, process.env.EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW);
export { ROUTE as NBA_PREVIEW_ROUTE };

// Keep the sample contest isolated from real LP preferences and account entries.
export function useNbaWeeklyPreview(enabled) {
  function load() {
    if (!enabled) return { state:initialState(null), error:null };
    try { return { state:initialState(JSON.parse(Storage.getItemSync(STORAGE_KEY)||'null')), error:null }; }
    catch { return { state:initialState(null), error:'Could not read the example lineup from this device.' }; }
  }
  const [record,setRecord] = useState(load);
  function save(next) {
    if(!enabled)return false;
    try { Storage.setItemSync(STORAGE_KEY,JSON.stringify(serialize(next))); }
    catch { setRecord(old=>({...old,error:'Could not save the example lineup on this device. Try again.'}));return false; }
    setRecord({state:next,error:null});return true;
  }
  return {...record,save,retry:()=>setRecord(load())};
}

const numeric = {fontVariant:['tabular-nums']};
const title = {fontSize:32};
function Panel({children,style}) {
  const c=useContext(Theme);
  return <View style={[{backgroundColor:c.surface,borderRadius:16,padding:14,gap:8},style]}>{children}</View>;
}
function Top({heading,subtitle}) {
  const c=useContext(Theme);
  return <View style={{gap:5}}><T bold size={32} style={title}>{heading}</T><T size={14} color={c.muted}>{subtitle||`NBA · Example week ${WEEK.label}`}</T></View>;
}
function PreviewNotice({error,retry}) {
  const c=useContext(Theme);
  return <View style={{gap:7}}><T size={13} bold color={c.muted}>EXAMPLE DATA · OFFLINE PREVIEW</T>
    <T size={13} color={c.muted}>No real contest, roster, projection, or live result. Entries stay on this device.</T>
    {error&&<><T color={c.live} accessibilityRole="alert">{error}</T><Button label="Retry device storage" plain onPress={retry}/></>}
  </View>;
}
function Avatar({player,size=39}) {
  const c=useContext(Theme);const initials=player?.name?.split(' ').slice(0,2).map(n=>n[0]).join('')||'+';
  return <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{width:size,height:size,borderRadius:size/2,backgroundColor:c.tint,alignItems:'center',justifyContent:'center'}}><T color={c.action} bold size={size<36?11:14}>{initials}</T></View>;
}
function RosterStrip({picks,active,onChoose}) {
  const c=useContext(Theme);
  return <View style={{flexDirection:'row',gap:6}}>{SLOTS.map(s=>{
    const p=POOL.get(picks[s.id]);const selected=active===s.id;
    return <Pressable key={s.id} accessibilityRole="button" accessibilityState={{selected,disabled:!onChoose}} disabled={!onChoose} accessibilityLabel={`${s.id}: ${p?.name||'empty'}`} onPress={()=>onChoose?.(s)} style={{flex:1,minHeight:77,alignItems:'center',justifyContent:'center',gap:4,borderRadius:12,backgroundColor:selected?c.tint:c.surface,borderWidth:selected?1:0,borderColor:c.action,paddingVertical:6}}>
      <T size={12} bold color={selected?c.action:c.muted}>{s.id}</T><Avatar player={p} size={34}/><T size={10} numberOfLines={1} color={c.muted}>{p?p.name.split(' ').at(-1):'Empty'}</T>
    </Pressable>;
  })}</View>;
}
function RosterRows({picks}) {
  const c=useContext(Theme);
  return <Panel><T bold size={18}>Starting five</T>{SLOTS.map(s=>{
    const p=POOL.get(picks[s.id]);return <Item key={s.id} leading={<Avatar player={p}/>} title={p?.name||`${s.id} · Open slot`} subtitle={p?`${s.id} · ${p.team} · ${p.games.length} sample games`:'No player selected'} trailing={<T style={numeric} bold>{p?points(projectedTenths(p)):'—'}</T>}/>;
  })}<T color={c.muted} size={12}>Example full-week projected FP, not an LP forecast.</T></Panel>;
}
function Hub({record,open}) {
  const c=useContext(Theme),{draft,submitted}=record.state;
  const count=Object.keys(draft).length;
  return <>
    <Top heading="Weekly lineup"/><PreviewNotice {...record}/>
    <Panel style={{gap:12}}><T bold size={18}>Your lineup</T><T size={14} color={c.muted}>{submitted?'Example entry saved on this device':`${count} of 5 selected · Example entry opens before lock`}</T>
      <RosterStrip picks={submitted||draft}/>
      <Button primary label={submitted?'View your lineup':count?'Continue lineup':'Create lineup'} onPress={()=>open(route(submitted?'roster':'create'))}/>
      {submitted&&<Button plain label="Edit example lineup" onPress={()=>open(route('create'))}/>}
    </Panel>
    <Panel><T size={18} bold>Live lineup</T><T color={c.muted} size={14}>Explore a simulated week in progress and compare an example score to demo teams.</T>
      <Button label="Preview live lineup" onPress={()=>open(route('live',{example:!submitted}))}/></Panel>
    <Item title="Scoring and lineup rules" subtitle="How individual games contribute to the weekly total" onPress={()=>open(route('rules'))}/>
  </>;
}
function Create({record,open}) {
  const c=useContext(Theme),{draft}=record.state;
  const [query,setQuery]=useState(''),[position,setPosition]=useState('All'),[slot,setSlot]=useState(null),[notice,setNotice]=useState('');
  const selected=Object.keys(draft).length;
  const rows=filterPlayers(query,position).sort((a,b)=>projectedTenths(b)-projectedTenths(a));
  const selectSlot=s=>{setSlot(s.id);setPosition(s.position);setNotice('');};
  function choose(p){
    const result=addPlayer(draft,p.id,slot);
    if(result.error){setNotice(result.error);return;}
    if(record.save({...record.state,draft:result.picks})){setNotice('');setSlot(null);setPosition('All');}
  }
  function remove(s){if(record.save({...record.state,draft:removePlayer(draft,s)}))setNotice('');}
  return <View style={{flex:1}}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[content,{paddingBottom:18}]}>
    <Top heading="Create lineup" subtitle={`${selected} of 5 selected · Example week ${WEEK.label}`}/><PreviewNotice {...record}/>
    <RosterStrip picks={draft} active={slot} onChoose={selectSlot}/>
    {slot&&<View style={[horizontal,{justifyContent:'space-between'}]}><T color={c.muted} size={14}>{draft[slot]?`Replace ${POOL.get(draft[slot]).name}`:`Choose ${slot}`}</T>{draft[slot]&&<Button plain label="Remove" onPress={()=>remove(slot)}/>}</View>}
    <Search placeholder="Search example players" value={query} onChangeText={setQuery}/>
    <Segments options={['All','G','F','C']} value={position} choose={v=>{setPosition(v);setSlot(null);setNotice('');}}/>
    {!!notice&&<T size={14} color={c.live} accessibilityRole="alert">{notice}</T>}
    <Panel style={{gap:0}}>
      <View style={[horizontal,{paddingBottom:8}]}><T bold size={13} color={c.muted} style={{flex:1}}>Player</T><T size={12} color={c.muted}>Games</T><T size={12} color={c.muted}>Proj. FP</T></View>
      {rows.length?rows.map(p=>{
        const picked=SLOTS.find(s=>draft[s.id]===p.id);
        const eligible=!!picked||!addPlayer(draft,p.id,slot).error;
        return <View key={p.id} style={[horizontal,{borderTopWidth:1,borderColor:c.line,paddingVertical:12,gap:8}]}>
          <Avatar player={p} size={34}/><View style={{flex:1,minWidth:0,gap:3}}><T bold size={14}>{p.name}</T><T size={12} color={c.muted}>{p.eligible_positions.join('/')} · {p.team}{picked?` · ${picked.id}`:''}</T></View>
          <T size={14} style={[numeric,{width:27,textAlign:'right'}]}>{p.games.length}</T><T bold size={14} style={[numeric,{width:51,textAlign:'right'}]}>{points(projectedTenths(p))}</T>
          <Pressable accessibilityRole="button" accessibilityLabel={`${picked?'Remove':'Add'} ${p.name}`} accessibilityState={{disabled:!eligible,selected:!!picked}} disabled={!eligible} onPress={()=>picked?remove(picked.id):choose(p)} style={{width:42,minHeight:44,borderRadius:12,alignItems:'center',justifyContent:'center',backgroundColor:picked?c.tint:c.bg,opacity:eligible?1:.4}}><T bold size={22} color={c.action}>{picked?'✓':'+'}</T></Pressable>
        </View>;
      }):<T color={c.muted} style={{paddingVertical:12}}>No example players match your search.</T>}
    </Panel>
    </ScrollView>
    <View style={{paddingHorizontal:20,paddingVertical:10,gap:7,borderTopWidth:1,borderColor:c.line,backgroundColor:c.bg}}>
      <Button primary label={`Review lineup (${selected}/5)`} disabled={!complete(draft)} onPress={()=>open(route('review'))}/>
      {!complete(draft)&&<T size={12} color={c.muted}>Select two guards, two forwards, and one center.</T>}
    </View>
  </View>;
}
function Review({record,open}) {
  const c=useContext(Theme),picks=record.state.draft,valid=complete(picks);
  return <><Top heading="Review lineup"/><PreviewNotice {...record}/><RosterRows picks={picks}/>
    <Panel><T color={c.muted} size={14}>Example projected points</T><T size={36} bold style={numeric}>{points(score(picks).projectedTenths)}</T><T color={c.muted} size={13}>Example lock: {WEEK.lock}. No server submission or real lock occurs.</T></Panel>
    <Button primary label="Save example lineup" disabled={!valid} onPress={()=>{if(valid&&record.save({...record.state,submitted:{...picks}}))open(route('roster'));}}/>
    <Button plain label="Edit selections" onPress={()=>open(route('create'))}/></>;
}
function Roster({record,open}) {
  const c=useContext(Theme),picks=record.state.submitted;
  if(!complete(picks))return <><Top heading="Your lineup"/><PreviewNotice {...record}/><T color={c.muted}>No example entry saved.</T><Button primary label="Create lineup" onPress={()=>open(route('create'))}/></>;
  return <><Top heading="Your lineup"/><PreviewNotice {...record}/><T color={c.action} bold>Saved on this device · Example entry</T><RosterStrip picks={picks}/><RosterRows picks={picks}/>
    <Panel><T size={14} color={c.muted}>Example full-week projection</T><T bold size={36} style={numeric}>{points(score(picks).projectedTenths)} FP</T><T size={13} color={c.muted}>In a real contest, the server would lock the submitted roster at the deadline.</T></Panel>
    <Button primary label="View simulated live lineup" onPress={()=>open(route('live'))}/><Button plain label="Edit example lineup" onPress={()=>open(route('create'))}/></>;
}
function Trend({chart}) {
  const c=useContext(Theme),all=chart.map(x=>x.pointsTenths),max=Math.max(10,...all),min=Math.min(0,...all),scale=max-min;
  const coords=chart.map((d,i)=>({x:12+i*49.3,y:100-86*(d.pointsTenths-min)/scale}));
  return <View accessibilityLabel={`Example cumulative fantasy points: ${chart.map(d=>`${d.day} ${points(d.pointsTenths)}`).join(', ')}`} accessible>
    <Svg viewBox="0 0 320 110" width="100%" height={110}>
      {[14,57,100].map(y=><Line key={y} x1="12" x2="308" y1={y} y2={y} stroke={c.line} strokeWidth="1"/>)}
      <Polyline points={coords.map(p=>`${p.x},${p.y}`).join(' ')} fill="none" stroke={c.action} strokeWidth="3" strokeLinejoin="round"/>
      {coords.map((p,i)=><Circle key={i} cx={p.x} cy={p.y} r="3.5" fill={c.action}/>)}
    </Svg><View style={{flexDirection:'row',justifyContent:'space-between'}}>{['M','T','W','T','F','S','S'].map((d,i)=><T key={i} size={12} color={c.muted}>{d}</T>)}</View>
  </View>;
}
function Live({record,open,screen}) {
  const c=useContext(Theme),[phase,setPhase]=useState(screen.phase==='final'?'final':'live');
  const picks=screen.example||!complete(record.state.submitted)?EXAMPLE:record.state.submitted;
  const result=score(picks,phase),board=leaderboard(picks,phase),rank=board.find(r=>r.id==='you');
  return <><Top heading="Live lineup" subtitle={phase==='live'?'Simulated week in progress · Thursday':'Simulated final week · Sunday'}/><PreviewNotice {...record}/>
    <Segments options={['In progress','Final week']} value={phase==='live'?'In progress':'Final week'} choose={v=>setPhase(v==='In progress'?'live':'final')}/>
    <Panel style={{gap:10}}><View style={[horizontal,{alignItems:'flex-start',justifyContent:'space-between'}]}><View style={{flex:1}}><T color={c.muted} size={13}>Fantasy points</T><T bold size={44} style={numeric}>{points(result.totalTenths)}</T></View><View style={{alignItems:'flex-end'}}><T color={c.muted} size={13}>Example rank</T><T bold size={30} style={numeric}>{rank?.rank||'—'}<T size={15} color={c.muted}> / {board.length}</T></T></View></View>
      <Trend chart={result.chart}/><T size={13} color={c.muted}>{result.played} finished · {result.live} live · {result.remaining} upcoming player-games</T></Panel>
    <Panel><T size={18} bold>Player contributions</T>{result.rows.map(r=><Item key={r.slot.id} leading={<Avatar player={r.player}/>} title={r.player.name} subtitle={`${r.slot.id} · ${r.played} final${r.live?` · ${r.live} live`:''}${r.remaining?` · ${r.remaining} left`:''}`} trailing={<View style={{alignItems:'flex-end',gap:3}}><T bold style={numeric}>{points(r.pointsTenths)}</T><T color={r.live?c.live:c.muted} size={12}>{r.live?'LIVE':r.remaining?'Pending':'Final'}</T></View>} onPress={()=>open(route('player',{id:r.player.id,phase,example:!!screen.example}))}/>)}</Panel>
    <Button primary label="View example leaderboard" onPress={()=>open(route('leaderboard',{phase,example:!!screen.example}))}/><Button plain label="How scoring works" onPress={()=>open(route('rules'))}/>
  </>;
}
function PlayerDetail({record,screen}) {
  const c=useContext(Theme),p=POOL.get(screen.id);
  if(!p)return <><Top heading="Player unavailable"/><PreviewNotice {...record}/></>;
  const games=playerGames(p,screen.phase==='final'?'final':'live');
  return <><Top heading={p.name} subtitle={`${p.eligible_positions.join('/')} · ${p.team} · Example player breakdown`}/><PreviewNotice {...record}/><Panel><T bold size={18}>Game-by-game scoring</T>{games.map(g=><View key={g.id} style={{gap:6,borderTopWidth:1,borderColor:c.line,paddingVertical:12}}><View style={[horizontal,{justifyContent:'space-between'}]}><View style={{flex:1}}><T bold>{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][g.day]} · {g.away?'at':'vs'} {g.opponent}</T><T size={13} color={g.state==='Live'?c.live:c.muted}>{g.state}</T></View><T bold style={numeric}>{points(g.pointsTenths)} FP</T></View>{g.stats&&<View style={wrap}>{Object.entries(g.stats).map(([k,v])=><T key={k} size={13} color={c.muted}>{k} {v}</T>)}</View>}</View>)}</Panel></>;
}
function Leaders({record,screen}) {
  const c=useContext(Theme),picks=screen.example||!complete(record.state.submitted)?EXAMPLE:record.state.submitted;
  const board=leaderboard(picks,screen.phase==='final'?'final':'live');
  return <><Top heading="Weekly leaderboard" subtitle={screen.phase==='final'?'Simulated final standings':'Simulated live standings'}/><PreviewNotice {...record}/><Panel><View style={[horizontal,{paddingBottom:8}]}><T size={13} color={c.muted} style={{width:30}}>Rank</T><T size={13} color={c.muted} style={{flex:1}}>Entry</T><T size={13} color={c.muted}>FP</T></View>{board.map(r=><View key={r.id} style={[horizontal,{borderTopWidth:1,borderColor:c.line,paddingVertical:14,backgroundColor:r.id==='you'?c.tint:c.surface}]}><T bold style={[numeric,{width:30}]}>{r.rank}</T><T bold={r.id==='you'} color={r.id==='you'?c.action:c.fg} style={{flex:1}}>{r.name}</T><T bold style={numeric}>{points(r.totalTenths)}</T></View>)}</Panel></>;
}
function Rules({record}) {
  const c=useContext(Theme);
  return <><Top heading="Scoring rules"/><PreviewNotice {...record}/><Panel><T bold size={18}>Fantasy points</T>{Object.entries(WEIGHTS).map(([k,w])=><Item key={k} title={({PTS:'Points',REB:'Rebounds',AST:'Assists',STL:'Steals',BLK:'Blocks',TO:'Turnovers'})[k]} trailing={<T bold style={numeric}>{w/10}</T>}/>)}</Panel><T color={c.muted}>This example uses two guards, two forwards and one center. Players with multiple eligible positions can fill any one matching slot, but cannot be selected twice. Each scheduled eligible game contributes once. Pending games do not have scores yet. The production eligibility and cap policy still require approval and live data integration.</T></>;
}
export default function NativeNbaWeeklyLineup({screen,record,open}) {
  if(!NBA_PREVIEW_ENABLED)return null;
  const props={screen,record,open};
  switch(screen.stage){case 'create':return <Create {...props}/>;case 'review':return <Review {...props}/>;case 'roster':return <Roster {...props}/>;case 'live':return <Live {...props}/>;case 'player':return <PlayerDetail {...props}/>;case 'leaderboard':return <Leaders {...props}/>;case 'rules':return <Rules {...props}/>;default:return <Hub {...props}/>;}
}
