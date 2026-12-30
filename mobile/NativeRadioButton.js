import React, { createContext, useContext, useEffect, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { themedSheet } from './themed';

import stations from './radio-listen.json';
import { Theme } from './ui';

export function gameRadio(league, home, away, strength) {
  const key = String(league || '').toLowerCase();
  const aliases = { nhl: { UTAH: 'UTA' }, nba: { UTA: 'UTAH' } };
  for (const team of [home, away]) {
    // Detail snapshots can supply a full team name or the code itself.
    const abbrev = team?.abbrev || strength?.[team?.name]?.abbrev || team?.name;
    const code = aliases[key]?.[abbrev] || abbrev;
    const station = stations[key]?.[code];
    if (station?.stream) return { ...station, display: key === 'nhl' ? station.label.replace(/ audio$/, ' radio') : station.label };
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
  useEffect(() => {
    let cancelled = false;
    async function start() {
      try {
        await setAudioModeAsync({ playsInSilentMode: true });
        if (cancelled) return;
        player.replace(selection.stream);
        player.play();
      } catch {
        if (!cancelled) setError(true);
      }
    }
    start();
    return () => { cancelled = true; };
  }, [player, selection]);

  const failed = error || status.playbackState === 'failed' || status.didJustFinish || !!status.error;
  const label = failed ? 'Stream unavailable' : status.isBuffering || !status.isLoaded
    ? 'Connecting…' : status.playing ? (selection.blackout ? 'Blackout' : 'Live radio') : 'Paused';
  return <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16,
    backgroundColor: c.surface, borderTopWidth: 1, borderColor: c.line, minHeight: 56 }}>
    <View style={{ flex: 1 }} accessibilityLiveRegion="polite">
      <Text numberOfLines={1} style={{ color: c.fg, fontWeight: '700' }}>{selection.station}</Text>
      <Text style={{ color: c.muted, fontSize: 12 }}>{label}</Text>
    </View>
    <Pressable accessibilityRole="button" accessibilityLabel={failed ? 'Dismiss radio' : 'Stop live radio'}
      onPress={() => select(null)} style={{ padding: 14 }}>
      <Text style={{ color: c.action, fontWeight: '700' }}>{failed ? 'Close' : 'Stop'}</Text>
    </Pressable>
  </View>;
}

export default function NativeRadioButton({ stream, station, live, blackout }) {
  const styles = useStyles();
  const { selection, select } = useContext(Radio);
  const playing = selection?.stream === stream;
  const play = () => select(playing ? null : { stream, station, blackout });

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
