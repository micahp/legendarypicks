# Week 14 SLC model family, 100 seeds per game: graded report

Updated 2026-12-18 20:13 UTC. This report is rebuilt from the saved outputs each time the run advances. It is a partial result.

## Status

- Games complete, all 8 models: 11 of 15 (14_ATL_CLE, 14_BUF_GB, 14_CHI_MIA, 14_HOU_WAS, 14_IND_PHI, 14_KC_CIN, 14_LAC_LV, 14_LA_SF, 14_MIN_NE, 14_NYG_SEA, 14_TEN_DET).
- Jobs passed: 88 of 88 (11 games x 8 models).
- Not run: DEN at NYJ, TB at BAL, PIT at JAX, NO at CAR. Reasons are in Open items.
- V1 and V1.5 run on packs rebuilt with the five blocker fixes, for all 11 games. V1.7 runs on the pack without the goal-line repair.
- Snapshot classes: 7 games are finalized replays (run with --replay). 4 games are prospective forecasts: BUF at GB, LAC at LV, LA at SF, NYG at SEA. Those run as normal forecasts, not replays.
- Seeds 300001 to 300100, 100 per game and model. A blocked seed is a seed that stopped on a source cell with no rows. It is counted and left out of the averages.
- Actual scores come from the Week 14 schedule table, the same source as the V1 Complete report. I checked IND at PHI (27-0) and CHI at MIA against player touchdown totals.
- With 11 games, a few results change the picture. Treat small gaps as noise.
- V1 Complete is the Gridiron engine from the earlier comparison. Its scores are about 67 points per team in that run, so its error columns are not a fair match for a statistical model.
- Scores are graded against the final game result, as in the V1 Complete report. "Cover" uses the market spread and "Over" uses the market total. Market and V1 Complete rows use the same games.

## All 8 models, same 11 games (14_ATL_CLE, 14_BUF_GB, 14_CHI_MIA, 14_HOU_WAS, 14_IND_PHI, 14_KC_CIN, 14_LAC_LV, 14_LA_SF, 14_MIN_NE, 14_NYG_SEA, 14_TEN_DET)

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1-reconciled | 11 | 0.196 | 11.3 | 12.6 | 7/11 | 5/11 | 5/11 | 23.6 | 0/1100 |
| v1.5-reconciled | 11 | 0.217 | 11.4 | 11.6 | 8/11 | 5/11 | 6/11 | 23.6 | 0/1100 |
| v1.6-reconciled | 11 | 0.209 | 12.9 | 13.3 | 6/11 | 4/11 | 4/11 | 21.3 | 0/1100 |
| v1.7-reconciled | 11 | 0.189 | 12.1 | 13.2 | 5/10 | 6/11 | 5/11 | 20.6 | 5/1100 |
| v2-frozen-tnf | 11 | 0.194 | 11.2 | 12.3 | 6/11 | 8/11 | 4/11 | 21.1 | 0/1100 |
| v2-simplified-reconciled | 11 | 0.184 | 10.7 | 12.5 | 9/11 | 8/11 | 5/11 | 22.1 | 0/1100 |
| v2-soft-conditioning-reconciled | 11 | 0.192 | 11.0 | 12.6 | 7/11 | 8/11 | 2/11 | 21.2 | 0/1100 |
| v2-support-aware-reconciled | 11 | 0.201 | 10.7 | 14.5 | 7/10 | 7/11 | 3/11 | 19.2 | 0/1100 |
| V1 Complete (c7c2005, 10 seeds) | 11 | 0.395 | 22.8 | 80.7 | 5/11 | 5/11 | 7/11 | 63.4 | 0/0 |
| Market | 11 | 0.179 | 11.9 | 10.2 | 7/11 | n/a | n/a | 23.0 | 0/0 |

## The 6 models that are not held, 11 games

| Model | Games | Brier | Margin error | Total error | Win right | Cover right | Over right | Points per team | Blocked seeds |
|---|---|---|---|---|---|---|---|---|---|
| v1-reconciled | 11 | 0.196 | 11.3 | 12.6 | 7/11 | 5/11 | 5/11 | 23.6 | 0/1100 |
| v1.5-reconciled | 11 | 0.217 | 11.4 | 11.6 | 8/11 | 5/11 | 6/11 | 23.6 | 0/1100 |
| v1.6-reconciled | 11 | 0.209 | 12.9 | 13.3 | 6/11 | 4/11 | 4/11 | 21.3 | 0/1100 |
| v1.7-reconciled | 11 | 0.189 | 12.1 | 13.2 | 5/10 | 6/11 | 5/11 | 20.6 | 5/1100 |
| v2-frozen-tnf | 11 | 0.194 | 11.2 | 12.3 | 6/11 | 8/11 | 4/11 | 21.1 | 0/1100 |
| v2-simplified-reconciled | 11 | 0.184 | 10.7 | 12.5 | 9/11 | 8/11 | 5/11 | 22.1 | 0/1100 |
| v2-soft-conditioning-reconciled | 11 | 0.192 | 11.0 | 12.6 | 7/11 | 8/11 | 2/11 | 21.2 | 0/1100 |
| v2-support-aware-reconciled | 11 | 0.201 | 10.7 | 14.5 | 7/10 | 7/11 | 3/11 | 19.2 | 0/1100 |
| V1 Complete (c7c2005, 10 seeds) | 11 | 0.395 | 22.8 | 80.7 | 5/11 | 5/11 | 7/11 | 63.4 | 0/0 |
| Market | 11 | 0.179 | 11.9 | 10.2 | 7/11 | n/a | n/a | 23.0 | 0/0 |

## By game (simulated mean score against actual)

| Game | Actual (away-home) | Market spread | Market total | v1 | v1.5 | v1.6 | v1.7 | v2-frozen-tnf | v2-simplified | v2-soft-conditioning | v2-support-aware |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ATL_CLE | 13-27 | 3.5 | 37.5 | 19-19 (0.46) | 21-19 (0.42) | 15-20 (0.59) | 14-19 (0.67) | 15-20 (0.69) | 20-19 (0.40) | 19-18 (0.47) | 18-17 (0.45) |
| BUF_GB | 40-37 | -2.5 | 51.5 | 26-24 (0.37) | 26-24 (0.47) | 20-25 (0.63) | 20-21 (0.53) | 22-22 (0.53) | 24-22 (0.41) | 25-21 (0.38) | 21-18 (0.37) |
| CHI_MIA | 29-23 | -16.5 | 39.5 | 25-20 (0.33) | 25-21 (0.37) | 28-10 (0.08) | 28-11 (0.08) | 27-14 (0.14) | 26-14 (0.15) | 24-15 (0.24) | 23-13 (0.21) |
| HOU_WAS | 19-22 | -3.0 | 44.5 | 22-24 (0.57) | 22-22 (0.46) | 22-22 (0.51) | 21-20 (0.44) | 21-22 (0.51) | 21-22 (0.53) | 21-21 (0.49) | 19-18 (0.45) |
| IND_PHI | 27-0 | 3.0 | 41.5 | 20-29 (0.76) | 21-29 (0.80) | 18-22 (0.63) | 20-19 (0.52) | 18-21 (0.60) | 20-23 (0.61) | 20-22 (0.53) | 18-21 (0.69) |
| KC_CIN | 20-30 | -2.5 | 49.5 | 27-27 (0.47) | 26-27 (0.58) | 26-26 (0.48) | 26-25 (0.47) | 25-24 (0.47) | 25-26 (0.58) | 23-24 (0.55) | 22-21 (0.50) |
| LAC_LV | 41-18 | 3.0 | 43.5 | 26-19 (0.28) | 27-19 (0.20) | 15-19 (0.55) | 16-17 (0.52) | 19-19 (0.52) | 19-18 (0.46) | 18-18 (0.49) | 18-14 (0.37) |
| LA_SF | 12-27 | 4.5 | 46.5 | 27-26 (0.47) | 24-25 (0.54) | 26-26 (0.47) | 27-26 (0.50) | 22-25 (0.62) | 23-29 (0.66) | 24-25 (0.49) | 20-23 (0.61) |
| MIN_NE | 10-9 | -4.5 | 39.5 | 26-24 (0.37) | 26-24 (0.46) | 24-19 (0.31) | 21-16 (0.34) | 21-21 (0.51) | 23-22 (0.46) | 22-19 (0.45) | 20-20 (0.48) |
| NYG_SEA | 10-38 | 9.5 | 39.5 | 20-25 (0.73) | 21-26 (0.68) | 17-23 (0.69) | 18-22 (0.63) | 19-22 (0.64) | 19-23 (0.65) | 18-23 (0.69) | 15-22 (0.72) |
| TEN_DET | 24-31 | 9.5 | 53.5 | 17-28 (0.90) | 16-28 (0.86) | 18-27 (0.77) | 19-27 (0.76) | 19-25 (0.76) | 20-27 (0.76) | 19-26 (0.71) | 16-24 (0.69) |

The number in brackets is the share of seeds the home team won.

## Blocked seeds

| Model | Blocked | Seeds | Reasons |
|---|---|---|---|
| v1-reconciled | 0 | 1100 | none |
| v1.5-reconciled | 0 | 1100 | none |
| v1.6-reconciled | 0 | 1100 | none |
| v1.7-reconciled | 5 | 1100 | no_supported_outcome_for_intent x5 |
| v2-frozen-tnf | 0 | 1100 | none |
| v2-simplified-reconciled | 0 | 1100 | none |
| v2-soft-conditioning-reconciled | 0 | 1100 | none |
| v2-support-aware-reconciled | 0 | 1100 | none |

## Props

### The three NFL props engines (Week 14, matched rows)

These are the Legendary Picks NFL player-prop systems. Marcel-lite is the live player baseline. Spec B v2 is the raw stat generator. Spec B v2 + Forward Platt is a research candidate. It is not promoted.

Grader: `grade_nfl_prop_baseline.py` (Marcel-lite) and `grade_nfl_prop_probabilities.py` (v2) for 2026, and `nfl_prop_forward_platt_candidate.py` (Forward Platt), run on the dev database against settled 2026 props. Week 14 covers 15 games. The matched set is the 3,272 prop lines that all three engines priced.

| Engine | Brier (matched) | Market Brier (matched) | Sides taken | Side right |
|---|---|---|---|---|
| Marcel-lite | 0.2412 | 0.2370 | 3,195 | 56.0% |
| Spec B v2 raw | 0.2447 | 0.2370 | 3,272 | 49.0% |
| Spec B v2 + Forward Platt | 0.2282 | 0.2373 | 3,272 | 47.5% |

Lower Brier is better. The market row is the price on the same lines. These are one week and a small sample, so treat differences as tentative.

Season-wide (weeks 3 to 15, 83,409 items), from the candidate script's own paired test:
- Forward Platt vs raw v2: Brier better by 0.0155 (interval excludes zero).
- Forward Platt vs market: Brier worse by 0.0015 (interval includes zero, not established).
- The script lists three reasons it is not promoted: pre-kickoff projection and injury inputs are not independently verified, the played-only subset has selection, and no independent market increment is claimed.

### SLC family props (separate set, not the NFL engines above)

Props for the 8 SLC models, graded from the saved box scores on the 11 games above. This is a separate system from the three NFL engines.

| Model | Props graded | Brier | Market Brier | Sides taken | Side right |
|---|---|---|---|---|---|
| v1-reconciled | 11630 | 0.288 | 0.243 | 11601 | 55.1% |
| v1.5-reconciled | 11630 | 0.286 | 0.243 | 11573 | 57.0% |
| v1.6-reconciled | 11630 | 0.277 | 0.243 | 11566 | 48.4% |
| v1.7-reconciled | 11630 | 0.288 | 0.243 | 11593 | 46.1% |
| v2-frozen-tnf | 11630 | 0.272 | 0.243 | 11587 | 52.1% |
| v2-simplified-reconciled | 11630 | 0.267 | 0.243 | 11586 | 54.2% |
| v2-soft-conditioning-reconciled | 11630 | 0.271 | 0.243 | 11583 | 54.9% |
| v2-support-aware-reconciled | 11630 | 0.277 | 0.243 | 11585 | 54.3% |
| V1 Complete (c7c2005), 14 games | 15224 | 0.434 | 0.244 | 15145 | 52.3% |

The V1 Complete row comes from the engine compare, on its 14-game prop set (DEN at NYJ, NO at CAR and TB at BAL are included there, PIT at JAX is not). It is not the same 11 games, so compare it with care. The market Brier for the 11 games is 0.243.

## Open items

- NO at CAR: not in the 11-game table. The first snapshot listed Tyler Shough as QB1, but Spencer Rattler was the market QB and played. After the injury fix, all 8 models ran 100 seeds on NO at CAR and pass. See [ALL-RUNS.md](ALL-RUNS.md).
- PIT at JAX: excluded. The prospective snapshot is refused by the season-history guard (SCORE_SOURCE_ELIGIBLE_HISTORY_EXPANDS).
- Week 13 bye snap-count check: fixed (eb1a24e6). IND at PHI ran in this batch.
- DEN at NYJ: the only post-kickoff snapshot has one weak player identity match, so the gate refuses it. TB at BAL has no official roster evidence in its snapshot.
- V1.7 blocked seeds have a different cause that the five fixes do not cover.
- Player box scores are saved for every seed. Prop grading is in the Props section.
