# Week 14 SLC model family, 100 seeds per game: graded report

Updated 2026-12-18 01:02 UTC. This report is rebuilt from the saved outputs each time the run advances. It is a partial result.

## Status

- Games with at least one finished job: 9 of 15 (14_ATL_CLE, 14_BUF_GB, 14_CHI_MIA, 14_HOU_WAS, 14_IND_PHI, 14_KC_CIN, 14_LAC_LV, 14_LA_SF, 14_MIN_NE).
- Jobs passed: 55 of 120.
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

## The 6 models that are not held, 8 games

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1.6-reconciled | 8 | 0.258 | 14.3 | 13.1 | 3/8 | 3/8 | 3/8 | 21.3 | 0/800 |
| v1.7-reconciled | 8 | 0.221 | 13.0 | 13.8 | 2/7 | 5/8 | 3/8 | 20.6 | 5/800 |
| v2-frozen-tnf | 8 | 0.210 | 11.9 | 11.8 | 4/8 | 6/8 | 3/8 | 21.1 | 0/800 |
| v2-simplified-reconciled | 8 | 0.205 | 11.6 | 12.3 | 6/8 | 6/8 | 4/8 | 22.0 | 0/800 |
| v2-soft-conditioning-reconciled | 8 | 0.216 | 12.0 | 12.5 | 4/8 | 6/8 | 1/8 | 21.2 | 0/800 |
| v2-support-aware-reconciled | 8 | 0.226 | 11.8 | 14.2 | 4/7 | 5/8 | 3/8 | 19.0 | 0/800 |
| V1 Complete (c7c2005, 10 seeds) | 8 | 0.436 | 23.7 | 73.9 | 4/8 | 4/8 | 5/8 | 61.0 | 0/0 |
| Market | 8 | 0.223 | 13.3 | 10.2 | 4/8 | n/a | n/a | 24.1 | 0/0 |

## By game (simulated mean score against actual)

| Game | Actual (away-home) | Market spread | Market total | v1 | v1.5 | v1.6 | v1.7 | v2-frozen-tnf | v2-simplified | v2-soft-conditioning | v2-support-aware |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ATL_CLE | 13-27 | 3.5 | 37.5 | 22-18 (0.33) | 20-20 (0.55) | 15-20 (0.59) | 14-19 (0.67) | 15-20 (0.69) | 20-19 (0.40) | 19-18 (0.47) | 18-17 (0.45) |
| BUF_GB | 40-37 | -2.5 | 51.5 | 28-26 (0.45) | 27-26 (0.49) | 20-25 (0.63) | 20-21 (0.53) | 22-22 (0.53) | 24-22 (0.41) | 25-21 (0.38) | 21-18 (0.37) |
| CHI_MIA | 29-23 | -16.5 | 39.5 | 25-22 (0.38) | 28-20 (0.30) | 28-10 (0.08) | 28-11 (0.08) | 27-14 (0.14) | 26-14 (0.15) | 24-15 (0.24) | 23-13 (0.21) |
| HOU_WAS | 19-22 | -3.0 | 44.5 | n/a | n/a | 22-22 (0.51) | 21-20 (0.44) | 21-22 (0.51) | 21-22 (0.53) | 21-21 (0.49) | 19-18 (0.45) |
| IND_PHI | 27-0 | 3.0 | 41.5 | n/a | n/a | 18-22 (0.63) | 20-19 (0.52) | 18-21 (0.60) | 20-23 (0.61) | 20-22 (0.53) | 18-21 (0.69) |
| KC_CIN | 20-30 | -2.5 | 49.5 | n/a | n/a | 26-26 (0.48) | 26-25 (0.47) | 25-24 (0.47) | 25-26 (0.58) | 23-24 (0.55) | 22-21 (0.50) |
| LAC_LV | 41-18 | 3.0 | 43.5 | n/a | n/a | 15-19 (0.55) | 16-17 (0.52) | 19-19 (0.52) | 19-18 (0.46) | 18-18 (0.49) | 18-14 (0.37) |
| LA_SF | 12-27 | 4.5 | 46.5 | n/a | n/a | 26-26 (0.47) | 27-26 (0.50) | 22-25 (0.62) | 23-29 (0.66) | 24-25 (0.49) | 20-23 (0.61) |
| MIN_NE | 10-9 | -4.5 | 39.5 | n/a | n/a | 24-19 (0.31) | n/a | n/a | n/a | n/a | n/a |

The number in brackets is the share of seeds the home team won.

## Blocked seeds

| Model | Blocked | Seeds | Reasons |
|---|---|---|---|
| v1-reconciled | 10 | 300 | qb_scramble_source_rows_missing x7, non_scramble_run_source_rows_missing x1, blocked_kick_outcome_unresolved x1, playcall_no_run_outcomes_in_cell x1 |
| v1.5-reconciled | 7 | 300 | qb_scramble_source_rows_missing x3, blocked_kick_outcome_unresolved x2, safety_free_kick_not_modelled x1, playcall_no_run_outcomes_in_cell x1 |
| v1.6-reconciled | 0 | 900 | none |
| v1.7-reconciled | 5 | 800 | no_supported_outcome_for_intent x5 |
| v2-frozen-tnf | 0 | 800 | none |
| v2-simplified-reconciled | 0 | 800 | none |
| v2-soft-conditioning-reconciled | 0 | 800 | none |
| v2-support-aware-reconciled | 0 | 800 | none |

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
