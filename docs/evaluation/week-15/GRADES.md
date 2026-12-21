# Week 15 sims: graded against final scores

Graded 2026-12-21 02:45 UTC. Final scores and closing lines come from the nflverse games file. 14 of 16 games are final. DET at MIN and NE at KC are not final yet.

- SLC models: 100 seeds per game, seeds 300001 to 300100.
- V1 Complete is still running. Only games with saved seeds are graded. A seed counts when the game completed; the score-quality check is not applied, and the number of seeds that passed it is shown.
- Brier uses the home win share of seeds (a tie counts half). Cover uses the closing spread, Over uses the closing total. Pushes are left out.
- BAL at PIT ended 13-13. It has no win result. Its SLC runs used a snapshot finalized after kickoff (post_kickoff_finalized). For V1.5 that run stored scores as regulation_end_only, so its BAL grade uses those recorded scores.
- The market row has no win probability, so its Brier is not meaningful (shown as 0.250).

## All final games (14)

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1.5-reconciled | 14 | 0.286 | 11.3 | 10.2 | 5/12 | 4/14 | 4/14 | 22.2 | 0/1400 |
| v2-simplified-reconciled | 14 | 0.230 | 9.6 | 10.2 | 6/13 | 6/14 | 5/14 | 21.0 | 0/1400 |
| V1 Complete main (split, ade7ba6) | 6 | 0.488 | 25.5 | 90.5 | 1/6 | 1/6 | 1/6 | 65.0 | 1/585 |
| V1 Complete dev (unified, dcc4112) | 6 | 0.405 | 24.2 | 148.7 | 3/6 | 3/6 | 1/6 | 94.1 | 12/513 |
| Market (closing line) | 14 | 0.232 | 8.2 | 7.7 | 0/0 | 0/0 | 0/0 | 23.0 | 0/0 |

## Games with V1 Complete seeds in both arms (MIA_GB is partial) (6: ATL_WAS, CIN_CAR, CLE_NYG, IND_TEN, JAX_HOU, MIA_GB)

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1.5-reconciled | 6 | 0.367 | 13.5 | 9.9 | 2/6 | 2/6 | 3/6 | 21.5 | 0/600 |
| v2-simplified-reconciled | 6 | 0.321 | 12.6 | 8.7 | 1/6 | 2/6 | 4/6 | 20.8 | 0/600 |
| V1 Complete main (split, ade7ba6) | 6 | 0.488 | 25.5 | 90.5 | 1/6 | 1/6 | 1/6 | 65.0 | 1/585 |
| V1 Complete dev (unified, dcc4112) | 6 | 0.405 | 24.2 | 148.7 | 3/6 | 3/6 | 1/6 | 94.1 | 12/513 |
| Market (closing line) | 6 | 0.250 | 10.3 | 9.0 | 0/0 | 0/0 | 0/0 | 22.8 | 0/0 |

## By game (mean simulated score away-home, home win share in brackets)

| Game | Actual | Spread | Total | v1.5-reconciled | v2-simplified-reconciled | V1 Complete main (split, ade7ba6) | V1 Complete dev (unified, dcc4112) |
|---|---|---|---|---|---|---|---|
| ATL_WAS | 22-21 | 5.5 | 43.5 | 20-24 (0.70) n=100 | 19-22 (0.58) n=100 | 42-54 (0.70) n=99 | 106-122 (0.67) n=98 |
| BAL_PIT | 13-13 | 2.5 | 39.5 | 20-24 (0.64) n=100 | 21-20 (0.47) n=100 | not run yet | not run yet |
| CHI_BUF | 28-34 | 3.0 | 56.5 | 24-25 (0.50) n=100 | 24-25 (0.51) n=100 | not run yet | not run yet |
| CIN_CAR | 20-45 | -3.5 | 56.5 | 27-19 (0.22) n=100 | 27-20 (0.28) n=100 | 84-122 (0.97) n=100 | 78-121 (0.92) n=99 |
| CLE_NYG | 13-21 | 2.5 | 40.5 | 20-17 (0.36) n=100 | 20-17 (0.38) n=100 | 101-51 (0.02) n=100 | 52-71 (0.76) n=95 |
| DAL_LA | 23-30 | 4.5 | 51.5 | 23-21 (0.38) n=100 | 23-23 (0.46) n=100 | not run yet | not run yet |
| DEN_LV | 31-30 | -6.5 | 44.5 | 26-18 (0.22) n=100 | 21-15 (0.32) n=100 | not run yet | not run yet |
| IND_TEN | 14-20 | 1.5 | 47.5 | 24-19 (0.33) n=100 | 21-20 (0.42) n=100 | 72-43 (0.10) n=100 | 119-68 (0.03) n=97 |
| JAX_HOU | 16-10 | 3.5 | 40.5 | 22-21 (0.39) n=100 | 21-21 (0.52) n=100 | 48-53 (0.60) n=100 | 107-101 (0.34) n=99 |
| MIA_GB | 7-28 | 13.5 | 45.5 | 21-26 (0.69) n=100 | 18-24 (0.70) n=100 | 57-54 (0.45) n=85 | 103-81 (0.08) n=13 |
| NO_TB | 32-20 | 6.5 | 43.5 | 19-22 (0.63) n=100 | 20-21 (0.55) n=100 | not run yet | not run yet |
| NYJ_ARI | 35-14 | -4.5 | 43.5 | 22-21 (0.46) n=100 | 19-18 (0.41) n=100 | not run yet | not run yet |
| SEA_PHI | 25-17 | -11.5 | 40.5 | 24-24 (0.44) n=100 | 23-20 (0.34) n=100 | not run yet | not run yet |
| SF_LAC | 31-21 | -9.5 | 50.5 | 24-25 (0.54) n=100 | 26-19 (0.27) n=100 | not run yet | not run yet |

## V1 Complete score-quality check

| Arm | Game | Seeds attempted | Completed | Passed score check |
|---|---|---|---|---|
| V1 Complete main (split, ade7ba6) | ATL_WAS | 100 | 99 | 41 |
| V1 Complete main (split, ade7ba6) | CIN_CAR | 100 | 100 | 0 |
| V1 Complete main (split, ade7ba6) | CLE_NYG | 100 | 100 | 0 |
| V1 Complete main (split, ade7ba6) | IND_TEN | 100 | 100 | 9 |
| V1 Complete main (split, ade7ba6) | JAX_HOU | 100 | 100 | 44 |
| V1 Complete main (split, ade7ba6) | MIA_GB | 85 | 85 | 19 |
| V1 Complete dev (unified, dcc4112) | ATL_WAS | 100 | 98 | 0 |
| V1 Complete dev (unified, dcc4112) | CIN_CAR | 100 | 99 | 0 |
| V1 Complete dev (unified, dcc4112) | CLE_NYG | 100 | 95 | 7 |
| V1 Complete dev (unified, dcc4112) | IND_TEN | 100 | 97 | 0 |
| V1 Complete dev (unified, dcc4112) | JAX_HOU | 100 | 99 | 0 |
| V1 Complete dev (unified, dcc4112) | MIA_GB | 13 | 13 | 0 |
