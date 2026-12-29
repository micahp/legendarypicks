# Server verification before merging Home fixes into dev

Review `fix/home-live-recovery` in `micahp/legendarypicks`. Code commit `19f2440bfcade11ad897a878d6e613e11143fe7d` was built on `e484dbbaf0c3eed436928228f9e314c0d363340a`. The handoff follows it. Verify the actual branch tip integrated with current dev. Leave production, managed servers, tunnel, installed timers and live databases alone. Do not deploy. Report any blocked check as unverified.

## 1. Pin the comparison and protect the host

- Read AGENTS.md, CLAUDE.md, the applicable repository skills, docs/DEV-STANDARDS.md and docs/specifications/{HOME-EDITION,HOME-FOR-YOU-COMMUNITY,HOMEPAGE-LIVE-UPCOMING-PAST,ATHLETE-PHOTO-LIBRARY,EARNED-COLLECTIBLES,GAME-HIGHLIGHTS}.md. Read the December 28 NFL coverage report under docs/evaluation/nfl-prop-coverage, the latest relevant context and any newer Home performance or image audit work, including uncommitted changes in the managed checkout. Inspect the actual code. Run scripts/prior_art.py for the relevant topics.
- Check uptime, free -h, df -h, df -i and du -sh for the target filesystem, worktrees, databases, media and caches. Only about 7.5 GB was recently reported free. Estimate peak disk and memory before any worktree, database copy or build. Reuse verified isolated fixtures and one build directory at a time. Use a small representative SQLite fixture or a consistent existing backup. Never duplicate the entire media archive, copy a live WAL database with cp, run ingestion on live data or remove someone else's files. Follow repository headroom limits.
- Fetch without switching the managed checkout. Record both SHAs. Check whether newer loading fixes or a separate card-image audit overlap. Preserve both behaviors. If there is a conflict, inspect and resolve in isolation, document the resolution and rerun all affected checks.

```bash
cd /root/legendarypicks
git status --short --branch
git fetch origin dev fix/home-live-recovery
BASE=$(git rev-parse origin/dev)
TIP=$(git rev-parse origin/fix/home-live-recovery)
printf '%s\n' "$BASE" "$TIP"
git merge-base --is-ancestor 19f2440bfcade11ad897a878d6e613e11143fe7d "$TIP"
git log --oneline "$BASE..$TIP"
git diff --stat "$BASE...$TIP"
git diff --check "$BASE...$TIP"
```

Stop if ancestry or integrity fails. Use a fresh detached worktree at BASE for baseline tests. In that isolated worktree integrate TIP with `git merge --no-ff --no-commit "$TIP"` after capturing the baseline. Record `git write-tree` for the tested candidate. Ensure no stale build output crosses runs. Do not switch branches in /root/legendarypicks.

## 2. Run baseline and candidate with identical dependencies and fixtures

Use the installed canonical Python runtime. Link the existing web dependencies only as described in repo guidance. Never run npm, npx or yarn in a worktree. Before running tests ensure DB, media, caches, new audit output and all write targets resolve to disposable sandbox paths. Check environment overrides and symlinks. Disable external writes and paid calls. Use the project's offline fixture setup. Run sequentially, retain full output and exit codes, and continue collecting independent evidence after a failure.

From the isolated checkout with LP_DB_PATH and LP_EDITORIAL_MEDIA set to isolated locations, run these commands separately. Use the candidate-only lock test on the candidate and replay the equivalent lock scenario on both revisions.

```bash
N=/root/legendarypicks/node_modules/.bin
PY=/root/legendarypicks/backend/venv/bin/python
(cd backend && "$PY" -m unittest -v test_athlete_photo_library.HomeShowsOnlyRealPhotos.test_home_hits_and_misses_do_not_wait_for_the_ingest_writer)
(cd backend && "$PY" -m pytest -q test_athlete_photo_library.py test_editorial_images.py test_recap_photos.py test_home_edition.py test_home_live.py test_collectibles.py test_collectibles_api.py test_settlement_nfl.py test_nfl_prop_market_history.py)
"$N/jest" components/HomeEdition components/Game components/Props lib/nhlGoals.test.ts --runInBand --no-cache
"$N/tsc" --noEmit --incremental false -p .
node --test mobile/tests/homeEdition.test.cjs mobile/tests/homeEditionFeed.test.cjs mobile/tests/scoreStrip.test.cjs mobile/tests/gameStoryFeed.test.cjs mobile/tests/collectibles.test.cjs
```

Run the full offline backend, web and mobile suites plus a production Next build with the repo's normal prerequisites. Check for real failures even if the build ignores type errors. Compare exact failing tests, stacks, skipped tests and warnings against the fresh BASE. Previously reported failures include missing fetch in locked prop history, OVER/UNDER chip matching, two World Cup polling assertions and 16 backend failures. Do not assume any still exist or waive a new failure on that basis. No fixture weakening, disabled assertions or hidden failures.

## 3. Exercise the integrated runtime

Use the candidate backend and candidate frontend together. Use the authorized isolated test harness or an in-process API client and browser route replay from that candidate. Never point candidate UI tests at the unchanged managed API and count them as integrated proof. Do not start or restart managed services. Label fixture, browser, device and live evidence separately.

### Home latency and writes

- Exercise GET /api/home/edition, /api/home/live and /api/home/research with cold, warm and expired caches. Compare the same slate, clock, real player IDs and provider inputs on BASE and candidate. Record request times, payload sizes, row counts, lead content, free vs locked windows and image URLs. Verify native Home reads the payload too.
- In an isolated WAL database hold BEGIN IMMEDIATE on a second connection. Test 4 and 20 usable photo hits, a mixture of hits and misses, a cold library and missing media. Trace SQL on the request connection. No per-slot logging, queue writes or photo schema creation there. Check the response finishes while the lock is still held. Release in finally, drain the worker and reconcile every expected audit row and free job, including priority, duplicates and absence of paid jobs. Test concurrent requests, worker errors, backlog saturation and restart. The in-process queue is bounded and can lose work on overflow, lock timeout or abrupt shutdown. Require visible diagnostics and document loss handling.
- If a separate per-build image audit exists, confirm it records the intended athlete, game, exact rendered text, selected URL or fallback reason and timestamp for each build. Verify historical retrieval across dates, deduplication, disk growth and no request-time lock coupling. The existing lookup log alone does not prove this.
- Repeat with stored leads due for recheck and with missing leads. Trace story_lead.get_lead, player histories, box-score coverage, provider health and all SQLite writes independently. The patch moves photo work only. Measure cold and concurrent requests during contention against the phone's roughly eight-second deadline. Block on a reproduced timeout, silently missing valid content or unexplained regression. If lead computation still stalls, report its timings and fix and retest before merge. A fast cached response cannot clear this gate.

### Scores, kickoff and picks

- Replay the saved 14-game edition. Fail all leagues on the first HTTP 200 live response with an empty scoreboard and populated failed list. Retain all 14 stale rows and schedule another visible refresh. Test partial outage, HTTP failure, stale timestamp, recovery, hidden tab and resume, midnight carryover and corrected finals. No duplicate timers or backward state transitions. An empty healthy slate must remain distinct from an outage.
- Move NHL 401893013 from pregame through live and final while holding the edition constant. Verify the score strip, phase, carousel, discovery and free cards, Trending, default board, league filters, search and a delayed Pro response. No active pregame offer survives kickoff. Keep the frozen provider, line, timestamp and history. Check cancellation, postponement, a delayed start and stale data. Exercise guest, Free and Pro with no access leakage.
- Replay LA at Vancouver 401893018. Save a next-goal pick, confirm the server readback, change the score, keep settlement pending, then settle with no further score change. The question reopens on the next successful visible refresh after the server says open. Test overturned goals, transient failure, late responses racing a save, duplicate submits and final grading. Check that the card appears once for the correct owner. Verify actual installed timer cadence read-only. The five-minute goal confirmation window and scheduled grading are separate. Check at most two selected live NHL games and no repeated options fetch for an unchanged open market.

### Playback and rendering

- At phone widths 320, 390 and 430 and on desktop, check both themes, signed-out and returning users. Exercise a real supported development clip and capture advancing timestamps. During standalone playback add three newer clips, remove the original from the refresh and move the game to final. The same player node must stay mounted, time must advance, the badge must update and unrelated games must transition. On close or completion reconcile the feed. Test switching clips, radio stopping, Watch All advancement, new arrivals, failure, retry and end of queue.
- Verify the production build keeps the NHL development endpoint disabled and shows clearly labeled publisher links. No false Play or Watch All controls. Do not bypass provider restrictions. Production continuous playback remains unavailable without an eligible source. Report real playback as unverified if only a mocked player was exercised.

## 4. Merge decision and evidence

Return BASE, TIP, tested tree, command exit codes, baseline-only and candidate-only failures, before/after timings and counts, SQL evidence, API samples, screenshots, playback proof, disk before/after and every unresolved issue. Redact credentials, account IDs and device IDs. Leave dev unchanged if any required check is blocked, a regression remains, or the tested candidate changes. Do not treat this handoff as production authorization.

Only with merge authorization and all gates satisfied, refetch both refs and confirm they match the tested inputs. If either moved, integrate again and rerun affected checks. Merge the tested tree through the normal dev workflow without force, confirm the resulting tree matches, and repeat read-only smoke checks against managed dev once it is serving that revision. Report the merge SHA and any unverified deployed behavior. Clean up only disposable files created for this verification.
