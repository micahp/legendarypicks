# Week 14: V1 Complete vs the statistical models (2026-12-17)

[Evaluation](../README.md) · [Engine comparison](ENGINE-COMPARISON.md) · [Versus statistical models](VS-STATISTICAL-MODELS.md) · [Pace stats](PACE-STATS.md) · [Versus SLC family](VS-SLC-FAMILY.md)

## Result first

- The statistical models are far better than every Week 14 V1 Complete engine on win Brier, margin error and total error. All 15 games, same final scores and same lines.
- On winners picked, the gap is small. nfl-v1 got 11 of 15. Two V1 Complete groups got 10 of 15.
- Win Brier: statistical 0.182 to 0.214. V1 Complete 0.273 to 0.468. The betting market is 0.173. A coin flip is 0.250.
- Margin error: statistical about 10.7 to 11.0 points. The market is 10.6. V1 Complete is 13.1 to 46.3.
- Total error: statistical 12.4 to 12.6 points. The market is 12.0. V1 Complete is 22.6 to 83.5.
- The statistical models guess 22 to 23 points per team. Real teams scored 24.7. V1 Complete engines give 52 to 66 (2e8b5a5: 14).
- The statistical models are close to the market, but they do not beat it. Brier 0.182 against 0.173.
- The V1 Complete run of 12-13 (14 games) is the one V1 Complete result near them: Brier 0.231, margin error 9.3, total error 16.4. Its margin error is lower than the statistical models. Its Brier and total error are higher. Section 1 has the 14-game numbers.

## What is compared

- Same 15 Week 14 games. Real final scores and lines are from the same table used for the [engine comparison](ENGINE-COMPARISON.md).
- Statistical models: the locked Week 14 forecasts in the dev database. All three were locked 2026-12-13 16:30 UTC, before kickoff. They were not rerun.
  - **nfl-v1 points**: team scoring ratings. This is the adopted game model.
  - **v1 + Elo**: nfl-v1 plus an Elo gap.
  - **v2 EPA**: ratings from expected points per play. Not adopted.
- V1 Complete: the 8 engine runs, 10 seeds per game, same as the [engine comparison](ENGINE-COMPARISON.md). The engines that play the same are grouped.
- Same definitions for both: win probability above 50% picks the home team. Margin and total error use the model average against the real result. Spread side and over/under side use the lines from the engine report. Ties and pushes are left out.
- Check: my Brier numbers match the grades stored in the database for all three models. The stored margin and total errors are signed, so their averages look small. Their absolute averages match mine.

## 1. Game prediction

| Measure | nfl-v1 points | v1 + Elo | v2 EPA | 9eb885f + bc8b58a | 79af483 + 523823a | 447572e | 469ff1d + c7c2005 (main) | 2e8b5a5 |
|---|---|---|---|---|---|---|---|---|
| Winners right | 11 of 15 | 9 of 15 | 9 of 15 | 10 of 15 | 10 of 15 | 5 of 14 | 6 of 15 | 6 of 12 |
| Win Brier (lower is better) | 0.186 | 0.182 | 0.214 | 0.319 | 0.297 | 0.446 | 0.468 | 0.273 |
| Margin error, points | 11.0 | 10.7 | 10.7 | 37.7 | 46.3 | 27.6 | 26.9 | 13.1 |
| Total error, points | 12.4 | 12.4 | 12.6 | 56.5 | 83.5 | 64.6 | 72.5 | 22.6 |
| Spread side right | 7 of 15 | 9 of 15 | 6 of 15 | 8 of 14 | 8 of 14 | 7 of 15 | 7 of 15 | 8 of 14 |
| Over/under side right | 9 of 15 | 9 of 15 | 6 of 15 | 10 of 15 | 10 of 15 | 10 of 15 | 10 of 15 | 4 of 15 |
| Points per team in the forecast | 22.4 | 22.4 | 22.8 | 52.7 | 66.4 | 57.0 | 61.0 | 14.0 |

| Reference | Winners right | Win Brier | Margin error | Total error | Points per team |
|---|---|---|---|---|---|
| Betting market | 10 of 15 | 0.173 | 10.6 | 12.0 | n/a |
| V1 Complete run of 12-13 (14 games) | 7 of 12 | 0.231 | 9.3 | 16.4 | n/a |
| Real Week 14 | n/a | n/a | n/a | n/a | 24.7 |

Same 14 games as the 12-13 run (PIT at JAX left out):

| Model | Winners right | Win Brier | Margin error | Total error |
|---|---|---|---|---|
| nfl-v1 points | 10 of 14 | 0.187 | 10.7 | 13.0 |
| v1 + Elo | 8 of 14 | 0.184 | 10.4 | 13.0 |
| v2 EPA | 8 of 14 | 0.222 | 10.6 | 12.9 |
| V1 Complete run of 12-13 | 7 of 12 | 0.231 | 9.3 | 16.4 |

Over/under: the engines that score too much always pick over. That is not skill.

## 2. Game by game

Home margin in points (home score minus away score). Positive means the home team won or is forecast to win. Market is the spread line.

| Game | Real | Market | nfl-v1 | v1 + Elo | v2 EPA | V1 Complete main | V1 Complete 9eb885f |
|---|---|---|---|---|---|---|---|
| ATL at CLE | +14 | +3.5 | +4.3 | +5.3 | +2.7 | +8.6 | +14.7 |
| BUF at GB | -3 | -2.5 | -4.0 | -4.0 | -1.5 | +35.8 | +58.4 |
| CHI at MIA | -6 | -16.5 | -13.6 | -12.6 | -6.4 | +38.7 | -30.3 |
| DEN at NYJ | -2 | -3.0 | -6.9 | -7.5 | -5.2 | +65.6 | +35.1 |
| HOU at WAS | +3 | -3.0 | -2.4 | -1.5 | -3.4 | +16.7 | +72.0 |
| IND at PHI | -27 | +3.0 | +2.2 | +3.7 | +2.7 | +22.8 | -104.0 |
| KC at CIN | +10 | -2.5 | -2.6 | -0.5 | -2.6 | +20.0 | +52.6 |
| LAC at LV | -23 | +3.0 | +5.2 | +5.1 | +0.8 | -21.3 | +54.8 |
| LA at SF | +15 | +4.5 | +3.6 | +5.4 | +1.2 | -10.6 | -0.2 |
| MIN at NE | -1 | -4.5 | -1.0 | +0.1 | +3.4 | +11.0 | -3.7 |
| NO at CAR | +17 | +6.0 | +4.4 | +6.2 | +2.7 | +24.2 | -58.6 |
| NYG at SEA | +28 | +9.5 | +7.2 | +8.3 | +6.4 | +0.1 | +79.5 |
| PIT at JAX | +18 | +5.5 | +2.9 | +3.3 | +6.0 | -30.2 | +30.1 |
| TB at BAL | -1 | +2.5 | -2.3 | +0.6 | +1.4 | +29.8 | -17.6 |
| TEN at DET | +7 | +9.5 | +12.4 | +14.5 | +10.5 | +27.8 | +8.5 |

Game ids are AWAY_HOME. The V1 Complete columns are the average of 10 seeds.

## 3. What the table says

- The statistical models forecast small margins that stay near the market. Their errors come from real surprises, such as IND 27 at PHI 0 and NO at CAR 35-52.
- The V1 Complete engines forecast huge margins in both directions. One seed average can swing 40 points or more. That produces the large errors and the poor Brier score.
- The cause is not luck. Engine teams score about 61 points on main, against 25 in real games. See the [engine comparison](ENGINE-COMPARISON.md).

## 4. Limits

- 15 games is a small sample. The gap between 0.182 and 0.173 is not meaningful. The gap between 0.182 and 0.468 is.
- Winners right depends on a few close games. Treat 9 against 11 of 15 as noise.
- V1 Complete does more than game results. It also gives player props and box scores. The statistical models give only game results here. The dev database has no Week 14 player projections, so props are not compared.
- The 12-13 V1 Complete run covers 14 games. PIT at JAX has no result in that run.
- The statistical forecasts were locked 2026-12-13 16:30 UTC. The engine runs used the same Week 14 inputs, but they ran on 12-16. It was not checked that the injury and roster inputs match to the minute.
- The statistical models use team ratings only. The test here is game results, so it favors them. It says nothing about player level detail.

Scripts and raw run output are not in this repository. They live in the run folder on the fast host: `/root/runs/week-14/engine-compare-20261216/` (scripts in `report/`). Files: `stat_vs_v1.py`, `stat_vs_v1.json`, `render_stat_vs_v1.py`.
