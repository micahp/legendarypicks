# Week 14 SLC v1.7 goal-line repair: replay of the 5 blocked seeds

Result: all 5 seeds that blocked with the old V1.7 pack now finish with the repaired pack. This is a 5-seed check, not an admission of the repair.

## What was built and run

- Model: `v1.7-goal-line-repaired` (already in the registry on dev). It uses source commit `c112ef24`. The only code change from the old V1.7 pin `60980da1` is in `slc_playcall.py` (a rushing gain that crosses the goal line is credited only up to the goal line, for the scramble support filter).
- Pack: built from the same inputs as the other Week 14 packs (BUF at GB verified snapshot, same artifacts, same cache). Build took 10 min 10 s and 1.5 GB of memory. The pack contains the repaired `slc_playcall.py`.
- Pack sha256: `f965bfce61189e2aaff2eb7887a3b4dfc80b059a40abe1e9da94e0634317d292`.
- Inputs were prepared again for the new model id (4 games). Each seed ran alone with the same snapshot and seed as the blocked run.
- Code for the replay: dev at `71c5109e`, in a separate copy so the main batch was not touched.

## Result

| Game | Seed | Old stop (quarter, clock, down, score away-home) | Repaired result (away-home) | Complete | Box scores | QB1 is market QB |
|---|---|---|---|---|---|---|
| ATL at CLE | 300054 | Q4, 105 s, 3rd, 11-16 | 13-26 | yes | 1 | yes |
| BUF at GB | 300059 | Q3, 704 s, 3rd, 0-13 | 25-13 | yes | 1 | yes |
| HOU at WAS | 300098 | Q2, 725 s, 3rd, 0-10 | 26-7 | yes | 1 | yes |
| LA at SF | 300054 | Q4, 315 s, 2nd, 10-18 | 37-35 | yes | 1 | yes |
| LA at SF | 300089 | Q3, 257 s, 2nd, 14-14 | 29-16 | yes | 1 | yes |

- Blocked seeds: 0 of 5. Postflight errors: none (box scores present, no Out player with stats, every player with stats is on the roster, QB1 matches the market QB).
- The final scores are one draw each. They say nothing about model quality.
- Score scope for ATL at CLE and HOU at WAS is `regulation_end_only`. The other three are `research_mechanically_verified_final`. This is the same label split as other replays in this run.

## Not done

- No support counts before and after the filter. No check of scoring and player attribution at the goal line. The repair note asks for both.
- No full matched-seed comparison. The repaired pack has not run all 100 seeds for any game, so it cannot be compared with the old V1.7 table. Do not mix these 5 seeds into the V1.7 grading table.
- I did not check that the plays before the old stop are the same as in the old run.
- The repaired pack is not in the main batch. The batch still uses the old V1.7 pack.

## Files

Results are in `/root/runs/week-14/slc-family-100-20261217/repair-replay/` on the fast host. The pack is in `packs-repair/` on both hosts.
