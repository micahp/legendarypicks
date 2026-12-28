# Week 14 V1 Complete: pace and efficiency stats for all 8 engines (2026-12-17)

[Evaluation](../README.md) · [Engine comparison](ENGINE-COMPARISON.md) · [Versus statistical models](VS-STATISTICAL-MODELS.md) · [Pace stats](PACE-STATS.md) · [Versus SLC family](VS-SLC-FAMILY.md)

## Result first

- Current main (c7c2005): 61.0 points, 19.6 drives, 3.10 points per drive and 4.1 plays per drive per team. Real Week 14: 24.7, 10.5, 2.35 and 5.9.
- Main plays 81.2 plays per team (real 62.1). It runs 8.4 yards per carry (real 4.3). 36% of its runs are stuffed (real 17%).
- Main throws a 20+ yard pass on 22% of attempts (real 9%). 22% of its plays gain 20+ yards (real 6%).
- Main completes 50% of passes (real 65%). Fourth-down conversion is 28% (real 49%). 40% of drives end in a touchdown (real 26%).
- No engine has a sack. Real teams take 2.4 per game.
- Every number is for all 150 games of that engine (15 games x 10 seeds). Real numbers are the 15 Week 14 games.

## Table

| Measure | Real Week 14 | 9eb885f | bc8b58a | 79af483 | 523823a | 447572e | 469ff1d | c7c2005 | 2e8b5a5 | NFL reference* |
|---|---|---|---|---|---|---|---|---|---|---|
| Points per team | 24.7 | 52.7 | 52.7 | 66.4 | 66.4 | 57.0 | 61.0 | 61.0 | 14.0 | 23 to 25 |
| Drives per team | 10.5 | 24.3 | 24.3 | 25.0 | 25.0 | 19.4 | 19.6 | 19.6 | 36.9 | 11 |
| Points per drive | 2.35 | 2.17 | 2.17 | 2.66 | 2.66 | 2.94 | 3.10 | 3.10 | 0.38 | 2.0 |
| Plays per drive | 5.9 | 4.0 | 4.0 | 3.9 | 3.9 | 4.2 | 4.1 | 4.1 | 3.3 | 5.8 |
| Plays per team | 62.1 | 96.2 | 96.2 | 96.3 | 96.3 | 80.6 | 81.2 | 81.2 | 121.1 | 63 |
| Rushing yards per team | 114 | 259 | 259 | 381 | 381 | 286 | 280 | 280 | 1 | 113 |
| Yards per carry | 4.3 | 6.6 | 6.6 | 9.6 | 9.6 | 8.6 | 8.4 | 8.4 | 0.0 | 4.3 |
| Stuffed runs (0 yards or less) | 17% | 28% | 28% | 25% | 25% | 36% | 36% | 36% | 92% | 18% |
| Explosive runs (10+ yards) | 10% | 24% | 24% | 31% | 31% | 28% | 28% | 28% | 2% | - |
| Explosive passes (20+ yards, per attempt) | 9% | 17% | 17% | 17% | 17% | 22% | 22% | 22% | 2% | - |
| Explosive plays overall (10+ run, 20+ pass) | 9% | 20% | 20% | 23% | 23% | 25% | 24% | 24% | 2% | - |
| Plays of 20+ yards | 6% | 17% | 17% | 21% | 21% | 22% | 22% | 22% | 2% | 5% |
| Pass attempts per team | 33.4 | 56.9 | 56.9 | 56.6 | 56.6 | 47.2 | 47.6 | 47.6 | 75.4 | 33.5 |
| Completions per team | 21.7 | 16.7 | 16.7 | 17.1 | 17.1 | 23.7 | 23.8 | 23.8 | 3.0 | 21.7 |
| Completion rate | 65% | 29% | 29% | 30% | 30% | 50% | 50% | 50% | 4% | 65% |
| Yards per pass attempt | 7.2 | 4.8 | 4.8 | 4.9 | 4.9 | 6.8 | 6.7 | 6.7 | 0.7 | - |
| Fourth-down tries per team | 1.5 | 5.9 | 5.9 | 5.4 | 5.4 | 4.1 | 4.3 | 4.3 | 9.5 | - |
| Fourth-down conversion | 49% | 19% | 19% | 23% | 23% | 28% | 28% | 28% | 2% | 55% |
| Touchdown drive rate | 26% | 29% | 29% | 36% | 36% | 40% | 40% | 40% | 5% | 23% |
| Sacks per team | 2.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - |
| Field goal success | 88% | 35% | 35% | 36% | 36% | 38% | 76% | 76% | 11% | 88% |
| Median time to throw | n/a | 0.97s | 0.97s | 0.97s | 0.97s | 1.03s | 1.03s | 1.03s | 1.17s | 2.5 to 3s |

*NFL reference column is the reference list supplied with the request. Real Week 14 is computed from the same 15 games with the same definitions as the engines.

## Twin engines

469ff1d and c7c2005 play the same games, so their columns match. So do 79af483 and 523823a. 9eb885f and bc8b58a match in 147 of 150 games.

## Definitions

- Plays: runs and passes from scrimmage. Kicks are not counted. Penalties are not modeled in most engines.
- Stuffed run: a run for 0 yards or a loss. Explosive run: 10 or more yards. Explosive pass: a completion of 20 or more yards, divided by all attempts.
- Explosive overall: (runs of 10+ plus passes of 20+) divided by plays. "Plays of 20+ yards" counts any run or catch of 20 or more yards. The 5% reference fits the 20+ row.
- Fourth-down conversion: a run or pass on 4th down that does not turn the ball over on downs and is not a turnover. Yards against yards to go gives the same answer within 2 plays of 1,289 on main.
- Touchdown drive rate: drives that end in a touchdown, divided by all drives. Drives cut by halftime or the end of the game count as drives.
- Time to throw: measured live on 3 games per engine (ATL at CLE, BUF at GB, KC at CIN), seed 1, from the engine events. About 290 to 550 passes per engine. It is not measured on all 1,200 games. Older engines may count from the start of the play if they log no snap event. All 8 engines throw about 1 second after the snap and none throws after 1.4 seconds.

## Notes

- The full-game audit shows fourth-down conversion of 8%. This report finds 27.5% on main. The engine records never set the first-down flag on a play (0 of 1,289 fourth-down tries). A count that uses that flag finds only touchdowns. This report counts by yards.
- The full-game audit shows 39% stuffed runs and 41% touchdown drives. This report finds 36% and 39.5% on these 150 games. The audit may use another game set. The gap is small.
- Field goal success is for kicks. Extra points are not counted.

Scripts and raw run output are not in this repository. They live in the run folder on the fast host: `/root/runs/week-14/engine-compare-20261216/` (scripts in `report/`). Files: `pace_stats.py`, `pace_engines.json`, `pace_real.json`, `render_pace.py`.
