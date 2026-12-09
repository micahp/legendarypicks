# Legendary Picks Python runtime

Owner decision 2026-11-30: CPython 3.12.13 is the one active runtime. It supersedes the 2026-11-24 Python 3.8 decision.

## Canonical environment

| Component | Pin |
|---|---|
| Python | 3.12.13 (`.python-version`, exact patch) |
| NumPy | 2.4.4 |
| SciPy | 1.17.1 |
| pandas | 3.1.1 |
| PyArrow | 26.0.1 |
| scikit-learn | 1.8.0 |
| nfl-data-py | 0.3.2 (0.3.3 needs pandas below 2.0, which conflicts with the canonical pandas) |

The canonical pins are the input in `backend/requirements-runtime.in`. The resolved, hashed lock is `backend/requirements-runtime.lock`. The Docker service subset is `backend/requirements-service.lock`, resolved against the runtime lock. CI installs with `--require-hashes`. Managed hosts use `lp-python`. There are no per-model or per-branch environments, and no ad hoc installs.

## Frozen pack compatibility

Each portable pack records `python_abi` and `runtime_dependencies`. The loader refuses any other interpreter or dependency version. Inventory on the fast host, 2026-11-30 (55 packs):

| Pack family | Count | ABI | NumPy / SciPy | Status |
|---|---|---|---|---|
| v1, v1.5, v1.6, v1.7, pbv1, pbv1-off, v2 (2026 frozen) | 40 | 3.12 | 2.4.4 / 1.17.1 | Compatible with the canonical environment. Keep unchanged. |
| v1-complete `5564a0c0`, `fd7e0dd2` | 2 | 3.12 | 2.4.4 / 1.17.1 | Compatible in version. Their model commits are not in the runtime registry, so they cannot load yet. |
| v1-complete `41680940`, `7f628333` | 11 | 3.8 | 1.24.4 / 1.10.1 | Incompatible. Preserved. Replacement packs are rebuilt as new artifacts. |
| v2 `9a2e8624` (personnel-first and row-conditioning) | 2 | 3.8 | 1.24.4 / 1.10.1 | Incompatible. Preserved. Run only on the rollback environment with the original frozen runner checkout. |

Historical packs are never edited, deleted or re-hashed. A 3.8 pack cannot become a 3.12 pack. Do not bypass ABI or dependency validation.

## Preflight

Simulation and pack entrypoints call `runtime_provenance.enforce()` before any work starts: `run_portable_batch`, `simulate_portable_pack`, `simulate_pregame_batch`, `simulate_pregame_game`, `slc_cli`, `slc_family_runner`, `run_pinned_validity` and `compile_portable_pack`. The preflight refuses:
- an interpreter that is not exactly the `.python-version` patch;
- a locked package whose installed version differs;
- a locked package loaded from outside the interpreter's own environment;
- `PYTHONPATH`, `PYTHONHOME`, `LP_RUNTIME_LOCK` or `LP_PYTHON_VERSION_FILE` set in the caller's environment;
- an interpreter path whose environment prefix does not own it.

Interpreter identity uses the path as given, never the resolved binary. Two virtual environments can share one binary, and they stay distinct.

Maintained portable and autonomous batch manifests carry a `runtime_provenance` block: interpreter and executable, dependency versions, the lock SHA-256, the engine commit, model commits and input hashes.

## Rollback

`/root/envs/lp-standard` (Python 3.8.20) stays on both hosts for the frozen 3.8 packs and older research. The old `lp-python` wrappers are saved as `/usr/local/bin/lp-python.bak-py38-2026-11-30` on each host. The frozen SLC batch runner keeps its `--python /usr/bin/python3.12` until its exact-match test passes.

## Migration gates

1. Inventory both hosts: interpreter, patch, executable, package freeze, service launchers, disk and memory. Keep the old environments.
2. Choose the exact patch and resolver, then generate and review the hashed locks.
3. Stage the shared environment per host from the reviewed lock with `--require-hashes`, using `PYTHONNOUSERSITE=1` and `uv pip check`.
4. Run the CI test steps, the `nfl-data-py` ingestion test, and a bounded seeded parity test for each active pack family. Compare the same pack, snapshot, seed and runtime across both interpreters.
5. After the gates pass, switch `lp-python` and the host AGENTS.md on both hosts. Deploy only with explicit approval.
6. Retire environments only after auditing their consumers, keeping rollback in place.

## Acceptance

Migration is complete only when the hashed locks are committed and consumed, every active entrypoint enforces the preflight, the bounded parity tests pass on both hosts, and the evidence file lists each command and result. Evidence: `docs/research/PYTHON-312-MIGRATION-EVIDENCE-2026-11-30.md`.

## Historical replay boundary

Use the original recorded runner revision (not the canonical entrypoint) with its original interpreter, pack hash and inputs for historical reproduction. Do not override the canonical lock or version file. The V1 Complete direct route is independent of portable pack rebuilding; see its route evaluation on the v1-complete branch. A single valid game is not a full migration or gameplay acceptance gate.
