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

## More stats (per team-game, full run)

| Arm | Drives | Plays | Rush att | Yd per carry | Runs 20+ | Runs 10-19 | Runs 0 or less | Run median | Pass att | Comp % |
|---|---|---|---|---|---|---|---|---|---|---|
| Old main, split | 25.0 | 96.3 | 39.7 | 9.6 | 26% | 5% | 25% | 1.0 | 56.6 | 30% |
| Current main, split | 19.6 | 81.2 | 33.6 | 8.4 | 21% | 7% | 36% | 1.0 | 47.6 | 50% |
| Current main, unified, fixed | 20.6 | 92.4 | 38.6 | 6.9 | 3% | 29% | 20% | 6.0 | 53.8 | 21% |
| Current main, unified, varied pass | 14.8 | 70.7 | 30.0 | 6.8 | 3% | 28% | 19% | 6.0 | 39.5 | 38% |
| Current main, unified, varied pass and run | 15.3 | 74.1 | 31.9 | 7.8 | 3% | 38% | 25% | 7.0 | 40.9 | 39% |
| Dev, unified, fixed | 21.0 | 93.5 | 39.0 | 7.0 | 3% | 29% | 19% | 6.0 | 54.5 | 21% |
| Real Week 14 | 10.5 | 62.0 | 26.3 | 4.3 | 2% | 8% | 17% | 3.0 | 33.3 | 65% |

| Arm | Yd per att | Sack % | INT | Fum lost | Punts | FG att | TD | 4th-down tries | 4th-down conv | Penalties |
|---|---|---|---|---|---|---|---|---|---|---|
| Old main, split | 4.9 | 0.0% | 2.3 | 1.1 | 5.7 | 3.7 | 9.3 | 5.4 | 1.3 | 0.0 |
| Current main, split | 6.7 | 0.0% | 1.3 | 0.8 | 4.1 | 2.8 | 7.9 | 4.3 | 1.2 | 0.0 |
| Current main, unified, fixed | 2.9 | 0.0% | 2.6 | 1.0 | 5.3 | 3.3 | 5.1 | 5.4 | 1.4 | 0.0 |
| Current main, unified, varied pass | 5.2 | 2.9% | 1.5 | 0.8 | 3.1 | 2.3 | 5.0 | 3.7 | 1.2 | 0.4 |
| Current main, unified, varied pass and run | 5.2 | 3.0% | 1.6 | 1.0 | 3.0 | 2.1 | 5.9 | 3.3 | 1.2 | 0.4 |
| Dev, unified, fixed | 2.9 | 0.0% | 2.7 | 1.1 | 5.2 | 3.4 | 5.5 | 5.4 | 1.4 | 0.0 |
| Real Week 14 | 7.2 | 6.6% | 0.7 | n/a | 3.2 | 2.1 | 2.8 | 1.5 | 0.7 | n/a |

- Real figures come from the Week 14 play-by-play in `inputs/slim.db`. That copy has `penalty` and
  `fumble_lost` empty for every play, so those two are n/a, not zero.
- Every arm has 40% to 140% too many drives, and too many plays, touchdowns and fourth-down tries.
- Split arms: one run in four or five goes 20+ yards, and the run median is 1 yard.
- Unified arms: runs of 10 to 19 yards are 28% to 38% of carries (real 8%), and the run median is 6 to 7 yards (real 3).
- Passing is weak in every arm: completion 21% to 50% (real 65%), interceptions 2 to 4 times the real rate.
- Penalties almost never happen: 0 to 0.4 per team-game.
- Fixed-play unified arms (current main and dev) complete only 21% of passes at 2.9 yards per attempt.
- Grader: `launcher/extra_grade.py`.
