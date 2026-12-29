# App Home: today vs the new Home (phone screenshots)

Run on the server, in the legendarypicks checkout. Builds the real app for the web twice:
today's Home from `dev` at 77d5ea5e, and the new Home from `feat/mobile-home-edition`. Both read
today's real games from production's /api/home/edition. The worktrees, web shim and extra
packages stay out of git. The PNGs are committed (as micahp) to the branch
`proof/mobile-home-edition` and pushed. No PR. Same method as the Dec 26 lead shots.

```bash
set -e
API=${API:-https://legendarypicks.xyz/api}   # production already serves /api/home/edition
cd ~/legendarypicks
git fetch origin dev feat/mobile-home-edition
git worktree add -f /tmp/lp-home-before 77d5ea5e736a0ce7ed810857a262b4c193ef6b52
git worktree add -f /tmp/lp-home-after origin/feat/mobile-home-edition

mkdir -p /tmp/lp-webshim
cat > /tmp/lp-webshim/kv-store.js <<'JS'
const ls = typeof localStorage !== 'undefined' ? localStorage : { getItem: () => null, setItem() {}, removeItem() {} };
export default { getItemSync: k => ls.getItem(k), setItemSync: (k, v) => ls.setItem(k, v), removeItemSync: k => ls.removeItem(k),
  getItem: async k => ls.getItem(k), setItem: async (k, v) => ls.setItem(k, v), removeItem: async k => ls.removeItem(k) };
JS

build() {   # $1 worktree, $2 output folder
  cd "$1/mobile"
  npm ci
  npm i --no-save react-dom react-native-web @expo/metro-runtime puppeteer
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
  EXPO_PUBLIC_LP_API_BASE="$API" npx expo export --platform web --clear --output-dir "$2"
}
build /tmp/lp-home-before /tmp/lp-home-before-web
build /tmp/lp-home-after /tmp/lp-home-after-web

cat > /tmp/lp-home-shot.mjs <<'JS'
import puppeteer from 'puppeteer';
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const OUT = '/tmp/lp-home-preview-out'; fs.mkdirSync(OUT, { recursive: true });
const serve = (dir, port) => http.createServer((req, res) => {
  let f = path.join(dir, decodeURIComponent(req.url.split('?')[0]));
  if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) f = path.join(dir, 'index.html');
  res.writeHead(200, { 'Content-Type': { '.js': 'application/javascript', '.html': 'text/html', '.css': 'text/css' }[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
}).listen(port);
serve('/tmp/lp-home-before-web', 8801); serve('/tmp/lp-home-after-web', 8802);
const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
const shot = async (port, name, theme, height) => {
  const page = await browser.newPage();
  page.on('console', m => { if (m.type() === 'error') console.log(name, theme, 'console:', m.text()); });
  await page.emulateTimezone('America/Chicago');
  await page.setViewport({ width: 393, height, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle0' });
  await page.evaluate(t => localStorage.setItem('pilot.v1', JSON.stringify({ step: 'Home', sports: ['Basketball', 'Football', 'Hockey'], inputs: [], follows: [], hidden: [], known: [], theme: t })), theme);
  await page.reload({ waitUntil: 'networkidle0' });
  await new Promise(r => setTimeout(r, 6000));
  await page.screenshot({ path: `${OUT}/${name}-${theme.toLowerCase()}-${height > 900 ? 'whole' : 'first-screen'}.png` });
  if (height === 852) console.log(name, theme, '\n', (await page.evaluate(() => document.body.innerText)).slice(0, 400).replace(/\n+/g, ' | '));
  await page.close();
};
for (const theme of ['Dark', 'Light']) for (const [port, name] of [[8801, '1-today'], [8802, '2-new']]) {
  await shot(port, name, theme, 852);   // what you see when Home opens
  await shot(port, name, theme, 7200);  // the whole Home in one tall image
}
await browser.close(); process.exit(0);
JS
node /tmp/lp-home-shot.mjs | tee /tmp/lp-home-preview-out/printed-text.txt

# Commit the PNGs to proof/mobile-home-edition and push (no PR)
cd ~/legendarypicks
git worktree add -f -B proof/mobile-home-edition /tmp/lp-home-proof origin/feat/mobile-home-edition
mkdir -p /tmp/lp-home-proof/docs/proof/mobile-home-edition/screenshots
cp /tmp/lp-home-preview-out/* /tmp/lp-home-proof/docs/proof/mobile-home-edition/screenshots/
cd /tmp/lp-home-proof
git add docs/proof/mobile-home-edition/screenshots
git -c user.name=micahp -c user.email=micahgp@gmail.com commit -m "App Home today vs the new Home: phone screenshots on Dec 28 real games"
git push origin proof/mobile-home-edition
git log -1 --format='%H'

cd ~/legendarypicks
git worktree remove --force /tmp/lp-home-before
git worktree remove --force /tmp/lp-home-after
git worktree remove --force /tmp/lp-home-proof
```

Expected: 8 PNGs plus printed-text.txt in `docs/proof/mobile-home-edition/screenshots/` on
`proof/mobile-home-edition`. `1-today-*` opens on "For You", then the lead card. `2-new-*` opens on
the score strip (today's games with logos), then the same lead card, then the FREE RESEARCH card
for the lead's player (last five against tonight's line, L5/L10/L20, Explore prop history), Free
research today, Research today's props, Today's stories, Statistical discoveries, Today's games,
Around the leagues and Final scores, and after those the app's UFC and bracket cards and Your
people. Report the pushed commit hash and any console errors printed.
