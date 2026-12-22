# 2026-12-15 — Database-free exports and unified full-game baseline

Reconstructed from December 2026 Central-time project conversations and repository guidance. This is a historical handoff, not new authorization, a source audit, or a rerun. Unless explicitly attributed to repository rules, measurements and implementation statuses are conversation/agent-reported. Do not infer integration or merge approval from a successful experiment.

## Portable execution architecture

Owner reaffirmed: database host exports immutable fitted model and matchup artifacts; fast simulation host runs entirely database-free. Rejected full database copying and source-first CLI still passing the full DB. Restore existing model-input boundary work before building another pipeline. v1.6 failed on shared 5.9 GB RAM/12 GB swap host; agent reported restored work existed unpushed and smoke used incorrect worktree/server. This is not proof v1.6 intrinsically cannot run. Measure peak memory and exact execution boundary on correct host.

Agent reported export recovery pushed to dev: compiler/serializer, offline runtime, kicker fix, memory optimizations, portable launcher, parity tests/CI/evidence. Scheduler still SQLite-dependent and full-family offline parity unresolved. Verify all family sources, registry, artifact versions, cutoff provenance, matchup inputs, scheduler and output grading end-to-end. Preserve exact inputs, hashes and model fit identity; do not claim database independence from one offline CLI or one model smoke. Reconcile all 18 previously missing commits and publish a per-commit disposition.

## Unified full-game progression

Owner accepted Part 1 baseline on dev [a7d50bc0](https://github.com/micahp/legendarypicks/commit/a7d50bc0): JAX 27–15 CHI, 160/160 unified scrimmage snaps; manifest/game-record hashes reported verified. Scope is the frozen baseline only, not broader play admission or production pin.

Part 2 widen one group/commit/test at a time; no split fallback and no tuning to desired outcomes. Group 2 [e1e0be7](https://github.com/micahp/legendarypicks/commit/e1e0be7) and [6547425a](https://github.com/micahp/legendarypicks/commit/6547425a) reported 461/461 unified snaps, 2/3 accepted games; seed 300002 failed scoring gate 71–10. Do not treat valid snap count as full-game realism or market superiority. RPO/play-action and pitch geometry defects were reported at that stage, subsequent fixes need independent verification; fronts, personnel, screens and combination blocking remain gates. No production repin.

Reported Gridiron approval audit found QB gate regression, throw power disconnected, momentum branch stranded and combination blocking absent from unified normal execution. See [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-15.md). Reported LP main lagged dev by about 3,930 commits; not independently counted in this reconstruction. Do not merge or deploy to repair that discrepancy without explicit release decision.

## Next checks

Reconcile branch/commit inventory before claiming recovery, smoke each family on exported artifacts without DB access, compare against pinned source-backed execution, prove full-family scheduling and grading, then run bounded matched full games with accounting and realism gates. Week 14 market benchmark remains the baseline. Keep consumer football game PRs independent of LP production dependencies. No runtime changes or simulations made for this documentation update.

## Related visual context

![Database host and database-free simulation host](../diagrams/chat-portable-runtime.svg)

*Reconstructed from the chat's diagram description; original inline SVG bytes were not available. Owner-directed target; scheduler and full-family offline parity were still open.*

[Unified/split execution (Gridiron companion)](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/diagrams/chat-executor-routing.svg)
