# 2026-12-01 — Scoring regression quarantine, roster work and projection baseline

[Week index](../SLC-CONTEXT-2026-11-25-TO-2026-12-01.md)

## Context and decisions

The reported LV–CLE 300025 ordinary score (LV 0 CLE 11) contrasted with rejected main (LV 97 CLE 6); exact had already produced extreme TEN–JAX tails. LP's published V1 Complete ordinary pin stayed 2e8b5a5c. A score-quality gate now rejects extreme score/margin/total and team/opponent history outliers without mutating records. Launcher default restored to ordinary; exact only explicit research. Scoring and launcher tests passed; broader personnel-first CI failures remain. The Gridiron audit subsequently recorded ae6c8d40 LV 97 CLE 20, with 10 interceptions (six TD returns split equally), leaving 77 LV points unexplained. Oracle participation builder moved into backend; official roster transaction research and streak/CEG ablations advanced with incomplete support-aware/soft runs. Week 9 opportunity projections compared against ESPN; cutoff-adjusted receiving-yards Brier pilot separated paired intervals. Owner decided direct named quarterback intelligence attributes, no ratings-to-tier mapping. Candidate QB research is isolated in Gridiron.

## Scoring and acceptance

![LV–CLE score regression](../diagrams/dec01-score-regression.svg)

The ordinary pin stays active. A valid interception or pick-six is not a defect by itself. Investigate scoring frequency, possession count, clock, short fields and team differentiation; never suppress interceptions, clip points or train to the known final score. The historical QB-change audit accounts for 20 LV points via three interception TDs and tries, leaving 77 points from other scoring. Ten interceptions targeted WR3 flat vs Cover 1. [Full audit](https://github.com/micahp/gridiron-physics/blob/4326f9c/docs/research/FOOTBALL-INTERCEPTION-AUDIT-AE6C8D40-2026-12-01.md).

## What changed in passing

![Receiver-target interception counts](../diagrams/dec01-interception-targets.svg)

34 distinct archived failure calls plus 40 non-interception controls (74 per arm); historical result and event parity verified. In legacy sequential execution ae6 had 4 WR3, 8 TE and 1 RB interception; rejected main had 7 WR3, 6 TE and 2 RB. In LP's actual shared-snapshot mode ae6 had 1 WR3 flat and 5 TE seam interceptions; rejected main had 1 WR3 and 2 TE. These are failure-enriched samples, not population rates. A separate 192-call-per-arm panel: ordinary/contact chose WR3 on 0/16 authored Cover 1 slant-flat calls, ae6/full lead chose WR3 on 16/16. The latter changed readiness, priority and ranking together; a WR3-specific fix would miss the TE issue.

![Shared snapshot throw power and cognition ablation](../diagrams/dec01-shared-ablation.svg)

THP alone: 12 interceptions at THP 95 versus 6 for QB-change control. Anticipatory attributes alone: 34 catches, 3 interceptions, 1 defensive TD; combined: 31 catches, 3 interceptions, 0 defensive TDs. At 15 yards, THP 30 and 95 generated 0.824 s and 0.595 s stationary-target flight; the strong arm reached a 40-yard stationary target in 1.773 s. On witness `four_verticals:man:right:1:20004`, a TE catch became an RDT interception with THP; ball descending at 1.91 m at acquisition. Greater power needs trajectory choice, not guaranteed completion. Arm mapping and cognition tiers provisional; no return pursuit modification or repin. [Research evidence](https://github.com/micahp/gridiron-physics/blob/5a090b16260a6c6a7d71d3a06d958243863b174f/docs/research/FOOTBALL-THROW-POWER-WR3-REGRESSION-2026-12-01.md) · [Matched CI replay](https://github.com/micahp/gridiron-physics/actions/runs/46762646447) · [LP launch/boundary checks](https://github.com/micahp/legendarypicks/actions/runs/46762079295).

## Return pursuit remains separate

Ten observed returns averaged 27.4 yd. Six TD returns were 7–37 yd; five had seven to nine offensive players longitudinally goal-side at acquisition. WR3 nearest at acquisition, around 2–4.2 yd. Goal-side positioning is not proof of tackle opportunity. Measure turn/reaction time, blocking, angle, velocity, contact opportunities, misses and successful tackle events.

## Tracking and the 80/20 direction

![Velocity and acceleration baselines](../diagrams/dec01-tracking-baselines.svg)

Reuse 2022 development cohort (9,388 complete all-22 plays / 206,536 tracks; weeks 1–5 only) and 2023 validation cohort (5,580 pass plays / 18,262 target tracks at 0.5 s; 10,951 at 1 s; 106 games). [Coverage](https://github.com/micahp/gridiron-physics/blob/main/docs/research/PART-B-TRACKING-COVERAGE-2026-10-28.md) · [Metrics](https://github.com/micahp/gridiron-physics/blob/main/data/playbooks/research-2026-10-28-partb-movement/movement_metrics.json). Constant acceleration reduced endpoint error 0.882 to 0.332 m at 0.5 s and 2.393 to 1.394 m at 1 s. Nearest-coverage separation error improved 0.475 to 0.268 m at 0.5 s (5,150 pairs), but only 1.206 to 1.134 m at 1 s (2,874 pairs). These are movement prediction baselines, not ball flight or game outcomes.

![Proposed simple trajectory policy](../diagrams/dec01-trajectory-policy.svg)

Use the existing physics solver with a few reachable flight-time/arc candidates. Compare CV, CA and a small Kalman-style filter on frozen development/validation partitions; estimate conditional horizontal distance and duration from older public ball tracking with release/arrival events. [2026 Big Data Bowl](https://www.kaggle.com/competitions/nfl-big-data-bowl-2026-prediction) supports receiver/coverage closure, not measured ball height or release angle. [Earlier tracking](https://github.com/nfl-football-ops/Big-Data-Bowl) supplies ball coordinates/events. Use coherent 3D physics for height and catchability. Choose plausible bullet/touch/lob windows based on uncertainty, route geometry and arm capacity; seed variation among viable options. 80/20 is a complexity principle, not a quota. Keep cognition/physical execution separate. Unchanged full-game assertions. Review dataset rights for commercial use and preserve holdouts.

## Independent public-data rebuild (not exact replay)

[Research branch](https://github.com/micahp/legendarypicks/tree/research/lv-cle-public-reconstruction-2026-12-01) uses the published [November 28 archive](https://github.com/nflverse/nflverse-data-archives/releases/tag/archive-2026-11-28). Original November 27 host input bytes unavailable from repositories. [First CI](https://github.com/micahp/legendarypicks/actions/runs/46770575309): 17 assets matched publisher hashes, both teams passed roster preflight (Mendoza/Watson), reference DB rebuilt, 2022–25 field fit 140,185 scrimmage rows. Stopped at numeric height parsing before any game; [correction](https://github.com/micahp/legendarypicks/commit/bfab4833a93973e1990ed69048094ad83aad43e6). November 28 public reconstruction is a new retrospective run, not original input parity. Participation .75 decay/1.5 leave power are explicit research choices. No new full-game score certified at this checkpoint.

### Public reconstruction follow-up

[Second attempt](https://github.com/micahp/legendarypicks/actions/runs/46771352389) resolved numeric height conversion and generated the roster, ratings, snap counts, participation and reference database. All were preserved in [artifact 15553635692](https://github.com/micahp/legendarypicks/actions/runs/46771352389/artifacts/15553635692). The run stopped because the original playbook manifest digest was unavailable in the ordinary checkout. Research-only commit [0e6e1e5c](https://github.com/micahp/legendarypicks/commit/0e6e1e5c53d3230dc540a88545b2e433d2db7ccf) preserves the original digest for reference, separately pins the two prior-season profile hashes recorded in the committed Gridiron rev7 manifest, and requires each profile's bytes to match before launch. It reuses the verified reconstructed artifact, not synthetic or postgame inputs. [Replay run](https://github.com/micahp/legendarypicks/actions/runs/46772338344). No new score verified when this note was written; ordinary production pin and all score-quality gates unchanged.

## Key source commits

- [`5874fd4c`](https://github.com/micahp/legendarypicks/commit/5874fd4c)
- [`50e17127`](https://github.com/micahp/legendarypicks/commit/50e17127)
- [`47f682f4`](https://github.com/micahp/legendarypicks/commit/47f682f4)
- [`a453fc71`](https://github.com/micahp/legendarypicks/commit/a453fc71)
- [`b2f1b5ca`](https://github.com/micahp/legendarypicks/commit/b2f1b5ca)
- [`2fade484`](https://github.com/micahp/legendarypicks/commit/2fade484)
- [`1b8633c6`](https://github.com/micahp/legendarypicks/commit/1b8633c6)
- [`5d444de3`](https://github.com/micahp/legendarypicks/commit/5d444de3)
- [`ca33ca98`](https://github.com/micahp/legendarypicks/commit/ca33ca98)
- [`891bc27c`](https://github.com/micahp/legendarypicks/commit/891bc27c)

## Handoff / unresolved

Keep ordinary pin and quarantine exact/rejected main. Reproduce full games with identical inputs; isolate the remaining 77 points and separately measure turnover returns. Publish app projections through API only after appropriate validation; do not treat the QB attribute research as an approved engine.

*Reconstructed December 1 from Central-time commit author dates, selected relevant branch histories and SLC model threads. This is a scoped research summary, not an exhaustive branch census or independent rerun of historical experiments. Reported thread results are identified as such; current acceptance overrides old recommendations.*
