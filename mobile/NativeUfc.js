import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import NativeUfcPicks from './NativeUfcPicks';
import NativeUfcOptimizer from './NativeUfcOptimizer';

// Picks and Optimizer share one screen. `route` is a new object on every
// navigation, so a repeat tap from Home still switches the segment.
// Both views stay mounted after first open, so drafts and locks survive a switch.
export default function NativeUfc({ route }) {
  const initial = route?.tab === 'optimizer' ? 'optimizer' : 'predict';
  const [view, setView] = useState(initial);
  const [started, setStarted] = useState(() => ({ [initial]: true }));

  useEffect(() => {
    if (!route) return;
    const next = route.tab === 'optimizer' ? 'optimizer' : 'predict';
    setView(next);
    setStarted(current => ({ ...current, [next]: true }));
  }, [route]);

  return (
    <View style={styles.screen}>
      <View style={styles.segments}>
        {[['predict', 'Picks'], ['optimizer', 'Optimizer']].map(([key, label]) => (
          <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: view === key }}
            onPress={() => { setView(key); setStarted(current => ({ ...current, [key]: true })); }}
            style={[styles.segment, view === key && styles.segmentOn]}>
            <Text style={[styles.segmentText, view === key && styles.segmentTextOn]}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <View style={[styles.screen, view !== 'predict' && styles.hidden]}>
        {started.predict && <NativeUfcPicks />}
      </View>
      <View style={[styles.screen, view !== 'optimizer' && styles.hidden]}>
        {started.optimizer && <NativeUfcOptimizer />}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  hidden: { display: 'none' },
  segments: { flexDirection: 'row', margin: 16, marginBottom: 0, borderRadius: 10, backgroundColor: '#18181b', padding: 4 },
  segment: { flex: 1, minHeight: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 8 },
  segmentOn: { backgroundColor: '#27272a' },
  segmentText: { color: '#a1a1aa', fontSize: 15, fontWeight: '600' },
  segmentTextOn: { color: '#e5e5e5' },
});
