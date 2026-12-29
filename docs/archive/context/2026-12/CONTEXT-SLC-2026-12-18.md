# 2026-12-18 — Week 14 model coverage and the V1.7 goal-line replay

[December index](README.md)

## What the runs established

The [100-seed report](../../../evaluation/week-14-engine-compare/SLC-FAMILY-100-SEEDS.md) covered 11 of 15 games. All 88 game/model jobs passed across eight models. Seven matchups used finalized replays and four used prospective snapshots. Blocked seeds were excluded from averages. Keep those denominators with any comparison. [adf8c4a3](https://github.com/micahp/legendarypicks/commit/adf8c4a3) and [3aef45ae](https://github.com/micahp/legendarypicks/commit/3aef45ae) added the grades and prop baselines.

The V1.7 goal-line repair completed five previously blocked seeds in a separate replay ([d44545c9](https://github.com/micahp/legendarypicks/commit/d44545c9)). The family report still used the original V1.7 pack. Denver–Jets, Tampa Bay–Baltimore, Pittsburgh–Jacksonville and New Orleans–Carolina remained outside this report.

## Forecast storage

The NHL forecast ledger moved outside Git and the writer began targeting the NHL model database directly ([dbcdd67f](https://github.com/micahp/legendarypicks/commit/dbcdd67f), [8042f3e7](https://github.com/micahp/legendarypicks/commit/8042f3e7)). Check that store when investigating forecast freshness.
