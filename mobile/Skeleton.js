import React, { useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Easing, View } from 'react-native';
import { PULSE, SKELETON_COLOR } from './skeletonSpec.cjs';
import { useTint } from './themed';

// One pulse shared by every bar in a preview, so the bars breathe together
// like the web's animate-pulse blocks. Reduce Motion turns the pulse off.
function usePulse() {
  const opacity = useRef(new Animated.Value(PULSE.from)).current;
  const [still, setStill] = useState(false);
  useEffect(() => {
    let live = true;
    AccessibilityInfo.isReduceMotionEnabled?.().then(on => { if (live) setStill(!!on); }).catch(() => {});
    const sub = AccessibilityInfo.addEventListener?.('reduceMotionChanged', on => setStill(!!on));
    return () => { live = false; sub?.remove?.(); };
  }, []);
  useEffect(() => {
    if (still) { opacity.setValue(PULSE.from); return undefined; }
    const half = PULSE.durationMs / 2;
    const easing = Easing.bezier(0.4, 0, 0.6, 1);
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(opacity, { toValue: PULSE.to, duration: half, easing, useNativeDriver: true }),
      Animated.timing(opacity, { toValue: PULSE.from, duration: half, easing, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [still, opacity]);
  return opacity;
}

// The pulsing wrapper. Put it where the real card goes, with bars inside.
export function SkeletonCard({ label, style, children }) {
  const opacity = usePulse();
  return (
    <Animated.View style={[style, { opacity }]} accessible accessibilityLabel={label}
      accessibilityState={{ busy: true }} accessibilityLiveRegion="polite">
      {children}
    </Animated.View>
  );
}

export function Bar({ width = '100%', height = 12, radius = 4, style }) {
  const tint = useTint();
  return <View style={[{ width, height, borderRadius: radius, backgroundColor: tint(SKELETON_COLOR, 'fill') }, style]} />;
}
