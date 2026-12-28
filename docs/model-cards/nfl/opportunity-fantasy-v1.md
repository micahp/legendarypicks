# Opportunity fantasy V1 — ESPN-style baseline

**Status: frozen model integrated into the application on the research branch; not deployed.** Week 13 projection generation, persistence, API serving, NFL rankings and player-page rendering have been exercised against verified pregame inputs. Prospective accuracy evaluation continues independently. This is LP's independent interpretation of opportunity-first projection methodology, not ESPN's proprietary algorithm. It is not an SLC version or a replacement for the frozen Spec B V2 baseline. [Method reference](../../PROJECTIONS-METHODOLOGY.md) · [Prior Spec B results](../../RESULTS-player-projection-v2-2026-10-12.md).

```mermaid
flowchart TD
 A["Earlier NFL weekly stats"] --> B["Existing Spec B volume, share, rate estimators"]
 S["Frozen LP roster / kickoff / identities"] --> C["Availability scenarios + QB depth order"]
 B --> D["Conserved team targets / carries / attempts"]
 C --> D
 D --> E["Regressed conditional efficiency + turnover rates"]
 E --> F["Expected stat lines and fantasy points"]
 F --> G["Position ranks, tiers, FLEX ranks"]
 F --> H["Frozen export for grading"]
```

## Implementation and identity

[Source at 00d24cc3](https://github.com/micahp/legendarypicks/blob/00d24cc329a1f53623854b0d1a254e8671125b8e/backend/nfl_fantasy_projection_baseline.py) · [Focused tests](https://github.com/micahp/legendarypicks/blob/c8f244aafaecd2e7dab219ef4aa5eebe38ddcaa0/backend/test_nfl_fantasy_projection_baseline.py). Version `opportunity-fantasy-v1`; no learned new constants from the evaluation slate. Reuses Spec B's existing recency and shrinkage constants; turnover prior strengths 320 attempts and 160 combined opportunities are provisional choices, not fitted. Questionable availability 0.682 is the existing 2024–25 estimate; independent designation scenarios, no in-game exit modeling. Healthy availability is not guaranteed participation. QB takes attempts if highest available depth rank in a scenario. RB/WR/TE and starter QB shares use historical usage, explicit residual (existing OTHER for carries/targets); no sportsbook or fantasy provider values used. Per-team allocations conserve each opportunity budget. Scoring: pass TD 4, rush/rec TD 6, pass yards /25, rush/rec yards /10, INT/lost fumble -2, receptions 0/0.5/1. No return or two-point points; non-QB passes omitted. Fumble denominator is combined attempts/carries/targets, a proxy, not true touches. Zero support for a turnover rate is unknown, not a fabricated zero. Rankings deterministic within supplied slate; ties by ID; tier width = league size; FLEX = RB/WR/TE pool, not lineup-specific eligibility.

## Run (canonical LP Python, read-only database)

From repo root, with actual frozen matchup JSONs built by the maintained snapshot pipeline; no new ESPN requests:

```sh
lp-python backend/nfl_fantasy_projection_baseline.py --db /path/to/picks.dev.db \
  --lp-snapshot /path/to/frozen-game.json /path/to/other-frozen-game.json \
  --output /path/to/new-forecast.json --league-size 12 --reception-points 1
cd backend
lp-python -m unittest test_nfl_fantasy_projection_baseline
```

Alternatively `--snapshot` accepts an explicit JSON manifest with season, week, offset-aware as_of, games containing game_id, away, home, offset-aware kickoff, and rosters keyed by team with player_id, position (QB/RB/WR/TE), availability (available/questionable/doubtful/out), and QB depth_rank. All games must share one cutoff for the LP adapter. Uses existing snapshot hash validation, resolves GSIS to LP player IDs, verifies schedule/kickoff; unresolved identity or ambiguous QB order fails closed. Explicit manifest not certified as-of. Result includes hash of input and selected history, unallocated opportunity and ranking coverage. Output uses exclusive creation. The integrated fantasy-specific builder uses ESPN player IDs resolved to unique canonical LP players, with pinned source manifests and cutoff checks.

## Acceptance and remaining research

Focused SQLite test fixtures cover team budget reconciliation, all stat lines/ranks, availability redistribution, backup quarterback, no target-week actual dependence, cutoff/kickoff and missing scoring fields. Tests committed but **not run** in the coordinator environment. First run those and a small sealed real-data slate before full benchmark. Verify snapshot adapter with actual artifacts, historical completeness, prior-week logs, exact position history, capture timestamps and coverage; early season without earlier volume support fails explicitly. No season-opener prior yet. Do not claim prospective accuracy from current mutable DB. Current output is always retrospective/unverified. A roster player with little history can receive position prior share; assess backup role inflation. Goal-line roles, recent with/without role changes and opponent-specific efficiency remain challengers, not tuned defaults. Point forecasts only; no calibrated joint distributions, prop Brier, tier probabilities or lineup optimizer claimed.

Compare on matched as-of player-week cohorts with frozen ESPN, existing Spec B V2 and Marcel-lite. Point MAE/RMSE, bias, positional rank correlation and pairwise accuracy, top-k and lineup regret with identical scoring and eligibility. Do not select a candidate on the held-out cohort; freeze before evaluation, report missing players and unavailable actuals, retain earlier failed experiments. Later model distributions if evidence justifies; use a joint slate model for finish-tier probabilities rather than pretending marginal samples are independent. Runtime integration does not change model parameters or SLC versions.

### Week 13 application integration, 2026-12-02

Integrated on `research/fantasy-projection-baseline-2026-11-30`: the existing NFL projection job can build a cutoff-checked frozen Opportunity slate and append three scoring formats to `nfl_fantasy_projection_runs` and `nfl_fantasy_projections`. Refreshes create a new immutable run; earlier forecasts remain available for grading. `GET /api/nfl/fantasy-projections` serves slate rankings with PPR, half-PPR and standard scoring and ALL/QB/RB/WR/TE/FLEX filters. The player endpoint serves the same model's weekly estimate. During the regular season the NFL league home shows weekly rankings; the offseason surface, draft board and mock draft remain available separately. Model identity is `opportunity-fantasy-v1`.

Week 13 run `opfv1-2026-w13-20261202T013523+0000-9eacc7ec`: 1,674 projection rows, 558 players, 14 games, all three formats. Frozen input SHA-256 `7c2ee9edb2c46377707c78740197f8af11b62e159d9f5b4ae965b8df76ec5069`; history SHA-256 `0c4997bcecbe09a70f311ba63492bce12ee0677885c147b1cb5de739718bc4a5`. Input source status is `prospective_verified`; it was generated from time-stamped ESPN roster captures, the official nflverse 2026 depth chart and schedule, and canonical LP identities. ESPN IDs map to unique LP players. Two quarterbacks absent from depth-chart listings receive an explicit after-charted-QBs fallback rank. Rows with zero availability remain stored but are intentionally unranked; all other rows receive positional or FLEX rank. This fantasy input is model-scoped and does not weaken the separate GSIS requirements of full-game Oracle snapshots. Full run metadata, per-filter API counts, rank coverage and screenshot hashes are in the [integration evidence JSON](../../research/fantasy-projection-baseline-2026-11/week-13/runs/opportunity-v1-week13-integration.json); the exact frozen slate is [here](../../research/fantasy-projection-baseline-2026-11/week-13/inputs-espn/opportunity-slate-2026-w13-7c2ee9edb2c4.json).

Verification: 40 focused backend tests passed. The local API returned all formats and position filters; the NFL homepage and player page rendered the saved run on desktop and mobile without horizontal overflow or browser errors. Screenshots are in [Week 13 run evidence](../../research/fantasy-projection-baseline-2026-11/week-13/runs/screenshots/). A repository-wide TypeScript check could not run in this worktree because its frontend test/type dependencies are absent; browser rendering used the existing local app dependencies. The local integration is not deployed.

### Real-data preflight, 2026-11-30

Source audit of [weekly ingestion](../../../backend/ingest_nfl_weekly_stats.py) confirms inactive phase blocks are sparse, and lateral receiving TDs can occur without targets/receptions. Baseline reader now fills only structurally inactive blocks; active missing fields refuse. Added sparse-row and lateral tests. Local coordinator container has no LP DB or canonical interpreter, and GitHub DNS/download fails; tests and actual-data forecasts remain unexecuted. Existing checked-in Week 11 IND–HOU snapshot is a candidate for the first read-only smoke on LP's managed host. No forecast result or grading claim.

### Week 11 sealed-slate run, 2026-11-30

Ran `opportunity-fantasy-v1` read-only on the dev database against the 12 sealed Week 11 snapshots in `docs/research/model-snapshots-2026/week-11/` (streak files excluded). The adapter requires one shared capture cutoff, and the sealed files use five. The 12 games therefore ran as five separate slates: 7 games at 2026-11-22 16:30 UTC, 2 games at 19:55, and one game each at 19:35, 23:50 and 11-19 23:45 (IND-HOU). Result: 356 players scored, 354 ranked. The two unranked players are doubtful with 0 availability. Position ranks compare only within one run. Evidence, manifest and summaries: [week-11 folder](../../research/fantasy-projection-baseline-2026-11/week-11/summary.json). Status stays `retrospective_or_unverified`. Grading is in the next section. No ESPN comparison was possible, and no prospective accuracy is claimed.

### Week 11 grading, 2026-11-30

Grader: [`backend/grade_nfl_opportunity_fantasy.py`](../../../backend/grade_nfl_opportunity_fantasy.py) (renamed from the week-specific name; the Week 11 output is unchanged). Output: [`grades-w11.json`](../../research/fantasy-projection-baseline-2026-11/week-11/grades/grades-w11.json). Spec B V2 and Marcel-lite were recomputed as of Week 11 from the same history (weeks before 11 only). Scoring is PPR minus turnovers, because Marcel-lite does not project INT or lost fumbles. All projections are conditional on playing. Error is projected minus actual.

**Coverage.** 356 projected player-games. 263 have an actual log row. The other 93 are treated as not played and left out of every error figure. The common evaluation set is 244 player-games across 12 games. Week 11 has 13 games. CIN-WAS has no sealed snapshot and no projections. 25 projected players have no earlier 2026 logs.

| Metric (common set, n = 244) | Opportunity V1 | Spec B V2 | Marcel-lite |
|---|---|---|---|
| Fantasy points MAE / RMSE | 3.83 / 5.50 | 3.92 / 5.71 | 4.01 / 5.61 |
| Targets MAE | 1.48 | 1.46 | 1.50 |
| Receiving yards MAE | 13.2 | 12.9 | 13.6 |
| Rushing yards MAE | 6.3 | 6.4 | 7.0 |
| Passing yards MAE | 3.9 | 4.9 | 3.9 |

Paired fantasy MAE difference (V1 minus baseline), with a 95% interval from a game-clustered bootstrap: against Spec B V2, -0.09 [-0.28, +0.09]. Against Marcel-lite, -0.18 [-0.47, +0.11]. Both intervals include zero. V1 is not shown to beat either baseline.

**Lineup regret** (one slate, the 7-game run only): V1 46.5, Spec B V2 42.4, Marcel-lite 51.6, against an oracle of 191.5 points. One slate is not enough to rank the models.

**Attribution.**
- Team volume is a main error source. Team target totals miss by a mean of 6.4 per team-game (bias -0.8). Team carries miss by 4.7 (bias +0.3). Team target error is larger than the per-player target error.
- Jonathan Taylor's projection is 12.63 carries. His 10 earlier 2026 games average 17.7. His Week 11 actual was 11. The projection is below his own average, so it does not show over-allocation to other backs. One player and one week are not enough to judge it.

**Not done.**
- No ESPN comparison. ESPN projections are captured for 2026 Weeks 6 and 9 only. None is captured for Week 11.
- No combined cross-kickoff ranking. The adapter requires one shared cutoff, so rankings are per run only.
- Weekly ranking design, passing and receiving reconciliation, and preserving the history extract are still open.
- The history comes from the mutable dev database. Results are retrospective and unverified.

### Week 9 ESPN comparison, 2026-11-30

Run: 13 of 15 Week 9 games. JAX-BAL failed closed (no unambiguous BAL QB depth order). LV-SF failed closed (snapshot kickoff 16:05 ET, current schedule 16:25 ET). HOU-LAC ran alone after its group failed. The model was not patched. Output and failures: [week-09 folder](../../research/fantasy-projection-baseline-2026-11/week-09/manifest.json).

ESPN comparison: `espn-weekly` base-scenario projections, captured 2026-11-05 07:51 UTC. Every covered kickoff came after that capture, and the grader checks this. The capture came 16 hours to 4 days before our cutoffs, so ESPN had less injury information than our snapshots. That favors our model, and the comparison does not correct for it. ESPN covers 14 games. LA-WAS has no ESPN row and is excluded.

Common set: 186 player-games across 12 games. Error is projected minus actual, conditional on playing.

| Metric (n = 186) | Opportunity V1 | Spec B V2 | Marcel-lite | ESPN weekly |
|---|---|---|---|---|
| Fantasy points MAE / RMSE | 4.27 / 5.95 | 4.33 / 6.07 | 4.37 / 5.80 | 4.28 / 5.56 |
| Receiving yards bias | -3.3 | -4.0 | +0.3 | 0.0 |
| Rushing yards bias | -0.6 | -2.1 | +0.8 | +1.2 |

Paired fantasy MAE difference (V1 minus baseline), game-clustered 95% interval: against ESPN, -0.01 [-0.41, +0.31]. Against Spec B V2, -0.06 [-0.22, +0.11]. Against Marcel-lite, -0.10 [-0.49, +0.26]. All intervals include zero. On RMSE, V1 is worse than ESPN (5.95 vs 5.56). V1 is not shown to beat ESPN or the baselines on MAE, and ESPN is better on RMSE.

Lineup regret (one slate): V1 35.9, ESPN 36.6, Spec B V2 40.6, Marcel-lite 41.7 (oracle 173.4). One slate is not enough to rank the models.

Caveats. Only 186 of 292 played projected player-games are in the common set, because ESPN does not project 147 of ours and the baselines lack history for others. The ESPN availability treatment is not documented in LP data, so ESPN values are used as stored. Results are retrospective and unverified.

### Required sanity-check comparators — 2026-12-01

Retain Marcel-lite, raw Spec B V2, Forward Platt (`v2-platt`), and captured ESPN alongside Opportunity V1 in subsequent evaluation. Forward Platt is the existing V2 probability calibration layer, not a distinct point estimator: [serving code at ca33ca98](https://github.com/micahp/legendarypicks/blob/ca33ca98/backend/routers/players/nfl_projections.py#L95-L141). Its point projections and mean-based ranks are identical to raw V2 for identical inputs, so do not count it as a second independent point-model result. The point errors below are the stored retrospective grades, excluding turnovers; the Platt row is an identity implied by the serving implementation, not a separate execution.

| Model | Week 9 fantasy MAE | Week 9 fantasy RMSE | Week 11 fantasy MAE |
|---|---:|---:|---:|
| Opportunity V1 | 4.267 | 5.945 | 3.827 |
| ESPN | 4.279 | 5.563 | unavailable |
| Spec B V2 | 4.330 | 6.068 | 3.920 |
| Forward Platt (same V2 point estimates) | 4.330 | 6.068 | 3.920 |
| Marcel-lite | 4.365 | 5.802 | 4.010 |

For probability comparisons, reuse the existing `grade_nfl_prop_probabilities.py` and `nfl_prop_calibration.py` workflows. Compare raw V2, forward-only V2-Platt, no-vig market and constant 0.5 on the same supported, settled pregame quotes with matching availability semantics; fit on earlier graded weeks only and explicitly label raw fallback when no map exists. Include Marcel-lite point MAE; do not invent a Marcel probability from a point forecast (the existing grader's `--marcel` path emits point forecasts). Historical [October 17 calibration evidence](../../RESULTS-nfl-decisions-2026-10-17.md#3-forward-platt-is-its-own-model-v2-platt) reports Brier 0.2743 raw V2, 0.2486 calibrated V2, 0.2463 market, on 24,558 map-applied items in Weeks 3–5; this is a separate cohort, not a Week 9/11 result. Opportunity V1 and ESPN point outputs alone do not supply prop probabilities. Their Brier entries stay unavailable unless a valid distribution/probability source exists. No new probability model or parameter tuning is needed for the immediate weekly rankings/API delivery.

The prior grader audit remains open: verified participation rather than log presence, pregame decision pools rather than hindsight, explicit missing-stat coverage rather than implicit zeros, and coherent ESPN capture selection. Preserve existing results as exploratory, and publish corrected comparisons separately.

### Preliminary prop probability pilot — 2026-12-01

Added [read-only pilot](../../../backend/grade_nfl_point_prop_pilot.py) and [focused tests](../../../backend/test_grade_nfl_point_prop_pilot.py). Scope: Week 9 receiving yards only, shared centered empirical residual distribution estimated from earlier walk-forward Marcel-lite errors on settled quote player-games, one residual per player-game; Laplace smoothing. This is an intentionally simple common uncertainty adapter to compare point estimators, not a provider-native distribution. Earlier receiving-yards quotes also fit a separate forward-only Platt map for raw V2; this is explicitly distinct from the existing pooled all-market serving map. Minimum support: 30 residual player-games, 200 training quote items and 30 calibration player-games. Same strict timestamped two-sided sportsbook pairs, no integer lines, explicit over settlement agreeing with an observed receiving-yard value. Reject missing forecasts; choose a coherent ESPN run per game not later than Opportunity's cutoff; restrict Opportunity to availability=1. These choices limit coverage and do not establish equal information cutoffs or complete participation evidence. Report all common quote probabilities and coverage, not just Brier. No parameter changes or production writes.

From repository root on the managed slow host, using the canonical runtime:

```sh
(cd backend && lp-python -m unittest test_grade_nfl_point_prop_pilot)
lp-python backend/grade_nfl_point_prop_pilot.py \
  --db /root/legendarypicks/backend/data/picks.dev.db \
  --runs docs/research/fantasy-projection-baseline-2026-11/week-09/runs \
  --week 9 --out /tmp/point-prop-pilot-w9.json
```

Source commits: `0045a15b`, `3e90fb94`. The coordinator has no managed database or canonical Python interpreter; neither tests nor real-data pilot were executed. No new measured Brier values. A successful run still requires review of settlement, training coverage, cutoff and paired uncertainty before expansion. Do not change the point model or make this a gate on API delivery.

### Multi-market prop pilot, corrected, 2026-12-01

Grader: [`backend/grade_nfl_point_prop_pilot.py`](../../../backend/grade_nfl_point_prop_pilot.py), tests in [`test_grade_nfl_point_prop_pilot.py`](../../../backend/test_grade_nfl_point_prop_pilot.py). Source commit `afd55986`. Row-level results: [week 6](../../research/fantasy-projection-baseline-2026-11/pilot/corrected/point-prop-pilot-w6.json), [week 9](../../research/fantasy-projection-baseline-2026-11/pilot/corrected/point-prop-pilot-w9.json), [week 11](../../research/fantasy-projection-baseline-2026-11/pilot/corrected/point-prop-pilot-w11.json). The first week 9 receiving-yards output is kept unchanged as [original](../../research/fantasy-projection-baseline-2026-11/pilot/original/point-prop-pilot-w9.json) (commit `ce535e8d`). Week 11 failed closed in that version because ESPN has no Week 11 rows ([error text](../../research/fantasy-projection-baseline-2026-11/pilot/original/grade-w11-error.txt)).

**Status: retrospective, unverified. Models are frozen. No parameter was tuned.** The history comes from the mutable dev database.

**What changed from the original pilot.**
- Eight markets: receiving yards, receptions, targets, rushing yards, passing yards, pass attempts, pass completions, passing touchdowns. A market enters only where a projection exists. Raw V2 exists for the first seven. Rushing yards has no raw V2 distribution, so it has shared residual and market only.
- Participation comes from `off_snaps > 0` in the player-game log. A played player must carry the stat. A stat key alone no longer counts. On receiving yards this removed 3 training player-games (745 to 742). Matched quotes did not change (2,335 in week 9).
- Two Platt rows, reported separately: the existing pooled forward map (`v2-platt`, fitted on every earlier graded item) and a receiving-yards-only map.
- Equally weighted player-game Brier is reported beside quote-weighted Brier.
- ESPN is one coherent capture per game. Week 6 uses kickoff as cutoff because no Opportunity run exists for that week.
- Cohorts: "matched" means every probability family the market supports is present. ESPN cohorts also need a captured ESPN value.

**Checks.** Pooled V2 raw check: 37,899 week 9 items and 18,722 week 6 items compared, 0 mismatches. Unit tests: 11 of 11 pass on the canonical interpreter.

**Coverage.**

| Week | Quotes | Matched | Opportunity run | ESPN |
|---|---:|---:|---|---|
| 6 | 7,640 | 7,640 | absent (probability families only) | receiving and targets, 14 games |
| 9 | 7,423 | 5,952 | 13 of 15 games (JAX-BAL and LV-SF failed closed) | 14 games |
| 11 | 7,167 | 5,612 | 12 of 13 games (CIN-WAS has no snapshot) | absent |

Targets: zero matched quotes in every week. Targets props come only from PrizePicks and Underdog, which are pick'em sources. The grader uses sportsbooks only, so this is by design and not a data bug.

**Receiving yards, the main comparison.** Brier, quote-weighted, with the equal-weight player-game value in brackets. Paired difference against market (model minus market, negative favours the model). Interval is game-clustered 95%.

| Week | n quotes (player-games) | Market | Opportunity | Pooled V2-Platt | RB/WR/TE-only Platt | Raw V2 |
|---|---|---|---|---|---|---|
| 6 | 3,524 (139) | 0.2480 [0.2482] | not run | 0.2422 [0.2412], diff −0.0058 [−0.0094, −0.0024] | 0.2402 [0.2387], diff −0.0078 [−0.0152, −0.0002] | 0.2587 [0.2554], diff +0.0107 |
| 9 | 2,643 (119) | 0.2478 [0.2486] | 0.2333 [0.2326], diff −0.0145 [−0.0411, +0.0142] | 0.2357 [0.2336], diff −0.0121 [−0.0165, −0.0073] | 0.2319 [0.2290], diff −0.0159 [−0.0237, −0.0085] | 0.2459 [0.2498], diff −0.0019 |
| 11 | 2,613 (125) | 0.2484 [0.2493] | 0.2333 [0.2367], diff −0.0150 [−0.0342, +0.0042] | 0.2333 [0.2326], diff −0.0151 [−0.0199, −0.0100] | 0.2296 [0.2288], diff −0.0188 [−0.0265, −0.0110] | 0.2349 [0.2384], diff −0.0134 |

Week 11 row is for the market matched cohort. Week 6 has no Opportunity forecast. Week 9 receiving-yards ESPN cohort (2,335 quotes): ESPN 0.2400, Marcel 0.2632, market 0.2474, Opportunity 0.2338, pooled Platt 0.2370, receiving-only Platt 0.2344, raw V2 0.2453. Every cell matches the original file within 0.00016. The small gaps follow from the 3 training player-games removed by the participation rule.

**Other markets, quote-weighted Brier, market vs best supported family.**

| Market | Week | Market | Best model family | Note |
|---|---|---|---|---|
| Passing yards | 9 | 0.2423 | pooled V2-Platt 0.2561 | Opportunity 0.2734, raw V2 0.2833 |
| Passing yards | 11 | 0.2376 | pooled V2-Platt 0.2479 | Opportunity 0.2702 |
| Passing yards | 6 | 0.2438 | pooled V2-Platt 0.2393 | only week where Platt beats market |
| Passing touchdowns | 9 | 0.2104 | raw V2 0.2101 | 107 quotes; wide interval |
| Passing touchdowns | 11 | 0.2160 | pooled V2-Platt 0.2550 | raw V2 0.3043 |
| Receptions | 9 | 0.2516 | raw V2 0.2509 | no clear difference |
| Receptions | 11 | 0.2422 | pooled V2-Platt 0.2398 | |
| Rushing yards | 9 | 0.2446 | Opportunity 0.2202 | shared residual only; no V2 row |
| Rushing yards | 11 | 0.2431 | Opportunity 0.2539 | shared residual only |

Aggregate on matched quotes, all markets, quote-weighted: week 6 market 0.2464 (7,640 quotes); week 9 market 0.2458, Opportunity 0.2384 (5,952); week 11 market 0.2446, Opportunity 0.2468 (5,612). Opportunity is not shown to beat market in aggregate. Week 9 Opportunity vs market paired difference: −0.0073 [−0.0258, +0.0101]. Week 11: +0.0022 [−0.0178, +0.0233].

**Reading the results.**
- The one result that holds in all three weeks is the pooled forward Platt on receiving yards, and it is a calibration result, not a projection result. The Platt maps are fitted only on earlier weeks of the same season, so this is a forward comparison. It is still one season, three weeks, and quotes that share player-games.
- Opportunity V1 is directionally better than market on receiving yards in weeks 9 and 11, but neither interval excludes zero. The original claim in this card, that V1 is not shown to beat baselines, still holds for probabilities.
- Passing touchdowns and rushing yards show large mismatches. The rushing shared residual is wide (Marcel 0.31 in week 11). Treat those rows as diagnostic, not as calibrated probabilities.
- Equal player-game weighting moves most cells above by less than 0.005. The largest move is rushing Marcel in week 11 (0.313 quote-weighted, 0.285 player-game). That gap comes from a few heavy player-games, so rankings within that market should not be read.

**Not done or not supported.**
- No raw V2 distribution for rushing yards. Its Brier entries are shared-residual only.
- No ESPN probability for week 11 (none captured) or for passing or rushing markets (ESPN publishes only receiving and target stats in week 6).
- Week 6 has no Opportunity forecast, so no matched Opportunity cohort exists for it. Its rows are probability-family comparisons only.
- Week 9 and 11 Opportunity coverage is partial (two games missing in week 9, one missing in week 11). Matched cohorts are smaller than total quotes.
- The receiving-only Platt uses only receiving-yards items, so it is not a separate prop model. The pooled map is the serving definition.
- Results are retrospective and unverified. No prospective accuracy is claimed.


### Weekly publication lifecycle correction — 2026-12-01

The statistical model is unchanged. The frozen builder now selects **all unstarted games** from the independently reconciled regular-season schedule, excluding completed and elapsed kickoffs. The writer reconstructs the submitted slate from raw source captures, compares the full input, rejects future/stale sources and confirms the actual generation/commit time precedes every included kickoff. A previous file without its raw sources must be regenerated, not backdated. This verifies current input capture and identity, not historical source completeness. Reserve/out group overrides older injury designations. The saved Week 13 evidence above is historical, not a rerun of this correction.

The rankings API selects the upcoming schedule week even when no forecast exists, selects the latest valid original run per game (not per player), locks elapsed games at their pregame forecast and recomputes position/FLEX ranks over the composed slate. Per-game original run IDs, timestamps, hashes, missing games and stale flags are returned; the composed view is not a new forecast run. The player endpoint uses the same view. A game with no eligible run is explicitly missing, never reconstructed from later data. Staleness is 24 hours for unstarted games; locked games retain their original forecasts. No schema migration beyond the existing integration is required.

Timer handoff: capture fresh schedule, depth and ESPN roster sources into the existing capture directory, then run from the repo root with the canonical runtime (resolve season/week from the NFL schedule):

```sh
lp-python backend/build_nfl_opportunity_slate.py --db /path/to/picks.dev.db \\
  --sources /path/to/current-captures --season 2026 --week 13 --output /path/to/new-immutable-slate.json
lp-python backend/nfl_fantasy_projection_job.py --db /path/to/picks.dev.db \\
  --input /path/to/new-immutable-slate.json
```

Use a unique output path per refresh; do not overwrite frozen inputs or enable a timer until tests and real-data regeneration pass. The existing combined projection job also supports its capture-directory flags. No timer installation, deployment, or merge performed by this change. Regression fixtures cover schedule rollover, partial/stale coverage, midweek rank recomposition, post-kickoff rejection, and roster group precedence. Managed-runtime tests and full TypeScript build must be executed on the host before merge; raw captures and the complete historical extract remain unavailable to the coordinator.
