import React from 'react';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

// Line icons for the tab bar and the Home header. 24px grid, stroke only.
export default function TabIcon({ name, color = '#a1a1aa', size = 24 }) {
  const stroke = { stroke: color, strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', fill: 'none' };
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" accessibilityElementsHidden importantForAccessibility="no">
      {name === 'home' && <Path {...stroke} d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z" />}
      {name === 'scores' && <>
        <Rect {...stroke} x="3.5" y="5" width="17" height="14" rx="2.5" />
        <Path {...stroke} d="M12 5v14M3.5 12h5M15.5 12h5" />
      </>}
      {name === 'play' && <>
        <Path {...stroke} d="M8 4h8v5a4 4 0 0 1-8 0z" />
        <Path {...stroke} d="M8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13v4M9 20h6M10 17h4" />
      </>}
      {name === 'props' && <Path {...stroke} d="M4 20V11M10 20V5M16 20v-7M21 20H3" />}
      {name === 'explore' && <>
        <Circle {...stroke} cx="12" cy="12" r="8.5" />
        <Path {...stroke} d="m15.5 8.5-2 5-5 2 2-5z" />
      </>}
      {name === 'profile' && <>
        <Circle {...stroke} cx="12" cy="8.5" r="3.5" />
        <Path {...stroke} d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" />
      </>}
      {name === 'search' && <>
        <Circle {...stroke} cx="11" cy="11" r="6.5" />
        <Path {...stroke} d="m16 16 4 4" />
      </>}
    </Svg>
  );
}
