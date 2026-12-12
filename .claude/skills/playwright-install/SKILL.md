---
name: playwright-install
description: MUST load before launching any Playwright browser on this box, whether a headless screenshot, a page probe, a browser test, or any "run it in Chromium" check. Says where the Node and Python Playwright installs and the browser cache live, which Chromium revision each copy expects, which launch call works, and why the default Python launch fails with "Executable doesn't exist at .../chromium-1140/...". Triggers on playwright, chromium, headless, screenshot, browser test, "Executable doesn't exist", BROWSER env var, ms-playwright, and any browser check of a page.
---

# Playwright on this machine

Load this before touching a browser. The install is split across three places, and
the copies do not agree on Chromium revision.

## Where each piece lives

| Piece | Path | Version |
|---|---|---|
| Node Playwright | `/root/legendarypicks/node_modules/playwright` and `.../playwright-core` | 1.60.0 |
| Browser cache (installed by the Node copy) | `/root/.cache/ms-playwright/` | see below |
| Python Playwright | `/root/.local/lib/python3.8/site-packages/playwright` | 1.48.0 |
| Python on PATH | `/usr/bin/python3`, `/bin/python3` also import `playwright` | version not checked |
| Repo copy | `package.json` in `gridiron-physics-min-det-seeds` declares `playwright ^1.64.1` | **no `node_modules` installed**, so it cannot launch until `npm install` |

Browser cache contents:

- `chromium-1223/chrome-linux64/chrome` (Chrome 148.0.7778.96)
- `chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell` (same version, headless only)
- `ffmpeg-1011/ffmpeg-linux`
- `.links/` records which package installed the cache. It points at `/root/legendarypicks/node_modules/playwright-core`.

The Python copy expects revision **1140** (Chrome 130.0.6723.31). That revision is **not in the cache**.

## Known traps

- **Stale `BROWSER` env var.** The environment sets
  `BROWSER=/root/.cache/ms-playwright/chromium-1140/chrome-linux/chrome`. That file does not exist.
  Any launch that reads it fails.
- **Python default launch fails.** `p.chromium.launch()` in Python 1.48 looks for revision 1140
  and reports `Executable doesn't exist at /root/.cache/ms-playwright/chromium-1140/chrome-linux/chrome`.
  Pass `executable_path` (below). Do not run `playwright install` to fix it unless the user asks:
  that downloads about 150 MB.
- **Headless WebGL is slow.** Software GL on this box runs at a low frame rate. Playback clocks
  that advance by `min(0.06, dt)` per frame therefore run slower than wall time. A 30-second
  probe can cover only a few seconds of clip time. Measure progress (the scrubber value) before
  concluding that playback is stuck.

## Launch recipes

Node, from `/root/legendarypicks` (the default launch works, verified against chromium 148):

```js
const { chromium } = require('playwright');
const browser = await chromium.launch();   // resolves the cached chromium-1223
```

Python, headless (verified against a live page):

```python
from playwright.sync_api import sync_playwright
EXE = "/root/.cache/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-linux64/chrome-headless-shell"
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=EXE)
```

Python, headed (not verified here; needs a display):

```python
EXE = "/root/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome"
```

Run Python probes from a scratch directory, not from inside a repo, so the repo's files are not
imported by accident.

## Checks before relying on a browser run

1. `ls /root/.cache/ms-playwright/` shows `chromium-1223` and `chromium_headless_shell-1223`.
2. The chosen executable path exists (`test -x "<path>"`).
3. A page load reports no `pageerror` events. A launch that fails before the page loads is an
   install problem, not a page result.
