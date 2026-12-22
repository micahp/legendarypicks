# Week 14 seed runs and grades (2026-12-13 slate)

Question: how did the v1 seed runs for week 14 do against the final scores, the game lines and the prop lines?

## What was run

- Model: v1 seeded statistical full-game simulator, `context_mode=unconditioned`, play pool `legacy_unconditioned_2022_2025`. Box scores on. Code `2a90c762`.
- 10 seeds per game. Only valid seeds are graded.

| Run folder (under `/root/runs/week-14/seeds/`) | Games | Valid seeds |
|---|---|---|
| `week14-13games-10seeds-box-20261213` | 13: ATL_CLE, BUF_GB, CHI_MIA, HOU_WAS, IND_PHI, KC_CIN, LAC_LV, LA_SF, MIN_NE, NO_CAR, NYG_SEA, PIT_JAX, TEN_DET | 127 of 130 (BUF_GB, KC_CIN, PIT_JAX 9 of 10) |
| `week14-den-nyj-10seeds-box-20261213` | DEN_NYJ | 10 of 10 |
| `identity-resolution-2games-10seeds-box-20261213` | DEN_NYJ, TB_BAL | 20 of 20 |
| `20261214T012000Z/attempt-20261213T233602520313Z` (timer) | BUF_GB | 10 of 10 |

All 13 Sunday games were run. MIN_NE (Thursday) is also in the first run. PIT_JAX plays Monday and is not graded.

Input limits:
- 10 games used snapshots built after kickoff (`post_kickoff_finalized`, verified false): ATL_CLE, CHI_MIA, HOU_WAS, IND_PHI, KC_CIN, MIN_NE, NO_CAR, TEN_DET, DEN_NYJ and TB_BAL. These are not pregame forecasts. Only BUF_GB, LAC_LV, LA_SF and NYG_SEA are true pregame runs.
- The TB_BAL and second DEN_NYJ run came from another session, from a checkout with uncommitted changes (`producer_worktree_dirty: true`).

## Game grades

Game lines are the nflverse schedule lines (spread, total, moneyline). The market win probability is the no-vig moneyline pair. Lower Brier is better.

| Run | Games | Brier win (sim) | Brier win (market) | Brier cover | Brier over | Mean total error | Mean margin error |
|---|---:|---:|---:|---:|---:|---:|---:|
| 13 games | 12 | 0.249 | 0.171 | 0.228 | 0.378 | 16.8 | 10.6 |
| DEN_NYJ | 1 | 0.160 | 0.142 | 0.360 | 0.490 | 6.7 | 0.1 |
| DEN_NYJ + TB_BAL | 2 | 0.125 | 0.223 | 0.170 | 0.305 | 14.8 | 2.9 |
| BUF_GB timer | 1 | 0.160 | 0.178 | 0.160 | 0.360 | 31.7 | 1.1 |

On the 12 graded games of the main run, the market beat the sim on win probability (0.171 vs 0.249). The sim's over Brier (0.378) is worse than a flat 0.5 (0.25).

## Prop grades

Each item is one (player, market, book, line). Sportsbooks only, latest two-sided quote before kickoff, no-vig P(over), whole-number lines excluded. Sim P(over) is the share of valid seeds above the line.

| Run | Lines graded | Brier sim | Brier market | Side hit rate |
|---|---:|---:|---:|---:|
| 13 games | 11,354 | 0.303 | 0.243 | 0.511 |
| DEN_NYJ | 990 | 0.297 | 0.246 | 0.516 |
| DEN_NYJ + TB_BAL | 1,896 | 0.285 | 0.249 | 0.559 |
| BUF_GB timer | 984 | 0.323 | 0.244 | 0.488 |

In the 13-game run, the market beat the sim on Brier in every market. In the one- and two-game runs, the sim beat the market in some passing markets, on small samples (`grades.json`, `props_by_market`). A side must hit about 0.524 to win at -110. Only the DEN_NYJ + TB_BAL run is above that, on 2 games.

Not graded: 852 lines where the player had no box-score row (did not play), 203 where the player is not in any sim seed. Kicking, sacks and longest-play markets are not in the sim box score.

## What this does not show

- 10 seeds per game. Sim P(over) moves in steps of 0.1, which hurts its Brier. This is not a fair test of the model's calibration.
- One week. Alt lines and several books on one player are counted as separate items, so the prop lines are not independent.
- Sim box scores are depth-chart role samples from historical plays, not player-specific projections.
- The nflverse game lines may be closing lines, not lines at the snapshot time.

## Files

- `grade.py`: the grader (read-only on the database).
- `grades.json`: game rows and every summary. The per-line prop rows (5.4 MB) are in `/root/runs/week-14/summary/week14-seed-grades.json`, sha256 `7ef8e24b10333782b89b124cb60ae9f1fc7559e2fd5668d67c757063e2635596`.
- `box-scores.json`: per game, every sim score, and each player's mean sim stats next to his actual stats.
- `runs/*/summary.json`, and `manifest.json` for the main run.
- Raw seed files stay in `/root/runs/week-14/seeds/`.

Graded against `backend/data/picks.dev.db` on 2026-12-14.
