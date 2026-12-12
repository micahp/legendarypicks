const { HOME, classifyUrl } = require('./navigation.cjs');

const TABS = [
  { id: 'home', label: 'Home', icon: '⌂', path: '/' },
  { id: 'scores', label: 'Scores', icon: '▥', path: '/scores' },
  { id: 'explore', label: 'Explore', icon: '◎', path: '/leagues' },
  { id: 'news', label: 'News', icon: '▤', path: '/news' },
  { id: 'more', label: 'More', icon: '•••' },
];

const MORE = [
  { label: 'Props', description: 'Player props and historical results', path: '/props' },
  { label: 'Predict', description: 'Matchup predictions and models', path: '/predict' },
  { label: 'Esports', description: 'Matches, players and competitions', path: '/esports' },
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
  if (MORE.some(item => path === item.path || path.startsWith(item.path + '/'))) return 'more';
  return 'explore';
}

function isRoot(url) {
  const path = pathOf(url);
  return [...TABS, ...MORE].some(item => item.path === path);
}

// Only fixed, shipped destinations can be requested by native navigation.
function destination(path) {
  return [...TABS, ...MORE].some(item => item.path && item.path === path)
    ? HOME.replace(/\/$/, '') + path : null;
}

// Compact only the known global LP header, leaving the player search and
// every page-level navigation intact. Unknown deployments retain web nav.
// A read-only history observer reports SPA route changes to the native tabs.
const SHELL_SCRIPT = String.raw`(function () {
  if (window.top !== window || !/^https:\/\/(www\.)?legendarypicks\.xyz$/i.test(location.origin)) return;
  function compact() {
    if (document.documentElement && document.documentElement.hasAttribute('data-lp-native-shell')) return true;
    var headers = document.querySelectorAll('#__next > div > header');
    for (var i = 0; i < headers.length; i++) {
      var header = headers[i];
      var nav = header.querySelector(':scope > div > div > nav');
      var brand = header.querySelector(':scope > div > a[href="/"]');
      var paths = ['/scores','/props','/leagues','/news','/esports','/predict','/brackets'];
      if (!brand || !nav || brand.textContent.trim() !== 'Legendary Picks' ||
          !paths.every(function (p) { return !!nav.querySelector('a[href="' + p + '"]'); })) continue;
      if (!document.getElementById('lp-native-shell-css')) {
        var style = document.createElement('style');
        style.id = 'lp-native-shell-css';
        style.textContent = 'html[data-lp-native-shell] #__next > div > header > div {display:flex!important;align-items:center!important;justify-content:space-between!important;gap:12px!important} html[data-lp-native-shell] #__next > div > header > div > div {margin-top:0!important;flex-shrink:0!important} html[data-lp-native-shell] #__next > div > header > div > div > nav {display:none!important}';
        (document.head || document.documentElement).appendChild(style);
      }
      document.documentElement.setAttribute('data-lp-native-shell', '');
      return true;
    }
    return false;
  }
  function report() {
    try { compact(); } catch (_) { /* Never interrupt the web app's own routing. */ }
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
  return '(function(){if(window.top!==window||!/^https:\\/\\/(www\\.)?legendarypicks\\.xyz$/i.test(location.origin))return;' +
    'var path=' + JSON.stringify(path) + ';var a=document.querySelector("html[data-lp-native-shell] #__next > div > header a[href="+JSON.stringify(path)+"]");' +
    'if(a){a.click();}else{location.assign(' + JSON.stringify(target) + ');}})();true;';
}

module.exports = { TABS, MORE, pathOf, tabForUrl, isRoot, destination, SHELL_SCRIPT, readRouteMessage, navigationScript };
