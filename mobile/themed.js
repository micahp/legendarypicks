import { useContext } from 'react';
import { StyleSheet } from 'react-native';
import { Theme } from './ui';
import { lightColor, lightStyles } from './themeColors.cjs';

// Like StyleSheet.create, but returns a hook that follows the light or dark theme.
export function themedSheet(styles) {
  const dark = StyleSheet.create(styles);
  const light = StyleSheet.create(lightStyles(styles));
  return () => useContext(Theme).dark ? dark : light;
}

const same = color => color;
const lighten = (color, role = 'ink') => lightColor(color, role);
// For a colour passed as a prop. role: 'ink', 'fill' or 'line'.
export const useTint = () => useContext(Theme).dark ? same : lighten;
