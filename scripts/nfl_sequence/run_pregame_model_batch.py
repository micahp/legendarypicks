#!/usr/bin/env python3
"""One reference load per model/game invocation; validate every chunk before the next fork.

The controller owns acceptance and the completion journal. Frozen engine source is unchanged.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

# Import the controller's acceptance contract BEFORE adding the frozen runtime to sys.path.
from batch_launch_gate import require_report


class _ReferenceBuilt(BaseException):
    pass


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_jobs(jobs):
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("jobs must be a non-empty list")
    shared = ("snapshot", "game_id", "model_commit", "snapshot_sha256", "snapshot_file_sha256", "stop_file")
    if any(len({j[key] for j in jobs}) != 1 for key in shared) or len({j.get("strict_model") for j in jobs}) != 1:
        raise ValueError("jobs must share exact matchup, reference and stop identity")
    outputs = [Path(j["out"]).resolve() for j in jobs]
    if len(set(outputs)) != len(outputs) or any(
        p.exists() for out in outputs for p in (out, out.with_suffix(".seeds.jsonl"), out.with_suffix(".boxscores.jsonl"))
    ):
        raise ValueError("job outputs must be distinct and new")
    end = jobs[0]["seed_start"]
    for job in jobs:
        if (type(job["games"]) is not int or not 1 <= job["games"] <= 25
                or type(job["seed_start"]) is not int or job["seed_start"] < 0 or job["seed_start"] != end):
            raise ValueError("invalid or noncontiguous chunk plan")
        end += job["games"]
    check_snapshot(jobs[0])


def check_snapshot(job):
    if sha256(job["snapshot"]) != job["snapshot_file_sha256"]:
        raise ValueError("SNAPSHOT_CHANGED_AFTER_PREFLIGHT")


def enforce_controller_runtime():
    # Do not shadow the frozen tree's own runtime_provenance module.
    spec = importlib.util.spec_from_file_location("_controller_runtime_provenance",
                                                Path(__file__).with_name("runtime_provenance.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.enforce()


def execute(jobs, runtime_args, journal, stop):
    if stop.exists():
        return 1
    sys.path.insert(0, str(Path.cwd() / "scripts" / "nfl_sequence"))
    import simulate_pregame_batch as batch
    import slc_engine

    parsed = {}
    real_run_batch = batch.run_batch
    batch.run_batch = lambda args: parsed.update(args=args)
    try:
        batch.main(runtime_args + ["--snapshot-file", jobs[0]["snapshot"], "--games", "1",
                                  "--seed-start", str(jobs[0]["seed_start"]), "--out", jobs[0]["out"]])
    finally:
        batch.run_batch = real_run_batch

    built = {}
    real_load = slc_engine.load_reference

    def build_then_stop(*args, **kwargs):
        built["reference"] = real_load(*args, **kwargs)
        raise _ReferenceBuilt()

    slc_engine.load_reference = build_then_stop
    try:
        batch.run_batch(parsed["args"])
    except _ReferenceBuilt:
        pass
    finally:
        slc_engine.load_reference = real_load
    if "reference" not in built:
        raise ValueError("runtime does not build through slc_engine.load_reference")

    for job in jobs:
        if stop.exists():
            return 1  # another group rejected a chunk; do not start another one
        check_snapshot(job)
        child_argv = runtime_args + ["--snapshot-file", job["snapshot"], "--games", str(job["games"]),
                                     "--seed-start", str(job["seed_start"]), "--out", job["out"]]
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid == 0:
            code = 1
            calls = 0
            def shared_load(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls != 1:
                    raise ValueError("unexpected repeated reference load in chunk")
                return built["reference"]
            slc_engine.load_reference = shared_load
            try:
                batch.main(child_argv)
                if calls != 1:
                    raise ValueError("chunk did not consume the shared reference")
                code = 0
            except SystemExit as exc:
                # A zero exit is allowed only if the shared reference was consumed.
                code = 0 if exc.code in (0, None) and calls == 1 else 1
            except BaseException:
                traceback.print_exc()
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(code)
        _, status = os.waitpid(pid, 0)
        code = os.waitstatus_to_exitcode(status)
        record = {"out": job["out"], "child_exit_code": code, "exit_code": code, "accepted": False}
        try:
            if code:
                raise RuntimeError(f"child exited {code}")
            check_snapshot(job)
            out = Path(job["out"])
            report = json.loads(out.read_text())
            # Strict source runs use the same canonical roster gate as portable runs,
            # in a fresh process to avoid importing controller code into the frozen engine.
            if job.get("strict_model"):
                subprocess.run([sys.executable, str(Path(__file__).with_name("roster_preflight.py")),
                                "--source-postflight", "--model", job["strict_model"],
                                "--snapshot", job["snapshot"], "--report", str(out),
                                "--seed-start", str(job["seed_start"]), "--games", str(job["games"])],
                               cwd=Path(__file__).resolve().parents[2], check=True)
                record.update(boxscores_sha256=sha256(out.with_suffix(".boxscores.jsonl")),
                              ledger_sha256=sha256(out.with_suffix(".seeds.jsonl")))
            else:
                require_report(report, job["game_id"], job["snapshot_sha256"], job["model_commit"],
                               job["seed_start"], job["games"])
            record.update(accepted=True, exit_code=0, report_sha256=sha256(out))
        except Exception as exc:
            record.update(exit_code=code or 1, error=str(exc))
            stop.touch(exist_ok=True)
        journal.write(json.dumps(record, sort_keys=True) + "\n")
        journal.flush()
        os.fsync(journal.fileno())
        if not record["accepted"]:
            return 1
    return 0


def main(argv=None):
    enforce_controller_runtime()
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--jobs", type=Path, required=True)
    known, runtime_args = ap.parse_known_args(argv)
    jobs = json.loads(known.jobs.read_text())
    validate_jobs(jobs)
    stop = Path(jobs[0]["stop_file"])
    try:
        with known.jobs.with_suffix(".completion.jsonl").open("x") as journal:
            code = execute(jobs, runtime_args, journal, stop)
        if code:
            stop.touch(exist_ok=True)
        return code
    except BaseException:
        stop.touch(exist_ok=True)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
