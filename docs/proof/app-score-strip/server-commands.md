# Before/after phone screenshots: app score strip on the fantasy screens, and the Props slate row

Branch `feat/app-score-strip` (d8af94aa, off dev 77d5ea5e, no PR). Before = `origin/dev`, after =
`origin/feat/app-score-strip`. Run on the server in the legendarypicks checkout. Nothing here is
committed: the worktrees, web shim and extra packages stay out of git.

DEV_API must be the dev site's https `/api` address, because the Dec 26 fantasy entries (needed for
My Lineup) live on dev. DEVICE is the device id you used for the Dec 26 fantasy screenshots (the
one that holds the Dec 26 entry). If DEVICE is unknown, Lobby, Leaderboard and the Props slate still
work; My Lineup needs an entry.

```bash
set -e
DEV_API=${DEV_API:?set the dev https /api address}
DEVICE=${DEVICE:-}
cd ~/legendarypicks
git fetch origin dev feat/app-score-strip
for side in before after; do
  ref=$([ $side = before ] && echo origin/dev || echo origin/feat/app-score-strip)
  git worktree add -f /tmp/lp-strip-$side $ref
  ( cd /tmp/lp-strip-$side/mobile
    npm ci
    npm i --no-save react-dom react-native-web @expo/metro-runtime puppeteer
    mkdir -p /tmp/lp-webshim
    cat > /tmp/lp-webshim/kv-store.js <<'JS'
const ls = typeof localStorage !== 'undefined' ? localStorage : { getItem: () => null, setItem() {}, removeItem() {} };
export default { getItemSync: k => ls.getItem(k), setItemSync: (k, v) => ls.setItem(k, v), removeItemSync: k => ls.removeItem(k),
  getItem: async k => ls.getItem(k), setItem: async (k, v) => ls.setItem(k, v), removeItem: async k => ls.removeItem(k) };
JS
    cat > metro.config.js <<'JS'
const { getDefaultConfig } = require('expo/metro-config');
const config = getDefaultConfig(__dirname);
config.watchFolders = [...(config.watchFolders || []), '/tmp/lp-webshim'];
const resolve = config.resolver.resolveRequest;
config.resolver.resolveRequest = (context, name, platform) =>
  platform === 'web' && name === 'expo-sqlite/kv-store' ? { type: 'sourceFile', filePath: '/tmp/lp-webshim/kv-store.js' }
    : (resolve || context.resolveRequest)(context, name, platform);
module.exports = config;
JS
    node -e "const f='app.json',j=require('./'+f);j.expo.platforms=['ios','android','web'];require('fs').writeFileSync(f,JSON.stringify(j,null,2))"
    # --dev keeps __DEV__ on, which with the flag shows NBA Daily Fantasy under Play.
    EXPO_PUBLIC_LP_API_BASE="$DEV_API" EXPO_PUBLIC_LP_NBA_LINEUP_PREVIEW=1 npx expo export --dev --platform web --output-dir /tmp/lp-strip-web-$side )
done

cat > /tmp/lp-strip-shot.mjs <<'JS'
import puppeteer from 'puppeteer';
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const OUT = '/tmp/lp-strip-out'; fs.mkdirSync(OUT, { recursive: true });
const DEVICE = process.env.DEVICE || '';
const serve = (dir, port) => http.createServer((req, res) => {
  let f = path.join(dir, decodeURIComponent(req.url.split('?')[0]));
  if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dir, 'index.html');
  res.writeHead(200, { 'Content-Type': { '.js': 'application/javascript', '.html': 'text/html', '.css': 'text/css' }[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
}).listen(port);
serve('/tmp/lp-strip-web-before', 8801); serve('/tmp/lp-strip-web-after', 8802);
const wait = ms => new Promise(r => setTimeout(r, ms));
async function tap(page, text) {   // click the smallest element whose text is exactly `text`
  const ok = await page.evaluate(t => {
    const els = [...document.querySelectorAll('div,span,a,button')].filter(e => e.innerText && e.innerText.trim() === t);
    const el = els.sort((a, b) => a.innerText.length - b.innerText.length || b.querySelectorAll('*').length - a.querySelectorAll('*').length)[0];
    if (!el) return false; (el.closest('[role=button],[role=tab],a,button') || el).click(); return true;
  }, text);
  if (!ok) throw new Error('not found: ' + text);
  await wait(3500);
}
const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
for (const [side, port] of [['before', 8801], ['after', 8802]]) {
  for (const theme of ['Dark', 'Light']) {
    const page = await browser.newPage();
    await page.emulateTimezone('America/Chicago');
    await page.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle0' });
    await page.evaluate((t, d) => {
      localStorage.setItem('pilot.v1', JSON.stringify({ step: 'Home', sports: ['Basketball'], inputs: [], follows: [], hidden: [], known: [], theme: t }));
      if (d) localStorage.setItem('lp_device_id', d);
    }, theme, DEVICE);
    await page.reload({ waitUntil: 'networkidle0' }); await wait(3000);
    const t = theme.toLowerCase(), shot = name => page.screenshot({ path: `${OUT}/${side}-${t}-${name}.png` });
    // 1. Lobby (today's and tomorrow's slates)
    await tap(page, 'Play'); await tap(page, 'NBA Daily Fantasy'); await shot('1-lobby');
    // 2-3. A finished slate: My Contests > Completed > the Dec 26 entry, My Lineup then Leaderboard
    try {
      await tap(page, 'My Contests'); await tap(page, 'Completed'); await shot('2-my-contests');
      await page.evaluate(() => [...document.querySelectorAll('[role=button]')].find(e => /Dec 26/.test(e.innerText))?.click()); await wait(4000);
      await shot('3-my-lineup'); await tap(page, 'Leaderboard'); await shot('4-leaderboard');
    } catch (e) { console.log(side, theme, 'lineup/leaderboard:', e.message); }
    // 5. Props tab, Slate
    await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle0' }); await wait(3000);
    await tap(page, 'Props'); try { await tap(page, 'Slate'); } catch {} await wait(3000); await shot('5-props-slate');
    await page.close();
  }
}
await browser.close(); process.exit(0);
JS
DEVICE="$DEVICE" node /tmp/lp-strip-shot.mjs
ls -la /tmp/lp-strip-out
```

If a tap is not found (labels differ on the dev build), open the screen the way you did for the Dec 26
shots; the names to capture are the same. Tonight (first tip 6:30 PM CT) run step 1 again on the after
build once games are live, as `after-dark-1-lobby-live.png`.

Expected on the after build: under each Lobby slate card's title, a flat strip like the website's
homepage (NBA, time or red live clock or Final; each team's logo, abbreviation and score, winner bold)
in place of the rounded chips; the same strip under the My Lineup / Leaderboard tabs; on Props > Slate
every matchup on one line (logo, away team, @, logo, home team, long names cut with …).

Push the PNGs to branch `proof/app-score-strip` under `docs/proof/app-score-strip/` (committed as
micahp, no PR):

```bash
cd ~/legendarypicks
git worktree add -f -B proof/app-score-strip /tmp/lp-strip-proof origin/feat/app-score-strip
mkdir -p /tmp/lp-strip-proof/docs/proof/app-score-strip
cp /tmp/lp-strip-out/*.png /tmp/lp-strip-proof/docs/proof/app-score-strip/
cd /tmp/lp-strip-proof
git add docs/proof/app-score-strip/*.png
git -c user.name=micahp -c user.email=micahgp@gmail.com commit -m "Before/after phone screenshots: app score strip on the fantasy screens and the Props slate row"
git push -u origin proof/app-score-strip
cd ~/legendarypicks && git worktree remove --force /tmp/lp-strip-proof
```

Clean up the build worktrees:
`cd ~/legendarypicks && git worktree remove --force /tmp/lp-strip-before && git worktree remove --force /tmp/lp-strip-after`.
