import React, { useContext, useState, useMemo } from "react";
import {
  View,
  Modal,
  FlatList,
  Pressable,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  Keyboard,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import * as Location from "expo-location";
import {
  states,
  searchDirectory,
  stateCode,
  schoolFor,
  sports,
  colleges,
  fold,
} from "./directory.cjs";
import {
  T,
  Button,
  Icon,
  Search,
  Item,
  Theme,
  wrap,
  horizontal,
  content,
} from "./ui";
import SportIcon from "./SportIcon";

const steps = ["Places", "Schools", "Interests"];
const questions = [
  "Where are you from?",
  "Where did you go to school?",
  "What sports do you follow?",
];
const labels = { state: "Home state", city: "Hometown", school: "School" };
function Picker({ kind, state, select, close }) {
  const c = useContext(Theme),
    [query, set] = useState("");
  const rows = useMemo(
    () => searchDirectory(kind, query, state),
    [kind, state, query],
  );
  const placeholder = {
    state: "Search state or abbreviation",
    city: "Search cities in " + states[state],
    school: "Search university or mascot",
  }[kind];
  const choose = (item) => {
    Keyboard.dismiss();
    select(item);
    close();
  };
  return (
    <Modal visible onRequestClose={close} animationType="slide">
      <SafeAreaView style={{ flex: 1, backgroundColor: c.bg }}>
        <KeyboardAvoidingView
          behavior={Platform.OS === "ios" ? "padding" : undefined}
          style={{ flex: 1, paddingHorizontal: 20, gap: 12 }}
        >
          <View style={[horizontal, { justifyContent: "space-between" }]}>
            <T bold size={24}>
              {labels[kind]}
            </T>
            <Button plain label="Cancel" onPress={close} />
          </View>
          <Search
            autoFocus
            placeholder={placeholder}
            value={query}
            onChangeText={set}
            maxLength={100}
            returnKeyType="search"
            onSubmitEditing={() => {
              if (fold(query) && rows.length === 1) choose(rows[0]);
            }}
          />
          <FlatList
            key={query}
            data={rows}
            keyboardShouldPersistTaps="handled"
            initialNumToRender={9}
            keyExtractor={(x) => x.id}
            renderItem={({ item }) => (
              <Item
                title={item.name}
                subtitle={item.detail}
                onPress={() => choose(item)}
              />
            )}
            ListEmptyComponent={
              <View style={{ gap: 12 }}>
                <T>No matches. Try a different spelling.</T>
                {kind === "city" && !!fold(query) && !query.includes(",") && (
                  <Button
                    label={"Use “" + query.trim() + "” in " + state}
                    onPress={() => choose({ id: query.trim() })}
                  />
                )}
              </View>
            }
          />
        </KeyboardAvoidingView>
      </SafeAreaView>
    </Modal>
  );
}
function Field({ label, value, hint, onPress, disabled }) {
  const c = useContext(Theme);
  return (
    <View style={{ gap: 8 }}>
      <T bold size={15}>
        {label}
      </T>
      <Pressable
        accessibilityLabel={label}
        accessibilityRole="button"
        accessibilityState={{ disabled: !!disabled }}
        onPress={onPress}
        disabled={disabled}
        style={[
          horizontal,
          {
            borderRadius: 14,
            backgroundColor: c.surface,
            padding: 16,
            minHeight: 58,
          },
        ]}
      >
        <Icon name="search" color={c.muted} />
        <T style={{ flex: 1 }} size={17} color={value ? c.fg : c.muted}>
          {value || hint}
        </T>
        <Icon name="right" color={c.muted} size={16} />
      </Pressable>
    </View>
  );
}
function Place({ p, save, pick }) {
  const c = useContext(Theme),
    [busy, setBusy] = useState(false),
    [suggest, setSuggest] = useState(null),
    [error, setError] = useState("");
  async function locate() {
    setBusy(true);
    setError("");
    setSuggest(null);
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) {
        setError("Location is off. You can search by name.");
        return;
      }
      const { coords } = await Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.Low,
      });
      const [address] = await Location.reverseGeocodeAsync({
        latitude: coords.latitude,
        longitude: coords.longitude,
      });
      const code = stateCode(address?.region);
      if (!code || !address?.city || address.isoCountryCode !== "US")
        throw Error();
      setSuggest({ homeState: code, hometown: address.city });
    } catch {
      setError("Couldn’t find a U.S. city. Try searching by name.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <T color={c.muted} size={17}>
        Choose the state you call home, even if you live somewhere else today.
      </T>
      <Field
        label="Home state"
        value={states[p.homeState]}
        hint="Search all states"
        onPress={() => pick("state")}
      />
      <Field
        label="Hometown · Optional"
        disabled={!p.homeState}
        value={p.hometown && p.homeState ? p.hometown + ", " + p.homeState : ""}
        hint={
          p.homeState
            ? "Search cities in " + states[p.homeState]
            : "Choose a state first"
        }
        onPress={() => pick("city")}
      />
      {p.hometown ? (
        <Button
          plain
          label="Remove hometown"
          onPress={() => save({ hometown: "" })}
        />
      ) : null}
      <Button
        icon="pin"
        plain
        disabled={busy}
        label={busy ? "Finding your city…" : "Use current location"}
        onPress={locate}
      />
      {!!error && <T color={c.muted}>{error}</T>}
      {suggest && (
        <View style={{ gap: 8 }}>
          <T>
            Make {suggest.hometown}, {suggest.homeState} your home?
          </T>
          <View style={wrap}>
            <Button
              label="Use this city"
              onPress={() => {
                save(suggest);
                setSuggest(null);
              }}
            />
            <Button plain label="Dismiss" onPress={() => setSuggest(null)} />
          </View>
        </View>
      )}
    </>
  );
}
export default function Onboarding({ p, save, editing, done }) {
  const c = useContext(Theme),
    [kind, pick] = useState(null);
  const index = steps.indexOf(p.step);
  const selected = p.inputs.filter((a) => a.kind === "school");
  const next = () => (index === 2 ? done() : save({ step: steps[index + 1] }));
  const choose = (item) => {
    if (kind === "state")
      save({
        homeState: item.id,
        hometown: item.id === p.homeState ? p.hometown : "",
      });
    if (kind === "city") save({ hometown: item.id });
    if (kind === "school" && !selected.some((a) => a.schoolId === item.id))
      save({ inputs: [...p.inputs, schoolFor(item.id)] });
  };
  return (
    <ScrollView
      key={index}
      contentContainerStyle={[content, { flexGrow: 1 }]}
      keyboardShouldPersistTaps="handled"
    >
      <View style={[horizontal, { justifyContent: "space-between" }]}>
        {index > 0 ? (
          <Button
            label="Back"
            icon="back"
            plain
            onPress={() => save({ step: steps[index - 1] })}
          />
        ) : (
          <T color={c.action} bold>
            LEGENDARY PICKS
          </T>
        )}
        <Button
          plain
          label={editing ? "Done" : "Browse as guest"}
          onPress={done}
        />
      </View>
      <View style={{ gap: 14 }}>
        <View style={{ flexDirection: "row", gap: 6 }}>
          {steps.map((s, i) => (
            <View
              key={s}
              style={{
                height: 4,
                flex: 1,
                backgroundColor: i <= index ? c.brand : c.line,
                borderRadius: 3,
              }}
            />
          ))}
        </View>
        <T bold color={c.muted} size={13}>
          0{index + 1} / 03
        </T>
        <T size={36} bold accessibilityRole="header">
          {questions[index]}
        </T>
      </View>
      {index === 0 && <Place {...{ p, save, pick }} />}
      {index === 1 && (
        <>
          <T color={c.muted} size={17}>
            Find your school’s scores and follow former players in the pros.
          </T>
          {selected.map((a) => (
            <Item
              key={a.id}
              title={a.name}
              subtitle={[
                colleges[a.schoolId]?.[2],
                a.city,
                a.state,
                !colleges[a.schoolId] &&
                  a.schoolId !== "0" &&
                  "Sports coverage unavailable",
              ]
                .filter(Boolean)
                .join(" · ")}
              trailing={
                <Button
                  plain
                  label="Remove"
                  onPress={() =>
                    save({ inputs: p.inputs.filter((x) => x.id !== a.id) })
                  }
                />
              }
            />
          ))}
          <Field
            label={
              selected.length ? "Add another school" : "Alma mater · Optional"
            }
            hint="Search university or mascot"
            onPress={() => pick("school")}
          />
        </>
      )}
      {index === 2 && (
        <>
          <T color={c.muted} size={17}>
            Your favorites appear first. Change them anytime in Profile.
          </T>
          <View style={wrap}>
            {Object.keys(sports).map((s) => {
              const yes = p.sports.includes(s);
              return (
                <Button
                  key={s}
                  label={s}
                  selected={yes}
                  leading={(ink) => <SportIcon sport={s} size={18} color={ink} />}
                  style={{ minHeight: 52 }}
                  onPress={() =>
                    save({
                      sports: yes
                        ? p.sports.filter((x) => x !== s)
                        : [...p.sports, s],
                    })
                  }
                />
              );
            })}
          </View>
        </>
      )}
      <View style={{ flex: 1 }} />
      <Button
        primary
        label={
          index === 2
            ? "Enter my sports world"
            : index === 1 && !selected.length
              ? "Skip"
              : "Continue"
        }
        onPress={next}
        disabled={index === 0 && !p.homeState}
      />
      {kind && (
        <Picker
          kind={kind}
          state={p.homeState}
          select={choose}
          close={() => pick(null)}
        />
      )}
    </ScrollView>
  );
}
