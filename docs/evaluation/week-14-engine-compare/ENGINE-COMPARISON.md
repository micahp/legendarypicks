# Week 14 engine comparison, final report (2026-12-17)

> Note (2026-12-19): this report used only the seeds that passed the score check. Those numbers are out of date. All finished seeds, with the check removed, are in [ALL-RUNS.md](ALL-RUNS.md). The tables here were not recomputed.

[Evaluation](../README.md) · [Versus statistical models](VS-STATISTICAL-MODELS.md) · [Pace stats](PACE-STATS.md) · [Versus SLC family](VS-SLC-FAMILY.md)

## Result first

- The run is done: 1,200 of 1,200 games, 8 engines x 15 games x 10 seeds, no errors.
- No engine predicts Week 14 well. Every engine is worse than the betting market on win Brier, margin error and total error. Two engine groups match the market on winners picked (10 of 15).
- The newest engines pass the ball like the NFL (23.8 completions of 47.6 tries, real 21.7 of 33.5). The older engines complete only about 30%.
- All engines except 2e8b5a5 run the ball far too well (280 yards per team on current main, real 113). Teams score 61 points on current main, real 25.
- 2e8b5a5 has the best margin and total errors only because it scores 14 points per team. It gains almost no yards. Do not use it.
- Current main (c7c2005) has the worst win Brier (0.468). A coin flip is 0.250.
- There are no sacks in any engine.
- Eight engines give only five different results.

## What is in this report

- 15 games, 10 seeds each, for each of 8 engines. Same seeds (300001 to 300010), same inputs, same model.
- Only the engine changed.
- "Real" means the Week 14 final scores and box scores.
- 2 caveats. Fifteen games is still a small sample for win accuracy. The old model run of 12-13 has no PIT at JAX.

## Engines that are twins

| Twins | Same plays |
|---|---|
| 469ff1d and c7c2005 | 150 of 150 seeds |
| 79af483 and 523823a | 150 of 150 seeds |
| 9eb885f and bc8b58a | 147 of 150 seeds |

"Same plays" means the same play types, yards, downs and field positions. All other engine pairs matched in 0 seeds. They differ from the first play.

bc8b58a ran with a runner fix for its field position bug. Without the fix it cannot finish a game.

## 1. Prediction

| Measure | 9eb885f + bc8b58a | 79af483 + 523823a | 447572e | 469ff1d + c7c2005 | 2e8b5a5 |
|---|---|---|---|---|---|
| Winners right | 10 of 15 | 10 of 15 | 5 of 14 | 6 of 15 | 6 of 12 |
| Win Brier (lower is better) | 0.319 | 0.297 | 0.446 | 0.468 | 0.273 |
| Margin error, points | 37.7 | 46.3 | 27.6 | 26.9 | 13.1 |
| Total error, points | 56.5 | 83.5 | 64.6 | 72.5 | 22.6 |
| Spread side right | 8 of 14 | 8 of 14 | 7 of 15 | 7 of 15 | 8 of 14 |
| Over/under side right | 10 of 15 | 10 of 15 | 10 of 15 | 10 of 15 | 4 of 15 |
| Player prop side right | 52.6% | 51.6% | 51.1% | 52.3% | 48.0% |
| Player prop Brier | 0.435 | 0.454 | 0.434 | 0.434 | 0.500 |

References:

| Reference | Winners right | Win Brier | Margin error | Total error |
|---|---|---|---|---|
| Betting market (15 games) | 10 of 15 | 0.173 | 10.6 | 12.0 |
| Model run of 12-13 (14 games) | 7 of 12 | 0.231 | 9.3 | 16.4 |

Market player prop Brier: 0.244. A coin flip is 0.250.

The over/under record is not a skill for the engines that score too high. They always pick over.

## 2. Football production (per team per game)

| Measure | Real Week 14 | 9eb885f + bc8b58a | 79af483 + 523823a | 447572e | 469ff1d + c7c2005 | 2e8b5a5 |
|---|---|---|---|---|---|---|
| Points | 24.7 | 52.7 | 66.4 | 57.0 | 61.0 | 14.0 |
| Pass attempts | 33.5 | 56.9 | 56.6 | 47.2 | 47.6 | 74.3 |
| Completions | 21.7 | 16.7 | 17.1 | 23.7 | 23.8 | 3.0 |
| Passing yards | 241.4 | 271.6 | 275.1 | 319.8 | 321.2 | 49.7 |
| Interceptions thrown | 0.7 | 2.4 | 2.3 | 1.4 | 1.3 | 4.8 |
| Rush attempts | 27.0 | 39.3 | 39.7 | 33.4 | 33.6 | 45.7 |
| Rushing yards | 113.2 | 258.5 | 381.1 | 285.9 | 280.5 | 0.6 |
| Offensive touchdowns | 2.7 | 6.0 | 8.0 | 7.0 | 7.1 | 0.7 |
| Field goal tries | 2.1 | 3.8 | 3.7 | 2.7 | 2.8 | 6.9 |
| Field goals made | 1.9 | 1.3 | 1.3 | 1.0 | 2.2 | 0.7 |
| Plays | n/a | 96.2 | 96.3 | 80.6 | 81.2 | 120.0 |
| Drives | n/a | 24.3 | 25.0 | 19.4 | 19.6 | 36.9 |
| Punts | n/a | 6.2 | 5.7 | 4.1 | 4.1 | 14.3 |
| Turnovers on downs | n/a | 4.7 | 4.1 | 3.0 | 3.1 | 12.4 |
| Fumbles | n/a | 5.4 | 5.6 | 4.7 | 4.9 | 6.2 |
| Kickoff returns | n/a | 5.4 | 6.5 | 5.8 | 6.2 | 2.2 |
| Punt returns | n/a | 2.4 | 2.3 | 1.5 | 1.5 | 6.3 |
| Block engagements | n/a | 568.4 | 596.6 | 501.4 | 502.2 | 889.9 |
| Block sheds | n/a | 181.9 | 197.0 | 173.7 | 173.2 | 290.5 |
| Broken tackles | n/a | 38.6 | 38.0 | 35.9 | 36.1 | 42.5 |
| Tackles | n/a | 61.1 | 56.3 | 55.3 | 55.6 | 51.5 |
| Pass deflections | n/a | 51.7 | 50.9 | 42.0 | 42.7 | 67.5 |
| Sacks | 2.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

## 3. Engine behavior

| Measure | 9eb885f + bc8b58a | 79af483 + 523823a | 447572e | 469ff1d + c7c2005 | 2e8b5a5 |
|---|---|---|---|---|---|
| Seeds that passed the score check | 49 of 150 | 39 of 150 | 36 of 150 | 33 of 150 | 149 of 150 |
| Pass share of run and pass | 59% | 59% | 59% | 59% | 62% |
| Goes for it on 4th down | 37% | 36% | 38% | 38% | 31% |
| 4th downs per game | 31.8 | 29.7 | 22.0 | 22.5 | 61.6 |
| Drives per game | 48.6 | 50.0 | 38.8 | 39.3 | 73.8 |
| Penalty flags per game | 0.0 | 0.0 | 0.0 | 0.0 | 3.0 |
| Total points per game | 105.4 | 132.9 | 114.0 | 121.9 | 28.1 |

The score check only rejects scores that are too high. So 2e8b5a5 passes it, but it is not good football.

Capabilities, from the first seed of each game:

- Field goals work only in 469ff1d and c7c2005 (76% made, real 88%). All other engines make 38% or less.
- Penalties show only in 2e8b5a5 (it has pass interference). The box score still does not count them.
- 2e8b5a5 does not have: assisted tackles, fair catch signal, kick contact, pass body tip.
- The engines before 447572e do not have the snap release event.
- The engine's own physics warning list is empty on all 26,236 plays checked. This is not a separate physics test.

## Why there are no sacks

- A replay of 3 games on c7c2005 found: 288 pass plays.
- The ball left the quarterback 1.03 seconds after the snap (middle value). The slowest was 1.05 seconds.
- In the NFL the normal time is about 2.5 to 3 seconds.
- A blocker was beaten before the throw on 141 of those plays. The rusher did not get there in time.
- The quarterback never reported pressure.
- Cause: `engine/autonomous/passing.js:1163`. The quarterback waits 0.75 seconds after he gets the snap, then reads and throws. The code comment says this is a game timing, not an NFL timing.

## Current engine (c7c2005) by game

| Game | Real score | Engine average | Engine home win |
|---|---|---|---|
| ATL at CLE | 13 to 27 | 74 to 83 | 60% |
| BUF at GB | 40 to 37 | 58 to 94 | 100% |
| CHI at MIA | 29 to 23 | 27 to 66 | 100% |
| DEN at NYJ | 24 to 22 | 29 to 94 | 100% |
| HOU at WAS | 19 to 22 | 46 to 63 | 90% |
| IND at PHI | 27 to 0 | 46 to 69 | 90% |
| KC at CIN | 20 to 30 | 48 to 68 | 90% |
| LAC at LV | 41 to 18 | 88 to 66 | 10% |
| LA at SF | 12 to 27 | 46 to 35 | 30% |
| MIN at NE | 10 to 9 | 50 to 62 | 70% |
| NO at CAR | 35 to 52 | 42 to 66 | 80% |
| NYG at SEA | 10 to 38 | 97 to 97 | 40% |
| PIT at JAX | 9 to 27 | 59 to 29 | 0% |
| TB at BAL | 33 to 32 | 43 to 73 | 80% |
| TEN at DET | 24 to 31 | 42 to 70 | 100% |

Player props by market (c7c2005):

| Market | Graded | Side right | Brier | Market Brier |
|---|---|---|---|---|
| receiving yards | 5396 | 48% | 0.489 | 0.246 |
| rushing yards | 2815 | 55% | 0.410 | 0.245 |
| passing yards | 2226 | 61% | 0.358 | 0.237 |
| rushing receiving yards | 1262 | 56% | 0.367 | 0.250 |
| receptions | 1234 | 43% | 0.542 | 0.235 |
| passing rushing yards | 899 | 58% | 0.384 | 0.250 |
| rush attempts | 448 | 45% | 0.459 | 0.243 |
| pass attempts | 262 | 57% | 0.337 | 0.250 |
| pass completions | 225 | 56% | 0.350 | 0.248 |
| passing touchdowns | 196 | 58% | 0.364 | 0.225 |
| interceptions thrown | 167 | 47% | 0.332 | 0.242 |

## How to read this

- Brier: 0 is perfect. 0.25 is the same as a coin flip.
- Props use the same lines as the 12-13 grade, with one row for each book.
- PIT at JAX has no prop lines in that file.
- Scripts and raw run output are not in this repository. They live in the run folder on the fast host: `/root/runs/week-14/engine-compare-20261216/` (scripts in `report/`). Scripts: `analyze.py`, `physics.py`, `render_final.py`.
