# 2026-12-09 — Family consolidation and athlete-centered mobile discovery

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-09.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![Family consolidation and athlete-centered mobile discovery](../diagrams/dec09-context.svg)

## Context and decisions

[351d3e41](https://github.com/micahp/legendarypicks/commit/351d3e41) separates V1/V2/frozen family folders and setup files; [222f10e5](https://github.com/micahp/legendarypicks/commit/222f10e5) V2 reconciled pin 2aa1eb97; [d5225ff5](https://github.com/micahp/legendarypicks/commit/d5225ff5) participation field and lineup tests, [7ba9202e](https://github.com/micahp/legendarypicks/commit/7ba9202e) pre-event module. Snapshot timer [d8bab005](https://github.com/micahp/legendarypicks/commit/d8bab005) 90–105 min window; [337d34c0](https://github.com/micahp/legendarypicks/commit/337f34c0) no ESPN inputs (historical changes need current source verification).

Separate reported v1-complete head 183fb87f: consolidate lifecycle/rules from V1 Complete, participation/history from V2, data/ops from dev; blocked kicks/possession, feasible personnel, fractional placement and ratings fixes. Default Gridiron 2e8b5a5c, exact-placement 2fdf146c. CI/full-game and shared dev consolidation open; no permanent model branches. Later Dec 13 loss of family files is recorded separately, not presumed known on this date.

[c9a8b2f0](https://github.com/micahp/legendarypicks/commit/c9a8b2f0) mobile discovery/onboarding Houston retention pilot: athletes over organizations, home state/city/college alumni, hometown heroes and coaches; follows and daily return feed. [Mobile onboarding specification](../../../specifications/MOBILE-ONBOARDING.md). Fantasy participation and research remain distinct product surfaces. [PR #72](https://github.com/micahp/legendarypicks/pull/72) shared CFP postseason analytics/bracket and verified official field. Do not claim a retention result from specification or mockups.

## Related visual context

![Existing fantasy projection pipeline](../../../architecture/diagrams/fantasy-projection-pipeline.svg)

*Existing repository illustration; reused rather than duplicated.*
