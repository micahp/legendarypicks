"""Runtime provenance and preflight for simulation entrypoints.

Every simulation manifest records the interpreter, the installed dependency versions, the SHA-256
of the committed dependency lock, the engine commit and the input hashes. Preflight refuses to run
unless the interpreter is the exact patch version in `.python-version`, every locked package loads
from the environment's own prefix at its locked version, and no PYTHONPATH or PYTHONHOME override
is set. Interpreter identity uses the path as given, never the resolved binary: two virtual
environments can share one binary, and they must stay distinct.

Use `--probe` to print the interpreter and package facts as JSON, and `--check` to run the preflight.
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
LOCK_PATH = REPO_ROOT / 'backend' / 'requirements-runtime.lock'
PYTHON_VERSION_FILE = REPO_ROOT / '.python-version'
PIN = re.compile(r'^([A-Za-z0-9_.-]+)==([^\s\\]+)')
UNSAFE_ENV = ('PYTHONPATH', 'PYTHONHOME', 'LP_RUNTIME_LOCK', 'LP_PYTHON_VERSION_FILE')


class RuntimeMismatch(RuntimeError):
    """Raised before any simulation runs when the environment does not match the lock."""


def _norm(name: str) -> str:
    return re.sub(r'[-_.]+', '-', name).lower()


def required_python(path: Path = PYTHON_VERSION_FILE) -> str:
    if not path.exists():
        raise RuntimeMismatch(f'PYTHON_VERSION_FILE_MISSING: {path}')
    value = path.read_text().strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise RuntimeMismatch(f'PYTHON_VERSION_FILE_INVALID: {value!r} must name an exact patch version')
    return value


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
    """Describe this process: interpreter identity, environment overrides and locked package facts."""
    packages = {}
    for name in lock_pins():
        try:
            dist = metadata.distribution(name)
            packages[name] = {'version': dist.version, 'location': os.path.abspath(str(dist.locate_file('')))}
        except metadata.PackageNotFoundError:
            packages[name] = {'version': None, 'location': None}
    return {'python_version': '.'.join(map(str, sys.version_info[:3])),
            'python_executable': os.path.abspath(sys.executable),
            'prefix': os.path.abspath(sys.prefix), 'base_prefix': os.path.abspath(sys.base_prefix),
            'implementation': sys.implementation.name,
            'env_overrides': {k: os.environ.get(k) for k in UNSAFE_ENV if os.environ.get(k)},
            'packages': packages}


def mismatches(described: dict, pins: dict[str, str], python: str) -> list[str]:
    problems = []
    if described['python_version'] != python:
        problems.append(f"python {described['python_version']} is not exactly {python}")
    if described.get('env_overrides'):
        problems.append('environment overrides ' + ', '.join(sorted(described['env_overrides'])))
    for name, pinned in pins.items():
        found = described['packages'].get(name) or {}
        if found.get('version') != pinned:
            problems.append(f"{name}: locked {pinned}, installed {found.get('version')}")
        elif not _under(found.get('location'), described['prefix']):
            problems.append(f"{name}: loaded from {found.get('location')}, outside prefix {described['prefix']}")
    return problems


def _under(location: str | None, prefix: str) -> bool:
    return bool(location) and (location == prefix or location.startswith(prefix.rstrip(os.sep) + os.sep))


def expected_prefix(interpreter: str) -> str:
    """The venv root that owns this interpreter path, derived from the path as given."""
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(interpreter)), os.pardir))


def _probe_subprocess(interpreter: str) -> dict:
    result = subprocess.run([interpreter, os.path.abspath(__file__), '--probe'], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeMismatch(f'RUNTIME_PROBE_FAILED: {interpreter}: {result.stderr[-500:]}')
    return json.loads(result.stdout)


def preflight(interpreter: str | None = None) -> dict:
    """Refuse an incompatible interpreter before any simulation starts. Returns the probe used."""
    overrides = [k for k in UNSAFE_ENV if os.environ.get(k)]
    if overrides:
        raise RuntimeMismatch('RUNTIME_ENV_UNSAFE: ' + ', '.join(overrides) + ' must be unset')
    if interpreter is None:
        described, given = probe(), sys.executable
    else:
        given = os.path.abspath(interpreter)
        described = probe() if given == os.path.abspath(sys.executable) else _probe_subprocess(given)
    problems = mismatches(described, lock_pins(), required_python())
    if described['python_executable'] != given:
        problems.append(f"interpreter identity: probed {described['python_executable']}, asked for {given}")
    if described['prefix'] != expected_prefix(given):
        problems.append(f"environment: prefix {described['prefix']} is not the venv that owns {given}")
    if problems:
        raise RuntimeMismatch('RUNTIME_LOCK_MISMATCH: ' + '; '.join(problems[:20]))
    return described


def enforce(interpreter: str | None = None) -> dict:
    """Entrypoint form of preflight: a clean exit with the reason, never a traceback."""
    try:
        return preflight(interpreter)
    except RuntimeMismatch as error:
        raise SystemExit(str(error))


def engine_commit(root: Path) -> str:
    result = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeMismatch(f'ENGINE_COMMIT_UNAVAILABLE: {root}')
    return result.stdout.strip()


def provenance(described: dict, *, model_commits: dict[str, str], inputs: dict,
               engine_root: Path | None = None, verified_engine_commit: str | None = None) -> dict:
    """The mandatory provenance block for a simulation manifest."""
    if (engine_root is None) == (verified_engine_commit is None):
        raise ValueError('provide exactly one engine root or previously verified engine commit')
    if verified_engine_commit is not None and not re.fullmatch(r'[0-9a-f]{40}', verified_engine_commit):
        raise ValueError('invalid verified engine commit')
    lock = LOCK_PATH.relative_to(REPO_ROOT) if LOCK_PATH.is_relative_to(REPO_ROOT) else LOCK_PATH
    return {'python_version': described['python_version'], 'python_executable': described['python_executable'],
            'python_prefix': described['prefix'], 'dependency_lock': str(lock),
            'dependency_lock_sha256': lock_sha256(),
            'dependency_versions': {k: v['version'] for k, v in described['packages'].items()},
            'engine_commit': verified_engine_commit if verified_engine_commit is not None else engine_commit(engine_root), 'model_commits': model_commits, 'input_sha256': inputs}


if __name__ == '__main__':
    if '--probe' in sys.argv:
        print(json.dumps(probe(), sort_keys=True))
    elif '--check' in sys.argv:
        print(json.dumps(preflight(), sort_keys=True))
    else:
        raise SystemExit('usage: runtime_provenance.py --probe | --check')
