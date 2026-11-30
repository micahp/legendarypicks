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

[Source at 439d3700](https://github.com/micahp/legendarypicks/blob/439d37008c1d1cbd426efd9414ff49947d656346/backend/nfl_fantasy_projection_baseline.py) · [Focused tests](https://github.com/micahp/legendarypicks/blob/d2f63336dcec0a87a3db4ff6ce6d24955e9b75fa/backend/test_nfl_fantasy_projection_baseline.py). Version `opportunity-fantasy-v1`; no learned new constants from the evaluation slate. Reuses Spec B's existing recency and shrinkage constants; turnover prior strengths 320 attempts and 160 combined opportunities are provisional choices, not fitted. Questionable availability 0.682 is the existing 2024–25 estimate; independent designation scenarios, no in-game exit modeling. Healthy availability is not guaranteed participation. QB takes attempts if highest available depth rank in a scenario. RB/WR/TE and starter QB shares use historical usage, explicit residual (existing OTHER for carries/targets); no sportsbook or fantasy provider values used. Per-team allocations conserve each opportunity budget. Scoring: pass TD 4, rush/rec TD 6, pass yards /25, rush/rec yards /10, INT/lost fumble -2, receptions 0/0.5/1. No return or two-point points; non-QB passes omitted. Fumble denominator is combined attempts/carries/targets, a proxy, not true touches. Zero support for a turnover rate is unknown, not a fabricated zero. Rankings deterministic within supplied slate; ties by ID; tier width = league size; FLEX = RB/WR/TE pool, not lineup-specific eligibility.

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
