#!/usr/bin/env python3
"""Consume cutoff READY markers; prepare inputs separately and run each model.

The default engine runs one game-independent pack per model and season, which reads no database: the data host
exports the current season once per slate day and prepares each game's input files. --engine source runs the
installed model commit against the frozen database instead.

One host-local invocation, protected by flock. A timer can invoke it repeatedly.
No service activation, production writes, replacement seeds or forecast promotion.
"""
import argparse
from datetime import datetime, timezone, timedelta
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
from slc_model_registry import CURRENT_MODELS, MODELS
from slc_score_sources import sha256, stamp, acquire_named


def now():
    return datetime.now(timezone.utc)


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        tmp = Path(handle.name)
    os.replace(tmp, path)


def ready_markers(root, *, clock, include_past=False):
    """Choose newest verified READY per game; never treat a slate preview as final."""
    selected = {}
    errors = []
    for marker in sorted(root.glob("week-*/snapshots/automatic/*/attempt-*/READY-*.json")):
        try:
            if marker.parent.parent.name.startswith("slate-"):
                continue
            record = json.loads(marker.read_text())
            if record.get("snapshot_verified") is not True or record.get("membership_source") != "official-current":
                raise ValueError("UNVERIFIED_READY_MARKER")
            path = Path(record["snapshot"]).resolve(strict=True)
            game = record["game_id"]
            if path.parent != marker.parent.resolve() or path.name != game + ".json" or marker.name != "READY-" + game + ".json":
                raise ValueError("READY_MARKER_PATH_MISMATCH")
            from pregame_snapshot import load_frozen_snapshot
            snap = load_frozen_snapshot(str(path))
            if snap["schedule"]["game_id"] != game or (snap.get("evaluation") or {}).get("verified") is not True:
                raise ValueError("READY_SNAPSHOT_IDENTITY_MISMATCH")
            cutoff = stamp(record["target_cutoff_utc"])
            as_of = stamp(snap["as_of"])
            kickoff = stamp(snap["schedule"]["scheduled_kickoff_utc"])
            if (as_of != stamp(record["as_of"]) or cutoff != kickoff - timedelta(minutes=90)
                    # The cutoff snapshot timer captures in T-105..T-90 (run_cutoff_snapshots.py); accept that window.
                    or not cutoff - timedelta(minutes=15) <= as_of <= cutoff):
                raise ValueError("READY_CAPTURE_NOT_FINAL_WINDOW")
            if clock < cutoff or (clock >= kickoff and not include_past):
                continue
            manifest = json.loads((path.parent / "manifest.json").read_text())
            if not any(g["game_id"] == game and g["snapshot_sha256"] == snap["snapshot_sha256"] for g in manifest["games"]):
                raise ValueError("READY_SNAPSHOT_MANIFEST_MISMATCH")
            old = selected.get(game)
            if old is None or stamp(old[1]["as_of"]) < as_of:
                selected[game] = (path, snap)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({"marker": str(marker), "error": str(exc)})
    return sorted(selected.values(), key=lambda item: item[1]["schedule"]["scheduled_kickoff_utc"]), errors


def freeze_db(source, folder):
    """One consistent read-only SQLite backup; never silently replace a frozen DB."""
    path = folder / "source.sqlite"
    pin = folder / "database.json"
    if pin.is_file():
        evidence = json.loads(pin.read_text())
        if str(source.resolve()) != evidence["source"] or sha256(path) != evidence["sha256"]:
            raise ValueError("SCHEDULED_DB_IDENTITY_MISMATCH")
        return path
    if path.exists():
        raise ValueError("UNREGISTERED_FROZEN_DB")
    started = now().isoformat()
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        candidate = Path(tmp) / "source.sqlite"
        with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as src:
            with sqlite3.connect(candidate) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise ValueError("FROZEN_DB_CORRUPT")
        digest = sha256(candidate)
        os.link(candidate, path)
    atomic_json(pin, {"source": str(source.resolve()), "sha256": digest,
                      "capture_started_utc": started, "capture_finished_utc": now().isoformat()})
    return path


def kicker_input(snapshot, snap):
    game = snap["schedule"]["game_id"]
    path = snapshot.parent / (game + ".kicker-table.json")
    data = json.loads(path.read_text())
    built = data["built_for_snapshot"]
    if (game not in built["game_ids"] or int(built["season"]) != int(snap["schedule"]["season"])
            or int(built["week"]) != int(snap["schedule"]["week"])):
        raise ValueError("KICKER_TABLE_TARGET_MISMATCH")
    return path


def snap_counts_input(snap, folder, cache):
    """Acquire publisher Parquets once per digest and derive previous-week inputs using existing loader."""
    from matchup_inputs import assert_snap_counts_match
    import snap_update
    import pyarrow.parquet as pq
    season, week = int(snap["schedule"]["season"]), int(snap["schedule"]["week"])
    path = folder / f"participation-snap-counts-{season}-through-{week-1}.json"
    if path.exists():
        assert_snap_counts_match(path, snap)
        return path
    releases = []
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        raw = Path(temp)
        for tag, name in (("weekly_rosters", f"roster_weekly_{season}.parquet"),
                          ("snap_counts", f"snap_counts_{season}.parquet")):
            source, meta = acquire_named(tag, name, cache)
            releases.append(meta)
            out = raw / tag / name
            out.parent.mkdir()
            # Filter before the existing loader builds identity mappings.
            pq.write_table(pq.read_table(source, filters=[("week", "<", week)]), out)
        players, meta = acquire_named("players", "players.csv", cache)
        releases.append(meta)
        data = snap_update.load_published(raw, season, players)
    data["through_week"] = week - 1
    data["source_releases"] = releases
    data["source_scope"] = ("retrospective_source_revision" if any(
        stamp(item["available_at_utc"]) > stamp(snap["as_of"]) for item in releases) else "cutoff_available")
    # Check before publishing; wrong week, missing teams or bye gaps remain visible.
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        candidate = Path(temp) / path.name
        atomic_json(candidate, data)
        assert_snap_counts_match(candidate, snap)
        os.link(candidate, path)
    return path


def execute(cmd, env, log):
    with log.open("a") as stream:
        stream.write("\n" + now().isoformat() + " " + json.dumps(cmd) + "\n")
        stream.flush()
        return subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                              cwd=HERE.parents[1]).returncode


def admit_game(args, snapshot, snap):
    game = snap["schedule"]["game_id"]
    folder = args.out / game / sha256(snapshot)
    folder.mkdir(parents=True, exist_ok=True)
    status_path = folder / "status.json"
    plan = {"execution": "source-v1" if args.engine == "source" else "pack-v1", "snapshot": str(snapshot), "snapshot_sha256": sha256(snapshot),
            "models": {m: MODELS[m]["code_commit"] for m in args.models},
            "seeds": args.seeds, "seed_start": args.seed_start, "workers": args.workers}
    if status_path.is_file():
        status = json.loads(status_path.read_text())
        if status["plan"] != plan:
            raise ValueError("SCHEDULED_PLAN_CHANGED: use separate campaign output")
    else:
        status = {"plan": plan, "models": {m: {"status": "queued"} for m in args.models},
                  "admitted_utc": now().isoformat()}
        atomic_json(status_path, status)
    return folder, status


def source_run_completed(path, inputs, model, snap, args):
    """Only accept an exact complete source run, including crash recovery."""
    try:
        manifest = json.loads(path.read_text())
        if (manifest.get("schema") != "lp-slc-source-batch-1"
                or manifest.get("status") != "completed" or manifest.get("model") != model
                or manifest.get("code_commit") != MODELS[model]["code_commit"]
                or manifest.get("game_id") != snap["schedule"]["game_id"]
                or manifest.get("snapshot_sha256") != snap["snapshot_sha256"]
                or manifest.get("seed_start") != args.seed_start
                or manifest.get("requested_seeds") != args.seeds or manifest.get("valid_seeds") != args.seeds
                or manifest.get("inputs") != str(inputs.resolve()) or manifest.get("inputs_sha256") != sha256(inputs)
                or manifest.get("forecast_eligible") is not False):
            return False
        jobs = json.loads((path.parent / "jobs.json").read_text())
        chunks = manifest["chunks"]
        if not jobs or len(jobs) != len(chunks) or jobs[0]["games"] != 1:
            return False
        next_seed = args.seed_start
        for job, chunk in zip(jobs, chunks):
            report = Path(job["out"])
            if (job["seed_start"] != next_seed or type(job["games"]) is not int or not 1 <= job["games"] <= 25
                    or report.parent.resolve() != path.parent.resolve() or chunk.get("out") != str(report)
                    or chunk.get("accepted") is not True or chunk.get("exit_code") != 0
                    or chunk.get("report_sha256") != sha256(report)
                    or chunk.get("boxscores_sha256") != sha256(report.with_suffix(".boxscores.jsonl"))
                    or chunk.get("ledger_sha256") != sha256(report.with_suffix(".seeds.jsonl"))):
                return False
            next_seed += job["games"]
        return next_seed == args.seed_start + args.seeds
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return False


PACK_CHUNK = 25


def pack_jobs(args):
    """The first seed is the smoke; the rest run in chunks of at most PACK_CHUNK, as the source batch does."""
    plan = [(args.seed_start, 1)]
    end = args.seed_start + args.seeds
    plan += [(start, min(PACK_CHUNK, end - start)) for start in range(args.seed_start + 1, end, PACK_CHUNK)]
    return plan


def pack_run_completed(path, inputs, model, snap, args):
    """Only accept an exact complete pack batch: every planned chunk present, hashed and fully valid."""
    try:
        manifest = json.loads(path.read_text())
        if (manifest.get("schema") != "lp-slc-pack-batch-1" or manifest.get("status") != "completed"
                or manifest.get("model") != model or manifest.get("game_id") != snap["schedule"]["game_id"]
                or manifest.get("snapshot_sha256") != snap["snapshot_sha256"]
                or manifest.get("inputs_sha256") != sha256(inputs)
                or [(c["seed_start"], c["games"]) for c in manifest["chunks"]] != pack_jobs(args)):
            return False
        for chunk in manifest["chunks"]:
            report = Path(chunk["out"])
            if (report.parent.resolve() != path.parent.resolve() or chunk.get("accepted") is not True
                    or chunk.get("report_sha256") != sha256(report)):
                return False
        return True
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return False


def season_data(shared, db, season):
    """One current-season export per slate day, next to that day's frozen database."""
    import export_season_data
    path = shared / f"season-{int(season)}.sqlite"
    with (shared / ".freeze.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not path.is_file():
            export_season_data.export(db, season, path)
    return path


def ensure_pack(args, model, snapshot, snap, env, execute_cmd, log):
    """Build the model's pack for this season once; every later game of the season reuses it."""
    packs = args.packs
    packs.mkdir(parents=True, exist_ok=True)
    season = int(snap["schedule"]["season"])

    def registered():
        index = packs / "registry.json"
        if not index.is_file():
            return False
        return any(e["model_id"] == model and int(e["training_season"]) == season
                   for e in json.loads(index.read_text())["packages"])
    with (packs / ".build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if registered():
            return 0
        cmd = [sys.executable, str(HERE / "slc_cli.py"), "pack", "build", "--current", "--current-model", model,
               "--snapshot", str(snapshot), "--source-repo", str(HERE.parents[1]),
               "--artifact-dir", str(snapshot.parent), "--cache-dir", str(args.out / "cache"),
               "--score-source-policy", "latest", "--out-dir", str(packs)]
        rc = execute_cmd(cmd, env, log)
        return rc if rc else (0 if registered() else 1)


def remote_files(args, model, snapshot, inputs, data):
    """Every file a pack run reads, at its own absolute path; the run host keeps the same paths."""
    pinned = json.loads(inputs.read_text())["artifacts"]
    files = [snapshot, inputs, data, Path(str(data) + ".json"), args.packs / "registry.json"]
    files += [Path(pinned[flag]["path"]) for flag in ("--participation-snap-counts", "--playcall-fg-kicker",
                                                      "--season-score-file") if flag in pinned]
    for entry in json.loads((args.packs / "registry.json").read_text())["packages"]:
        if entry["model_id"] == model:
            files += [args.packs / entry["package"], args.packs / (entry["package"] + ".sha256")]
    return files


def remote_command(args, cmd, env):
    """The same slc_cli command, run over SSH from the run host's checkout with its own interpreter."""
    import shlex
    remote_cli = args.remote_repo + "/scripts/nfl_sequence/slc_cli.py"
    names = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")
    line = " ".join(f"{name}={shlex.quote(env[name])}" for name in names if name in env)
    line += " " + shlex.join([args.remote_python, remote_cli, *cmd[2:]])
    return ["ssh", "-o", "BatchMode=yes", args.run_host, "cd " + shlex.quote(args.remote_repo) + " && " + line]


def check_run_host(args):
    """Refuse a run host whose checkout is not this exact commit with no local changes."""
    local = subprocess.check_output(["git", "-C", str(HERE.parents[1]), "rev-parse", "HEAD"], text=True).strip()
    remote = subprocess.check_output(
        ["ssh", "-o", "BatchMode=yes", args.run_host,
         f"git -C {args.remote_repo} rev-parse HEAD && git -C {args.remote_repo} status --porcelain"],
        text=True).split("\n")
    if remote[0] != local or any(line.strip() for line in remote[1:]):
        raise RuntimeError(f"RUN_HOST_CODE_MISMATCH: local {local} run host {remote[0]}")


def run_pack(args, model, snapshot, snap, inputs, data, run, env, execute_cmd, log):
    """Smoke seed first, then the chunks; stop at the first chunk that is not fully valid.

    With --run-host the chunks run there: the inputs are copied to the same absolute paths first,
    and each chunk's report is copied back before it is checked."""
    run.mkdir(parents=True)
    run_host = getattr(args, "run_host", None)
    if run_host:
        if not getattr(args, "run_host_checked", False):  # once per invocation, before anything is copied
            try:
                check_run_host(args)
            except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
                with log.open("a") as stream:
                    stream.write(str(exc) + "\n")
                return 1
            args.run_host_checked = True
        rc = execute_cmd(["rsync", "-aR", *map(str, remote_files(args, model, snapshot, inputs, data)),
                          run_host + ":/"], env, log)
        if rc:
            return rc
    manifest_path = run / f"manifest.{model}.json"
    manifest = {"schema": "lp-slc-pack-batch-1", "model": model, "game_id": snap["schedule"]["game_id"],
                "code_commit": MODELS[model]["code_commit"], "snapshot_sha256": snap["snapshot_sha256"],
                "inputs": str(inputs), "inputs_sha256": sha256(inputs), "season_data": str(data),
                "season_data_sha256": sha256(data), "seed_start": args.seed_start, "requested_seeds": args.seeds,
                "forecast_eligible": False, "status": "running", "chunks": []}
    atomic_json(manifest_path, manifest)
    for start, count in pack_jobs(args):
        out = run / ("seed-%06d-%06d.json" % (start, start + count - 1))
        cmd = [sys.executable, str(HERE / "slc_cli.py"), "simulate", "--model", model,
               "--game", snap["schedule"]["game_id"], "--snapshot", str(snapshot),
               "--seeds", str(count), "--seed-start", str(start), "--models-dir", str(args.packs),
               "--inputs", str(inputs), "--season-data", str(data), "--export-boxscores", "--out", str(out)]
        if run_host:
            rc = execute_cmd(["ssh", "-o", "BatchMode=yes", run_host, "mkdir -p " + str(run)], env, log)
            rc = rc or execute_cmd(remote_command(args, cmd, env), env, log)
            # Copy the report back even when the run failed: a chunk with an invalid seed still writes one,
            # and its evidence belongs here. The chunk is judged below from what came back.
            pulled = execute_cmd(["rsync", "-a", f"{run_host}:{out}", str(out)], env, log)
            rc = rc or pulled
        else:
            rc = execute_cmd(cmd, env, log)
        chunk = {"seed_start": start, "games": count, "out": str(out), "exit_code": rc, "accepted": False}
        if rc == 0 and out.is_file():
            report = json.loads(out.read_text())
            valid = report["summary"]["valid_full_games"]
            chunk.update(report_sha256=sha256(out), valid_games=valid, run_class=report.get("run_class"),
                         accepted=report.get("run_status") == "complete" and valid == count)
        manifest["chunks"].append(chunk)
        atomic_json(manifest_path, manifest)
        if not chunk["accepted"]:
            manifest["status"] = "failed"
            atomic_json(manifest_path, manifest)
            return 1
    manifest["status"] = "completed"
    atomic_json(manifest_path, manifest)
    return 0


def process_game(args, snapshot, snap, *, execute_cmd=execute, only_models=None):
    game = snap["schedule"]["game_id"]
    folder, status = admit_game(args, snapshot, snap)
    status_path = folder / "status.json"
    models = args.models if only_models is None else only_models
    state = status["models"]
    if all(state.get(m, {}).get("status") == "completed" for m in models):
        return status
    # One frozen copy per slate day, made at the first game's run. Every later game that day has a later cutoff,
    # so the copy holds nothing after its own cutoff; a copy per game would take 5 GB each.
    day = snap["schedule"]["gameday"]  # the published slate date
    shared = args.out / "frozen-db" / day
    shared.mkdir(parents=True, exist_ok=True)
    with (shared / ".freeze.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        db = freeze_db(args.db, shared)
    if not (folder / "database.json").is_file():
        atomic_json(folder / "database.json", {"shared_frozen_db": str(db),
                                               **json.loads((shared / "database.json").read_text())})
    env = dict(os.environ, SLC_SOURCE_DB=str(db), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    # Do not inherit stale artifact overrides from a previous week's shell.
    for model in models:
        for item in MODELS[model]["build_inputs"]:
            env.pop(item["env"], None)
    cache = args.out / "cache"
    cache.mkdir(exist_ok=True)
    sources = cache / "model-sources"
    for model in models:
        row = state.setdefault(model, {})
        if row.get("status") in ("completed", "failed_batch", "interrupted_batch"):
            continue
        run = folder / "results" / model
        inputs = folder / "inputs" / (model + ".json")
        manifest = run / f"manifest.{model}.json"
        completed = source_run_completed if args.engine == "source" else pack_run_completed
        if manifest.is_file() or row.get("status") == "running" or run.exists():
            # Never rerun seeds automatically after execution may have started.
            row["status"] = ("completed" if completed(manifest, inputs, model, snap, args)
                             else "interrupted_batch")
            atomic_json(status_path, status)
            continue
        local_env = dict(env)
        try:
            if MODELS[model]["family"] == "v2":
                counts = snap_counts_input(snap, folder, cache / "nflverse")
                local_env.update(SLC_V2_SNAP_COUNTS=str(counts), SLC_V2_SNAP_COUNTS_SHA256=sha256(counts))
            cmd = [sys.executable, str(HERE / "slc_cli.py"), "prepare", "--model", model,
                   "--models-dir", str(sources), "--snapshot", str(snapshot), "--db", str(db),
                   "--cache-dir", str(cache), "--artifact-dir", str(snapshot.parent), "--out", str(inputs)]
            row.update(status="preparing_inputs", prepare_attempts=row.get("prepare_attempts", 0) + 1)
            atomic_json(status_path, status)
            rc = execute_cmd(cmd, local_env, folder / (model + ".inputs.log"))
            if rc:
                row.update(status="blocked_input", returncode=rc)
                atomic_json(status_path, status)
                continue
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            row.update(status="blocked_input", error=str(exc))
            atomic_json(status_path, status)
            continue
        if args.engine == "pack":
            try:
                data = season_data(shared, db, snap["schedule"]["season"])
            except (OSError, ValueError, sqlite3.Error) as exc:
                row.update(status="blocked_input", error="SEASON_DATA_EXPORT_FAILED: " + str(exc))
                atomic_json(status_path, status)
                continue
            row.update(status="building_pack")
            atomic_json(status_path, status)
            rc = ensure_pack(args, model, snapshot, snap, local_env, execute_cmd, folder / (model + ".pack-build.log"))
            if rc:
                row.update(status="blocked_input", error="PACK_BUILD_FAILED", returncode=rc)
                atomic_json(status_path, status)
                continue
        row.update(status="running", started_utc=now().isoformat())
        atomic_json(status_path, status)
        if args.engine == "source":
            cmd = [sys.executable, str(HERE / "slc_cli.py"), "run",
                   "--models-dir", str(sources), "--inputs", str(inputs),
                   "--seeds", str(args.seeds), "--seed-start", str(args.seed_start), "--out", str(run)]
            rc = execute_cmd(cmd, local_env, folder / (model + ".run.log"))
        else:
            rc = run_pack(args, model, snapshot, snap, inputs, data, run, local_env, execute_cmd,
                          folder / (model + ".run.log"))
        finished = now()
        row.update(status="completed" if rc == 0 and completed(manifest, inputs, model, snap, args)
                   else "failed_batch", returncode=rc, manifest=str(manifest), finished_utc=finished.isoformat(),
                   completed_before_kickoff=(finished < stamp(snap["schedule"]["scheduled_kickoff_utc"])
                                             if "scheduled_kickoff_utc" in snap["schedule"] else False))
        atomic_json(status_path, status)
    return status


def evaluate_game(folder, status, snap):
    """Write the family manifest and the evaluate_runs artifacts once every model of a game has finished.

    Each model's source batch manifest becomes one block of results in the family format that evaluate_runs reads.
    A model that failed keeps its planned seeds and is listed as a failure; its missing seeds are not zero."""
    terminal = ("completed", "failed_batch", "interrupted_batch", "blocked_input")
    rows = status["models"]
    if (folder / "evaluation-status.json").exists() or any(r.get("status") not in terminal for r in rows.values()):
        return None
    game = snap["schedule"]["game_id"]
    plan = status["plan"]
    manifest = {"schema": "lp-slc-scheduled-family-1", "game_id": game,
                "models": [{"name": m, "commit": c} for m, c in plan["models"].items()],
                "snapshot_pins": {game: {"snapshot_sha256": snap["snapshot_sha256"],
                                         "snapshot_file_sha256": plan["snapshot_sha256"]}},
                "planned_jobs": [], "results": [], "failures": []}
    for model in plan["models"]:
        row = rows[model]
        run = folder / "results" / model
        jobs_path = run / "jobs.json"
        batch_path = run / ("manifest." + model + ".json")
        pack = batch_path.is_file() and json.loads(batch_path.read_text()).get("schema") == "lp-slc-pack-batch-1"
        if row.get("status") != "completed" or not (pack or jobs_path.is_file()):
            start, count = plan["seed_start"], plan["seeds"]
            manifest["planned_jobs"].append([model, game, plan["snapshot"], start, count])
            manifest["failures"].append({"model": model, "status": row.get("status"),
                                         "error": row.get("error") or row.get("returncode")})
            continue
        source = json.loads(batch_path.read_text())
        # A pack batch records each chunk's plan in the chunk itself; a source batch keeps it in jobs.json.
        jobs = source["chunks"] if pack else json.loads(jobs_path.read_text())
        for job, chunk in zip(jobs, source["chunks"]):
            if chunk.get("accepted") is not True or chunk.get("out") != job["out"]:
                raise ValueError("SOURCE_CHUNK_NOT_ACCEPTED: " + job["out"])
            manifest["planned_jobs"].append([model, game, plan["snapshot"], job["seed_start"], job["games"]])
            manifest["results"].append({"status": "completed", "model": model, "game_id": game,
                                        "seed_start": job["seed_start"], "games": job["games"], "out": job["out"],
                                        "report_sha256": chunk["report_sha256"],
                                        # A strict source chunk is accepted only when every seed is a valid game.
                                        "valid_games": job["games"]})
    manifest["job_count"] = len(manifest["planned_jobs"])
    manifest["status"] = "complete" if not manifest["failures"] else "partial"
    manifest_path = folder / "family-manifest.json"
    atomic_json(manifest_path, manifest)
    import evaluate_runs
    try:
        evaluate_runs.main(["--manifest", str(manifest_path), "--out", str(folder / "evaluation")])
        result = {"status": "complete", "path": str(folder / "evaluation"), "family_status": manifest["status"]}
    except Exception as exc:
        result = {"status": "failed", "error": repr(exc), "family_status": manifest["status"]}
    atomic_json(folder / "evaluation-status.json", result)
    return result


def main(argv=None):
    import runtime_provenance
    runtime_provenance.enforce()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=Path, required=True, help="existing cutoff capture root")
    ap.add_argument("--db", type=Path, required=True, help="authorized data-host SQLite source")
    ap.add_argument("--out", type=Path, required=True, help="durable automation results")
    ap.add_argument("--seeds", type=int, required=True)
    ap.add_argument("--seed-start", type=int, default=300001)
    ap.add_argument("--workers", type=int, default=1, help="source driver currently supports one worker")
    ap.add_argument("--models", nargs="+", choices=CURRENT_MODELS, default=list(CURRENT_MODELS))
    ap.add_argument("--include-past", action="store_true", help="explicitly process past verified captures as replay")
    ap.add_argument("--engine", choices=("pack", "source"), default="pack",
                    help="pack (default): game-independent packs, no database at run time; source: the model commit on the DB")
    ap.add_argument("--packs", type=Path, help="pack registry folder; default <out>/packs")
    ap.add_argument("--run-host", help="SSH host that runs the packs (no database there); default this host")
    ap.add_argument("--remote-repo", default="/root/lp-slc-runner",
                    help="run host checkout; must be this exact commit with no local changes")
    ap.add_argument("--remote-python", default="/root/envs/lp-py312/bin/python")
    args = ap.parse_args(argv)
    if args.seeds < 1 or args.workers < 1 or args.seed_start < 0 or len(set(args.models)) != len(args.models):
        ap.error("positive seeds/workers, nonnegative start and unique models required")
    if args.workers != 1:
        ap.error("source driver currently supports --workers 1; no silent fallback to package builds")
    if not args.runs.is_dir() or not args.db.is_file():
        ap.error("capture root and source database must exist")
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    args.packs = (args.packs or args.out / "packs").resolve()
    if args.run_host and args.engine != "pack":
        ap.error("--run-host runs packs; the source engine needs the database on this host")
    with (args.out / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("SLC_SCHEDULER_ALREADY_RUNNING")
            return 0
        clock = now()
        matches, errors = ready_markers(args.runs, clock=clock, include_past=True)
        results, admitted = {}, []
        for snapshot, snap in matches:
            game = snap["schedule"]["game_id"]
            status_path = args.out / game / sha256(snapshot) / "status.json"
            if stamp(snap["schedule"]["scheduled_kickoff_utc"]) <= clock and not (args.include_past or status_path.is_file()):
                continue
            try:
                _, results[game] = admit_game(args, snapshot, snap)
                admitted.append((snapshot, snap))
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                errors.append({"game": game, "error": str(exc)})
        # Admit every ready matchup first, then interleave by model so a slow
        # family does not starve the rest of the slate. Already-admitted games
        # continue after kickoff, with actual execution timing recorded.
        installed_commits = set()
        sources = args.out / "cache" / "model-sources"
        sources.mkdir(parents=True, exist_ok=True)
        for model in args.models:
            if not any(results[snap["schedule"]["game_id"]]["models"][model]["status"]
                       not in ("completed", "failed_batch", "interrupted_batch") for _, snap in admitted):
                continue
            commit = MODELS[model]["code_commit"]
            if commit not in installed_commits:
                cmd = [sys.executable, str(HERE / "slc_cli.py"), "install", "--model", model,
                       "--models-dir", str(sources), "--source-repo", str(HERE.parents[1])]
                try:
                    if execute(cmd, dict(os.environ), sources / (commit + ".install.log")):
                        raise RuntimeError("MODEL_INSTALL_FAILED")
                    installed_commits.add(commit)
                except (OSError, ValueError, RuntimeError) as exc:
                    errors.append({"model": model, "error": str(exc)})
                    continue
            for snapshot, snap in admitted:
                game = snap["schedule"]["game_id"]
                try:
                    results[game] = process_game(args, snapshot, snap, only_models=[model])
                except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                    errors.append({"game": game, "model": model, "error": str(exc)})
        for snapshot, snap in admitted:
            game = snap["schedule"]["game_id"]
            try:
                evaluation = evaluate_game(args.out / game / sha256(snapshot), results[game], snap)
                if evaluation and evaluation["status"] != "complete":
                    errors.append({"game": game, "evaluation": evaluation})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                errors.append({"game": game, "evaluation_error": str(exc)})
        incomplete = any(any(v.get("status") != "completed" for v in result["models"].values())
                         for result in results.values())
        atomic_json(args.out / "latest-status.json", {"checked_at": now().isoformat(), "games": results, "errors": errors})
        return int(bool(errors) or incomplete)


if __name__ == "__main__":
    raise SystemExit(main())
