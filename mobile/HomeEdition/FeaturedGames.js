import React, { useContext, useMemo, useState } from 'react';
import { PanResponder, Pressable, StyleSheet, Text, View } from 'react-native';
import LeadStory from '../LeadStory';
import { Theme } from '../ui';
import ResearchCard from './ResearchCard';

export default function FeaturedGames({ slides, fallbackCard, navigate }) {
  const colors = useContext(Theme);
  const [selected, setSelected] = useState(null);
  const index = Math.max(0, slides.findIndex(slide => slide.key === selected));
  const active = slides[index];
  const multiple = slides.length > 1;
  const swipe = useMemo(() => PanResponder.create({
    onMoveShouldSetPanResponder: (_, { dx, dy }) => Math.abs(dx) > 12 && Math.abs(dx) > Math.abs(dy) * 1.5,
    onPanResponderRelease: (_, { dx, dy }) => {
      if (Math.abs(dx) < 40 || Math.abs(dx) <= Math.abs(dy)) return;
      const target = (index + (dx < 0 ? 1 : -1) + slides.length) % slides.length;
      setSelected(slides[target].key);
    },
  }), [index, slides]);

  if (!active) return <ResearchCard card={fallbackCard} navigate={navigate} />;

  const arrow = (step, label, glyph) => (
    <Pressable accessibilityRole="button" accessibilityLabel={label} style={styles.control}
      onPress={() => setSelected(slides[(index + step + slides.length) % slides.length].key)}>
      <Text style={[styles.arrow, { color: colors.fg }]}>{glyph}</Text>
    </Pressable>
  );

  return (
    <View accessibilityLabel="Featured games" style={styles.section}>
      {multiple && (
        <View style={styles.controls}>
          {arrow(-1, 'Previous featured game', '‹')}
          {slides.map((slide, i) => (
            <Pressable key={slide.key} accessibilityRole="button" accessibilityLabel={slide.story.header || slide.story.headline}
              accessibilityState={{ selected: i === index }} style={styles.control} onPress={() => setSelected(slide.key)}>
              <View style={[styles.dot, { backgroundColor: i === index ? colors.brand : colors.muted }]} />
            </Pressable>
          ))}
          {arrow(1, 'Next featured game', '›')}
        </View>
      )}
      <View style={styles.section} {...(multiple ? swipe.panHandlers : {})}>
        <LeadStory key={active.key} lead={active.story} line={active.card?.line} onPress={() => navigate(active.path)} />
        <ResearchCard card={active.card} navigate={navigate} kicker={active.story.frozen ? 'PREGAME RESEARCH' : undefined} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: 12 },
  controls: { flexDirection: 'row', justifyContent: 'space-between', maxWidth: 330, width: '100%', alignSelf: 'center' },
  control: { flex: 1, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  arrow: { fontSize: 28, fontWeight: '600' },
  dot: { width: 8, height: 8, borderRadius: 4 },
});
