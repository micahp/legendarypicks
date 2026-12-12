import React from 'react';
import Svg, { Path } from 'react-native-svg';
import { SPORT_ICON_PATHS } from './sportIconPaths';

// Same sport-to-glyph mapping as components/SportIcon.tsx (SPORT_KEY_ALIASES), keyed by the navigation's lowercase sport keys.
const SPORT_GLYPH = {
  basketball: 'Basketball',
  baseball: 'Baseball',
  hockey: 'Hockey',
  football: 'Football',
  soccer: 'Soccer',
  tennis: 'Tennis',
  mma: 'MMA',
  esports: 'Esports',
  all: 'All',
};

export default function SportIcon({ sport, size = 18, color = '#d4d4d8' }) {
  const glyph = SPORT_GLYPH[sport] || 'Trophy';
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {SPORT_ICON_PATHS[glyph].map((d, i) => <Path key={i} d={d} fill={color} />)}
    </Svg>
  );
}
