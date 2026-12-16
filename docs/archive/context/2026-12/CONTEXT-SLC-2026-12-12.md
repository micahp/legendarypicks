# 2026-12-12 — Native mobile POC and Props consolidation

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-12.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![Native mobile POC and Props consolidation](../diagrams/dec12-context.svg)

## Context and decisions

[PR #73](https://github.com/micahp/legendarypicks/pull/73) Expo internal preview initially web wrapper; [20624318](https://github.com/micahp/legendarypicks/commit/20624318) native tabs, [aa6a922d](https://github.com/micahp/legendarypicks/commit/aa6a922d) shell layout, [9824489f](https://github.com/micahp/legendarypicks/commit/9824489f) remote device startup instructions, [f0c61311](https://github.com/micahp/legendarypicks/commit/f0c61311) native Expo home directly against LP API. Owner wants native screens rather than webviews; featured athletes, upcoming matchups, league activity, live-event carousel, UFC picks/lineups/leaderboard, CFB challenge and team logos. B0 is proof of concept, not verified completed onboarding/retention or app-store release.

[PR #74](https://github.com/micahp/legendarypicks/pull/74) and [bbc3ec30](https://github.com/micahp/legendarypicks/commit/bbc3ec30) consolidate game slate into Props board, [f15b27ac](https://github.com/micahp/legendarypicks/commit/f15b27ac) navigation regression tests, [PR #75](https://github.com/micahp/legendarypicks/pull/75) auto-load props on scroll. [a71a09a2](https://github.com/micahp/legendarypicks/commit/a71a09a2) hides Brackets top-nav link; [d20c295f](https://github.com/micahp/legendarypicks/commit/d20c295f) production CFP bracket-store configuration commit. Release commits [b22680b3](https://github.com/micahp/legendarypicks/commit/b22680b3) v10.4.0 and [b00d92ab](https://github.com/micahp/legendarypicks/commit/b00d92ab) v10.4.1 are observed in history; deployment not reverified. [c0eae787](https://github.com/micahp/legendarypicks/commit/c0eae787) ESPN roster endpoint; [aa32fbee](https://github.com/micahp/legendarypicks/commit/aa32fbee) short first names and excluded rows.

Gridiron's three-mode architecture and playable vertical slice are separate product work; don't treat expanded-engine main admission as LP pin change. NFL Big Data Bowl 2027 separately reported frozen 2025 holdout falsified_or_null_transfer, none of four primary endpoints passed; preserve negative result, no post-hoc retuning. No new competition result independently verified here.
