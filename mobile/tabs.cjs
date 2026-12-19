const { HOME, TRUSTED_ORIGINS, classifyUrl } = require('./navigation.cjs');

const TABS = [
  { id: 'home', label: 'Home', icon: '⌂', path: '/' },
  { id: 'scores', label: 'Scores', icon: '▥', path: '/scores' },
  { id: 'props', label: 'Props', icon: '◎', path: '/props' },
  { id: 'news', label: 'News', icon: '▤', path: '/news' },
  { id: 'more', label: 'More', icon: '•••' },
];

const MORE = [
  { label: 'Predict', description: 'Matchup predictions and models', path: '/predict' },
  { label: 'Esports', description: 'Matches, players and competitions', path: '/esports' },
  { label: 'PWHL', description: 'Standings and team rosters', path: '/leagues/pwhl' },
  { label: 'Brackets', description: 'Tournament and playoff brackets', path: '/brackets' },
];

function pathOf(url) {
  if (classifyUrl(url) !== 'internal') return null;
  const path = url.replace(/^https:\/\/[^/?#]+/i, '').split(/[?#]/)[0];
  return path.replace(/\/+$/, '') || '/';
}

function tabForUrl(url) {
  const path = pathOf(url);
  if (!path) return null;
  if (path === '/') return 'home';
  if (/^\/(scores|game)(\/|$)/.test(path)) return 'scores';
  if (/^\/news(\/|$)/.test(path)) return 'news';
  if (/^\/props(\/|$)/.test(path)) return 'props';
  if (MORE.some(item => path === item.path || path.startsWith(item.path + '/'))) return 'more';
  return 'explore';
}

function isRoot(url) {
  const path = pathOf(url);
  return [...TABS, ...MORE].some(item => item.path === path);
}

// Only fixed, shipped destinations can be requested by native navigation.
function destination(path) {
  const known = [...TABS, ...MORE].some(item => item.path && item.path === path);
  const detail = typeof path === 'string' && (/^\/player\/[A-Za-z0-9_.%-]+$/.test(path) ||
    /^\/game\/(nba|nfl|ncaaf|nhl|ufc)\/[A-Za-z0-9_.%-]+$/.test(path) ||
    /^\/leagues\/ufc\?tab=(predict|optimizer)$/.test(path));
  return known || detail ? HOME.replace(/\/$/, '') + path : null;
}

// The first document request enables a persistent mode in the shared layout.
// Later reloads read localStorage, and client-side navigation keeps the mode.
// This bridge only reports SPA route changes to the native tabs.
const SHELL_SCRIPT = String.raw`(function () {
  if (window.top !== window || ${JSON.stringify(TRUSTED_ORIGINS)}.indexOf(location.origin) === -1) return;
  function report() {
    try { if (window.ReactNativeWebView) window.ReactNativeWebView.postMessage(JSON.stringify({type:'lp-route',url:location.href})); } catch (_) {}
  }
  if (!window.__lpNativeShellInstalled) {
    window.__lpNativeShellInstalled = true;
    ['pushState','replaceState'].forEach(function (name) {
      var original = history[name];
      history[name] = function () {
        var result = original.apply(this, arguments);
        report();
        return result;
      };
    });
    window.addEventListener('popstate', report);
    window.addEventListener('hashchange', report);
    document.addEventListener('DOMContentLoaded', report, {once:true});
  }
  report();
})(); true;`;

// The web page can report route state, but cannot trigger native actions.
function readRouteMessage(event) {
  if (!event || classifyUrl(event.url) !== 'internal' || typeof event.data !== 'string' || event.data.length > 8192) return null;
  try {
    const message = JSON.parse(event.data);
    return message.type === 'lp-route' && classifyUrl(message.url) === 'internal' ? message.url : null;
  } catch (_) { return null; }
}

function navigationScript(path) {
  const target = destination(path);
  if (!target) return null;
  return '(function(){if(window.top!==window||' + JSON.stringify(TRUSTED_ORIGINS) + '.indexOf(location.origin)===-1)return;' +
    'var path=' + JSON.stringify(path) + ';var a=document.querySelector(".lp-global-navigation a[href="+JSON.stringify(path)+"]");' +
    'if(a){a.click();}else{location.assign(' + JSON.stringify(target) + ');}})();true;';
}

function nativeHome() {
  return HOME + (HOME.includes('?') ? '&' : '?') + 'lpNativeShell=1';
}

module.exports = { TABS, MORE, pathOf, tabForUrl, isRoot, destination, nativeHome, SHELL_SCRIPT, readRouteMessage, navigationScript };
