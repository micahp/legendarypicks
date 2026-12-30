import React, { createContext, useContext, useLayoutEffect, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { themedSheet } from './themed';

import { resolveTeamLogo } from './teamLogos.cjs';
import { urls } from './assets/team-logos/index.json';
import stations from './radio-listen.json';
import { Theme } from './ui';

// The OS media service needs a URL, not Metro's numeric asset ID.
const artwork = new Map(Object.entries(urls)
  .filter(([url]) => url.startsWith('https://'))
  .map(([url, asset]) => [asset, url]));

export function gameRadio(league, home, away, strength) {
  const key = String(league || '').toLowerCase();
  const aliases = { nhl: { UTAH: 'UTA' }, nba: { UTA: 'UTAH' } };
  const codes = [home, away].map(team => {
    // Detail snapshots can supply a full team name or the code itself.
    const abbrev = team?.abbrev || strength?.[team?.name]?.abbrev || team?.name;
    return aliases[key]?.[abbrev] || abbrev;
  });
  for (const code of codes) {
    const station = stations[key]?.[code];
    if (!station?.stream) continue;
    const display = key === 'nhl' ? station.label.replace(/ audio$/, ' radio') : station.label;
    const asset = resolveTeamLogo(key, { abbrev: code })?.asset;
    const title = codes.every(Boolean) ? codes[1] + ' at ' + codes[0] : code + ' radio';
    return { ...station, display, metadata: {
      title, artist: display, albumTitle: 'Legendary Picks', artworkUrl: artwork.get(asset),
    } };
  }
  return null;
}

const Radio = createContext(null);

export function RadioProvider({ children }) {
  const [selection, select] = useState(null);
  return <Radio.Provider value={{ selection, select }}>{children}</Radio.Provider>;
}

export function RadioBar() {
  const { selection, select } = useContext(Radio);
  if (!selection) return null;
  return <RadioSession key={selection.stream} selection={selection} select={select} />;
}

// Only a station change or dismissal releases the Expo player. Score rows can
// be recycled and navigation can replace the whole screen underneath it.
function RadioSession({ selection, select }) {
  const c = useContext(Theme);
  const player = useAudioPlayer(null);
  const status = useAudioPlayerStatus(player);
  const [error, setError] = useState(false);
  const ended = status.playbackState === 'failed' || status.didJustFinish || !!status.error;
  useLayoutEffect(() => { if (ended) setError(true); }, [ended]);

  // Detach the native controls before Expo releases the player on unmount.
  useLayoutEffect(() => {
    if (error) return;
    let registered = false;
    let cancelled = false;
    async function start() {
      try {
        await setAudioModeAsync({
          playsInSilentMode: true,
          shouldPlayInBackground: true,
          interruptionMode: 'doNotMix',
        });
        if (cancelled) return;
        player.replace(selection.stream);
        player.setActiveForLockScreen(true, selection.metadata, { isLiveStream: true });
        registered = true;
        player.play();
      } catch {
        if (!cancelled) setError(true);
      }
    }
    start();
    return () => {
      cancelled = true;
      if (registered) {
        player.pause();
        player.setActiveForLockScreen(false);
      }
    };
  }, [player, selection, error]);

  const failed = error || ended;
  const label = failed ? 'Stream unavailable' : status.isBuffering || !status.isLoaded
    ? 'Connecting…' : status.playing ? (selection.blackout ? 'Blackout' : 'Live radio') : 'Paused';
  return <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16,
    backgroundColor: c.surface, borderTopWidth: 1, borderColor: c.line, minHeight: 56 }}>
    <View style={{ flex: 1 }} accessibilityLiveRegion="polite">
      <Text numberOfLines={1} style={{ color: c.fg, fontWeight: '700' }}>{selection.metadata.title}</Text>
      <Text style={{ color: c.muted, fontSize: 12 }} numberOfLines={1}>{selection.station} · {label}</Text>
    </View>
    <Pressable accessibilityRole="button" accessibilityLabel={failed ? 'Dismiss radio' : 'Stop live radio'}
      onPress={() => select(null)} style={{ padding: 14 }}>
      <Text style={{ color: c.action, fontWeight: '700' }}>{failed ? 'Close' : 'Stop'}</Text>
    </Pressable>
  </View>;
}

export default function NativeRadioButton({ radio, live, blackout }) {
  const { stream, display: station, metadata } = radio;
  const styles = useStyles();
  const { selection, select } = useContext(Radio);
  const playing = selection?.stream === stream;
  const play = () => select(playing ? null : { stream, station, metadata, blackout });

  if (!live) return <Text style={styles.label}>{station}</Text>;
  return <Pressable accessibilityRole="button"
    accessibilityLabel={playing ? 'Stop live radio, ' + station : 'Play live radio, ' + station}
    accessibilityState={{ selected: playing }}
    onPress={play} style={styles.button}>
    <Text style={styles.icon}>{playing ? '■' : '▶'}</Text>
    <Text style={styles.label}>{blackout ? 'Blackout · ' : 'Live radio · '}{station}</Text>
  </Pressable>;
}

const useStyles = themedSheet({
  button: { flexDirection: 'row', alignItems: 'center', gap: 7, paddingVertical: 7, paddingRight: 8, alignSelf: 'flex-start' },
  icon: { color: '#9ca3af', fontSize: 12 },
  label: { color: '#9ca3af', fontSize: 12 },
});
