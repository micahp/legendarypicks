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
- Recommendation: keep direct execution as the V1 Complete route. Keep portable packs as an optional route for model families that need a frozen artifact. Do not build a V1 Complete pack compiler until a measured reason exists.

## Blocked: the measured run

Attempted 2026-11-30 with `simulate_autonomous_gridiron.py`, canonical Python 3.12.13, game `2026_12_KC_BUF`, seed 300001, one game:

1. Snapshot `2026_12_KC_BUF.oracle-rebuilt-retrospective-2026-11-26.json` rejected: no frozen `roster_resolution`. The fallback `oracle-resolved-retrospective-2026-11-26.json` has one and is verified.
2. The rating profile had to be passed explicitly. Ratings `9cd4f74b…`, the same file the batch used.
3. Engine: clean Gridiron worktree at `1cb375c6`, playbook manifest hash matches `PLAYBOOK_MANIFEST_SHA256`.
4. Stopped at `ceg_play_3_contract_hash_mismatch`. The bridge pins `ceg_contract_v3.py` = `e4339c03…` (commit `eccd0c52`, pinned as `1aeabdba`). This branch has `8654bd83…`, changed by `6788bff4` ("Exercise new kick rules through the game adapter and reducer"). The pin is older than the code.

Changing the pin accepts the changed kick rules. That is a simulation-mechanics decision, so it is not made here.

## Historical execution route for the frozen 3.8 artifacts

Frozen V1 Complete packs `41680940` and `7f628333` (ABI 3.8, NumPy 1.24.4, SciPy 1.10.1) run only on the rollback environment `/root/envs/lp-standard` (Python 3.8.20), with the same runner and the same pack hash. The pack loader refuses them on 3.12. Keep the runner command, pack hash and environment path in the run manifest. Do not repack, and do not edit the pack.
