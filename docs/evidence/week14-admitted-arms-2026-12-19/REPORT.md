# Week 14 engine arms through LP's own admission (2026-12-19)

## Question

How do old main, current main (split and unified, with and without varied plays) and dev
compare on Week 14 when every engine goes through LP's own admission, with no gate override?

## Result

| Arm | Winners right | Win Brier | Margin error | Total error | Points per team | Rush yd per team | Comp / att per team | Sacks per team | Score check passed |
|---|---|---|---|---|---|---|---|---|---|
| Old main, split (79af483) | 10 of 15 | 0.297 | 46.3 | 83.5 | 66.4 | 381 | 17.1 / 56.6 | 0.00 | 39 of 150 |
| Current main, split (c7c2005) | 6 of 15 | 0.464 | 26.9 | 72.5 | 61.0 | 280 | 23.8 / 47.6 | 0.00 | 33 of 150 |
| Current main, unified, fixed plays | 8 of 15 | 0.367 | 30.6 | 37.1 | 43.1 | 265 | 11.3 / 53.8 | 0.00 | 67 of 150 |
| Current main, unified, varied pass | 9 of 15 | **0.208** | **15.9** | **32.6** | **40.4** | **206** | 15.1 / 39.2 | 1.17 | 55 of 150 |
| Current main, unified, varied pass and run | 8 of 15 | 0.229 | 18.0 | 42.5 | 46.0 | 249 | 15.7 / 40.7 | 1.25 | 48 of 150 |
| Dev, unified, fixed plays (31635ea) | 8 of 15 | 0.359 | 30.9 | 39.2 | 44.3 | 274 | 11.6 / 54.5 | 0.00 | 71 of 150 |
| Betting market | 10 of 15 | 0.173 | 10.6 | 12.0 | | | | | |

Real Week 14 games: 24.7 points per team.

- Current main, unified, varied pass is the best arm on win Brier, margin error and total error.
  It also has the lowest scoring and rushing of all arms.
- Old main picks the most winners (10 of 15) but has the worst margin and total errors.
- Dev unified with fixed plays is close to current main unified with fixed plays.
- Sacks occur only in the two arms with the varied pass policy.
- The betting market is better than every arm on every measure.

## Conditions

- 15 Week 14 games, seeds 300001 to 300010, 150 games per arm, 900 games in total. Every job exited 0.
- LP code: 3ac0f638 (the Week 14 comparison copy) plus the admission files from 1533a5ee
  (`gridiron_bridge.py`, `autonomous_game.py`, `simulate_autonomous_gridiron.py`). No other change.
- Engines: clean git checkouts of 79af483, c7c2005 and 31635ea.
- Split arms: ordinary placement, admitted through `research_commits`. Unified arms: exact placement,
  `unified_engine_commit`, LP's unified check unchanged. No engine pin or gate check is overridden.
- Varied pass = `expanded_pass_policy`; varied pass and run adds `expanded_run_policy`.
- Inputs: the Week 14 comparison inputs (`/root/runs/week-14/engine-compare-20261216/inputs`).
- Run on the fast host, `/root/runs/week-14/admitted-arms-20261219`, five workers, one job per arm and game.
  Grade table: `full-grade.md` in that folder.

## Validation

- The two split arms reproduce the 2026-12-17 Week 14 report: old main 10 of 15, 0.297, 46.3, 83.5;
  current main 6 of 15, 26.9, 72.5. Current main Brier is 0.464 here and 0.468 there (grading detail).
  So the admission change does not change split results.
- Score check passed counts LP's score-quality check. A failed check is recorded, not dropped.

## What this does not show

- Fifteen games is a small sample for winners and Brier.
- Dev was run only with fixed plays. Dev with the varied policies was not run.
- Margin error uses the mean simulated margin per game. Win Brier uses the share of seeds won.
- The score check thresholds were not reviewed here.

## Quick check (local box, same code)

10 games, seed 300001, 60 games. Same order of arms: varied pass best (16.5 margin error,
28.3 total error, 30.4 points per team); old main worst (43.8, 93.0, 69.0).
