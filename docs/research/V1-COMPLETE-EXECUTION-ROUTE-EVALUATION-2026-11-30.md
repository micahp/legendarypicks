# V1 Complete: direct execution or portable packs (2026-11-30)

Scope: a decision about the execution route. It does not build a pack compiler and does not change simulation mechanics.

## Two separate workstreams

- **Runtime consolidation** (this branch and `docs/PYTHON-RUNTIME.md`): one interpreter (CPython 3.12.13), one hashed lock, a preflight that refuses incompatible environments, and provenance in every run output. It applies to every route.
- **Portable-pack compatibility** (not started): a frozen, hash-pinned package that embeds the engine source and the reference, so a run can load it without the source tree. It is a packaging route for one model family. It is not required by runtime consolidation.

## What each route does

| Concern | Direct execution (`simulate_autonomous_gridiron.py`) | Portable pack (`simulate_portable_pack.py`) |
|---|---|---|
| Inputs | Snapshot, participation files, playbook manifest, Gridiron checkout, ratings file. Shared and immutable. | The same, but folded into one archive per model. |
| Disk | Inputs stored once and shared by every model and every run. | Each pack embeds the engine source and a reference payload of about 560 MB uncompressed. 13 V1 Complete packs exist. |
| Memory | Loads the snapshot and the engine for one run. | Loads the reference (measured earlier at about 2.7 GB RSS). Each pack load took 395 to 414 s on the box. |
| Speed | Not yet measured for V1 Complete (see Blocked). | Load cost is paid once per process. Per-seed simulation is about 5 s for the earlier model. |
| Reproducibility | Pins code commit, Gridiron commit, input hashes and Python in the output provenance. | Pins a pack hash and the source embedded in it. Immutable, but a new engine change needs a new pack. |
| Operations | One command, one checkout, the Gridiron and Node dependency. | Build gates, registry, ABI per pack, and a rebuild for every engine change. Three ABI generations exist already. |

## Assessment

- For V1 Complete, the portable pack adds a build step, a registry entry, a rebuild on every engine change, and an ABI tied to each pack. The pack has not yet produced a validated run for V1 Complete: the two 3.12 V1 Complete packs cannot load, and the 11 V1 Complete packs are 3.8.
- Direct execution pins the same inputs and commits, with fewer moving parts. Its open question is speed, which needs one measured run.
- Recommendation: keep direct execution as the V1 Complete route. One measured game takes 89 s on the direct route, with no pack load step. Keep portable packs as an optional route for model families that need a frozen artifact. Do not build a V1 Complete pack compiler until a measured reason exists.

## Measured run (2026-11-30)

Direct route, `simulate_autonomous_gridiron.py`, canonical Python 3.12.13, game `2026_12_KC_BUF`, seed 300001, one game.

- Result: `complete_regulation`, valid full game, accepted. KC 6, BUF 3, 80 drives, 303 scrimmage plays. Wall time 89 s.
- Inputs: snapshot `oracle-resolved-retrospective-2026-11-26.json` (file sha `15271af9…`, has a frozen roster resolution); participation field and snap counts (hashes `9aaf7e57…`, `9c99574d…`); playbook manifest `220af2a5…` (matches the bridge pin); ratings rebuilt for this snapshot with the batch's `ratings_from_frozen_roster.py` (sha `1c61cd1a…`).
- Engine: Gridiron `1cb375c6`, clean worktree. LP: `v1-complete` branch with the canonical preflight and provenance, commit `c7da950c`.
- Provenance block in the output: Python 3.12.13 at `/root/envs/lp-py312`, lock sha `81355592…`, NumPy 2.4.4, pandas 3.1.1, SciPy 1.17.1, PyArrow 26.0.1, scikit-learn 1.8.0, engine commit, model commit and input hashes.

Earlier attempt, for the record: the first snapshot had no roster resolution; the ratings file was bound to a different snapshot; and the bridge pinned an older contract. The contract pin is now the latest `ceg_contract_v3.py` (`6788bff4`), as a deliberate change.

## Historical execution route for the frozen 3.8 artifacts

Frozen V1 Complete packs `41680940` and `7f628333` (ABI 3.8, NumPy 1.24.4, SciPy 1.10.1) run only on the rollback environment `/root/envs/lp-standard` (Python 3.8.20), with the same runner and the same pack hash. The pack loader refuses them on 3.12. Keep the runner command, pack hash and environment path in the run manifest. Do not repack, and do not edit the pack.

## Targeted rerun of the remaining failed seeds (2026-11-30)

After pulling LP `v1-complete` at `a7972a3118f98eeb2ab340080733c84d3dadf9a7`, I reran each of the nine remaining ordinary failures from `slc-family-v1c-20261129-100-r1` as an independent one-game invocation, plus the exact-placement retry for LV–CLE seed `300090`. All original seed IDs and frozen inputs were retained. The Gridiron pins remained ordinary `1cb375c6d95bdb24caea263f5d41801016ef173f` and exact-placement `0fb220068564f9397a96ea330df5d5eb43b6624f`.

None of the ten attempts became a valid full game: four reached play and blocked, and six failed preflight. Five ordinary LV–CLE seeds and its exact-placement retry still fail to resolve `REDGE`; the new diagnostic lists two eligible candidates for both `LEDGE` and `REDGE`, but the assignment remains unresolved. NE–LAC `300066` and SEA–SF `300003` still fail on `play_yardage_crosses_end_line`. TEN–JAX `300086` and `300095` still fail on `fractional_penalty_state_not_supported_by_integer_game_state` in the ordinary integer-placement runtime. No validation was bypassed and no model behavior was tuned.

The four in-game attempts preserve player box-score records in their full local outputs. They are not accepted games. The six preflight failures have no play or box score. Per-seed scores, box-score row counts, clock runoff, wall time, snapshot/rating hashes and full preflight stack tails are in the linked evidence bundle. These targeted results do not establish statistical realism or forecast readiness.

- [Rerun report](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/report.md)
- [Per-seed machine-readable results](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/results.jsonl)
- [Run manifest and pinned inputs](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/manifest.json)


## Rules repair after the failed targeted rerun (2026-11-30)

Candidate implementation, not a validated game result. The maintained direct CLI now defaults to the already-existing exact-placement research engine (0fb22006) with ordinary pass, fourth-down and try decision policies. The previously coupled experimental policy is independently opt-in via `--research-play-policy`. Supply the exact engine checkout to `--engine-root`. The original 1cb375c6 engine and integer comparison remain available via `--no-exact-legal-placement`; neither frozen pin nor portable artifacts are changed. Exact runs retain research classification and independent game reconciliation; no production promotion or gameplay equivalence claim.

The ordinary adapter also adjudicates a confirmed held-ball whistle in established snap-offense possession in its own end zone as a safety, without mutating raw Gridiron facts. Unresolved turnover/loose-ball impetus and contradictory facts remain blocked. The lineup matcher expands to outside/generic linebacker labels only if the original role graph has no complete matching. Actual eligible IDs, unique assignment and rating validation still apply. Focused authored tests cover both field directions, exact and integer paths, roster fallback and rejection controls. The original saved events and actual LV–CLE snapshot are not present in Git; the targeted fixtures and full-game rerun remain acceptance gates.
