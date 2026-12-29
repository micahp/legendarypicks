# Evaluation and benchmarks

[Handbook](../README.md) · [Model comparison](MODEL-COMPARISON.md) · [Benchmark ladder](BENCHMARKS.md) · [Methodology](METHODOLOGY.md)

Current football evaluation maintains independent winner, player-prop and video-game-completeness reports. [Provider methodology and subsystem error attribution](../PROJECTIONS-METHODOLOGY.md#weekly-nfl-projection-methodology--2026-11-30) distinguishes predictable opportunity, uncertain execution and accounting from gameplay quality. Madden '95/64 is the V1 gameplay reference; NFL data guides prediction without requiring exact gameplay replication.

Three separate diagnostic questions within those reports: (1) does the code generate legal, reproducible games, (2) do distributions resemble real NFL football, (3) do probabilities forecast held-out outcomes better? A passing fixture or a visually plausible game cannot answer (3).

Method: define cohort, publication cutoff, source hashes, exact variant/profile/seed roots, target, comparator, uncertainty and stop condition before testing. Preserve blocked seeds; report requested/valid coverage. Hold out chronologically; never select on evaluated outcomes and relabel as prospective. Paired variants use same inputs and stable RNG stream roots; seed numbers alone are insufficient. Brier and log loss for probabilities, MAE for points/margin/totals, distribution calibration and CRPS where applicable. Distinguish prop-line and game-level denominators, market de-vig method and quote timestamp. Report Monte Carlo error and uncertainty, cost and predictive benefit. Do not add complexity for its own sake. See [NFL model card](../model-cards/nfl.md) and [CEG measurement lessons](https://github.com/micahp/legendarypicks/blob/8d86d430/docs/research/slc-ceg-2026-11-24/FINDINGS-FOR-V2-AND-V1-COMPLETE.md).

For NFL models, use the [cross-model diagnosis and standard pace-versus-efficiency metrics](MODEL-COMPARISON.md#standard-pace-versus-efficiency-evaluation). Report legality, pace, per-play efficiency and predictive accuracy independently; plausible final scoring alone is insufficient.

Week 14 (2026) V1 Complete across 8 Gridiron engine revisions, 15 games, 10 seeds each: [engine comparison](week-14-engine-compare/ENGINE-COMPARISON.md) (prediction, production, behavior), [versus the statistical models](week-14-engine-compare/VS-STATISTICAL-MODELS.md), [pace and efficiency stats](week-14-engine-compare/PACE-STATS.md), [versus the SLC family](week-14-engine-compare/VS-SLC-FAMILY.md) and the [SLC family 100-seed graded report](week-14-engine-compare/SLC-FAMILY-100-SEEDS.md) (partial, updated as the run advances).

Prop history for the Pro pilot: [prop history audit, 2026-12-25](prop-history-audit/2026-12-25/REPORT.md), produced by `backend/audit_prop_history.py` (read-only; rules in its docstring). It reports usable over eligible recorded pregame lines by league, provider and market, lines last seen after the start, freshness, settled values against published logs, and both views (recorded line and today's line) over the same games.

NFL prop market coverage: [every NFL market, 2026-12-28](nfl-prop-coverage/2026-12-28/REPORT.md), produced by `backend/audit_nfl_prop_markets.py` (read-only; `--check` runs in the daily NFL job).

Open NFL props on production: [every prop with no result, by cause and ID, 2026-12-29](open-nfl-props/2026-12-29/REPORT.md), with CSV files of the player, game and prop IDs. Read-only; nothing was regraded.
