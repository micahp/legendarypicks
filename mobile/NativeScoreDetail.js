import React, { useEffect, useState, useContext } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Theme } from './ui';
import NativeRadioButton, { gameRadio } from './NativeRadioButton';
import TeamLogo from './TeamLogo';
import { getJson } from './apiClient.cjs';
import { list, scalar, present, tabsFor, tabPaths, header, snapshotStats, collapseProps, SNAPSHOT } from './gameDetail.cjs';
import { GamePick } from './PickRecord';
import GameCollectibles from './GameCollectibles';

const value = v => present(v) ? scalar(v) : '—';
const nice = v => scalar(v).replace(/_/g, ' ').replace(/([a-z])([A-Z])/g, '$1 $2');
function useGameResource(path, revision, active, validate) {
  const [result, set] = useState(null);
  useEffect(() => {
    if (!path || !active) return;
    const controller = new AbortController();
    getJson(path, { signal: controller.signal }).then(data => {
      if (!data || typeof data !== 'object' || (validate && !validate(data))) throw Error('Invalid game response');
      if (!controller.signal.aborted) set({path, revision, data});
    }).catch(() => {
      if (!controller.signal.aborted) set(old => ({path, revision, error:true, data:old?.path === path ? old.data : null}));
    });
    return () => controller.abort();
  }, [path, revision, active]);
  return {data:result?.path === path ? result.data : null,
    error:result?.path === path && result?.revision === revision && result.error,
    loading:!!path && (result?.path !== path || result?.revision !== revision)};
}
function Group({title, children, s}) {
  return <View style={s.section}><Text accessibilityRole="header" style={s.heading}>{title}</Text>
    <View style={s.group}>{children}</View></View>;
}
function Line({label, children, s}) {
  return <View style={s.row}><Text style={s.mutedFlex}>{label}</Text><Text style={s.value}>{value(children)}</Text></View>;
}
function Comparison({rows, away, home, s}) {
  return <View style={s.group}>
    <View style={s.row}><Text style={s.mutedFlex}>Team stats</Text><Text style={s.stat}>{away}</Text><Text style={s.stat}>{home}</Text></View>
    {rows.map((r,i)=><View style={s.row} key={i}><Text style={s.mutedFlex}>{nice(r.label)}</Text>
      <Text style={s.stat}>{value(r.away)}</Text><Text style={s.stat}>{value(r.home)}</Text></View>)}
  </View>;
}
function PlayerTable({group,s}) {
  const columns=list(group.columns);
  return <Group title={[scalar(group.team),scalar(group.group)].filter(Boolean).join(' · ') || 'Players'} s={s}>
    <ScrollView horizontal>
      <View>
        <View style={s.row}><Text style={s.player}>Player</Text>{columns.map((col,i)=><Text key={i} style={s.stat}>{value(col)}</Text>)}</View>
        {list(group.rows).map((player,i)=><View style={s.row} key={i}>
          <Text style={s.player}>{scalar(player.name)}{player.position?' · '+scalar(player.position):''}</Text>
          {columns.map((_,j)=><Text key={j} style={s.stat}>{value(list(player.stats)[j])}</Text>)}
        </View>)}
      </View>
    </ScrollView>
  </Group>;
}
function BoxScore({data,detail,league,s,notStarted}) {
  const snapshot=SNAPSHOT.has(league);
  const stats=snapshot?snapshotStats(detail):list(data?.teamStats);
  const teams=stats.length?[]:list(data?.teams).filter(t=>list(t.stats).length);
  const players=list(data?.players).filter(p=>list(p.rows).length);
  const lineups=list(data?.lineups).filter(l=>list(l.players).length);
  const sides=list(detail?.team_stats);
  if(notStarted || data?.notStarted) return <Text style={s.muted}>Box score will appear after the game starts.</Text>;
  if(!stats.length&&!teams.length&&!players.length&&!lineups.length) return <Text style={s.muted}>Box score unavailable for this game.</Text>;
  return <>
    {!!stats.length&&<Comparison rows={stats} away={sides.find(t=>t.home_away==='away')?.team_abbrev||'Away'} home={sides.find(t=>t.home_away==='home')?.team_abbrev||'Home'} s={s}/>}
    {teams.map((team,i)=><Group key={i} title={scalar(team.name)||scalar(team.abbrev)} s={s}>
      {team.stats.map((stat,j)=><Line key={j} label={nice(stat.label)} s={s}>{stat.value}</Line>)}
    </Group>)}
    {players.map((group,i)=><PlayerTable key={i} group={group} s={s}/>)}
    {lineups.map((lineup,i)=><Group key={i} title={[nice(lineup.side),scalar(lineup.formation)].filter(Boolean).join(' · ')} s={s}>
      {lineup.players.map((p,j)=><Line key={j} label={scalar(p.name)} s={s}>{[scalar(p.num),scalar(p.pos)].filter(Boolean).join(' · ')}</Line>)}
    </Group>)}
  </>;
}
function PlayByPlay({data,detail,league,s,notStarted}) {
  const snapshot=SNAPSHOT.has(league);
  const periods=list(data?.periods).filter(p=>list(p.plays).length);
  const events=list(data?.events);
  const scoring=list(detail?.scoring_plays);
  if(notStarted) return <Text style={s.muted}>Game has not started.</Text>;
  if(!periods.length&&!events.length&&(!snapshot||!scoring.length)) return <Text style={s.muted}>Play-by-play unavailable for this game.</Text>;
  const playRow=(p,i)=><View key={i} style={s.play}>
    <Text style={s.muted}>{[scalar(p.clock),scalar(p.team_abbrev||p.team)].filter(Boolean).join(' · ')}</Text>
    <Text style={s.body}>{scalar(p.text||p.play_text)}</Text>
    {present(p.scoreAway??p.away_score)&&present(p.scoreHome??p.home_score)&&<Text style={s.muted}>Away {value(p.scoreAway??p.away_score)} · Home {value(p.scoreHome??p.home_score)}</Text>}
  </View>;
  return <>
    {snapshot&&!periods.length&&!!scoring.length&&<Group title="Scoring plays" s={s}>{scoring.map(playRow)}</Group>}
    {periods.map((period,i)=><Group key={i} title={scalar(period.label)||'Plays'} s={s}>{period.plays.map(playRow)}</Group>)}
    {!!events.length&&<Group title="Match events" s={s}>{events.map((e,i)=>playRow({...e,clock:present(e.minute)?scalar(e.minute)+"′":''},i))}</Group>}
  </>;
}
function GameInfo({detail,data,s}) {
  const ctx=detail?.context;
  const rows=[
    ['Venue',data?.venue||ctx?.venue_name],['City',data?.city||ctx?.venue_city],
    ['Attendance',data?.attendance??ctx?.attendance],['Capacity',data?.capacity],
    ['Broadcast',list(data?.broadcasts).filter(present).join(', ')],
    ['Officials',list(data?.officials||ctx?.officials).filter(present).join(', ')],
    ['Spread',data?.odds?.spread],['Total',data?.odds?.overUnder],
    ['Weather',data?.weather?.condition],['Wind',data?.weather?.wind],
  ].filter(([,v])=>present(v));
  return rows.length?<Group title="Game information" s={s}>{rows.map(([label,v])=><Line key={label} label={label} s={s}>{v}</Line>)}</Group>
    : <Text style={s.muted}>Game information unavailable.</Text>;
}
function Props({data,s}) {
  const players=list(data?.players).filter(p=>list(p.props).length);
  if(!players.length) return <Text style={s.muted}>No player props available for this game.</Text>;
  return <>{players.map((p,i)=><Group key={i} title={[scalar(p.name),scalar(p.team)].filter(Boolean).join(' · ')} s={s}>
    {collapseProps(p.props).map((pr,j)=><Line key={j} s={s} label={nice(pr.market)+' '+(pr.result?'':scalar(pr.side)+' ')+value(pr.line)}>
      {pr.result?'Actual '+value(pr.result.actual)+(pr.result.cashed?' · '+scalar(pr.result.cashed):''):'Unsettled'}
    </Line>)}
  </Group>)}</>;
}

export default function NativeScoreDetail({path, game: gameProp, children, active=true}) {
  const c=useContext(Theme),s=makeStyles(c);
  const game=gameProp||{};
  const [, , league, id]=path.split('/');
  const cod=league==='call-of-duty';
  const endpoint=cod?'/cod/'+id+'/context':'/'+league+'/game/'+id+'/detail';
  const tabs=tabsFor(league);
  const [tab,setTab]=useState('Overview');
  const selected=tabs.includes(tab)?tab:'Overview';
  const [revision,setRevision]=useState(0);
  const refresh=()=>setRevision(v=>v+1);
  const detailRes=useGameResource(endpoint,revision,active,data=>String(data.game_id)===decodeURIComponent(id));
  const detail=detailRes.data;
  const h=header(detail,game);
  const infoPath=tabs.includes('Game Info')?tabPaths(league,id,'Game Info'):null;
  const infoRes=useGameResource(infoPath,revision,active&&(selected==='Overview'||selected==='Game Info'));
  const tabPath=selected==='Game Info'?null:cod?null:tabPaths(league,id,selected);
  const tabRes=useGameResource(tabPath,revision,active);
  const notStarted=h.state==='pre'||h.state==='Scheduled';
  useEffect(()=>{
    if(!active||!['in','Live'].includes(h.state)) return;
    const timer=setInterval(refresh,30000);
    return ()=>clearInterval(timer);
  },[h.state,active]);
  const teams=cod&&Array.isArray(detail?.teams)?detail.teams:h.teams;
  const radio=!cod && h.played && ['in','Live'].includes(h.state) && gameRadio(league,teams[1],teams[0],detail?.strength);
  const blackout=useGameResource(radio && ['nba','mlb'].includes(league)?'/radio/blackouts':null,revision,active);
  const played=cod?detail?.live||detail?.finished:h.played;
  const subtitle=h.subtitle||scalar(infoRes.data?.subtitle)||scalar(detail?.event?.tournament);
  const status=h.status||scalar(detail?.status)|| (notStarted?'Scheduled':h.state==='in'?'Live':h.state==='post'?'Final':'');
  const date=h.start&&Number.isFinite(new Date(h.start).getTime())?(game.dayOnly?new Date(game.time).toLocaleDateString():new Date(h.start).toLocaleString()):null;
  const res=selected==='Game Info'?infoRes:tabRes;
  // The pick sits under the score, however this page was opened. Away is side A, as in the pick API.
  const pickGame={league,game_id:decodeURIComponent(id||''),teams:h.teams.map(t=>t.name),dayOnly:!!game.dayOnly,
    time:typeof h.start==='number'?h.start:Date.parse(h.start),state:notStarted?'Scheduled':h.state};
  const retry=(message)=><Pressable accessibilityRole="button" onPress={refresh}><Text style={s.retry}>{message} · Retry</Text></Pressable>;
  return <ScrollView style={s.root} contentContainerStyle={s.content}
    refreshControl={<RefreshControl refreshing={detailRes.loading||res.loading} onRefresh={refresh} tintColor={c.action}/>}>
    <Text style={s.muted}>{league.toUpperCase()}</Text>
    <Text accessibilityRole="header" style={s.title}>{subtitle||'Matchup'}</Text>
    {!!status&&<Text style={['in','Live'].includes(h.state)?s.live:s.muted}>{status}</Text>}
    {!!date&&<Text style={s.muted}>{date}</Text>}
    <View style={s.group}>
      {teams.map((team,index)=><View key={index} style={s.row}>
        <TeamLogo league={league} team={team} size={36} />
        <View style={{flex:1}}><Text style={s.team}>{scalar(team.name)||'Participant unavailable'}</Text>
          {!!team.record&&<Text style={s.muted}>{team.record}</Text>}</View>
        {played&&<Text style={s.score}>{value(team.score)}</Text>}
      </View>)}
    </View>
    {radio&&<NativeRadioButton live radio={radio}
      blackout={!!blackout.data?.games?.[id]?.blackout}/>}
    {!cod&&<GamePick game={pickGame}/>}
    {!cod&&<GameCollectibles league={league} gameId={decodeURIComponent(id||'')} state={h.state} active={active}/>}
    {detailRes.error&&retry('Unable to refresh matchup details')}
    {!!detailRes.loading&&!detail&&<ActivityIndicator color={c.action}/>}
    {tabs.length>1&&<ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.tabs}>
      {tabs.map(name=><Pressable key={name} accessibilityRole="tab" accessibilityState={{selected:selected===name}}
        onPress={()=>setTab(name)} style={[s.tab,selected===name&&s.selected]}><Text style={s.body}>{name}</Text></Pressable>)}
    </ScrollView>}
    {res.error&&retry('Unable to load '+selected.toLowerCase())}
    {res.loading&&!res.data&&<ActivityIndicator color={c.action}/>}
    {selected==='Overview'&&<>
      {present(tabRes.data?.story)&&<Group title={notStarted?'Game preview':'Game story'} s={s}><Text style={s.body}>{tabRes.data.story}</Text></Group>}
      {!cod&&!res.loading&&!res.error&&!present(tabRes.data?.story)&&<Text style={s.muted}>No game story available yet.</Text>}
      {tabs.includes('Game Info')&&(!infoRes.loading||infoRes.data)&&<GameInfo detail={detail} data={infoRes.data} s={s}/>}
      {infoRes.error&&retry('Unable to load game information')}
      {children}
    </>}
    {selected==='Game Info'&&!res.loading&&!detailRes.loading&&<GameInfo detail={detail} data={res.data} s={s}/>}
    {selected==='Box Score'&&!res.loading&&!detailRes.loading&&<BoxScore data={res.data} detail={detail} league={league} s={s} notStarted={notStarted}/>}
    {selected==='Play-by-Play'&&!res.loading&&!detailRes.loading&&<PlayByPlay data={res.data} detail={detail} league={league} s={s} notStarted={notStarted}/>}
    {selected==='Props'&&!res.loading&&<Props data={res.data} s={s}/>}
  </ScrollView>;
}
const makeStyles=c=>StyleSheet.create({
  root:{flex:1},content:{padding:16,gap:12,paddingBottom:40},
  title:{fontSize:25,fontWeight:'800',color:c.fg},heading:{fontSize:18,fontWeight:'700',color:c.fg},
  section:{gap:8},group:{padding:14,borderRadius:12,backgroundColor:c.surface,gap:8},
  row:{flexDirection:'row',alignItems:'center',minHeight:30,gap:10},play:{gap:4,paddingVertical:8,borderBottomWidth:StyleSheet.hairlineWidth,borderColor:c.line},
  team:{fontSize:17,fontWeight:'600',color:c.fg},score:{fontSize:24,fontWeight:'700',fontVariant:['tabular-nums'],color:c.fg},
  body:{color:c.fg,fontSize:15,lineHeight:22},muted:{color:c.muted},live:{color:c.live,fontSize:18,fontWeight:'700',fontVariant:['tabular-nums']},mutedFlex:{color:c.muted,flex:1},
  value:{color:c.fg,flex:1,textAlign:'right',fontVariant:['tabular-nums']},
  stat:{color:c.fg,width:65,textAlign:'right',fontVariant:['tabular-nums']},player:{color:c.fg,width:165},
  tabs:{gap:8},tab:{paddingHorizontal:12,paddingVertical:10,borderRadius:20,backgroundColor:c.surface},
  selected:{backgroundColor:c.tint},retry:{color:c.action,paddingVertical:8},
});
