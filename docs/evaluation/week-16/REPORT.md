# NFL Week 16 · 2026 game and player prop grades

**SLC 2 simplified had the lowest prop probability error among the four models.** Its Brier score was 0.2825 on the 15-game batch and 0.2863 with Houston–Philadelphia included. All four missed the 0.2500 benchmark from assigning 50% to every over. On the full matched sample, 555 of 983 outcomes were unders (56.5%). V1C dev had the highest directional accuracy but poor probability estimates.

**V1 Complete has a scoring problem.** Over the full week, main averaged 58.3 points per team and dev averaged 88.8. Among valid simulations, 647 on main and 1,480 on dev triggered the absolute total limit. Treat both as diagnostic. The cause of the inflated scores remains unresolved.

[Game details](by-game.csv) · [Primary props](primary-props.csv) · [All eligible lines](props.csv) · [Market splits](prop-summary.csv) · [Grades](grades.json) · [Inputs](manifest.json)

## Fast-host batch · 15 games

The batch ran after the games with pregame snapshots and statistics through Week 15. Cincinnati–Indianapolis and Washington–Minnesota used unverified cutoff replays. The other 13 used verified inputs. This is a retrospective evaluation.


| Model | Valid / run | Quality passes¹ | Winner | Spread | Total | Brier | Margin MAE | Total MAE | Pts/team |
|---|---|---|---|---|---|---|---|---|---|
| SLC 1.5 | 1500/1500 | — | 8/15 | 4/13 | 7/15 | 0.2050 | 10.0 | 12.24 | 22.95 |
| SLC 2 simplified | 1500/1500 | — | 9/15 | 5/13 | 8/15 | 0.2161 | 9.54 | 11.1 | 21.61 |
| V1C main ade7ba6 | 1495/1500 | 360 | 10/14 | 8/13 | 3/15 | 0.2236 | 33.16 | 79.8 | 59.13 |
| V1C dev dcc4112 | 1476/1500 | 14 | 8/15 | 5/13 | 3/15 | 0.3008 | 28.59 | 138.65 | 88.56 |
| Schedule lines | — | — | — | — | — | — | 8.0 | 11.1 | 23.22 |

¹ V1 Complete reports a separate score-quality check. The canonical grader includes valid completed games even if their score fails that check. Every game has 100 observed simulations per model. The SLC models do not report the V1C check.

### Matched player props · 15 games

| Model | Graded | W–L | No call | Hit rate | Over right | Under right | Brier |
|---|---|---|---|---|---|---|---|
| SLC 1.5 | 937 | 506–417 | 14 | 54.8% | 203/418 | 303/505 | 0.2946 |
| SLC 2 simplified | 937 | 487–431 | 19 | 53.1% | 236/500 | 251/418 | 0.2825 |
| V1C main ade7ba6 | 937 | 465–467 | 5 | 49.9% | 168/397 | 297/535 | 0.4260 |
| V1C dev dcc4112 | 937 | 522–414 | 1 | 55.8% | 159/323 | 363/613 | 0.4104 |

## Full week · 16 games including the separate Houston–Philadelphia run

| Model | Valid / run | Quality passes¹ | Winner | Spread | Total | Brier | Margin MAE | Total MAE | Pts/team |
|---|---|---|---|---|---|---|---|---|---|
| SLC 1.5 | 1600/1600 | — | 8/16 | 5/14 | 7/16 | 0.2097 | 9.68 | 12.0 | 22.71 |
| SLC 2 simplified | 1600/1600 | — | 10/16 | 6/14 | 8/16 | 0.2152 | 9.05 | 10.92 | 21.46 |
| V1C main ade7ba6 | 1595/1600 | 388 | 11/15 | 8/14 | 3/16 | 0.2096 | 33.93 | 78.57 | 58.25 |
| V1C dev dcc4112 | 1576/1600 | 14 | 9/16 | 5/14 | 3/16 | 0.2822 | 28.66 | 139.68 | 88.81 |
| Schedule lines | — | — | — | — | — | — | 7.66 | 10.75 | 22.88 |

### Matched player props · 220 players

| Model | Graded | W–L | No call | Hit rate | Over right | Under right | Brier |
|---|---|---|---|---|---|---|---|
| SLC 1.5 | 983 | 521–448 | 14 | 53.8% | 214/453 | 307/516 | 0.3023 |
| SLC 2 simplified | 983 | 506–458 | 19 | 52.5% | 250/537 | 256/427 | 0.2863 |
| V1C main ade7ba6 | 983 | 497–481 | 5 | 50.8% | 180/417 | 317/561 | 0.4175 |
| V1C dev dcc4112 | 983 | 555–426 | 2 | 56.6% | 172/343 | 383/638 | 0.4027 |

### Matched Brier by market · lower is better

| Market | N | Overs | SLC 1.5 | SLC 2 | V1C main | V1C dev |
|---|---|---|---|---|---|---|
| receiving yards | 186 | 84 | 0.3038 | 0.2879 | 0.4429 | 0.4193 |
| receptions | 178 | 84 | 0.2950 | 0.2800 | 0.4549 | 0.4306 |
| targets | 119 | 60 | 0.3345 | 0.3148 | 0.4613 | 0.4670 |
| rushing receiving touchdowns | 102 | 28 | 0.2096 | 0.1933 | 0.3307 | 0.3184 |
| rushing yards | 84 | 36 | 0.3432 | 0.3287 | 0.3013 | 0.3422 |
| rush attempts | 79 | 39 | 0.3407 | 0.3351 | 0.3344 | 0.3355 |
| rushing receiving yards | 52 | 27 | 0.3457 | 0.2706 | 0.3421 | 0.4683 |
| pass attempts | 32 | 15 | 0.3022 | 0.2838 | 0.5194 | 0.5244 |
| passing rushing yards | 32 | 10 | 0.3747 | 0.3741 | 0.5092 | 0.2900 |
| passing yards | 32 | 11 | 0.3320 | 0.3364 | 0.5114 | 0.3227 |
| pass completions | 30 | 14 | 0.2936 | 0.2960 | 0.4562 | 0.4087 |
| interceptions thrown | 27 | 12 | 0.2264 | 0.2358 | 0.3693 | 0.4684 |
| passing touchdowns | 27 | 7 | 0.1972 | 0.1793 | 0.5220 | 0.3851 |
| rushing touchdowns | 3 | 1 | 0.2471 | 0.2573 | 0.6295 | 0.6200 |

### All available primary props per model

Coverage differs across models. Use the matched rows above for comparisons.

| Model | Graded | W–L | No call | Hit rate | Over right | Under right | Brier |
|---|---|---|---|---|---|---|---|
| SLC 1.5 | 1118 | 593–510 | 15 | 53.8% | 225/477 | 368/626 | 0.3065 |
| SLC 2 simplified | 1118 | 572–526 | 20 | 52.1% | 262/570 | 310/528 | 0.2886 |
| V1C main ade7ba6 | 995 | 501–489 | 5 | 50.6% | 181/420 | 320/570 | 0.4199 |
| V1C dev dcc4112 | 1019 | 571–446 | 2 | 56.1% | 175/359 | 396/658 | 0.4039 |

## Sensitivity · 13 verified batch games only

| Model | Valid / run | Quality passes¹ | Winner | Spread | Total | Brier | Margin MAE | Total MAE | Pts/team |
|---|---|---|---|---|---|---|---|---|---|
| SLC 1.5 | 1300/1300 | — | 7/13 | 2/11 | 7/13 | 0.2119 | 10.3 | 11.18 | 22.75 |
| SLC 2 simplified | 1300/1300 | — | 7/13 | 4/11 | 8/13 | 0.2318 | 9.94 | 10.19 | 21.62 |
| V1C main ade7ba6 | 1296/1300 | 261 | 9/12 | 7/11 | 2/13 | 0.2066 | 35.48 | 84.83 | 61.11 |
| V1C dev dcc4112 | 1279/1300 | 14 | 8/13 | 5/11 | 2/13 | 0.2400 | 25.58 | 143.46 | 90.42 |
| Schedule lines | — | — | — | — | — | — | 7.5 | 10.88 | 23.13 |


| Model | Graded | W–L | No call | Hit rate | Over right | Under right | Brier |
|---|---|---|---|---|---|---|---|
| SLC 1.5 | 820 | 441–370 | 9 | 54.4% | 170/364 | 271/447 | 0.2999 |
| SLC 2 simplified | 820 | 425–377 | 18 | 53.0% | 200/436 | 225/366 | 0.2831 |
| V1C main ade7ba6 | 820 | 403–413 | 4 | 49.4% | 140/349 | 263/467 | 0.4293 |
| V1C dev dcc4112 | 820 | 456–363 | 1 | 55.7% | 130/277 | 326/542 | 0.4109 |

## How to read the grades

- **Games.** The repository's `scripts/nfl_sequence/evaluate_runs.py` graded saved outputs against final scores and spread and total fields from the dev NFL schedule. All 16 finals matched the prop game records. Spread is expected home minus away points. The schedule line timestamps were unavailable. These are retrospective benchmarks. Winner Brier uses home win probability plus half the tie probability. Spread and total calls use simulation means. Pushes and equal predictions drop out of directional counts.
- **Lines.** Of 31,972 over records, 1,665 were outside the supported markets, 4,977 failed timing and 235 lacked GSIS IDs. We used only captures at or before the game input cutoff and before kickoff. Mirrored unders add no observations. We combined equivalent total and standard market names and grouped by game, GSIS player, market and line. Among 1,231 player markets we chose the line with the most distinct source labels before checking outcomes. Ties favor proximity to the median unique line, then the lower line. Sources may share feeds. Each line includes an example capture.
- **Results.** We excluded 293 unique lines without verified offensive participation, one unsettled line and three with incomplete or conflicting results. We checked the remaining 6,910 lines against player game logs and settlements. Of 1,127 primary lines, nine pushed. The matched sample requires a grade from every model. Longest plays, defensive sacks, kicking and generic total touchdowns lack a common definition here.
- **Player coverage.** Each grade requires a player and team match in every valid seed. SLC box scores with explicit ineligibility are excluded. V2 leaves eligibility unspecified, so we used its recorded player rows. V1C player stats came from the underlying seed records after checking scores against the grader. We used zero for omitted stats on listed players only after checking statistical availability and reconciling team totals. Missing players remain ungraded. The CSV columns ending in `_n` count available seeds.
- **Scoring.** Over probability equals overs divided by non-push simulations. Brier is mean squared error against the actual over indicator. Exactly 50% counts in Brier and yields no directional call. Each primary prop gets one vote. Related markets and players in the same game are correlated. The 50% and always-under comparisons are descriptive. No price, profit or prospective edge is inferred.
