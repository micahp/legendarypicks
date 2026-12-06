#!/usr/bin/env python3
"""Registry-backed SLC package build and offline simulation commands."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from slc_model_registry import MODELS, CURRENT_MODELS, AUTONOMOUS_MODELS, get_model
import simulate_portable_pack


def _env_path(name, *, required=True):
    value = os.environ.get(name)
    if not value and required:
        raise RuntimeError(f"BUILD_CONFIGURATION_MISSING: set {name}")
    return Path(value).resolve() if value else None


def _manifest(path):
    with zipfile.ZipFile(path) as archive:
        return json.loads(archive.read("manifest.json"))


def _index_path(models_dir):
    return models_dir / "registry.json"


def _snapshot_season(path):
    payload = json.loads(path.read_text())
    if "pregame_snapshot" in payload:
        payload = payload["pregame_snapshot"]
    return int(payload["schedule"]["season"])


def _check_python(model_id, spec, version_info=None):
    minimum = spec.get("minimum_python")
    if minimum is None:
        return
    current = tuple(version_info or sys.version_info[:2])
    required = tuple(minimum)
    if current < required:
        raise RuntimeError(
            "MODEL_PYTHON_VERSION_UNSUPPORTED: model={} requires Python {}.{}+, got {}.{}"
            .format(model_id, required[0], required[1], current[0], current[1]))


@contextmanager
def _build_source_root(spec, *, source_repo, scratch):
    """Use a clean explicit source checkout or materialize the immutable pin."""
    if source_repo is None:
        yield _env_path(spec["source_root_env"])
        return
    repo = Path(source_repo).resolve()
    git = ["git", "-C", str(repo)]
    commit = spec["code_commit"]
    try:
        subprocess.run(git + ["cat-file", "-e", commit + "^{commit}"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("MODEL_SOURCE_PIN_UNAVAILABLE: " + commit + "; fetch repository refs first") from exc
    # Materialize only one source tree at a time. Keep space for the pack and
    # other users of the target filesystem; the data host still owns its
    # artifact-size and memory budget.
    listing = subprocess.check_output(git + ["ls-tree", "-lr", commit], text=True)
    tracked = sum(int(parts[3]) for line in listing.splitlines()
                  if len(parts := line.split(None, 4)) >= 4 and parts[3].isdigit())
    if shutil.disk_usage(scratch).free < tracked + (1 << 30):
        raise RuntimeError("MODEL_SOURCE_DISK_HEADROOM_INSUFFICIENT")
    with tempfile.TemporaryDirectory(prefix="slc-source-", dir=scratch) as temp:
        root = Path(temp) / "checkout"
        subprocess.run(git + ["worktree", "add", "--detach", "--quiet", str(root), commit], check=True)
        try:
            yield root
        finally:
            # Remove only the temporary worktree created by this invocation.
            subprocess.run(git + ["worktree", "remove", "--force", str(root)], check=True)


def _file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _family_configs(paths):
    """Recover explicit input arguments, not the historical model policy."""
    models, databases, pins, provenance = {}, set(), {}, []
    for path in paths:
        path = Path(path).resolve(strict=True)
        raw = path.read_bytes()
        cfg = json.loads(raw)
        provenance.append({"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()})
        db = Path(cfg["db"])
        if not db.is_absolute():
            raise ValueError("FAMILY_CONFIG_RELATIVE_DATABASE: " + str(path))
        databases.add(str(db.resolve()))
        for pin in cfg.get("pinned_files", []):
            p = Path(pin["path"])
            if not p.is_absolute():
                raise ValueError("FAMILY_CONFIG_RELATIVE_PIN: " + str(p))
            key = str(p.resolve())
            if key in pins and pins[key] != pin["sha256"]:
                raise ValueError("FAMILY_CONFIG_CONFLICTING_PIN: " + key)
            pins[key] = pin["sha256"]
        for model in cfg["models"]:
            name = model["name"]
            if name in models:
                raise ValueError("FAMILY_CONFIG_DUPLICATE_MODEL: " + name)
            models[name] = list(cfg.get("shared_args", [])) + list(model.get("extra_args", []))
    if len(databases) != 1:
        raise ValueError("FAMILY_CONFIG_DATABASES_NOT_IDENTICAL")
    return models, Path(next(iter(databases))), pins, provenance


def _config_option(tokens, flag):
    values = []
    for i, token in enumerate(tokens):
        if token == flag:
            if i + 1 == len(tokens) or tokens[i + 1].startswith("--"):
                raise ValueError("FAMILY_CONFIG_VALUE_MISSING: " + flag)
            values.append(tokens[i + 1])
        elif token.startswith(flag + "="):
            values.append(token.split("=", 1)[1])
    if len(set(values)) > 1:
        raise ValueError("FAMILY_CONFIG_CONFLICTING_OPTION: " + flag)
    return values[0] if values else None


def _resolve_export_inputs(model_id, spec, snapshot, *, family_models=None, pins=None):
    errors, forwarded, artifacts = [], [], {}
    name = "v2_frozen" if spec["family"] == "v2" else spec["family"]
    tokens = (family_models or {}).get(model_id, (family_models or {}).get(name, []))
    pins = pins or {}
    payload = json.loads(snapshot.read_text())
    snap = payload.get("pregame_snapshot", payload)
    for item in spec.get("build_inputs", []):
        flag, env = item["flag"], item["env"]
        try:
            value = _config_option(tokens, flag)
            configured = os.environ.get(env)
            if flag == "--playcall-streak-file":
                value = configured or str(snapshot.parent / (snap["schedule"]["game_id"] + ".streak.json"))
                from slc_family_runner import check_streak_file
                check_streak_file(value, snap, snap["schedule"]["game_id"])
            elif configured:
                if value and value != configured:
                    raise ValueError("ENV_CONFLICTS_WITH_SAVED_CONFIG")
                value = configured
            if not value:
                raise ValueError("MISSING_EXPLICIT_SETTING")
            if item.get("kind") == "value":
                if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
                    raise ValueError("INVALID_SHA256_SETTING")
            else:
                path = Path(value)
                if family_models is not None and not path.is_absolute():
                    raise ValueError("RELATIVE_ARTIFACT_PATH_REQUIRES_ABSOLUTE_SETTING")
                path = path.resolve(strict=True)
                if not path.is_file():
                    raise ValueError("NOT_A_FILE")
                value = str(path)
                digest = _file_sha256(path)
                if value in pins and digest != pins[value]:
                    raise ValueError("SAVED_CONFIG_ARTIFACT_HASH_MISMATCH")
                if flag == "--participation-snap-counts":
                    from matchup_inputs import assert_snap_counts_match
                    assert_snap_counts_match(path, snap)
                artifacts[flag] = {"path": value, "sha256": digest,
                                   "matched_saved_pin": value in pins}
            forwarded.extend([flag, value])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append({"flag": flag, "setting": env, "error": str(exc)})
    options = dict(zip(forwarded[::2], forwarded[1::2]))
    for flag, value in options.items():
        if flag.endswith("-sha256") and flag[:-7] in artifacts:
            if artifacts[flag[:-7]]["sha256"] != value:
                errors.append({"flag": flag, "error": "ARTIFACT_SHA256_MISMATCH"})
    return forwarded, artifacts, errors


def build(args):
    if args.all:
        unsupported = [model_id for model_id, spec in MODELS.items() if not spec["build_supported"]]
        if unsupported:
            raise RuntimeError("BUILD_ALL_INCOMPLETE: no packages built; unsupported models: "
                               + ", ".join(unsupported))
        selected = list(MODELS)
    elif getattr(args, "current", False):
        selected = list(CURRENT_MODELS)
    else:
        selected = [args.model]
        if not get_model(args.model)["build_supported"]:
            raise RuntimeError("MODEL_BUILD_NOT_IMPLEMENTED: " + args.model)

    snapshot = _env_path("SLC_GAME_SNAPSHOT", required=not args.snapshot)
    if args.snapshot:
        snapshot = args.snapshot.resolve()
    if not snapshot.is_file():
        raise RuntimeError(f"GAME_SNAPSHOT_NOT_FOUND: {snapshot}")
    configs = getattr(args, "family_config", [])
    family_models, pins, config_provenance = None, {}, []
    if configs:
        family_models, database, pins, config_provenance = _family_configs(configs)
        configured_db = _env_path("SLC_SOURCE_DB", required=False)
        if configured_db is not None and configured_db != database:
            raise ValueError("SOURCE_DB_CONFLICTS_WITH_SAVED_CONFIG")
    else:
        database = _env_path("SLC_SOURCE_DB")
    if not database.is_file():
        raise FileNotFoundError(database)
    if str(database) in pins and _file_sha256(database) != pins[str(database)]:
        raise ValueError("SOURCE_DB_HASH_MISMATCH")
    plans = {}
    for model_id in selected:
        flags, artifacts, errors = _resolve_export_inputs(
            model_id, get_model(model_id), snapshot, family_models=family_models, pins=pins)
        plans[model_id] = {"arguments": flags, "artifacts": artifacts, "errors": errors}
    if getattr(args, "check_inputs", False):
        print(json.dumps({"snapshot": str(snapshot), "database": str(database),
                          "family_configs": config_provenance, "models": plans}, indent=2, sort_keys=True))
        return int(any(p["errors"] for p in plans.values()))
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    index_path = _index_path(output)
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        index = {"schema": "lp-slc-installed-models-1", "packages": []}
    entries = {(entry["model_id"], entry["training_season"]): entry for entry in index["packages"]}
    build_season = _snapshot_season(snapshot)

    built = []
    failures = {}
    for model_id in selected:
        try:
            spec = get_model(model_id)
            _check_python(model_id, spec)
            if (model_id, build_season) in entries:
                raise FileExistsError(f"model package is already registered: {(model_id, build_season)}")
            source_repo = getattr(args, "source_repo", None)
            if source_repo is None and getattr(args, "current", False) and not os.environ.get(spec["source_root_env"]):
                source_repo = HERE.parents[1]
            with tempfile.TemporaryDirectory(prefix="slc-pack-smoke-") as temp:
                pack_path = output / (model_id + "--season-" + str(build_season) + ".slcpkg")
                forwarded = [
                    "--snapshot-file", str(snapshot), "--db", str(database),
                    "--slc-profile", spec["profile"],
                ]
                plan = plans[model_id]
                if plan["errors"]:
                    raise RuntimeError("MODEL_INPUTS_BLOCKED: " + json.dumps(plan["errors"], sort_keys=True))
                for artifact in plan["artifacts"].values():
                    if _file_sha256(artifact["path"]) != artifact["sha256"]:
                        raise ValueError("MODEL_INPUT_CHANGED_AFTER_PREFLIGHT: " + artifact["path"])
                forwarded.extend(plan["arguments"])
                forwarded.extend(spec.get("build_args", []))
                forwarded += ["--games", "1", "--seed-start", "300001",
                              "--out", str(Path(temp) / "build-smoke.json")]
                with _build_source_root(spec, source_repo=source_repo, scratch=output) as source_root:
                    subprocess.run([
                        sys.executable, str(HERE / "compile_portable_pack.py"),
                        "--engine-root", str(source_root), "--model-id", model_id,
                        "--out", str(pack_path), "--", *forwarded,
                    ], check=True)
            manifest = _manifest(pack_path)
            key = (model_id, build_season)
            lock = Path(str(pack_path) + ".sha256")
            digest = lock.read_text().split()[0]
            entry = {
                "model_id": model_id,
                "training_season": build_season,
                "build_game_id": manifest["game_id"],
                "package": pack_path.name,
                "sha256": digest,
                "code_commit": manifest["model_code_commit"],
                "reference_sha256": manifest["reference_sha256"],
                "snapshot_sha256": manifest["snapshot_sha256"],
                "rules_policy": manifest["rules_policy"],
                "enabled_layers": manifest["enabled_layers"],
                "experimental_flags": manifest["experimental_flags"],
                "training_cutoff": manifest["training_cutoff"],
                "build_input_artifacts": plans[model_id]["artifacts"],
                "source_family_configs": config_provenance,
                "artifact_hashes": {
                    "package_sha256": digest,
                    "payload_sha256": manifest["payload_sha256"],
                    "engine_files_sha256": manifest["engine_files_sha256"],
                },
            }
            index["packages"].append(entry)
            entries[key] = entry
            # Commit each successful immutable package to the registry before
            # attempting another family. A later smoke failure cannot hide it.
            temp_index = index_path.with_name(index_path.name + ".tmp")
            temp_index.write_text(json.dumps(index, sort_keys=True, indent=2) + "\n")
            os.replace(temp_index, index_path)
            built.append(model_id)
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
            if not getattr(args, "current", False):
                raise
            failures[model_id] = str(exc)
            print(f"BUILD_BLOCKED {model_id}: {exc}", file=sys.stderr, flush=True)
    print(f"registered {len(built)} package(s) in {index_path}")
    if failures:
        print("CURRENT_BUILD_INCOMPLETE: " + json.dumps(failures, sort_keys=True), file=sys.stderr)
        return 1
    return 0


def simulate(args):
    models_dir = args.models_dir.resolve()
    snapshot = args.snapshot or _env_path("SLC_GAME_SNAPSHOT", required=False)
    if not snapshot:
        raise RuntimeError("RUNTIME_SNAPSHOT_REQUIRED: pass --snapshot or set SLC_GAME_SNAPSHOT")
    if not snapshot.is_file():
        raise RuntimeError(f"RUNTIME_SNAPSHOT_NOT_FOUND: {snapshot}")
    season = _snapshot_season(snapshot)
    index = json.loads(_index_path(models_dir).read_text())
    canonical = args.model
    entries = [entry for entry in index["packages"]
               if entry["model_id"] == canonical and entry["training_season"] == season]
    if len(entries) != 1:
        raise RuntimeError(f"MODEL_PACKAGE_NOT_FOUND: model={canonical} training_season={season}")
    entry = entries[0]
    pack = models_dir / entry["package"]
    digest_state = hashlib.sha256()
    with pack.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest_state.update(chunk)
    digest = digest_state.hexdigest()
    if digest != entry["sha256"]:
        raise RuntimeError("MODEL_PACKAGE_HASH_MISMATCH")
    run_args = [
        "--model", canonical, "--game", args.game,
        "--snapshot", str(snapshot.resolve()),
        "--pack", str(pack), "--pack-sha256", digest,
        "--games", str(args.seeds), "--seed-start", str(args.seed_start),
        "--workers", str(args.workers),
        "--out", str(args.out.resolve()),
    ]
    run_args.append("--with-player-lines" if args.with_player_lines else "--no-player-lines")
    if args.records_out:
        run_args += ["--records-out", str(args.records_out.resolve())]
    return simulate_portable_pack.main(run_args)


def autonomous(args):
    """Materialize the exact LP and Gridiron sources; delegate to the existing
    fail-closed runner. This is source execution, not a DB-free portable pack."""
    spec = AUTONOMOUS_MODELS[args.model]
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"immutable autonomous output already exists: {output}")
    if args.preflight_only and args.games != 1:
        raise ValueError("--preflight-only cannot request a batch")
    # No default ratings or source data from a mutable engine checkout.
    forwarded = []
    for name in ("snapshot", "db", "participation_field", "participation_snap_counts",
                 "playbook_dir", "playbook_manifest", "rating_profile"):
        value = getattr(args, name).resolve(strict=True)
        if name == "playbook_dir":
            if not value.is_dir():
                raise ValueError("AUTONOMOUS_INPUT_NOT_DIRECTORY: " + name)
        elif not value.is_file():
            raise ValueError("AUTONOMOUS_INPUT_NOT_FILE: " + name)
        forwarded.extend(["--" + name.replace("_", "-"), str(value)])
    for name in ("participation_sha256", "participation_snap_counts_sha256"):
        value = getattr(args, name)
        if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("AUTONOMOUS_INPUT_SHA256_INVALID: " + name)
        forwarded.extend(["--" + name.replace("_", "-"), value])
    if args.game_id:
        forwarded.extend(["--game-id", args.game_id])
    forwarded.extend(["--seed", str(args.seed), "--games", str(args.games),
                      "--participation-entry-current", "--no-exact-legal-placement",
                      "--output", str(output)])
    if args.preflight_only:
        forwarded.append("--preflight-only")
    output.parent.mkdir(parents=True, exist_ok=True)
    with _build_source_root(spec, source_repo=args.source_repo, scratch=output.parent) as lp:
        with _build_source_root({"code_commit": spec["gridiron_commit"]},
                                source_repo=args.gridiron_repo, scratch=output.parent) as gridiron:
            return subprocess.run([sys.executable, str(lp / spec["entrypoint"]),
                                   "--engine-root", str(gridiron), *forwarded]).returncode


def repack(args):
    from portable_model_pack import repack_shared_pool
    result = repack_shared_pool(args.pack, args.out, expected_sha256=args.pack_sha256,
                                expected_code_commit=args.code_commit)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def main(argv=None):
    import runtime_provenance
    runtime_provenance.enforce()  # refuse a wrong interpreter or package set before any work
    parser = argparse.ArgumentParser(prog="slc")
    commands = parser.add_subparsers(dest="command", required=True)
    pack_cmd = commands.add_parser("pack")
    pack_ops = pack_cmd.add_subparsers(dest="pack_command", required=True)
    build_cmd = pack_ops.add_parser("build")
    selection = build_cmd.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--current", action="store_true", help="canonical reconciled campaign; each build still requires its smoke gate")
    selection.add_argument("--model", choices=tuple(MODELS), default="v1")
    build_cmd.add_argument("--snapshot", type=Path)
    build_cmd.add_argument("--family-config", type=Path, action="append", default=[],
                           help="recover explicit input settings from saved source-run JSON; repeat per family")
    build_cmd.add_argument("--check-inputs", action="store_true",
                           help="report every required setting without compiling or writing packages")
    build_cmd.add_argument("--source-repo", type=Path,
                           help="materialize exact registered source commits from one local Git repository")
    build_cmd.add_argument("--out-dir", type=Path, default=Path(os.environ.get("SLC_MODELS_DIR", "models")))
    build_cmd.set_defaults(func=build)
    repack_cmd = pack_ops.add_parser("repack-shared-pool",
                                     help="convert one immutable legacy package; no model refit")
    repack_cmd.add_argument("--pack", type=Path, required=True)
    repack_cmd.add_argument("--pack-sha256", required=True)
    repack_cmd.add_argument("--code-commit", required=True)
    repack_cmd.add_argument("--out", type=Path, required=True)
    repack_cmd.set_defaults(func=repack)

    sim_cmd = commands.add_parser("simulate")
    sim_cmd.add_argument("--model", required=True, choices=tuple(MODELS))
    sim_cmd.add_argument("--game", required=True)
    sim_cmd.add_argument("--snapshot", type=Path,
                         help="hash-pinned pregame roster/injury snapshot for this game")
    sim_cmd.add_argument("--seeds", type=int, required=True)
    sim_cmd.add_argument("--seed-start", type=int, default=0)
    sim_cmd.add_argument("--workers", type=int, default=1,
                         help="Linux seed workers sharing one loaded model")
    sim_cmd.add_argument("--models-dir", type=Path, default=Path(os.environ.get("SLC_MODELS_DIR", "models")))
    sim_cmd.add_argument("--out", type=Path, default=Path("slc-results.json"))
    sim_cmd.add_argument("--with-player-lines", dest="with_player_lines", action="store_true", default=True,
                         help="retain player box stats for each seed (the default)")
    sim_cmd.add_argument("--no-player-lines", dest="with_player_lines", action="store_false")
    sim_cmd.add_argument("--records-out", type=Path,
                         help="write full per-seed records for exact legacy parity comparison")
    sim_cmd.set_defaults(func=simulate)
    auto_cmd = commands.add_parser("autonomous", help="run a pinned autonomous model from source")
    auto_cmd.add_argument("--model", choices=tuple(AUTONOMOUS_MODELS), default="v1-complete")
    auto_cmd.add_argument("--source-repo", type=Path, default=HERE.parents[1])
    auto_cmd.add_argument("--gridiron-repo", type=Path, required=True)
    for name in ("snapshot", "db", "participation-field", "participation-snap-counts",
                 "playbook-dir", "playbook-manifest", "rating-profile", "output"):
        auto_cmd.add_argument("--" + name, type=Path, required=True)
    auto_cmd.add_argument("--participation-sha256", required=True)
    auto_cmd.add_argument("--participation-snap-counts-sha256", required=True)
    auto_cmd.add_argument("--game-id")
    auto_cmd.add_argument("--seed", type=int, default=300001)
    auto_cmd.add_argument("--games", type=int, default=1)
    auto_cmd.add_argument("--preflight-only", action="store_true")
    auto_cmd.set_defaults(func=autonomous)
    args = parser.parse_args(argv)
    if getattr(args, "games", 1) < 1 or getattr(args, "seed", 0) < 0:
        parser.error("games must be positive and seed nonnegative")
    if getattr(args, "seeds", 1) < 1 or getattr(args, "seed_start", 0) < 0:
        parser.error("seeds must be positive and seed-start nonnegative")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
