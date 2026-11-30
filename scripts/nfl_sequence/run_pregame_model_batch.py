#!/usr/bin/env python3
"""Run every seed chunk of one SLC model on one game in one process, from that model's runtime tree.

slc_family_runner starts this with the model's runtime tree as the working directory. The model code is not changed.
The driver imports the tree's simulate_pregame_batch and slc_engine, builds the game's reference once through the
tree's own slc_engine.load_reference, then runs each chunk in a forked child by calling the tree's own main().
Flags after --jobs are shared flags, passed to every chunk.
"""
import argparse
import json
import os
import sys
import traceback
from pathlib import Path


class _ReferenceBuilt(BaseException):
    """Stops the priming pass once the reference exists, before any seed runs."""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], allow_abbrev=False)
    ap.add_argument("--jobs", type=Path, required=True, help="JSON list of {snapshot, games, seed_start, out}")
    known, runtime_args = ap.parse_known_args(argv)
    sys.path.insert(0, str(Path.cwd() / "scripts" / "nfl_sequence"))
    import simulate_pregame_batch as batch
    import slc_engine

    jobs = json.loads(known.jobs.read_text())
    if not isinstance(jobs, list) or not jobs:
        raise SystemExit("--jobs must be a non-empty JSON list")
    if len({job["snapshot"] for job in jobs}) != 1:
        raise SystemExit("--jobs must cover one game: the reference depends on the game's teams and season")
    outputs = [job["out"] for job in jobs]
    if len(set(outputs)) != len(outputs) or any(os.path.exists(path) for path in outputs):
        raise SystemExit("job output paths must be distinct and must not already exist")

    # Read the parsed options with the tree's own parser. No seed runs in this pass.
    parsed = {}
    real_run_batch = batch.run_batch
    batch.run_batch = lambda args: parsed.update(args=args)
    try:
        batch.main(runtime_args + ["--snapshot-file", jobs[0]["snapshot"], "--out", "unused.json"])
    finally:
        batch.run_batch = real_run_batch

    # Build the reference once. Stop as soon as it exists, so no seed has touched it yet.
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
        raise SystemExit("this tree does not build its reference through slc_engine.load_reference; "
                         "the driver does not apply")
    slc_engine.load_reference = lambda *_, **__: built["reference"]

    codes = []
    for job in jobs:
        child_argv = runtime_args + ["--snapshot-file", job["snapshot"], "--games", str(job["games"]),
                                     "--seed-start", str(job["seed_start"]), "--out", job["out"]]
        pid = os.fork()
        if pid == 0:
            code = 1
            try:
                batch.main(child_argv)
                code = 0
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
            except BaseException:
                traceback.print_exc()
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(code)
        _, status = os.waitpid(pid, 0)
        codes.append(os.waitstatus_to_exitcode(status))
        print(json.dumps({"out": job["out"], "exit_code": codes[-1]}), flush=True)
        if codes[-1]:
            break  # no later chunk starts after a failure
    return 0 if len(codes) == len(jobs) and not any(codes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
