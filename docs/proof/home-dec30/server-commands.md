# Home, December 30 order: web tests, build, screenshots and the news check (server agent)

Branch `feat/home-dec30-mobile-web` (micahp/legendarypicks), cut from `dev` at 8d3673c. Specs
`docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md` and `HOME-FOR-YOU-COMMUNITY.md`, mockups
`docs/design/homepage/LP-Home-Mobile.png` and `LP-Home-Scroll.png`. No PR, no merge into dev.
Everything below reads the **dev** backend (:8096, `picks.dev.db`) only. Do not touch the managed
:3096/:8096 servers, the tunnel, Codex's uncommitted files in /root/legendarypicks or the daily Home
build schedule. The app's screenshots are the desktop agent's (`desktop-capture.md`), not yours.

## 0. Room on the box

```bash
uptime; free -h; df -h /root /tmp
ss -ltnp | grep -E ':3198 ' || echo "3198 free"
```
Go on only with at least 2 GB available and port 3198 free (pick another free 31xx port otherwise).

## 1. Worktree and tests

```bash
cd /root/legendarypicks && git fetch origin feat/home-dec30-mobile-web
git worktree add -f /root/lp-home-dec30 origin/feat/home-dec30-mobile-web
cd /root/lp-home-dec30
ln -s /root/legendarypicks/node_modules node_modules        # never run npm/npx here
N=/root/legendarypicks/node_modules/.bin
$N/jest components/HomeEdition components/Game 2>&1 | tail -30
$N/tsc --noEmit -p . 2>&1 | grep -E 'components/HomeEdition/(homeOrder|NewsFeed|useHomeNews|GameFeed|ForYou|forYouFeed|useForYou|ScoreStrip)|pages/index' || echo "no type errors in the changed files"
cd backend && /root/legendarypicks/backend/venv/bin/python -m pytest -q tests/test_news_editorial.py
cd ../mobile && node --test tests/*.test.cjs 2>&1 | tail -6
```
Return the full output of any failure. Pure logic (`homeOrder.test.ts`, `forYouFeed.test.ts`,
`gameFeed.test.ts`, `mobile/tests/homeFeed.test.cjs`, the news test) already passed in the cloud;
`HomeEdition.test.tsx` and `HomeRefresh.test.tsx` render the page and have not been run yet.

## 2. Production build on a side port (stop it when done)

```bash
cd /root/lp-home-dec30
API_PROXY_TARGET=http://127.0.0.1:8096 $N/next build 2>&1 | tail -5
tmux new -d -s lp-home-dec30 "cd /root/lp-home-dec30 && API_PROXY_TARGET=http://127.0.0.1:8096 $N/next start -p 3198 -H 127.0.0.1"
sleep 8; curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3198/
```
The dev backend runs dev's code, so `GET /api/news/editorial?leagues=…` ignores `leagues` until this
branch's backend change is merged; the page filters by league itself meanwhile.

## 3. Screenshots and checks (real dev data, no fixtures)

```bash
mkdir -p /tmp/lp-home-dec30/out && cp /root/lp-home-dec30/docs/design/homepage/LP-Home-*.png /tmp/lp-home-dec30/
cat > /tmp/lp-home-dec30/shot.cjs <<'JS'
const { chromium } = require('/root/legendarypicks/node_modules/playwright')
const fs = require('fs')
const BASE = 'http://127.0.0.1:3198', OUT = '/tmp/lp-home-dec30/out'
const log = (...a) => { console.log(...a); fs.appendFileSync(OUT + '/checks.txt', a.join(' ') + '\n') }
const views = { 320: { width: 320, height: 800 }, 390: { width: 390, height: 888 }, 430: { width: 430, height: 932 }, desktop: { width: 1440, height: 1000 } }
;(async () => {
  const browser = await chromium.launch()
  for (const theme of ['dark', 'light']) for (const [name, viewport] of Object.entries(views)) {
    const mobile = name !== 'desktop'
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, isMobile: mobile, hasTouch: mobile, timezoneId: 'America/Chicago' })
    await ctx.addInitScript((t) => localStorage.setItem('lp-theme', t), theme)
    const page = await ctx.newPage()
    const errors = [], requests = []
    page.on('pageerror', (e) => errors.push(e.message))
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
    page.on('request', (r) => requests.push(r.url()))
    await page.goto(BASE + '/', { waitUntil: 'networkidle', timeout: 90000 })
    await page.waitForTimeout(3000)
    const order = await page.evaluate(() => {
      const names = ["Today's games", 'Featured games', 'Top Stories', 'For You', 'Upcoming', 'Completed Games', 'Around the Leagues']
      const nodes = names.map((n) => [n, document.querySelector(`[aria-label="${n}"]`) || (n === "Today's games" ? null : [...document.querySelectorAll('h2')].find((h) => h.textContent.trim() === n))])
      const present = nodes.filter(([, el]) => el)
      const sorted = [...present].sort(([, a], [, b]) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1))
      const bands = [...document.querySelectorAll('[data-testid="home-band"], [data-testid="for-you-band"]')].map((b) => [b.getBoundingClientRect().height, b.getBoundingClientRect().width])
      return { present: present.map(([n]) => n), inOrder: sorted.map(([n]) => n).join('|') === present.map(([n]) => n).join('|'),
        liveSection: !!document.getElementById('phase-live'), bands, width: innerWidth,
        strip: [...document.querySelectorAll('[aria-label="Today\'s games"] a')].map((a) => a.textContent.replace(/\s+/g, ' ').trim()) }
    })
    log(theme, name, JSON.stringify(order), 'videos before Play:', requests.filter((u) => /brightcove|\.m3u8|\.mp4/.test(u)).length,
      'editorial reads:', requests.filter((u) => u.includes('/api/news/editorial')).length, 'errors:', JSON.stringify(errors))
    await page.screenshot({ path: `${OUT}/${theme}-${name}-top.png` })
    await page.screenshot({ path: `${OUT}/${theme}-${name}-full.png`, fullPage: true })
    await ctx.close()
  }
  await browser.close()
})()
JS
node /tmp/lp-home-dec30/shot.cjs
```
Expected on every view: sections present appear in the order Today's games (only while a game is
live) → Featured games → Top Stories → For You → Upcoming → Completed Games → Around the Leagues;
`liveSection` false; each band 10 px high (edge to edge on phones); zero video requests before Play;
one editorial read; no page errors. Compare `dark-390-full.png` with `LP-Home-Scroll.png`.

Run section 3 again **tonight while games are live** (NBA and NHL tip around 6 to 9 PM CT, the
Miami–Utah CFP game at 6:30 PM CT) and **after the first finals**, so the live strip, For You's live
moments and Completed Games show on real games. On a finished game, open Box score and Game
community, and on an upcoming one tap a winner and check it reads back. Stop the side server after:

```bash
tmux kill-session -t lp-home-dec30
```

## 4. The news check the spec asks for (read only, dev database)

```bash
cd /root/lp-home-dec30/backend && /root/legendarypicks/backend/venv/bin/python - <<'PY'
import json, sqlite3, datetime as dt
from news_editorial import editorial_feed, rank_editorial, _event, _same_story
con = sqlite3.connect('file:/root/legendarypicks/backend/data/picks.dev.db?mode=ro', uri=True); con.row_factory = sqlite3.Row
now = dt.datetime.now(dt.timezone.utc)
home = editorial_feed(con, now=now, only=['nfl', 'nba', 'nhl', 'ncaaf'])
base = editorial_feed(con, now=now)
since = (now - dt.timedelta(days=7)).strftime('%Y-%m-%dT%H:%M:%SZ')
rows = [dict(r) for r in con.execute("SELECT id,league,layer,headline,url,source,published FROM news_items WHERE published >= ? AND league IN ('nfl','nba','nhl','ncaaf') ORDER BY published DESC", (since,))]
probe = lambda words: [r for r in rows if all(w in r['headline'].lower() for w in words)]
out = {'as_of': now.isoformat(), 'eligible_rows': len(rows),
  'home_featured': home['featured'], 'all_league_featured': base['featured'],
  'davis_rows': probe(['davis']), 'rejected_davis_layers': sorted({r['layer'] for r in probe(['davis'])})}
json.dump(out, open('/tmp/lp-home-dec30/news-check.json', 'w'), indent=1, default=str)
print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()}, indent=1))
PY
```
Report: as-of time, eligible rows, the Home featured list against the all-league list, every Davis
row with its layer (a `speculation` row is dropped before ranking, which is missing-by-filter, not
low rank), duplicate stories in Top Stories versus Around the Leagues on the page, and any relevant
story that the baseline shows and Home does not.

## 5. Return

Branch and SHA tested, test output, the `checks.txt` lines, the screenshots from `out/` (both
themes, all four widths, daytime and tonight), `news-check.json` and anything that did not match.
