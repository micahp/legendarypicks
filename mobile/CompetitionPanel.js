import React, { useEffect, useState } from 'react';
import { Alert, Pressable, Share, Text, TextInput, View } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import * as Notifications from 'expo-notifications';
import Constants from 'expo-constants';
import { Platform } from 'react-native';
import { requestJson } from './apiClient.cjs';
import { themedSheet, useTint } from './themed';

const SESSION = 'lp_competition_session';
const BASE = '/compete';

function Action({ children, onPress, disabled }) {
  const s = useStyles();
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress}
    style={[s.action, disabled && { opacity: 0.45 }]}><Text style={s.actionText}>{children}</Text></Pressable>;
}
function Field(props) {
  const s = useStyles();
  const tint = useTint();
  return <TextInput placeholderTextColor={tint('#92929c')} style={s.field} {...props} />;
}

export default function CompetitionPanel({ tournamentId, teams, picks, setPicks, complete, locked }) {
  const s = useStyles();
  const [token, setToken] = useState(null);
  const [ready, setReady] = useState(false);
  const [me, setMe] = useState(null);
  const [kind, setKind] = useState('email');
  const [value, setValue] = useState('');
  const [code, setCode] = useState('');
  const [challenge, setChallenge] = useState('');
  const [name, setName] = useState('');
  const [groups, setGroups] = useState([]);
  const [group, setGroup] = useState('');
  const [groupName, setGroupName] = useState('');
  const [invite, setInvite] = useState('');
  const [board, setBoard] = useState(null);
  const [expanded, setExpanded] = useState(null);
  const [saved, setSaved] = useState(null);
  const [pushToken, setPushToken] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const api = (path, method = 'GET', body, session = token) =>
    requestJson(BASE + path, { method, body, headers: session ? { Authorization: 'Bearer ' + session } : {} });

  useEffect(() => {
    let live = true;
    SecureStore.getItemAsync(SESSION).then(t => { if (live) setToken(t); })
      .catch(() => { if (live) setNotice('Secure session storage is unavailable.'); })
      .finally(() => { if (live) setReady(true); });
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!token) { setMe(null); setGroups([]); setBoard(null); setSaved(null); return; }
    let live = true;
    (async () => {
      try {
        const account = await api('/me', 'GET', undefined, token);
        const bracket = await api('/bracket', 'GET', undefined, token);
        if (!live) return;
        const localPush = await SecureStore.getItemAsync('lp_push_token').catch(() => null);
        if (!live) return;
        setPushToken(localPush);
        setMe(account); setName(account.name); setGroups(bracket.groups); setGroup('');
        setSaved(bracket.picks);
        if (bracket.picks) setPicks(bracket.picks);
      } catch (e) {
        if (!live) return;
        if (e.status === 401) {
          await SecureStore.deleteItemAsync(SESSION).catch(() => {});
          setToken(null); setNotice('Session expired. Sign in again.');
        } else setNotice(e.message);
      }
    })();
    return () => { live = false; };
  }, [token, tournamentId]);

  useEffect(() => {
    if (!token || !me) return;
    let live = true;
    const load = () => api('/leaderboard' + (group ? '?group=' + encodeURIComponent(group) : ''))
      .then(b => { if (live) setBoard(b); })
      .catch(e => { if (live) { setBoard(null); setNotice(e.message); } });
    setBoard(null); load();
    const timer = setInterval(load, 30000);
    return () => { live = false; clearInterval(timer); };
  }, [token, me, group, saved, tournamentId]);

  const run = async fn => {
    if (busy) return;
    setBusy(true); setNotice('');
    try { await fn(); } catch (e) { setNotice(e.message || 'Request failed.'); }
    finally { setBusy(false); }
  };
  const start = () => run(async () => {
    const r = await api('/auth/start', 'POST', { kind, value: value.trim() }, null);
    setChallenge(r.challenge); setCode(''); setNotice('Code sent.');
  });
  const verify = () => run(async () => {
    const r = await api('/auth/verify', 'POST', { kind, value: value.trim(), challenge, code }, null);
    await SecureStore.setItemAsync(SESSION, r.token);
    setToken(r.token); setChallenge(''); setCode(''); setValue('');
  });
  const signOut = (remove = false) => run(async () => {
    if (pushToken && !remove) await api('/push', 'DELETE', { token: pushToken });
    await api(remove ? '/me' : '/auth/logout', remove ? 'DELETE' : 'POST');
    await SecureStore.deleteItemAsync(SESSION);
    await SecureStore.deleteItemAsync('lp_push_token').catch(() => {});
    setPushToken(null); setToken(null); setMe(null); setSaved(null); setGroups([]); setGroup(''); setBoard(null);
    setPicks({});
    setNotice(remove ? 'Account deleted.' : 'Signed out.');
  });
  const toggleNotifications = () => run(async () => {
    if (pushToken) {
      await api('/push', 'DELETE', { token: pushToken });
      await SecureStore.deleteItemAsync('lp_push_token');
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
    await SecureStore.setItemAsync('lp_push_token', result.data);
    setPushToken(result.data);
  });
  const saveName = () => run(async () => {
    const r = await api('/me', 'PATCH', { name: name.trim() });
    setMe(old => ({ ...old, name: r.name })); setNotice('Display name saved.');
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
    {!ready ? <Text style={s.note}>Loading account…</Text> : !token ? <>
      <Text style={s.note}>Sign in to save your bracket and join private groups.</Text>
      <View style={s.row}>
        {['email', 'phone'].map(k => <Action key={k} disabled={busy || !!challenge || kind === k}
          onPress={() => { setKind(k); setValue(''); }}>{k === 'email' ? 'Email' : 'Phone'}</Action>)}
      </View>
      <Field value={value} onChangeText={setValue} autoCapitalize="none" editable={!challenge}
        keyboardType={kind === 'email' ? 'email-address' : 'phone-pad'}
        placeholder={kind === 'email' ? 'Email address' : '+1 phone number'} />
      {challenge ? <>
        <Field value={code} onChangeText={v => setCode(v.replace(/\D/g, '').slice(0, 6))}
          keyboardType="number-pad" textContentType="oneTimeCode" placeholder="6-digit code" />
        <Action disabled={busy || code.length !== 6} onPress={verify}>Verify code</Action>
        <Action disabled={busy} onPress={() => { setChallenge(''); setCode(''); }}>Request another code</Action>
      </> : <Action disabled={busy || !value.trim()} onPress={start}>Send code</Action>}
    </> : !me ? <Action disabled={busy} onPress={() => signOut()}>Sign out</Action> : <>
      <Field value={name} onChangeText={setName} maxLength={40} placeholder="Display name" />
      <Action disabled={busy || !name.trim() || name.trim() === me.name} onPress={saveName}>Save name</Action>
      {!locked && <Action disabled={busy || !complete || me.name === 'Player'} onPress={submit}>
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

const useStyles = themedSheet({
  card: { backgroundColor: '#18181b', borderRadius: 14, padding: 16, gap: 10 },
  title: { color: '#fafafa', fontWeight: '700', fontSize: 18 },
  note: { color: '#b5b5bf', fontSize: 14 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  field: { color: '#fafafa', backgroundColor: '#27272a', borderRadius: 8, padding: 12, minHeight: 44 },
  action: { backgroundColor: '#166534', borderRadius: 8, paddingHorizontal: 14, minHeight: 44, justifyContent: 'center' },
  actionText: { color: '#fff', fontWeight: '600' },
});
