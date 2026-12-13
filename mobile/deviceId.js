import AsyncStorage from '@react-native-async-storage/async-storage';

// Same key the website uses for its device identity. Picks are keyed to this
// ID on the server, so it has to survive app restarts.
const KEY = 'lp_device_id';
let cached = null;

export function randomId() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, character => {
    const value = Math.random() * 16 | 0;
    return (character === 'x' ? value : (value & 0x3) | 0x8).toString(16);
  });
}

export async function getDeviceId() {
  if (cached) return cached;
  let id = await AsyncStorage.getItem(KEY);
  if (!id) {
    id = randomId();
    await AsyncStorage.setItem(KEY, id);
  }
  cached = id;
  return id;
}
