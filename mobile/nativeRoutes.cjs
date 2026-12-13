// Which website URLs the app should draw with its own screens instead of the WebView.
const LP_ORIGIN = 'https://legendarypicks.xyz';

function parseLp(url) {
  try {
    const parsed = new URL(url, LP_ORIGIN);
    return parsed.origin === LP_ORIGIN ? parsed : null;
  } catch {
    return null;
  }
}

// '/leagues/ufc?tab=predict' -> 'predict', '/leagues/ufc?tab=optimizer' -> 'optimizer', else null.
function ufcTabFor(url) {
  const parsed = parseLp(url);
  if (!parsed || parsed.pathname !== '/leagues/ufc') return null;
  const tab = parsed.searchParams.get('tab');
  return tab === 'predict' || tab === 'optimizer' ? tab : null;
}

// '/brackets' (the CFB Bracket Challenge hub). '/brackets/cfp-2026' and other paths stay on the web.
function isNativeBracket(url) {
  const parsed = parseLp(url);
  return !!parsed && parsed.pathname === '/brackets';
}

module.exports = { ufcTabFor, isNativeBracket };
