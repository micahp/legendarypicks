#!/usr/bin/env python3
"""Run one SLC model family over a slate of pregame games, in seed chunks.

Everything that varies between runs lives in a JSON config: paths, pinned file hashes, the models (each a git ref of
the SLC repo with its own extra flags), the shared flags, the blocker fixes and the seed plan. The runner itself has no
paths or hashes of its own.

Each model is extracted to its own runtime tree with a git dir, because simulate_pregame_batch records its producer
commit and branch and exits 128 without one. Each (model, game) runs in one process for all its seed chunks: the
game's reference loads once, and each chunk runs in a forked child. Every game/model must pass a one-seed smoke before
any full batch. Full runs use bounded chunks and refuse existing outputs; no blind resume.

    python3 scripts/nfl_sequence/slc_family_runner.py CONFIG.json --dry-run
    python3 scripts/nfl_sequence/slc_family_runner.py CONFIG.json [--only GAME_ID ...]
"""
import argparse
import os
import hashlib
import json
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

REQUIRED = ("out_dir", "db", "snapshot_dir", "game_glob", "source_repo", "models", "shared_args",
            "blocker_fixes", "seeds", "concurrency")
BATCH = "scripts/nfl_sequence/simulate_pregame_batch.py"
DRIVER = str(Path(__file__).resolve().with_name("run_pregame_model_batch.py"))  # runs in the model tree, see its docstring
GIT_LOCK = threading.Lock()
MAX_CHUNK = 25  # bound work lost when a frozen engine cannot abort within a chunk
CONTROLLED = {"--snapshot-file", "--db", "--games", "--seed-start", "--seed-list", "--out", "--resume",
              "--register-dir", "--game-id", "--as-of", "--jobs", "--playcall-streak-file"}

from batch_launch_gate import run_stage, require_report
import pregame_snapshot
import roster_preflight
from scripts import nfl_team_codes
import matchup_inputs
from prop_identity import validated_priced_qbs


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise ValueError("config is missing %s" % ", ".join(missing))
    names = [m["name"] for m in cfg["models"]]
    if not names or len(names) != len(set(names)):
        raise ValueError("model names must be nonempty and unique")
    seeds = cfg['seeds']
    if (any(type(seeds[k]) is not int for k in ('start', 'total', 'chunk'))
            or seeds['start'] < 0 or seeds['total'] < 1 or seeds['chunk'] < 1
            or type(cfg['concurrency']) is not int or cfg['concurrency'] < 1):
        raise ValueError('invalid seed plan or concurrency')
    for key in ('out_dir', 'db', 'snapshot_dir', 'source_repo'):
        cfg[key] = str(Path(cfg[key]).resolve())
    return cfg


def check_pins(cfg):
    """Refuse to run if a pinned input is missing or has changed."""
    for path in [cfg["db"]] + [p["path"] for p in cfg.get("pinned_files", [])]:
        if not Path(path).is_file():
            raise FileNotFoundError(path)
    for pin in cfg.get("pinned_files", []):
        if sha256(pin["path"]) != pin["sha256"]:
            raise ValueError("%s hash mismatch" % pin["path"])


def games_in_kickoff_order(snapshot_dir, game_glob):
    """[(kickoff key, game id, snapshot path)] for every game folder that has a prospective snapshot."""
    out = []
    for d in sorted(Path(snapshot_dir).glob(game_glob)):
        files = sorted(d.glob("prospective-*.json"))
        if not files:
            continue
        if len(files) != 1:
            raise ValueError(f"AMBIGUOUS_SNAPSHOT: {d}")
        payload = json.loads(files[0].read_text())
        sched = payload.get("pregame_snapshot", payload)["schedule"]
        out.append(((sched["gameday"], sched["gametime"]), d.name, files[0]))
    return sorted(out)


def plan_jobs(cfg, games, only=None):
    """One job per (game, model, seed chunk): (model, game id, snapshot path, seed start, seed count)."""
    seeds = cfg["seeds"]
    first, total, chunk = seeds["start"], seeds["total"], seeds["chunk"]
    jobs = []
    for _, game, path in games:
        if only and game not in only:
            continue
        for model in cfg["models"]:
            for start in range(first, first + total, chunk):
                jobs.append((model["name"], game, str(path), start, min(chunk, first + total - start)))
    return jobs


def build_command(cfg, model, snapshot, start, count, out):
    """The batch command for one chunk, run from the model's runtime tree."""
    cmd = [sys.executable, BATCH, "--snapshot-file", str(snapshot), "--db", cfg["db"]]
    for flag in cfg["shared_args"] + list(model.get("extra_args", [])):
        if flag.split("=", 1)[0] in CONTROLLED:
            raise ValueError("RUNNER_CONTROLLED_ARGUMENT: " + flag)
    cmd += cfg["shared_args"]
    cmd += ["--games", str(count), "--seed-start", str(start), "--out", str(out)]
    for blocker in cfg["blocker_fixes"]:
        cmd += ["--slc-blocker-fix", blocker]
    return cmd + list(model.get("extra_args", []))


def streak_file_for(snapshot_path, game):
    """The builder writes <game>.streak.json beside the game's snapshot. Every game uses its own file."""
    return Path(snapshot_path).parent / f"{game}.streak.json"


def check_streak_file(path, snap, game):
    """Refuse a streak file the runtime would reject, before any reference is built."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"STREAK_FILE_MISSING: {path}")
    context = (snap.get("model_reference") or {}).get("current_streak_context") or {}
    if snap["schedule"]["game_id"] != game or context.get("game_id") != game:
        raise ValueError(f"STREAK_FILE_GAME_MISMATCH: {path}")
    if sha256(path) != context.get("source_sha256"):
        raise ValueError(f"STREAK_FILE_NOT_PINNED_BY_SNAPSHOT: {path}")
    payload = json.loads(path.read_text())
    if payload.get("game_id") not in (None, game):
        raise ValueError(f"STREAK_FILE_GAME_MISMATCH: {path}")
    source_cutoff = payload.get("cutoff_utc") or payload.get("as_of_utc")
    if not source_cutoff or (pregame_snapshot.parse_as_of(source_cutoff)
                              > pregame_snapshot.parse_as_of(snap["as_of"])):
        raise ValueError(f"STREAK_FILE_CUTOFF_AFTER_SNAPSHOT: {path}")
    teams = {nfl_team_codes.to_pbp_team_code(team) for team in (payload.get("teams") or {})}
    needed = {nfl_team_codes.to_pbp_team_code(snap["schedule"][key]) for key in ("home_team", "away_team")}
    if not needed <= teams:
        raise ValueError(f"STREAK_FILE_TEAMS_MISSING: {path}: {sorted(needed - teams)}")


def build_batch_command(cfg, model, jobs_file, streak_file):
    """One command for every chunk of one model, run from its runtime tree: the reference loads once, then each chunk
    runs in a forked child. The game's own streak file is the only streak input."""
    for flag in cfg["shared_args"] + list(model.get("extra_args", [])):
        if flag.split("=", 1)[0] in CONTROLLED:
            raise ValueError("RUNNER_CONTROLLED_ARGUMENT: " + flag)
    cmd = [sys.executable, DRIVER, "--jobs", str(jobs_file), "--db", cfg["db"]] + cfg["shared_args"]
    cmd += ["--playcall-streak-file", str(streak_file)]
    for blocker in cfg["blocker_fixes"]:
        cmd += ["--slc-blocker-fix", blocker]
    return cmd + list(model.get("extra_args", []))


def runtime_paths(cfg, model):
    base = Path(cfg["out_dir"])
    return base / (model["name"] + "-metadata.git"), base / ("runtime-" + model["name"])


def ensure_runtime(cfg, model):
    """Materialize the exact pinned tree; refuse dirty or stale existing runtimes."""
    metadata, runtime = runtime_paths(cfg, model)
    source = cfg["source_repo"]
    commit = model["commit"]
    with GIT_LOCK:
        if not (metadata / "HEAD").is_file():
            if runtime.exists():
                raise ValueError(f"UNOWNED_RUNTIME: {runtime}")
            subprocess.run(["git", "init", "--bare", "-q", str(metadata)], check=True)
            objects = subprocess.check_output(
                ["git", "-C", source, "rev-parse", "--path-format=absolute", "--git-path", "objects"],
                text=True).strip()
            (metadata / "objects/info/alternates").write_text(objects + "\n")
            ref = "refs/heads/" + model["name"]
            subprocess.run(["git", "--git-dir=" + str(metadata), "update-ref", ref, commit], check=True)
            subprocess.run(["git", "--git-dir=" + str(metadata), "symbolic-ref", "HEAD", ref], check=True)
            runtime.mkdir()
            git = ["git", "--git-dir=" + str(metadata), "--work-tree=" + str(runtime)]
            subprocess.run(git + ["read-tree", "HEAD"], check=True)
            subprocess.run(git + ["checkout-index", "-a"], check=True)
        git = ["git", "--git-dir=" + str(metadata), "--work-tree=" + str(runtime)]
        if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != commit:
            raise ValueError(f"RUNTIME_PIN_MISMATCH: {model['name']}")
        if subprocess.check_output(git + ["status", "--porcelain", "--untracked-files=normal"], text=True).strip():
            raise ValueError(f"RUNTIME_DIRTY: {runtime}")
    return metadata, runtime


def run_model_batch(cfg, name, chunk_jobs, root):
    """Every chunk of one model on one game in one runtime process. Returns (job, result, error) for each chunk."""
    model = next(m for m in cfg["models"] if m["name"] == name)
    base = Path(cfg["out_dir"]) / root / name
    base.mkdir(parents=True, exist_ok=True)
    entries = []
    stop_file = Path(cfg["out_dir"]) / root / ".stop"
    for _, game, snapshot, start, count in chunk_jobs:
        out = base / ("%s-seed-%06d-%06d.json" % (game, start, start + count - 1))
        if any(path.exists() for path in (out, out.with_suffix(".seeds.jsonl"), out.with_suffix(".boxscores.jsonl"))):
            raise ValueError(f"EXISTING_OUTPUT_REFUSED: {out}")
        if sha256(snapshot) != cfg["snapshot_pins"][snapshot]["file_sha256"]:
            raise ValueError(f"SNAPSHOT_CHANGED_AFTER_PREFLIGHT: {snapshot}")
        pin = cfg["snapshot_pins"][snapshot]
        if sha256(pin["streak_file"]) != pin["streak_file_sha256"]:
            raise ValueError(f"STREAK_FILE_CHANGED_AFTER_PREFLIGHT: {pin['streak_file']}")
        entries.append({"snapshot": snapshot, "games": count, "seed_start": start, "out": str(out),
                        "game_id": game, "model_commit": model["commit"],
                        "snapshot_sha256": cfg["snapshot_pins"][snapshot]["snapshot_sha256"],
                        "snapshot_file_sha256": cfg["snapshot_pins"][snapshot]["file_sha256"],
                        "stop_file": str(stop_file)})
    jobs_file, log = base / f"{chunk_jobs[0][1]}.batch.jobs.json", base / f"{chunk_jobs[0][1]}.batch.log"
    with jobs_file.open("x") as handle:
        handle.write(json.dumps(entries, indent=1) + "\n")
    metadata, runtime = runtime_paths(cfg, model)
    completion = jobs_file.with_suffix(".completion.jsonl")
    if completion.exists() or log.exists():
        raise ValueError(f"EXISTING_OUTPUT_REFUSED: {completion} or {log}")
    with log.open("x") as handle:
        process = subprocess.run(build_batch_command(cfg, model, jobs_file, cfg["snapshot_pins"][chunk_jobs[0][2]]["streak_file"]), cwd=runtime,
                                 stdout=handle, stderr=subprocess.STDOUT,
                                 env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
                                      "GIT_DIR": str(metadata), "GIT_WORK_TREE": str(runtime)})
    # The journal, not free-form runtime logs, is the driver's completion contract.
    records = []
    protocol_error = None
    try:
        with completion.open() as handle:
            for line in handle:
                if not line.endswith("\n"):
                    raise ValueError("TRUNCATED_CHUNK_COMPLETION")
                record = json.loads(line)
                index = len(records)
                if index >= len(entries) or record.get("out") != entries[index]["out"]:
                    raise ValueError("UNEXPECTED_CHUNK_COMPLETION")
                if type(record.get("exit_code")) is not int or type(record.get("accepted")) is not bool:
                    raise ValueError("INVALID_CHUNK_COMPLETION")
                if record["accepted"] != (record["exit_code"] == 0):
                    raise ValueError("INCONSISTENT_CHUNK_COMPLETION")
                if records and not records[-1]["accepted"]:
                    raise ValueError("CHUNK_STARTED_AFTER_FAILURE")
                records.append(record)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        protocol_error = exc
    if process.returncode or protocol_error or len(records) != len(entries):
        stop_file.touch(exist_ok=True)
    outcomes = []
    for index, (job, entry) in enumerate(zip(chunk_jobs, entries)):
        _, game, snapshot, start, count = job
        out = entry["out"]
        try:
            if protocol_error:
                raise RuntimeError(f"CHUNK_COMPLETION_PROTOCOL_FAILED: {protocol_error}; see {log}")
            if index >= len(records):
                raise RuntimeError(f"NO_COMPLETION_RECORD: {out}; driver exit={process.returncode}; see {log}")
            record = records[index]
            if not record["accepted"]:
                raise RuntimeError(f"CHUNK_REJECTED: {out}: {record.get('error')}; see {log}")
            if process.returncode and len(records) == len(entries) and all(r["accepted"] for r in records):
                raise RuntimeError(f"DRIVER_EXIT_NONZERO: {process.returncode}; see {log}")
            if sha256(out) != record.get("report_sha256"):
                raise ValueError("CHUNK_REPORT_HASH_MISMATCH")
            report = json.loads(Path(out).read_text())
            valid = require_report(report, game, entry["snapshot_sha256"], model["commit"], start, count)
            result = {"model": name, "game_id": game, "seed_start": start, "games": count,
                      "valid_games": valid, "reported_valid_games": report["summary"].get("valid_full_games"),
                      "status": "completed", "out": out, "log": str(log), "bytes": Path(out).stat().st_size,
                      "completion_journal": str(completion), "report_sha256": record["report_sha256"],
                      "driver_returncode": process.returncode}
            outcomes.append((job, result, None))
        except Exception as exc:
            stop_file.touch(exist_ok=True)
            outcomes.append((job, None, exc))
    return outcomes


def main(argv=None):
    import runtime_provenance
    described = runtime_provenance.enforce()  # refuse a wrong interpreter or package set before any work
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("config")
    ap.add_argument("--only", nargs="*", help="game ids to run; default all games in the snapshot folder")
    ap.add_argument("--dry-run", action="store_true", help="check the pins and print the plan; run nothing")
    ap.add_argument("--evaluation-actuals", help="optional final gamebook/boxscore evidence JSON")
    ap.add_argument("--evaluation-markets", help="optional cutoff-pinned market quotes JSON")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    check_pins(cfg)
    games = games_in_kickoff_order(cfg["snapshot_dir"], cfg["game_glob"])
    cfg["seeds"]["chunk"] = min(cfg["seeds"]["chunk"], MAX_CHUNK)
    jobs = plan_jobs(cfg, games, a.only)
    if not jobs or (a.only and set(a.only) != {j[1] for j in jobs}):
        raise ValueError("NO_JOBS_OR_MISSING_SELECTED_GAME")
    if a.dry_run:
        print("games %d, models %d, jobs %d" % (len(games), len(cfg["models"]), len(jobs)))
        print(" ".join(build_batch_command(cfg, cfg["models"][0], Path(cfg["out_dir"]) / "example.jobs.json",
                                           Path(cfg["out_dir"]) / "example.streak.json"))
              if jobs else "no jobs")
        return
    base = Path(cfg["out_dir"])
    base.mkdir(parents=True, exist_ok=True)
    manifest_path = base / "manifest.json"
    # Freeze branch refs once, before any model process starts.
    for model in cfg["models"]:
        model["commit"] = subprocess.check_output(
            ["git", "-C", cfg["source_repo"], "rev-parse", model["ref"] + "^{commit}"],
            text=True).strip()
    cfg["snapshot_pins"] = {}
    for _, game, path, _, _ in jobs:
        if path in cfg["snapshot_pins"]:
            continue
        file_hash = sha256(path)
        snap = pregame_snapshot.load_frozen_snapshot(path)
        if (snap["schedule"]["game_id"] != game
                or (snap.get("evaluation") or {}).get("verified") is not True):
            raise ValueError(f"SNAPSHOT_IDENTITY_OR_EVIDENCE_INVALID: {path}")
        checks, resolved = roster_preflight.check(snap, validated_priced_qbs(snap))
        checks.append(roster_preflight.exclusions_applied(snap, resolved))
        if (snap.get("roster_resolution") or {}).get("content_hash") != resolved["content_hash"]:
            raise ValueError(f"SNAPSHOT_ROSTER_RESOLUTION_MISMATCH: {path}")
        failed = roster_preflight.failed(checks)
        if failed:
            raise ValueError(f"SNAPSHOT_ROSTER_PREFLIGHT_FAILED: {path}: {failed}")
        if sha256(path) != file_hash:
            raise ValueError(f"SNAPSHOT_CHANGED_DURING_PREFLIGHT: {path}")
        streak = streak_file_for(path, game)
        check_streak_file(streak, snap, game)
        for model in cfg["models"]:
            extra = model.get("extra_args", [])
            for flag, value in zip(extra, extra[1:]):
                if flag == "--participation-snap-counts":
                    matchup_inputs.assert_snap_counts_match(value, snap)
        cfg["snapshot_pins"][path] = {"file_sha256": file_hash, "snapshot_sha256": snap["snapshot_sha256"],
                                      "streak_file": str(streak), "streak_file_sha256": sha256(streak)}
    manifest = {"status": "preflight", "started_at_utc": now(), "config": a.config,
                "models": [{"name": m["name"], "commit": m["commit"]} for m in cfg["models"]],
                "job_count": len(jobs), "planned_jobs": [list(j) for j in jobs],
                "max_chunk": MAX_CHUNK, "snapshot_pins": cfg["snapshot_pins"],
                "pins": [{"path": p, "sha256": sha256(p)} for p in [cfg["db"]] + [
                    pin["path"] for pin in cfg.get("pinned_files", [])]],
                "smoke": [], "results": [], "failures": []}
    driver_pins = {path: sha256(path) for path in (DRIVER, str(Path(__file__).resolve()),
                    str(Path(__file__).resolve().with_name("batch_launch_gate.py")))}
    manifest["driver_pins"] = driver_pins
    manifest["runtime_provenance"] = runtime_provenance.provenance(
        described, engine_root=Path(__file__).resolve().parents[2],
        model_commits={m["name"]: m["commit"] for m in cfg["models"]},
        inputs={**{p["path"]: p["sha256"] for p in manifest["pins"]}, **driver_pins,
                **{p: pin["file_sha256"] for p, pin in cfg["snapshot_pins"].items()}})
    with manifest_path.open("x") as handle:
        handle.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")

    def save():
        tmp = manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        os.replace(tmp, manifest_path)

    def finish_evaluation(run_exit):
        # Preserve the simulation manifest as-is; reporting failure is distinct.
        import evaluate_runs
        argv = ["--manifest", str(manifest_path), "--out", str(base / "evaluation")]
        if a.evaluation_actuals:
            argv += ["--actuals", a.evaluation_actuals]
        if a.evaluation_markets:
            argv += ["--markets", a.evaluation_markets]
        try:
            evaluate_runs.main(argv)
            result = {"status": "complete", "path": str(base / "evaluation")}
        except Exception as exc:
            result = {"status": "failed", "error": repr(exc)}
            print(f"EVALUATION_FAILED: {exc}", file=sys.stderr, flush=True)
            run_exit = run_exit or 2
        with (base / "evaluation-status.json").open("x") as handle:
            json.dump(result, handle, indent=2)
            handle.write("\n")
        return run_exit

    try:
        for model in cfg["models"]:
            ensure_runtime(cfg, model)
    except Exception as exc:
        manifest["status"] = "blocked_by_runtime_preflight"
        manifest["failures"].append({"error": repr(exc)})
        save()
        return finish_evaluation(1)

    def collect(stage):
        def on_result(key, outcomes, error):
            if error is not None:
                manifest["failures"].append({"stage": stage, "model": key[0], "game_id": key[1], "error": repr(error)})
                print(f"FAILED {stage} {key}: {error}", file=sys.stderr, flush=True)
                save()
                return False
            accepted = True
            for job, result, failure in outcomes:
                if failure is not None:
                    manifest["failures"].append({"stage": stage, "job": list(job), "error": repr(failure)})
                    print(f"FAILED {stage} {job}: {failure}", file=sys.stderr, flush=True)
                    accepted = False
                else:
                    manifest[stage].append(result)
            save()
            return accepted
        return on_result

    def run_models(stage, stage_jobs, root):
        keys = list(dict.fromkeys((job[0], job[1]) for job in stage_jobs))
        stop = Path(cfg["out_dir"]) / root / ".stop"
        stop.parent.mkdir(parents=True, exist_ok=True)
        if stop.exists():
            raise ValueError(f"EXISTING_STOP_MARKER_REFUSED: {stop}")
        def worker(key):
            try:
                if any(sha256(p) != h for p, h in driver_pins.items()):
                    raise ValueError("DRIVER_CHANGED_AFTER_PREFLIGHT")
                return run_model_batch(cfg, key[0], [j for j in stage_jobs if (j[0], j[1]) == key], root)
            except BaseException:
                stop.touch(exist_ok=True)
                raise
        return run_stage(keys, worker, collect(stage), cfg["concurrency"])

    smoke = list(dict.fromkeys((name, game, snapshot, cfg["seeds"]["start"], 1)
                               for name, game, snapshot, _, _ in jobs))
    manifest["status"] = "smoke"
    save()
    if not run_models("smoke", smoke, "smoke"):
        manifest["status"] = "blocked_by_smoke_test"
        save()
        return finish_evaluation(1)
    manifest["status"] = "running"
    save()
    ok = run_models("results", jobs, "runs")
    manifest.update({"status": "complete" if ok else "aborted_invalid_chunk", "completed_at_utc": now()})
    save()
    return finish_evaluation(0 if ok else 1)


if __name__ == "__main__":
    raise SystemExit(main())
