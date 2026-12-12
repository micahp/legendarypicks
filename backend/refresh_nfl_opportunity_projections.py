#!/usr/bin/env python3
"""Scheduled Opportunity Fantasy V1 refresh: capture sources, freeze a slate, append a run.

Order is fixed and every step must succeed before the next one starts:
  1. resolve the upcoming week from the dev schedule (read-only)
  2. capture fresh raw sources into a new directory   (capture_nfl_opportunity_sources.py)
  3. freeze a new slate from exactly those captures    (build_nfl_opportunity_slate.py)
  4. append a new projection run from that slate       (nfl_fantasy_projection_job.py)
A failure in any step stops the chain. No projection is generated from older captures.
Each refresh writes its own capture directory and slate file. Nothing is overwritten.

Usage:
  lp-python backend/refresh_nfl_opportunity_projections.py \
      --db /root/legendarypicks/backend/data/picks.dev.db --out-root /root/lp-data/opportunity-refresh
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))
import nfl_fantasy_lifecycle as lifecycle  # noqa: E402

FORMAT = "%Y%m%dT%H%M%SZ"


def resolve_scope(db_path: str, now: dt.datetime) -> tuple[int, int]:
    con = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    try:
        season, week = lifecycle.upcoming_scope(con, now=now)
    finally:
        con.close()
    if season is None or week is None:
        raise ValueError("no upcoming regular-season week in the schedule")
    return int(season), int(week)


def refresh(db_path: str, out_root: str, *, now: dt.datetime | None = None, runner=subprocess.run) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    season, week = resolve_scope(db_path, now)
    stamp = now.strftime(FORMAT)
    root = Path(out_root)
    capture_dir = root / "captures" / stamp
    slate_path = root / "slates" / f"opportunity-slate-{season}-w{week:02d}-{stamp}.json"
    python = sys.executable
    steps = [
        [python, str(BACKEND / "capture_nfl_opportunity_sources.py"),
         "--season", str(season), "--out", str(capture_dir)],
        [python, str(BACKEND / "build_nfl_opportunity_slate.py"),
         "--db", db_path, "--sources", str(capture_dir), "--season", str(season),
         "--week", str(week), "--output", str(slate_path)],
        [python, str(BACKEND / "nfl_fantasy_projection_job.py"),
         "--db", db_path, "--input", str(slate_path)],
    ]
    results = []
    for argv in steps:
        done = runner(argv, check=False, cwd=str(BACKEND.parent), capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"step failed ({os.path.basename(argv[1])}, exit {done.returncode}): "
                               f"{(done.stderr or done.stdout).strip()[-2000:]}")
        results.append({"step": os.path.basename(argv[1]), "stdout": (done.stdout or "").strip()[-2000:]})
    return {"season": season, "week": week, "stamp": stamp, "capture_dir": str(capture_dir),
            "slate": str(slate_path), "steps": results}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--out-root", required=True)
    args = ap.parse_args()
    print(json.dumps(refresh(args.db, args.out_root), sort_keys=True))


if __name__ == "__main__":
    main()
