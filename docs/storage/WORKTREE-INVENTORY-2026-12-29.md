# Worktree inventory, 2026-12-29

There were 39 worktrees, plus the main folder `/root/legendarypicks`. This file says what each one has, and if it can be removed.

The check compared each worktree with `dev` at `a5a48328`, on 2026-12-29 at about 17:25 CST. Paths are under `/root/`.

**Update, same day:** the 6 folders in group 1 and 5 of the 7 folders in group 2 were removed. 28 worktrees are left.

| Group | Folders |
|---|---:|
| 1. Removed on 2026-12-29 | 6 |
| 2. Research on GitHub, not on `dev` | 7 |
| 3. Has unsaved files | 8 |
| 4. Has a commit that is only on this server | 1 |
| 5. Keep | 17 |
| **Total** | **39** |

## 1. Removed on 2026-12-29

All their commits are on `dev`. No process, service, container or script on the server used them. Their branches and commits stay in Git. Three test logs from `lp-mls-cutover` were not in Git. They are now in `/root/lp-data/mls-identity-closure-logs-2026-10-27/`.

| Folder | Size | Last commit | Branch or commit | Commits | Notes |
|---|---:|---|---|---|---|
| `lp-image-audit` | 583M | 2026-12-29 | `feat/card-image-audit` | On `dev` | Card image audit, merged on 2026-12-29 |
| `lp-shared-auth` | 556M | 2026-12-22 | `feat/mobile-shared-auth` | On `dev` | One account session for the mobile app |
| `lp-recap-photos` | 578M | 2026-12-28 | `89fdcc54` | On `dev` | Recap photos. The one untracked item is a link to the shared Python environment |
| `lp-mls-cutover` | 272M | 2026-10-28 | `feat/mls-cutover-2026-10-28` | On `dev` | MLS player identity work. Three logs were saved first |
| `lp-mls-integrate` | 274M | 2026-10-30 | `integrate/mls-cutover-on-dev` | On `dev` | MLS cutover, merged onto `dev` |
| `lp-watch-registry` | 45M | 2026-10-13 | `feat/watch-stream-registry` | On `dev` | Watch stream registry. The branch is only on this server, but the same change is on `dev` |

## 2. Research on GitHub, not on `dev`

Five folders were removed on 2026-12-29. Their branches are on GitHub. `lp-goalie-research` and `lp-nfl-lock-by-version` were kept. Files that were not in Git are now in `/root/lp-data/research-worktree-files-2026-12-29/`.

| Folder | Size | Last commit | Branch or commit | Commits | Notes |
|---|---:|---|---|---|---|
| `lp-goalie-research` | 550M | 2026-10-18 | `research/nhl-goalie-adjustment-2026-10-18` | 3 not on `dev` | NHL goalie adjustment test. The new model was rejected |
| `lp-finalized-rosters` | 543M | 2026-11-14 | `research/finalized-rosters-weeks2-9-2026` | 33 not on `dev` | **Removed.** NFL rosters and injuries, weeks 2 to 9. 50 MB of result files are not in Git |
| `lp-p0p4` | 507M | 2026-11-30 | `research/p0-p4-profiling-2026-11-30` | 1 not on `dev` | **Removed.** Speed profile of the V1.5 pack |
| `lp-fbs-props` | 141M | 2026-10-20 | `research/fbs-direct-props-2026-10-20` | 62 not on `dev` | **Removed.** College football props: test plan |
| `lp-nhl-audit` | 131M | 2026-10-14 | `docs/nhl-kalshi-audit` | 1 not on `dev` | **Removed.** NHL and Kalshi audit. A 14 MB cache is not in Git |
| `lp-player-proj` | 50M | 2026-10-19 | `feat/nfl-success-rate-and-distributions` | 4 not on `dev` | **Removed.** NFL success rate and player projection tests |
| `lp-nfl-lock-by-version` | 44M | 2026-10-12 | `feat/nfl-model-foundation` | 20 not on `dev` | October NFL model work and context notes |

## 3. Has unsaved files

Save these files before you remove the folder.

| Folder | Size | Last commit | Branch or commit | Commits | Notes |
|---|---:|---|---|---|---|
| `lp-fbs-archive` | 4.2G | 2026-10-19 | `feat/fbs-phase5-2026-10-19` | 51 not on `dev` | `research/fbs/phase5/` (12 MB) is not committed. The parquet football data is not in Git |
| `lp-slc-v1` | 2.1G | 2026-11-04 | `pbv1-integration-2026-11-02` | 50 not on `dev` | 1 edited file and 1 new file. Large run results are not in Git |
| `lp-nfl-highlights` | 675M | 2026-12-28 | `merge/earned-collectibles` | On `dev` | Edited `backend/card_art.py`, new `backend/face_finder.py` and `backend/models/` |
| `lp-slc-v2` | 593M | 2026-11-21 | `slc-v2` | 808 not on `dev` | 1 edited file and 115 new items (4.6 MB) |
| `lp-fbs-audit` | 442M | 2026-10-18 | `feat/fbs-data-audit` | 11 not on `dev` | `backend/fbs_archive_phase2.py` and `research/fbs/archive/` (3.9 MB). Parquet data is not in Git |
| `lp-v1-complete-runtime` | 224M | 2026-12-03 | `feat/v1-complete-canonical-runtime-2026-11-30` | 197 not on `dev` | Edits to 5 files |
| `lp-nfl-allday` | 123M | 2026-07-27 | `feat/nfl-allday` | 4 not on `dev` | `docs/TASK-nfl-name-aliases.md` and a small data file |
| `lp-nhl-ml-select` | 52M | 2026-10-20 | `research/nhl-ml-selectivity-2026-10-20` | On `dev` | `TASK-ml-selectivity.md` |

## 4. Has a commit that is only on this server

| Folder | Size | Last commit | Branch or commit | Commits | Notes |
|---|---:|---|---|---|---|
| `lp-trace-pbv1-v2` | 588M | 2026-11-21 | `ed231382` | 835 not on `dev` | Debug build for play traces. Its commit says "not for push" |

## 5. Keep

Something uses these, or may use them.

| Folder | Size | Last commit | Branch or commit | Commits | Notes |
|---|---:|---|---|---|---|
| `lp-backend-release` | 581M | 2026-12-29 | `ops/production-athlete-photos-live-picks` | On `dev` | Prod athlete photo and collectible jobs run from it |
| `lp-nfl-player-news` | 276M | 2026-11-05 | `feat/nfl-player-news` | 9 not on `dev` | NFL player news timers run from it |
| `lp-slc-runner` | 561M | 2026-12-15 | `03bc81e9` | On `dev` | The weekly simulation job runs from it |
| `lp-home-prod-1053` | 579M | 2026-12-29 | `f5262a4f` | 1 not on `dev` | Prod Home release 10.5.3. Commit `f5262a4f` is not on GitHub. Local branch: `release/home-api-10.5.3` |
| `lp-slc-replay-snapshots` | 561M | 2026-12-17 | `71c5109e` | On `dev` | Week 14 to 16 run scripts point to it |
| `lp-slc-v2-histcheck-off` | 561M | 2026-12-17 | `71c5109e` | On `dev` | A week 15 run script points to it. Edits to 2 files are not committed |
| `runs/gridiron-benchmark/checkouts/lp-3ac0f638` | 562M | 2026-12-15 | `3ac0f638` | On `dev` | Benchmark scripts point to it |
| `runs/slc-automatic/cache/model-sources/2aa1eb97839bb94171980bd6c388008b2f79d9d6` | 588M | 2026-12-09 | `2aa1eb97` | 845 not on `dev` | Model copy for the simulation job |
| `runs/slc-automatic/cache/model-sources/42cc6e6017c1ac0fb3072c87d65ec89608f7e597` | 302M | 2026-11-30 | `42cc6e60` | 8 not on `dev` | Model copy for the simulation job |
| `runs/slc-automatic/cache/model-sources/60980da1224c035cc2f9d631db2de262c92f0451` | 306M | 2026-12-07 | `60980da1` | On `dev` | Model copy for the simulation job |
| `runs/slc-automatic/cache/model-sources/f4f12df3e83c353a0abbd75e41b58908a61bb662` | 231M | 2026-12-06 | `f4f12df3` | 6 not on `dev` | Model copy for the simulation job |
| `runs/slc-automatic/cache/model-sources/f62b361254b91644587a3fca7fadeedcac83daad` | 221M | 2026-12-06 | `f62b3612` | 4 not on `dev` | Model copy for the simulation job |
| `runs/slc-automatic/cache/model-sources/fa8c2ff9d531941616142ae6072119961500d381` | 588M | 2026-11-26 | `fa8c2ff9` | 835 not on `dev` | Model copy for the simulation job |
| `runs/week-14/slc-family-100-20261217/prep/model-sources/2aa1eb97839bb94171980bd6c388008b2f79d9d6` | 588M | 2026-12-09 | `2aa1eb97` | 845 not on `dev` | Model copy for the week 14 runs |
| `runs/week-14/slc-family-100-20261217/prep/model-sources/f4f12df3e83c353a0abbd75e41b58908a61bb662` | 231M | 2026-12-06 | `f4f12df3` | 6 not on `dev` | Model copy for the week 14 runs |
| `runs/models-current-2026-12-06/export-v2-soft/packages/slc-source-0ojxxbyv/checkout` | 589M | 2026-12-06 | `7bbe522a` | 844 not on `dev` | Model copy in `models-current-2026-12-06` |
| `runs/models-current-2026-12-06/source-installs/fa8c2ff9d531941616142ae6072119961500d381` | 589M | 2026-11-26 | `fa8c2ff9` | 835 not on `dev` | Model copy in `models-current-2026-12-06` |

## How to read this

- **On `dev`** means every commit is on `dev`, or the same change is there under another commit ID (`git cherry`).
- **Not on `dev`** counts the commits without the same change on `dev`.
- When you remove a worktree, its branch and commits stay. Files that are not committed are lost.
- To get a folder back: `git worktree add <path> <branch or commit>`.
- The earlier cleanup is in [Worktree cleanup, 2026-12-28](WORKTREE-CLEANUP-2026-12-28.md).
