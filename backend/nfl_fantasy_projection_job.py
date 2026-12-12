#!/usr/bin/env python3
"""Persist append-only Opportunity Fantasy V1 rankings from a frozen slate input."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

import migrate_player_projection_tables as migration
import nfl_fantasy_projection_baseline as model
import nfl_fantasy_lifecycle as lifecycle

FORMATS = {"ppr": 1.0, "half_ppr": 0.5, "standard": 0.0}


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def verify_sources(db_path, slate, now):
    """Rebuild from the raw captures; a caller-supplied status string is not evidence."""
    import build_nfl_opportunity_slate as builder
    sources = slate.get("sources", {})
    directory = sources.get("source_directory")
    if not directory:
        raise ValueError("raw source directory required; rebuild old frozen input")
    rebuilt = builder.build(db_path, directory, slate["season"], slate["week"], now=now)
    if rebuilt != slate:
        raise ValueError("frozen slate does not match current raw captures and canonical identities")


def run(db_path: str, input_path: str, *, dry_run: bool = False) -> dict:
    input_file = Path(input_path)
    raw = input_file.read_bytes()
    slate = json.loads(raw)
    model.validate_slate(slate)
    source_status = slate.get("source_status", "retrospective_or_unverified")
    if source_status != "prospective_verified":
        raise ValueError(f"input is not a verified prospective slate: {source_status}")
    input_hash = hashlib.sha256(raw).hexdigest()
    now = lifecycle.utcnow()
    verify_sources(db_path, slate, now)
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + ("?mode=ro" if dry_run else "?mode=rw"),
                          uri=True, timeout=30)
    try:
        if not dry_run:
            migration.migrate(con)
        con.execute("BEGIN" if dry_run else "BEGIN IMMEDIATE")
        lifecycle.assert_publishable(con, slate, lifecycle.utcnow())
        projections = []
        loaded_history = model.load_history(con, slate["season"], slate["week"])
        history_hash = loaded_history[1]
        for scoring_format, points_per_catch in FORMATS.items():
            forecast = model.forecast(con, slate, league_size=12,
                                      reception_points=points_per_catch,
                                      loaded_history=loaded_history)
            for p in forecast["players"]:
                projections.append((p, scoring_format, forecast))
        if not projections:
            raise ValueError("verified slate produced no player projections")
        generated = lifecycle.utcnow()
        lifecycle.assert_publishable(con, slate, generated)
        generated_at = generated.isoformat()
        run_id = "opfv1-{}-w{:02d}-{}-{}".format(
            slate["season"], slate["week"], generated_at.replace(":", "").replace("-", ""), uuid.uuid4().hex[:8])
        if dry_run:
            return {"run_id": run_id, "model_version": model.VERSION, "season": slate["season"],
                    "week": slate["week"], "as_of": slate["as_of"], "input_sha256": input_hash,
                    "history_sha256": history_hash, "players_per_format": len(projections)//len(FORMATS),
                    "rows": len(projections), "source_status": source_status}

        source_manifest = json.dumps(slate.get("sources", {}), sort_keys=True, separators=(",", ":"))
        con.execute("""INSERT INTO nfl_fantasy_projection_runs
            (run_id,league,season,week,model_version,as_of,generated_at,source_status,input_sha256,
             history_sha256,source_manifest_json,projection_count)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (run_id, "nfl", slate["season"], slate["week"], model.VERSION, slate["as_of"],
             generated_at, source_status, input_hash, history_hash, source_manifest, len(projections)))
        rows = []
        for p, scoring_format, forecast in projections:
            stats = p["stats"]
            rows.append((run_id, "nfl", slate["season"], slate["week"], p["game_id"],
                         p["player_id"], p.get("name") or "", p["team"], next(
                             (g["home"] if p["team"] == g["away"] else g["away"]
                              for g in slate["games"] if g["game_id"] == p["game_id"]), None),
                         p["position"], scoring_format, p["fantasy_points"], p["position_rank"],
                         p["flex_rank"], p["position_tier"], p["availability"], p["p_available"],
                         p["prior_games"], json.dumps(stats, sort_keys=True, separators=(",", ":")),
                         input_hash))
        con.executemany("""INSERT INTO nfl_fantasy_projections
            (run_id,league,season,week,game_id,player_id,player_name,team,opponent,position,scoring_format,
             fantasy_points,position_rank,flex_rank,fantasy_tier,availability,p_available,prior_games,
             stats_json,input_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", rows)
        # Refuse a run that crossed a kickoff while computing or inserting rows.
        lifecycle.assert_publishable(con, slate, lifecycle.utcnow())
        con.commit()
        return {"run_id": run_id, "model_version": model.VERSION, "season": slate["season"],
                "week": slate["week"], "as_of": slate["as_of"], "input_sha256": input_hash,
                "history_sha256": history_hash, "rows": len(rows), "source_status": source_status}
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    ap.add_argument("--input", required=True, help="frozen Opportunity V1 slate JSON")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    print(json.dumps(run(args.db, args.input, dry_run=args.dry_run), sort_keys=True))


if __name__ == "__main__":
    main()
