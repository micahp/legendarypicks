# For You on Home: build, test and screenshot (server agent)

Branch `feat/home-for-you-v3` (micahp/legendarypicks), with dev merged in. Spec
`docs/specifications/HOME-FOR-YOU-COMMUNITY.md`, mockup `docs/design/for-you/For-You-Mobile-v3.png`.
No PR. Commit as micahp with no attribution lines. Prod untouched: everything below reads and writes
the **dev** backend (:8096, `picks.dev.db`) only.

The web page is the whole change, so the desktop agent has nothing to shoot: the Expo app is not touched.

## 0. Room on the box

```bash
uptime; free -h; df -h /root /tmp
ss -ltnp | grep -E ':3197 ' || echo "3197 free"
```
Go on only with at least 2 GB available and port 3197 free (pick another free 31xx port otherwise and
use it below). Do not touch the managed :3096/:8096 servers or the tunnel.

## 1. Worktree and tests

```bash
cd /root/legendarypicks && git fetch origin feat/home-for-you-v3 dev
git worktree add -f /root/lp-for-you origin/feat/home-for-you-v3
cd /root/lp-for-you
ln -s /root/legendarypicks/node_modules node_modules        # never run npm/npx here
N=/root/legendarypicks/node_modules/.bin
$N/jest components/HomeEdition components/Game 2>&1 | tail -25
$N/tsc --noEmit -p . 2>&1 | grep -E 'components/(HomeEdition/(ForYou|forYouFeed|useForYou|Sections)|Collectibles/MiniCard|Game/Community)|pages/index' || echo "no type errors in the changed files"
cd backend && /root/legendarypicks/backend/venv/bin/python -m pytest -q test_collectibles_api.py && /root/legendarypicks/backend/venv/bin/python -m unittest -q test_collectibles
```

## 2. Production build of the branch on a side port (stop it when done)

```bash
cd /root/lp-for-you
API_PROXY_TARGET=http://127.0.0.1:8096 $N/next build 2>&1 | tail -5
tmux new -d -s lp-for-you "cd /root/lp-for-you && API_PROXY_TARGET=http://127.0.0.1:8096 $N/next start -p 3197 -H 127.0.0.1"
sleep 8; curl -fsS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3197/
```
The dev backend still runs dev's code, so the skater photos added on this branch
(`/api/sports/live-picks/options` `photo`) show only after the merge; until then the live rows fall
back to team logos, as the spec allows.
The same holds for the Community tab's "Next goal picks" (`/api/sports/live-picks/crowd`, new on this
branch): against dev's backend it reads "Next-goal picks unavailable." until the merge. Its numbers are
covered by `test_next_goal_crowd_matches_the_card_count`; check them in the browser after the merge.

## 3. Shots and checks

Two real devices on dev: a fresh one (a signed-out first visit) and `proof-fan-dev`, the dev proof
device with real next-goal and winner picks from Dec 28. Check it has a card from the last 3 days:

```bash
sqlite3 /root/legendarypicks/backend/data/picks.dev.db "SELECT code, athlete_name, team_name, datetime(created_at/1000,'unixepoch') FROM collectible_cards WHERE device_id='proof-fan-dev' AND kind='called_it' AND status='active' ORDER BY created_at DESC LIMIT 3"
```

```bash
mkdir -p /tmp/lp-for-you-shots && cp /root/lp-for-you/docs/design/for-you/For-You-Mobile-v3.png /tmp/lp-for-you-shots/
cat > /tmp/lp-for-you-shots/shot.cjs <<'JS'
const { chromium } = require('playwright')
const fs = require('fs')
const BASE = 'http://127.0.0.1:3197', OUT = '/tmp/lp-for-you-shots/out'
fs.mkdirSync(OUT, { recursive: true })
const log = (...a) => { console.log(...a); fs.appendFileSync(OUT + '/checks.txt', a.map(String).join(' ') + '\n') }
const FRESH = 'for-you-proof-' + Date.now()
const views = { 320: { width: 320, height: 800 }, 390: { width: 390, height: 888 }, 430: { width: 430, height: 932 }, desktop: { width: 1440, height: 1000 } }

async function open(browser, { device, theme, view, routes = {} }) {
  const mobile = view !== 'desktop'
  const ctx = await browser.newContext({ viewport: views[view], deviceScaleFactor: 2, isMobile: mobile, hasTouch: mobile, timezoneId: 'America/Chicago' })
  await ctx.addInitScript(([d, t]) => { localStorage.setItem('lp_device_id', d); localStorage.setItem('lp-theme', t) }, [device, theme])
  for (const [pattern, status] of Object.entries(routes)) await ctx.route(pattern, (r) => (status === 'abort' ? r.abort() : r.fulfill({ status, body: '{}' })))
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
  await page.goto(BASE + '/', { waitUntil: 'networkidle', timeout: 90000 })
  await page.waitForTimeout(2500)
  return { ctx, page, errors }
}

// `width` is the viewport we asked for. A page wider than its phone screen stretches innerWidth to
// fit (347 at 320 on 59e24262), so every check compares with the asked width, never innerWidth.
async function measure(page, width) {
  return page.evaluate(([src, width]) => {
    const overflowers = eval(src)
    const s = document.querySelector('section[aria-label="For You"]')
    if (!s) return { forYou: false }
    const bands = [...s.querySelectorAll('[data-testid="for-you-band"]')].map((b) => { const r = b.getBoundingClientRect(); return { h: r.height, left: r.left, right: Math.round(r.right), bg: getComputedStyle(b).backgroundColor } })
    const pills = [...s.querySelectorAll('[role="group"][aria-label="Show in For You"] button')].map((b) => { const c = getComputedStyle(b); return { text: b.textContent, pressed: b.getAttribute('aria-pressed'), radius: c.borderRadius, border: c.borderTopWidth, bg: c.backgroundColor } })
    const outlined = [...s.querySelectorAll('*')].filter((el) => parseFloat(getComputedStyle(el).borderTopWidth) > 0 && !el.matches('input')).length
    const row = s.querySelector('[role="group"][aria-label="Show in For You"]')
    const nav = document.querySelector('nav[aria-label="Main"]')
    return {
      forYou: true, viewport: width, laidOutAt: innerWidth, pageWidth: document.scrollingElement.scrollWidth, pageScrollsSideways: document.scrollingElement.scrollWidth > width,
      bands, pills, outlinedElements: outlined, filterRowScrolls: row ? row.scrollWidth > row.clientWidth : null,
      heading: getComputedStyle(s.querySelector('h2')).fontSize + ' ' + getComputedStyle(s.querySelector('h2')).fontWeight,
      groups: s.innerText.split('\n').filter(Boolean).slice(0, 40).join(' | '),
      bottomNav: nav ? getComputedStyle(nav).display : 'none',
      overflowers: overflowers(width),
    }
  }, [overflowers, width])
}

// What pokes past the right edge (the 320px page measured 347px wide on 727c94a8): every element
// whose right edge is past the viewport and that is not inside a sideways-scrolling row.
const overflowers = `(width) => [...document.querySelectorAll('body *')].filter((el) => {
  const r = el.getBoundingClientRect()
  if (r.width === 0 || r.right <= width + 1) return false
  for (let p = el.parentElement; p; p = p.parentElement) { const o = getComputedStyle(p).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden' || o === 'clip') return false }
  return true
}).slice(0, 8).map((el) => ({ tag: el.tagName, cls: String(el.className).slice(0, 80), right: Math.round(el.getBoundingClientRect().right), text: (el.innerText || '').slice(0, 40), inForYou: !!el.closest('section[aria-label="For You"]') }))`

;(async () => {
  const browser = await chromium.launch()
  for (const [who, device] of [['fresh', FRESH], ['proof-fan', 'proof-fan-dev']]) {
    for (const theme of ['dark', 'light']) for (const view of Object.keys(views)) {
      const { ctx, page, errors } = await open(browser, { device, theme, view })
      const fy = page.locator('section[aria-label="For You"]')
      const tag = `${who}-${view}-${theme}`
      if (await fy.count()) {
        await fy.scrollIntoViewIfNeeded()
        await fy.screenshot({ path: `${OUT}/${tag}-for-you.png` })
      }
      if (view === '390') await page.screenshot({ path: `${OUT}/${tag}-whole-page.png`, fullPage: true })
      log(tag, JSON.stringify(await measure(page, views[view].width)), 'errors:', JSON.stringify(errors))
      await ctx.close()
    }
  }

  // Is the 320px overflow new? The same check on the managed dev site (read only).
  {
    const ctx = await browser.newContext({ viewport: views['320'], deviceScaleFactor: 2, isMobile: true, hasTouch: true, timezoneId: 'America/Chicago' })
    const page = await ctx.newPage()
    await page.goto('http://127.0.0.1:3096/', { waitUntil: 'networkidle', timeout: 90000 }); await page.waitForTimeout(2500)
    log('dev-320', JSON.stringify(await page.evaluate(([src, w]) => ({ pageWidth: document.scrollingElement.scrollWidth, overflowers: eval(src)(w) }), [overflowers, 320])))
    await ctx.close()
  }

  // Side by side with v3: the mockup at 390 CSS px next to our 390px dark For You.
  for (const who of ['fresh', 'proof-fan']) {
    const ours = `${OUT}/${who}-390-dark-for-you.png`
    if (!fs.existsSync(ours)) continue
    const p = await (await browser.newContext({ viewport: { width: 840, height: 1000 }, deviceScaleFactor: 2 })).newPage()
    const img = (f) => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64')
    await p.setContent(`<body style="margin:0;background:#222;display:flex;gap:20px;padding:20px;font:14px sans-serif;color:#fff">
      <div><div>Approved mockup v3</div><img src="${img('/tmp/lp-for-you-shots/For-You-Mobile-v3.png')}" style="width:390px"></div>
      <div><div>Branch, 390px dark, real dev data (${who})</div><img src="${img(ours)}" style="width:390px"></div></body>`)
    await p.screenshot({ path: `${OUT}/side-by-side-${who}.png`, fullPage: true })
  }

  // Flows on the proof device at 390 dark.
  {
    const { ctx, page, errors } = await open(browser, { device: 'proof-fan-dev', theme: 'dark', view: '390' })
    const fy = page.locator('section[aria-label="For You"]')
    const pills = fy.locator('[role="group"][aria-label="Show in For You"] button')
    const n = await pills.count()
    if (n > 1) { await pills.nth(1).click(); log('filter', await pills.nth(1).textContent(), 'pressed:', await pills.nth(1).getAttribute('aria-pressed')); await fy.screenshot({ path: `${OUT}/flow-filter.png` }); await pills.nth(0).click() }
    await fy.getByRole('button', { name: 'Personalize' }).click(); await fy.screenshot({ path: `${OUT}/flow-personalize.png` })
    await fy.getByRole('button', { name: 'Done' }).click()
    const community = fy.getByRole('link', { name: /Game community/ })
    if (await community.count()) {
      const href = await community.first().getAttribute('href')
      await community.first().click(); await page.waitForTimeout(3000)
      log('community link', href, 'landed on', page.url(), 'community tab shown:', await page.getByText('Community picks').count() > 0)
      await page.screenshot({ path: `${OUT}/flow-community-tab.png` })
      await page.goBack({ waitUntil: 'networkidle' }); await page.waitForTimeout(2000)
      log('back on Home, For You shown:', await page.locator('section[aria-label="For You"]').count() > 0)
    } else log('community link: none (no earned card from the last 3 days on proof-fan-dev)')
    log('score strip links:', await page.locator('a[href^="/game/"]').count(), 'errors:', JSON.stringify(errors))
    await ctx.close()
  }

  // A real pick from a fresh device: the upcoming "Who wins" question, saved on dev and read back.
  {
    const { ctx, page } = await open(browser, { device: FRESH, theme: 'dark', view: '390' })
    const fy = page.locator('section[aria-label="For You"]')
    const group = fy.locator('[role="group"][aria-label^="Who wins"] button')
    if (await group.count()) {
      const name = await group.first().innerText()
      await group.first().click(); await page.waitForTimeout(3000)
      log('winner pick', name, '->', await fy.getByText(/Saved: |not saved|locked|not show/).first().innerText().catch(() => 'no message'), '| Next game button:', await fy.getByRole('button', { name: 'Next game' }).count() > 0)
      await fy.screenshot({ path: `${OUT}/flow-winner-pick-saved.png` })
    } else log('winner pick: no upcoming game in a pick league right now')
    await ctx.close()
  }

  // Failures and gaps: cards and crowd down, library photos missing.
  {
    const { ctx, page, errors } = await open(browser, { device: 'proof-fan-dev', theme: 'dark', view: '390', routes: { '**/api/collectibles/me*': 500, '**/media/**': 'abort' } })
    const fy = page.locator('section[aria-label="For You"]')
    log('cards down:', await fy.getByText('Your cards could not load right now.').count() > 0, 'errors:', JSON.stringify(errors))
    if (await fy.count()) await fy.screenshot({ path: `${OUT}/fail-cards-and-photos.png` })
    await ctx.close()
  }
  for (const [label, status] of [['crowd down', 500], ['crowd ok', null]]) {
    const ctx = await browser.newContext({ viewport: views['390'], deviceScaleFactor: 2, timezoneId: 'America/Chicago' })
    if (status) await ctx.route('**/api/sports/crowd*', (r) => r.fulfill({ status, body: '{}' }))
    const page = await ctx.newPage()
    await page.goto(BASE + '/game/nhl/401893018#community', { waitUntil: 'networkidle', timeout: 90000 }); await page.waitForTimeout(3000)
    log(label, '#community on LA at VAN (winner and next-goal picks):', (await page.locator('text=Community picks').locator('..').innerText().catch(() => 'no Community section')).replace(/\n/g, ' | '))
    await page.screenshot({ path: `${OUT}/community-${status ? 'failed' : 'real'}.png` })
    await page.getByRole('button', { name: /Box Score/i }).first().click().catch(() => {})
    await ctx.close()
  }
  await browser.close()
})()
JS
cd /root/legendarypicks && NODE_PATH=/root/legendarypicks/node_modules node /tmp/lp-for-you-shots/shot.cjs
```

## 4. Hand back, then clean up

```bash
mkdir -p /mnt/project-files/legendarypicks/for-you-v3 2>/dev/null && cp /tmp/lp-for-you-shots/out/* /mnt/project-files/legendarypicks/for-you-v3/ 2>/dev/null; ls /tmp/lp-for-you-shots/out
git -C /root/lp-for-you log -1 --format=%H
tmux kill-session -t lp-for-you; sleep 2; ss -ltnp | grep ':3197 ' || echo "3197 stopped"
cd /root/legendarypicks && git worktree remove --force /root/lp-for-you
```

Send back: the tested commit, the jest/tsc/pytest tails, `checks.txt`, both side-by-side PNGs and the
per-view For You PNGs. What to look for in `checks.txt`:

- `overflowers` lists only the header's Go Pro button at 320, the same on `dev-320` (it is on dev today and is
  left for its own fix); nothing inside For You. `pageWidth` equals `viewport` at 390, 430 and desktop.
- After the merge into dev: on the proof device, the earned card's count line and its game's Community
  tab "Next goal picks" give the same numbers for that goal.
- Every band `h` is 10, `left` 0 and `right` equals the viewport; `bg` is `rgb(0, 0, 0)` in dark and
  `rgb(245, 246, 248)` in light. `pageScrollsSideways` is false at every width.
- Pills: `radius` fully round, `border` 0px, exactly one `pressed: "true"`. `outlinedElements` 0.
- Heading `30px 900`. Fresh device: no "Card earned" (private activity stays on its own device).
- Flows: the filter pill pressed, Personalize opens and closes, Game community lands on
  `#community` with "Community picks" shown, Back returns to Home with For You, the winner pick reads
  "Saved: <team> to win…" and stays on that game with a Next game button, "cards down" true, crowd down shows "Picks unavailable.", and no page errors.
