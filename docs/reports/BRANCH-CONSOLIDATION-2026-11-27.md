# Branch consolidation sweep — 2026-11-27

## Canonical upstream decision — 2026-12-05

Owner direction: **LP dev is the sole canonical shared upstream.** V2 is a model-development lane, not a competing canonical branch. Consolidate accepted shared mechanisms, tooling, tests, documentation and evidence into dev; reconcile active model branches from dev after preserving their model-specific contracts. Historical frozen source commits, package hashes, configurations and results are immutable. A moving model branch is not a package identity. Do not bulk-merge divergent historical application trees, reset remote refs, or silently enable experimental layers. Use the existing destination lanes and this register, not a new parallel tracking branch. Model-specific behavior belongs in named, tested configurations; one integrated runtime is the target, not a claim that all historical engines are already compatible.

Ancestry inventory at dev `4ccf16af` (ahead/behind are commit counts, not unique feature counts; GitHub compare file lists capped at 300):

| Model lane | Inspected head | Ahead of dev | Behind dev |
|---|---|---:|---:|
| slc-v1 | 674e1b1d | 941 | 1387 |
| slc-v1.5 | da8488c2 | 977 | 1387 |
| slc-v1.6 | 42cc6e60 | 1055 | 1387 |
| feature/slc-v1.7-penalty-model-2026-11-12 | 575d97f1 | 1222 | 1387 |
| slc-v2 | bb449a71 | 1922 | 1387 |
| v1-complete | 47f682f4 | 1163 | 1387 |

**Closed upstream integrations:** corrected TNF report/manifests (PR #69, merge `fa3f4196`); V1.7 release-scope gate (PR #68, merge `51c374fa`). Five gate unit tests passed independently on byte-identical source/test blobs (`49861fbf`, `c98d4260`) in a local CPython 3.13.5 check; this is not a locked-runtime full-engine test. Prior portable CI passed on the gate source and GitHub reported PR clean before merge. Do not reopen these as separate feature deliveries; model branch adoption remains distinct.

**Remaining consolidation order:**

1. Existing run evaluator branch `feat/slc-run-evaluation-2026-12-05` at `73ccc6d0`: reconcile its duplicate scope predicate with the upstream gate; validate the real archived TNF chunks (500 corrected accepted seeds) and failure accounting; ensure supported runtime closeout and preserve immutable inputs. Fixture CI alone does not establish archive compatibility. Merge accepted extractor/runner changes into dev after acceptance; no new simulation required.
2. V2 conditioning branch `41a759e3`: two unique commits and 38 behind moving V2 at `bb449a71`. Port the optional conditioning modes to one runtime, preserve explicit legacy control, test each mode and its default. Reconcile with current personnel-first and HE contracts before adoption. No default flavor promotion from the single TNF matchup.
3. V1.7 penalty inheritance branch `71840ae8`: ten unique commits and 691 behind moving V2. Reuse the current shared penalty core rather than merge obsolete application code. Research-only fit and explicit enabled-runtime legality/cutoff/clock/stat checks remain open. Penalties are required for future formally released models; do not relabel penalty-off runs as penalty-on. Preserve frozen legacy controls.
4. Model branch reconciliation: compare source trees and common files, port accepted model-specific mechanisms to dev where applicable, then bring dev into each active model lane in an isolated checkout. Resolve conflicts by preserving named profile semantics and current shared contracts. Verify exact pre/post default and fixed-seed parity where semantics should not change, plus bounded smoke for intentional changes. Do not change registry/package pins until separately accepted. Retire redundant experiment branches from the active queue only after ancestry/evidence and worktree references are checked.

**Previously decided defaults:** HE on for the moving V2 participation candidate (owner-directed `259a0595`, reconciled `6d2db7e1`); HS explicit control; V1.5 team offense/defense outcome adjustments retained (118-game removal ablation failed advancement). Preserve V1.6 conditional pass labels, exact-distance yardage and coverage-outcomes-off semantics. Distinguish an engineering default from predictive superiority. No unapproved repin, deploy, host run, force-push or branch deletion. Independent calibration follows configuration consolidation, not vice versa.


### December 6 export consolidation checkpoint

Reconciled the two conditioning commits with the current V2 HE and legality tree in existing branch `research/slc-conditioning-2026-11-25` at `a0427d65`. Dev now registers four explicit V2 export identities (three streak-off HE-on candidates and the TNF frozen-source control); the historical package registry identities are preserved. Candidate packages must bind to the exact build-game snapshot because season and participation weighting are matchup-specific. Actual source/portable one-seed smokes, host package export, broader legacy model reconciliation, penalty integration and evaluator archive acceptance remain open. Do not run full batches until required preflight and smoke pass. No model refit, release or production repin authorized by this checkpoint.

### December 6 model-source reconciliation

The moving V1 (`f62b3612`), V1.5 (`f4f12df3`), V1.7 (`a496d5ff`) and V2 (`7bbe522a`) branches now share the stricter V1.6 (`42cc6e60`) overtime reference validation, including complete try buckets, finite probability ranges and nonempty observed drive support. V1/V1.5 keep their verified snapshot gate rather than inheriting the frozen control's provenance weakening. V2 also incorporates the reconciled optional conditioning methods and retains the HE default. The dev registry defines separate `-reconciled` package identities and an eight-model current campaign; historical package names and pins remain unchanged. V1.7 penalty-enabled execution remains research-only. The portable compiler and runtime now use a distinct verified mechanical research scope; the maintained batch launcher requires explicit `--include-research-penalties` and rejects it as a forecast. The current exporter can materialize each exact source pin from a single local Git repository (`--source-repo`), registers successful packages individually, and returns nonzero for incomplete campaigns. Real-data export and runtime acceptance remain unverified. Full runtime suites, real exports, parity, shared reducer/engine consolidation, penalty calibration/inheritance, and archive evaluator integration are still open. No production repin or batch launch is claimed.

### December 6 V1 Complete source selection

The Week 13 main-engine candidate `e20bfb04` is 7 ahead/25 behind the canonical `47f682f4`; do not bulk-merge stale code or silently repin to `a535995`. Canonical `v1-complete` `bd13a9ac` fixes the stale ordinary CI matrix pin, retains `2e8b5a5c`, HE on and the score-quality gate. The new dev autonomous registry/CLI pins both source repositories and delegates to the maintained strict launcher. Real inputs and actual game acceptance remain unverified; this is not a DB-free pack or completion of Q2/Q4. Archived 2/11 completed 100-seed matchup batches and 13/14 strict one-seed smokes remain distinct from the provisional PK result. Snapshot remediation remains separate.

## CURRENT delivery queue — 2026-11-30 (supersedes older operational queues below)

This is the single cross-repository consolidation and acceptance register for the recent football threads. Historical sections below remain evidence, not new assignments. Do not create a separate tracking branch, ask the owner to coordinate test handoffs, or hold independent verified fixes behind unrelated research. Agents working on these items must update this register on LP dev with exact source/destination pins, tested commands/results, and the next action; a passing component test is not a completed runtime gate. Prefer integrating into the existing destination in an isolated worktree once its own acceptance gate passes. Preserve local dirty worktrees, immutable model artifacts, archived results, and owner-controlled production/fast-host approval gates. No new large batch or new model family is required to close a branch-integration item.

Inventory basis: LP dev `f7cfe9e4fd11d5e33b2483505795869d69cd0665`; Gridiron dev `459d8b14ecd244861d8c1c123ec6cc7f7bafcc2f`. Ancestry checked against live remote refs on 2026-11-30; exact source links below. This register covers the recent named football delivery work, not all historical repository branches. A reported host result is identified as such; no new runtime tests were executed in the inventory.

### Active integration and acceptance work

| ID | Destination / owner lane | Source and exact pin | State and next independent acceptance gate |
|---|---|---|---|
| Q1 | LP `dev` — shared roster and snapshot | [cutoff elevations](https://github.com/micahp/legendarypicks/commit/df860bc04faf5d716087d6182663c805c18b0d36) (`feat/roster-cutoff-elevations-2026-12-01`); [carry-forward](https://github.com/micahp/legendarypicks/commit/72c3d5fbea0192594afa5f54095c215ffbcbb2bf) (`feat/carry-forward-roster-2026-11-30`) | **Two overlapping candidates, one integration task.** Cutoff branch 9 ahead/0 behind; carry-forward 6 ahead/23 behind dev, and has overlapping roster event, preflight, current builder and test files. Reconcile both semantically in the existing cutoff branch/isolated checkout, preserving transaction provenance and historical hashes. Run affected roster/snapshot tests under locked CPython 3.12.13, verify direct and current-builder cutoff/frozen roster parity with real inputs and family preflight, then merge into dev. No green CI status established for the cutoff head. Do not keep two independent delivery queues. |
| Q2 | LP `v1-complete` — legality and rushing checkpoint | [current destination](https://github.com/micahp/legendarypicks/commit/18dfe5fa56a768a9a15aca5ccc371fb80062262c); [admitted contact-only engine](https://github.com/micahp/gridiron-physics/commit/80f0f54551ff4ad3bd57c27bcdf0af038b868049) | **Already integrated into model branch; not waiting for passing.** Reported 10/10 targeted full games and 27/27 archived calls accepted at legality checkpoint; grossly implausible TEN–JAX output remains gameplay issue, not a transition blocker. Contact-only engine explicitly admitted by current bridge. Run bounded named actual-call/full-game smoke on exact admitted engine with identical frozen ratings/inputs; preserve `1cb375c6` and `0fb22006` controls. Do not repin packages or rerun entire slate to close this item. |
| Q3 | Gridiron `research/football-headless-regression-2026-11-29` — gameplay research; later targeted adoption | [current consolidated head](https://github.com/micahp/gridiron-physics/commit/2e4a8acafbfb32886dfd4d9f03ba83f57de7360e) | **One moving research branch**, 132 ahead of Gridiron dev; contains older autonomous, state lab and state reducer refs. Corrected QB role tests and paired coverage decision reported passing; latest extended role/rating grader not independently executed here. Complete independent role-based tests, audit outcomes without demanding catches, resolve historical ball-spot red gate (previous 79/124), and verify actual LP calls and headless/playable execution parity. Preserve contact-only checkpoint; promote only independently validated mechanisms, not entire moving branch or passing experiments blindly. |
| Q4 | LP `v1-complete` and shared statistics consumers — box-score completeness | [V1 Complete destination](https://github.com/micahp/legendarypicks/commit/18dfe5fa56a768a9a15aca5ccc371fb80062262c), contains `tests/test_slc_extended_boxscore.py`; [isolated contact instrumentation](https://github.com/micahp/gridiron-physics/commit/fdf8a6128767703fe1619568e93d4435dcc80fea) (`research/v1-complete-contact-stats-2026-11-30`) | **Instrumentation candidate not pinned.** Contact branch has one unique commit relative to the headless branch, based on older frozen engine; port/verify only instrumentation against selected engine, not wholesale historical branch merge. Run seven focused extended box-score tests, validate one actual full-game event-to-team/player reconciliation and availability flags, then port the shared schema/validator into other model families where supported. Required: team sacks, individual defense, special teams participation/blocks, completed air yards, YAC, yards after contact and statistical availability; intended air yards excluded. No fabricated unsupported stats. |
| Q5 | LP `research/slc-ceg-2026-11-24` — player-aware CEG | [moving head](https://github.com/micahp/legendarypicks/commit/f4d629a12700502184a272e8ddd862bc773498cc), [smoked source](https://github.com/micahp/legendarypicks/commit/df6d8e6ffd984d833472f44bec33426f93ff0917) | **Partial player-aware single-game smoke, not full integration.** Preserve frozen `8d86d430`. Upgrade CEG to common box-score schema (not the inverse); players represented on every play, correct accepted-play participation, batch and single-matchup export parity, reconcile through strict shared validator. Full shared-schema candidate mentioned in prior handoff not verified on remote; locate existing code/patch before creating anything. Require real artifact preflight and bounded smoke; do not merge the entire divergent CEG architecture into V2/dev. Distinguish scoped completion from NFL full-game validity. |
| Q6 | LP `slc-v2` — rules regression | [current destination](https://github.com/micahp/legendarypicks/commit/bb449a7195d98c1158fb363dbe352de010d2d2a3) | **Already on model branch**, clock-expiring regulation kick followed by OT kickoff validator fix. Verify exact original ATL–MIN seed 300051 and focused legality tests before resuming stopped arm. Do not create another branch or silently replace rejected seed. |
| Q7 | LP `dev` — runtime/memory and family runner | `feat/one-load-per-model-2026-11-30` and `feat/family-runner-one-load-2026-11-30` both ancestry-contained in dev; canonical runtime policy in [PYTHON-RUNTIME.md](../PYTHON-RUNTIME.md) | **Merged, host acceptance separate.** Verify canonical environment, existing shared-pool/one-load runner against real selected packs and one bounded smoke per active family. Keep historical ABI pins. Previous focused tests reported passed; real host parity, memory savings and snapshot QB eligibility remain unproven. No merge task for the old feature refs. |
| Q8 | LP `v1-complete` / reporting index — historical evaluation evidence | [report-only branch](https://github.com/micahp/legendarypicks/commit/1cdd7f398c74213a2e402ffc176a34cdf4b188a4) (`research/slc-v1-complete-2026-11-23`) | **Evidence preservation only.** Five unique commits / six paths relative to v1-complete: five report files plus V1-COMPLETE-DESIGN.md. Preserve exact report blobs and reconcile design prose into canonical docs; no code merge, no recomputation. 973/1000 valid historical attempts and uncertain participation provenance; keep original results exploratory and do not imply 10 targeted current replays cover all archived seeds. |

### Already contained — remove from the active merge/test-handoff queue

Live compare confirmed zero unique commits against each destination. Keep remote refs only as required for active worktrees, external references or frozen evidence; do not delete on the basis of names alone.

| Repository | Source ref | Destination | Unique commits |
|---|---|---|---:|
| LP | `feat/family-runner-one-load-2026-11-30` | dev | 0 |
| LP | `feat/one-load-per-model-2026-11-30` | dev | 0 |
| LP | `feat/v1-complete-canonical-runtime-2026-11-30` | v1-complete | 0 |
| LP | `fix/v1-complete-state-regressions-2026-11-30` | v1-complete | 0 |
| LP | `research/v1-kick-rules-2026-11-28` | v1-complete | 0 |
| Gridiron | `research/liquid-ai-play-audit-2026-11-28` | dev | 0 |
| Gridiron | `research/liquid-ai-state-lab-2026-11-28` | research/football-headless-regression-2026-11-29 | 0 |
| Gridiron | `research/football-state-reducer-2026-11-28` | research/football-headless-regression-2026-11-29 | 0 |
| Gridiron | `feat/v1-complete-autonomous-execution-2026-11-24` | research/football-headless-regression-2026-11-29 | 0 |

Two previously integrated LP shared-pool/shared-workers refs returned 404; historical merged evidence below is preserved, but current remote deletion cannot be independently distinguished from access failure. No owner action is needed to track those refs.

### Scope and verification update — November 30

Scope is strictly Legendary Picks and Gridiron Physics, covering their current football simulation integration work. College Sports RPG, Retro Sports Arcade and other repositories are excluded. The Gridiron queue is Q3/Q4 and the exact game-facing integration in Q2; do not track independent older refs already contained in their destination.

Q1 update: [carry-forward CI 46519054096](https://github.com/micahp/legendarypicks/actions/runs/46519054096) passed on 72c3d5fb, including offline shared-input integration. [Cutoff CI 46562476731](https://github.com/micahp/legendarypicks/actions/runs/46562476731) passed on 08e9fdc2, not the later df860bc0 head. Directly inspected carry-forward builder lines 130–183: baseline is hash-pinned same/prior-week NFLverse membership, transaction replay refuses unresolved events, and reconstructed mode explicitly sets verified=false and class=roster_reconstruction_research because feed coverage is not established. Keep this fail-closed gate when consolidating. It is not a verified replacement for current-week roster membership. No new runtime tests performed.

**Q1 follow-up — week 13 KC–LA:** carry-forward streak fix is already pushed at [6c07bf46](https://github.com/micahp/legendarypicks/commit/6c07bf4630e8c045c42c9d6f3bb595323f766a08). Independently compared the implementation and regression-test blob SHAs; both are byte-identical to the cutoff review branch at df860bc0. No additional streak fix or cherry-pick is needed. Carry-forward is now 7 unique commits / 32 behind relative to review. Latest carry-forward CI not yet observed; previous 72c3d5fb passed. Agent reports KC–LA build at `/root/runs/week-13/reconstructed-20261201T024400Z` with both team roster checks passing, but family runner correctly rejects unverified snapshot. Host output not independently inspected. Agent reports newest transaction November 28 and last ingest November 29 10:10 UTC.

**Single next action (existing host agent, no further intermediate approval):** reconcile carry-forward into `feat/roster-cutoff-elevations-2026-12-01` on an isolated checkout with current dev as base. Preserve all three explicit source modes and current default, both transaction and news elevation mechanisms with deduplication and source/time/game scope, shared resolver and evidence pins; never overwrite either roster_event_sources implementation wholesale. Retain schedule/depth acquisition provenance and actual-time cutoff verification. Verify coverage from the last frozen roster acquisition to requested snapshot cutoff using authoritative transaction source and independently reconciled roster membership; ingestion recency or a passing role check alone is not completeness. Preserve research-only classification when evidence is missing, do not backdate captures, and do not weaken the family runner's verified-input gate. Run focused and combined branch CI, rebuild KC–LA from real pinned week-12 inputs using canonical runtime, validate frozen snapshot and shared roster preflight, then merge tested infrastructure to dev even if reconstructed mode remains explicitly research-only. Only start simulation with verified input and existing authorized launch gates; do not make forecast readiness a prerequisite to merging correctly fail-closed infrastructure. No new branch/PR, no owner coordination step; update this row with exact destination commit and outstanding coverage evidence. No host testing or code merge performed by the register update.

Issue [#60](https://github.com/micahp/legendarypicks/issues/60) serves as the single entry point to this register; historical issue checklist is retained there but superseded by the current queue. No duplicate tracking issues or branches.

### Completion rules

Prioritize Q1 (actual outstanding shared infrastructure merge) and Q2/Q4/Q5 (bounded model-facing work); Q3 passing research is independent. Q6/Q7 are verification tasks on existing destinations, not merge branches. Q8 is documentation/evidence only. A newly discovered blocker updates its row rather than creating a separate owner handoff. Close a row with exact destination commit, test outcomes and any deliberately remaining research scope. Ancestry proves inclusion, not functional correctness. Do not claim test execution, merge, deployment, or repin that did not happen. No new tests, merges, remote ref deletions or production changes were performed by this inventory.

---


Status: partial audit and integration queue. Scope: Legendary Picks remote refs, Nov 20–27 focus. Inventory enumerated 315 branch names; names do not establish creation or last-activity dates. Compared selected recent and relevant older branches against dev and model destinations. Not a comprehensive patch-ID audit; local-only worktrees, open agent sessions, active host jobs, full runtime tests, and other repositories not inspected.

## Landed without PRs
- Retention proposal: dev fast-forward `1ff146e0` from `e463a90c`; no cleanup authorization.
- Diátaxis: merge `86aaa7df` from `docs/diataxis-philosophy-2026-11-27`; retained new retention rule and canonical navigation.
- Historical GB–LAR grade bundle: merge `dbcc08b8`; exact source blobs retained, no regrading or model promotion. Report documents partial coverage and normalized-name fallback.

## Priority runtime integration queue
| Destination | Source | State / required action |
|---|---|---|
| v1-complete | feat/slc-v1-complete-implementation-2026-11-24 | Source `7f6283334bd3763c3b3e43cd0125931f33f172f5`, target `eb0564890c6abe7fb964341a3ae6842db7da84e3`: 3 ahead, 0 behind. Candidate Gridiron `2e17dadb297a001eae30f80905ff366dd73613ca`; verify actual paired repository execution, recover 26 calls and replay 35 failed games, then 300-game cohort. No full-game success claim. |
| slc-v1.6 | fix/slc-v1.6-rules-2026-11-23 | Source `cf8fd47b9ce648b1b0ad370f652ba7083432e94b`, target `8d2284b8d0325ac7c1890a7d90b74b66b0c08924`: 3 ahead / 1 behind. Preserve default box-score export and opt-in geometry filter; ensure compiler/portable runtime wiring and replay original stopped seeds; do not silently change frozen V1.6. |
| slc-v2 | feat/slc-v2-he-entry-2026-11-26 | 4 ahead / 30 behind. Integrate or explicitly decline shared participation candidate after rebase and matched controls; no forced PBV1 coupling. |
| CEG research | feat/slc-ceg-player-integration-2026-11-26 | 48 ahead / 44 behind relative to slc-v2; distinct architecture, do not wholesale merge into V2. Preserve shared mechanisms with validated contract. |
| dev / packaging | feat/week12-pregame-snapshots-2026-11-26 | 5 source commits; Oracle, cutoff conversion, roster preflight, identity, portable batch, tests. Review and integrate exact fixes after end-to-end snapshot/pack validation. |
| dev / packaging | fix/roster-preflight-2026-11-22 | 15 source commits; 21 files incl. evidence, runner and rule-pack changes. Reconcile overlapping changes with Week 12 branch. |
| dev / packaging | feat/slc-portable-model-packs-2026-11-18; feat/slc-v1-executable-package-2026-11-18 | 48 and 33 source commits respectively in initial comparison. Resolve PR #51 export/parity blocker; reconcile runtime before merge. |
| research | research/slc-week12-blackfriday-runs-2026-11-27 | 6 source commits / 41 changed paths, research evidence; preserve exact frozen outputs and archive hashes, coordinate active append work before merging. |
| research | research/week11-1k-batch-2026-11-22 | Source `63d4e30cdc04bdcefcb705cb861fe4f4a18a4029`, 3 commits / 13 paths, invalid forecast due stale rosters. Attempt to preserve all source blobs blocked by GitHub 422 invalid blob for one OOM manifest. No ref updated. Preserve branch until resolved. |

Additional review: docs/context-2026-11-22 (2 commits, historical context + Madden philosophy); docs/retro-pace-efficiency-charts-2026-11-27 (1 commit); docs/modeling-handbook-2026-11-26 (3 commits, compare truncated at 300 files); docs/slc-architecture-diagrams-2026-11-26 (3 commits; some paths match dev, some differ; do not assume equivalent); chore/track-package-lock (1 commit); docs/madden-pace-efficiency-charts-2026-11-27 and research/madden-mechanism-audit-2026-11-26 (no common ancestor with dev; extract only relevant artifacts). PBV1 legacy integration has 1 unique research commit vs slc-v2; preserve. Keep frozen experiment pins and results.

## Ancestry-confirmed deletion candidates
Recheck current ref tips, open PRs, active worktrees and downstream branch-name references before deleting. No branch deletion performed; connector does not expose a delete-ref action.

Contained in dev at `dbcc08b8`:
- docs/diataxis-philosophy-2026-11-27
- docs/simulation-artifact-retention-2026-11-27
- research/week12-gbla-grades-2026-11-26
- docs/lp-api-first-snapshot-2026-11-26
- fix/current-snapshot-guard-2026-11-22
- research/nfl-finalized-roster-recovery-extracted-2026-11-21
- research/oracle-walkforward-tooling-extracted-2026-11-21
- fix/nfl-boxscore-layout-2026-11-21
- feat/slc-family-runner
- test/oracle-forward-platt-parity-2026-11-21
- feat/snapshot-roster-text-2026-11-22

Contained in v1-complete at comparison:
- feat/v1-complete-combined-2026-11-26
- feat/v1-complete-persistent-lineups-2026-11-26
- feat/v1-complete-persistent-lineups-control-2026-11-26
- feat/v1-complete-player-state-2026-11-26
- feat/v1-complete-runtime-repair-2026-11-26
- feat/v1-complete-shared-policy-2026-11-26

Contained in slc-v2 at comparison:
- fix/slc-v2-kicker-code-normalization-2026-11-21
- feat/slc-v2-pbp-release-2026-11-17
- slc-v2-reconciled-2026-11-17

## Completion gate
A complete sweep requires all remote tips with committer timestamps (including undated names), ancestry and patch-equivalence checks against intended destination, current open PRs and local-only commits/worktree ownership. For code integrations, independently review execution path and run target suites; preserve frozen configs and artifact identity. Delete only proven-contained, inactive refs; never delete unique work simply because a newer branch exists. No production, fast-host, model runtime or release changes made during this sweep.


## Follow-up — 2026-11-27, 14:27 CT

- Week 11 invalid-forecast evidence is now merged at `9d58f1a7daea4fbec3886114f4b7dc3d5b9a985a`; the previous blob error was resolved by refetching full source files. All 13 paths preserved as source blobs, with no runtime paths touched.
- November 22 historical context and Madden philosophy merged at `d5793d8f4a6706d271c33b43309293cde550166b` as original dated files, not current architecture authority. Some historical links and status statements are stale.
- Both source branches now have zero unique commits vs dev: `research/week11-1k-batch-2026-11-22` (tip `63d4e30cdc04bdcefcb705cb861fe4f4a18a4029`) and `docs/context-2026-11-22` (tip `965d3b0f6c86ac446f03f8d97ca13ef45a4f513e`). Add to the deletion candidate list (22 total).
- Rechecked original 20: all still ancestry-contained. Four open PRs returned (#29, #33, #35, #46); none has a candidate as head or base. Owner authorized deletion of listed candidates. No remote ref deleted: connector has no delete-ref operation and direct git ls-remote failed DNS resolution. Active worktrees on other hosts and branch-name dependencies still require verification before deletion. Use exact-tip leases and recheck ancestry; do not remove worktrees or local-only commits.
- Runtime integration queue remains pending; no model branch was advanced or model test rerun during this follow-up.

## Runtime integration follow-up

- `v1-complete` fast-forwarded from `eb056489` to `7f628333`; exact Gridiron candidate pin `2e17dadb297a001eae30f80905ff366dd73613ca`. No full-game acceptance claimed. Source branch `feat/slc-v1-complete-implementation-2026-11-24` is ancestry-contained.
- `slc-v1.6` merged at `14e26d0b509b6cd9254d523bdeb0c6e0b6582648` from `8d2284b8` and `cf8fd47b`. Rejected source regression removing verified snapshot gate; retained strict boolean provenance in record and validator, kept boxscore exports default-on and geometry default-off. Added replay/ledger/snapshot identity for the opt-in geometry flag and stricter OT preflight (nonempty pool, all margin buckets and valid probabilities). Three source-extracted Python checks passed; full tests, original stopped seeds, and portable-runtime integration not executed. Frozen model pins unchanged. Source branch `fix/slc-v1.6-rules-2026-11-23` is ancestry-contained (some source behavior intentionally rejected).
- Deletion candidate count now 24, conditional on inactive worktrees, branch-name dependencies and fresh ancestry checks. No branches deleted. No PRs or production changes. Oracle and packaging queue remains outstanding.

## Oracle / roster / portable batch consolidation

- `f80e28b78c0b9f4149e19558f9d88aa49127684d` merges Week 12 snapshot branch tip `44d98f9a24fb1a8aa88b7008a6565beeaa03bb47` onto dev. All 11 changed paths had either identical dev and merge-base blobs or were new. Independent source review covered Oracle, current builder, T−90 conversion/reuse, market identity, roster eligibility, runner and portable output schema. Additional guards recheck frozen QB evidence, compare roster-resolution hashes, reject future depth charts, unknown player/team rows and repeated games, preserve exclusive manifest creation, handle malformed output and record actual acquisition times. ESPN status supplements only players without existing report entries on the same team.
- `a4f021007e3c29887b53141b239ec940a7946cdc` preserves 18 exact historical evidence blobs from `fix/roster-preflight-2026-11-22` tip `4b9709eadbae7f7a55ce6516780207f3bc0fe081`. The earlier exclusion enforcement, trick-pass primary-QB check and smoke tests were already in the newer runtime. Kept the explicit `--models` requirement rather than restoring the older five-model implicit default; PBV1-off and other arms must be named explicitly. No regrading.
- Both source branches are now ancestry-contained in dev; deletion candidates increase to 26. No deletion executed; active worktrees and branch-name references remain unverified.
- Regression tests added to the source; actual repository test execution, live DB/Oracle acquisition, package replay and host smoke/full batches were not performed. Older snapshots without frozen QB evidence now fail the consolidated batch preflight; preserve historical artifacts and rebuild from valid cutoff evidence only. The current-data builder remains a build-time snapshot tool, not an exact T−90 prospective capture tool. The historical converter still needs independent evidence of weekly roster availability at cutoff before any prospective eligibility claim. No frozen package or production changes.
- Next: reconcile the two portable-package branches and PR #51 evidence, then V2 shared participation and CEG integration.

## Batch acceptance follow-up

- Dev `666f81cc3097c91b65efee67843b07acbf5eaf21`: maintained portable runtime rejects unverified snapshots before seeds and aborts strict execution on first invalid seed; preserves separate original and runtime-resealed snapshot identity and attempted count. Research mode explicit; frozen packages unchanged.
- Dev `77cdb86cbd9a56ca5171d3f703bf05f4e06f5fae`: source family runner now preflights the sealed roster, materializes exact runtime source, requires all smoke results before full runs, validates seed census/identity and limits legacy chunks to 25 seeds. Shared bounded scheduler stops subsequent waves after failure; already-started jobs can finish. Portable runner omits unsupported default workers flag and requires the runtime to expose validity contract. Four exact-blob scheduler unit tests passed locally; synthetic Git checkout verified. Full repository suites and runtime integration not executed.
- `v1-complete` at `f766b5550f6174636ff1fc1d135a3cd86237e07b` (same Grid `2e17dadb`) adds model-specific runtime input readiness and strict sequential batch launcher. The first requested seed is counted as smoke; failure aborts subsequent seeds and preserves diagnostics. Four mocked launcher tests passed using source-extracted code and matching test blob. Live engine/host assets, actual full-game smoke and original Thanksgiving failure cohort not executed. External host launchers remain unaudited; use the maintained CLI. No claims of model acceptance, no frozen pins or production changes.
- Generic snapshot builders label runtime readiness as not evaluated, not model ready. New binding rule in AGENTS and maintained [API guide](../API-AGENT-GUIDE.md#mandatory-model-readiness-and-batch-launch). Regression test added but not executed in the full repository.
- Branch deletion candidates remain 26; no remote deletions. Portable compiler branch reconciliation, V2 participation and CEG queue remain outstanding.

## Portable packaging reconciliation

- PR #51 was merged at `a75ed781a708d4a91eae9467fb10210dc3ed6d3d`. Compared both source branch tips `5c770bec174a7368abfe2a562ba6700df64d05ab` and `feaf6ad499beed6af8e38bd402fd3ceeb6c97beb` against dev. All 26 historical research blobs are already identical. Compiler, codec/loader, registry, CLI, parity tools and tests from the newer branch were already present. The older branch's sole commit not in the newer history defaults player box-score exports on; that behavior is already in dev's CLI and runtime. Six changed runtime/test paths were reviewed; retained the newer cutoff/roster, seed census, smoke and abort protections rather than restoring old versions.
- Source reconciliation uses both exact tips as merge parents; keep existing dev code except focused build and parity acceptance hardening. Build smoke now requires the actual planned valid seed, rejects seed-list/resume escapes and key registry variant conflicts. Parity rejects empty cohorts and matching failed games by default; explicit diagnostic-only mode can compare failed records. Use `--expected-seeds 100 --seed-start 300001` to require the planned cohort, not merely equality of supplied files. Parity output is immutable. These are development acceptance safeguards, not new package releases.
- **Pinned source availability blocker:** GitHub commit lookup returned 422 no commit found for frozen V1.5 `2eab8a89efffad23c00a1d451ac80e856579ac5a` and V1.7 `1ca59e0d038b594b87c0dd5b4c78b0711b022043`. V1, V1.6 and shared V2/PBV1 source commits resolve. Recover exact missing objects from existing host/source archives and establish durable refs; do not substitute moving branch tips or rebuild with different code under the same model identity. Existing trusted packages remain unchanged. No source host verification or model parity run performed.
- Two additional ancestry deletion candidates after merge (28 total), subject to existing worktree/ref dependency checks and missing-pin recovery. No deletion, release, production or fast-host run. Next: V2 participation/HE integration; CEG independently.
- Four comparator regression tests passed in an isolated local Python process; the two test/runtime file hashes exactly matched GitHub blobs `9263e882d78d1ba18da11fb97bd99e2f23c04d3e` and `1d4ac86c851a84a9eb19b73fa70228afcabf562c`. Compiler policy/smoke tests were added but not executed; no real pack rebuild, codec/runtime suite or full parity cohort executed.

## Recovered source pins and cleanup recheck

- Owner reported recovery of both missing commits from existing local feature branches without force-pushing. Independently verified exact remote refs and commit resolution: `feat/overtime-required-v15-2026-11-18` → `2eab8a89efffad23c00a1d451ac80e856579ac5a`; `feat/overtime-required-v17-2026-11-18` → `1ca59e0d038b594b87c0dd5b4c78b0711b022043`. Both retained; source availability blocker resolved. No rebuild or parity claim.
- Rechecked all 28 deletion candidates against the current remote destination heads (17 dev, 7 v1-complete, 1 slc-v1.6, 3 slc-v2); all zero ahead with unchanged candidate tips. Four open PRs (#46, #35, #33, #29), none uses a candidate as head or base. User authorized deletion; connector lacks remote-ref deletion and direct Git DNS fails here, so zero refs deleted. A guarded host cleanup script was supplied separately. Other hosts' active worktrees and branch-name dependencies remain unverified; do not delete restored frozen source refs.

## V2, CEG and Thanksgiving evidence consolidation

- Moving `slc-v2` advanced from `fa8c2ff9` to `6d2db7e1ec0cbebbeba08ce1049f1f64b08a2bad` with source HE branch tip `fec4cf53a209646aa03ec6cf9b81398a9900ffd3` as merge parent. HE already existed; preserve newer target PBV1 coupling without claiming it works. Port deterministic feasible lineup repair, reject true shortages, require HE snap counts, preserve CLI aliases and setting in reproduction/pairing/ledger. Explicit HS required for field-only controls. Frozen pack unchanged. Tests from source preserved, not run.
- Independent `research/slc-ceg-2026-11-24` advanced from `8d86d430` to `df6d8e6ffd984d833472f44bec33426f93ff0917` containing player candidate `263a30c003b92b0d6ae9b99a900d34e516c95b86`. Shared eligible roster helper and frozen resolution guards, accepted E1 play commit callback (no penalty-replaced lineup stint), trusted artifact digest/preflight, fail-closed single-matchup runs. No full NFL validity or prospective claim; frozen Phase 9 baseline retained by SHA. Legacy multi-matchup path not changed. Source review traced generator/provider/penalty/E1/stats; tests not run by owner request, host engine verification deferred to team.
- Preserve exactly 40 Thanksgiving retrospective evidence blobs from `e8b479f62f41bbd97bb32b53f08c0946288f48c5` under the original folder. No regrading or host deletion; original report contains no Black Friday DEN–PIT results at this pin. Its CEG "valid full game" wording is historical scoped completion, not independent NFL rule certification. Raw archives not independently checked.
- Retro chart branch `08388db6829352012b9453177a4d67d9d8f825a9`: all four affected file blobs already identical on dev; reconcile ancestry without content changes. Both research/chart tips retained in dev history. Four new ancestry deletion candidates (32 total before any host cleanup); no remote deletions by this session.

## Handbook and architecture diagram ancestry reconciliation

- Modeling handbook `e1f960aa3f1c5fc16b9b46dc01e5eeeda4ac5d12`: full recursive tree comparison against its merge base identified 362 changed paths, of which 342 match dev exactly (including removed paths). All 20 differing files were read against dev. The only missing nonblank source lines were superseded by the Diátaxis link or expanded V1.6 title and definition; the underlying benchmark values and design description are preserved.
- Architecture diagrams `0ef651c7d9f71f307b896b8712f849a2bb61a5c4`: 15 changed paths, 9 exact matches; all six other files retain the source text except the expanded V1.6 label in the registry. All SVG blobs already match. Keep newer dev documentation and reconcile both histories without reverting content. No further archive moves or source changes.
- Both are ancestry deletion candidates after merge (34 total prior to host cleanup); no remote deletion performed here.

## Gridiron Physics — initial cross-repository branch sweep

- Enumerated 80 remote branches and six open PRs. The active V1 Complete engine remains `feat/v1-complete-autonomous-execution-2026-11-24` at `2e17dadb297a001eae30f80905ff366dd73613ca`, 72 ahead and 3 behind main at the time of comparison. Do not merge into main or change the LP engine pin during the team's acceptance testing.
- Ancestry-confirmed cleanup candidates, relative to the active engine, are `feat/v1-complete-runtime-repair-2026-11-26` (`93b527826d0dfb46fe59aa6ee9d6462a0b359b8e`) and `research/slc-v1-consolidation-2026-11-23` (`d375f3f79fdd306f7f8ccfa6f6b87ef282de3da7`). Neither is an open PR head or base. Retain until worktree/ref dependency checks and deletion approval.
- Preserve the overlapping controller branches pending semantic reconciliation: `feat/assigned-pass-controller-2026-11-26` (`61eac5b47a8ca7052a70a69a5f2d4e7f63b9e6aa`), `research/v1-complete-causal-receiver-2026-11-26` (`12b58c97d4d80c0983c84bd01a046f2e8e3c3ddc`), and `research/v1-player-order-arbitration-2026-11-26` (`6b769777e9f734c9fedb15f64278ace51cdd351d`). Active passing code contains the receiving-assignment gate, causal catch-point estimator and shared-snapshot arbitration; several supporting source/test blobs match exactly. Passing code differs and full semantic equivalence is not established. The [assigned-pass candidate report](https://github.com/micahp/gridiron-physics/blob/61eac5b47a8ca7052a70a69a5f2d4e7f63b9e6aa/docs/research/ASSIGNED-PASS-CONTROLLER-CANDIDATE-2026-11-26.md) is not on the active branch.
- Retain `feat/v1-player-state-logic-2026-11-26` at `ea52ed63284e84c7361593c6c44fbfe390bc67d8`: its unique GPIA-01 evidence contains 103 files (~40.6 MB), absent from the active tree. [Play-level summary](https://github.com/micahp/gridiron-physics/blob/ea52ed63284e84c7361593c6c44fbfe390bc67d8/docs/experiments/gpia-01/repinned-abcd-2026-11-26/summary.json); [CHI–DET diagnostic](https://github.com/micahp/gridiron-physics/blob/ea52ed63284e84c7361593c6c44fbfe390bc67d8/docs/experiments/gpia-01/repinned-abcd-2026-11-26/full-game/chi-det-exploratory-fc22ba3e-r64296287/summary.json); [GB–LA diagnostic](https://github.com/micahp/gridiron-physics/blob/ea52ed63284e84c7361593c6c44fbfe390bc67d8/docs/experiments/gpia-01/repinned-abcd-2026-11-26/full-game/gb-la-replay-46c10393-r8b19ea9/summary.json). Both historical full-game diagnostics recorded zero legal games per arm; these older pins and exploratory snapshots are not evidence about the current engine. No duplication or deletion of raw evidence.
- This is a targeted V1 Complete sweep, not a completed audit of every Gridiron branch. No Gridiron refs, engine files, or LP engine pins changed. Engine-level verification is delegated to the owner's team.

## Recovered /tmp/claude-0 worktree branch follow-up

The owner reported 33 remaining worktrees, 23 recovered/advanced remote refs and no worktree removal. Ten redundant remote refs were then deleted by the host agent; branch search independently confirmed absence of all ten. Local cleanliness, untracked files, process ownership and pruning remain host-side evidence, not independently verified here.

| Recovered branch | Source tip | Disposition |
|---|---|---|
| feat/v1-valid-full-games-2026-11-18 | 32d53c676f4cb5522395b2e8585ffc5970a1f9fa | Reconciled into moving slc-v1 at 674e1b1d61421e17dbc8f75d2c59980ddf416e27; unchanged tree; reject deletion of verified provenance gate. |
| feat/v1.5-valid-full-games-2026-11-18 | 7d0c4e69c3d7d8bf38c5e7fb52e55bf970889c5b | Reconciled into slc-v1.5 at da8488c20c8af13a45802c8cab09e5468c781a99; unchanged tree; same gate retained. |
| box-default/review/slc-v15-season-adapt-2026-11-12 | 523f817d4220da8f5f6690fa66562351fbcae424 | Same V1.5 merge. Three of seven paths byte-identical; newer moving engine uses game-count/all-layer adaptation, not the early play-count team-only candidate. Earlier method intentionally not adopted; historical pin preserved. |
| feat/v16-score-release-2026-11-21 | a109bacfcba08dc68bf2b12cd3d0ac2d55306d16 | Reconciled into slc-v1.6 at c6e76ec74dac7accd5946c89847b7eea01ddd3d3; unchanged tree. Only difference is default host-local PBP release path (Nov 03 vs Nov 17). Neither path establishes current data availability. Explicit hash-verified build input remains required. |
| feat/slc-rng-protocol-2026-11-27 | 61eb2a708722233253914e21d240fb76dcdceed4 | Reconciled into slc-v2 at 3263f664ee9d4d783da5bf262a18571c48ed772d; unchanged tree. Current game/participant stream roots, stable pregame identity, pairing gates and expected-root verification retained. |
| feat/v16-registry-2026-11-21 | db0ed6b07044ace4f2517f4d7a2eb82428ce04a2 | Reconciled in this dev commit; intentionally retain registry pin 1bb3bd50 rather than substitute a109bacf. |
| feat/oracle-next-slate-2026-11-17 | fc4c821a526f12ed968710601259ac44c6d2af83 | Reconciled in this dev commit. Existing Oracle already includes source's grading and dual-code streak logic; newer snapshot builder/CLI retained. Restore dual-code streak regression test; historical grading tests remain reachable, not promoted. Existing grade_games reads all type=game rows without validity/seed-census checks and treats a tie as no home win; do not use as verified forecast grader. |
| feat/overtime-required-v1-2026-11-18 | 58ef3861e5f3cc4006ab627102e55bd432ab399d | KEEP: exact frozen V1 registry source. Moving V1 still lacks source runner's mandatory OT reference preflight; do not claim moving branch readiness. |
| feat/slc-overtime-required-2026-11-18 | 8a1d984229cdc20f5ad076ebd81edc7f1be90c75 | KEEP: exact frozen V2/PBV1 registry source. Moving V2 still has an OT switch and lacks source runner preflight; requires separately tested moving-runtime repair, not wholesale frozen merge. |
| probe/pbv1-forced-2026-11-18 | ca359f01773da40c779c2d9e3517cac0d397cab6 | KEEP historical probe: environment override of personnel and output labels; not a production policy or verified physical lineup mechanism. |
| recovery/feat-roster-resolution-v2-2026-11-18-2026-11-27 | b4cef9d33b9fc22dc8c67a57ab1ccba0563ffafb | KEEP pending integration: resolver carries extra_flags but maintained roster_preflight.resolve constructs rows without that field. No producer/cutoff contract demonstrated. Test is resolver-only. |
| feat/team-injury-articles-2026-11-17 | 3943bd2f033107a933e78a127bdea6534244458c | KEEP pending review: standalone sitemap title/date collector creates DB table, uses LA/WAS rather than canonical LAR/WSH, and dates alone cannot prove pre-kickoff availability. No maintained consumer or live parser verification established; do not run ingest or treat titles as injury designations. |
| nonnfl-team-codes-draft-2026-11-05 | f4437e75f2d7b714d0ff10a32c089d0d4ac76d30 | KEEP pending separate cross-sport audit: 24 changed paths, tip removes NHL native tricode mapping in team_codes.py. Current native persisted vocabulary must not regress; no wholesale merge. |

Seven source refs are now ancestry-contained in their selected destinations (subject to recheck after this commit); all four moving model merge trees are unchanged. Do not delete the six retained refs, the recovered V1.5/V1.7 frozen pins or local worktrees. No host run, package rebuild, production change or PR. Full runtime suites and end-to-end tests not executed; this is branch reconciliation, not model certification. Deletion requires exact-tip lease and active worktree/ref dependency checks.

## Selective integration of the three remaining recovery branches

- Roster recovery `b4cef9d33b9fc22dc8c67a57ab1ccba0563ffafb`: integrated the diagnostic-only extra flag through the actual Oracle `split_obsolete` producer, shared `roster_preflight.resolve`, and resolver. Restrict to explicitly marked prior-game OUT/INACTIVE evidence for the same team, cutoff-valid times and no current designation. Unmarked historical reports keep their hashes; eligibility is not altered. Added producer-to-finalization, legacy/current/future evidence and resolver tests. Inspected all five frozen historical engine snapshot validators and the moving model/CEG/V1 Complete validators; none recomputes this newer roster resolution. No frozen model code changed.
- Team injury articles `3943bd2f033107a933e78a127bdea6534244458c`: adapted as optional discovery-only collector, all 32 canonical NFL teams, actual post-fetch UTC observation, immutable observation records and sitemap URL/digest, read-only cutoff query in Oracle. Do not infer exact publication time or player eligibility from titles. Keep legacy date-only table separate (no backdating/migration), no auto-ingestion/scheduler. Added fake-fetch SQLite and Oracle CLI tests. Live sitemap coverage and host ingestion not verified.
- Non-NFL team codes `f4437e75f2d7b714d0ff10a32c089d0d4ac76d30`: reviewed both source commits and selectively recovered existing MLS/Liga MX feed aliases, MLB current-team aliases and StatsAPI source vocabulary, NHL punctuation aliases while retaining native LAK/NJD/SJS/TBL/UTA. Existing soccer ingest, MLB refresh/backfill and radio lookup now consume shared registry; collision guards prevent ambiguous team IDs/stream entries. One-shot migrations retain exact historical code scopes. Reject global PHX/ATL franchise collapsing and broad cross-league regex gate; preserve historical NHL research scripts and their local join conventions rather than silently changing historical cohort behavior. The original source commits remain reachable as merge parents; no claim of exhaustive all-sport alias migration. Added native identity, alias, radio and migration-scope tests; existing soccer/MLB tests updated or retained.

These are shared input/tooling changes, not new model identities. No source pin, production configuration, host workload, live ingestion, raw historical artifact or result changed. Full repository suites and live source validation not performed in this connector session; verify tests on a repository checkout before deployment. All three sources reconciled by ancestry in this commit, with rejected behavior intentionally not adopted; cleanup still requires exact-tip/worktree/reference checks.

The collector bypasses the HTTP cache for fresh observations; the existing roster-resolution CI workflow is extended to run the targeted offline shared-input regressions on changes to these files. CI execution is not evidence until a completed job is inspected.

## Recovered worktree queue closure and outstanding remote ref cleanup

The original 23 recovered refs have all been accounted for: 20 absent remotely (initial ten and ten later reconciled refs), three retained (frozen V1, frozen V2/PBV1, historical forced-PBV1 probe). Both recovered V1.5/V1.7 frozen pins also independently resolve at their exact registry commits. Host worktrees remain a host-side verification responsibility.

The six new Black Friday evidence commits through `c4fa9d6a60e8a6cf77e42e10167a5d6bc869a206` are reconciled into dev by this merge. The seven changed evidence paths are copied as exact Git blobs, with no changes to runtime, forecast claims or frozen inputs. The two previously existing paths matched the merge-base blobs on dev; the five additions were absent. Preserve the active research branch for ongoing batch evidence, even though this tip is now contained.

As of dev `7e015df6786657d7204b27c51f70e062e0f71263`, the following 35 *existing* remote refs have zero commits ahead of their respective destinations. No current open PR (#29, #35, #46) uses these as head/base. This is the remaining ancestry-confirmed cleanup list, not authorization to remove local worktrees or frozen source pins. Recheck exact tips, active worktrees and operational branch-name dependencies before deleting with a lease. No remote deletion capability is available in the current connector.

### dev (22)

- `docs/diataxis-philosophy-2026-11-27`
- `docs/simulation-artifact-retention-2026-11-27`
- `research/week12-gbla-grades-2026-11-26`
- `docs/lp-api-first-snapshot-2026-11-26`
- `fix/current-snapshot-guard-2026-11-22`
- `research/nfl-finalized-roster-recovery-extracted-2026-11-21`
- `research/oracle-walkforward-tooling-extracted-2026-11-21`
- `fix/nfl-boxscore-layout-2026-11-21`
- `feat/slc-family-runner`
- `test/oracle-forward-platt-parity-2026-11-21`
- `feat/snapshot-roster-text-2026-11-22`
- `research/week11-1k-batch-2026-11-22`
- `docs/context-2026-11-22`
- `feat/week12-pregame-snapshots-2026-11-26`
- `fix/roster-preflight-2026-11-22`
- `feat/slc-portable-model-packs-2026-11-18`
- `feat/slc-v1-executable-package-2026-11-18`
- `docs/retro-pace-efficiency-charts-2026-11-27`
- `docs/modeling-handbook-2026-11-26`
- `docs/slc-architecture-diagrams-2026-11-26`
- `fix/slc-portable-shared-pool-2026-11-27`
- `fix/slc-shared-workers-2026-11-27`

### v1-complete (7)

- `feat/v1-complete-combined-2026-11-26`
- `feat/v1-complete-persistent-lineups-2026-11-26`
- `feat/v1-complete-persistent-lineups-control-2026-11-26`
- `feat/v1-complete-player-state-2026-11-26`
- `feat/v1-complete-runtime-repair-2026-11-26`
- `feat/v1-complete-shared-policy-2026-11-26`
- `feat/slc-v1-complete-implementation-2026-11-24`

### slc-v2 (4)

- `fix/slc-v2-kicker-code-normalization-2026-11-21`
- `feat/slc-v2-pbp-release-2026-11-17`
- `slc-v2-reconciled-2026-11-17`
- `feat/slc-v2-he-entry-2026-11-26`

### slc-v1.6 (1)

- `fix/slc-v1.6-rules-2026-11-23`

### research/slc-ceg-2026-11-24 (1)

- `feat/slc-ceg-player-integration-2026-11-26`

Verification caveat: the expanded shared-input CI run [46105005548](https://github.com/micahp/legendarypicks/actions/runs/46105005548) returned 27 passing tests and 91 setup errors due to missing FastAPI in the backend autouse fixture. The independent resolver/adapter step passed. Do not claim the three recovery integrations have passed the expanded suite. No live ingestion or full game verification is asserted. Memory tooling CI at 7e015df6 passed 49 focused tests, not real package parity.

The older report's 315-ref inventory is historical; a current branch enumeration returned 320 names. This closes the specified recovered-branch integration queue, not a semantic review of every older sports/research branch. Preserve unrelated unique work, release branches, frozen source refs and active experiments.

## Resume original Nov 20–27 sweep (separate from recovered worktree queue)

- `chore/track-package-lock` source `94dd71c07205ea4ae0851b28ea6e2a2018802bc7` reconciled into dev `24d2c4aa693cc0ff3e8dc779539a1921be53f9e6`. Source and current package.json are byte-identical; lockfile root direct dependency declarations match, 890 package entries and registry-only resolved URLs. Corrected stale root package version 0.7.7 to 10.3.0 without changing resolved dependency entries. Removed only package-lock.json ignore entry. npm ci/build not executed.
- Madden mechanism and chart branches have no common ancestor with dev, but are successive descendants of `madden-on-main`. Fast-forwarded that research destination from `922671ac4d62b016c559ea01ed31792653ea5c80` to `9c9ee1ff656f065d035067e3252d92420fe0f6a4` including `3607143826f5ef2c55b52ee87a53366bdd1491c4`. All 11 changed paths retained. Read original report and recorder/aggregation/derived-stat source; candidate event labels, single matchup and denominator differences remain explicit. No emulator run or regrading; keep LP dev and main distinct.
- Gridiron active research branch `feat/v1-complete-autonomous-execution-2026-11-24` advanced to `1cb375c6d95bdb24caea263f5d41801016ef173f` with the three overlapping passing/controller sources as parents (`61eac5b47a8ca7052a70a69a5f2d4e7f63b9e6aa`, `12b58c97d4d80c0983c84bd01a046f2e8e3c3ddc`, `6b769777e9f734c9fedb15f64278ace51cdd351d`). Receiving assignment gate at passing.js:33,666,910,924; causal receiver/defender estimates at 1485–1582; deferred actions at 1752–1787 and World.step call at 1928–1935 of the previous active pin. Perception, world and three supporting test blobs match exactly; all source autonomous-pass test lines remain in newer file. Preserve newer assigned-retro observation gating, protection targeting and engagement hazard deadlines rather than restoring earlier behavior. Only tree change is original assigned-pass candidate report, no executable change or LP repin; no full runtime equivalence or test claim. Keep `feat/v1-player-state-logic-2026-11-26` unique 103-file historical evidence branch separate.
- V2 event expansion `1aeabdbacda58e8394de67712d68bdac966e28ff` has only two additional paths relative to the decision-tree audit branch. Base ceg-play-2 validator and tests match exactly. Reconciled into `research/slc-v2-decision-tree-audit-2026-11-24` at `c4ab59329fc23ab61e58311271adcc415f6abc38` with original ceg-play-3 validator and fixtures. Additive contract only, not an enabled producer, reducer integration, or model acceptance. Tests not executed. Existing ablation records unchanged.
- `pbv1-integration-2026-11-02` retains its six unique historical realism-gate specification/materialization files at `947cb2b836e16fd206e19133fa3d54df510cbb86`. Preserve as historical experiment, no threshold adoption. `research/slc-conditioning-2026-11-25`, `research/slc-v2-thanksgiving-2026-11-26` and `research/slc-ceg-thanksgiving-2026-11-26` retain distinct runtime modifications and evidence; do not overwrite or conflate experimental arms with moving or frozen models. Thanksgiving candidates have overlapping shared participation changes and require separate semantic review to adopt, not a blanket merge. Original roster-resolution source `feat/roster-resolution-v2-2026-11-18` is zero ahead of dev.
- Additional cleanup candidates now include lockfile, both Madden sources, V2 event-expansion source and original roster-resolution source (LP), plus three Gridiron reconciled controller refs and two prior zero-ahead Gridiron refs. Verify active dependencies, current tip and ancestry before deletion. No deletion tool available. This remains scoped branch consolidation, not certification or full patch-equivalence audit of all 320 LP refs or all Gridiron refs.


### December 7 automatic statistical campaign dispatch

The existing READY capture marker is now an execution trigger through the host-local SLC scheduler and optional systemd timer. Reuses dev's current model registry, compiler and portable batch gates; per-model failures do not suppress unrelated model execution. Frozen DB, matchup input derivation, exact snapshot/model identity, per-model logs and immutable outputs remain required. Host activation and real-data smoke/batch acceptance remain outstanding; no new model pin, production change or fast-host execution authorized by this implementation. V1 Complete and API publication are separate lanes.


December 7 export follow-up: separate snapshot capture and pinned-model adaptation timestamps in Oracle; compare eligible history when needed, preserve both timestamps in evidence. Match kicker tables by target rather than filename ambiguity, accept semantically equivalent weekly copies, retain conflict rejection. Host coverage and smoke results pending.

December 7: removed redundant kicker table dependency from current snapshot construction and scheduled dispatch; current export derives frozen legacy V2 ABI from sealed PK roles and unchanged prior-season ability fit. Historical artifact paths preserved. Host acceptance remains open.

December 7 H/I: register immutable participation fit; early exact registered package reuse in default current retries; preserve historical paths and payload format; add streaming attribute accounting tests. Existing 309 MB source-estimated duplication fix is already integrated, not repeated. Real host benchmarks and parity remain open.
