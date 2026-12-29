import React, { useEffect, useState } from 'react';
import { View } from 'react-native';
import { WebView } from 'react-native-webview';
import { ORIGIN } from './navigation.cjs';
import { T, Button, Segments } from './ui';
import HoustonStory from './HoustonStory';
import { opener, years, recordPick } from './comets.cjs';

const film = ORIGIN + '/campaigns/Houston-Comets-Colors.mp4';
const html = `<!doctype html><meta name="viewport" content="width=device-width">
<body style="margin:0;background:black"><video controls playsinline autoplay
style="display:block;width:100%;height:100vh" src="${film}"
onerror="window.ReactNativeWebView.postMessage('error')"></video></body>`;

function Trailer() {
  const [state, set] = useState('idle');
  if (state !== 'playing') return <Button primary
    label={state === 'error' ? 'Film unavailable · Retry' : '▶  Watch the trailer · 0:35'}
    onPress={() => set('playing')} />;
  return <View style={{aspectRatio:4/3, width:'100%'}}>
    <WebView source={{html, baseUrl: ORIGIN}} allowsInlineMediaPlayback allowsFullscreenVideo
      scrollEnabled={false} mediaPlaybackRequiresUserAction={false}
      onMessage={() => set('error')} onError={() => set('error')} />
  </View>;
}

function Opener({p, save}) {
  const [now, set] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const pick = p.cometsOpener2027;
  return <>
    <T bold size={20}>New York Liberty at Houston Comets</T>
    <T>May 7, 2027 · 6:30 PM CT · Toyota Center</T>
    {pick && <T bold>Your opening night pick · {pick.team}</T>}
    {now < opener ? <>
      <T>Who wins the opener? Free pick saved on this device until you change it. Locks at tipoff.</T>
      {['Houston','New York'].map(team => <Button key={team} label={team}
        selected={team === pick?.team} onPress={() => {
          const next = recordPick(team);
          if (next) save({cometsOpener2027:next});
          else set(Date.now());
        }} />)}
    </> : <T>Opening night picks are closed.</T>}
  </>;
}

export default function CometsStory(props) {
  const [year, select] = useState('1997');
  return <HoustonStory {...props} id="savedComets" label="WNBA · INNOVATIVE HYPE"
    art={<View style={{backgroundColor:'#0C2340', padding:18, borderLeftWidth:7, borderColor:'#CE0E2D'}}>
      <T bold size={25} color="#FFFFFF">97   98   99   00</T>
      <T bold color="#FFFFFF">FOUR STRAIGHT</T>
    </View>}
    title="Houston, we’re back."
    deck="The first WNBA championship came down to Houston and New York. Thirty years later, they open Houston’s return.">
    {props.active && <Trailer />}
    <T size={13}>An independent Innovative Hype film · Archival footage from We Got Next and the Houston Rockets.</T>
    <Segments options={Object.keys(years)} value={year} choose={select} />
    <T>{years[year]}</T>
    <Opener {...props} />
    <Button label="Comets schedule and tickets" onPress={() => props.openExternal('https://comets.wnba.com/news/houston-comets-announce-2027-regular-season-schedule')} />
  </HoustonStory>;
}
