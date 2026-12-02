# 2026-11-30 — Runtime consolidation, slate grading, and repaired legal transitions

[Week index](../SLC-CONTEXT-2026-11-25-TO-2026-12-01.md)

![Development context for November 30](../diagrams/nov30-context.svg)

## Context and decisions

V1 Complete grading reports f35af486/ecbb3f3a/1cdd7f39 recorded the five- then ten-matchup results, 973 valid games, 27 blocked, and comparative player props. Participation provenance remained unresolved. The Python 3.12 runtime, one-load family runner, portable checks and per-game streak/snap-count input assertions were consolidated; avoid interpreting an environment migration as improved predictions. Snapshot membership carry-forward and Oracle cutoff work reduced dependence on live roster calls. Legal replay repairs cleared 10/10 targeted exact games and 27 archived plays, but TEN–JAX exact games scored 338–365 points for one team. Extended box-score recomputation and availability metadata were added. Independent opportunity-based fantasy projections were introduced on their own research branch, with Week 11 actual grading. CEG player-aware/frozen smoke evidence was partial.

## Key source commits

- [`ecbb3f3a`](https://github.com/micahp/legendarypicks/commit/ecbb3f3a)
- [`1cdd7f39`](https://github.com/micahp/legendarypicks/commit/1cdd7f39)
- [`f35af486`](https://github.com/micahp/legendarypicks/commit/f35af486)
- [`f4d629a1`](https://github.com/micahp/legendarypicks/commit/f4d629a1)
- [`f2ea3d07`](https://github.com/micahp/legendarypicks/commit/f2ea3d07)
- [`7b75a5af`](https://github.com/micahp/legendarypicks/commit/7b75a5af)
- [`574c039f`](https://github.com/micahp/legendarypicks/commit/574c039f)
- [`a7972a31`](https://github.com/micahp/legendarypicks/commit/a7972a31)
- [`ad09f52e`](https://github.com/micahp/legendarypicks/commit/ad09f52e)
- [`bba9c4ca`](https://github.com/micahp/legendarypicks/commit/bba9c4ca)
- [`6c07bf46`](https://github.com/micahp/legendarypicks/commit/6c07bf46)
- [`64987aac`](https://github.com/micahp/legendarypicks/commit/64987aac)
- [`65c91909`](https://github.com/micahp/legendarypicks/commit/65c91909)
- [`d92d89e4`](https://github.com/micahp/legendarypicks/commit/d92d89e4)
- [`359f0d34`](https://github.com/micahp/legendarypicks/commit/359f0d34)
- [`80e6218b`](https://github.com/micahp/legendarypicks/commit/80e6218b)

## Handoff / unresolved

Legal completion and box-score reconciliation do not certify score quality. Do not repin to exact or treat partial CEG stats as complete. Runtime and roster branches need independent input/provenance checks. Reference the execution-route report before repeating old experiments.

*Reconstructed December 1 from Central-time commit author dates, selected relevant branch histories and SLC model threads. This is a scoped research summary, not an exhaustive branch census or independent rerun of historical experiments. Reported thread results are identified as such; current acceptance overrides old recommendations.*
