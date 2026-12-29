# NFL prop history: market coverage, 2026-12-28

## Review after bringing in dev

Pi merged clean dev `3eabd1aa` into the feature branch at `48518360`. Dev advanced during verification, and the branch subsequently took `6b420728` at merge `1034b71e`. The bulk database replay used `706294f7`, the published-zero recheck used `cb5df9d0`, and the final consumer changes are at `6da4dd06`. Database writes used SQLite backups of dev and prod. The managed checkout, live databases and installed units were left alone.

### Settlement and chart evidence

Both paths read the same NFL log values. A missing row supplies a numeric zero only when the relevant snap count is positive and the weekly release contains stats for both clubs in that game. Existing partial rows require published components or explicit no-usage counts. An explicit DNP or a confirmed inactive status can void an entry. Conflicting participation evidence leaves the grade pending. Longest-play values withheld by the reconciliation job stay missing. The settlement path keeps fractional sacks. Existing grades stay in place.

| Replay | Original prop buttons with a chart | Current prop buttons with history | Historical log rows from prior capture retained |
|---|---:|---:|---:|
| Dev copy | 266 / 266 | 282 / 282 | 303,384 / 303,384 |
| Prod copy | 266 / 266 | 284 / 288 | 303,384 / 303,384 |

Chromium at 390 px clicked every original button on each copy using the branch’s actual `GameProps` and `PropChart` components with replayed handler responses. There were zero page errors. The 266 include the 28 original problem lines and both sides of each. The historical log comparison found zero changed values among the keys already stored. The four new prod buttons without history are receiving yards and receptions for Cedrick Wilson. Their player ID `24438` is the retired player. The active player is Cedrick Wilson Jr. `24439`, who has 78 logs on this copy. Keep this separate from the ten identity exceptions listed below. The lines stayed on their existing records.

### Two-database grading reconciliation

The audit covered all 31 stored NFL markets and passed on both backups. Every market has a chart and settlement mapping. Coverage was 4,133 of 4,200 player-market pairs on dev and 4,143 of 4,212 on prod. The recent-window audit used by the daily job also passed on both.

| Copy | Previously graded numeric rows that match history | New numeric result rows | New voids | Left pending |
|---|---:|---:|---:|---:|
| Dev | 743,669 | 69,379 | 13,798 | 16,338 |
| Prod | 739,454 | 67,829 | 2,192 | 28,250 |

The replay attempted every linked NFL game through December 28 with at least one ungraded prop. The wider historical scope explains the difference from Pi’s 2026-only grading counts below. There were zero processing errors, zero changes to existing grades and zero discrepancies between new numeric results and their chart values or line verdicts. A separate check of distinct newly graded 2026 player-game-market values found 1,566 explicit, complete cached ESPN box-score matches on dev and 1,575 on prod, with zero disagreements. The other 5,205 dev and 5,162 prod comparisons lacked a completed summary, a corresponding ESPN market, or all explicit components needed for comparison.

The table counts existing graded rows rather than unique bets or games. All other tested market comparisons matched.

| Market | Cause | Dev rows | Prod rows |
|---|---|---:|---:|
| Field goals made | August event has no regular-season schedule match | 64 | 60 |
| Passing yards | August event has no regular-season schedule match | 266 | 268 |
| Receiving yards | August event has no regular-season schedule match | 286 | 298 |
| Rushing yards | August event has no regular-season schedule match | 194 | 194 |
| Longest reception | Reconciliation withheld two Thanksgiving lateral values, or there is no published longest catch for a legacy zero | 46 | 44 |
| Longest rushing attempt | Legacy grades of zero for games with no reconciled longest run | 10 | 10 |
| Receiving yards and receptions | Greg Desrosiers Jr. has an ESPN result but no weekly log joined to his player record | 4 | 4 |
| Rushing attempts and rushing + receiving yards | Greg Desrosiers Jr. has an ESPN result but no weekly log joined to his player record | 8 | 8 |
| Rushing yards | Greg Desrosiers Jr. has an ESPN result but no weekly log joined to his player record | 22 | 22 |
| Interceptions thrown, pass attempts, pass completions and passing touchdowns | The bulk replay lacked the passing zeros for Jalon Daniels and Jameis Winston | 0 | 16 |
| Kicking points | Seven ESPN PTS cells disagree with 3 × FG + XP | 106 | 108 |
| Targets | Luther Burden III on November 8. ESPN has 9 and the weekly log has 10 | 4 | 4 |
| Rushing yards | ESPN has 74 for Bo Nix on October 25 and 150 for Blake Corum on December 20. Weekly logs have 73 and 149 | 248 | 0 |
| Passing + rushing yards | The Bo Nix rushing-yard discrepancy, 296 versus 295 combined | 86 | 0 |
| Rushing + receiving yards | The Blake Corum rushing-yard discrepancy, 155 versus 154 combined | 124 | 0 |

The seven kicker games are Evan McPherson on November 15 (8 weekly points vs 7 already graded), Cameron Dicker on November 22 (6 vs 5), Riley Patterson on November 22 (7 vs 6), Ryan Fitzgerald on November 22 (9 vs 10), Cairo Santos on November 26 (7 vs 6), Jake Moody on November 29 (2 vs 3) and Will Reichard on November 29 (4 vs 3). Per-row reconciliation evidence is in the two `*.reconciliation.json` captures.

The sixteen historical passing comparisons on prod led to one more fix. On October 25 both quarterbacks played and ran. The weekly file explicitly reports zero passing attempts, completions, touchdowns and interceptions. The older ingest omitted that role group. The additive backfill now retains those four published cells, and fresh history requests returned all eight zeros on both copies. The settlement guard also now requires complete components when it uses an NFL box score. A read-only check found no newly graded nonzero compound without a paired weekly log, so that guard does not invalidate the bulk replay’s numeric compound grades.

### NFL sample sizes and frontend baseline

NFL `hit_rate_n` counts graded games. `hit_rate_pushes` counts pushes in the same chronological window. In the L5 example, three wins, one loss and one push yield 75%, four graded results and five bars. An all-push window has no rate. The game chart, board chips and featured research show the corrected rate. The public home and game preview components also handle frozen windows with the old stored percentage.

NBA has the same count mismatch. Among the first 30 distinct integer points lines sorted by player and line on the prod copy since December 21, 15 had an L10 push, with 17 pushes across 300 displayed games. Domantas Sabonis at 14.0 points had ten displayed games, nine graded and one push. The reported rate was 44.4%, with `hit_rate_n.l10` incorrectly reading ten. NBA behavior was left for separate review.

The two requested Jest files returned seven passes and two failures on clean dev, the dev merge and the follow-up. All three runs used Node `v20.19.2`, the same linked dependencies and `--runInBand --silent --no-cache`.

| Test | Clean dev `3eabd1aa` | Merge `48518360` | Follow-up | Cause |
|---|---|---|---|---|
| `locked prop history › shows what Pro unlocks and links back to the same research after checkout` | `ReferenceError: fetch is not defined` | Same | Same | The Jest fixture lacks `fetch`. Mounting the pre-existing NFL chart starts a teammates request. |
| `prices on the offer row › keeps OVER and UNDER together in one group, so they wrap as a pair` | Expected length 2, received 0 | Same | Same | The fixture searches whole-element text for exactly OVER or UNDER. Both interactive chips already include the caret in their text. |

The final Game, Props and HomeEdition run returned 130 passes and four failures. The other two are the World Cup live-context polling tests. Clean dev reproduced the missing `Opening read` and `Keep this read` assertions. The current component does not render the fixture’s `read` array. Assertions and fixtures for those existing failures were left intact. The six focused web suites returned 43 passes. The two original regressions were also reproduced on clean `6b420728` and on the branch after the second dev merge.

The native Home carousel arrived in the second dev merge. It now shows the graded denominator, keeps the chronological window and renders a dash when every game pushed. The native prop board and chart use the same rules, including a neutral bar for pushes and the correct NFL season. The historical-book-line endpoint keeps pushes in the selected window for teammate filters. The final affected backend group passed 94 tests, and all 173 mobile logic tests passed. Native JSX parsed successfully. No physical-device build was part of this verification.

### Provider alerts

The stored NFL sources were Bovada and eleven RotoWire book labels. No direct Underdog or PrizePicks NFL job is registered. The RotoWire archive replay injected unknown type `99991` and renamed type `13`. It wrote 18 valid rows to an isolated database, logged ten affected provider lines for each finding, and exited 4. The real provider runner recorded the failure and exited 1 even though the second provider succeeded. This is the exit that the existing unit handles through `OnFailure`.

The Bovada coupon exposed a stable `marketTypeId` in addition to per-offer IDs. Replay of the saved coupon renamed type `121348` and added type `99991`. The CLI logged one affected line for each, handed 92 valid rows to an intercepted ingestion sink and exited 4. Known unsupported markets and non-player or non-O/U offers are excluded at the boundary. The downstream database audit remains independent. The scheduled audit accepts an empty recent window entirely inside March–July. Explicit event and open-ended historical audits still fail on empty inputs.

### Whole-backend run

The offline full backend run returned 4,606 passed, 17 failed, 40 skipped, five expected failures and 154 passing subtests. One failure came from the branch changing the Bovada CLI’s in-process exit contract. Commit `c882f240` restored it. The exact failing test passed afterward, and the saved Bovada replay still emitted the alerts and exited 4.

The other sixteen failures reproduced on clean `3eabd1aa` with the same generated fixture database. Twelve were the team-vocabulary and league-search assertions that expect populated data in that fixture. The other four were the ESPN weekly-projection mapping fixture, the stored narrative baseline, the prior-art context test and the installed spine schema pin. The focused backend run following the settlement and passing-zero changes passed 261 tests. The complete backend run preceded the final CLI and consumer edits. Their affected suites were rerun separately.

### Daily job and monitoring

The cached weekly and longest-play steps and the seven-day market audit ran successfully for both backups under the daily job’s real step runner. A separate offline replay of the entire job ran both environments and returned exit 1 with six named failures. ADP could not reach its upstream in either environment, roster sync hit the reduced 45-second replay budget, and the legacy `nfl_data_py` play-by-play import failed while handling the blocked download. Weekly stats, longest plays, season stats, applicable share builders and the market audit completed. The transactions script printed an offline upstream error but returned 0. The runner’s ordinary failure handling worked and reached the prod copy after dev failed.

The installed props unit and its alert unit were inspected read-only. The command propagates the runner’s failure and has an `OnFailure` hook to the operator journal. The replay verified the failure ledger and unit exit path without triggering the installed service.

### The denominator change

Pi’s earlier copy had 4,193 distinct prod player-market pairs. The later live baseline and the fresh prod copy each had 4,212 under the same normalized key. The earlier set is a strict subset. Zero pairs were removed, consolidated or renamed. The 19 new pairs came in later RotoWire captures on December 28 at 6:36 p.m. or 7:05 p.m. CT.

| Player | New markets | Pairs |
|---|---|---:|
| Drew Allar | Interceptions thrown, pass attempts, pass completions, passing + rushing yards, passing touchdowns, rush attempts, rushing + receiving touchdowns | 7 |
| Cade Klubnik | Interceptions thrown, pass attempts, pass completions, passing + rushing yards, passing touchdowns, rush attempts, rushing yards | 7 |
| Tay Martin | Receptions | 1 |
| Jonnu Smith | Rushing + receiving touchdowns | 1 |
| Tyler Warren | Rushing + receiving touchdowns | 1 |
| Cedrick Wilson | Receiving yards, receptions | 2 |

### Commands and evidence

From the feature worktree, run the frontend baseline command on each of the three revisions above.

```bash
/usr/bin/node node_modules/jest/bin/jest.js --runInBand --silent --no-cache \
  components/Props/LockedResearch.test.tsx components/Props/SlatePlayerOffers.test.tsx

/usr/bin/node node_modules/jest/bin/jest.js --runInBand --silent --no-cache \
  components/Props components/Game components/HomeEdition
/usr/bin/node --test --test-concurrency=2 mobile/tests/*.test.cjs
```

From `backend/`, only pass the detached backup paths to the verification commands. Saved payloads, the settlement reconciliation and the browser replay are in `/root/lp-nfl-prop-verify.J8WWQO` on the verification host.

```bash
export LP_ROTOWIRE_ARCHIVE=/root/legendarypicks/backend/data/rotowire-archive
unshare -n lp-python -m pytest -q --tb=short
unshare -n lp-python -m pytest -q test_props_without_filter.py test_prop_history_fix.py \
  test_nfl_prop_market_history.py test_props_history.py

proof=/root/lp-nfl-prop-verify.J8WWQO
for db in picks.dev.db picks.db; do
  unshare -n lp-python audit_nfl_prop_markets.py --db "$proof/$db" --check --json
  unshare -n lp-python "$proof/original-board.py" "$proof/$db"
done
```

The Chromium replay command from the worktree root is `node "$proof/browser.cjs" "$proof/$db.original-board.json"` for each backup. `reconcile.py` takes one backup path and attempts new grades before comparing all numeric grades against the branch history handler. Use a fresh copy for another newly graded count. The verification used zero ESPN requests. `boxscore-crosscheck.py` rechecks the completed stored summaries, `verify-pass-zero.py` checks the follow-up backfill on a copy and `nfl-daily-offline.sh` is the daily replay with backup paths, copied cache and local logging.

## Original branch evaluation at 5abaa403


Every NFL prop market we hold now has a chart field and a settlement field. On a copy of prod, 4,122 of 4,193 player-market pairs chart (98%). Before, 2,283 of 4,212 did (54%).

Nothing here is merged or deployed. Prod and dev were only read. All writes went to copies of both databases.

## The regression game: Giants at Lions, 401873155

| | Before | After |
|---|---|---|
| Prod copy, player-market pairs with history | 75 of 133 | 133 of 133 |
| Dev copy | 75 of 132 | 141 of 141 |

The original audit counted 28 of 132 pairs with no history. Those 28 are sacks 11, longest reception 9, longest rush 4, longest completion 2 and kicking points 2. The other 30 were name mappings that were an unsaved edit in the dev checkout at the time. This branch includes that edit.

In a browser, against the prod copy, all 266 prop buttons on the game page (133 Over, 133 Under) drew a chart with no page errors.

## What was wrong

| Market | Cause | Fix |
|---|---|---|
| Sacks, tackles | The weekly nflverse file has them. The ingest dropped them | Stored as published, half sacks kept |
| Longest catch, run, completion | No publisher column in the weekly file | New `ingest_nfl_longest_plays.py`, from the published play-by-play |
| Kicking points | Parts were stored, never mapped | 3 per field goal, 1 per extra point |
| Solo and assisted tackles, tackles + assists, fumbles lost | RotoWire sends them. The ingest threw them away | Now ingested, charted and settled |
| 8 market names | No settlement field, so never graded | Mapped, NFL only |

## Rules for the longest play

- Two-point tries do not count. Plays wiped out by a penalty have no yards in the file.
- Overtime counts. A lone catch for a loss is a negative number.
- A lateral gives each player his own part. The passer gets the whole gain.
- Each player's plays must add up to his published total and count. If not, the value is left out and counted. This happened 68 times in about 121,000 values from 2010 to 2026, all in plays with laterals.

## Zero, inactive and missing

- **Zero:** the player had a chance and got nothing, or a snap count shows he was on the field.
- **Inactive:** no row and no snaps. The game is not in the chart.
- **Missing:** the value is left out, never written as zero.

nflverse gives no weekly row to a player with an empty line. Of 3,563 games played by pass rushers with sack lines this season, 257 had no row. Those zeros were missing, so over rates read too high. **The same fault affected receptions, targets, yards, attempts and touchdowns, so those charts gain zero games too.** Settlement already graded those games as 0.

Snap counts are stored from 2024 (dev) and 2025 (prod). Before that, a game with no target stays out.

## Pushes and season

- A result exactly on the line was counted as a hit for Over and for Under. For NFL it is now a push: gray, and out of the rate.
- The season rate used every game we hold, up to 100. For NFL it now uses this season.
- Other leagues except NBA still count a push as a hit and still use every game for season. That was not changed.

## Checks against independent box scores

191 stored ESPN box scores from 2026. No new requests.

| Stat | Matches |
|---|---|
| Longest rush | 1,534 of 1,534 |
| Longest reception | 3,043 of 3,045 (2 are double laterals, left out) |
| Sacks | 8,115 of 8,118 (3 have no nflverse row) |
| Extra points | 381 of 381 |
| Kicking points | 374 of 381 (ESPN's total contradicts its own field goals and extra points in the other 7) |
| Fumbles lost | 12,467 of 12,467 |
| Total tackles | 8,083 of 8,118 |

Chart values were also compared with every graded NFL result. Prod copy: the only differences are those 7 kicker games and one target count (Luther Burden III, Nov 8, 9 against 10).

ESPN has no longest completion. It is checked only by the rule that a passer's plays add up to his published yards.

## Every market, prod copy

| Market | Lines (prod) | Books | Pairs | Charted before | Charted after | Median games | Settled before |
|---|---|---|---|---|---|---|---|
| `receiving_yards` | 285,841 | 12 | 464 | 434 | 445 | 37 | yes |
| `rushing_yards` | 136,478 | 12 | 239 | 221 | 225 | 35 | yes |
| `passing_yards` | 92,108 | 12 | 93 | 86 | 86 | 25 | yes |
| `receptions` | 73,269 | 11 | 413 | 404 | 405 | 45 | yes |
| `rushing_receiving_yards` | 61,378 | 11 | 174 | 172 | 172 | 48 | yes |
| `passing_rushing_yards` | 49,962 | 10 | 62 | 64 | 62 | 62 | yes |
| `rush_attempts` | 25,490 | 9 | 188 | 189 | 187 | 48 | yes |
| `pass_attempts` | 16,394 | 10 | 62 | 64 | 62 | 60 | yes |
| `pass_completions` | 13,880 | 9 | 62 | 64 | 62 | 60 | yes |
| `longest_reception` | 10,674 | 1 | 310 | 0 | 308 | 49 | yes |
| `sacks` | 10,294 | 5 | 296 | 0 | 292 | 70 | yes |
| `targets` | 9,568 | 2 | 303 | 296 | 297 | 52 | yes |
| `passing_touchdowns` | 8,732 | 11 | 62 | 0 | 62 | 60 | yes |
| `interceptions_thrown` | 7,760 | 11 | 62 | 0 | 62 | 60 | yes |
| `kicking_points` | 7,636 | 7 | 39 | 0 | 39 | 80 | yes |
| `total_rush_attempts` | 6,646 | 1 | 187 | 0 | 187 | 48 | yes |
| `total_touchdowns` | 4,002 | 2 | 267 | 262 | 263 | 59 | yes |
| `longest_rushing_attempt` | 3,290 | 1 | 147 | 0 | 147 | 48 | yes |
| `field_goals_made` | 3,082 | 5 | 39 | 0 | 39 | 80 | yes |
| `total_passing_attempts` | 2,628 | 1 | 63 | 0 | 63 | 51 | yes |
| `total_completions` | 2,266 | 1 | 63 | 0 | 63 | 51 | no |
| `rushing_receiving_touchdowns` | 1,956 | 3 | 230 | 0 | 226 | 49 | no |
| `longest_pass_completion` | 1,894 | 1 | 61 | 0 | 61 | 51 | no |
| `total_passing_touchdowns` | 1,687 | 1 | 62 | 0 | 62 | 51 | yes |
| `extra_points_made` | 1,672 | 3 | 39 | 0 | 39 | 80 | no |
| `total_interceptions_thrown` | 1,150 | 1 | 63 | 0 | 63 | 51 | no |
| `total_kicking_points` | 780 | 1 | 31 | 0 | 31 | 100 | yes |
| `total_longest_rushing_attempt_o/u` | 234 | 1 | 74 | 0 | 74 | 67 | no |
| `rushing_touchdowns` | 172 | 2 | 27 | 27 | 27 | 81 | no |
| `tackles` | 14 | 1 | 7 | 0 | 7 | 78 | yes |
| `total_rushing_attempts` | 8 | 1 | 4 | 0 | 4 | 65 | no |

Pairs with no history after the change: 71 on prod.

- **32: the stats are on another row for the same person.** See below.
- **33:** no NFL regular season or playoff stat row, mostly preseason players.
- **6:** the player has rows, but none for that market.

Not available: Completion Percentage. RotoWire sends it. It is a ratio, and no stored field answers it. Fantasy Score stays out because the book does not publish its formula.

## Row counts and unrelated data

303,384 NFL log rows on each copy. None lost, none added. **No stored value changed.** On prod, 5,340 rows from 2024 had no game id or date, so they charted without a date. They now have both. Row counts and stat sizes in the nine other leagues are the same.

One dev game gained data: Jahmyr Gibbs, 2024-09-22, a 20-yard lateral touchdown.

## Settlement on the copies

| | Prod copy | Dev copy |
|---|---|---|
| Lines newly graded | 8,392 | 9,754 |
| Old results changed | 0 | 0 |

ESPN lists some return touchdowns twice (3 of 5 this season). That would grade one score as two. Fixed. No stored line was affected.

## Daily job on the copies

10 min 45 s for both databases. The new steps take 5 s (longest plays) and 43 s (market check) per database. `TimeoutStartSec` goes from 5400 to 6600.

`roster_sync.py` failed on both copies. ESPN refused the calls (403). It passed at 04:10 and 17:03 the same day on the real databases. This branch does not change it.

The market check exits 1 when a book adds a market nobody has mapped. That fails the daily job, so the existing alert fires.

## Open problems

1. **Player identity.** RotoWire ids point at the wrong row for ten players: Marvin Harrison and Oronde Gadsden (the lines are on the retired fathers), Omar Cooper, Ted Hurst, Kevin Coleman, Harrison Wallace, Rueben Bain, Anthony Hill, Harold Perkins, Jeremiah Trotter. The fix moves stored and graded lines, so it needs its own review.
2. **7 kicker games are graded on ESPN's wrong total.** 108 prod lines carry that total. Not every one has a wrong result. They were not regraded.
3. **Timing.** nflverse publishes a day or so after a game. Snap counts come on Tuesday. Until then a zero game with no row is missing.
4. **Home and Away filters** are empty for NFL. The logs do not store the venue. This is not new.

## Production deployment

Not done. Needs the owner's go.

**Read first.** `/root/legendarypicks` is the checkout that the daily job runs from, for dev and prod. When this branch reaches that folder, the next 04:10 run writes the new fields to the prod database, even with no prod release. The RotoWire ingest code is in the same folder, so the four new markets can start to arrive then too.

1. Back up prod with `/root/lp-data/backups/backup_prod.py`.
2. Backfill, from `backend/`. It only adds fields. Prod's current code ignores them, so it is safe before the release.

```bash
export LP_DB_PATH=/root/legendarypicks/backend/data/picks.db
for y in $(seq 2010 2026); do
  lp-python ingest_nfl_weekly_stats.py --year $y --all-positions --add-missing-keys
done
lp-python ingest_nfl_longest_plays.py --from-year 2010 --year 2026
```

It took under 2 minutes with the files already downloaded. The files are 359 MB. They go to `/tmp` unless `--cache-dir` is set. The database file does not grow by a measurable amount.

3. Release the backend and the frontend. The chart needs both.
   - From dev: prod also needs six schema updates that belong to other work (predictions, participation, collectibles). `migrate_schema.py --apply` took 15 minutes on the prod copy while the server was busy, and needs 4.7 GB free for its own backup.
   - Alone: cherry-pick this branch onto the prod revision. This route was not tested.
4. Install `ops/systemd/legendarypicks-nfl-daily.service` and reload systemd.
5. Check: `lp-python audit_nfl_prop_markets.py --db data/picks.db --check` must exit 0. Then open the Props tab of an NFL game.
6. The next settlement run grades about 8,400 old prod lines that had no field before.

Rollback: put back the old image. The added fields can stay.
