import React from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import Mobile from "./Mobile";

export default function App() {
  return (
    <SafeAreaProvider>
      <Mobile />
    </SafeAreaProvider>
  );
}
