"""Runtime provenance and preflight for simulation entrypoints.

Every simulation manifest records the interpreter, the installed dependency versions, the SHA-256
of the committed dependency lock, the engine commit and the input hashes. Preflight refuses to run
when the interpreter or an installed package differs from the lock. Use `--probe` to print the
interpreter and package versions as JSON, and `--check` to run the preflight.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = Path(os.environ.get('LP_RUNTIME_LOCK', REPO_ROOT / 'backend' / 'requirements-runtime.lock'))
REQUIRED_PYTHON = (3, 12)
PIN = re.compile(r'^([A-Za-z0-9_.-]+)==([^\s\\]+)')


class RuntimeMismatch(RuntimeError):
    """Raised before any simulation runs when the environment does not match the lock."""


def _norm(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def lock_pins(path: Path = LOCK_PATH) -> dict[str, str]:
    if not path.exists():
        raise RuntimeMismatch(f'RUNTIME_LOCK_MISSING: {path}')
    pins = {}
    for line in path.read_text().splitlines():
        match = PIN.match(line)
        if match:
            pins[_norm(match.group(1))] = match.group(2)
    if not pins:
        raise RuntimeMismatch(f'RUNTIME_LOCK_EMPTY: {path}')
    return pins


def lock_sha256(path: Path = LOCK_PATH) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe() -> dict:
    """Describe the interpreter this process runs under and the locked packages it can see."""
    packages = {}
    for name in lock_pins():
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    return {'python_version': '.'.join(map(str, sys.version_info[:3])), 'python_executable': sys.executable,
            'implementation': sys.implementation.name, 'packages': packages}


def mismatches(described: dict, pins: dict[str, str]) -> list[str]:
    problems = []
    if tuple(map(int, described['python_version'].split('.')[:2])) != REQUIRED_PYTHON:
        problems.append(f"python {described['python_version']} is not {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]}")
    for name, pinned in pins.items():
        found = described['packages'].get(name)
        if found != pinned:
            problems.append(f'{name}: locked {pinned}, installed {found}')
    return problems


def preflight(interpreter: str | None = None) -> dict:
    """Refuse an incompatible interpreter before any simulation starts. Returns the probe used."""
    if interpreter and Path(interpreter).resolve() != Path(sys.executable).resolve():
        result = subprocess.run([interpreter, str(Path(__file__).resolve()), '--probe'], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeMismatch(f'RUNTIME_PROBE_FAILED: {interpreter}: {result.stderr[-500:]}')
        described = json.loads(result.stdout)
    else:
        described = probe()
    problems = mismatches(described, lock_pins())
    if problems:
        raise RuntimeMismatch('RUNTIME_LOCK_MISMATCH: ' + '; '.join(problems[:20]))
    return described


def engine_commit(root: Path) -> str:
    result = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeMismatch(f'ENGINE_COMMIT_UNAVAILABLE: {root}')
    return result.stdout.strip()


def provenance(described: dict, *, engine_root: Path, model_commits: dict[str, str], inputs: dict[str, str]) -> dict:
    """The mandatory provenance block for a simulation manifest."""
    return {'python_version': described['python_version'], 'python_executable': described['python_executable'],
            'dependency_lock': str(LOCK_PATH.relative_to(REPO_ROOT)) if LOCK_PATH.is_relative_to(REPO_ROOT) else str(LOCK_PATH),
            'dependency_lock_sha256': lock_sha256(), 'dependency_versions': described['packages'],
            'engine_commit': engine_commit(engine_root), 'model_commits': model_commits, 'input_sha256': inputs}


if __name__ == '__main__':
    if '--probe' in sys.argv:
        print(json.dumps(probe(), sort_keys=True))
    elif '--check' in sys.argv:
        print(json.dumps(preflight(), sort_keys=True))
    else:
        raise SystemExit('usage: runtime_provenance.py --probe | --check')
