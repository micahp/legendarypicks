const HOME = 'https://legendarypicks.xyz/';
const trusted = new Set(['legendarypicks.xyz', 'www.legendarypicks.xyz']);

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

module.exports = { HOME, classifyUrl, classifyNavigation };
