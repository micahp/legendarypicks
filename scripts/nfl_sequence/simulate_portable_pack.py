#!/usr/bin/env python3
"""Execute an SLC code-and-reference package without source tables.

The pack contains the in-memory reference and exact executable source. Supply a
fresh hash-pinned pregame snapshot; this command never constructs a model,
queries SQLite, or loads research fixtures. Produces JSON results and optional
per-seed game records for exact parity comparison.
"""
from __future__ import annotations

import argparse
import builtins
import copy
import io
from collections import defaultdict
from contextlib import ExitStack
from itertools import islice
import importlib
import inspect
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import socket
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from portable_model_pack import load_pack, ModelPackError
from slc_model_registry import get_model
from batch_launch_gate import accepted_full_game_row
from slc_pregame_context import current_streaks_for_snapshot


def replay_admission_errors(snapshot):
    """Why a post-kickoff finalized snapshot may not drive a labeled replay; empty means admissible.

    Kept in this file because a pack runs its own bundled engine files, which predate pregame_snapshot's copy.
    test_replay_snapshot_admission checks that the two copies agree.
    """
    evaluation = snapshot.get("evaluation") or {}
    errors = []
    if evaluation.get("class") != "post_kickoff_finalized":
        errors.append("class is %r, not post_kickoff_finalized" % (evaluation.get("class"),))
    if evaluation.get("verified") is not False:
        errors.append("a finalized snapshot must carry verified=false")
    if evaluation.get("unverified_inputs") != []:
        errors.append("unverified_inputs is not an empty list")
    evidence = evaluation.get("official_current_evidence") or {}
    if evidence.get("unaccepted_identities") != 0:
        errors.append("unaccepted_identities is not 0")
    captures = evidence.get("captures") or {}
    if not (captures.get("home") and captures.get("away")):
        errors.append("official current-roster captures missing for a side")
    return errors


_PAST_KICKOFF_REFUSAL = "cutoff is not before scheduled kickoff"


def _runner_snapshot_loader():
    """This checkout's pregame_snapshot, which knows the post_kickoff_finalized class (the pack's copy may not)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("runner_pregame_snapshot",
                                                  str(Path(__file__).resolve().parent / "pregame_snapshot.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_snapshot_for_run(bundled_loader, path, runner_loader=_runner_snapshot_loader):
    """Load with the pack's loader; fall back to the runner's only for a clean post-kickoff finalized snapshot.

    The pack's bundled loader predates the finalized class and refuses any snapshot cut off at or after kickoff.
    Only that one refusal, and only for a snapshot that replay_admission_errors accepts, is retried. Every other
    error, and every other class, propagates unchanged.
    """
    try:
        return bundled_loader.load_frozen_snapshot(path)
    except ValueError as exc:
        if _PAST_KICKOFF_REFUSAL not in str(exc):
            raise
        try:
            payload = json.loads(Path(path).read_text())
        except (OSError, json.JSONDecodeError):
            raise exc
        candidate = payload.get("pregame_snapshot", payload) if isinstance(payload, dict) else None
        if not isinstance(candidate, dict) or replay_admission_errors(candidate):
            raise exc
        return runner_loader().load_frozen_snapshot(path)


def require_verified_snapshot(snapshot, allow_invalid_research=False):
    """Forecast evidence and legal game completion are independent gates."""
    verified = (snapshot.get("evaluation") or {}).get("verified") is True
    if not verified and not allow_invalid_research:
        # A clean post-kickoff finalized snapshot is a labeled replay input. It stays unverified, so the
        # output is not forecast eligible, and the full-game acceptance gate still applies to every seed.
        if replay_admission_errors(snapshot):
            raise ModelPackError("RUNTIME_SNAPSHOT_UNVERIFIED: rebuild from cutoff evidence or explicitly use --allow-invalid-research")
    return verified


def _include_completed_overtime(summary, outcomes, requested, aggregation):
    """Count completed OT ties as valid full games in portable batch summaries."""
    complete = [row for row in outcomes
                if row.get("valid_full_game") and row.get("complete_game")]
    if len(complete) == summary.get("valid_full_games"):
        return summary
    summary = dict(summary)
    summary["valid_full_games"] = len(complete)
    summary["valid_full_game_coverage"] = aggregation._round(len(complete) / requested)
    summary["valid_full_game_distribution"] = aggregation._distribution(complete)
    return summary


def _normalize_conditioning_candidate_counts(decisions):
    """Expose support-aware pre-filter counts to the portable run summary."""
    for decision in decisions:
        metrics = decision.get("row_conditioning")
        if not isinstance(metrics, dict) or "candidate_count_before" in metrics:
            continue
        base_support = metrics.get("base_support")
        if isinstance(base_support, dict) and isinstance(base_support.get("candidate_count"), int):
            metrics["candidate_count_before"] = base_support["candidate_count"]


def _pre_transition_weight_concentration(decisions):
    """Summarize contextual row weights before transition-strength reweighting."""
    metrics = [decision.get("row_conditioning") or {} for decision in decisions]
    shares = [float(item["max_weight_share"]) for item in metrics
              if isinstance(item.get("max_weight_share"), (int, float))]
    hhi = [float(item["hhi"]) for item in metrics if isinstance(item.get("hhi"), (int, float))]
    return {
        "scope": "optional-row-weights-before-team-transition-strength-weighting",
        "decision_count": min(len(shares), len(hhi)),
        "max_weight_share_mean": round(sum(shares) / len(shares), 6) if shares else None,
        "max_weight_share_max": max(shares) if shares else None,
        "hhi_mean": round(sum(hhi) / len(hhi), 6) if hhi else None,
        "hhi_max": max(hhi) if hhi else None,
    }


GAME_INPUTS = {
    "season_data": "current-season SQLite export (export_season_data.py) for the season blend",
    "season_score_file": "nflverse play-by-play release covering every game available at the cutoff",
    "participation_snap_counts": "this season's snap counts before the game week (V2 snap update)",
    "playcall_fg_kicker": "this game's kicker table (kicker_snapshot_input.py)",
}


def _apply_game_overlays(reference, snapshot, overlays, inputs, stage, applied):
    """Bind a game-independent pack to one game, in the source loader's order.

    The source loader computes these per target game; the pack stores the
    model before them, so each is repeated here with the model's own code and
    this game's pinned inputs. Stage "tables" runs before the kickers and
    streaks are bound; stage "season" runs after them, as the loader's last step.
    """
    sampler = reference.contextual_sampler
    schedule = snapshot["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    if stage == "tables" and "participation_snap_update" in overlays:
        if "participation_snap_counts" not in inputs:
            raise ModelPackError("GAME_INPUT_REQUIRED: participation_snap_counts")
        snap_update = importlib.import_module("snap_update")
        team_codes = importlib.import_module("nfl_team_codes")
        path = inputs["participation_snap_counts"]
        snaps = snap_update.SnapCounts.load(str(path), hashlib.sha256(path.read_bytes()).hexdigest())
        if snaps.season != season:
            raise ModelPackError(f"SNAP_COUNTS_SEASON_MISMATCH: {snaps.season} for a {season} game")
        rosters = {roster["team"]: roster["players"] for roster in snapshot["rosters"].values()}
        earlier = team_codes.TeamKeyed((team, True) for (team, w) in snaps.team_snaps if w < week)
        missing = sorted(team for team in rosters if earlier and team not in earlier)
        if missing:
            raise ModelPackError(f"SNAP_COUNTS_MISSING_TEAMS: {missing} before week {week}")
        update = overlays["participation_snap_update"]
        sampler.participation_snap_update = snap_update.apply(
            sampler.participation_field, snaps, week, rosters,
            player_n0=update["player_n0"], group_n0=update["group_n0"])
        applied["participation_snap_update"] = sampler.participation_snap_update["snap_counts_sha256"]
    if stage == "tables" and getattr(sampler, "fg_kicker", None) is not None and overlays:
        if "playcall_fg_kicker" not in inputs:
            raise ModelPackError("GAME_INPUT_REQUIRED: playcall_fg_kicker")
        kicker_field_goals = importlib.import_module("kicker_field_goals")
        path = inputs["playcall_fg_kicker"]
        table = kicker_field_goals.KickerTable.load(str(path), hashlib.sha256(path.read_bytes()).hexdigest())
        if max(table.fit_seasons) >= season:
            raise ModelPackError("KICKER_TABLE_NOT_PRIOR_SEASONS")
        sampler.fg_kicker["table"] = table
        applied["playcall_fg_kicker"] = str(path)
    if stage == "season" and "season_adaptation" in overlays:
        for name in ("season_data", "season_score_file"):
            if name not in inputs:
                raise ModelPackError("GAME_INPUT_REQUIRED: " + name)
        import datetime as _datetime
        layers = importlib.import_module("season_layers")
        db = str(inputs["season_data"])
        kickoff = _datetime.datetime.strptime(schedule["scheduled_kickoff_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=_datetime.timezone.utc)
        spec = overlays["season_adaptation"]
        evidence = layers.Evidence.for_target(db, season, schedule["game_id"], kickoff,
                                              *spec["evidence"]["args"], **spec["evidence"]["kwargs"])
        score = inputs["season_score_file"]
        applied["season_score_check"] = layers.check_score_source(
            db, evidence, str(score), hashlib.sha256(score.read_bytes()).hexdigest())
        layers.apply(reference, db, evidence, *spec["apply"]["args"], **spec["apply"]["kwargs"])
        applied["season_adaptation"] = evidence.manifest()


def _pinned_game_input(path, expected_sha256):
    """Resolve one game input and check its hash before the guard admits it."""
    resolved = Path(path).resolve(strict=True)
    digest = hashlib.sha256()
    with resolved.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected_sha256:
        raise ModelPackError("GAME_INPUT_HASH_MISMATCH: " + str(resolved))
    return resolved


def _forbid_source_table_reads(allowed=()):
    """Block DB connections AND external model fixture/table file opens.

    `allowed` holds the hash-pinned game inputs (current-season export, score
    file, snap counts, kicker table); only those exact files may be read.
    """
    allowed = {str(Path(path).resolve()) for path in allowed}
    original_connect = sqlite3.connect

    def refused(*_args, **_kwargs):
        raise RuntimeError("PORTABLE_RUNTIME_SOURCE_TABLE_ACCESS")

    def connect(database, *args, **kwargs):
        name = os.fsdecode(database) if isinstance(database, (str, bytes, Path)) else ""
        if kwargs.get("uri") and name.startswith("file:"):
            path, _, query = name[5:].partition("?")
            if str(Path(path).resolve()) in allowed and query == "mode=ro":
                return original_connect(database, *args, **kwargs)
        elif name and str(Path(name).resolve()) in allowed:
            return original_connect("file:" + str(Path(name).resolve()) + "?mode=ro", *args, uri=True, **kwargs)
        refused()
    sqlite3.connect = connect
    socket.create_connection = refused
    socket.socket.connect = refused

    original_builtin_open = builtins.open
    original_io_open = io.open
    original_os_open = os.open

    def forbidden_path(file):
        if not isinstance(file, (str, bytes, Path)):
            return False
        if str(Path(os.fsdecode(file)).resolve()) in allowed:
            return False
        name = os.fsdecode(file).replace("\\", "/").lower()
        suffix = Path(name).suffix
        return (suffix in {".db", ".sqlite", ".sqlite3", ".csv", ".parquet"}
                or "/docs/fixtures/" in name or "/docs/research/" in name)

    def guard(original):
        def checked(file, mode="r", *args, **kwargs):
            # The compiled pack is always allowed. Source/training material is not.
            if "r" in str(mode) and forbidden_path(file):
                raise RuntimeError("PORTABLE_RUNTIME_SOURCE_FILE_ACCESS: " + os.fsdecode(file))
            return original(file, mode, *args, **kwargs)
        return checked

    def checked_os_open(file, flags, *args, **kwargs):
        if forbidden_path(file) and flags & (os.O_RDONLY | os.O_RDWR):
            raise RuntimeError("PORTABLE_RUNTIME_SOURCE_FILE_ACCESS: " + os.fsdecode(file))
        return original_os_open(file, flags, *args, **kwargs)

    builtins.open = guard(original_builtin_open)
    io.open = guard(original_io_open)
    os.open = checked_os_open


def _blocked_context(attempt, last_plays=6):
    """What a block saved: the drive, the game state at the stop, the error stack and the last plays.
    Plays keep only plain values, so the result is safe to write as JSON."""
    plain = (str, int, float, bool, type(None))
    plays = [{k: v for k, v in play.items() if isinstance(v, plain)}
             for play in (attempt.get("plays_before_block") or [])[-last_plays:] if isinstance(play, dict)]
    return {"drive_index": attempt.get("drive_index"), "offense_team": attempt.get("offense_team"),
            "quarter_start": attempt.get("quarter_start"), "clock_start": attempt.get("clock_start"),
            "plays_before_block_count": len(attempt.get("plays_before_block") or []),
            "halt_context": attempt.get("halt_context") or {}, "last_plays": plays}


def _run_seed(seed, reference, snapshot, gs, slc_engine=None, rng_plan=None, decisions_out=None,
              diagnostics_out=None, playcall_out=None):
    if slc_engine is not None and slc_engine.is_slc(reference):
        play = slc_engine.play
        kwargs = {"paired_randomness": rng_plan.paired, "rng_plan": rng_plan}
        if rng_plan.scheme != "v1" and "rng_plan" not in inspect.signature(play).parameters:
            raise ModelPackError("PORTABLE_RNG_PROTOCOL_UNSUPPORTED_BY_ENGINE")
        kwargs = {key: value for key, value in kwargs.items()
                  if key in inspect.signature(play).parameters}
        record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
        if decisions_out is not None:
            decisions_out.extend(decisions)
        if playcall_out is not None:  # the source batch's outcome['playcall'], before any diagnostic normalization
            playcall_out["summary"] = slc_engine.summary(decisions, record)
        if diagnostics_out is not None:
            _normalize_conditioning_candidate_counts(decisions)
            summary = slc_engine.summary(decisions, record)
            conditioning = dict(summary.get("row_conditioning") or {})
            conditioning["effective_sample_size_scope"] = (
                "optional-row-weight distribution before team transition-strength weighting")
            conditioning["probability_concentration_pre_transition"] = (
                _pre_transition_weight_concentration(decisions))
            conditioning.pop("unique_source_row_ids", None)
            diagnostics_out.update({
                "row_conditioning": conditioning,
                "layer_execution": summary.get("layer_execution", {}),
                "fallback_events": summary.get("fallback_events", {}),
            })
    else:
        play = gs.play_game
        kwargs = {"pregame_snapshot": copy.deepcopy(snapshot),
                  "paired_randomness": rng_plan.paired,
                  "seed_root": rng_plan.seed_root(snapshot)}
        parameters = inspect.signature(play).parameters
        if rng_plan.scheme != "v1" and "seed_root" not in parameters:
            raise ModelPackError("PORTABLE_RNG_PROTOCOL_UNSUPPORTED_BY_ENGINE")
        kwargs = {key: value for key, value in kwargs.items() if key in parameters}
        record = play(seed, reference, **kwargs)
    gs.validate_game(record)
    return record


def _fingerprint_frozen_reference(reference, reference_loader):
    """Recompute legacy identity while reusing the pack's pinned fixture hash."""
    extras_hash = (getattr(reference, "model_inputs", None) or {}).get("play_extras_sha256")
    if not isinstance(extras_hash, str) or len(extras_hash) != 64:
        raise ModelPackError("PACKED_PLAY_EXTRAS_HASH_MISSING")
    original_hashlib = reference_loader.hashlib
    original_extras = reference_loader.PLAY_EXTRAS
    marker = b"portable-runtime-frozen-play-extras"

    class _FrozenDigest:
        def hexdigest(self):
            return extras_hash

    class _HashlibProxy:
        @staticmethod
        def sha256(data=b""):
            if data == marker:
                return _FrozenDigest()
            return original_hashlib.sha256(data)

    class _FrozenExtras:
        @staticmethod
        def read_bytes():
            return marker

    reference_loader.hashlib = _HashlibProxy
    reference_loader.PLAY_EXTRAS = _FrozenExtras
    try:
        return reference_loader._reference_fingerprint(reference)
    finally:
        reference_loader.hashlib = original_hashlib
        reference_loader.PLAY_EXTRAS = original_extras


def _attach_runtime_adapters(reference, config, model_id):
    adapters = config.get("runtime_adapters") or {}
    penalty = adapters.get("v1_7_penalty")
    if get_model(model_id)["family"] != "v1.7":
        if penalty is not None:
            raise ModelPackError("UNEXPECTED_V17_PENALTY_RUNTIME_ADAPTER")
        return
    if not isinstance(penalty, dict):
        raise ModelPackError("PACKED_V17_PENALTY_RUNTIME_MISSING")
    sampler_attr = penalty.get("sampler_attribute")
    sampler = getattr(reference, sampler_attr, None) if isinstance(sampler_attr, str) else None
    if sampler is None:
        raise ModelPackError("PACKED_V17_PENALTY_SAMPLER_MISSING")
    if getattr(reference, "penalty_controller_factory", None) is not None:
        raise ModelPackError("PACKED_V17_CONTAINS_NONPORTABLE_PENALTY_FACTORY")
    from penalty_game import PenaltyGameController, PenaltyResolutionUnavailable
    from penalty_rulings import ResearchPenaltyRulingPolicy

    ruling_policy = penalty.get("ruling_policy")
    rulings_attr = penalty.get("rulings_attribute")
    rulings_by_key = getattr(reference, rulings_attr, None) if isinstance(rulings_attr, str) else None
    if ruling_policy == "pinned" and not isinstance(rulings_by_key, dict):
        raise ModelPackError("PACKED_V17_PINNED_RULING_BOOK_MISSING")
    if ruling_policy not in ("research", "pinned"):
        raise ModelPackError("PACKED_V17_RULING_POLICY_INVALID")

    def penalty_factory(*, seed, snapshot, ledger):
        if ruling_policy == "research":
            provider = ResearchPenaltyRulingPolicy(seed)
        else:
            def provider(proposal, *, phase, state, event, after):
                key = (seed, proposal.opportunity_key, phase)
                matched = rulings_by_key.get(key)
                if matched is None:
                    return None
                if matched[0] != proposal.outcome:
                    raise PenaltyResolutionUnavailable("pinned ruling outcome mismatch: " + repr(key))
                return dict(matched[1])

        return PenaltyGameController(
            sampler=sampler, game_seed=seed,
            team_identity={"A": snapshot["schedule"]["home_team"],
                           "B": snapshot["schedule"]["away_team"]},
            ruling_provider=provider, rule_era=int(snapshot["schedule"]["season"]))

    reference.penalty_controller_factory = penalty_factory


def _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan):
    """One seed; return only requested outputs, never the model."""
    detail = None
    record = None
    record_error = None
    seed_decisions = []
    seed_diagnostics = {}
    playcall = {} if getattr(args, "boxscore_profile", None) is not None else None
    try:
        record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
                           seed_decisions if getattr(args, "decisions_out", None) else None,
                           seed_diagnostics if (args.experimental_profile or getattr(getattr(reference, "contextual_sampler", None), "row_conditioning_method", "legacy") != "legacy") else None,
                           playcall)
        status = record.get("status", "unknown")
        blocker = record.get("blocker")
        valid = record.get("valid_full_game") is True and record.get("complete_game") is True
        reached_reg = bool(record.get("regulation_end_reached"))
        release = record.get("forecast_release_validated")
        penalty_research = (record.get("penalty_model_coverage") or {}).get("enabled") is True
        if valid:
            if release is True and not penalty_research:
                score_scope = "release_validated_final"
            elif release is False or penalty_research:
                score_scope = "research_mechanically_verified_final"
            else:
                score_scope = "valid_final"
        else:
            score_scope = "regulation_end_only" if reached_reg else "partial"
        # The overtime subrecord captures the score at the end of regulation.
        # Keep that diagnostic independent from the final, possibly overtime,
        # score and from snapshot evidence classification.
        regulation_points = ((record.get("overtime") or {}).get("regulation_points")
                             or record.get("points", {}))
        regulation_home = regulation_points.get("A")
        regulation_away = regulation_points.get("B")
        tied_reg = bool(reached_reg and regulation_home is not None
                        and regulation_away is not None
                        and regulation_home == regulation_away)
        row = {
            "seed": seed, "status": status, "blocker": blocker,
            "valid_full_game": valid, "complete_game": bool(record.get("complete_game")),
            "regulation_end_reached": reached_reg, "tied_at_regulation_end": tied_reg,
            "regulation_home_points": regulation_home,
            "regulation_away_points": regulation_away,
            "home_points": record["points"]["A"], "away_points": record["points"]["B"],
            "score_scope": score_scope,
        }
        if release is not None or penalty_research:
            row["forecast_release_validated"] = release
            row["research_only_penalty_model"] = penalty_research
        if seed_diagnostics:
            row["execution_diagnostics"] = seed_diagnostics
        if record.get("blocked_attempt"):
            row["blocked_context"] = _blocked_context(record["blocked_attempt"])
        configured_method = (get_model(args.model).get("experimental_flags", {}).get("row_conditioning_method")
                             if getattr(args, "model", None) else None)
        if valid and configured_method and not ((seed_diagnostics.get("row_conditioning") or {}).get("method_counts") or {}).get(configured_method):
            raise ModelPackError("RUN_ROW_CONDITIONING_NOT_EXERCISED")
        if valid and playcall is not None:
            # The model's own schema-6 box score, built as the source batch builds it for --export-boxscores.
            outcome = dict(row, playcall=playcall.get("summary"))
            box = importlib.import_module("slc_outputs").build_boxscore(
                seed, outcome, record, snapshot, args.boxscore_profile, None)
            if box["reconciliation"]["status"] != "passed":
                raise ModelPackError(f"STAT_ACCOUNTING: seed={seed}: {box['reconciliation']}")
            row["boxscore"] = box
        if args.with_player_lines:
            stats = record.get("stats") or {}
            detail = {"seed": seed, "players": stats.get("player", []),
                      "statistical_availability": stats.get("statistical_availability") or {}}
    except Exception as exc:
        # Table-access attempts are packaging defects, not per-seed model failures.
        if "PORTABLE_RUNTIME_SOURCE_" in str(exc):
            raise
        record_error = f"{type(exc).__name__}: {str(exc)[:500]}"
        row = {
            "seed": seed, "status": "simulation_error", "blocker": None,
            "valid_full_game": False, "complete_game": False,
            "regulation_end_reached": False, "tied_at_regulation_end": False,
            "regulation_home_points": None, "regulation_away_points": None,
            "home_points": None, "away_points": None, "score_scope": "none",
            "error": f"{type(exc).__name__}: {str(exc)[:500]}",
        }

    return (row, detail,
            {"seed": seed, "record": record, "error": record_error} if args.records_out else None,
            {"seed": seed, "model_id": args.model, "decisions": seed_decisions, "error": record_error}
            if getattr(args, "decisions_out", None) else None)


# Inherited once via fork; only seed integers enter the executor queue.
_FORK_SEED_JOB = None


def _fork_seed(seed):
    if _FORK_SEED_JOB is None:
        raise ModelPackError("SHARED_WORKER_REFERENCE_MISSING")
    return _FORK_SEED_JOB(seed)


def _seed_results(seeds, run_seed, *, workers, research=False, accept_row=None):
    """Ordered, bounded fork waves; no further wave after a strict failure."""
    if type(workers) is not int or workers < 1:
        raise ModelPackError("INVALID_RUNTIME_WORKER_COUNT")
    accept_row = accept_row or (lambda row: row["valid_full_game"])
    if workers == 1:
        for seed in seeds:
            result = run_seed(seed)
            yield result
            if not research and not accept_row(result[0]):
                return
        return

    import multiprocessing
    import threading
    from concurrent.futures import ProcessPoolExecutor
    global _FORK_SEED_JOB
    if (sys.platform != "linux" or "fork" not in multiprocessing.get_all_start_methods()
            or threading.active_count() != 1 or _FORK_SEED_JOB is not None):
        raise ModelPackError("SHARED_WORKERS_REQUIRE_SINGLE_THREADED_LINUX_PARENT")
    _FORK_SEED_JOB = run_seed
    try:
        pending = iter(seeds)
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("fork")) as pool:
            width = 1
            while True:
                wave = list(islice(pending, width))
                if not wave:
                    return
                results = list(pool.map(_fork_seed, wave, chunksize=1))
                if [result[0]["seed"] for result in results] != wave:
                    raise ModelPackError("SHARED_WORKER_SEED_CENSUS_MISMATCH")
                yield from results
                if not research and any(not accept_row(result[0]) for result in results):
                    return
                width = workers
    finally:
        _FORK_SEED_JOB = None


def _open_jsonl(stack, destination):
    if destination is None:
        return None
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    return stack.enter_context(path.open("x"))


def _bind_game_kickers(sampler, snapshot, slc_engine):
    """Resolve this game's field-goal kickers from the pack's league kicker table.

    The table holds every team's active kicker for the week, so the kicker map follows the game being run,
    not the game the pack was built from. A team missing from the table raises here, before any seed runs.
    """
    fg = getattr(sampler, "fg_kicker", None)
    if fg is None:
        return
    schedule = snapshot["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    fg["kickers"] = {label: fg["table"].kicker(season, week, team)
                     for label, team in slc_engine.side_teams(snapshot).items()}


def _run(args, engine_dir):
    model = get_model(args.model)
    if not model.get("runtime_supported", False):
        raise ModelPackError("MODEL_PACKAGE_NOT_ENABLED: " + args.model)
    engine_root = Path(engine_dir)
    print(f"MODEL_LOAD_STARTED model={args.model}", file=sys.stderr, flush=True)
    reference, snapshot, manifest, config = load_pack(
        args.pack, expected_sha256=args.pack_sha256,
        expected_code_commit=model["code_commit"], engine_dir=engine_root)
    print(f"MODEL_LOAD_COMPLETE model={args.model}", file=sys.stderr, flush=True)
    if manifest["model_id"] != args.model:
        raise ModelPackError("MODEL_ID_MISMATCH")
    flags = model.get("experimental_flags", {})
    # A game-independent pack records its per-game overlays (possibly none) instead of a build game's blend.
    game_independent = "game_overlays" in config
    overlays = config.get("game_overlays") or {}
    if overlays and not game_independent:
        raise ModelPackError("GAME_OVERLAYS_WITHOUT_GAME_INDEPENDENT_PACK")
    if args.game_inputs and not game_independent:
        raise ModelPackError("GAME_INPUTS_NEED_GAME_INDEPENDENT_PACK: legacy packs carry their build game's inputs")
    score_evidence = config.get("score_source_evidence") or {}
    score_scope = score_evidence.get("score_source_scope")
    if score_scope != manifest.get("score_source_scope"):
        raise ModelPackError("PACKED_SCORE_SOURCE_SCOPE_MISMATCH")
    if score_evidence.get("additional_revised_inputs", []) != manifest.get("additional_revised_inputs", []):
        raise ModelPackError("PACKED_INPUT_REVISION_SCOPE_MISMATCH")
    revised_scores = score_scope == "retrospective_score_revision" or bool(manifest.get("additional_revised_inputs"))
    if game_independent:
        # The build game's score evidence does not apply. This game's score file has no release
        # evidence here, and unknown release evidence is not a prospective forecast.
        revised_scores = "season_adaptation" in overlays
    research_penalties = flags.get("research_only_penalties") is True
    if research_penalties and (manifest.get("experimental_flags") or {}).get("research_only_penalties") is not True:
        raise ModelPackError("PACKED_RESEARCH_PENALTY_SCOPE_MISMATCH")
    if flags.get("matchup_bound"):
        if manifest.get("game_id") != args.game and not game_independent:
            raise ModelPackError("MATCHUP_BOUND_PACK_GAME_MISMATCH: build a pack for this matchup")
        if args.experimental_profile:
            raise ModelPackError("MATCHUP_BOUND_PACK_ALREADY_CONFIGURED")
        if manifest.get("experimental_flags") != flags:
            raise ModelPackError("MATCHUP_BOUND_PACK_CONFIGURATION_MISMATCH")
        sampler = getattr(reference, "contextual_sampler", None)
        if flags.get("row_conditioning_method") and getattr(sampler, "row_conditioning_method", None) != flags["row_conditioning_method"]:
            raise ModelPackError("PACKED_ROW_CONDITIONING_MISMATCH")
        if getattr(getattr(sampler, "participation_field", None), "entry_current", None) is not True:
            raise ModelPackError("PACKED_HE_MISMATCH")
    enabled = set(manifest.get("enabled_layers") or ())
    if model["family"] == "v1.7" and "penalty_proposal_and_enforcement" not in enabled:
        raise ModelPackError("PACKED_V17_PENALTY_LAYER_MISSING: rebuild package")
    if model["family"] == "v1.6" and "current_streak_context" not in enabled:
        raise ModelPackError("PACKED_V16_STREAK_LAYER_MISSING: rebuild package")
    sampler = getattr(reference, "contextual_sampler", None)
    if getattr(sampler, "source_support_artifact", None):
        groups = getattr(sampler, "portable_backoff_groups", None)
        if not groups:
            raise ModelPackError("MATERIALIZED_BACKOFF_SUPPORT_MISSING: rebuild package")
        history = importlib.import_module("slc_materialized_history")

        def bundled_backoff_ids(artifact, variant, level, outcome_class, key):
            if (artifact, variant) != (sampler.source_support_artifact, sampler.source_support_variant):
                raise ModelPackError("MATERIALIZED_BACKOFF_VARIANT_MISMATCH")
            return groups.get((level, outcome_class, key), ())

        history.backoff_ids = bundled_backoff_ids
    _attach_runtime_adapters(reference, config, args.model)
    snapshot_loader = importlib.import_module("pregame_snapshot")
    try:
        snapshot_payload = json.loads(args.snapshot.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelPackError("RUNTIME_SNAPSHOT_UNREADABLE: " + str(exc)) from exc
    runtime_model_inputs = (snapshot_payload.get("runtime_model_inputs")
                            if isinstance(snapshot_payload, dict) else None)
    runtime_snapshot = load_snapshot_for_run(snapshot_loader, args.snapshot)
    if (flags.get("matchup_bound") and not game_independent
            and runtime_snapshot.get("snapshot_sha256") != config.get("build_source_snapshot_sha256")):
        raise ModelPackError("MATCHUP_BOUND_PACK_SNAPSHOT_MISMATCH")
    if revised_scores and not game_independent and (score_evidence.get("snapshot_sha256") != runtime_snapshot.get("snapshot_sha256")
                           or score_evidence.get("game_id") != args.game):
        raise ModelPackError("RECONSTRUCTION_SCORE_SOURCE_SNAPSHOT_MISMATCH")
    # RNG v2's pregame identity is captured before the reference attaches or
    # reseals model metadata. Keep the supplied snapshot hash for the RNG plan;
    # the mutable snapshot below may be resealed to record the loaded reference.
    pregame_state_sha256 = runtime_snapshot["snapshot_sha256"]
    research = bool(getattr(args, "allow_invalid_research", False))
    snapshot_verified = require_verified_snapshot(runtime_snapshot, research)
    runtime_schedule = runtime_snapshot["schedule"]
    if runtime_schedule["game_id"] != args.game:
        raise ModelPackError("RUNTIME_SNAPSHOT_GAME_ID_MISMATCH")
    cutoff = manifest.get("training_cutoff") or {}
    eligible_before = cutoff.get("eligible_before") or []
    if len(eligible_before) != 2 or int(runtime_schedule["season"]) != int(eligible_before[0]):
        raise ModelPackError("RUNTIME_SNAPSHOT_TRAINING_SEASON_MISMATCH")
    if int(runtime_schedule["week"]) < int(eligible_before[1]):
        raise ModelPackError("RUNTIME_SNAPSHOT_BEFORE_TRAINING_CUTOFF")
    packed_model_reference = (snapshot or {}).get("model_reference") or {}
    snapshot = runtime_snapshot
    # The model implementation is imported only from the extracted package tree.
    gs = importlib.import_module("game_state")
    try:
        slc_engine = importlib.import_module("slc_engine")
    except ModuleNotFoundError as e:
        if e.name != "slc_engine":
            raise
        slc_engine = None
    applied_overlays = {}
    if slc_engine is not None and slc_engine.is_slc(reference):
        reference.contextual_sampler.side_teams = slc_engine.side_teams(snapshot)
        _apply_game_overlays(reference, snapshot, overlays, args.game_inputs, "tables", applied_overlays)
        _bind_game_kickers(reference.contextual_sampler, snapshot, slc_engine)
    elif overlays:
        raise ModelPackError("GAME_OVERLAYS_NEED_SLC_REFERENCE")
    if "current_streak_context" in manifest.get("enabled_layers", []):
        sampler = getattr(reference, "contextual_sampler", None)
        if sampler is None or not hasattr(sampler, "current_streak"):
            raise ModelPackError("PACKED_CURRENT_STREAK_SAMPLER_MISSING")
        streak_splits = importlib.import_module("streak_splits")
        team_codes = importlib.import_module("nfl_team_codes")
        sampler.current_streak = current_streaks_for_snapshot(
            snapshot, team_codes, streak_splits, runtime_model_inputs)
        if hasattr(sampler, "current_streak_as_published"):
            # Engines with this attribute (slc_engine.current_streaks) look streaks up through TeamKeyed and describe()
            # the table as published; that description keys the v2 random streams, so it must be this game's table.
            sampler.current_streak_as_published = dict(sampler.current_streak)
            sampler.current_streak = team_codes.TeamKeyed(sampler.current_streak_as_published.items())
        streak_context = snapshot["model_reference"]["current_streak_context"]
        optional_hashes = getattr(sampler, "optional_input_sha256", None)
        if not isinstance(optional_hashes, dict) or not streak_context.get("source_sha256"):
            raise ModelPackError("PACKED_CURRENT_STREAK_PROVENANCE_MISSING")
        optional_hashes["current_streak_file"] = streak_context["source_sha256"]
    # The source loader blends the season after every table and the streaks are bound.
    _apply_game_overlays(reference, snapshot, overlays, args.game_inputs, "season", applied_overlays)
    if slc_engine is not None and slc_engine.is_slc(reference):
        # The source loader records this manifest once, in e2_reference.load right after it binds the matchup,
        # before the SLC layers attach; the fingerprint then hashes that early manifest. Of it, only the matchup
        # differs between games (side_teams), so keep the packed manifest and rebind that field. A full describe()
        # here would add the later layers' blocks, change the fingerprint and, through the reseal, the v1 seeds.
        describe_sampler = getattr(reference.contextual_sampler, "describe", None)
        packed_manifest = getattr(reference, "contextual_pool_manifest", None)
        if isinstance(packed_manifest, dict) and "side_teams" in packed_manifest and callable(describe_sampler):
            reference.contextual_pool_manifest = dict(packed_manifest, side_teams=describe_sampler()["side_teams"])
        elif callable(describe_sampler):
            reference.contextual_pool_manifest = describe_sampler()
    # Legacy loading fingerprints the fully resolved reference after attaching
    # matchup context, then binds that fingerprint into the frozen snapshot.
    # Reproduce that step without reopening any historical source tables.
    packed_inputs = getattr(reference, "model_inputs", None) or {}
    if "play_extras_sha256" in packed_inputs:
        reference_loader = importlib.import_module("e2_reference")
        reference.model_inputs = _fingerprint_frozen_reference(reference, reference_loader)
        snapshot["model_reference"]["observed_reference"] = reference.model_inputs
        snapshot["model_reference"]["pool_scope"] = reference.pool_scope
        if "geometry_filter" in packed_model_reference:
            # Some engines (v1.6) record their turnover geometry policy here before the reseal. It is the
            # engine's constant, so the build snapshot's value holds for every game, and the seal depends on it.
            snapshot["model_reference"]["geometry_filter"] = packed_model_reference["geometry_filter"]
        snapshot_loader.reseal(snapshot)
    try:
        rng_protocol = importlib.import_module("rng_protocol")
    except ModuleNotFoundError as exc:
        if exc.name != "rng_protocol":
            raise
        # Older pinned engines predate the optional RNG v2 module. Their exact
        # legacy behavior is v1: seed-local draws key directly from the snapshot.
        class _LegacyRngProtocol:
            V1 = "v1"

            @staticmethod
            def plan(scheme, _pregame_sha, _reference, _description):
                if scheme != "v1":
                    raise ModelPackError("PORTABLE_RNG_PROTOCOL_UNSUPPORTED_BY_ENGINE")

                class _Plan:
                    scheme = "v1"
                    paired = False

                    @staticmethod
                    def seed_root(_snapshot):
                        return None

                    @staticmethod
                    def manifest():
                        return {"scheme": "v1", "stream_key": "snapshot_sha256 (legacy engine behavior)"}

                return _Plan()

        rng_protocol = _LegacyRngProtocol
    configured_rng = (config.get("rng_protocol") or {}).get("scheme") or rng_protocol.V1
    scheme = args.rng_protocol or configured_rng
    experimental_configuration = None
    experimental_method = None
    if args.experimental_profile:
        if args.model != "v2" or slc_engine is None or not slc_engine.is_slc(reference):
            raise ModelPackError("EXPERIMENTAL_V2_PROFILE_REQUIRES_V2_SLC_PACK")
        profiles = {
            "v2_legacy": ("legacy", False),
            "v2_simplified": ("disabled", True),
            "v2_support_aware": ("support_aware", True),
            "v2_soft_conditioning": ("soft", True),
        }
        if args.experimental_profile not in profiles:
            raise ModelPackError("EXPERIMENTAL_V2_PROFILE_UNKNOWN")
        experimental_method, disable_common_context = profiles[args.experimental_profile]
        sampler = reference.contextual_sampler
        if disable_common_context:
            sampler.current_streak = {}
            sampler.point_shifts = None
        common_base = ({
            "current_streak_context": "disabled",
            "point_split_shifts": "disabled",
            "formation_choice": "preserved",
            "dirichlet_player_shares": "preserved",
            "label_participant_allocation": "preserved",
            "roster_eligibility": "preserved",
            "team_and_player_strength": "preserved",
            "participation_lineup": "unchanged_from_frozen_v2",
            "mandatory_legality_cutoff_roster_constraints": "preserved",
        } if disable_common_context else {})
        parameters = {
            "v2_legacy": {},
            "v2_simplified": {
                "optional_historical_row_filters": "all_disabled",
                "optional_conditions": ["formation", "coverage", "streak"]
                                        + [f"decision_label:{category}" for category in "ABCDEFGHIJKLMN"]
                                        + ["qb_target_role", "exact_yardline"],
            },
            "v2_support_aware": {
                "minimum_candidates": 20,
                "minimum_effective_sample_size": 10.0,
                "relaxation": "explicit_and_audited",
                "filter_order_dependence": "measured",
                "optional_conditions": ["formation", "coverage", "streak"]
                                        + [f"decision_label:{category}" for category in "ABCDEFGHIJKLMN"]
                                        + ["qb_target_role", "exact_yardline"],
            },
            "v2_soft_conditioning": {
                "maximum_condition_weight": 4.0,
                "shrinkage_prior_n": 25.0,
                "combination": "bounded_geometric_mean",
                "filter_order_dependence": "measured",
                "effective_sample_size_and_probability_concentration": "reported",
                "optional_conditions": ["formation", "coverage", "streak"]
                                        + [f"decision_label:{category}" for category in "ABCDEFGHIJKLMN"]
                                        + ["qb_target_role", "exact_yardline"],
            },
        }
        experimental_configuration = {
            "profile_id": args.experimental_profile,
            "row_conditioning_method": experimental_method,
            "model_id": args.model,
            "base_package_sha256": args.pack_sha256,
            "pregame_state_sha256": pregame_state_sha256,
            "rng_scheme": scheme,
            "common_base": common_base,
            "parameters": parameters[args.experimental_profile],
            "overlay": manifest.get("experimental_overlay"),
            "portable_runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
        config_bytes = json.dumps(experimental_configuration, sort_keys=True,
                                  separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        experimental_configuration["config_sha256"] = hashlib.sha256(config_bytes).hexdigest()
    playcall_description = slc_engine.describe(reference) if slc_engine is not None else None
    runtime_profile = config.get("model_profile")
    resolution = config.get("profile_resolution")
    if resolution:
        # As the source batch does after loading: this game's profile manifest, from the model's own builder.
        runtime_profile = importlib.import_module("slc_config").build_manifest(
            resolution["resolved"], playcall_description, snapshot,
            {"mode": "prospective_snapshot", "snapshot_sha256": snapshot["snapshot_sha256"],
             "recorded_cutoff_utc": snapshot["as_of"], "snapshot_evaluation": snapshot.get("evaluation"),
             "archive_validation": None})
        runtime_profile.update(resolution["extra"])
    args.boxscore_profile = None
    if getattr(args, "export_boxscores", False):
        if slc_engine is None or not slc_engine.is_slc(reference) or not runtime_profile:
            raise ModelPackError("BOXSCORE_EXPORT_NEEDS_SLC_PROFILE")
        args.boxscore_profile = runtime_profile
    # The source batch keys RNG v2 streams on the engine's own pregame-state hash (simulation inputs without the
    # content seal, build time or model reference), not on the seal; use the same function so seeds match source.
    state_hash = getattr(rng_protocol, "pregame_state_sha256", None)
    rng_pregame_sha256 = state_hash(snapshot) if callable(state_hash) else pregame_state_sha256
    rng_plan = rng_protocol.plan(scheme, rng_pregame_sha256, reference,
                                 playcall_description)
    rng_manifest = rng_plan.manifest()
    if (args.expected_stream_root_sha256 is not None
            and rng_manifest.get("stream_root_sha256") != args.expected_stream_root_sha256):
        reference_digest = getattr(rng_protocol, "reference_data_sha256", lambda _ref: "unavailable")
        layer_digest = getattr(rng_protocol, "layer_table_sha256", lambda _description: "unavailable")
        raise ModelPackError(
            "EXPECTED_STREAM_ROOT_MISMATCH: expected="
            + str(args.expected_stream_root_sha256)
            + " actual=" + str(rng_manifest.get("stream_root_sha256"))
            + " pregame_state_sha256=" + str(rng_manifest.get("pregame_state_sha256"))
            + " model_input_sha256=" + str(rng_manifest.get("model_input_sha256"))
            + " reference_data_sha256=" + reference_digest(reference)
            + " layer_tables_sha256=" + layer_digest(playcall_description))
    if experimental_method is not None:
        # Calculate the paired stream root from the common base, before varying
        # the treatment. All row-conditioning arms therefore share named streams.
        reference.contextual_sampler.row_conditioning_method = experimental_method
    aggregation = importlib.import_module("pregame_batch")
    rows = []
    details = []
    if getattr(args, "decisions_out", None):
        sampler = getattr(reference, "contextual_sampler", None)
        if sampler is None:
            raise ModelPackError("DECISION_TRACE_SAMPLER_MISSING")
        if hasattr(sampler, "trace_outcome_probabilities"):
            sampler.trace_outcome_probabilities = True
    workers = min(getattr(args, "workers", 1), args.games)

    def run_one(seed):
        return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)

    def accept_row(row):
        return accepted_full_game_row(row, research_penalties=research_penalties)

    # Keep large optional traces off the heap.
    with ExitStack() as stack:
        records_stream = _open_jsonl(stack, args.records_out)
        decisions_stream = _open_jsonl(stack, getattr(args, "decisions_out", None))
        attempts_stream = _open_jsonl(stack, getattr(args, "attempts_out", None))
        for row, detail, seed_record, decision_record in _seed_results(
                range(args.seed_start, args.seed_start + args.games), run_one,
                workers=workers, research=research, accept_row=accept_row):
            rows.append(row)
            if attempts_stream is not None:
                json.dump({'seed': row['seed'], 'result': row, 'player_boxscore': detail},
                          attempts_stream, sort_keys=True)
                attempts_stream.write('\n')
                attempts_stream.flush()
            if len(rows) == 1 or len(rows) % 10 == 0 or len(rows) == args.games or not row['valid_full_game']:
                print(f"SEED_PROGRESS attempted={len(rows)}/{args.games} seed={row['seed']} "
                      f"valid={sum(bool(item['valid_full_game']) for item in rows)}", file=sys.stderr, flush=True)
            if detail is not None:
                details.append(detail)
            if records_stream is not None:
                json.dump(seed_record, records_stream, sort_keys=True)
                records_stream.write("\n")
                records_stream.flush()
            if decisions_stream is not None:
                json.dump(decision_record, decisions_stream, sort_keys=True)
                decisions_stream.write("\n")
                decisions_stream.flush()
            if not research and not accept_row(row):
                print(f"INVALID_SEED_ABORT seed={row['seed']} status={row['status']} blocker={row.get('blocker')} "
                      f"error={row.get('error')}; no further seed wave after this one", file=sys.stderr, flush=True)
    attempted = len(rows)
    summary = aggregation.summarize_outcomes(rows, attempted)
    # The frozen engine aggregator excludes any game tied at regulation, even
    # when overtime completed. Keep its football behavior frozen and correct
    # only the portable runner's full-game reporting boundary.
    summary = _include_completed_overtime(summary, rows, attempted, aggregation)
    failed = (attempted != args.games or summary["valid_full_games"] != args.games
              or not all(accept_row(row) for row in rows))
    summary["attempted_games"] = attempted
    summary["requested_games"] = args.games
    summary["valid_full_game_coverage"] = summary["valid_full_games"] / args.games
    regulation_diagnostics = {
        "games_reaching_regulation_end": sum(row["regulation_end_reached"] for row in rows),
        "games_tied_at_regulation_end": sum(row["tied_at_regulation_end"] for row in rows),
        "regulation_scores_by_seed": [
            {"seed": row["seed"], "home_points": row["regulation_home_points"],
             "away_points": row["regulation_away_points"]}
            for row in rows if row["regulation_end_reached"]
        ],
    }
    payload = {
        "schema": "lp-slc-portable-simulation-1",
        "pack": {"sha256": args.pack_sha256, "model_id": manifest["model_id"],
                 "source_commit": manifest["model_code_commit"],
                 "reference_sha256": manifest["reference_sha256"],
                 "build_game_id": manifest["game_id"],
                 "build_snapshot_sha256": manifest["snapshot_sha256"]},
        "game_id": args.game, "as_of_utc": snapshot["as_of"],
        "snapshot_sha256": pregame_state_sha256,
        "runtime_snapshot_sha256": snapshot["snapshot_sha256"],
        "snapshot_verified": snapshot_verified,
        "snapshot_class": (runtime_snapshot.get("evaluation") or {}).get("class"),
        "run_class": ("research" if research else "cutoff_filtered_reconstruction"
                      if revised_scores else "verified_snapshot_research_batch"
                      if research_penalties else "verified_snapshot_batch"),
        "score_source_evidence": (None if game_independent else score_evidence or None),
        "game_overlays": applied_overlays if game_independent else None,
        # The fingerprint after this game's overlays; the source batch records the same value as observed_reference.
        "runtime_reference_sha256": (getattr(reference, "model_inputs", None) or {}).get("sha256"),
        "runtime_reference": getattr(reference, "model_inputs", None),
        "runtime_configuration_hash": (runtime_profile or {}).get("configuration_hash"),
        # Per-game state the fingerprint does not cover; the source batch reports both under playcall_layer.
        "runtime_season_blend": getattr(getattr(reference, "contextual_sampler", None), "season_blend_manifest", None),
        "runtime_current_streak": getattr(getattr(reference, "contextual_sampler", None), "current_streak", None),
        # The resealed snapshot's model block; for v1-family engines its seal keys every seed's draws.
        "runtime_model_reference": snapshot.get("model_reference"),
        # The source batch reports this as contextual_pool_manifest; it is part of the fingerprint.
        "runtime_contextual_pool_manifest": getattr(reference, "contextual_pool_manifest", None),
        "game_inputs": {name: {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                        for name, path in args.game_inputs.items()},
        "forecast_eligible": bool(snapshot_verified and not research and not research_penalties and not revised_scores),
        "run_status": ("incomplete" if failed else "complete"),
        "rng_protocol": rng_manifest,
        "experimental_configuration": experimental_configuration,
        "execution": {"workers": workers, "reference_loads": 1,
                      "mode": "fork_copy_on_write" if workers > 1 else "serial",
                      "strict_failure_boundary": "submitted_wave" if workers > 1 else "seed"},
        "simulation": {"requested_games": args.games, "attempted_games": attempted,
                       "valid_full_games": summary["valid_full_games"],
                       "seed_start": args.seed_start, "seed_end_inclusive": args.seed_start + args.games - 1},
        "summary": summary,
        "player_lines_available": bool(args.with_player_lines),
        "regulation_end_diagnostics": regulation_diagnostics,
    }
    if args.with_player_lines:
        payload["player_boxscores_by_seed"] = details
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"wrote {output}: {summary['valid_full_games']}/{args.games} complete valid games; {attempted} attempted")
    return 1 if failed and not research else 0


def main(argv=None):
    import runtime_provenance
    runtime_provenance.enforce()  # refuse a wrong interpreter or package set before any work
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", required=True, help="registered model ID")
    ap.add_argument("--game", required=True, help="game ID for this simulation")
    ap.add_argument("--snapshot", type=Path, required=True,
                    help="hash-pinned pregame snapshot, optionally wrapped with frozen runtime_model_inputs")
    ap.add_argument("--pack", required=True)
    ap.add_argument("--pack-sha256", required=True, help="independent pack hash from trusted build manifest")
    ap.add_argument("--games", type=int, required=True)
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1,
                    help="Linux: fork seed workers from one loaded model; default 1 (serial)")
    ap.add_argument("--allow-invalid-research", action="store_true",
                    help="explicit diagnostic mode: allow unverified inputs and continue after invalid seeds; not a forecast")
    ap.add_argument("--rng-protocol", choices=("v1", "v2"), default=None,
                    help="override the pack's recorded RNG scheme; V1 default remains unchanged")
    ap.add_argument("--expected-stream-root-sha256", default=None,
                    help="for RNG v2, reject the run before seeds if its computed stream root differs")
    ap.add_argument("--experimental-profile",
                    choices=("v2_legacy", "v2_simplified", "v2_support_aware", "v2_soft_conditioning"),
                    default=None,
                    help="registered V2 row-conditioning experiment; treatment arms share a common base")
    for name, help_text in GAME_INPUTS.items():
        ap.add_argument("--" + name.replace("_", "-"), type=Path, help=help_text)
        ap.add_argument("--" + name.replace("_", "-") + "-sha256")
    ap.add_argument("--out", required=True)
    ap.add_argument("--with-player-lines", dest="with_player_lines", action="store_true", default=True,
                    help="retain player box stats for each seed in output (the default)")
    ap.add_argument("--export-boxscores", action="store_true",
                    help="embed the model's schema-6 box score in each valid outcome, as the source batch does")
    ap.add_argument("--no-player-lines", dest="with_player_lines", action="store_false",
                    help="leave player box stats out of the output")
    ap.add_argument("--records-out", type=Path,
                    help="write each full per-seed game record as JSONL for exact parity checks")
    ap.add_argument("--attempts-out", type=Path,
                    help="stream compact per-seed results and player box scores as JSONL")
    ap.add_argument("--decisions-out", type=Path,
                    help="write per-seed play-call decisions and available probability stages as JSONL")
    args = ap.parse_args(argv)
    if args.games < 1 or args.seed_start < 0 or args.workers < 1:
        ap.error("games and workers must be positive and seed-start nonnegative")
    if args.workers > 1:
        if sys.platform != "linux":
            ap.error("--workers > 1 requires Linux fork copy-on-write")
        for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                     "BLIS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[name] = "1"
    outputs = [Path(args.out), *[path for path in (args.records_out, args.decisions_out) if path is not None]]
    if len({path.resolve() for path in outputs}) != len(outputs) or any(path.exists() for path in outputs):
        ap.error("output paths must be distinct and must not already exist")
    args.game_inputs = {}
    for name in GAME_INPUTS:
        path, sha = getattr(args, name), getattr(args, name + "_sha256")
        if (path is None) != (sha is None):
            ap.error(f"--{name.replace('_', '-')} needs its -sha256")
        if path is not None:
            args.game_inputs[name] = _pinned_game_input(path, sha)
    # Fail if imports or any seed execution tries to reach source data.
    _forbid_source_table_reads(args.game_inputs.values())
    with tempfile.TemporaryDirectory(prefix="slc-model-runtime-") as temporary:
        return _run(args, temporary)


if __name__ == "__main__":
    raise SystemExit(main())
