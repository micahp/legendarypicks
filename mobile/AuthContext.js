import React, { createContext, useContext, useEffect, useState, useSyncExternalStore } from 'react';
import { Alert, Pressable, Text, TextInput, View } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { requestJson, setAuthToken } from './apiClient.cjs';
import { createAuth } from './authSession.cjs';
import { themedSheet, useTint } from './themed';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [auth] = useState(() => createAuth({ storage: SecureStore, request: requestJson }));
  useEffect(() => { auth.init(); }, [auth]);
  // Prop history requests carry the session, so Pro bought on the web unlocks here too.
  useEffect(() => {
    setAuthToken(auth.getState().token);
    return auth.subscribe(state => setAuthToken(state.token));
  }, [auth]);
  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error('useAuth needs AuthProvider');
  const state = useSyncExternalStore(auth.subscribe, auth.getState);
  return { ...state, ...auth };
}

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

// The one sign-in form. Profile and the bracket both show it.
export function SignInForm({ prompt }) {
  const s = useStyles();
  const auth = useAuth();
  const [kind, setKind] = useState('email');
  const [value, setValue] = useState('');
  const [code, setCode] = useState('');
  const [challenge, setChallenge] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const run = async fn => {
    if (busy) return;
    setBusy(true); setNotice('');
    try { await fn(); } catch (e) { setNotice(e.message || 'Request failed.'); }
    finally { setBusy(false); }
  };
  const start = () => run(async () => {
    setChallenge(await auth.start(kind, value)); setCode(''); setNotice('Code sent.');
  });
  const verify = () => run(async () => {
    await auth.verify(kind, value, challenge, code);
    setChallenge(''); setCode(''); setValue('');
  });
  if (auth.status === 'loading') return <Text style={s.note}>Loading account…</Text>;
  if (auth.status === 'error') return <>
    <Text style={s.note}>{auth.error}</Text>
    <Action onPress={() => auth.retry()}>Try again</Action>
  </>;
  if (auth.status !== 'signedOut') return null;
  const message = notice || auth.error;
  return <>
    {!!message && <Text style={s.note} accessibilityLiveRegion="polite">{message}</Text>}
    {!!prompt && <Text style={s.note}>{prompt}</Text>}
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
  </>;
}

// The account card on Profile: sign in, or manage the signed-in account.
export function AccountPanel() {
  const s = useStyles();
  const auth = useAuth();
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  useEffect(() => { setName(auth.me?.name || ''); }, [auth.me?.name]);
  const run = async (fn, done) => {
    if (busy) return;
    setBusy(true); setNotice('');
    try { await fn(); if (done) setNotice(done); } catch (e) { setNotice(e.message || 'Request failed.'); }
    finally { setBusy(false); }
  };
  return <View style={s.card}>
    <Text style={s.title}>Account</Text>
    {auth.status !== 'signedIn' ? <SignInForm prompt="Sign in to save your brackets and picks to your account." /> : <>
      {!!notice && <Text style={s.note} accessibilityLiveRegion="polite">{notice}</Text>}
      <Text style={s.note}>Signed in as {auth.me.name}</Text>
      <Field value={name} onChangeText={setName} maxLength={40} placeholder="Display name" />
      <Action disabled={busy || !name.trim() || name.trim() === auth.me.name}
        onPress={() => run(() => auth.rename(name), 'Display name saved.')}>Save name</Action>
      <Action disabled={busy} onPress={() => run(() => auth.signOut())}>Sign out</Action>
      <Action disabled={busy} onPress={() => Alert.alert('Delete account?', 'Your entries and groups will be deleted.',
        [{ text: 'Cancel', style: 'cancel' }, { text: 'Delete', style: 'destructive', onPress: () => run(() => auth.signOut({ remove: true })) }])}>Delete account</Action>
    </>}
  </View>;
}

export const authStyles = themedSheet({
  card: { backgroundColor: '#18181b', borderRadius: 14, padding: 16, gap: 10 },
  title: { color: '#fafafa', fontWeight: '700', fontSize: 18 },
  note: { color: '#b5b5bf', fontSize: 14 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  field: { color: '#fafafa', backgroundColor: '#27272a', borderRadius: 8, padding: 12, minHeight: 44 },
  action: { backgroundColor: '#166534', borderRadius: 8, paddingHorizontal: 14, minHeight: 44, justifyContent: 'center' },
  actionText: { color: '#fff', fontWeight: '600' },
});
const useStyles = authStyles;
export { Action as AuthAction, Field as AuthField };
