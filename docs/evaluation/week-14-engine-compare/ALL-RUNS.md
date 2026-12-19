# Week 14, all runs (2026-12-19)

[SLC family, 11 games](SLC-FAMILY-100-SEEDS.md) · [Engine comparison (checked seeds only)](ENGINE-COMPARISON.md)

## Result first

- Every run in this report has finished. Nothing is still running.
- The score-quality check was removed when the runs were graded. Its flags are kept and counted below. No seed was dropped because of a score flag.
- NO at CAR now has results for all 8 SLC models (100 seeds each, all pass) and for V1 Complete (100 seeds).
- With the check removed, V1 Complete scores far more points than the real game on six of the eight Gridiron engines. Its win, margin and yardage numbers in the engine comparison were computed from the checked seeds only. Those numbers are out of date until they are recomputed.
- The 8 SLC models score about 15 to 22 points per team on NO at CAR. The real game was 35 to 52.

## What "score check removed" means here

- The check is `score_quality` in the V1 Complete model code. `accepted_game()` required it to pass. It rejects a seed when a team score, a total or a margin is above a set limit.
- For this report, a seed counts when it finished with no crash, no validation error, no engine blocker, and the same completeness rules as before. The score flags are not a reason to drop a seed.
- Engine blockers still drop a seed. Examples are unsupported event transitions. These are not score checks.
- The model code and the runner still contain the check. Nothing in the engine or the model code changed. The change is in how this report counts seeds.
- The SLC pack path does not use the score check. Its numbers are the same as before.

## Run list

| # | Run | Date | Games | Seeds | Result |
|---|---|---|---|---|---|
| 1 | SLC family, 8 models, 11 games ([report](SLC-FAMILY-100-SEEDS.md)) | 12-17 | 11 | 100 each | 88 of 88 jobs pass. DEN at NYJ, TB at BAL, PIT at JAX and NO at CAR were not run in this batch. |
| 2 | Engine comparison, V1 Complete on 8 Gridiron engines ([report](ENGINE-COMPARISON.md)) | 12-16 to 12-17 | 15 | 10 each | 1,200 of 1,200 games finished. 8 engines, 150 seeds each. |
| 3 | NO at CAR, 8 SLC models, injury fix applied | 12-19 | 1 | 100 each | 8 of 8 pass. Snapshot: Dec 13 finalized build, injury list redone with the fix. |
| 4 | NO at CAR, V1 Complete on Gridiron main `ade7ba6` | 12-19 | 1 | 100 | 100 of 100 finished. Snapshot: Dec 9 pregame build, injury list redone with the fix. |

### Runs that did not count (listed so nothing is hidden)

| Run | Date | What happened | What replaced it |
|---|---|---|---|
| NO at CAR, v1.6 and v1.7, old Dec 13 snapshot | 12-17 | Failed the QB check. The snapshot listed Tyler Shough as QB1. Spencer Rattler played. | Run 3, with the injury fix. |
| NO at CAR, V2-frozen, first attempt | 12-19 | Failed. The fast host was missing a kicker cache file. | Re-run passed (run 3). |
| NO at CAR, V1 Complete, Dec 13 finalized snapshot | 12-19 | Refused before running. V1 Complete needs a pregame snapshot. | Run 4 uses the Dec 9 pregame build. |
| NO at CAR, V1 Complete, one-seed smoke test, seed 300001 | 12-19 | Ran. Score 41 to 87. Rejected by the score check. | Same seed is in run 4 and is counted there. |
| One-seed smoke tests (v1.7 on NO at CAR, V1 Complete) | 12-19 | Checks only. | Not counted. |

## Results

### A. NO at CAR

Real final: Saints (NO) 35, Panthers (CAR) 52. Means are over the seeds that finished.

| Model | Seeds finished | Mean NO | Mean CAR |
|---|---|---|---|
| v1-reconciled | 100 of 100 | 21.5 | 20.8 |
| v1.5-reconciled | 100 of 100 | 21.1 | 20.7 |
| v1.6-reconciled | 100 of 100 | 14.9 | 20.0 |
| v1.7-reconciled | 100 of 100 | 16.4 | 18.6 |
| v2-frozen-tnf | 100 of 100 | 16.1 | 21.6 |
| v2-simplified-reconciled | 100 of 100 | 18.9 | 22.3 |
| v2-soft-conditioning-reconciled | 100 of 100 | 19.3 | 21.0 |
| v2-support-aware-reconciled | 100 of 100 | 15.9 | 18.4 |
| V1 Complete, Gridiron main `ade7ba6` | 100 of 100 | 40.3 | 71.4 |

- Each SLC run has box scores for every seed. Postflight found no errors.
- All 8 SLC runs have 100 completed seeds. The `run_status` field reads `incomplete` for the four V1 models and `complete` for the four V2 models. The completed-seed count is 100 for every model. I have not looked into why the field differs.
- Rattler is the Saints QB1 in every SLC run.
- V1 Complete on `ade7ba6`: with the score check in place, 28 seeds were accepted and 72 were rejected. The rejections were for: team scoring tail (83 flags), opponent allowance tail (55), absolute team score (37), absolute total (37) and absolute margin (4). Flags are counted per rule hit on each seed.

### B. Engine comparison, V1 Complete, 15 games, check removed

Real 15-game mean: Away 23.1, Home 26.3. Seeds are 150 per engine (15 games, 10 seeds). The checked column is the count the old report used.

| Engine | Finished (of 150) | Checked (old report) | Mean away | Mean home | Score flags (all, per seed) |
|---|---|---|---|---|---|
| 2e8b5a5 | 149 | 149 | 13.4 | 14.8 | 0 |
| 447572e | 149 | 36 | 50.5 | 64.2 | 368 |
| 469ff1d | 149 | 33 | 53.3 | 69.4 | 406 |
| c7c2005 | 149 | 33 | 53.3 | 69.4 | 406 |
| 523823a | 150 | 39 | 73.2 | 59.7 | 480 |
| 79af483 | 150 | 39 | 73.2 | 59.7 | 480 |
| 9eb885f | 150 | 49 | 46.3 | 59.1 | 351 |
| bc8b58a | 150 | 49 | 46.3 | 59.1 | 351 |

- Flags count each rule hit on each seed. One seed can carry several.
- "Finished" excludes engine-blocked seeds. 2e8b5a5, 447572e, 469ff1d and c7c2005 each have 1 blocked seed. The others have none. No seed crashed.
- The twin pairs from the engine comparison (469ff1d and c7c2005, 523823a and 79af483, 9eb885f and bc8b58a) give the same means here too.
- 2e8b5a5 is the only engine with no score flags. Its means are below the real game.

## Open items

- The win, margin, total and yardage tables in `ENGINE-COMPARISON.md` and `VS-*.md` use only the checked seeds. They are not recomputed in this report. They need to be redone with every finished seed.
- The V1 Complete row in the 11-game table of `SLC-FAMILY-100-SEEDS.md` (Brier 0.395, 10 seeds) also comes from checked seeds. It is not recomputed.
- The score check is still in the V1 Complete model code. Removing it there changes a pinned model file and needs its own commit. Not done.
- NO at CAR props are not graded in this report.
- Two Saints practice squad players who played a few snaps are still excluded: Jalen Moreno-Cropper and Jayden Price. The same was true before the injury fix.
- The injury fix (`0c49871d`) is on dev. Snapshots built before the fix used the old injury rule.
