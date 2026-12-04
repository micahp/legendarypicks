# KC at LA Rams: Week 13, 100 seeds per model

The five requested batches completed on workspace host vmi2215705 using CPython 3.12.13 and the locked runtime. Each model used seeds 300001–300100. Counts and scores below were reconstructed from the chunk reports; every chunk hash was checked against its manifest and every reported game was complete and valid under its runner's acceptance gate.

| Model | Valid | KC wins | LAR wins | Ties | Mean KC points | Mean LAR points |
|---|---:|---:|---:|---:|---:|---:|
| v1 | 100 / 100 | 45 | 55 | 0 | 27.31 | 28.51 |
| v1.5 | 100 / 100 | 51 | 49 | 0 | 27.91 | 27.19 |
| v1.6 | 100 / 100 | 51 | 48 | 1 | 27.91 | 27.47 |
| v1.7 | 100 / 100 | 51 | 49 | 0 | 29.18 | 28.86 |
| v2_frozen | 100 / 100 | 51 | 48 | 1 | 26.26 | 25.63 |

The final was KC 17, LAR 10. Per-model outcome and player-stat grades are in [kc-la-grades.json](kc-la-grades.json). The game-level grading uses all 100 valid seeds per model: win probability Brier score, forecast mean margin error, and total-points error. Player prop-style grading reports absolute error between each simulated player-stat mean and the actual box score for 91 player/stat combinations per model; it does not use sportsbook or consensus over/under lines. Actual player stats came from the [Chiefs official game center](https://www.chiefs.com/game-day/2026/reg-week13/chiefs-at-rams/) and were cross-checked against the [Siren Sports box score](https://www.sirenmedia.us/sports/game/football/401873096).

These are one-game retrospective grades, not evidence of model accuracy across games. The inputs were frozen before kickoff, but the grading and run completion happened after kickoff.

Opportunity V1 is now graded from the `nfl_fantasy_projections` rows in the development database, using run `opfv1-2026-w13-20261202T013523+0000-9eacc7ec`, as-of 2026-12-02T00:57:47Z. Among 18 players with postgame offensive stat lines matched by player and team, fantasy-point MAE was 2.661 standard, 2.776 half-PPR, and 2.986 PPR; projection bias (projection minus actual) was +0.985, +0.771, and +0.557 points respectively. Player level results and actual scoring are in [opportunity-v1-grade.json](opportunity-v1-grade.json). Players absent from the box score were not assigned zero. These one-game numbers are descriptive, not a slate-wide accuracy claim. The TNF history also includes existing grades for [IND–HOU (Nov. 19)](../../tnf-batch-ind-hou-2026-11-19/grades.json) and [GB–LAR (Nov. 26)](../../week12-gb-la-grades-2026-11-26/grades.json), including player props; those were not recomputed here.

## Provenance and acceptance

The exact model commits, input hashes, runtime lock, chunk hashes and results are in the accompanying manifests; individual scores and seed identifiers are in [scores.json](scores.json). The file [manifest-v2-frozen.json](manifest-v2-frozen.json) records only `v2_frozen`. There is no standalone PBV1 model run in these artifacts; the filename previously implied otherwise and has been corrected. The completed cohort is V1, V1.5, V1.6, V1.7, and V2 Frozen. The raw outputs remain on vmi2215705 under `/root/runs/week-13/tnf-kc-la-2026-12-03-100seed-workspace/`.

The Kenneth Walker audit found a pregame roster-resolution exclusion, not an identity mismatch: GSIS `00-0038134` and LP player ID `23131` join consistently, and the official roster membership says active, but `roster_resolution` labels him `injury_out`, `official_eligible=false`, and `projected_participant=false`. Across all five runs he has zero carries and targets in every seed. See [kenneth-walker-attribution-audit.json](kenneth-walker-attribution-audit.json). The saved forecast was not altered; the output exposes a stale or contradictory availability decision that needs a separate roster-input repair.

Opportunity V1 participation coverage is now explicit in [opportunity-v1-grade.json](opportunity-v1-grade.json). Its run projected 44 KC–LAR players: 27 available, 3 questionable, and 14 out. Eighteen eligible players have offensive box-score lines and were graded. Twelve eligible players do not appear in the offensive box-score lines; they remain ungraded because neither dev nor production has Week 13 snap-count or player-game availability rows to distinguish DNP from played-with-zero-stats. They were not scored as zero. nflverse documents PFR snap-count updates four times daily when the source has published them ([update schedule](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html#pfr-snap-count-data)); those rows were absent from both databases at this audit.

V1.7's initial smoke was rejected because the runner accepted `valid_final` but the result used `release_validated_final`. The isolated retry changed the gate to accept that scope only with `forecast_release_validated=true`; its runner commit is `c214579f6574cfcff0112418157b65aed92b2f86`. This is a different acceptance gate from the original and the change is recorded in [v1.7-gate.patch](v1.7-gate.patch). The rejected artifacts are retained in `outputs-run3/v1.7`; the completed retry is in `outputs-run4/v1.7`. These results have not been independently audited beyond the checks described above.
