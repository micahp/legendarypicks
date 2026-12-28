import React, { useEffect, useRef, useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import NativeUfcPicks from './NativeUfcPicks';
import NativeUfcLineup, { UfcBoards } from './NativeUfcLineup';
import NativeUfcOptimizer from './NativeUfcOptimizer';
import { themedSheet } from './themed';

// Picks -> Lineup -> Boards on one screen. The full optimizer opens from Lineup and
// keeps the Lineup segment selected. `route` is a new object on every navigation,
// so a repeat tap from Home still switches the view. Views stay mounted after first
// open, so drafts and locks survive a switch. Opening Picks or Lineup again reloads
// it, so a pick made on Home shows up.
const SEGMENTS = [['predict', 'Picks'], ['lineup', 'Lineup'], ['boards', 'Leaderboards']];
const viewFor = tab => (['predict', 'lineup', 'boards', 'optimizer'].includes(tab) ? tab : 'predict');

export default function NativeUfc({ route }) {
  const styles = useStyles();
  const initial = viewFor(route?.tab);
  const [view, setView] = useState(initial);
  const [started, setStarted] = useState(() => ({ [initial]: true }));
  const [reload, setReload] = useState(0);

  const open = next => {
    setView(next);
    setStarted(current => ({ ...current, [next]: true }));
    if (next === 'predict' || next === 'lineup') setReload(x => x + 1);
  };

  const mounted = useRef(false);
  useEffect(() => {
    // The first route is already applied by useState; later ones switch and reload.
    if (!mounted.current) { mounted.current = true; return; }
    if (route) open(viewFor(route.tab));
  }, [route]);

  const selected = view === 'optimizer' ? 'lineup' : view;
  return (
    <View style={styles.screen}>
      <View style={styles.segments}>
        {SEGMENTS.map(([key, label]) => (
          <Pressable key={key} accessibilityRole="tab" accessibilityState={{ selected: selected === key }}
            onPress={() => open(key)} style={[styles.segment, selected === key && styles.segmentOn]}>
            <Text style={[styles.segmentText, selected === key && styles.segmentTextOn]}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <View style={[styles.screen, view !== 'predict' && styles.hidden]}>
        {started.predict && <NativeUfcPicks reloadKey={reload} onBuildLineup={() => open('lineup')} />}
      </View>
      <View style={[styles.screen, view !== 'lineup' && styles.hidden]}>
        {started.lineup && <NativeUfcLineup reloadKey={reload} onOpenPicks={() => open('predict')} onOpenOptimizer={() => open('optimizer')} />}
      </View>
      <View style={[styles.screen, view !== 'boards' && styles.hidden]}>
        {started.boards && <ScrollView contentContainerStyle={styles.page}><UfcBoards /></ScrollView>}
      </View>
      <View style={[styles.screen, view !== 'optimizer' && styles.hidden]}>
        {view === 'optimizer' && (
          <Pressable accessibilityRole="button" onPress={() => open('lineup')} style={styles.back}>
            <Text style={styles.backText}>‹ Your lineup</Text>
          </Pressable>
        )}
        {started.optimizer && <NativeUfcOptimizer />}
      </View>
    </View>
  );
}

const useStyles = themedSheet({
  screen: { flex: 1 },
  hidden: { display: 'none' },
  page: { padding: 16, paddingBottom: 32 },
  segments: { flexDirection: 'row', margin: 16, marginBottom: 0, borderRadius: 10, backgroundColor: '#18181b', padding: 4 },
  segment: { flex: 1, minHeight: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 8 },
  segmentOn: { backgroundColor: '#27272a' },
  segmentText: { color: '#a1a1aa', fontSize: 15, fontWeight: '600' },
  segmentTextOn: { color: '#e5e5e5' },
  back: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 16 },
  backText: { color: '#22c55e', fontSize: 15, fontWeight: '600' },
});
