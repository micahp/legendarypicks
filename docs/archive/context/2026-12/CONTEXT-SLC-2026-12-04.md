# 2026-12-04 — TNF participation and injury-source corrections

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-04.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![TNF participation and injury-source corrections](../diagrams/dec04-context.svg)

## Context and decisions

[92bc26b2](https://github.com/micahp/legendarypicks/commit/92bc26b2) uses official weekly injury reports; [dce2d0a6](https://github.com/micahp/legendarypicks/commit/dce2d0a6) records Trey Smith omission; [3bf37fe6](https://github.com/micahp/legendarypicks/commit/3bf37fe6) quarantines game-unbound inactive news outside next matchup window; [cdceb8c9](https://github.com/micahp/legendarypicks/commit/cdceb8c9) exposes unscoped inactive evidence as unknown, not healthy. [cd520fa2](https://github.com/micahp/legendarypicks/commit/cd520fa2) saved projection grading with explicit participation coverage; [cae99b43](https://github.com/micahp/legendarypicks/commit/cae99b43) regression coverage.

Opportunity V1, Marcel-lite and Forward Platt TNF grades and frozen snapshot recorded in [TNF evidence](../../../research/tnf-2026-12-03/REPORT.md). Keep originally generated forecasts separate from corrected-input diagnostic reruns; do not use postgame participation as a pregame input or silently replace official grades. No new model winner or production repin inferred. Carry Week 13 legal-placement/turnover blockers from previous day; source changes alone do not close them.
