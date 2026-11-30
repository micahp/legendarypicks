# Legendary Picks Python runtime

Owner decision 2026-11-30: CPython 3.12 supersedes the 2026-11-24 Python 3.8 decision. Status: lock committed and consumed by CI and Docker; host migration pending.

## Contract

One active interpreter version and centrally resolved dependency graph across development, fast host, CI and backend. `.python-version` selects 3.12. Managed hosts use `lp-python`; CI/containers use their provisioned interpreter. The OS Python is not an LP runtime. No per-model or per-branch active environments. The backend subset may omit research packages but must resolve from the same approved lock.

`backend/requirements-runtime.in` is the shared inventory of identified CI and backend direct requirements, including the existing service subset `backend/requirements.txt`. Neither is a resolved lock. Existing explicit CI PyArrow and Beautiful Soup pins are retained; research-specific pins and host-only dependencies must be reconciled. `backend/requirements-runtime.lock` is the hashed lock for Python 3.12.13. CI installs from it with `--require-hashes`. `backend/requirements-service.lock` is the Docker service subset, resolved against the runtime lock. Simulation entrypoints refuse to start when the interpreter or an installed package differs from the lock (`scripts/nfl_sequence/runtime_provenance.py`), and every batch manifest records the provenance block.

## Migration gates

1. Inventory both hosts: actual interpreter, patch, executable, package freeze, package paths, service launchers, pip configuration, disk and memory. Preserve old environments for rollback.
2. On an authorized provisioning host with package-index access, choose the exact 3.12 patch and recorded resolver version. Generate and review a hash lock, for example `uv pip compile backend/requirements-runtime.in --python-version 3.12 --generate-hashes -o backend/requirements-runtime.lock`. Check wheel/platform support and conflicts. Commit the resolved lock; do not fabricate it or treat this input as one.
3. Stage one shared environment per host using the reviewed lock (`python -m pip install --require-hashes -r backend/requirements-runtime.lock` inside the staged environment); use `PYTHONNOUSERSITE=1` and `pip check`. Make CI consume the lock and the Docker service use its locked subset. Only authorized central provisioning may install packages; no ad hoc installs.
4. Run backend import/startup, representative API, ingestion and grading tests; focused simulation suites and one validated game/seed per active model. Compare same pinned code/inputs/seeds across hosts; record interpreter, dependency versions/paths, lock hash, model/engine SHA, outcomes, time and peak RSS. Investigate differences. Do not weaken legality, roster, cutoff or input gates.
5. After gates pass, switch `lp-python` and host-level AGENTS.md on both hosts. Change service launchers and deploy only with explicit approval. Retire unused environments only after auditing consumers, keeping rollback and obtaining approval.

## Frozen artifacts

Keep original model packs, manifests and results unchanged. A 3.8 ABI pack cannot silently become a 3.12 pack; never bypass ABI/dependency validation. Reproduce historical artifacts only in their explicitly identified matching environment. Repack and validate under 3.12 as a new artifact.

## Acceptance

Migration is incomplete until the hash lock is committed/consumed, host entry points and dependency preflight enforce it, bounded smoke and cross-host parity pass, and backend checks pass. The production image has not been deployed and host environments have not been changed by repository configuration alone.
