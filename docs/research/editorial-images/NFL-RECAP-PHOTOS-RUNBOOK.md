# NFL recap photos: server and desktop proof steps

[Spec](../../specifications/NFL-RECAP-PHOTO-FALLBACKS.md) · branch `feat/nfl-recap-photo-fallbacks` · December 28, 2026

These steps prove the free recap photo build on the four December 27, 2026 recaps the spec names, and on the full December 27 NFL slate as a holdout. Nothing here spends money: the worker has no model client at all. Prod is not touched. Every step that writes uses a copy of the dev database and media, except the last, which merges into dev.

| Story | ESPN event |
|---|---|
| Jaguars–Cowboys · Trevor Lawrence | 401873154 |
| Raiders–Titans · Ashton Jeanty | 401873152 |
| Chargers–Dolphins · Ladd McConkey | 401873150 |
| Ravens–Browns · Justice Hill | 401873149 |

Send back: every PNG, `ledger.json`, `contact-sheet.html`, the JSON files named below and the console output of each step.

## 0. Before shots, on today's dev site (no code change)

Run this first, while dev still serves the old pages. It writes to `/tmp/lp-recap-photos/out`.

```bash
mkdir -p /tmp/lp-recap-photos && cd /tmp/lp-recap-photos
[ -d node_modules/puppeteer ] || npm i --no-save puppeteer
cat > shot.mjs <<'JS'
import puppeteer from 'puppeteer';
import fs from 'node:fs';
const SITE = process.env.SITE, TAG = process.env.TAG, OUT = '/tmp/lp-recap-photos/out';
const BLOCK = process.env.BLOCK_RECAP_IMAGES === '1';   // forced 404 for every recap photo
fs.mkdirSync(OUT, { recursive: true });
const games = { 'jaguars-cowboys': '401873154', 'raiders-titans': '401873152',
  'chargers-dolphins': '401873150', 'ravens-browns': '401873149' };
const views = { desktop: { width: 1440, height: 1000, deviceScaleFactor: 1 },
  phone: { width: 393, height: 852, deviceScaleFactor: 2, isMobile: true, hasTouch: true } };
const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
async function open(vp, path) {
  const page = await browser.newPage();
  await page.emulateTimezone('America/Chicago'); await page.setViewport(vp);
  if (BLOCK) {
    await page.setRequestInterception(true);
    page.on('request', r => /\/api\/editorial\/recap-/.test(r.url())
      ? r.respond({ status: 404, body: 'gone' }) : r.continue());
  }
  await page.goto(SITE + path, { waitUntil: 'networkidle0', timeout: 90000 });
  await new Promise(r => setTimeout(r, 2500));
  return page;
}
for (const [v, vp] of Object.entries(views)) {
  for (const [name, id] of Object.entries(games)) {
    const page = await open(vp, `/game/nfl/${id}`);
    await page.screenshot({ path: `${OUT}/${TAG}-game-${name}-${id}-${v}.png` });
    const credit = await page.evaluate(() => [...document.querySelectorAll('p')].map(p => p.innerText).find(t => t.startsWith('Photo:')) || null);
    const graphic = await page.evaluate(() => !!document.querySelector('[data-testid="score-graphic"]'));
    console.log(TAG, v, name, { credit, graphic });
    await page.close();
  }
  for (const [name, path] of [['news', '/news'], ['home', '/']]) {
    const page = await open(vp, path);
    await page.screenshot({ path: `${OUT}/${TAG}-${name}-${v}.png`, fullPage: true });
    await page.close();
  }
}
await browser.close();
JS
SITE=http://127.0.0.1:3096 TAG=before node shot.mjs   # the main dev frontend
for id in 401873154 401873152 401873150 401873149; do curl -fsS "http://127.0.0.1:8096/api/nfl/game/$id/recap"; echo; done > out/before-recap-api.json
curl -fsS "http://127.0.0.1:8096/api/news/game-stories?league=nfl&limit=30" > out/before-news-api.json
```

## 1. Check out the branch in its own worktree and run the tests

```bash
cd /root/legendarypicks && git fetch origin feat/nfl-recap-photo-fallbacks
git worktree add /root/lp-recap-photos origin/feat/nfl-recap-photo-fallbacks
ln -sfn /root/legendarypicks/node_modules /root/lp-recap-photos/node_modules
ln -sfn /root/legendarypicks/backend/venv /root/lp-recap-photos/backend/venv
cd /root/lp-recap-photos/backend
venv/bin/python -m pytest -q test_recap_photos.py test_nfl_recap.py test_game_story_feed.py \
  test_home_edition.py test_editorial_images.py test_game_angle.py
cd /root/lp-recap-photos
node --test mobile/tests/gameStoryFeed.test.cjs
node --test components/News/recapCredit.test.mts
./node_modules/.bin/tsc --noEmit -p .
./node_modules/.bin/jest components/HomeEdition components/Game components/News 2>&1 | tail -20
```

`components/Game/GameRecap.test.tsx` includes the review's phone-credit case ("credits the desktop and phone photos separately"). It has not been run yet; it must pass here before step 3.

Never run `npm` or `npx` inside the worktree (see `scripts/hermes-worktree.sh`).

## 2. Freeze the December 27 inputs and back up dev

```bash
mkdir -p /root/lp-data/recap-photos
cp /root/legendarypicks/backend/data/picks.dev.db /root/lp-data/recap-photos/picks.dev.db.before
rsync -a /root/legendarypicks/backend/data/editorial-media-dev/ /root/lp-data/recap-photos/media-before/
cd /root/lp-recap-photos/backend
venv/bin/python recap_photo_worker.py --db /root/lp-data/recap-photos/picks.dev.db.before \
  freeze --date 2026-12-27 --out /root/lp-data/recap-photos/freeze
```

The freeze holds the stored finals, scoreboard rows, settled stats behind each headline, stored leads, the subjects each route derives and the library rows for those athletes.

## 3. Replay the free worker into a temporary database and media folder

```bash
rm -rf /tmp/recap-replay && mkdir -p /tmp/recap-replay
cp /root/lp-data/recap-photos/picks.dev.db.before /tmp/recap-replay/picks.db
cp -a /root/lp-data/recap-photos/media-before /tmp/recap-replay/media
cd /root/lp-recap-photos/backend
# First run: live Commons and Wikidata, every response saved (the frozen source responses).
LP_RECAP_PHOTOS=shadow LP_EDITORIAL_MEDIA=/tmp/recap-replay/media venv/bin/python recap_photo_worker.py \
  --db /tmp/recap-replay/picks.db --media /tmp/recap-replay/media \
  --record /root/lp-data/recap-photos/sources-2026-12-27 backfill --since 2026-12-27 --until 2026-12-27 \
  | tee /root/lp-data/recap-photos/run-1.json
# Second run on the same inputs: must report "unchanged" for every subject and 0 requests.
LP_RECAP_PHOTOS=shadow LP_EDITORIAL_MEDIA=/tmp/recap-replay/media venv/bin/python recap_photo_worker.py \
  --db /tmp/recap-replay/picks.db --media /tmp/recap-replay/media \
  --replay /root/lp-data/recap-photos/sources-2026-12-27 backfill --since 2026-12-27 --until 2026-12-27 \
  | tee /root/lp-data/recap-photos/run-2.json
# Ledger and contact sheet for the whole December 27 slate, with the before shots embedded.
LP_EDITORIAL_MEDIA=/tmp/recap-replay/media venv/bin/python recap_photo_worker.py \
  --db /tmp/recap-replay/picks.db --media /tmp/recap-replay/media \
  ledger --date 2026-12-27 --out /root/lp-data/recap-photos/ledger --before /tmp/lp-recap-photos/out
```

If a search is throttled, a download fails, or a Wikidata or structured-data lookup fails, the worker saves its place and `run-1.json` says `incomplete` with the reasons under `problems`. Run the first command again; it resumes from the saved cursor. Do not skip or delete rows to make a run complete.

## 4. Read checks and after shots against the temporary database

```bash
cd /root/lp-recap-photos/backend
(LP_DB_PATH=/tmp/recap-replay/picks.db LP_EDITORIAL_MEDIA=/tmp/recap-replay/media LP_RECAP_PHOTOS=on \
  setsid nohup venv/bin/uvicorn sports_service:app --port 8197 --host 127.0.0.1 \
  >/tmp/recap-replay/backend.log 2>&1 < /dev/null &)
cd /root/lp-recap-photos
(API_PROXY_TARGET=http://localhost:8197 setsid nohup ./node_modules/.bin/next dev -p 3197 \
  >/tmp/recap-replay/frontend.log 2>&1 < /dev/null &)
sleep 40
B=http://127.0.0.1:8197/api
for id in 401873154 401873152 401873150 401873149; do curl -fsS "$B/nfl/game/$id/recap"; echo; done > /tmp/lp-recap-photos/out/after-recap-api.json
curl -fsS "$B/news/game-stories?league=nfl&limit=30" > /tmp/lp-recap-photos/out/after-news-api.json
curl -fsS "$B/news/game-stories/nfl/401873149/recap" > /tmp/lp-recap-photos/out/after-news-detail-ravens-browns.json
curl -fsS "$B/home/edition" > /tmp/lp-recap-photos/out/after-home-edition.json
# Every image URL the four recaps serve must answer 200.
python3 - <<'PY'
import json, urllib.request
urls = set()
for line in open('/tmp/lp-recap-photos/out/after-recap-api.json'):
    r = (json.loads(line) or {}).get('recap') or {}
    urls |= {i['url'] for i in (r.get('image'), r.get('image_mobile')) if i}
for s in json.load(open('/tmp/lp-recap-photos/out/after-news-api.json'))['stories']:
    if s.get('image'): urls.add(s['image']['url'])
for u in sorted(urls):
    print(urllib.request.urlopen('http://127.0.0.1:8197' + u).status, u)
PY
cd /tmp/lp-recap-photos
SITE=http://127.0.0.1:3197 TAG=after node shot.mjs
SITE=http://127.0.0.1:3197 TAG=after-404 BLOCK_RECAP_IMAGES=1 node shot.mjs
```

Cold library: stop the 8197 backend, start it again with `LP_EDITORIAL_MEDIA=/tmp/recap-replay/empty` (an empty folder) and run `SITE=http://127.0.0.1:3197 TAG=after-cold node shot.mjs`. Every recap must show the score graphic, never a blank box.

Unchanged surfaces: compare `before-news-api.json` and `after-news-api.json`. Previews and every non-NFL story must be identical. Only NFL recaps gain `image` and `fallback`, and their titles come from the final angle.

## 5. Desktop agent: app shots

Mobile app screenshots come from the desktop agent, not this server. Point the Expo app at the temporary backend (port 8197, through the usual tunnel to it) or, after step 6, at dev. Capture on a phone simulator, dark and light:

1. News tab, NFL filter: the four recap rows, each showing its photo with credit, or the score graphic.
2. One recap opened (Ravens–Browns): the story detail with the photo or graphic under the headline.
3. Home: the News and analysis section with the recap rows.

Show the images to Micah before pushing them to any public proof branch.

## 6. Merge into dev (Micah's standing direction: finished branches go to dev to be seen live)

```bash
cd /root/legendarypicks && git checkout dev && git pull && git merge --no-ff origin/feat/nfl-recap-photo-fallbacks
cd backend && venv/bin/python -m pytest -q test_recap_photos.py test_nfl_recap.py test_game_story_feed.py test_home_edition.py
cp /root/legendarypicks/backend/data/picks.dev.db /root/lp-data/recap-photos/picks.dev.db.before-merge
LP_RECAP_PHOTOS=shadow LP_EDITORIAL_MEDIA=data/editorial-media-dev venv/bin/python recap_photo_worker.py \
  --db data/picks.dev.db backfill --since 2026-12-27 --until 2026-12-28
```

Then restart the dev backend with `LP_RECAP_PHOTOS=on` added to its environment, rebuild the dev web, and install the timer:

```bash
cp ops/systemd/legendarypicks-recap-photos.{service,timer} /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now legendarypicks-recap-photos.timer
```

Rollback: set `LP_RECAP_PHOTOS=off` on the backend and stop the timer. The old pages come back, and the library and every stored candidate stay as they are for audit.
