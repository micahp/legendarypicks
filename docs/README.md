# Legendary Picks research and modeling handbook

Start here. This is the maintained navigation layer for current definitions, model identities and evidence, **not** a new research log. Navigation updated 2026-12-01; research pins below are snapshots, not deployments.

**Documentation framework:** [Diátaxis (Diataxis) and the Legendary Picks documentation philosophy](DOCUMENTATION-PHILOSOPHY.md). Read before creating or reorganizing documentation.

| I want to know | Go here |
|---|---|
| Python runtime, dependencies and migration | [Runtime policy](PYTHON-RUNTIME.md) |
| How to query LP data and select a snapshot game | [API agent guide](API-AGENT-GUIDE.md) |
| How NFL roster reconstruction works | [Roster resolution and carry-forward research](SLC-NFL-ROSTER-RESOLUTION-V2.md) |
| How the models and engines fit together | [Architecture](architecture/README.md) |
| What an acronym means | [Glossary](architecture/GLOSSARY.md) |
| What CEG is | [Conditional Event Generation](architecture/CEG.md) |
| What SLC is | [SLC](architecture/SLC.md) |
| What V1 Complete is and how it runs | [V1 Complete model card and engine handoff](model-cards/nfl/slc-v1-complete.md#engine-handoff) |
| How simulated injuries should work | [Injury-system design and Madden/NFL evidence](research/NFL-INJURY-SIMULATION.md), [implementation gates](specifications/NFL-INJURY-SIMULATION.md) |
| How physics and player decisions work | [Gridiron](architecture/GRIDIRON.md), [Liquid AI](architecture/LIQUID-AI.md) |
| What models exist, exact identities and status | [Model registry](model-cards/README.md) |
| NFL versions and variants | [NFL card](model-cards/nfl.md), [SLC model registry](model-cards/nfl/README.md) |
| How performance is measured | [Evaluation](evaluation/README.md), [Model comparison](evaluation/MODEL-COMPARISON.md), [Benchmark ladder](evaluation/BENCHMARKS.md), [Methodology](evaluation/METHODOLOGY.md) |
| Independent ESPN-style baseline (implementation and tests) | [Opportunity fantasy V1](https://github.com/micahp/legendarypicks/blob/research/fantasy-projection-baseline-2026-11-30/docs/model-cards/nfl/opportunity-fantasy-v1.md) |
| How ESPN, PFF and other fantasy providers project players | [Projection methodology and visual diagnostic ladder](PROJECTIONS-METHODOLOGY.md) |
| Current football progress and agent assignments | [Gridiron roadmap and capability map](https://github.com/micahp/gridiron-physics/blob/research/football-headless-regression-2026-11-29/ROADMAP.md), [LP simulation learnings](SIMULATION-LEARNINGS.md), [V1 Complete design and benchmark](https://github.com/micahp/legendarypicks/blob/v1-complete/docs/research/V1-COMPLETE-DESIGN.md) |
| How Gridiron and the LP reducer integrate | [Gridiron architecture](architecture/GRIDIRON.md), [authoritative reducer contract](https://github.com/micahp/legendarypicks/blob/v1-complete/docs/rules/AUTHORITATIVE-FOOTBALL-REDUCER-2026-11-28.md) |
| Active specs and contracts | [Specifications](specifications/README.md) |
| What has been investigated and why | [Research index](research/README.md), [Decisions](decisions/README.md) |
| Server storage, worktree cleanups and backups | [Storage](storage/README.md) |
| Old handoffs and superseded indexes | [Archive](archive/README.md) |
| Former root task briefs, plans and results | [Former root documents](archive/root-history/README.md) |

Product and engineering: [root README](../README.md), [data spine](DATA-SPINE.md), [developer standards](DEV-STANDARDS.md), [agent rules](../AGENTS.md). Existing evidence, manifests, source contracts and dated reports remain available at their original paths or pinned historical commits. No code or production state is changed by this handbook.

## Documentation ownership

Architecture defines stable terms and boundaries. Model cards define versioned models, execution, inputs, status and evaluation. Specifications define intended behavior and acceptance tests. Evaluation records comparable cohorts and limits. Research/decisions preserve evidence and rationale, not competing definitions. Archives are historical context only. When evidence changes, update the existing canonical page, add a pinned source, and record any change of identity. Never relabel frozen results. See [AGENTS.md](../AGENTS.md).
