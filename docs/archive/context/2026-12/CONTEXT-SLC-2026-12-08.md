# 2026-12-08 — One codebase and source/input separation

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-08.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![One codebase and source/input separation](../diagrams/dec08-context.svg)

## Context and decisions

Owner explicitly requires all model versions in one canonical codebase with separate model implementations and shared infrastructure, not permanent model branches. [PR #71](https://github.com/micahp/legendarypicks/pull/71) and [c593f0ff](https://github.com/micahp/legendarypicks/commit/c593f0ff) integrate opt-in V1 Complete source. [1d97234e](https://github.com/micahp/legendarypicks/commit/1d97234e) separates installed SLC source, matchup preparation and direct execution; [7d8fcd06](https://github.com/micahp/legendarypicks/commit/7d8fcd06) routes scheduled candidate via prepared inputs/source execution rather than export. These are historical intermediate mechanisms, not final proof of offline execution.

[fc725220](https://github.com/micahp/legendarypicks/commit/fc725220) frozen V2 runtime folder, [bb7b60d2](https://github.com/micahp/legendarypicks/commit/bb7b60d2) reconciled V2 from 7bbe522a, [4502bdce](https://github.com/micahp/legendarypicks/commit/4502bdce) settings in code, [eaac6db1](https://github.com/micahp/legendarypicks/commit/eaac6db1) snapshot PK role. Preserve reversions [3793c9fc](https://github.com/micahp/legendarypicks/commit/3793c9fc) season cutoff and [d808d3cb](https://github.com/micahp/legendarypicks/commit/d808d3cb) score/E2 fixture copy; do not resurrect rejected assumptions. [b8fc6c3c](https://github.com/micahp/legendarypicks/commit/b8fc6c3c) model card records reconciled pin and soft export. Full model identity, offline execution and family scheduling require independent tests.

## Related visual context

![One codebase, distinct model families](../diagrams/chat-shared-model-architecture.svg)

*Reconstructed from the chat's diagram description; original inline SVG bytes were not available. Target architecture discussed December 8 local time; not verified complete.*

![Existing model-family diagram](../../../architecture/diagrams/model-family.svg)

*Existing repository illustration; reused rather than duplicated.*
