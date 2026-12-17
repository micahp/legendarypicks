# Week 14 SLC model family, 100 seeds per game: graded report

Updated 2026-12-17 22:54 UTC. This report is rebuilt from the saved outputs each time the run advances. It is a partial result.

## Status

- Games with at least one finished job: 5 of 15 (14_ATL_CLE, 14_BUF_GB, 14_CHI_MIA, 14_HOU_WAS, 14_IND_PHI).
- Jobs passed: 32 of 120.
- Not run yet: DEN at NYJ and TB at BAL (no snapshot passes the replay gate; see Open items). The other games run in order.
- V1 and V1.5 are held. Their existing results used packs built without the five blocker fixes. A rebuilt pack with the fixes is ready, and a full rerun is waiting for a decision (see Blocked seeds).
- Snapshots are post-kickoff finalized replays, except BUF at GB, which has a verified pre-kickoff snapshot. No result here is a forecast.
- Seeds 300001 to 300100, 100 per game and model. A blocked seed is a seed that stopped on a source cell with no rows. It is counted and left out of the averages.
- Actual scores come from the Week 14 schedule table, the same source as the V1 Complete report. I checked IND at PHI (27-0) and CHI at MIA against player touchdown totals.
- With 3 to 5 games, a difference of one game right or wrong is noise. Do not rank models from this version.
- V1 Complete is the Gridiron engine from the earlier comparison. Its scores are about 67 points per team in that run, so its error columns are not a fair match for a statistical model.
- Scores are graded against the final game result, as in the V1 Complete report. "Cover" uses the market spread and "Over" uses the market total. Market and V1 Complete rows use the same games.

## All 8 models, same 3 games (14_ATL_CLE, 14_BUF_GB, 14_CHI_MIA)

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1-reconciled | 3 | 0.268 | 7.3 | 9.5 | 2/3 | 1/3 | 3/3 | 23.4 | 10/300 |
| v1.5-reconciled | 3 | 0.178 | 6.3 | 9.2 | 3/3 | 1/3 | 3/3 | 23.6 | 7/300 |
| v1.6-reconciled | 3 | 0.190 | 9.5 | 16.8 | 2/3 | 1/3 | 0/3 | 19.8 | 0/300 |
| v1.7-reconciled | 3 | 0.131 | 7.9 | 19.0 | 2/3 | 1/3 | 0/3 | 18.7 | 2/300 |
| v2-frozen-tnf | 3 | 0.130 | 6.3 | 16.3 | 2/3 | 2/3 | 1/3 | 20.0 | 0/300 |
| v2-simplified-reconciled | 3 | 0.182 | 7.1 | 14.5 | 2/3 | 2/3 | 2/3 | 20.9 | 0/300 |
| v2-soft-conditioning-reconciled | 3 | 0.160 | 6.1 | 15.7 | 2/3 | 2/3 | 0/3 | 20.3 | 0/300 |
| v2-support-aware-reconciled | 3 | 0.163 | 6.1 | 19.7 | 2/3 | 2/3 | 0/3 | 18.3 | 0/300 |
| V1 Complete (c7c2005, 10 seeds) | 3 | 0.720 | 29.6 | 77.4 | 1/3 | 1/3 | 3/3 | 66.9 | 0/0 |
| Market | 3 | 0.109 | 7.2 | 13.5 | 3/3 | n/a | n/a | 28.2 | 0/0 |

## The 6 models that are not held, 4 games

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1.6-reconciled | 4 | 0.203 | 8.0 | 13.2 | 3/4 | 2/4 | 1/4 | 20.3 | 0/400 |
| v1.7-reconciled | 4 | 0.176 | 6.8 | 14.4 | 2/4 | 2/4 | 1/4 | 19.2 | 3/400 |
| v2-frozen-tnf | 4 | 0.157 | 5.3 | 12.9 | 3/4 | 3/4 | 2/4 | 20.5 | 0/400 |
| v2-simplified-reconciled | 4 | 0.192 | 5.9 | 11.5 | 3/4 | 3/4 | 3/4 | 21.2 | 0/400 |
| v2-soft-conditioning-reconciled | 4 | 0.185 | 5.3 | 12.1 | 2/4 | 3/4 | 1/4 | 20.6 | 0/400 |
| v2-support-aware-reconciled | 4 | 0.198 | 5.6 | 15.9 | 2/4 | 3/4 | 1/4 | 18.3 | 0/400 |
| V1 Complete (c7c2005, 10 seeds) | 4 | 0.542 | 25.6 | 75.0 | 2/4 | 2/4 | 3/4 | 63.8 | 0/0 |
| Market | 4 | 0.170 | 6.9 | 11.0 | 3/4 | n/a | n/a | 26.2 | 0/0 |

## By game (simulated mean score against actual)

| Game | Actual (away-home) | Market spread | Market total | v1 | v1.5 | v1.6 | v1.7 | v2-frozen-tnf | v2-simplified | v2-soft-conditioning | v2-support-aware |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ATL_CLE | 13-27 | 3.5 | 37.5 | 22-18 (0.33) | 20-20 (0.55) | 15-20 (0.59) | 14-19 (0.67) | 15-20 (0.69) | 20-19 (0.40) | 19-18 (0.47) | 18-17 (0.45) |
| BUF_GB | 40-37 | -2.5 | 51.5 | 28-26 (0.45) | 27-26 (0.49) | 20-25 (0.63) | 20-21 (0.53) | 22-22 (0.53) | 24-22 (0.41) | 25-21 (0.38) | 21-18 (0.37) |
| CHI_MIA | 29-23 | -16.5 | 39.5 | 25-22 (0.38) | 28-20 (0.30) | 28-10 (0.08) | 28-11 (0.08) | 27-14 (0.14) | 26-14 (0.15) | 24-15 (0.24) | 23-13 (0.21) |
| HOU_WAS | 19-22 | -3.0 | 44.5 | n/a | n/a | 22-22 (0.51) | 21-20 (0.44) | 21-22 (0.51) | 21-22 (0.53) | 21-21 (0.49) | 19-18 (0.45) |
| IND_PHI | 27-0 | 3.0 | 41.5 | n/a | n/a | 18-22 (0.63) | 20-19 (0.52) | n/a | n/a | n/a | n/a |

The number in brackets is the share of seeds the home team won.

## Blocked seeds

| Model | Blocked | Seeds | Reasons |
|---|---|---|---|
| v1-reconciled | 10 | 300 | qb_scramble_source_rows_missing x7, non_scramble_run_source_rows_missing x1, blocked_kick_outcome_unresolved x1, playcall_no_run_outcomes_in_cell x1 |
| v1.5-reconciled | 7 | 300 | qb_scramble_source_rows_missing x3, blocked_kick_outcome_unresolved x2, safety_free_kick_not_modelled x1, playcall_no_run_outcomes_in_cell x1 |
| v1.6-reconciled | 0 | 500 | none |
| v1.7-reconciled | 3 | 500 | no_supported_outcome_for_intent x3 |
| v2-frozen-tnf | 0 | 400 | none |
| v2-simplified-reconciled | 0 | 400 | none |
| v2-soft-conditioning-reconciled | 0 | 400 | none |
| v2-support-aware-reconciled | 0 | 400 | none |

### Blocked V1 and V1.5 seeds rerun with the five blocker fixes

Only the seeds that blocked were rerun, on packs rebuilt with the fixes on. This is a separate table. A test on seeds that had finished showed that the fixes change every seed, so these results must not be mixed into the tables above.

| Game | Model | Seed | Result with fixes | Home | Away |
|---|---|---|---|---|---|
| ATL_CLE | v1 | 300016 | complete | 21 | 38 |
| ATL_CLE | v1 | 300045 | complete | 37 | 30 |
| ATL_CLE | v1.5 | 300004 | complete | 17 | 9 |
| ATL_CLE | v1.5 | 300091 | complete | 14 | 23 |
| BUF_GB | v1 | 300040 | complete | 27 | 23 |
| BUF_GB | v1 | 300052 | complete | 16 | 37 |
| BUF_GB | v1 | 300053 | complete | 33 | 38 |
| BUF_GB | v1 | 300059 | complete | 10 | 31 |
| BUF_GB | v1 | 300088 | complete | 31 | 24 |
| BUF_GB | v1.5 | 300047 | complete | 37 | 20 |
| BUF_GB | v1.5 | 300078 | complete | 23 | 37 |
| BUF_GB | v1.5 | 300081 | complete | 13 | 49 |
| CHI_MIA | v1 | 300003 | complete | 10 | 36 |
| CHI_MIA | v1 | 300029 | complete | 30 | 20 |
| CHI_MIA | v1 | 300040 | complete | 3 | 27 |
| CHI_MIA | v1.5 | 300012 | complete | 38 | 23 |
| CHI_MIA | v1.5 | 300089 | complete | 13 | 24 |

## Open items

- The run stopped at IND at PHI because the snap-count check refused teams on a Week 13 bye (BAL, IND, LV, NYJ). The schedule confirms the bye. The fix is committed (eb1a24e6) and the IND at PHI prepare now passes. The run restarts after the blocked-seed rerun.
- DEN at NYJ: the only post-kickoff snapshot has one weak player identity match, so the gate refuses it. TB at BAL has no official roster evidence in its snapshot.
- V1.7 blocked seeds have a different cause that the five fixes do not cover.
- Player box scores are saved for every seed. Prop grading is not in this version of the report.
