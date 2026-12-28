# Flat story card on game pages (fix/game-story-flat-layout, 99451470)

Branch `fix/game-story-flat-layout` (one commit off dev 22f77426, micahp identity, no PR).
Only file changed for the page: components/Game/GameStoryLead.tsx, which renders on the game
page alone (the homepage does not use it). Test added in components/Game/GameStoryLead.test.tsx.

- The featured prop block (player · market · line, the Last 5/10/20 cells, the bar chart, the
  last-five table, the caveat) no longer has its own bordered box inside the story card.
  The Last 5/10/20 cells keep their own background.
- The matchup/date line at the top of the story ("Vegas Golden Knights at Minnesota Wild · Mon,
  Dec 28 · 1:00 pm CT") is gone.
- The footer ("Story updated … · Game logs through …" and "Line from …, captured …") is gone.
  The provider still shows on the right of the featured prop's title row.

## 1. Before shots on the current dev site (do this BEFORE merging)

DEV = the dev tunnel's current https origin.

```bash
mkdir -p /tmp/lp-flat-shots && cd /tmp/lp-flat-shots
[ -d node_modules/puppeteer ] || npm i --no-save puppeteer
cat > shot.mjs <<'JS'
import puppeteer from 'puppeteer';
import fs from 'node:fs';
const DEV = process.env.DEV, TAG = process.env.TAG, OUT = '/tmp/lp-flat-shots/out';
fs.mkdirSync(OUT, { recursive: true });
const pages = [
  ['wild-golden-knights', '/game/nhl/401893012?story=lead'],  // Dec 28, 1:00 pm CT
  ['sabres-red-wings', '/game/nhl/401893013'],                // Dec 28, 6:00 pm CT, pregame
];
const views = { desktop: { width: 1440, height: 1000, deviceScaleFactor: 1 },
  phone: { width: 393, height: 852, deviceScaleFactor: 2, isMobile: true, hasTouch: true } };
const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
for (const [name, path] of pages) for (const [v, vp] of Object.entries(views)) {
  const page = await browser.newPage();
  await page.emulateTimezone('America/Chicago');
  await page.setViewport(vp);
  await page.goto(DEV + path, { waitUntil: 'networkidle0', timeout: 60000 });
  await new Promise(r => setTimeout(r, 3000));
  const story = await page.$('#story');
  if (!story) { console.log(name, v, 'NO #story on page'); await page.close(); continue; }
  await story.screenshot({ path: `${OUT}/${TAG}-${name}-${v}.png` });
  const check = await page.evaluate(() => {
    const s = document.querySelector('#story');
    const t = s.innerText;
    const boxed = [...s.querySelectorAll('section')].filter(el => parseFloat(getComputedStyle(el).borderTopWidth) > 0).length;
    return { matchupLine: / at .* · .* CT/i.test(t.split('\n')[0]), footer: /Story updated|Game logs through|captured/.test(t),
      nestedBorderedSections: boxed, statCells: /Last 5/i.test(t) };
  });
  console.log(TAG, name, v, check);
  await page.close();
}
await browser.close();
JS
DEV=https://YOUR-DEV-TUNNEL TAG=before node shot.mjs
```

## 2. Merge into dev, test, rebuild the dev frontend

```bash
cd ~/legendarypicks
git fetch origin fix/game-story-flat-layout dev
git checkout dev && git pull --ff-only origin dev
git merge --no-ff origin/fix/game-story-flat-layout -m "Merge fix/game-story-flat-layout into dev"
npx jest components/Game/GameStoryLead.test.tsx
git push origin dev
# then rebuild/restart the dev frontend the way the dev tunnel is normally served
```

## 3. After shots and copy

```bash
cd /tmp/lp-flat-shots
DEV=https://YOUR-DEV-TUNNEL TAG=after node shot.mjs
mkdir -p /mnt/project-files/legendarypicks/game-story-flat 2>/dev/null && cp out/*.png /mnt/project-files/legendarypicks/game-story-flat/ 2>/dev/null; ls out
```

Expected: before shows matchupLine true, footer true, nestedBorderedSections 1. After shows all
three false/0 and statCells true. Send back the PNGs (before/after × desktop/phone × both games)
and the printed check lines. If the 1:00 pm game has ended by the time this runs, the page hides
the story once final unless ?story=lead is in the address, which the script already uses.
