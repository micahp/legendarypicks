import React, {useEffect,useState} from 'react';
import {ActivityIndicator,Pressable,RefreshControl,ScrollView,StyleSheet,Text,View} from 'react-native';
import {API_BASE, HOME_PATHS, PREVIEW_LEAGUES, dayBuckets, readJson, eligibleFights, bracketAction, poolOpen, conversations, gamesForToday} from './homeData.cjs';

import {gameStories,gameStoryLabel,feedKey,homeFeed} from './gameStoryFeed.cjs';

const green='#22c55e', muted='#a1a1aa';
const dateText = value => Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleString(undefined,{weekday:'short',hour:'numeric',minute:'2-digit'}) : '';
function Action({label,onPress,secondary=false}) {
  return <Pressable accessibilityRole="button" onPress={onPress} style={[s.action,secondary&&s.secondary]}><Text style={[s.actionText,secondary&&s.link]}>{label}</Text></Pressable>;
}
function Section({title,link,onPress,children}) {
  return <View style={s.section}><View style={s.row}><Text style={s.heading}>{title}</Text>{link&&<Pressable accessibilityRole="button" onPress={onPress} style={s.touch}><Text style={s.link}>{link}</Text></Pressable>}</View>{children}</View>;
}
export default function NativeHome({navigate,refreshToken=0}) {
  const [refresh,setRefresh]=useState(0);
  const [data,setData]=useState({});
  const [failed,setFailed]=useState({});
  const [busy,setBusy]=useState(true);
  const [clock,setClock]=useState(Date.now());
  useEffect(()=>{const id=setInterval(()=>setClock(Date.now()),30000);return()=>clearInterval(id);},[]);
  useEffect(()=>{
    let active=true;
    const ctl=new AbortController(), date=new Date();
    setBusy(true);setFailed({});setData({});
    const run=async(key,load)=>{
      try{const value=await load();if(active)setData(old=>({...old,[key]:value}));}
      // 404 means the feature is not deployed yet; show that, not a generic failure (same as the bracket screen).
      catch(e){if(active)setFailed(old=>({...old,[key]:e.status===404?'not_available':String(e.message||e)}));}
    };
    const jobs=Object.entries(HOME_PATHS).filter(([k])=>k!=='pool').map(([key,path])=>run(key,async()=>{
      const value=await readJson(path,fetch,ctl.signal);
      if(key==='fights' && eligibleFights(value,Date.now()).length) {
        jobsPool=run('pool',()=>readJson(HOME_PATHS.pool,fetch,ctl.signal));
      }
      return value;
    }));
    let jobsPool=Promise.resolve();
    // Only a limited preview of five leagues; full league coverage remains in Scores.
    const scoreJobs=PREVIEW_LEAGUES.flatMap(league=>dayBuckets(date).map(bucket=>({league,bucket})));
    jobs.push(run('games',async()=>{
      const result=await Promise.allSettled(scoreJobs.map(async ({league,bucket})=>{
        const games=await readJson('/'+league+'/games?date='+bucket,fetch,ctl.signal);
        if(!Array.isArray(games))throw Error('Unexpected scoreboard response');
        return {league,bucket,games};
      }));
      if(active && result.some(x=>x.status==='rejected'))setFailed(old=>({...old,games:'Some score sources unavailable'}));
      return result.filter(x=>x.status==='fulfilled').map(x=>x.value);
    }));
    Promise.all(jobs).then(()=>jobsPool).finally(()=>{if(active)setBusy(false);});
    return()=>{active=false;ctl.abort();};
  },[refresh,refreshToken]);
  const now=clock, date=new Date(now);
  const fights=eligibleFights(data.fights,now), bracket=bracketAction(data.bracket);
  const pool=poolOpen(data.pool,now), prop=data.featured?.prop;
  const news=homeFeed(conversations(data.news),gameStories(data.gameStories,now)), games=gamesForToday(data.games||[],date);
  // The Bracket Challenge card always shows; it opens the native bracket screen even before data loads.
  const hasCard=true;
  return <ScrollView style={s.root} contentContainerStyle={s.content} refreshControl={<RefreshControl refreshing={busy} onRefresh={()=>setRefresh(x=>x+1)} tintColor={green}/>}>
    <View style={s.row}><Text style={s.brand}>Legendary Picks</Text></View>
    <Text style={s.muted}>{date.toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'})}</Text>
    <Text style={s.title}>Today</Text>
    {!API_BASE&&<Text style={s.warning}>Invalid API base. The app is running; configure a valid HTTPS API URL.</Text>}
    {busy&&!hasCard&&<ActivityIndicator color={green}/>}
    {hasCard&&<Section title="Get in the game">
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.rail}>
        {fights.length>0&&<View style={s.card}>
          <Text style={s.kicker}>UFC · FIGHT WEEK</Text><Text style={s.cardTitle}>{fights[0].event||'Upcoming UFC card'}</Text>
          <Text style={s.muted}>{fights.length} upcoming eligible fights</Text>
          <Action label="Make your picks" onPress={()=>navigate('/leagues/ufc?tab=predict')}/>
          {pool&&<Action secondary label="Lineup optimizer" onPress={()=>navigate('/leagues/ufc?tab=optimizer')}/>}
        </View>}
        <View style={s.card}>
          <Text style={s.kicker}>COLLEGE FOOTBALL</Text><Text style={s.cardTitle}>Bracket Challenge</Text>
          <Text style={s.muted}>{failed.bracket==='not_available'?'The bracket challenge is not available in the app yet.':bracket?'Explore the playoff field and compare brackets.':'Bracket publishes when the CFP field is released.'}</Text>
          <Action label={bracket||'Open bracket'} onPress={()=>navigate('/brackets')}/>
        </View>
      </ScrollView>
    </Section>}
    {(failed.fights||(failed.bracket&&failed.bracket!=='not_available'))&&<Text style={s.warning}>Some participation data could not be loaded.</Text>}
    <Section title="Live & upcoming" link="All scores" onPress={()=>navigate('/scores')}>
      <Text style={s.muted}>NBA, NFL, college football, NHL and UFC preview</Text>
      {failed.games&&<Text style={s.warning}>{failed.games}</Text>}
      {games.length===0&&<Text style={s.muted}>{!data.games&&busy?'Loading games…':failed.games?'Scores unavailable':'No eligible games in this preview today.'}</Text>}
      {games.map(g=><Pressable accessibilityRole="button" key={g.league+':'+g.game_id} style={s.game} onPress={()=>navigate('/game/'+g.league+'/'+encodeURIComponent(String(g.game_id)))}>
        <Text style={s.kicker}>{g.league.toUpperCase()} · {g.state==='in'?'LIVE':g.state==='post'?'FINAL':dateText(g.date)||'Scheduled'}</Text>
        {!!g.subtitle&&<Text style={s.body}>{g.subtitle}</Text>}
        {[g.away,g.home].map((team,i)=><View key={i} style={s.row}><Text style={s.body}>{team.name}</Text>{g.state!=='pre'&&team.score!==null&&team.score!==undefined&&team.score!==''&&<Text style={s.body}>{String(team.score)}</Text>}</View>)}
      </Pressable>)}
    </Section>
    {fights.length>0&&<Section title="Fighters to watch" link="Fight card" onPress={()=>navigate('/leagues/ufc?tab=predict')}>
      {fights.slice(0,4).map(f=><Pressable accessibilityRole="button" key={f.fightKey} style={s.game} onPress={()=>navigate('/leagues/ufc?tab=predict')}><Text style={s.kicker}>{f.cardSegment||'Upcoming fight'}</Text><Text style={s.body}>{f.away.name} vs. {f.home.name}</Text></Pressable>)}
    </Section>}
    {prop?.player&&prop.player_id!=null&&<Section title="Featured player">
      <Pressable accessibilityRole="button" style={s.game} onPress={()=>navigate('/player/'+encodeURIComponent(String(prop.player_id)))}>
        <Text style={s.cardTitle}>{prop.player}</Text><Text style={s.muted}>{[prop.team,String(prop.market||'').replace(/_/g,' '),prop.line!=null?'Line '+prop.line:null].filter(Boolean).join(' · ')}</Text>
        {Array.isArray(prop.games)&&prop.games.length>0&&<Text style={s.body}>Recent values: {prop.games.slice(-5).map(g=>g.value==null?'—':String(g.value)).join(' · ')}</Text>}
      </Pressable>
    </Section>}
    <Section title="News & analysis" link="News" onPress={()=>navigate('/news')}>
      {failed.news&&<Text style={s.warning}>Conversations unavailable. Pull to refresh.</Text>}
      {failed.gameStories&&<Text style={s.warning}>Game stories unavailable. Pull to refresh.</Text>}
      {!news.length&&!failed.news&&<Text style={s.muted}>{busy?'Loading news…':'No stories available.'}</Text>}
      {news.map(c=><Pressable accessibilityRole="button" key={feedKey(c)} style={s.story} onPress={()=>navigate('/news', c)}>
        <Text style={s.kicker}>{String(c.league||'Sports').toUpperCase()} · {c.kind ? gameStoryLabel(c)+' · ' : ''}{new Date(c.story_time).toLocaleDateString()}</Text>
        <Text style={s.body}>{c.title}</Text>
        {typeof (c.excerpt||c.paragraph)==='string'&&<Text numberOfLines={3} style={s.muted}>{c.excerpt||c.paragraph}</Text>}
        {!!c.kind&&<Text style={s.link}>Legendary Picks</Text>}
        {Number.isFinite(c.source_count)&&<Text style={s.muted}>{c.source_count} sources · Open News</Text>}
      </Pressable>)}
    </Section>
    <Text style={s.footer}>Native home · {API_BASE||'API not configured'}</Text>
  </ScrollView>;
}
const s=StyleSheet.create({
 root:{flex:1,backgroundColor:'#0f0f11'},content:{padding:16,gap:12,paddingBottom:24},
 row:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:10},
 brand:{fontSize:21,fontWeight:'800',color:'#f4f4f5'},title:{fontSize:32,fontWeight:'800',color:'#f4f4f5'},
 heading:{fontSize:18,fontWeight:'700',color:'#f4f4f5',flexShrink:1},section:{gap:10,marginTop:8},
 touch:{minHeight:44,justifyContent:'center'},link:{fontSize:14,color:green,fontWeight:'600'},
 muted:{color:muted,fontSize:13,lineHeight:19},rail:{gap:12,paddingRight:8},
 card:{width:285,padding:16,borderRadius:16,backgroundColor:'#202520',gap:10},
 kicker:{color:green,fontSize:11,fontWeight:'700',letterSpacing:.6},
 cardTitle:{color:'#f4f4f5',fontSize:21,fontWeight:'700'},body:{color:'#e5e7eb',fontSize:15,lineHeight:21,fontWeight:'500',flexShrink:1},
 action:{backgroundColor:green,minHeight:44,justifyContent:'center',alignItems:'center',borderRadius:9,padding:9},
 actionText:{fontSize:14,fontWeight:'700',color:'#0f0f11'},secondary:{backgroundColor:'transparent',borderWidth:1,borderColor:'#3f5343'},
 game:{padding:12,backgroundColor:'#18181b',borderRadius:10,gap:6},
 story:{paddingVertical:12,borderBottomWidth:StyleSheet.hairlineWidth,borderBottomColor:'#303036',gap:5},
 warning:{color:'#fbbf24',fontSize:13},footer:{color:muted,fontSize:10,marginTop:8}
});
