# 2026-11-26 — Model identity, CEG participation and Thanksgiving regressions

[Week index](../SLC-CONTEXT-2026-11-25-TO-2026-12-01.md)

![Development context for November 26](../diagrams/nov26-context.svg)

## Context and decisions

Canonical model cards and the modeling handbook clarified that V1.6 is an alternative, V2 adds participation/substitution and CEG generates football events, whereas V1 Complete uses autonomous physics. Week 12 snapshots and portable execution work progressed. CEG's player-aware branch connected eligible participation and opportunity attribution, then checked feasibility and stable lineup order. Thanksgiving replay work addressed fumble statistics, free-kick scoring, valid-game versus snapshot verification, resolved eligible rosters, blocked kicks and live engine pins. Thread evidence showed excessively sparse V2 conditioning support and extreme V1 Complete passing defects; these were not forecast-ready.

## Key source commits

- [`05e97b05`](https://github.com/micahp/legendarypicks/commit/05e97b05)
- [`e37e6730`](https://github.com/micahp/legendarypicks/commit/e37e6730)
- [`a75ed781`](https://github.com/micahp/legendarypicks/commit/a75ed781)
- [`0be95184`](https://github.com/micahp/legendarypicks/commit/0be95184)
- [`eb76e2f9`](https://github.com/micahp/legendarypicks/commit/eb76e2f9)
- [`43ceaa63`](https://github.com/micahp/legendarypicks/commit/43ceaa63)
- [`2379b720`](https://github.com/micahp/legendarypicks/commit/2379b720)
- [`263a30c0`](https://github.com/micahp/legendarypicks/commit/263a30c0)
- [`6b7acb85`](https://github.com/micahp/legendarypicks/commit/6b7acb85)
- [`559c2d39`](https://github.com/micahp/legendarypicks/commit/559c2d39)
- [`bb409b01`](https://github.com/micahp/legendarypicks/commit/bb409b01)
- [`db5685c2`](https://github.com/micahp/legendarypicks/commit/db5685c2)
- [`69ea6454`](https://github.com/micahp/legendarypicks/commit/69ea6454)
- [`79b30c0d`](https://github.com/micahp/legendarypicks/commit/79b30c0d)

## Handoff / unresolved

Preserve frozen controls. Player attribution does not imply players control every outcome. V1 Complete requires verified live possession, legal clocks, and full-game replay; separate structural gates from statistical realism.

*Reconstructed December 1 from Central-time commit author dates, selected relevant branch histories and SLC model threads. This is a scoped research summary, not an exhaustive branch census or independent rerun of historical experiments. Reported thread results are identified as such; current acceptance overrides old recommendations.*
