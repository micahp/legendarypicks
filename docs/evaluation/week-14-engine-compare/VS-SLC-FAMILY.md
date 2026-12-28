# Week 14 V1 Complete vs the SLC family: pace and efficiency (2026-12-17)

[Evaluation](../README.md) · [Engine comparison](ENGINE-COMPARISON.md) · [Versus statistical models](VS-STATISTICAL-MODELS.md) · [Pace stats](PACE-STATS.md) · [Versus SLC family](VS-SLC-FAMILY.md)

## Result first

- The SLC V2 models are close to real football on most pace and efficiency measures. V1 Complete is far off on almost all of them.
- SLC V2 (6 variants, 100 seeds each): 24.1 points, 10.2 drives, 68.9 plays, 4.4 yards per carry and 67% completions per team. Real Week 14: 24.7, 10.5, 62.1, 4.3 and 65%.
- V1 Complete main (c7c2005): 61.0 points, 19.6 drives, 81.2 plays, 8.4 yards per carry and 50% completions.
- SLC V2 stuffs 14% of runs (real 17%). V1 Complete main stuffs 36%.
- SLC V2 gains 20+ yards on 5% of plays (real 6%). V1 Complete main: 22%.
- SLC V2 converts 53% of fourth downs (real 49%). V1 Complete main: 28%.
- SLC V2 takes 0.6 sacks per team (real 2.4). V1 Complete takes none. SLC V2 is still under the real rate.
- SLC V2 is not exact. It runs 68.9 plays per team (real 62.1) and throws 42.3 passes (real 33.4). It completes 28.1 (real 21.7). Plays per drive are 6.8 (real 5.9).
- SLC V1, V1.5 and V1.6 look like V2 on this table, but they have only 2 seeds each. Treat them as a sketch.

## Read this first: what is compared

- The games are different. SLC runs exist for Week 13 KC at LA only, not for Week 14. V1 Complete runs are the 15 Week 14 games. Pace and efficiency are league-level traits, so the table is still useful. It is not a same-game test.
- Real Week 14 (15 games) is the reference for both. The table also shows real KC at LA (1 game). One game is noisy.
- SLC V2: 6 variants (simplified, soft conditioning, support aware, each with the streak layer off and on), 100 seeds each. All 600 games are complete and valid. The frozen V2 run has 20 seeds.
- SLC V1, V1.5, V1.6: 2 seeds each, team totals only. The 100-seed run for them (3 Dec) exited with an error (runtime lock mismatch) and made no games. Stuffed runs, explosive plays and fourth downs are not in their records.
- V1 Complete: 150 games per engine (15 games x 10 seeds). The same definitions are used for all models.

## Table 1: real vs SLC V2 vs SLC V1.x vs V1 Complete

| Measure | Real Week 14 | SLC V2 (6 variants, mean) | SLC V1, V1.5, V1.6 (2 seeds each, mean) | V1 Complete 9eb885f | V1 Complete 79af483 | V1 Complete 447572e | V1 Complete main c7c2005 | V1 Complete 2e8b5a5 | NFL reference* |
|---|---|---|---|---|---|---|---|---|---|
| Points per team | 24.7 | 24.1 | 23.7 | 52.7 | 66.4 | 57.0 | 61.0 | 14.0 | 23 to 25 |
| Drives per team | 10.5 | 10.2 | 10.4 | 24.3 | 25.0 | 19.4 | 19.6 | 36.9 | 11 |
| Points per drive | 2.35 | 2.37 | 2.27 | 2.17 | 2.66 | 2.94 | 3.10 | 0.38 | 2.0 |
| Plays per drive | 5.9 | 6.8 | 6.6 | 4.0 | 3.9 | 4.2 | 4.1 | 3.3 | 5.8 |
| Plays per team | 62.1 | 68.9 | 68.5 | 96.2 | 96.3 | 80.6 | 81.2 | 121.1 | 63 |
| Rushing yards per team | 114 | 115 | 111 | 259 | 381 | 286 | 280 | 1 | 113 |
| Yards per carry | 4.3 | 4.4 | 4.1 | 6.6 | 9.6 | 8.6 | 8.4 | 0.0 | 4.3 |
| Stuffed runs (0 yards or less) | 17% | 14% | - | 28% | 25% | 36% | 36% | 92% | 18% |
| Explosive runs (10+ yards) | 10% | 10% | - | 24% | 31% | 28% | 28% | 2% | - |
| Explosive passes (20+ yards, per attempt) | 9% | 8% | - | 17% | 17% | 22% | 22% | 2% | - |
| Explosive plays overall (10+ run, 20+ pass) | 9% | 9% | - | 20% | 23% | 25% | 24% | 2% | - |
| Plays of 20+ yards | 6% | 5% | - | 17% | 21% | 22% | 22% | 2% | 5% |
| Pass attempts per team | 33.4 | 42.3 | 40.2 | 56.9 | 56.6 | 47.2 | 47.6 | 75.4 | 33.5 |
| Completions per team | 21.7 | 28.1 | 27.1 | 16.7 | 17.1 | 23.7 | 23.8 | 3.0 | 21.7 |
| Completion rate | 65% | 67% | 68% | 29% | 30% | 50% | 50% | 4% | 65% |
| Yards per pass attempt | 7.2 | 6.8 | 7.5 | 4.8 | 4.9 | 6.8 | 6.7 | 0.7 | - |
| Fourth-down conversion | 49% | 53% | - | 19% | 23% | 28% | 28% | 2% | 55% |
| Touchdown drive rate | 26% | 26% | 25% | 29% | 36% | 40% | 40% | 5% | 23% |
| Sacks per team | 2.4 | 0.6 | 0.9 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - |
| Field goal success | 88% | 87% | 84% | 35% | 36% | 38% | 76% | 11% | 88% |
| Median time to throw | n/a | n/a | n/a | 0.97s | 0.97s | 1.03s | 1.03s | 1.17s | 2.5 to 3s |

*NFL reference column is the reference list supplied for this comparison. SLC does not model player movement, so it has no time to throw. "-" means the model does not record it.

## Table 2: every SLC run

| Measure | Real KC at LA (1 game) | V2 simplified streak off | V2 simplified streak on | V2 soft conditioning streak off | V2 soft conditioning streak on | V2 support aware streak off | V2 support aware streak on | V2 frozen 20 seeds | V1 | V1.5 | V1.6 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Games | 1 | 100 | 100 | 100 | 100 | 100 | 100 | 20 | 2 | 2 | 2 |
| Points per team | 13.5 | 24.3 | 25.8 | 24.5 | 25.4 | 22.9 | 21.5 | 26.9 | 20.5 | 27.2 | 23.2 |
| Drives per team | 9.0 | 10.2 | 10.3 | 10.3 | 10.3 | 10.1 | 9.8 | 10.2 | 10.0 | 10.8 | 10.5 |
| Points per drive | 1.50 | 2.39 | 2.50 | 2.38 | 2.48 | 2.26 | 2.20 | 2.64 | 2.05 | 2.53 | 2.21 |
| Plays per drive | 6.6 | 6.8 | 6.6 | 6.7 | 6.8 | 6.8 | 6.9 | 6.8 | 6.6 | 6.4 | 6.8 |
| Plays per team | 59.0 | 69.0 | 68.8 | 69.1 | 70.2 | 68.4 | 68.0 | 69.0 | 65.8 | 68.8 | 71.0 |
| Rushing yards per team | 112 | 115 | 117 | 116 | 115 | 113 | 116 | 125 | 95 | 113 | 126 |
| Yards per carry | 4.5 | 4.4 | 4.4 | 4.5 | 4.4 | 4.3 | 4.5 | 4.6 | 3.5 | 4.3 | 4.5 |
| Stuffed runs (0 yards or less) | 14% | 15% | 14% | 13% | 14% | 14% | 13% | 19% | - | - | - |
| Explosive runs (10+ yards) | 6% | 11% | 11% | 11% | 10% | 10% | 10% | 12% | - | - | - |
| Explosive passes (20+ yards, per attempt) | 3% | 9% | 10% | 8% | 8% | 6% | 5% | 9% | - | - | - |
| Explosive plays overall (10+ run, 20+ pass) | 4% | 10% | 10% | 9% | 9% | 8% | 7% | 10% | - | - | - |
| Plays of 20+ yards | 3% | 6% | 6% | 6% | 6% | 4% | 4% | 6% | - | - | - |
| Pass attempts per team | 32.5 | 42.2 | 41.6 | 42.5 | 43.8 | 41.9 | 41.5 | 41.2 | 38.0 | 41.0 | 41.5 |
| Completions per team | 21.0 | 28.1 | 27.5 | 28.1 | 29.3 | 27.8 | 27.8 | 28.0 | 27.2 | 28.0 | 26.0 |
| Completion rate | 65% | 67% | 66% | 66% | 67% | 66% | 67% | 68% | 72% | 68% | 63% |
| Yards per pass attempt | 6.8 | 7.1 | 7.3 | 6.9 | 6.9 | 6.4 | 6.3 | 7.2 | 8.0 | 7.0 | 7.6 |
| Fourth-down conversion | 50% | 53% | 53% | 49% | 54% | 56% | 54% | 50% | - | - | - |
| Touchdown drive rate | 11% | 27% | 29% | 27% | 27% | 25% | 24% | 31% | 25% | 30% | 19% |
| Sacks per team | 1.5 | 0.6 | 0.6 | 0.6 | 0.4 | 0.5 | 0.6 | 0.5 | 0.5 | 1.0 | 1.2 |
| Field goal success | - | 86% | 86% | 86% | 88% | 87% | 88% | 88% | 100% | 60% | 93% |

Real KC at LA is a single game, so each of its rates rests on very few plays.

## What the numbers say

- Points, drives, yards per carry, stuffed runs, big plays and completion rate are close to real in SLC V2. V1 Complete is far off on all of them.
- The six SLC V2 variants differ little from each other on these measures. Points per team range from 21.5 to 25.8.
- SLC V2 passes about 27% more than real (42 attempts, real 33), plays more (69, real 62) and takes few sacks. These gaps are small next to V1 Complete.
- SLC samples from historical plays, so its pace and efficiency come from real data. V1 Complete builds each play from player physics. The table shows the physics path has not yet reached real pace or efficiency.
- These stats do not test forecasts. Win and score accuracy are in the other two reports.

## Limits

- Different games for SLC (Week 13 KC at LA) and V1 Complete (15 Week 14 games). Differences in matchup can move points per team by a few points.
- SLC V1, V1.5 and V1.6 have 2 seeds. A 100-seed rerun needs a runtime fix first.
- Fourth-down conversion for SLC uses the run's own conversion flag. V1 Complete uses yards and turnover flags, because its first-down flag is never set.
- Real Week 14 is computed from play-by-play with the same definitions as the models.

Scripts and raw run output are not in this repository. They live on the fast host: V1 Complete in `/root/runs/week-14/engine-compare-20261216/` (scripts in `report/`) and SLC in `/root/runs/week-13/official-kc-la-2026-12-02/` and `/root/runs/week-13/tnf-kc-la-2026-12-01-r2/`. Scripts: `slc_pace.py`, `pace_stats.py`, `render_slc_vs_v1c.py`.
