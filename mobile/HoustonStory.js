import React, { useContext, useState } from 'react';
import { View, Pressable } from 'react-native';
import { T, Theme, Button } from './ui';
import { isHouston } from './houston.cjs';

export default function HoustonStory({ p, save, id, label, title, deck, children, art }) {
  const c = useContext(Theme);
  const [expanded, setExpanded] = useState(false);
  const saved = !!p[id];
  if (!saved && !isHouston(p)) return null;
  return (
    <View style={{backgroundColor:c.surface, borderRadius:18, overflow:'hidden'}}>
      <Pressable accessibilityRole="button" accessibilityState={{expanded}}
        onPress={() => setExpanded(!expanded)} style={{padding:18, gap:9}}>
        <T bold size={12} color={c.action}>HOUSTON  /  {label}</T>
        {art}
        <T bold size={24}>{title}</T>
        <T color={c.muted}>{deck}</T>
        <T bold color={c.action}>{expanded ? 'Close story  −' : 'Open story  +'}</T>
      </Pressable>
      {expanded && <View style={{gap:12, paddingHorizontal:18, paddingBottom:16}}>
        {children}
        <Button label={saved ? 'Saved on this device · Remove' : 'Save this story to Home'}
          selected={saved} onPress={() => save({[id]: !saved})} />
      </View>}
    </View>
  );
}
