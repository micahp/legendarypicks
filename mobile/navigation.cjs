const PRODUCTION_ORIGIN = 'https://legendarypicks.xyz';

// Expo inlines EXPO_PUBLIC_* variables via direct property access. This value
// is a public origin, not a credential. Never infer it from the Metro URL.
const configured = process.env.EXPO_PUBLIC_LP_WEB_ORIGIN;

function resolveOrigin(value) {
  if (typeof value !== 'string') return null;
  // Exact HTTPS DNS origin, no credentials, query, fragment, path or port.
  const match = /^https:\/\/([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)\/?$/i.exec(value);
  if (!match || match[0] !== value || !match[1].includes('.') || match[1].split('.').some(part => !part || part.startsWith('-') || part.endsWith('-'))) return null;
  return 'https://' + match[1].toLowerCase();
}

const explicitOrigin = resolveOrigin(configured);
// Legacy web tools are optional. Invalid overrides fall back to the public site;
// native startup never depends on this setting.
const configError = configured && !explicitOrigin ? 'Invalid optional legacy web origin' : null;
const ORIGIN = explicitOrigin || PRODUCTION_ORIGIN;
const HOME = ORIGIN + '/';
const TRUSTED_ORIGINS = Object.freeze(ORIGIN === PRODUCTION_ORIGIN || ORIGIN === 'https://www.legendarypicks.xyz'
  ? [PRODUCTION_ORIGIN, 'https://www.legendarypicks.xyz'] : [ORIGIN]);
const trusted = new Set(TRUSTED_ORIGINS.map(origin => origin.slice('https://'.length)));

// Only first-party HTTPS pages stay inside the app. Do not treat an
// arbitrary suffix, non-default port, credentials or scheme as first-party.
function classifyUrl(value) {
  if (typeof value !== 'string' || /[\u0000-\u0020\u007f\\]/.test(value)) return 'block';
  const match = /^(https?):\/\/([^/?#]+)(?:[/?#]|$)/i.exec(value);
  if (!match || match[2].includes('@')) return 'block';
  const protocol = match[1].toLowerCase();
  const authority = match[2].toLowerCase();
  if (protocol === 'https' && trusted.has(authority)) return 'internal';
  return 'external';
}

function classifyNavigation({ url, isTopFrame }) {
  if (isTopFrame === false) {
    // Existing embedded video/audio must remain embedded, not open a browser.
    if (url === 'about:blank') return 'allow';
    return classifyUrl(url) === 'block' ? 'block' : 'allow';
  }
  const kind = classifyUrl(url);
  return kind === 'internal' ? 'allow' : kind;
}

module.exports = { HOME, ORIGIN, TRUSTED_ORIGINS, configError, resolveOrigin, classifyUrl, classifyNavigation };
