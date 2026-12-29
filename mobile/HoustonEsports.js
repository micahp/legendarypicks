import React, {useEffect, useState} from 'react';
import {Image, View} from 'react-native';
import {T, Button, Segments} from './ui';
import HoustonStory from './HoustonStory';
import {requestJson} from './apiClient.cjs';
import {teams, nextSeries, pickKey, pick} from './houstonEsports.cjs';

function Series({p, save, navigate, openExternal}) {
  const [team, choose] = useState(teams[0]);
  const [rows, setRows] = useState(null);
  const [now, tick] = useState(Date.now);
  const [retry, refresh] = useState(0);
  useEffect(() => {
    let timer;
    const controller = new AbortController();
    async function load() {
      try {
        const data = await requestJson('/esports/upcoming', {signal:controller.signal});
        if (!controller.signal.aborted) setRows(data.error || !Array.isArray(data.matches) ? false : data.building && !data.matches.length ? null : data.matches);
      } catch {
        if (!controller.signal.aborted) setRows(false);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 60000);
      }
    }
    load();
    const clock = setInterval(() => tick(Date.now()), 5000);
    return () => { controller.abort(); clearInterval(clock); clearTimeout(timer); };
  }, [retry]);
  const m = rows && nextSeries(rows, team, now);
  const picks = p.houstonSeries || {};
  const saved = m && picks[pickKey(m)];
  return <>
    <Segments options={teams} value={team} choose={choose} />
    {team === teams[0] ? <>
      <T bold>Call of Duty League · Pro</T>
      <T>On December 4, Houston beat Miami 3–2. Spart finished with 90 kills. In a best of five, the first team to win three maps takes the series.</T>
      <Button label="Spart’s match history" onPress={() => openExternal('https://breakingpoint.gg/players/89/Spart')} />
    </> : <>
      <T bold>Challengers · Houston Spartans</T>
      <T>Founded in 2023 in tribute to Spart, this family-run organization helps aspiring competitors find coaches and pursue college and professional opportunities.</T>
      <Button label="Meet the Spartans and visit their stream" onPress={() => openExternal('https://houstonspartans.com/about')} />
    </>}
    {rows === null ? <T>Checking the schedule…</T> : rows === false ?
      <Button label="Schedule unavailable · Retry" onPress={() => refresh(retry+1)} /> :
      !m ? <T>No upcoming series listed for {team} in our feed.</T> : <>
        <T bold>{m.teamA} vs {m.teamB}</T>
        <T>{m.live ? 'Live' : new Date(m.startTime).toLocaleString()}</T>
        {saved && <T bold>Your pick · {saved.team}</T>}
        {!m.live && pickKey(m) && <>
          <T>Who wins? Free pick · Saved on this device</T>
          {[m.teamA,m.teamB].map(name => <Button key={name} label={name} selected={saved?.team === name}
            onPress={() => {
              const choice = pick(m, name, Date.now());
              if (choice) save({houstonSeries:{...picks,[choice.key]:choice}});
              else tick(Date.now());
            }} />)}
        </>}
      </>}
    <Button primary label="Explore live esports broadcasts" onPress={() => navigate('/esports')} />
    {Object.entries(picks).map(([key, choice]) => <T key={key} size={13}>
      {new Date(choice.at).toLocaleDateString()} · Picked {choice.team}
    </T>)}
  </>;
}

export default function HoustonEsports(props) {
  return <HoustonStory {...props} id="savedHoustonEsports" label="HOMETOWN HEROES · CALL OF DUTY"
    art={<View style={{backgroundColor:'#111827',padding:12,alignItems:'center'}}>
      <Image source={require('./assets/team-logos/cdl/houstonempire.webp')}
        accessibilityLabel="Houston Empire" style={{width:82,height:82}} resizeMode="contain" />
    </View>}
    title="The Houston player behind two teams"
    deck="Kris “Spart” Cervantez plays for Houston Empire. His path to the pros inspired the Houston Spartans.">
    {props.active && <Series {...props} />}
  </HoustonStory>;
}
