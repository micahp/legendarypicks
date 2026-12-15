#!/usr/bin/env python3
"""Weekly refresh of the NCAAF model's current-season data, so the model refits on games played since the last one.

The model reads SportsDataverse season releases from DATA_ROOT/parquet (fbs_model_service.DEFAULT_DATA_DIR). Only the
current season changes week to week; every earlier season stays exactly as it is, so the parity ledger (2023-2025)
is untouched. One run:

  1. downloads the current season's files into a new folder DATA_ROOT/data-<stamp>, and links every other entry
     of the live folder into it unchanged;
  2. rebuilds the cfbfastR coverage table into <new>/fbs_coverage from those files;
  3. builds the model frame from the new folder and fits it, which must succeed and must not move the training end
     backwards;
  4. points DATA_ROOT/parquet at the new folder (one atomic rename of a symlink);
  5. runs the parity check, which issues the certificate locks need.

A failure before step 4 leaves the live data as it was and exits non-zero. A failure in step 5 leaves the new data
live with no certificate: projections continue, locks stay blocked, and the job fails so the alert fires.

  python fbs_data_refresh.py [--season 2026] [--root /root/fbs-data] [--db MODEL_DB]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DATA_ROOT = os.environ.get("FBS_DATA_ROOT", "/root/fbs-data")
RELEASES = "https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/%s"
DOWNLOAD = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/%s/%s"
UA = {"User-Agent": "lp-fbs-data-refresh/1.0"}
# (release tag, asset, path inside the data folder). Every file the model or the coverage build reads for one season.
SEASON_FILES = (
    ("cfb_schedules", "cfb_schedules_{y}.parquet", "cfb_schedules_{y}.parquet"),
    ("espn_cfb_schedules", "cfb_schedule_{y}.parquet", "espn_schedule_{y}.parquet"),
    ("cfb_team_info", "cfb_team_info_{y}.parquet", "cfb_team_info_{y}.parquet"),
    ("espn_cfb_betting", "betting_{y}.parquet", "betting_{y}.parquet"),
    ("espn_cfb_pbp", "play_by_play_{y}.parquet", "espn_pbp_{y}.parquet"),
    ("espn_cfb_pbp", "play_by_play_{y}.parquet", "espn_cfb_pbp/play_by_play_{y}.parquet"),
    ("cfbfastR_cfb_pbp", "play_by_play_{y}.parquet", "cfbfastR_cfb_pbp/play_by_play_{y}.parquet"),
)
SUBDIRS = ("espn_cfb_pbp", "cfbfastR_cfb_pbp")
KEEP_FOLDERS = 4  # earlier data-* folders kept beside the live one, so a bad week can be pointed back by hand


def current_season(today: dt.date) -> int:
    """The football season a date belongs to: June on is that year's season, January to May the year before."""
    return today.year if today.month >= 6 else today.year - 1


def season_paths(season: int) -> set[str]:
    return {local.format(y=season) for _, _, local in SEASON_FILES}


def _gh_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as response:
        return json.load(response)


def download(season: int, dest: str) -> list[dict]:
    """Each season file into dest, checked against the release's own byte size. Any miss or mismatch raises."""
    fetched, releases = [], {}
    for tag, asset_t, local_t in SEASON_FILES:
        asset, local = asset_t.format(y=season), local_t.format(y=season)
        if tag not in releases:
            releases[tag] = {a["name"]: a for a in _gh_json(RELEASES % tag).get("assets") or []}
        meta = releases[tag].get(asset)
        if meta is None:
            raise RuntimeError("release %s has no asset %s" % (tag, asset))
        path = os.path.join(dest, local)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(DOWNLOAD % (tag, asset), headers=UA), timeout=900) as resp:
            data = resp.read()
        if len(data) != meta["size"]:
            raise RuntimeError("%s/%s: got %d bytes, release says %d" % (tag, asset, len(data), meta["size"]))
        with open(path, "wb") as handle:
            handle.write(data)
        fetched.append({"tag": tag, "asset": asset, "path": local, "bytes": len(data), "updated_at": meta["updated_at"]})
    return fetched


def link_unchanged(live: str, dest: str, season: int) -> int:
    """Link every entry of the live folder into dest except this season's files and the coverage table.

    The two play-by-play subfolders are rebuilt as folders of links, so their other seasons stay and this season's
    file is the new one. Links point at the real file, never at the live folder, so retiring a folder breaks nothing.
    """
    replaced, linked = season_paths(season), 0
    for name in sorted(os.listdir(live)):
        source = os.path.join(live, name)
        if name == "fbs_coverage" or name in replaced:
            continue
        if name in SUBDIRS:
            os.makedirs(os.path.join(dest, name), exist_ok=True)
            for inner in sorted(os.listdir(source)):
                if "%s/%s" % (name, inner) not in replaced:
                    os.symlink(os.path.realpath(os.path.join(source, inner)), os.path.join(dest, name, inner))
                    linked += 1
            continue
        os.symlink(os.path.realpath(source), os.path.join(dest, name))
        linked += 1
    return linked


def point_live_at(root: str, target: str) -> None:
    """Make root/parquet a symlink to target in one rename. A real folder there is moved aside once, never deleted."""
    live = os.path.join(root, "parquet")
    if os.path.isdir(live) and not os.path.islink(live):
        kept = os.path.join(root, "data-initial")
        os.rename(live, kept)
    tmp = live + ".new"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    os.symlink(target, tmp)
    os.replace(tmp, live)


def check_frame(data_dir: str, coverage_dir: str, previous_end: str | None) -> dict:
    """Build and fit the model on data_dir in a child process, so this process never imports the live paths."""
    code = ("import json, datetime as dt, fbs_model_service as s\n"
            "frame = s.build_frame()\n"
            "fit = s.fit(frame, dt.datetime.now(dt.timezone.utc))\n"
            "print(json.dumps({'games': int(len(frame)), 'outcomes': int(frame['y'].notna().sum()),\n"
            "                  'train_games': int(fit['train_games']), 'train_last_date': str(fit['train_last_date'])[:10]}))\n")
    env = dict(os.environ, FBS_DATA_DIR=data_dir, FBS_COVERAGE_DIR=coverage_dir)
    out = subprocess.run([sys.executable, "-c", code], cwd=HERE, env=env, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError("model frame on the new data failed: %s" % out.stderr.strip().splitlines()[-1:])
    result = json.loads(out.stdout.strip().splitlines()[-1])
    if previous_end and result["train_last_date"] < previous_end:
        raise RuntimeError("training end moved back from %s to %s" % (previous_end, result["train_last_date"]))
    return result


def previous_training_end(db_path: str) -> str | None:
    con = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    try:
        return con.execute("SELECT max(fitted_through) FROM fbs_projections").fetchone()[0]
    finally:
        con.close()


def prune(root: str, live: str, keep: int = KEEP_FOLDERS) -> list[str]:
    """Remove all but the newest `keep` earlier data-<stamp> folders. Never the live one, never data-initial."""
    stamped = sorted(n for n in os.listdir(root) if n.startswith("data-2") and os.path.realpath(os.path.join(root, n)) != live)
    removed = stamped[:-keep] if len(stamped) > keep else []
    for name in removed:
        shutil.rmtree(os.path.join(root, name))
    return removed


def run(root: str = DATA_ROOT, season: int | None = None, now: dt.datetime | None = None,
        db_path: str | None = None) -> dict:
    import fbs_cfbfastr_coverage as coverage
    import fbs_model_service as service
    import fbs_model_store as store

    now = now or dt.datetime.now(dt.timezone.utc)
    season = season or current_season(now.date())
    live = os.path.realpath(os.path.join(root, "parquet"))
    # The seasons the live coverage table covers; this season is added if it is new.
    seasons = sorted({int(s) for s in service.load_coverage()["manifest"]["counts_by_season"]} | {season})
    dest = os.path.join(root, "data-%s" % now.strftime("%Y%m%dT%H%M%SZ"))
    os.makedirs(dest)
    report = {"season": season, "live_before": live, "data_dir": dest}
    try:
        report["downloaded"] = download(season, dest)
        report["linked"] = link_unchanged(live, dest, season)
        manifest = coverage.build(dest, dest, seasons, os.path.join(dest, "fbs_coverage"))
        report["coverage"] = manifest["counts_by_season"].get(str(season))
        report["check"] = check_frame(dest, os.path.join(dest, "fbs_coverage"), previous_training_end(db_path or store.DEFAULT_DB))
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise

    point_live_at(root, dest)
    report["live_after"] = os.path.realpath(os.path.join(root, "parquet"))
    report["pruned"] = prune(root, report["live_after"])
    parity = subprocess.run([sys.executable, os.path.join(HERE, "fbs_model_runner.py"), "--parity",
                             "--db", db_path or store.DEFAULT_DB],
                            cwd=HERE, capture_output=True, text=True,
                            env=dict(os.environ, FBS_DATA_DIR=os.path.join(root, "parquet")))
    report["parity_ok"] = parity.returncode == 0
    if not report["parity_ok"]:
        report["parity_tail"] = parity.stdout.strip().splitlines()[-3:] + parity.stderr.strip().splitlines()[-3:]
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", type=int)
    parser.add_argument("--root", default=DATA_ROOT)
    parser.add_argument("--db", help="model database whose training end the new fit must not fall behind")
    args = parser.parse_args(argv)
    report = run(args.root, args.season, db_path=args.db)
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["parity_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
