import React, { useContext, useState } from 'react';
import { View } from 'react-native';
import { Image } from 'expo-image';
import assets from './assets/team-logos/assets';
import { logoBackground, resolveTeamLogo } from './teamLogos.cjs';
import { Theme } from './ui';

export default function TeamLogo({ league, team, size = 24 }) {
  const [failed, setFailed] = useState(null);
  const theme = useContext(Theme);
  const logo = resolveTeamLogo(league, team);
  const key = logo?.asset || logo?.uri;
  if (!key || failed === key) return null;

  const backgroundColor = logoBackground(logo.asset, theme?.dark);
  const edge = backgroundColor ? size - 4 : size;
  const image = (
    <Image
      accessible={false}
      accessibilityElementsHidden
      importantForAccessibility="no"
      source={logo.asset ? assets[logo.asset] : { uri: logo.uri }}
      recyclingKey={key}
      contentFit="contain"
      cachePolicy="disk"
      onError={() => setFailed(key)}
      style={{ width: edge, height: edge, flexShrink: 0 }}
    />
  );
  if (!backgroundColor) return image;
  return (
    <View style={{ backgroundColor, padding: 2, borderRadius: 4, flexShrink: 0 }}>
      {image}
    </View>
  );
}
