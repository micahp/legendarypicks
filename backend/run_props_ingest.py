#!/usr/bin/env python3
"""Run the registered props providers with shared locks and DB-backed cadence.

Usage:
  LP_DB_PATH=data/picks.dev.db LP_API_BASE=http://127.0.0.1:8096 \
    python run_props_ingest.py
  LP_DB_PATH=data/picks.dev.db python run_props_ingest.py --only rotowire --dry-run
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import os
import re
import sqlite3
import subprocess
import sys
import time
from typing import Dict, List, Optional, Sequence, TextIO


HERE = os.path.dirname(os.path.abspath(__file__))
LOCK_DIR = "/run/lock"

PROVIDERS = [
    {
        "id": "bovada",
        "cadence_min": 30,
        "timeout_sec": 600,
        "host_lock": "bovada",
        "steps": [["-m", "bovada_scraper", "all", "--ingest"]],
        "needs_api_base": True,
    },
    {
        "id": "underdog",
        "cadence_min": 30,
        "timeout_sec": 300,
        "host_lock": "underdog",
        # atp/wta added 2026-09-05 with the tennis parser. Underdog publishes 49 tennis
        # players and 366 balanced lines in the SAME payload the ufc step already fetches,
        # and it is the only source for aces, double faults and breakpoints won -- Bovada's
        # tennis coupon has one fantasy-style over/under among 71 market shapes and the
        # RotoWire relay carries no tennis at all. Three steps rather than one because
        # LEAGUE is per-run; the fetch is cached per host by the runner's own lock.
        "steps": [["ingest_underdog_props.py", "ufc"],
                  ["ingest_underdog_props.py", "atp"],
                  ["ingest_underdog_props.py", "wta"]],
        "needs_api_base": False,
    },
    {
        "id": "rotowire",
        "cadence_min": 360,
        "timeout_sec": 600,
        "host_lock": "rotowire",
        "steps": [
            ["ingest_rotowire_props.py", "nfl", "mls", "ncaaf", "nhl", "nba"],
        ],
        "needs_api_base": False,
    },
]

# Absolute timers can wake a few seconds early or late. The state table below records the
# runner cycle time, rather than the point at which each provider finally starts after the
# providers ahead of it. That removes provider-runtime jitter from cadence decisions; this
# small tolerance now covers clock/scheduler jitter only.
CADENCE_EARLY_TOLERANCE_MIN = 1.0

INGEST_RUNS_DDL = """
CREATE TABLE IF NOT EXISTS ingest_runs (
    id           INTEGER PRIMARY KEY,
    provider     TEXT    NOT NULL,
    db_path      TEXT    NOT NULL,
    started_at   TEXT    NOT NULL,
    finished_at  TEXT,
    status       TEXT    NOT NULL,
    exit_code    INTEGER,
    detail       TEXT
);
CREATE INDEX IF NOT EXISTS ix_ingest_runs_provider
    ON ingest_runs(provider, db_path, started_at DESC);
CREATE TABLE IF NOT EXISTS ingest_provider_state (
    provider       TEXT NOT NULL,
    db_path        TEXT NOT NULL,
    last_ok_at     TEXT NOT NULL,
    PRIMARY KEY (provider, db_path)
);
"""


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso_now() -> str:
    return _utc_now().isoformat()


def _lock_path(prefix: str, name: str) -> str:
    return os.path.join(LOCK_DIR, "{}{}.lock".format(prefix, name))


def _run_lock_path(db_path: str, label: str = "props ingest") -> str:
    # One run lock per REGISTRY and database. It stops a registry overlapping itself; the
    # host locks are what keep two registries off one publisher. Shared across registries,
    # the ingest-jobs DEV half (12-16 min from :22 and :52) held it at every :04 and :34
    # props start, so DEV props skipped every run from 2026-10-20 23:34 on.
    stem = os.path.splitext(os.path.basename(db_path))[0]
    if label == "props ingest":
        return _lock_path("legendarypicks-props-", stem)
    return _lock_path("legendarypicks-{}-".format(re.sub(r"[^a-z0-9]+", "-", label.lower())), stem)


def _host_lock_path(host_lock: str) -> str:
    return _lock_path("legendarypicks-provider-", host_lock)


def _try_lock(path: str) -> Optional[TextIO]:
    handle = open(path, "a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _parse_timestamp(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _last_ok(con: sqlite3.Connection, provider_id: str, db_path: str) -> Optional[dt.datetime]:
    state_row = con.execute(
        "SELECT last_ok_at FROM ingest_provider_state WHERE provider = ? AND db_path = ?",
        (provider_id, db_path),
    ).fetchone()
    if state_row:
        return _parse_timestamp(state_row[0])

    # Bootstrap databases created by the first runner release. Once this provider succeeds,
    # its stable cycle timestamp is stored in ingest_provider_state.
    row = con.execute(
        """SELECT started_at FROM ingest_runs
 WHERE provider = ? AND db_path = ? AND status = 'ok'
 ORDER BY started_at DESC LIMIT 1""",
        (provider_id, db_path),
    ).fetchone()
    return _parse_timestamp(row[0]) if row else None


def _insert_run(
    con: sqlite3.Connection,
    provider_id: str,
    db_path: str,
    started_at: str,
    status: str,
    finished_at: Optional[str] = None,
    exit_code: Optional[int] = None,
    detail: Optional[str] = None,
) -> int:
    cur = con.execute(
        "INSERT INTO ingest_runs(provider,db_path,started_at,finished_at,status,exit_code,detail) "
        "VALUES(?,?,?,?,?,?,?)",
        (provider_id, db_path, started_at, finished_at, status, exit_code, detail),
    )
    con.commit()
    return int(cur.lastrowid)


def _finish_run(
    con: sqlite3.Connection,
    run_id: int,
    status: str,
    exit_code: Optional[int],
    detail: Optional[str],
    provider_id: Optional[str] = None,
    db_path: Optional[str] = None,
    cycle_started_at: Optional[str] = None,
) -> None:
    try:
        con.execute(
            "UPDATE ingest_runs SET finished_at=?, status=?, exit_code=?, detail=? WHERE id=?",
            (_iso_now(), status, exit_code, detail[-2000:] if detail is not None else None, run_id),
        )
        if status == "ok":
            if not (provider_id and db_path and cycle_started_at):
                raise ValueError("successful run requires provider cadence state")
            con.execute(
                """INSERT INTO ingest_provider_state(provider, db_path, last_ok_at)
                   VALUES(?, ?, ?)
                   ON CONFLICT(provider, db_path) DO UPDATE SET last_ok_at=excluded.last_ok_at""",
                (provider_id, db_path, cycle_started_at),
            )
        con.commit()
    except Exception:
        con.rollback()
        raise


def _combined_output(stdout: Optional[str], stderr: Optional[str]) -> str:
    return "".join(part for part in (stdout or "", stderr or "") if part)


def _print_step_output(provider_id: str, step_number: int, total_steps: int, output: str) -> None:
    print("--- {} step {} of {} output ---".format(provider_id, step_number, total_steps))
    print(output.rstrip() if output else "(no output)")


def _elapsed(started: float) -> float:
    return time.monotonic() - started


def _report(db_path: str, results: Dict[str, Dict[str, object]], registry=None,
            label: str = "props ingest") -> None:
    print("--- {} run report ---".format(label))
    print("  db: {}".format(db_path))
    for provider in (PROVIDERS if registry is None else registry):
        result = results[provider["id"]]
        print(
            "  {:<10} {:<18} {:>5.1f}s  {}".format(
                provider["id"], result["status"], result["elapsed"], result["tail"]
            ).rstrip()
        )


def _provider_ids(registry=None) -> List[str]:
    return [provider["id"] for provider in (PROVIDERS if registry is None else registry)]


def _database_scope(db_path: str) -> Optional[str]:
    """Recognize the two durable LP database filenames; unknown paths fail closed."""
    name = os.path.basename(os.path.abspath(db_path)).lower()
    if name == "picks.dev.db":
        return "dev"
    if name == "picks.db":
        return "prod"
    return None


def _select_jobs_for_database(registry, db_path: str):
    """Return (selected, excluded) jobs for one configured database path."""
    scope = _database_scope(db_path)
    selected, excluded = [], []
    for job in registry:
        databases = job.get("databases")
        if databases is None or scope in databases:
            selected.append(job)
        else:
            excluded.append(job)
    return selected, excluded


def _parser(registry=None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", choices=_provider_ids(registry), metavar="PROVIDER")
    parser.add_argument("--force", action="store_true", help="ignore provider cadence")
    parser.add_argument("--dry-run", action="store_true", help="run supported providers without writes")
    parser.add_argument("--list", action="store_true", help="print the provider registry and exit")
    return parser


def _print_registry(registry=None) -> None:
    print("provider   cadence_min  timeout_sec  host_lock  steps")
    for provider in (PROVIDERS if registry is None else registry):
        steps = "; ".join(" ".join(step) for step in provider["steps"])
        print(
            "{:<10} {:>11}  {:>11}  {:<9}  {}".format(
                provider["id"], provider["cadence_min"], provider["timeout_sec"],
                provider["host_lock"], steps,
            )
        )


def _initial_results(only: Optional[str], registry=None) -> Dict[str, Dict[str, object]]:
    return {
        provider["id"]: {
            "status": "not_selected" if only and provider["id"] != only else "pending",
            "elapsed": 0.0,
            "tail": "not selected" if only and provider["id"] != only else "not run",
        }
        for provider in (PROVIDERS if registry is None else registry)
    }


def main(argv: Optional[Sequence[str]] = None, registry=None,
         label: str = "props ingest") -> int:
    """Drive one registry. `registry` defaults to PROVIDERS so the props timer is unchanged.

    `run_ingest_jobs.py` passes `ingest_registry.JOBS` through this same function on purpose:
    the ledger, the cadence skip, the host locks and the run lock are the parts that are hard
    to get right, and a second copy of them would drift from this one.
    """
    args = _parser(registry).parse_args(argv)
    if args.list:
        configured_db = os.environ.get("LP_DB_PATH")
        if registry is not None and configured_db:
            jobs, excluded = _select_jobs_for_database(registry, configured_db)
            _print_registry(jobs)
            if excluded:
                scope = _database_scope(configured_db) or "unknown"
                print("scope: skipped_scope={} (database={})".format(
                    len(excluded), scope))
        else:
            _print_registry(registry)
        return 0

    configured_db = os.environ.get("LP_DB_PATH")
    if not configured_db:
        print("ERROR: LP_DB_PATH is required", file=sys.stderr)
        return 2
    db_path = os.path.abspath(configured_db)
    if not os.path.isfile(db_path) or not os.access(db_path, os.R_OK | os.W_OK):
        print("ERROR: LP_DB_PATH is not a readable, writable database file: {}".format(db_path),
              file=sys.stderr)
        return 2

    jobs = PROVIDERS if registry is None else registry
    scoped_jobs, excluded_jobs = _select_jobs_for_database(jobs, db_path)
    results = _initial_results(args.only, registry)
    for provider in excluded_jobs:
        provider_id = provider["id"]
        if args.only and args.only != provider_id:
            continue
        scope = _database_scope(db_path) or "unknown"
        allowed = ",".join(provider["databases"])
        detail = "database={} allowed={}".format(scope, allowed)
        print("Skipping {}: skipped_scope ({})".format(provider_id, detail))
        results[provider_id] = {
            "status": "skipped_scope", "elapsed": 0.0, "tail": detail
        }
    try:
        con = sqlite3.connect(db_path, timeout=30)
        con.executescript(INGEST_RUNS_DDL)
        con.commit()
    except sqlite3.Error as exc:
        print("ERROR: cannot open LP_DB_PATH {}: {}".format(db_path, exc), file=sys.stderr)
        return 2

    run_lock = _try_lock(_run_lock_path(db_path, label))
    if run_lock is None:
        print("{} already running for {}; skipping".format(label, db_path))
        for provider in scoped_jobs:
            if not args.only or args.only == provider["id"]:
                results[provider["id"]] = {
                    "status": "skipped_lock", "elapsed": 0.0, "tail": "run lock held"
                }
        _report(db_path, results, registry, label)
        con.close()
        return 0

    attempted = 0
    succeeded = 0
    market_drift = False
    host_lock_conflicts = 0
    cycle_started = _utc_now()
    cycle_started_at = cycle_started.isoformat()
    try:
        for provider in scoped_jobs:
            provider_id = provider["id"]
            if args.only and args.only != provider_id:
                continue
            provider_started = time.monotonic()

            if args.dry_run and provider_id == "bovada":
                results[provider_id] = {
                    "status": "skipped_dry_run",
                    "elapsed": _elapsed(provider_started),
                    "tail": "bovada does not support --dry-run",
                }
                print("Skipping bovada: it does not support --dry-run")
                continue

            if not args.force:
                last_ok = _last_ok(con, provider_id, db_path)
                if last_ok is not None:
                    age_min = max(0.0, (cycle_started - last_ok).total_seconds() / 60.0)
                    if age_min < provider["cadence_min"] - CADENCE_EARLY_TOLERANCE_MIN:
                        started_at = _iso_now()
                        tail = "last ok {:.0f}m ago, cadence {}m".format(
                            age_min, provider["cadence_min"]
                        )
                        if not args.dry_run:
                            _insert_run(
                                con, provider_id, db_path, started_at, "skipped_cadence",
                                started_at, detail=tail
                            )
                        print("Skipping {}: {}".format(provider_id, tail))
                        results[provider_id] = {
                            "status": "skipped_cadence",
                            "elapsed": _elapsed(provider_started),
                            "tail": tail,
                        }
                        continue

            host_lock = _try_lock(_host_lock_path(provider["host_lock"]))
            if host_lock is None:
                host_lock_conflicts += 1
                started_at = _iso_now()
                tail = "host lock {} is held".format(provider["host_lock"])
                if not args.dry_run:
                    _insert_run(
                        con, provider_id, db_path, started_at, "skipped_lock", started_at,
                        detail=tail
                    )
                print("Skipping {}: {}".format(provider_id, tail))
                results[provider_id] = {
                    "status": "skipped_lock",
                    "elapsed": _elapsed(provider_started),
                    "tail": tail,
                }
                continue

            attempted += 1
            started_at = _iso_now()
            run_id = None
            if not args.dry_run:
                run_id = _insert_run(con, provider_id, db_path, started_at, "running")

            status = "ok"
            exit_code = 0
            detail = None
            tail = "exit 0"
            try:
                if provider["needs_api_base"] and not os.environ.get("LP_API_BASE"):
                    status = "failed"
                    exit_code = 2
                    detail = "LP_API_BASE is required for provider bovada"
                    tail = detail
                    print("ERROR [{}]: {}".format(provider_id, detail))
                else:
                    child_env = os.environ.copy()
                    child_env["LP_DB_PATH"] = db_path
                    # A job may pin its own pacing. `LP_INGEST_MIN_INTERVAL` is how an ESPN
                    # job stays under a burst rate it shares with the serving path.
                    for key, value in (provider.get("env") or {}).items():
                        child_env[str(key)] = str(value)
                    for step_number, step in enumerate(provider["steps"], start=1):
                        argv_for_step = [sys.executable] + list(step)
                        if args.dry_run:
                            argv_for_step.append("--dry-run")
                        try:
                            completed = subprocess.run(
                                argv_for_step,
                                cwd=HERE,
                                env=child_env,
                                capture_output=True,
                                text=True,
                                timeout=provider["timeout_sec"],
                            )
                        except subprocess.TimeoutExpired as exc:
                            output = _combined_output(exc.stdout, exc.stderr)
                            _print_step_output(
                                provider_id, step_number, len(provider["steps"]), output
                            )
                            status = "timeout"
                            exit_code = None
                            detail = output or "timed out after {}s".format(provider["timeout_sec"])
                            tail = "timeout on step {} of {}: {}".format(
                                step_number, len(provider["steps"]), " ".join(step)
                            )
                            break

                        output = _combined_output(completed.stdout, completed.stderr)
                        _print_step_output(provider_id, step_number, len(provider["steps"]), output)
                        if completed.returncode != 0:
                            status = "failed"
                            exit_code = completed.returncode
                            market_drift |= provider_id in {"rotowire", "bovada"} and exit_code == 4
                            detail = output
                            tail = "exit {} on step {} of {}: {}".format(
                                completed.returncode, step_number, len(provider["steps"]),
                                " ".join(step),
                            )
                            break
            finally:
                host_lock.close()

            if status == "ok":
                succeeded += 1
            if run_id is not None:
                _finish_run(
                    con,
                    run_id,
                    status,
                    exit_code,
                    detail,
                    provider_id=provider_id,
                    db_path=db_path,
                    cycle_started_at=cycle_started_at,
                )
            results[provider_id] = {
                "status": status,
                "elapsed": _elapsed(provider_started),
                "tail": tail,
            }
    finally:
        run_lock.close()
        con.close()

    _report(db_path, results, registry, label)
    # A cadence skip means this provider succeeded recently enough that we deliberately
    # did not ask again. A host-lock skip is different: the two staggered units should not
    # collide, so it proves an unexpected publisher caller is active and must turn the unit
    # red even if another provider succeeded.
    if host_lock_conflicts or market_drift:
        return 1
    healthy = succeeded + sum(
        1 for r in results.values() if r["status"] == "skipped_cadence"
    )
    return 0 if healthy or attempted == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
