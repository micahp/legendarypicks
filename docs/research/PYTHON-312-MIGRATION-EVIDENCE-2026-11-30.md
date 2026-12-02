# Python 3.12 migration evidence (2026-11-30)

Status: canonical environment validated; bounded parity passed for the v1.5 3.12 pack. V1 Complete 3.8 pack rebuild is blocked (see below). Not merged into `dev`. Evidence accepted by Micah on 2026-12-02 for the canonical environment only. Host cutover, service repointing, the `backend/venv` rebuild and the old-environment retirement are not approved.

## Canonical pins

Python 3.12.13 (`.python-version`). NumPy 2.4.4, SciPy 1.17.1, pandas 3.1.1, PyArrow 26.0.1, scikit-learn 1.8.0. nfl-data-py 0.3.2.

- `backend/requirements-runtime.lock` regenerated from `backend/requirements-runtime.in` with `uv pip compile --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes`.
- `backend/requirements-service.lock` resolved against the runtime lock (`-c`).
- Local environment `/root/envs/lp-py312` and fast-host environment `/root/envs/lp-py312` synced with `uv pip sync --require-hashes`; `uv pip check` passes on both.

## Frozen pack inventory (fast host, 55 packs)

- 40 packs ABI 3.12 with NumPy 2.4.4 / SciPy 1.17.1: compatible. Unchanged.
- 2 V1 Complete packs `5564a0c0`, `fd7e0dd2` ABI 3.12: compatible in version; model commit not in the runtime registry, so not loadable yet.
- 11 V1 Complete packs `41680940`, `7f628333` ABI 3.8 with NumPy 1.24.4 / SciPy 1.10.1: incompatible. Preserved, not edited.
- 2 V2 packs `9a2e8624` ABI 3.8: incompatible. Preserved.

## Preflight

`runtime_provenance.py` now checks the exact patch, the locked versions, that each locked package loads from the interpreter's own prefix, that `PYTHONPATH` and `PYTHONHOME` are unset, and that the interpreter path owns its prefix. Identity uses the path as given, not the resolved binary. Eleven unit tests pass, including two environments sharing one binary and a real subprocess probe of the canonical environment versus the 3.8 environment.

Entrypoints that call `enforce()`: `run_portable_batch`, `simulate_portable_pack`, `simulate_pregame_batch`, `simulate_pregame_game`, `slc_cli`, `slc_family_runner`, `run_pinned_validity`, `compile_portable_pack`. The 3.8 interpreter is refused with a clean message.

## CI and entrypoint tests (canonical environment, 2026-11-30)

| Step | Result |
|---|---|
| finalized roster compile and unittest | pass |
| roster resolution and resolved adapter | pass |
| oracle Platt (`test_oracle.py`) | 22 passed |
| portable model pack, shared workers, batch runner, runtime provenance | pass |
| offline input integration | 118 passed |
| injury recovery (PyArrow path) | pass |
| `nfl-data-py` pbp ingestion | pass |
| `nfl-data-py` snap counts and NGS | pass |
| entrypoint `--help` checks | pass |

## nfl-data-py

- 0.3.3 needs pandas below 2.0 and cannot resolve with pandas 3.1.1.
- 0.3.2 installs, imports and passes the ingestion tests.
- A live `import_schedules([2024])` returns HTTP 404 in both the 3.8 and the 3.12 environments. This is an upstream source issue, not caused by the migration.

## Seeded parity

Pack `v1.5-ind-hou-overtime.slcpack` (ABI 3.12, commit `2eab8a89`, sha256 `727820b9…`), game `2026_11_IND_HOU`, snapshot `rerun-2026-11-22/2026_11_IND_HOU.json`, seed 300001, one game, runtime `v1-complete-portable-runtime/simulate_portable_pack.py`.

| Run | Interpreter | Exit | Seconds | results.json sha256 | records.jsonl sha256 |
|---|---|---|---|---|---|
| canonical | 3.12.13, locked pins | 0 | 135 | `8b655df163790f18` | `ce79a91a4273f9bc` |
| baseline | `/usr/bin/python3.12` (3.12.3, same package versions) | 0 | 145 | `8b655df163790f18` | `ce79a91a4273f9bc` |

Both outputs are byte-identical. Regulation score 44–13 for the home side. The earlier baseline run gives the same hashes.

Numeric parity (ten library checks) also matched across the local canonical environment, the fast-host canonical environment and the fast-host baseline.

## Not done

- Rebuild of the 11 V1 Complete 3.8 packs as new 3.12 artifacts. Blocked: the pack compiler supports only the SLC families, and the registry keeps the V1 Complete build gate closed. Building one needs a new autonomous build path. Adding that path is development, not a rebuild.
- Parity for V1 Complete packs. The two 3.12 V1 Complete packs cannot load until their model commit is in the runtime registry.
- Provenance block exercised on a real fast-host simulation. The fast host does not run this repo's code yet.
- Merge into `dev`, held until the rebuild blocker is decided.
- Parity for the other five active pack families (v1, v1.6, v1.7, pbv1, pbv1-off, v2 2026). Gate 4 asks for each family. Only v1.5 was run.
- Comparison against the 3.8 runtime. The baseline above used `/usr/bin/python3.12`, not `lp-standard`.
- Full old-venv test baseline for the six failures listed below.

## Staging candidate on lp-python (2026-12-02)

Purpose: run the legacy backend code on the canonical interpreter, with no change to the live service. Scope: the dev database copy, read only, on port 8097.

| Step | Command or input | Result |
|---|---|---|
| Interpreter | `lp-python -V` | Python 3.12.13 |
| Lock | `sha256sum backend/requirements-runtime.lock` | `81355592cc49afe984368f79e69f4d2a81e1fba20a0c9df85ac6c776d3fb0beb` (matches the probe) |
| Consistent DB copy | SQLite `.backup` of `backend/data/picks.dev.db` into scratch | `BACKUP_OK`. Copy is 4.8 GB. Not a live write path. |
| Candidate start | `lp-python -m uvicorn sports_service:app --host 127.0.0.1 --port 8097`, `LP_DB_PATH` set to the copy, `LP_ESPORTS_WARMER_INTERVAL_S=0`, clean environment | Started. Startup migration check passed without bypass (`LP_SKIP_MIGRATION_CHECK` unset). |
| Health | `GET /api/health` on 8097 | 200 |
| GET smoke | 141 no-parameter GET routes from OpenAPI, plus 12 leagues x 4 endpoints | 100 of 141 returned 200. Others: 400/422 (missing parameters), 404 on some leaders routes, 503 on brackets and World Cup standings. Log: `scratchpad/candidate/smoke-8097.txt`. |
| Backend tests | Regression suite under `lp-python` | 4008 passed, 6 failed, 1 skipped, 10 xfailed. Log: `scratchpad/candidate/pytest-lp312.log`. |
| Browser probe | Python Playwright, `chromium_headless_shell-1223` | Bracket page returned 200 with no page errors. |
| Port 8096 | `GET /api/health` | Not running. Not touched by this step. |

The six failing tests are `test_prior_art` (`test_it_reads_context_summaries`), `test_props_without_filter` (`test_undated_logs_are_ordered_newest_first_by_season_and_week`), `test_spine_merge` (`test_the_installed_schemas_are_pinned_and_agree`) and three others listed in the log. The same six failed when run on the old venv in isolation. A full old-venv baseline has not been run.

Not done: an old-versus-new API comparison (the old backend cannot import `sports_service` under Python 3.8), ingestion, grading, projection and seeded parity checks on the backend.
