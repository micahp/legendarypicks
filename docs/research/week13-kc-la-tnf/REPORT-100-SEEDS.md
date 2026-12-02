# Week 13 KC at LA: streak file on versus off, 100 seeds

Status: complete for all six 100-seed runs. Frozen V2 and CEG are not in this table.

## Setup

- Game: 2026_13_KC_LA, Thursday 2026-12-03, kickoff 20:15 ET.
- Snapshot: official-current roster route, verified, cutoff 2026-12-01.
- Seeds: 300001 to 300100, four chunks of 25 per model.
- Streak on: the current-streak layer is enabled and the game's streak file is passed.
- Streak off: the current-streak layer is disabled and no streak file is passed.
- Frozen model is not in this test. It always uses the streak file, so it has no streak-off version.
- Kicker table: `6bd6e7a0a581154f771ff66ea27dbc17ae74187f77718cd0d38c160cd5611948`.
- Snap counts: 2026 through Week 12, `b7dedafbcea2100005928c828cc7714fa78b7b7a625ee76f10603dbe11157546`.
- Participation field: 2020 to 2025 fit, `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41`.

## Results (mean points per game, 100 seeds)

| Flavor | Streak | Home (LAR) | Away (KC) | Margin (home minus away) | Status |
|---|---|---|---|---|---|
| simplified | on | 24.89 | 26.79 | -1.90 | complete |
| simplified | off | 23.08 | 25.47 | -2.39 | complete |
| support-aware | on | 21.27 | 21.78 | -0.51 | complete |
| support-aware | off | 22.10 | 23.69 | -1.59 | complete |
| soft-conditioning | on | 24.63 | 26.24 | -1.61 | complete |
| soft-conditioning | off | 23.63 | 25.28 | -1.65 | complete |

## Reading the results

- Only means are reported here. No significance test has been run yet.
- The streak-on and streak-off margins are close for each flavor. The largest gap is support-aware: -0.51 on versus -1.59 off.
- The earlier two-seed results do not hold up at 100 seeds. The two-seed numbers were noisy.
- A 100-seed run is not enough to decide whether the streak file helps or hurts. A variance check is needed before any claim.

## Operational note

Soft-conditioning streak-off was killed once during a six-way parallel start and rerun alone. The rerun completed 100 seeds.

## Old operational note (superseded)

Six runs were started at the same time. One run (soft-conditioning, streak off) was killed during its smoke step, most likely by memory pressure. It was restarted alone. The other five completed without failures.


## Variance and tests (from the existing 100-seed histograms)

Points per game have a standard deviation of about 12. Standard error of a 100-seed mean is about 1.2.

| Comparison | Difference | Standard error | z |
|---|---|---|---|
| Simplified, streak on minus off: combined points | +3.13 | about 1.7 | about 1.8 |
| Simplified, streak on minus off: KC margin | +0.49 | 1.83 | 0.27 |
| Support-aware, streak on minus off: combined points | -2.74 | about 1.7 | about -1.6 |
| Support-aware, streak on minus off: KC margin | +1.08 | 1.70 | 0.63 |
| Support-aware minus Simplified, both streak on: combined points | -8.63 | about 1.8 | about -4.8 |

Reading:
- The largest difference is between flavors, not between streak settings. Support-aware scores about 8.6 fewer combined points per game than Simplified, with streak on.
- The streak on-off margin differences are not significant.
- Streak on-off combined-points differences are borderline, at about 1.6 to 1.8 standard errors.

## Limits

- One game only: KC at LA, Week 13.
- Frozen V2 is not in this table. It has two seeds, streak on only.
- CEG is not in this table. CEG has two seeds per model.
- Play counts, turnovers, sacks, and efficiency are not extracted yet. The question of why Support-aware scores less needs them.

## Support-aware diagnostics (team-game means, 100 seeds, from the existing box score files)

Each value is the average over all team-games (200 per run). Source: the box score files of the completed 100-seed runs.

| Stat per team-game | Support-aware on | Simplified on | Support-aware off | Simplified off |
|---|---|---|---|---|
| Points | 21.52 | 25.84 | 22.89 | 24.27 |
| Drives | 9.79 | 10.35 | 10.13 | 10.15 |
| Points per drive | 2.24 | 2.52 | 2.29 | 2.41 |
| Plays | 68.1 | 68.9 | 68.5 | 69.1 |
| Plays per drive | 7.06 | 6.74 | 6.88 | 6.88 |
| Pass attempts | 41.5 | 41.6 | 41.9 | 42.2 |
| Completions | 27.8 | 27.5 | 27.8 | 28.1 |
| Passing yards | 261.0 | 305.1 | 267.4 | 301.0 |
| Passing yards per attempt | 6.29 | 7.33 | 6.38 | 7.13 |
| Rushing yards | 115.8 | 117.4 | 112.7 | 114.9 |
| Interceptions | 0.53 | 0.58 | 0.59 | 0.58 |
| Fumbles lost | 0.14 | 0.15 | 0.11 | 0.10 |
| Punts | 3.04 | 2.90 | 3.08 | 2.85 |
| First downs | 20.0 | 20.5 | 19.8 | 20.8 |
| Offensive success rate | 0.53 | 0.54 | 0.52 | 0.53 |

Reading, with streak on, support-aware versus simplified:
- The points gap is 4.3 per team-game.
- About one third of it comes from fewer drives (9.79 versus 10.35).
- About two thirds comes from fewer points per drive (2.24 versus 2.52).
- The passing game drives it. Passing yards per attempt are about 1.0 lower. Completions are the same, so the gap is in yards per completion or in the depth of passes, not in completion rate.
- Rushing, turnovers, and plays per game are close. They do not explain the gap.

Not yet extracted: sacks and red-zone conversion. These keys were not present in the team stats under the names this script used.

## Read-only extraction, second pass (team-game means, 200 per run)

Source: existing box score files only. No new simulation.

| Metric | Support-aware on | Simplified on | Support-aware off | Simplified off | Soft on | Soft off |
|---|---|---|---|---|---|---|
| Points | 21.53 | 25.84 | 22.90 | 24.28 | 25.44 | 24.46 |
| Touchdowns | 2.35 | 2.97 | 2.51 | 2.70 | 2.81 | 2.73 |
| Scoring drive rate | 0.423 | 0.457 | 0.433 | 0.448 | 0.472 | 0.449 |
| Red zone trips | 3.82 | 4.19 | 3.90 | 4.22 | 4.14 | 4.15 |
| Red zone touchdowns | 2.23 | 2.63 | 2.28 | 2.45 | 2.53 | 2.49 |
| Red zone touchdowns per trip | 0.58 | 0.63 | 0.59 | 0.58 | 0.61 | 0.60 |
| Third down conversion rate | 0.467 | 0.471 | 0.455 | 0.453 | 0.471 | 0.464 |
| Sacks taken | 0.57 | 0.62 | 0.54 | 0.60 | 0.45 | 0.62 |
| Three and outs | 1.63 | 1.62 | 1.63 | 1.62 | 1.59 | 1.57 |
| Turnovers | 0.68 | 0.73 | 0.70 | 0.68 | 0.64 | 0.69 |
| Targets | 41.5 | 41.6 | 41.9 | 42.2 | 43.8 | 42.5 |
| Passing yards | 261.0 | 305.1 | 267.4 | 301.0 | 302.0 | 292.1 |

Reading:
- Touchdowns explain most of the support-aware gap. It has about 0.6 fewer touchdowns per team-game than Simplified with the streak on. That is worth roughly 4 points, which matches most of the 4.3-point gap.
- Red zone trips are slightly lower, and red zone touchdowns per trip are lower (0.58 versus 0.63). Most of the touchdown gap comes from fewer red zone touchdowns.
- Third down conversion, three and outs, and turnovers are close across support-aware and Simplified. They do not explain the gap.
- Soft-conditioning is close to Simplified on points and touchdowns, with more targets and fewer sacks.

Data defects found in this pass (not used above):
- `sack_rate` is 1.0 in every run. That is a metric bug. Sacks taken (per team-game) is usable.
- `yards_per_attempt` is null in every run. Passing yards per attempt in the table above uses passing yards divided by pass attempts, not the publisher field.

Not available from these outputs:
- Passing gain distributions, explosive plays (20+ and 40+ yards), air yards, and YAC. These need play-level export, which means a new run.
- Candidate counts and effective sample sizes.
- Paired per-seed confidence intervals. The seed-level outputs do not show matched random draws, so paired comparison is not valid from these files.

## Play-level extraction (20 seeds per run, play export on)

Run: all six v2 configurations, streak on and off, 20 seeds each (seeds 300001 to 300020), with --export-plays. Plays come from the realism export in each game's box score record. Both teams are counted together, so per-game values are for the whole game.

| Metric (per game, both teams) | Support on | Simplified on | Soft on | Support off | Simplified off | Soft off |
|---|---|---|---|---|---|---|
| Pass plays | 84.9 | 82.9 | 86.0 | 85.4 | 87.1 | 85.7 |
| Completions | 56.2 | 54.2 | 55.6 | 57.5 | 57.5 | 56.0 |
| Pass yards | 543 | 616 | 572 | 551 | 602 | 576 |
| Yards per completion | 9.67 | 11.36 | 10.29 | 9.58 | 10.48 | 10.29 |
| Pass plays of 20+ yards | 5.25 | 8.10 | 6.30 | 5.65 | 7.85 | 6.95 |
| Pass plays of 40+ yards | 0.60 | 1.40 | 0.65 | 0.70 | 0.65 | 0.85 |
| Run plays | 52.1 | 52.8 | 53.4 | 51.4 | 51.3 | 51.9 |
| Yards per carry | 4.63 | 4.45 | 4.50 | 4.25 | 4.31 | 4.30 |
| Run plays of 10+ yards | 5.80 | 6.50 | 5.20 | 4.65 | 5.50 | 5.25 |
| Run plays of 20+ yards | 1.00 | 0.75 | 0.95 | 0.65 | 0.70 | 0.90 |

Reading:
- Support-aware has fewer big pass plays. With the streak on it has about 2.9 fewer pass plays of 20+ yards per game than Simplified. The same gap appears with the streak off.
- Support-aware's pass plays are not more numerous. Pass play counts are close across flavors. The difference is in how far the completions go.
- Running is similar across flavors. Support-aware is not short on rushing gains.
- The explosive-pass gap is consistent with the team-level finding: fewer touchdowns and lower yards per attempt.

Limits:
- 20 seeds per run. A rough Poisson check on the 20+ pass difference (support on versus Simplified on) gives a z of about -3.5. This is an approximation, not a paired test.
- Yards are total play yards. Air yards and YAC are not separated in this export, so "explosive" here means total yards gained, not air distance.
- Streak on and off are close within each flavor, as in the 100-seed runs.

## Fixed-context harness and V1 Complete (20 seeds, streak on)

Full detail and the scripts are in `HARNESS-AND-V1-20-SEEDS.md` and `harness-20-seeds/`. Seeds 300001 to 300020.

Conditioning harness. Each call's candidate pool is measured as the share of pool rows with 20+ yards gained. These are pool-level rates per call, not game outcomes.

| Method | Calls | Full-pool rate | Method's rate | Change vs full pool |
|---|---|---|---|---|
| Support-aware, kept rows | 2,939 | 5.63% | kept rows | -1.74 points |
| Support-aware, all requested conditions together | 577 | | | -0.52 points |
| Soft weights | 2,999 | 5.37% | 5.03% (weighted) | -0.34 points |

Reading:
- Support-aware keeps fewer explosive rows than the full pool. Soft weighting moves the same way, about a fifth as far.
- Decision label D gives the largest single-condition effect in the support-aware table (+3.16 points, 1,559 calls).
- This analysis does not show which step causes the drop.

V1 Complete, autonomous route. Game 2026_13_KC_LA.

| Measure | Value |
|---|---|
| Games accepted | 20 of 20 |
| Valid full games | 20 of 20 |
| Total points (mean) | 31.75 (home 18.90, away 12.85) |
| Drives (mean) | 82.75 |
| Scrimmage plays (mean) | 306.6 |

Not yet in this report:
- V1 Complete play-level explosive rates. The extraction has not run.
- Frozen 20-seed play extraction. The run finished; the extraction has not run.
- CEG. Its cohort script does not export plays, so it is held.
