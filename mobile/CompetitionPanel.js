import React, { useEffect, useRef, useState } from 'react';
import { Alert, Pressable, Share, Text, View } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import * as Notifications from 'expo-notifications';
import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { PUSH_KEY } from './authSession.cjs';
import { useAuth, SignInForm, AuthAction as Action, AuthField as Field, authStyles } from './AuthContext';

export default function CompetitionPanel({ tournamentId, teams, picks, setPicks, complete, locked }) {
  const s = useStyles();
  const auth = useAuth();
  const { status, me } = auth;
  const signedIn = status === 'signedIn';
  const api = auth.call;
  const [name, setName] = useState('');
  const [groups, setGroups] = useState([]);
  const [group, setGroup] = useState('');
  const [groupName, setGroupName] = useState('');
  const [invite, setInvite] = useState('');
  const [board, setBoard] = useState(null);
  const [expanded, setExpanded] = useState(null);
  const [saved, setSaved] = useState(null);
  const [bracketReady, setBracketReady] = useState(false);
  const [bracketTry, setBracketTry] = useState(0);
  const [bracketFailed, setBracketFailed] = useState(false);
  const [pushToken, setPushToken] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const wasSignedIn = useRef(false);

  useEffect(() => { setName(me?.name || ''); }, [me?.name]);

  // The account comes from the shared session. A bracket failure shows its own
  // error and retry, and never hides the account.
  useEffect(() => {
    if (!signedIn) {
      setGroups([]); setBoard(null); setSaved(null); setBracketReady(false); setPushToken(null);
      if (wasSignedIn.current) setPicks({});
      wasSignedIn.current = false;
      return;
    }
    wasSignedIn.current = true;
    let live = true;
    setBracketReady(false); setBracketFailed(false);
    (async () => {
      try {
        const bracket = await api('/bracket');
        const localPush = await SecureStore.getItemAsync(PUSH_KEY).catch(() => null);
        if (!live) return;
        setPushToken(localPush);
        setGroups(bracket.groups); setGroup('');
        setSaved(bracket.picks);
        if (bracket.picks) setPicks(bracket.picks);
        setBracketReady(true);
      } catch (e) {
        if (live && e.status !== 401) setBracketFailed(true);
        if (live && e.status !== 401) setNotice('Could not load your bracket. ' + (e.message || ''));
      }
    })();
    return () => { live = false; };
  }, [signedIn, me?.id, tournamentId, bracketTry]);

  useEffect(() => {
    if (!signedIn || !bracketReady) return;
    let live = true;
    const load = () => api('/leaderboard' + (group ? '?group=' + encodeURIComponent(group) : ''))
      .then(b => { if (live) setBoard(b); })
      .catch(e => { if (live) { setBoard(null); setNotice(e.message); } });
    setBoard(null); load();
    const timer = setInterval(load, 30000);
    return () => { live = false; clearInterval(timer); };
  }, [signedIn, bracketReady, group, saved, tournamentId]);

  const run = async fn => {
    if (busy) return;
    setBusy(true); setNotice('');
    try { await fn(); } catch (e) { setNotice(e.message || 'Request failed.'); }
    finally { setBusy(false); }
  };
  const signOut = (remove = false) => run(() => auth.signOut({ remove }));
  const toggleNotifications = () => run(async () => {
    if (pushToken) {
      await api('/push', 'DELETE', { token: pushToken });
      await SecureStore.deleteItemAsync(PUSH_KEY);
      setPushToken(null);
      return;
    }
    const projectId = Constants.easConfig?.projectId || Constants.expoConfig?.extra?.eas?.projectId;
    if (!projectId) throw new Error('Push notifications require a configured app build.');
    if (Platform.OS === 'android') {
      await Notifications.setNotificationChannelAsync('competitions', { name: 'Competitions', importance: Notifications.AndroidImportance.DEFAULT });
    }
    const permission = await Notifications.requestPermissionsAsync();
    if (permission.status !== 'granted') throw new Error('Notification permission was not granted.');
    const result = await Notifications.getExpoPushTokenAsync({ projectId });
    await api('/push', 'PUT', { token: result.data });
    await SecureStore.setItemAsync(PUSH_KEY, result.data);
    setPushToken(result.data);
  });
  const saveName = () => run(async () => {
    await auth.rename(name); setNotice('Display name saved.');
  });
  const submit = () => run(async () => {
    await api('/bracket', 'PUT', { picks });
    setSaved({ ...picks }); setNotice('Bracket saved to your account.');
  });
  const refreshGroups = async () => {
    const r = await api('/bracket'); setGroups(r.groups);
  };
  const create = () => run(async () => {
    const r = await api('/groups', 'POST', { name: groupName.trim() });
    setGroupName(''); await refreshGroups(); setGroup(r.id);
    await Share.share({ message: 'Join my Legendary Picks bracket group. Invitation code: ' + r.invite });
  });
  const join = () => run(async () => {
    const r = await api('/groups/join', 'POST', { token: invite.trim() });
    setInvite(''); await refreshGroups(); setGroup(r.id); setNotice('Group joined.');
  });
  const share = gid => run(async () => {
    const r = await api('/groups/' + encodeURIComponent(gid) + '/invite', 'POST');
    await Share.share({ message: 'Join my Legendary Picks bracket group. Invitation code: ' + r.invite });
    setNotice('A new invitation was created. Previous codes no longer work.');
  });

  return <View style={s.card}>
    <Text style={s.title}>Compete</Text>
    {!!notice && <Text style={s.note} accessibilityLiveRegion="polite">{notice}</Text>}
    {!signedIn ? <SignInForm prompt="Sign in to save your bracket and join private groups." /> : <>
      <Text style={s.note}>Signed in as {me.name}</Text>
      {bracketFailed && <Action disabled={busy} onPress={() => { setNotice(''); setBracketTry(n => n + 1); }}>Reload bracket</Action>}
      <Field value={name} onChangeText={setName} maxLength={40} placeholder="Display name" />
      <Action disabled={busy || !name.trim() || name.trim() === me.name} onPress={saveName}>Save name</Action>
      {!locked && <Action disabled={busy || !bracketReady || !complete || me.name === 'Player'} onPress={submit}>
        {saved ? 'Update bracket' : 'Submit bracket'}</Action>}
      {saved && <Text style={s.note}>Your account has a submitted bracket.</Text>}
      <Text style={s.title}>Private groups</Text>
      <Field value={groupName} onChangeText={setGroupName} maxLength={60} placeholder="Group name" />
      <Action disabled={busy || !groupName.trim()} onPress={create}>Create and share group</Action>
      <Field value={invite} onChangeText={setInvite} autoCapitalize="none" placeholder="Invitation code" />
      <Action disabled={busy || !invite.trim()} onPress={join}>Join group</Action>
      <Text style={s.title}>Leaderboard</Text>
      <View style={s.row}>
        <Action disabled={busy || !group} onPress={() => setGroup('')}>Global</Action>
        {groups.map(g => <Action key={g.id} disabled={busy || group === g.id} onPress={() => setGroup(g.id)}>{g.name}</Action>)}
      </View>
      {groups.filter(g => g.id === group && g.owner === me.id).map(g =>
        <Action key={g.id} disabled={busy} onPress={() => share(g.id)}>Share new invitation</Action>)}
      {board && <>
        <Text style={s.note}>{board.locked ? 'Picks revealed' : 'Picks hidden until lock'}</Text>
        {board.standings.map(row => <View key={row.id} style={s.row}>
          <Pressable accessibilityRole="button" disabled={!board.locked || !row.picks}
            onPress={() => setExpanded(expanded === row.id ? null : row.id)}>
            <Text style={s.note}>{row.rank}. {row.name}{row.id === me.id ? ' (you)' : ''} · {row.score} pts</Text>
          </Pressable>
          {expanded === row.id && board.locked && row.picks && Object.entries(row.picks).map(([game, id]) =>
            <Text key={game} style={s.note}>{game}: {teams.find(t => t.id === id)?.name || id}</Text>)}
        </View>)}
      </>}
      <Action disabled={busy} onPress={toggleNotifications}>{pushToken ? 'Disable notifications' : 'Enable competition notifications'}</Action>
      <Action disabled={busy} onPress={() => signOut()}>Sign out</Action>
      <Action disabled={busy} onPress={() => Alert.alert('Delete account?', 'Your entries and groups will be deleted.',
        [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: () => signOut(true) }])}>Delete account</Action>
    </>}
  </View>;
}

const useStyles = authStyles;
