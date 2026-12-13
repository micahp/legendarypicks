#!/usr/bin/env python3
"""Capture fresh raw sources for Opportunity Fantasy V1 into one new, immutable directory.

Writes the three inputs build_nfl_opportunity_slate.py reads, with the same names:
  games.<stamp>.csv                       nflverse schedule (fetched now)
  depth_charts_<season>.<stamp>.parquet   nflverse depth chart (fetched now)
  espn_roster_<TEAM>.<stamp>.json         one ESPN roster per NFL team (fetched now)

Fetches are never cached: each run reads the publishers as they are at run time.
ESPN is requested once per team, paced by min_interval, and capped by host_budget.
Refuses to write into an existing directory, so a previous capture is never changed.

Usage:
  lp-python backend/capture_nfl_opportunity_sources.py --season 2026 --out DIR
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts" / "nfl_sequence"), str(ROOT)]
import build_current_snapshots as snapshot_builder  # noqa: E402  (URLs and download helper)
import espn_roster  # noqa: E402
from paced_http import Fetcher  # noqa: E402

FORMAT = "%Y%m%dT%H%M%SZ"
ESPN_MIN_INTERVAL = 3.0
ESPN_HOST_BUDGET = 40  # 32 teams; the job refuses rather than spend past this


def nfl_team_codes() -> list[str]:
    # LAR is an alias of LA (same ESPN id 14); capture each team once under LA.
    return sorted(code for code in espn_roster.ESPN_TEAM_IDS if code != "LAR")


def capture(season: int, out: Path, *, now: dt.datetime | None = None, fetch=None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    stamp = now.strftime(FORMAT)
    out.mkdir(parents=True, exist_ok=False)
    games = out / f"games.{stamp}.csv"
    depth = out / f"depth_charts_{season}.{stamp}.parquet"
    snapshot_builder.download(snapshot_builder.GAMES_URL, games)
    snapshot_builder.download(snapshot_builder.DEPTH_URL.format(season=season), depth)
    fetch = fetch or Fetcher(min_interval=ESPN_MIN_INTERVAL, host_budget=ESPN_HOST_BUDGET,
                             on_exhausted="refuse")
    teams = nfl_team_codes()
    rosters = {}
    for team in teams:
        url = espn_roster.roster_url(team)
        payload = fetch.json(url, ttl=0)
        # The builder requires a roster file's stamp to be no later than ESPN's own payload
        # timestamp, which can precede our request by seconds. Stamp each roster with that
        # payload timestamp, so the file name never claims a later capture than the data.
        espn_stamp = dt.datetime.fromisoformat(str(payload["timestamp"]).replace("Z", "+00:00"))
        espn_stamp = espn_stamp.astimezone(dt.timezone.utc).strftime(FORMAT)
        path = out / f"espn_roster_{team}.{espn_stamp}.json"
        with path.open("x", encoding="utf-8") as handle:
            json.dump(payload, handle, sort_keys=True)
        rosters[team] = {"url": url, "path": str(path), "espn_timestamp": payload["timestamp"]}
    return {"season": season, "captured_stamp": stamp, "out": str(out),
            "files": 2 + len(teams), "espn_requests": len(teams),
            "espn_host": "site.web.api.espn.com", "rosters": rosters}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--season", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True, help="new directory; must not exist")
    args = ap.parse_args()
    result = capture(args.season, args.out)
    print(json.dumps({k: v for k, v in result.items() if k != "rosters"}, sort_keys=True))


if __name__ == "__main__":
    main()
