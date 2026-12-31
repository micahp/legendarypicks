import React, { createContext, useContext, useState } from "react";
import { View, Text, Modal, Pressable, ScrollView, TextInput } from "react-native";
import Svg, { Path } from "react-native-svg";

export const HomeSurface = createContext(false);
export const Theme = createContext(null);
export function palette(dark) {
  return dark
    ? {
        dark,
        bg: "#0F0F11",
        fg: "#E5E5E5",
        muted: "#ADB4BF",
        line: "#303034",
        surface: "#18181B",
        brand: "#22C55E",
        action: "#22C55E",
        on: "#0F0F11",
        tint: "#123225",
        live: "#FF7196",
      }
    : {
        dark,
        bg: "#FFFFFF",
        fg: "#0B0B0C",
        muted: "#535D6C",
        line: "#E3E3E6",
        surface: "#F5F6F8",
        brand: "#1677FF",
        action: "#0959C8",
        on: "#FFFFFF",
        tint: "#EAF2FF",
        live: "#B01838",
      };
}
export const horizontal = {
  flexDirection: "row",
  alignItems: "center",
  gap: 10,
};
export const wrap = { ...horizontal, flexWrap: "wrap" };
export const content = {
  paddingHorizontal: 20,
  paddingTop: 10,
  gap: 20,
  paddingBottom: 48,
};
export function T({
  children,
  size = 16,
  bold = false,
  color,
  style,
  ...props
}) {
  const c = useContext(Theme);
  return (
    <Text
      {...props}
      style={[
        {
          color: color || c.fg,
          fontSize: size,
          fontWeight: bold ? "800" : "400",
          letterSpacing: size >= 29 ? -1 : 0,
        },
        style,
      ]}
    >
      {children}
    </Text>
  );
}
const icons = {
  Home: "M3 10L12 3L21 10V21H15V14H9V21H3Z",
  Scores: "M3 5H21V19H3Z M12 5V19 M7 10V14 M16 10H18V12H16V14H18",
  Props: "M4 20V13M12 20V4M20 20V9",
  Play: "M8 3H16V9Q16 15 12 15Q8 15 8 9Z M8 5H3Q3 12 9 12M16 5H21Q21 12 15 12M12 15V21M7 21H17",
  Profile: "M8 7A4 4 0 1 0 16 7A4 4 0 1 0 8 7M4 21Q4 14 12 14Q20 14 20 21",
  More: "M5 11A1 1 0 1 0 5 13A1 1 0 1 0 5 11M12 11A1 1 0 1 0 12 13A1 1 0 1 0 12 11M19 11A1 1 0 1 0 19 13A1 1 0 1 0 19 11",
  search: "M17 10A7 7 0 1 0 3 10A7 7 0 1 0 17 10M15 15L21 21",
  right: "M9 5L16 12L9 19",
  down: "M5 9L12 16L19 9",
  back: "M15 5L8 12L15 19",
  pin: "M4 10A8 8 0 0 1 20 10Q20 15 12 22Q4 15 4 10M15 10A3 3 0 1 1 9 10A3 3 0 1 1 15 10",
  school: "M2 9L12 4L22 9L12 14ZM6 11V17Q12 21 18 17V11M22 9V16",
  check: "M4 12L10 18L20 6",
  edit: "M3 7H9M15 7H21M3 17H13M19 17H21M9 7A3 3 0 1 0 15 7A3 3 0 1 0 9 7M13 17A3 3 0 1 0 19 17A3 3 0 1 0 13 17",
};
export function Icon({ name, color, size = 21 }) {
  const c = useContext(Theme);
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      <Path
        d={icons[name]}
        fill="none"
        stroke={color || c.action}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}
export function Button({
  label,
  onPress,
  primary = false,
  plain = false,
  icon,
  selected,
  disabled = false,
  style,
  leading,
}) {
  const c = useContext(Theme),
    ink = primary ? c.on : plain || selected ? c.action : c.fg;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected, disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        horizontal,
        {
          minHeight: primary ? 54 : 44,
          justifyContent: "center",
          paddingHorizontal: plain ? 0 : 15,
          paddingVertical: 9,
          borderRadius: 28,
          backgroundColor: primary
            ? c.action
            : plain
              ? "transparent"
              : selected
                ? c.tint
                : c.surface,
          opacity: disabled ? 0.45 : pressed ? 0.7 : 1,
        },
        style,
      ]}
    >
      {(icon || selected) && (
        <Icon name={icon || "check"} color={ink} size={18} />
      )}
      {/* Optional mark before the label, drawn in the label's colour: leading(ink). */}
      {leading ? leading(ink) : null}
      <T bold size={primary ? 17 : 15} style={{ flexShrink: 1 }} color={ink}>
        {label}
      </T>
    </Pressable>
  );
}
export function Item({ title, subtitle, onPress, leading, trailing }) {
  const c = useContext(Theme);
  const home = useContext(HomeSurface);
  const Container = onPress ? Pressable : View;
  return (
    <Container
      onPress={onPress}
      accessibilityRole={onPress ? "button" : undefined}
      style={[
        horizontal,
        {
          borderTopWidth: home ? 0 : 1,
          borderColor: c.line,
          paddingVertical: 14,
          minHeight: 52,
        },
      ]}
    >
      {leading}
      <View style={{ flex: 1, gap: 4 }}>
        <T bold>{title}</T>
        {!!subtitle && (
          <T color={c.muted} size={14}>
            {subtitle}
          </T>
        )}
      </View>
      {trailing || (onPress && <Icon name="right" size={16} color={c.muted} />)}
    </Container>
  );
}
export function Search({ placeholder, value, onChangeText, ...props }) {
  const c = useContext(Theme);
  return (
    <View
      style={[
        horizontal,
        { paddingHorizontal: 14, backgroundColor: c.surface, borderRadius: 14 },
      ]}
    >
      <Icon name="search" color={c.muted} />
      <TextInput
        accessibilityLabel={placeholder}
        placeholder={placeholder}
        autoCorrect={false}
        placeholderTextColor={c.muted}
        style={{ color: c.fg, fontSize: 17, flex: 1, minHeight: 52 }}
        value={value}
        onChangeText={onChangeText}
        {...props}
      />
      {!!value && (
        <Button label="Clear" plain onPress={() => onChangeText("")} />
      )}
    </View>
  );
}
export function Dropdown({ label, options, value, choose }) {
  const c = useContext(Theme);
  const [open, setOpen] = useState(false);
  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label + ", " + value}
        onPress={() => setOpen(true)}
        style={[
          horizontal,
          { alignSelf: "flex-start", gap: 8, minHeight: 44, paddingHorizontal: 15, borderRadius: 12, backgroundColor: c.surface },
        ]}
      >
        <T size={15} bold>
          {value}
        </T>
        <Icon name="down" size={16} color={c.muted} />
      </Pressable>
      <Modal visible={open} animationType="fade" transparent onRequestClose={() => setOpen(false)}>
        <Pressable
          accessibilityLabel={"Close " + label}
          onPress={() => setOpen(false)}
          style={{ flex: 1, justifyContent: "center", padding: 40, backgroundColor: "rgba(0,0,0,0.5)" }}
        >
          <View
            accessibilityViewIsModal
            style={{ maxHeight: "70%", paddingHorizontal: 20, paddingVertical: 12, borderRadius: 20, backgroundColor: c.bg }}
          >
            <T size={20} bold accessibilityRole="header" style={{ paddingVertical: 8 }}>
              {label}
            </T>
            <ScrollView style={{ flexGrow: 0 }}>
              {options.map((option) => (
                <Pressable
                  key={option}
                  accessibilityRole="button"
                  accessibilityState={{ selected: option === value }}
                  onPress={() => {
                    setOpen(false);
                    choose(option);
                  }}
                  style={[horizontal, { justifyContent: "space-between", minHeight: 48, borderTopWidth: 1, borderColor: c.line }]}
                >
                  <T bold color={option === value ? c.action : c.fg}>
                    {option}
                  </T>
                  {option === value && <Icon name="check" size={18} />}
                </Pressable>
              ))}
            </ScrollView>
          </View>
        </Pressable>
      </Modal>
    </>
  );
}
export function Segments({ options, value, choose }) {
  const c = useContext(Theme);
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      contentContainerStyle={{ gap: 20 }}
    >
      {options.map((o) => (
        <Pressable
          key={o}
          onPress={() => choose(o)}
          accessibilityRole="tab"
          accessibilityState={{ selected: o === value }}
          style={{
            justifyContent: "center",
            minHeight: 46,
            borderBottomWidth: 3,
            borderColor: o === value ? c.brand : "transparent",
          }}
        >
          <T size={15} bold color={o === value ? c.action : c.muted}>
            {o}
          </T>
        </Pressable>
      ))}
    </ScrollView>
  );
}
