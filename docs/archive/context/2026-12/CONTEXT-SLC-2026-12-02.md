# 2026-12-02 — Official roster identity and cutoff integrity

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-02.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![Official roster identity and cutoff integrity](../diagrams/dec02-context.svg)

## Context and decisions

[debdccee](https://github.com/micahp/legendarypicks/commit/debdccee) merges official-current roster pathway, verified identity bindings and Week 13 fixes. The builder must match provider IDs to GSIS with team/name evidence, not silently infer identities from positions or near names. [61bb7a1b](https://github.com/micahp/legendarypicks/commit/61bb7a1b) accepts owner-confirmed overrides and unique nflverse-register matches; [c83d8aa9](https://github.com/micahp/legendarypicks/commit/c83d8aa9) records confirmed Josh Jones, Brandon Johnson, Tre Watson and Fred Davis II bindings. Nickname/initial/surname variants require reviewed evidence; scope ESPN IDs against register. [fbff4cdf](https://github.com/micahp/legendarypicks/commit/fbff4cdf) treats missing current passing-yards prop as warning, not a block. [236e4a65](https://github.com/micahp/legendarypicks/commit/236e4a65) fails loudly on unreadable Underdog line text.

Week 13 cutoff integrity and roster completeness remain separate from engine legality and prediction. Preserve actual pregame cutoff, inactive evidence and unresolved identities. Do not equate builder integration with a complete simulation slate.
