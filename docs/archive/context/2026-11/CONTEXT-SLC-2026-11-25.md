# 2026-11-25 — Conditioning support and live-game integration

[Week index](../SLC-CONTEXT-2026-11-25-TO-2026-12-01.md)

![Development context for November 25](../diagrams/nov25-context.svg)

## Context and decisions

The SLC statistical family continued to distinguish V1.5 current-season weighting, the V1.6 alternative, and V2 conditional/opportunity modeling. Portable V2 profiles and filter-order identity were added. Pre-transition support/concentration measurements were introduced instead of treating a tiny historical cell as reliable. The autonomous V1 Complete route connected typed live special-team and penalty outcomes to LP's lifecycle and corrected clock, fumble and return geometry.

## Key source commits

- [`ef6c4194`](https://github.com/micahp/legendarypicks/commit/ef6c4194)
- [`7eec8057`](https://github.com/micahp/legendarypicks/commit/7eec8057)
- [`016cce99`](https://github.com/micahp/legendarypicks/commit/016cce99)
- [`e0d3f603`](https://github.com/micahp/legendarypicks/commit/e0d3f603)
- [`ddb76472`](https://github.com/micahp/legendarypicks/commit/ddb76472)
- [`25e65d92`](https://github.com/micahp/legendarypicks/commit/25e65d92)
- [`38473734`](https://github.com/micahp/legendarypicks/commit/38473734)
- [`caa27698`](https://github.com/micahp/legendarypicks/commit/caa27698)
- [`673981dc`](https://github.com/micahp/legendarypicks/commit/673981dc)
- [`eccd0c52`](https://github.com/micahp/legendarypicks/commit/eccd0c52)

## Handoff / unresolved

Do not interpret portable completion as predictive validity. Clock and possession changes need full-game reconciliation; repeated interception draws and the historical 27-second runoff were concerns in the SLC threads. Keep input identity and historical baselines.

*Reconstructed December 1 from Central-time commit author dates, selected relevant branch histories and SLC model threads. This is a scoped research summary, not an exhaustive branch census or independent rerun of historical experiments. Reported thread results are identified as such; current acceptance overrides old recommendations.*
