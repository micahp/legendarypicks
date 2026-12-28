import React, { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, Text } from 'react-native';
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { themedSheet, useTint } from './themed';

let activePlayer = null;

export default function NativeRadioButton({ stream, station, live, blackout }) {
  const styles = useStyles();
  const tint = useTint();
  const player = useAudioPlayer(null);
  const status = useAudioPlayerStatus(player);
  const [error, setError] = useState(false);
  useEffect(() => () => {
    if (activePlayer === player) activePlayer = null;
    player.pause();
  }, [player]);

  const playing = status.playing || (activePlayer === player && status.isBuffering);
  const play = async () => {
    if (activePlayer === player && (status.playing || status.isBuffering)) {
      player.pause();
      activePlayer = null;
      return;
    }
    if (activePlayer && activePlayer !== player) activePlayer.pause();
    activePlayer = player;
    setError(false);
    try {
      await setAudioModeAsync({ playsInSilentMode: true });
      player.replace(stream);
      player.play();
    } catch {
      activePlayer = null;
      setError(true);
    }
  };

  if (!live) return <Text style={styles.label}>{station}</Text>;
  return <Pressable accessibilityRole="button"
    accessibilityLabel={playing ? 'Stop live radio, ' + station : 'Play live radio, ' + station}
    accessibilityState={{ selected: playing }}
    onPress={play} style={styles.button}>
    {playing && status.isBuffering ? <ActivityIndicator size="small" color={tint('#9ca3af')} />
      : <Text style={styles.icon}>{playing ? '■' : '▶'}</Text>}
    <Text style={styles.label}>{error ? 'Stream unavailable · ' : blackout ? 'Blackout · ' : 'Live radio · '}{station}</Text>
  </Pressable>;
}

const useStyles = themedSheet({
  button: { flexDirection: 'row', alignItems: 'center', gap: 7, paddingVertical: 7, paddingRight: 8, alignSelf: 'flex-start' },
  icon: { color: '#9ca3af', fontSize: 12 },
  label: { color: '#9ca3af', fontSize: 12 },
});
