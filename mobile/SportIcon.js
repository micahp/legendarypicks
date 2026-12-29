import React from 'react';
import Svg, { Path } from 'react-native-svg';
import { SPORT_ICON_PATHS } from './sportIconPaths';
import { sportIconFor } from './sportIcons.cjs';

// The web's sport icon (components/SportIcon.tsx) in the app. `sport` takes what the web's
// `league` prop takes: a sport name ('Basketball'), a navigation key ('mma'), a league code
// ('atp', 'nfl') or 'home'/'all'. Unknown values get the trophy. Hidden from screen readers
// because the label beside it already names the sport.
export default function SportIcon({ sport, size = 18, color = '#d4d4d8' }) {
  const glyph = sportIconFor(sport);
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {SPORT_ICON_PATHS[glyph].map((d, i) => <Path key={i} d={d} fill={color} />)}
    </Svg>
  );
}
