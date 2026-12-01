# Opportunity fantasy V1 — ESPN-style baseline

**Status: implemented research candidate, not runtime-verified or deployed.** This is LP's independent interpretation of opportunity-first projection methodology, not ESPN's proprietary algorithm. It is not an SLC version or a replacement for the frozen Spec B V2 baseline. [Method reference](../../PROJECTIONS-METHODOLOGY.md) · [Prior Spec B results](../../RESULTS-player-projection-v2-2026-10-12.md).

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

Alternatively `--snapshot` accepts an explicit JSON manifest with season, week, offset-aware as_of, games containing game_id, away, home, offset-aware kickoff, and rosters keyed by team with player_id, position (QB/RB/WR/TE), availability (available/questionable/doubtful/out), and QB depth_rank. All games must share one cutoff for the LP adapter. Uses existing snapshot hash validation, resolves GSIS to LP player IDs, verifies schedule/kickoff; unresolved identity or ambiguous QB order fails closed. Explicit manifest not certified as-of. Result includes hash of input and selected history, unallocated opportunity and ranking coverage. Output uses exclusive creation. No live DB rows, API routes, timers or publication changed.

## Acceptance and remaining research

Focused SQLite test fixtures cover team budget reconciliation, all stat lines/ranks, availability redistribution, backup quarterback, no target-week actual dependence, cutoff/kickoff and missing scoring fields. Tests committed but **not run** in the coordinator environment. First run those and a small sealed real-data slate before full benchmark. Verify snapshot adapter with actual artifacts, historical completeness, prior-week logs, exact position history, capture timestamps and coverage; early season without earlier volume support fails explicitly. No season-opener prior yet. Do not claim prospective accuracy from current mutable DB. Current output is always retrospective/unverified. A roster player with little history can receive position prior share; assess backup role inflation. Goal-line roles, recent with/without role changes and opponent-specific efficiency remain challengers, not tuned defaults. Point forecasts only; no calibrated joint distributions, prop Brier, tier probabilities or lineup optimizer claimed.

Compare on matched as-of player-week cohorts with frozen ESPN, existing Spec B V2 and Marcel-lite. Point MAE/RMSE, bias, positional rank correlation and pairwise accuracy, top-k and lineup regret with identical scoring and eligibility. Do not select a candidate on the held-out cohort; freeze before evaluation, report missing players and unavailable actuals, retain earlier failed experiments. Later model distributions if evidence justifies; use a joint slate model for finish-tier probabilities rather than pretending marginal samples are independent. No runtime deployment or SLC changes authorized.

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
