#!/usr/bin/env python3
"""Registry-backed SLC source execution and optional portable export."""
from __future__ import annotations

import argparse
from datetime import datetime
from contextlib import contextmanager
import hashlib
import fcntl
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
sys.path.insert(1, str(HERE.parents[1]))  # matchup_inputs imports the `scripts` package

from slc_model_registry import MODELS, CURRENT_MODELS, SOURCE_EXECUTION_MODELS, AUTONOMOUS_MODELS, get_model, PARTICIPATION_FIELD_ASSET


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
        root = _env_path(spec["source_root_env"])
        git = ["git", "-C", str(root)]
        if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != spec["code_commit"]:
            raise ValueError("MODEL_REGISTRY_CODE_COMMIT_MISMATCH")
        if subprocess.check_output(git + ["status", "--porcelain", "--untracked-files=all"], text=True).strip():
            raise ValueError("DIRTY_MODEL_CODE")
        yield root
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


# Source-owned artifacts must come from the exact model checkout, never the
# moving coordinator tree. Reject ambiguous names instead of choosing newest.
_SOURCE_NAMES = {
    "--playcall-artifact": "SLC-PLAYCALL-ARTIFACT-v1.json",
    "--slc-penalty-model": "slc-v17-penalty-fit-2026-11-13/model.json",
    "--slc-penalty-manifest": "slc-v17-penalty-fit-2026-11-13/fit-manifest.json",
    "--slc-penalty-source-manifest": "slc-v17-penalty-fit-2026-11-13/source-manifest.json",
}
# Previously admitted V2 field bytes (TNF original run manifest). Select
# by content, not by confusing similarly named decay/holdout exports.
_V2_FIELD_SHA256 = PARTICIPATION_FIELD_ASSET["sha256"]
_V2_FILE_NAMES = {
    "--playcall-fg-kicker": ("*kicker-table*.json", "*kicker_table*.json"),
    "--participation-snap-counts": ("participation-snap-counts*.json", "snap_counts*.json"),
    "--participation-field": ("participation-field-v4.json",),
}


def _source_artifact(root, flag, expected=None):
    if root is None:
        return None
    base = root / "docs" / "research"
    if flag == "--participation-field":
        fields = base / "participation-model-2026-11-02" / "outputs"
        matches = [p for p in fields.glob("field_v4*.json")
                   if p.is_file() and _file_sha256(p) == (expected or _V2_FIELD_SHA256)]
        return min(matches) if matches else None
    if flag in _SOURCE_NAMES:
        path = base / _SOURCE_NAMES[flag]
        if path.is_file() and (not expected or _file_sha256(path) == expected):
            return path
    return None


def _kicker_match(path, snap):
    """Compare only model-relevant fit and the exact two team assignments.
    A current matchup-scoped table outranks a generic weekly table.
    """
    from scripts import nfl_team_codes
    from slc_score_sources import stamp
    data = json.loads(path.read_text())
    schedule = snap["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    teams = {nfl_team_codes.to_nflverse_team_code(schedule[key]) for key in ("home_team", "away_team")}
    if data.get("schema") != "kicker-fg-v1" or not data["fit_seasons"] or max(map(int, data["fit_seasons"])) >= season:
        raise ValueError("KICKER_TABLE_FIT_CUTOFF_INVALID")
    scope = data.get("built_for_snapshot")
    priority = 0
    if scope:
        if (int(scope["season"]) != season or int(scope["week"]) != week
                or schedule["game_id"] not in scope["game_ids"]):
            raise ValueError("KICKER_TABLE_WRONG_MATCHUP")
        priority = 2 if scope["game_ids"] == [schedule["game_id"]] else 1
    assigned = {}
    for s, w, team, pid in data["assignments"]:
        if int(s) != season or int(w) != week:
            continue
        team = nfl_team_codes.to_nflverse_team_code(team)
        if team in teams:
            if not pid or team in assigned:
                raise ValueError("KICKER_TABLE_DUPLICATE_OR_EMPTY_ASSIGNMENT")
            assigned[team] = pid
    if set(assigned) != teams:
        raise ValueError("KICKER_TABLE_MISSING_TARGET_TEAMS")
    for row in data.get("rows_detail", []):
        team = nfl_team_codes.to_nflverse_team_code(row["team"])
        if team in assigned:
            ev = row.get("evidence") or {}
            if row["gsis_id"] != assigned[team] or ev.get("listed_out") is True:
                raise ValueError("KICKER_TABLE_ASSIGNMENT_EVIDENCE_CONFLICT")
            if ev.get("cutoff_utc") and snap.get("as_of") and stamp(ev["cutoff_utc"]) > stamp(snap["as_of"]):
                raise ValueError("KICKER_TABLE_AFTER_SNAPSHOT")
    for side in ("home", "away"):
        roster = (snap.get("rosters") or {}).get(side, {})
        team = nfl_team_codes.to_nflverse_team_code(schedule[side + "_team"])
        pid = assigned[team]
        members = (roster.get("membership") or {}).get("players") or []
        if members:
            matching = [m for m in members if m.get("gsis_id") == pid]
            if matching and not any(m.get("status") in ("ACT", "DEV") for m in matching):
                raise ValueError("KICKER_TABLE_ROSTER_STATUS_CONFLICT")
            if not matching:
                resolved = (snap.get("roster_resolution") or {}).get(side, {}).get("players", [])
                if not any(p.get("gsis_id") == pid and p.get("official_eligible") is True for p in resolved):
                    raise ValueError("KICKER_TABLE_PLAYER_NOT_IN_FROZEN_ROSTER")
        if any(p.get("gsis_id") == pid and p.get("report_status") == "Out"
               for p in (roster.get("injury_report") or {}).get("players", [])):
            raise ValueError("KICKER_TABLE_PLAYER_OUT")
    # Other matchups' assignment rows and descriptive metadata do not change
    # KickerTable.kicker/offset for this game. Preserve the full fitted table.
    semantic = {"fit_seasons": sorted(map(int, data["fit_seasons"])), "sigma": data["sigma"],
                "recency": data["recency"], "kickers": data["kickers"], "assignments": assigned}
    return priority, json.dumps(semantic, sort_keys=True)


def _local_artifact(flag, saved, roots, expected, *, snapshot=None):
    # A historical materialization belongs to its original DB; use the
    # classifier-aware cache builder rather than guessing a file by basename.
    if flag == "--slc-materialized-history":
        return None
    patterns = ((Path(saved).name,) if saved else ()) + _V2_FILE_NAMES.get(flag, ())
    if not patterns:
        return None
    matches = {p.resolve() for root in roots for pattern in patterns
               for p in root.rglob(pattern) if p.is_file()}
    if expected:
        matches = {p for p in matches if _file_sha256(p) == expected}
    if flag == "--playcall-fg-kicker" and snapshot is not None and matches and not expected:
        candidates, rejected = [], []
        for path in sorted(matches):
            try:
                priority, semantic = _kicker_match(path, snapshot)
                candidates.append((priority, semantic, path))
            except (OSError, ValueError, KeyError, TypeError) as exc:
                rejected.append(str(path) + ": " + str(exc))
        if not candidates:
            raise ValueError("NO_MATCHUP_VALID_KICKER_TABLE: " + "; ".join(rejected))
        best = max(row[0] for row in candidates)
        candidates = [row for row in candidates if row[0] == best]
        if len({row[1] for row in candidates}) != 1:
            raise ValueError("CONFLICTING_MATCHUP_KICKER_TABLES: " + str([str(row[2]) for row in candidates]))
        return min(row[2] for row in candidates)
    if flag == "--participation-snap-counts" and snapshot is not None:
        # Search directories can include many weeks. Filter by the target
        # before judging ambiguity, not after choosing an arbitrary file.
        from matchup_inputs import assert_snap_counts_match
        valid, rejected = set(), []
        for path in sorted(matches):
            try:
                assert_snap_counts_match(path, snapshot)
                valid.add(path)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                rejected.append(str(exc))
        if not valid and rejected:
            raise ValueError("NO_MATCHUP_VALID_SNAP_COUNTS: " + "; ".join(rejected))
        matches = valid
    if len(matches) > 1:
        digests = {_file_sha256(p) for p in matches}
        if len(digests) != 1:
            raise ValueError("AMBIGUOUS_LOCAL_ARTIFACT: " + str(sorted(map(str, matches))))
    return min(matches) if matches else None


def _history_artifact(root, database, cache):
    # Match the pinned builder's conservative database identity: identical
    # bytes on a relocated inode are not an interchangeable SQLite artifact.
    # Its loader also independently rechecks the metadata at execution time.
    directory = root / "scripts" / "nfl_sequence"
    key = hashlib.sha256()
    db = Path(database).resolve(strict=True)
    key.update(str(db).encode())
    for suffix in ("", "-wal", "-journal"):
        try:
            stat = Path(str(db) + suffix).stat()
        except FileNotFoundError:
            key.update(repr((suffix, None)).encode())
            continue
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
        if suffix != "-wal" or stat.st_size:
            identity += (stat.st_ctime_ns,)
        key.update(repr((suffix, identity)).encode())
    for name in ("slc_materialized_history.py", "e0_single_play.py", "e1_drive.py",
                 "reference_build_cache.py"):
        key.update(_file_sha256(directory / name).encode())
    path = cache / ("slc-history-" + key.hexdigest() + ".sqlite")
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(directory / "slc_materialized_history.py"),
                        "build", "--db", str(database), "--out", str(path)],
                       cwd=root, check=True)
    return path


def _score_release(roots, snapshot, root, database, *, cache=None, allow_revised=False):
    """Select an explicitly timestamped release; never infer availability from mtime."""
    if root is None or database is None:
        return None
    snap = json.loads(snapshot.read_text())
    snap = snap.get("pregame_snapshot", snap)
    cutoff = datetime.fromisoformat(snap["as_of"].replace("Z", "+00:00"))
    candidates = []
    if cache is not None:
        roots = tuple(roots) + (cache,)
    for manifest in {p.resolve() for directory in roots
                     for pattern in ("*score*manifest*.json", "*score-source*.json")
                     for p in directory.rglob(pattern) if p.is_file()}:
        try:
            data = json.loads(manifest.read_text())
            available = datetime.fromisoformat(data["available_at_utc"].replace("Z", "+00:00"))
            path = (manifest.parent / data["path"]).resolve()
            if (available.tzinfo is not None and (allow_revised or available <= cutoff)
                    and path.suffix == ".parquet" and path.is_file() and _file_sha256(path) == data["sha256"]):
                candidates.append((available, manifest, path))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    # Oracle's existing coverage gate checks the selected exact engine and cutoff.
    failures = []
    def validate(manifest, path):
        with tempfile.TemporaryDirectory(prefix="slc-score-check-") as temp:
            output = Path(temp) / "checked.json"
            result = subprocess.run([sys.executable, str(HERE.parents[1] / "backend" / "oracle.py"),
                                     "--db", str(database), "--update-score-source", str(snapshot),
                                     "--model-source", str(root), "--score-manifest", str(manifest),
                                     "--out", str(output)] + (["--allow-revised-score-source"] if allow_revised else []),
                                    capture_output=True, text=True)
            if result.returncode == 0:
                checked = json.loads(output.read_text())
                checked["source_manifest"] = json.loads(manifest.read_text())
                return path, checked
            failures.append(str(manifest) + ": " + result.stderr[-1000:])
    for _, manifest, path in sorted(candidates, reverse=True):
        selected = validate(manifest, path)
        if selected:
            return selected
    if cache is not None:
        from slc_score_sources import acquire
        manifest = acquire(int(snap["schedule"]["season"]), cache,
                           cutoff=None if allow_revised else cutoff)
        data = json.loads(manifest.read_text())
        selected = validate(manifest, (manifest.parent / data["path"]).resolve())
        if selected:
            return selected
    if failures:
        raise ValueError("NO_USABLE_SCORE_RELEASE: " + "; ".join(failures))
    return None


def _resolve_export_inputs(model_id, spec, snapshot, *, family_models=None, pins=None,
                           source_root=None, artifact_dirs=(), database=None, history_cache=None,
                           score_cache=None, allow_revised_scores=False):
    errors, forwarded, artifacts = [], [], {}
    name = "v2_frozen" if spec["family"] == "v2" else spec["family"]
    tokens = (family_models or {}).get(model_id, (family_models or {}).get(name, []))
    # Model-owned code (season layers, history loader) runs from the model folder, not the commit top.
    engine = None if source_root is None else source_root / spec.get("source_subdir", "")
    pins = pins or {}
    payload = json.loads(snapshot.read_text())
    snap = payload.get("pregame_snapshot", payload)
    items = spec.get("build_inputs", [])
    hash_settings = {i["flag"][:-7]: i["env"] for i in items if i["flag"].endswith("-sha256")}
    for item in items:
        flag, env = item["flag"], item["env"]
        try:
            static = spec.get("static_assets", {}).get(flag.removesuffix("-sha256"))
            if score_cache is not None and static:
                if flag.endswith("-sha256"):
                    forwarded.extend([flag, artifacts[flag[:-7]]["sha256"]])
                    continue
                if source_root is None:
                    raise ValueError("STATIC_ASSET_REQUIRES_PINNED_SOURCE")
                path = engine / static["path"]
                if _file_sha256(path) != static["sha256"]:
                    raise ValueError("REGISTERED_STATIC_ASSET_HASH_MISMATCH: " + static["id"])
                artifacts[flag] = {"path": str(path), "sha256": static["sha256"],
                                   "asset_id": static["id"], "source_relative_path": static["path"],
                                   "source_commit": spec["code_commit"], "matched_saved_pin": False}
                forwarded.extend([flag, str(path)])
                continue
            if score_cache is not None and flag in ("--playcall-fg-kicker", "--playcall-fg-kicker-sha256"):
                if flag.endswith("-sha256"):
                    forwarded.extend([flag, artifacts["--playcall-fg-kicker"]["sha256"]])
                    continue
                from kicker_snapshot_input import derive
                path = derive(snapshot, score_cache.parent / "derived-kickers")
                artifacts[flag] = {"path": str(path), "sha256": _file_sha256(path),
                                   "matched_saved_pin": False, "source": "sealed_roster_resolution.PK"}
                forwarded.extend([flag, str(path)])
                continue
            if score_cache is not None and flag in ("--season-score-file", "--season-score-file-sha256"):
                # Current campaign data selection is independent of stale saved
                # family configs. Strict pin reproduction remains the old path.
                if flag.endswith("-sha256"):
                    if "--season-score-file" in artifacts:
                        forwarded.extend([flag, artifacts["--season-score-file"]["sha256"]])
                    else:
                        raise ValueError("SCORE_SOURCE_NOT_RESOLVED")
                    continue
                release = _score_release(artifact_dirs, snapshot, engine, database,
                                         cache=score_cache, allow_revised=allow_revised_scores)
                if release is None:
                    raise ValueError("NO_USABLE_SCORE_RELEASE")
                path, evidence = release
                artifacts[flag] = {"path": str(path), "sha256": evidence["season_score_file_sha256"],
                                   "matched_saved_pin": False, "score_source_evidence": evidence}
                forwarded.extend([flag, str(path)])
                continue
            saved = _config_option(tokens, flag)
            value = saved
            configured = os.environ.get(env)
            saved_pin = pins.get(str(Path(saved).resolve())) if saved and item.get("kind") != "value" and Path(saved).is_absolute() else None
            paired_hash = _config_option(tokens, flag + "-sha256") if flag in hash_settings else None
            explicit_hash = os.environ.get(hash_settings.get(flag, "")) if flag in hash_settings else None
            identities = {h for h in (saved_pin, paired_hash, explicit_hash) if h}
            if len(identities) > 1:
                raise ValueError("CONFLICTING_ARTIFACT_HASH_SETTINGS")
            expected = next(iter(identities), None)
            if flag == "--participation-field" and not expected:
                expected = _V2_FIELD_SHA256
            source_owned = False
            score_evidence = None
            if flag == "--playcall-streak-file":
                filename = snap["schedule"]["game_id"] + ".streak.json"
                value = configured or str(snapshot.parent / filename)
                from slc_family_runner import check_streak_file
                if not configured and not Path(value).is_file():
                    streak_pin = (snap.get("model_reference") or {}).get("current_streak_context", {}).get("source_sha256")
                    if streak_pin:
                        candidate = _local_artifact(flag, filename, artifact_dirs, streak_pin)
                        if candidate:
                            value = str(candidate)
                check_streak_file(value, snap, snap["schedule"]["game_id"])
            elif item.get("kind") == "value":
                if configured and saved and configured != saved:
                    raise ValueError("ENV_CONFLICTS_WITH_SAVED_CONFIG_HASH")
                value = configured or saved
                if not value and flag.endswith("-sha256"):
                    value = artifacts.get(flag[:-7], {}).get("sha256")
            else:
                if configured:
                    # A relocated copy is accepted only when its saved identity
                    # can be checked; a new explicit input must omit the old config.
                    if saved and Path(saved).resolve() != Path(configured).resolve() and not expected:
                        old = Path(saved)
                        if not old.is_absolute() and source_root is not None:
                            old = (source_root / old).resolve()
                            if not old.is_relative_to(source_root.resolve()):
                                raise ValueError("RELATIVE_ARTIFACT_ESCAPES_PINNED_SOURCE")
                        if old.is_file():
                            expected = _file_sha256(old)
                        else:
                            source = _source_artifact(source_root, flag)
                            if source is None:
                                raise ValueError("UNVERIFIABLE_ARTIFACT_RELOCATION")
                            expected = _file_sha256(source)
                    value = configured
                elif saved and Path(saved).is_absolute() and Path(saved).is_file():
                    value = saved
                else:
                    value = None
                    if saved and not Path(saved).is_absolute() and source_root is not None:
                        candidate = (source_root / saved).resolve()
                        if candidate.is_relative_to(source_root.resolve()) and candidate.is_file():
                            value = str(candidate)
                            source_owned = True
                    if not value and source_root is not None:
                        candidate = _source_artifact(source_root, flag, expected)
                        if candidate:
                            value = str(candidate)
                            source_owned = True
                    if not value:
                        candidate = _local_artifact(flag, saved, artifact_dirs, expected, snapshot=snap)
                        if candidate:
                            value = str(candidate)
                    if not value and flag == "--slc-materialized-history" and history_cache is not None:
                        value = str(_history_artifact(engine, database, history_cache))
                        # Generated from the exact target DB and pinned classifier,
                        # not a relocation of an earlier materialization.
                        expected = None
                    if not value and flag == "--season-score-file":
                        release = _score_release(artifact_dirs, snapshot, engine, database)
                        if release:
                            value, score_evidence = str(release[0]), release[1]
                            expected = score_evidence["season_score_file_sha256"]
                if value and flag == "--season-score-file" and not expected:
                    raise ValueError("SCORE_RELEASE_REQUIRES_PIN_OR_CUTOFF_MANIFEST")
                if not value and flag == "--season-score-file" and source_root is not None:
                    raise ValueError("NO_CUTOFF_VALID_SCORE_RELEASE: expected a pinned file or a local release manifest with path, sha256 and available_at_utc")
                if value and saved and Path(saved).is_absolute() and Path(saved).resolve() != Path(value).resolve() and not expected and not source_owned and flag != "--slc-materialized-history":
                    raise ValueError("UNVERIFIABLE_ARTIFACT_RELOCATION")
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
                if (value in pins and digest != pins[value]) or (expected and digest != expected):
                    raise ValueError("SAVED_CONFIG_ARTIFACT_HASH_MISMATCH")
                if flag == "--playcall-fg-kicker" and score_cache is not None:
                    _kicker_match(path, snap)
                if flag == "--participation-snap-counts":
                    from matchup_inputs import assert_snap_counts_match, snap_count_expectations
                    assert_snap_counts_match(path, snap)
                    bye_evidence = snap_count_expectations(snap)
                artifacts[flag] = {"path": value, "sha256": digest,
                                   "matched_saved_pin": bool(value in pins or saved_pin == digest)}
                if flag == "--participation-snap-counts" and bye_evidence:
                    artifacts[flag]["expected_last_week"] = bye_evidence
                if source_owned:
                    artifacts[flag]["source_relative_path"] = str(path.relative_to(source_root.resolve()))
                    artifacts[flag]["source_commit"] = spec.get("code_commit")
                if score_evidence is not None:
                    artifacts[flag]["score_source_evidence"] = score_evidence
            forwarded.extend([flag, value])
        except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
            errors.append({"flag": flag, "setting": env, "error": str(exc)})
    options = dict(zip(forwarded[::2], forwarded[1::2]))
    for flag, value in options.items():
        if flag.endswith("-sha256") and flag[:-7] in artifacts:
            if artifacts[flag[:-7]]["sha256"] != value:
                errors.append({"flag": flag, "error": "ARTIFACT_SHA256_MISMATCH"})
    return forwarded, artifacts, errors


def _registered_package_matches(entry, spec, snapshot, output, snapshot_file_hash, database_hash, artifacts):
    """A resumed campaign may only reuse the exact registered build inputs."""
    snap = json.loads(snapshot.read_text())
    snap = snap.get("pregame_snapshot", snap)
    if (entry.get("code_commit") != spec["code_commit"]
            or entry.get("build_game_id") != snap["schedule"]["game_id"]
            or entry.get("build_snapshot_file_sha256") != snapshot_file_hash
            or entry.get("build_source_db_sha256") != database_hash):
        raise ValueError("REGISTERED_PACKAGE_INPUT_MISMATCH: use a separate output registry for different inputs; preserve existing package")
    if ({flag: value["sha256"] for flag, value in entry.get("build_input_artifacts", {}).items()}
            != {flag: value["sha256"] for flag, value in artifacts.items()}):
        raise ValueError("REGISTERED_PACKAGE_ARTIFACT_MISMATCH")
    pack = output / entry["package"]
    if pack.parent != output or not pack.is_file():
        raise ValueError("REGISTERED_PACKAGE_MISSING_OR_INVALID_PATH")
    digest = _file_sha256(pack)
    lock = Path(str(pack) + ".sha256")
    if (digest != entry["sha256"] or not lock.is_file()
            or lock.read_text().split() != [digest, pack.name]):
        raise ValueError("REGISTERED_PACKAGE_HASH_MISMATCH")
    manifest = _manifest(pack)
    if (manifest.get("model_id") != entry["model_id"]
            or manifest.get("model_code_commit") != spec["code_commit"]
            or manifest.get("game_id") != entry["build_game_id"]
            or manifest.get("snapshot_sha256") != entry["snapshot_sha256"]
            or manifest.get("reference_sha256") != entry["reference_sha256"]
            or manifest.get("source_artifact_sha256", {}).get("build_source_snapshot_sha256") != snap.get("snapshot_sha256")
            or manifest.get("score_source_scope") != entry.get("score_source_scope")
            or manifest.get("additional_revised_inputs", []) != entry.get("additional_revised_inputs", [])
            or manifest.get("full_game_capable") is not True):
        raise ValueError("REGISTERED_PACKAGE_MANIFEST_MISMATCH")


def build(args):
    if (getattr(args, "current_model", None) or getattr(args, "reuse_registered", False)) and not getattr(args, "current", False):
        raise ValueError("CURRENT_MODEL_AND_REUSE_REQUIRE_CURRENT")
    if args.all:
        unsupported = [model_id for model_id, spec in MODELS.items() if not spec["build_supported"]]
        if unsupported:
            raise RuntimeError("BUILD_ALL_INCOMPLETE: no packages built; unsupported models: "
                               + ", ".join(unsupported))
        selected = list(MODELS)
    elif getattr(args, "current", False):
        selected = getattr(args, "current_model", None) or list(CURRENT_MODELS)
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
            expected_db = pins.get(str(database))
            if not expected_db and database.is_file():
                expected_db = _file_sha256(database)
            if not expected_db or _file_sha256(configured_db) != expected_db:
                raise ValueError("SOURCE_DB_CONFLICTS_WITH_SAVED_CONFIG")
            database = configured_db
    else:
        database = _env_path("SLC_SOURCE_DB")
    if not database.is_file():
        raise FileNotFoundError(database)
    if str(database) in pins and _file_sha256(database) != pins[str(database)]:
        raise ValueError("SOURCE_DB_HASH_MISMATCH")
    output = args.out_dir.resolve()
    artifact_dirs = tuple(dict.fromkeys(
        [p.resolve() for p in getattr(args, "artifact_dir", [])]
        + [p.resolve().parent for p in configs] + [output.parent, snapshot.parent]))
    artifact_dirs = tuple(p for p in artifact_dirs if p.is_dir() and p not in (Path(p.anchor), Path.home()))
    plans = {}
    if getattr(args, "check_inputs", False):
        for model_id in selected:
            spec = get_model(model_id)
            flags, artifacts, errors = _resolve_export_inputs(
                model_id, spec, snapshot, family_models=family_models, pins=pins,
                artifact_dirs=artifact_dirs)
            plans[model_id] = {"arguments": flags, "artifacts": artifacts, "errors": errors,
                               "note": "read-only: pinned source and generated history resolved during build"}
        print(json.dumps({"snapshot": str(snapshot), "database": str(database),
                          "family_configs": config_provenance, "models": plans}, indent=2, sort_keys=True))
        return int(any(p["errors"] for p in plans.values()))
    prepare_only = getattr(args, "prepare_inputs", False)
    policy = getattr(args, "score_source_policy", None) or ("latest" if getattr(args, "current", False) else "pinned")
    cache_root = getattr(args, "cache_dir", None) or output.parent
    score_cache = cache_root / "prepared-score-sources" if policy != "pinned" else None
    output.mkdir(parents=True, exist_ok=True)
    index_path = _index_path(output)
    if index_path.exists():
        index = json.loads(index_path.read_text())
    else:
        index = {"schema": "lp-slc-installed-models-1", "packages": []}
    entries = {(entry["model_id"], entry["training_season"]): entry for entry in index["packages"]}
    build_season = _snapshot_season(snapshot)

    built, reused = [], []
    failures = {}
    snapshot_file_hash = _file_sha256(snapshot)
    database_hash = _file_sha256(database)
    for model_id in selected:
        try:
            spec = get_model(model_id)
            _check_python(model_id, spec)
            existing = entries.get((model_id, build_season))
            if existing is not None and not prepare_only and not getattr(args, "current", False):
                raise FileExistsError(f"model package is already registered: {(model_id, build_season)}")
            # A normal current retry is an immutable resume, not a fresh fit.
            # Explicit historical/configured reproduction retains the old input-resolution check.
            automatic_resume = (getattr(args, "current", False) and not configs and policy == "latest")
            if existing is not None and not prepare_only and (automatic_resume or getattr(args, "reuse_registered", False)):
                registered = existing["build_input_artifacts"]
                for flag, asset in spec.get("static_assets", {}).items():
                    if registered.get(flag, {}).get("sha256") != asset["sha256"]:
                        raise ValueError("REGISTERED_STATIC_ASSET_HASH_MISMATCH: " + asset["id"])
                _registered_package_matches(existing, spec, snapshot, output,
                                            snapshot_file_hash, database_hash, registered)
                reused.append(model_id)
                continue
            source_repo = getattr(args, "source_repo", None)
            if source_repo is None and getattr(args, "current", False) and not os.environ.get(spec["source_root_env"]):
                source_repo = HERE.parents[1]
            with tempfile.TemporaryDirectory(prefix="slc-pack-smoke-") as temp:
                pack_path = output / (model_id + "--season-" + str(build_season) + ".slcpkg")
                forwarded = [
                    "--snapshot-file", str(snapshot), "--db", str(database),
                    "--slc-profile", spec["profile"],
                ]
                with _build_source_root(spec, source_repo=source_repo, scratch=output) as source_root:
                    flags, artifacts, errors = _resolve_export_inputs(
                        model_id, spec, snapshot, family_models=family_models, pins=pins,
                        source_root=source_root, artifact_dirs=artifact_dirs, database=database,
                        history_cache=cache_root / "prepared-history",
                        score_cache=score_cache, allow_revised_scores=policy == "latest")
                    plan = plans[model_id] = {"arguments": flags, "artifacts": artifacts, "errors": errors}
                    if errors:
                        raise RuntimeError("MODEL_INPUTS_BLOCKED: " + json.dumps(errors, sort_keys=True))
                    if prepare_only:
                        continue
                    for artifact in artifacts.values():
                        if _file_sha256(artifact["path"]) != artifact["sha256"]:
                            raise ValueError("MODEL_INPUT_CHANGED_AFTER_PREFLIGHT: " + artifact["path"])
                    if existing is not None:
                        _registered_package_matches(existing, spec, snapshot, output,
                                                    snapshot_file_hash, database_hash, artifacts)
                        reused.append(model_id)
                        continue
                    forwarded.extend(flags)
                    forwarded.extend(spec.get("build_args", []))
                    forwarded += ["--games", "1", "--seed-start", "300001",
                                  "--out", str(Path(temp) / "build-smoke.json")]
                    score_evidence = artifacts.get("--season-score-file", {}).get("score_source_evidence")
                    provenance_args = []
                    if score_evidence:
                        snap_artifact = artifacts.get("--participation-snap-counts")
                        if snap_artifact:
                            snap_data = json.loads(Path(snap_artifact["path"]).read_text())
                            if snap_data.get("source_releases"):
                                score_evidence = dict(score_evidence, snap_count_source_releases=snap_data["source_releases"])
                                if snap_data.get("source_scope") == "retrospective_source_revision":
                                    score_evidence["additional_revised_inputs"] = ["participation_snap_counts"]
                        provenance_file = Path(temp) / "score-evidence.json"
                        provenance_file.write_text(json.dumps(score_evidence, sort_keys=True))
                        provenance_args = ["--score-evidence", str(provenance_file)]
                    subprocess.run([
                        sys.executable, str(HERE / "compile_portable_pack.py"),
                        "--engine-root", str(source_root), "--model-id", model_id,
                        "--out", str(pack_path), *provenance_args, "--", *forwarded,
                    ], check=True)
            manifest = _manifest(pack_path)
            key = (model_id, build_season)
            lock = Path(str(pack_path) + ".sha256")
            digest = lock.read_text().split()[0]
            entry = {
                "model_id": model_id,
                "training_season": build_season,
                "build_game_id": manifest["game_id"],
                "build_snapshot_file_sha256": snapshot_file_hash,
                "build_source_db_sha256": database_hash,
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
                "score_source_scope": manifest.get("score_source_scope"),
                "additional_revised_inputs": manifest.get("additional_revised_inputs", []),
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
        except (OSError, RuntimeError, ValueError, KeyError, TypeError,
                zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
            if not getattr(args, "current", False) and not prepare_only:
                raise
            failures[model_id] = str(exc)
            print(f"BUILD_BLOCKED {model_id}: {exc}", file=sys.stderr, flush=True)
    if prepare_only:
        print(json.dumps({"snapshot": str(snapshot), "database": str(database),
                          "models": plans, "failures": failures,
                          "prepared": [name for name in selected if name not in failures],
                          "note": "source-owned paths are temporary; preparation is not an engine smoke"},
                         indent=2, sort_keys=True))
        return int(bool(failures))
    print(f"registered {len(built)} new package(s); verified {len(reused)} existing package(s) in {index_path}")
    if failures:
        print("CURRENT_BUILD_INCOMPLETE: " + json.dumps(failures, sort_keys=True), file=sys.stderr)
        return 1
    return 0


def _source_identity(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _installed_source(spec, models_dir):
    """One immutable executable source tree per commit, not per matchup."""
    root = (Path(models_dir).resolve() / spec["code_commit"])
    git = ["git", "-C", str(root)]
    if not (root / "scripts/nfl_sequence/simulate_pregame_batch.py").is_file():
        raise FileNotFoundError("MODEL_NOT_INSTALLED: " + str(root))
    if Path(subprocess.check_output(git + ["rev-parse", "--show-toplevel"], text=True).strip()).resolve() != root:
        raise ValueError("MODEL_SOURCE_ROOT_MISMATCH")
    if subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip() != spec["code_commit"]:
        raise ValueError("MODEL_REGISTRY_CODE_COMMIT_MISMATCH")
    if subprocess.check_output(git + ["status", "--porcelain", "--untracked-files=all"], text=True).strip():
        raise ValueError("DIRTY_MODEL_CODE")
    return root


def install_source(args):
    """Install an already-versioned model. No snapshot, database or simulation."""
    spec = get_model(args.model)
    _check_python(args.model, spec)
    cache = args.models_dir.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    root = cache / spec["code_commit"]
    with (cache / ".install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not root.exists():
            git = ["git", "-C", str(args.source_repo.resolve(strict=True))]
            commit = spec["code_commit"]
            listing = subprocess.check_output(git + ["ls-tree", "-lr", commit], text=True)
            tracked = sum(int(parts[3]) for line in listing.splitlines()
                          if len(parts := line.split(None, 4)) >= 4 and parts[3].isdigit())
            if shutil.disk_usage(cache).free < tracked + (1 << 30):
                raise RuntimeError("MODEL_SOURCE_DISK_HEADROOM_INSUFFICIENT")
            subprocess.run(git + ["worktree", "add", "--detach", "--quiet", str(root), commit], check=True)
        root = _installed_source(spec, cache)
    print(root)
    return 0


def _source_snapshot(path):
    # The canonical controller, not the selected frozen model, checks admission.
    sys.path.insert(1, str(HERE.parents[1]))
    import pregame_snapshot
    import roster_preflight
    from prop_identity import validated_priced_qbs
    snapshot = pregame_snapshot.load_frozen_snapshot(str(path))
    if (snapshot.get("evaluation") or {}).get("verified") is not True:
        # A clean post-kickoff finalized snapshot may drive a labeled replay. It stays unverified, so no
        # forecast is ever built from it; every roster and identity check below still applies.
        reasons = pregame_snapshot.replay_admission_errors(snapshot)
        if reasons:
            raise ValueError("UNVERIFIED_SOURCE_SNAPSHOT: " + "; ".join(reasons))
    checks, resolved = roster_preflight.check(snapshot, validated_priced_qbs(snapshot))
    checks.append(roster_preflight.exclusions_applied(snapshot, resolved))
    if (snapshot.get("roster_resolution") or {}).get("content_hash") != resolved["content_hash"]:
        raise ValueError("SNAPSHOT_ROSTER_RESOLUTION_MISMATCH")
    if roster_preflight.failed(checks):
        raise ValueError("SNAPSHOT_ROSTER_PREFLIGHT_FAILED: " + repr(roster_preflight.failed(checks)))
    return snapshot


def _pin_file(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("MODEL_INPUT_NOT_FILE: " + str(path))
    return {"path": str(path), "sha256": _file_sha256(path)}


def _verify_file_pin(pin):
    if _pin_file(pin["path"]) != {"path": pin["path"], "sha256": pin["sha256"]}:
        raise ValueError("MODEL_INPUT_CHANGED: " + pin["path"])
    return Path(pin["path"])


def _source_arguments(spec, artifacts):
    """Use registry requirements only. A prepared input cannot override model policy."""
    items = spec.get("build_inputs", ())
    required = {i["flag"] for i in items if i.get("kind") != "value"}
    if set(artifacts) != required:
        raise ValueError("MODEL_INPUT_SET_MISMATCH: required=" + repr(sorted(required)))
    result = []
    for item in items:
        flag = item["flag"]
        if item.get("kind") == "value":
            if not flag.endswith("-sha256") or flag[:-7] not in artifacts:
                raise ValueError("UNSUPPORTED_MODEL_INPUT_VALUE: " + flag)
            result.extend((flag, artifacts[flag[:-7]]["sha256"]))
        else:
            result.extend((flag, str(_verify_file_pin(artifacts[flag]))))
    return result


def _read_source_inputs(path, models_dir):
    data = json.loads(Path(path).read_text())
    if data.get("schema") != "lp-slc-source-inputs-1":
        raise ValueError("SOURCE_INPUT_SCHEMA_MISMATCH")
    spec = get_model(data["model"])
    if data["model"] not in SOURCE_EXECUTION_MODELS or data.get("code_commit") != spec["code_commit"] or data.get("model_identity_sha256") != _source_identity(spec):
        raise ValueError("SOURCE_INPUT_MODEL_IDENTITY_MISMATCH")
    root = _installed_source(spec, models_dir)
    snapshot_path = _verify_file_pin(data["snapshot"])
    database = _verify_file_pin(data["database"])
    snap = _source_snapshot(snapshot_path)
    if (data["game_id"] != snap["schedule"]["game_id"]
            or data["snapshot_sha256"] != snap["snapshot_sha256"]):
        raise ValueError("SOURCE_INPUT_SNAPSHOT_IDENTITY_MISMATCH")
    artifacts = data["artifacts"]
    forwarded = _source_arguments(spec, artifacts)
    for flag, asset in spec.get("static_assets", {}).items():
        pin = artifacts[flag]
        if pin["sha256"] != asset["sha256"] or Path(pin["path"]) != root / asset["path"]:
            raise ValueError("REGISTERED_STATIC_ASSET_HASH_MISMATCH: " + asset["id"])
    score = artifacts.get("--season-score-file")
    revised = False
    if score is not None:
        evidence = score.get("score_source_evidence") or {}
        if (evidence.get("game_id") != data["game_id"]
                or evidence.get("snapshot_sha256") != data["snapshot_sha256"]
                or evidence.get("season_score_file_sha256") != score["sha256"]
                or evidence.get("score_source_scope") not in ("cutoff_available", "retrospective_score_revision")):
            raise ValueError("SCORE_SOURCE_EVIDENCE_MISMATCH")
        revised = evidence["score_source_scope"] == "retrospective_score_revision"
    counts = artifacts.get("--participation-snap-counts")
    if counts is not None:
        from matchup_inputs import assert_snap_counts_match
        assert_snap_counts_match(counts["path"], snap, expected_last=counts.get("expected_last_week"))
        count_evidence = json.loads(Path(counts["path"]).read_text())
        # Unknown release evidence is not a prospective forecast.
        revised = revised or count_evidence.get("source_scope") != "cutoff_available"
    if "--playcall-streak-file" in artifacts:
        from slc_family_runner import check_streak_file
        check_streak_file(artifacts["--playcall-streak-file"]["path"], snap, data["game_id"])
    research = bool(spec.get("experimental_flags", {}).get("research_only_penalties"))
    run_class = ("cutoff_filtered_reconstruction" if revised else
                 "verified_snapshot_research_batch" if research else "verified_snapshot_batch")
    return data, spec, root, database, snapshot_path, forwarded, run_class


def prepare_source_inputs(args):
    """Prepare data independently of model execution or portable export."""
    spec = get_model(args.model)
    root = _installed_source(spec, args.models_dir)
    snapshot_pin = _pin_file(args.snapshot)
    database_pin = _pin_file(args.db)
    snapshot = Path(snapshot_pin["path"])
    database = Path(database_pin["path"])
    from matchup_inputs import use_schedule_db
    use_schedule_db(database)  # a team on a bye ends its snap counts on its last game, per the schedule in this database
    snap = _source_snapshot(snapshot)
    output = args.out.resolve()
    if output.exists():
        existing, *_ = _read_source_inputs(output, args.models_dir)
        if (existing["model"] != args.model or existing["snapshot"] != snapshot_pin
                or existing["database"] != database_pin or existing["score_policy"] != args.score_source_policy):
            raise ValueError("EXISTING_SOURCE_INPUTS_MISMATCH")
        return 0
    cache = args.cache_dir.resolve()
    directories = tuple(dict.fromkeys([snapshot.parent, *[p.resolve() for p in args.artifact_dir]]))
    directories = tuple(p for p in directories if p.is_dir() and p not in (Path(p.anchor), Path.home()))
    _, artifacts, errors = _resolve_export_inputs(
        args.model, spec, snapshot, source_root=root, artifact_dirs=directories,
        database=database, history_cache=cache / "prepared-history",
        score_cache=cache / "prepared-score-sources",
        allow_revised_scores=args.score_source_policy == "latest")
    if errors:
        raise ValueError("MODEL_INPUTS_BLOCKED: " + json.dumps(errors, sort_keys=True))
    _verify_file_pin(snapshot_pin)
    _verify_file_pin(database_pin)
    _source_arguments(spec, artifacts)
    data = {"schema": "lp-slc-source-inputs-1", "model": args.model,
            "code_commit": spec["code_commit"], "model_identity_sha256": _source_identity(spec),
            "game_id": snap["schedule"]["game_id"], "snapshot_sha256": snap["snapshot_sha256"],
            "snapshot": snapshot_pin, "snapshot_class": (snap.get("evaluation") or {}).get("class"),
            "database": database_pin, "artifacts": artifacts,
            "score_policy": args.score_source_policy}
    # Validate before publishing; input preparation never launches the engine.
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        candidate = Path(temp) / output.name
        candidate.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        _read_source_inputs(candidate, args.models_dir)
        os.link(candidate, output)
    print(output)
    return 0


def run_source(args):
    """Run an installed source model with already prepared inputs; no portable compilation or data acquisition."""
    inputs = args.inputs.resolve(strict=True)
    input_hash = _file_sha256(inputs)
    data, spec, root, database, snapshot, forwarded, run_class = _read_source_inputs(inputs, args.models_dir)
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    model, game = data["model"], data["game_id"]
    manifest_path = output / ("manifest." + model + ".json")
    # First planned seed is the smoke, not an additional discarded or repeated seed.
    plan = [(args.seed_start, 1)]
    end = args.seed_start + args.seeds
    plan += [(start, min(25, end - start)) for start in range(args.seed_start + 1, end, 25)]
    jobs = [{"snapshot": str(snapshot), "game_id": game, "model_commit": spec["code_commit"],
             "snapshot_sha256": data["snapshot_sha256"], "snapshot_file_sha256": data["snapshot"]["sha256"],
             "seed_start": start, "games": count, "out": str(output / ("seed-%06d-%06d.json" % (start, start + count - 1))),
             "stop_file": str(output / ".stop"), "strict_model": model}
            for start, count in plan]
    jobs_path = output / "jobs.json"
    jobs_path.write_text(json.dumps(jobs, indent=2, sort_keys=True) + "\n")
    manifest = {"schema": "lp-slc-source-batch-1", "model": model, "game_id": game,
                "code_commit": spec["code_commit"], "snapshot_sha256": data["snapshot_sha256"],
                "inputs": str(inputs), "inputs_sha256": input_hash, "seed_start": args.seed_start,
                "requested_seeds": args.seeds, "run_class": run_class,
                # Source engines themselves do not verify historical publisher availability.
                "forecast_eligible": False, "status": "running", "chunks": []}
    def save():
        tmp = manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        os.replace(tmp, manifest_path)
    save()
    try:
        runtime_args = ["--db", str(database), "--slc-profile", spec["profile"], "--export-boxscores",
                        *forwarded, *spec.get("build_args", [])]
        result = subprocess.run([sys.executable, str(HERE / "run_pregame_model_batch.py"),
                                 "--jobs", str(jobs_path), *runtime_args], cwd=root,
                                env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                                     "MKL_NUM_THREADS": "1"})
        journal = jobs_path.with_suffix(".completion.jsonl")
        if journal.is_file():
            manifest["chunks"] = [json.loads(line) for line in journal.read_text().splitlines()]
        records = manifest["chunks"]
        if (result.returncode or len(records) != len(jobs)
                or any(r.get("accepted") is not True or r.get("exit_code") != 0
                       or r.get("out") != job["out"] or r.get("report_sha256") != _file_sha256(job["out"])
                       or r.get("boxscores_sha256") != _file_sha256(Path(job["out"]).with_suffix(".boxscores.jsonl"))
                       or r.get("ledger_sha256") != _file_sha256(Path(job["out"]).with_suffix(".seeds.jsonl"))
                       for r, job in zip(records, jobs))):
            raise ValueError("SOURCE_BATCH_REJECTED")
        if _file_sha256(inputs) != input_hash:
            raise ValueError("SOURCE_INPUT_MANIFEST_CHANGED")
        _read_source_inputs(inputs, args.models_dir)
        manifest.update(status="completed", valid_seeds=args.seeds)
        save()
        return 0
    except BaseException as exc:
        manifest.update(status="failed", error=str(exc))
        save()
        raise


def _replay_run_args(snapshot, replay):
    """--replay runs a clean post-kickoff finalized snapshot as a labeled, non-forecast replay.

    It forwards the runner's explicit research mode, which keeps the run unverified and not forecast eligible. A snapshot
    that fails replay admission is refused, so --replay can never carry an unverified or dirty snapshot into a run.
    """
    if not replay:
        return []
    # Load under a private name. A plain import would leave this checkout's pregame_snapshot in sys.modules, and the
    # pack's bundled engine would then use it in place of its own pinned copy.
    import importlib.util
    spec = importlib.util.spec_from_file_location("slc_cli_replay_pregame_snapshot", str(HERE / "pregame_snapshot.py"))
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    payload = json.loads(Path(snapshot).read_text())
    snap = payload.get("pregame_snapshot", payload) if isinstance(payload, dict) else {}
    reasons = checker.replay_admission_errors(snap)
    if reasons:
        raise ValueError("REPLAY_SNAPSHOT_NOT_ADMISSIBLE: " + "; ".join(reasons))
    return ["--allow-invalid-research"]


def simulate(args):
    import simulate_portable_pack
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
    run_args += _pack_game_input_args(args, snapshot)
    run_args += _replay_run_args(snapshot, getattr(args, "replay", False))
    if getattr(args, "allow_blocked_seeds", False) and "--allow-invalid-research" not in run_args:
        run_args.append("--allow-invalid-research")
    if getattr(args, "export_boxscores", False):
        run_args.append("--export-boxscores")
    return simulate_portable_pack.main(run_args)


# Prepared source-input artifacts a game-independent pack reads per game, by runtime option.
PACK_GAME_INPUT_ARTIFACTS = {
    "--participation-snap-counts": "--participation-snap-counts",
    "--playcall-fg-kicker": "--playcall-fg-kicker",
    "--season-score-file": "--season-score-file",
}


def _pack_game_input_args(args, snapshot):
    """Forward this game's prepared inputs and the season export to a game-independent pack."""
    result = []
    if getattr(args, "inputs", None):
        data = json.loads(args.inputs.read_text())
        if data.get("schema") != "lp-slc-source-inputs-1":
            raise ValueError("SOURCE_INPUT_SCHEMA_MISMATCH")
        if data["model"] != args.model or data["game_id"] != args.game:
            raise ValueError("PACK_GAME_INPUTS_IDENTITY_MISMATCH")
        if data["snapshot"]["sha256"] != _file_sha256(snapshot):
            raise ValueError("PACK_GAME_INPUTS_SNAPSHOT_MISMATCH")
        for flag, option in PACK_GAME_INPUT_ARTIFACTS.items():
            artifact = data["artifacts"].get(flag)
            if artifact is not None:
                result += [option, artifact["path"], option + "-sha256", artifact["sha256"]]
    if getattr(args, "season_data", None):
        manifest = json.loads(Path(str(args.season_data) + ".json").read_text())
        if manifest.get("schema") != "lp-slc-season-data-1" or manifest["season"] != _snapshot_season(snapshot):
            raise ValueError("SEASON_DATA_MISMATCH")
        result += ["--season-data", str(args.season_data.resolve()), "--season-data-sha256", manifest["sha256"]]
    return result


@contextmanager
def _autonomous_lp_source(spec, *, source_repo, scratch):
    """Historical runs use an immutable pin; the integration candidate uses this checkout.

    Never let a caller mix the registry from one checkout with candidate code from another.
    A separate subprocess isolates legacy unqualified imports from the statistical engine.
    """
    if "source_subdir" not in spec:
        with _build_source_root(spec, source_repo=source_repo, scratch=scratch) as root:
            yield root
        return
    root = HERE.parents[1].resolve()
    if source_repo is not None and Path(source_repo).resolve() != root:
        raise ValueError("INTEGRATED_SOURCE_REPO_MUST_BE_CURRENT_CHECKOUT")
    git = ["git", "-C", str(root)]
    if Path(subprocess.check_output(git + ["rev-parse", "--show-toplevel"], text=True).strip()).resolve() != root:
        raise ValueError("INTEGRATED_SOURCE_REPO_ROOT_MISMATCH")
    if subprocess.check_output(git + ["status", "--porcelain", "--untracked-files=all"], text=True).strip():
        raise ValueError("DIRTY_MODEL_CODE")
    source = root / spec["source_subdir"]
    if not (source / spec["entrypoint"]).is_file():
        raise FileNotFoundError("INTEGRATED_AUTONOMOUS_ENTRYPOINT_MISSING")
    yield source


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
    with _autonomous_lp_source(spec, source_repo=args.source_repo, scratch=output.parent) as lp:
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
    install_cmd = commands.add_parser("install", help="install immutable statistical model source once")
    install_cmd.add_argument("--model", required=True, choices=SOURCE_EXECUTION_MODELS)
    install_cmd.add_argument("--models-dir", required=True, type=Path)
    install_cmd.add_argument("--source-repo", type=Path, default=HERE.parents[1])
    install_cmd.set_defaults(func=install_source)
    prepare_cmd = commands.add_parser("prepare", help="prepare immutable matchup inputs, no model execution")
    prepare_cmd.add_argument("--model", required=True, choices=SOURCE_EXECUTION_MODELS)
    prepare_cmd.add_argument("--models-dir", required=True, type=Path)
    prepare_cmd.add_argument("--snapshot", required=True, type=Path)
    prepare_cmd.add_argument("--db", required=True, type=Path)
    prepare_cmd.add_argument("--cache-dir", required=True, type=Path)
    prepare_cmd.add_argument("--artifact-dir", type=Path, action="append", default=[])
    prepare_cmd.add_argument("--score-source-policy", choices=("latest", "as-of"), default="latest")
    prepare_cmd.add_argument("--out", required=True, type=Path)
    prepare_cmd.set_defaults(func=prepare_source_inputs)
    run_cmd = commands.add_parser("run", help="run an installed source model using prepared inputs")
    run_cmd.add_argument("--models-dir", required=True, type=Path)
    run_cmd.add_argument("--inputs", required=True, type=Path)
    run_cmd.add_argument("--seeds", required=True, type=int)
    run_cmd.add_argument("--seed-start", type=int, default=300001)
    run_cmd.add_argument("--out", required=True, type=Path)
    run_cmd.set_defaults(func=run_source)

    pack_cmd = commands.add_parser("pack")
    pack_ops = pack_cmd.add_subparsers(dest="pack_command", required=True)
    build_cmd = pack_ops.add_parser("build")
    selection = build_cmd.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--current", action="store_true", help="canonical reconciled campaign; each build still requires its smoke gate")
    selection.add_argument("--model", choices=tuple(MODELS), default="v1")
    build_cmd.add_argument("--current-model", action="append", choices=CURRENT_MODELS,
                           help="restrict --current to one or more named current models")
    build_cmd.add_argument("--cache-dir", type=Path, help="shared immutable input cache")
    build_cmd.add_argument("--reuse-registered", action="store_true",
                           help="reuse exact already registered package by snapshot, DB, source pin and package digest")
    build_cmd.add_argument("--snapshot", type=Path)
    build_cmd.add_argument("--family-config", type=Path, action="append", default=[],
                           help="recover explicit input settings from saved source-run JSON; repeat per family")
    build_cmd.add_argument("--artifact-dir", type=Path, action="append", default=[],
                           help="search a bounded local input directory for saved artifacts and score-release manifests")
    preparation = build_cmd.add_mutually_exclusive_group()
    preparation.add_argument("--check-inputs", action="store_true",
                             help="read-only local artifact diagnostic, not full preparation")
    preparation.add_argument("--prepare-inputs", action="store_true",
                             help="resolve pinned sources and build missing history, without compiling packages")
    build_cmd.add_argument("--score-source-policy", choices=("latest", "as-of", "pinned"),
                           help="current defaults to latest Parquet; as-of requires pre-cutoff publication; pinned uses explicit historical settings")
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
    sim_cmd.add_argument("--inputs", type=Path,
                         help="prepared source inputs for this game; a game-independent pack reads its game inputs from them")
    sim_cmd.add_argument("--allow-blocked-seeds", action="store_true",
                         help="keep running after a seed blocks on a missing source row; the output is research, not a forecast")
    sim_cmd.add_argument("--replay", action="store_true",
                         help="run a clean post-kickoff finalized snapshot as a labeled replay; the output is not a forecast")
    sim_cmd.add_argument("--export-boxscores", action="store_true",
                         help="embed the model's schema-6 box score per valid seed, as source runs do")
    sim_cmd.add_argument("--season-data", type=Path,
                         help="current-season export (export_season_data.py) for a game-independent pack")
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
