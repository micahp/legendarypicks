#!/usr/bin/env python3
"""Set past tennis matches' real start from the first point Kalshi recorded.

    LP_DB_PATH=data/picks.db python backfill_tennis_actual_starts.py            # dry run
    LP_DB_PATH=data/picks.db python backfill_tennis_actual_starts.py --apply    # backup, then write

## Why

The prop history rule judges a line by the game's start (actual_starts.py). A tennis
match's stored `start_time` is its slot in the order of play, and most matches begin
later, so real pregame lines read as seen "after the start". Going forward the
scoreboard job records the minute ESPN shows a match under way. For matches already
played, the trade desk's Kalshi poller kept every point with its time
(prediction-market-trading/data/orderflow/KALSHI_POINTS_*.jsonl), and the first point of
a match is when it began.

## Rules

- Read only from the point files. Nothing is fetched.
- A match counts only if the poller has its very first point (set 1, game 1, point 1).
  A poller that joined mid-match gives a time after the start, so that match is skipped,
  never guessed.
- A prop game is matched only when both players match and exactly one ATP/WTA prop game
  within a day of the first point does. Ambiguous and unmatched matches are counted and
  left alone.
- Only an empty `actual_start` is filled. `start_time`, props and results are untouched.
- `--apply` writes a SQLite backup of the DB first, then writes in one transaction.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import json
import os
import re
import sqlite3
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actual_starts  # noqa: E402

ORDERFLOW = "/root/prediction-market-trading/data/orderflow"
DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")


def _fold(name):
    value = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return re.findall(r"[a-z0-9]+", value.lower())


def same_player(ours, theirs):
    """Full name, a cut-off prefix of it (Bovada), or the same surname with one cut short."""
    a, b = _fold(ours), _fold(theirs)
    if not a or not b:
        return False
    ka, kb = "".join(a), "".join(b)
    if ka == kb:
        return True
    if min(len(ka), len(kb)) >= 7 and (ka.startswith(kb) or kb.startswith(ka)):
        return True
    la, lb = a[-1], b[-1]
    if la == lb and len(la) >= 4:
        # Same surname: the given names must not disagree (A. vs Alexander is fine).
        if len(a) == 1 or len(b) == 1:
            return True
        return a[0][0] == b[0][0]
    return False


def _is_first_point(rec):
    return all(str(rec.get(k) or "").strip() == "1" for k in ("SetNo", "GameNo", "PointNumber"))


def first_points(paths):
    """{match_id: {start, p1, p2, tour}} for matches whose first point the poller recorded."""
    seen = {}
    joined_late = set()
    earliest = {}
    for path in paths:
        with open(path) as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                    match_id = str(rec["_match_id"])
                    end = int(rec["EpochTimeEnd"])
                except (ValueError, KeyError, TypeError):
                    continue
                start = rec.get("EpochTimeStart")
                stamp = int(start) if start not in (None, "") else end
                prior = earliest.get(match_id)
                if prior is None or stamp < prior[0]:
                    earliest[match_id] = (stamp, rec)
    for match_id, (stamp, rec) in earliest.items():
        if not _is_first_point(rec):
            joined_late.add(match_id)
            continue
        seen[match_id] = {
            "start": dt.datetime.fromtimestamp(stamp, tz=dt.timezone.utc),
            "p1": rec.get("_p1"), "p2": rec.get("_p2"),
            "tour": str(rec.get("_tour") or "").lower(),
        }
    return seen, joined_late


def candidates(con, match):
    day = match["start"].date()
    lo, hi = (day - dt.timedelta(days=1)).isoformat(), (day + dt.timedelta(days=1)).isoformat()
    leagues = [match["tour"]] if match["tour"] in ("atp", "wta") else ["atp", "wta"]
    marks = ",".join("?" * len(leagues))
    actual = "actual_start" if actual_starts.has_column(con) else "NULL"
    rows = con.execute(
        f"SELECT id, league, date, home, away, start_time, {actual} AS actual_start FROM prop_games"
        f" WHERE league IN ({marks}) AND date BETWEEN ? AND ?", (*leagues, lo, hi)).fetchall()
    found = []
    for row in rows:
        home, away = row["home"], row["away"]
        if ((same_player(home, match["p1"]) and same_player(away, match["p2"]))
                or (same_player(home, match["p2"]) and same_player(away, match["p1"]))):
            found.append(row)
    return found


def plan(con, matches):
    stats = collections.Counter()
    writes = []
    for match_id, match in sorted(matches.items()):
        found = candidates(con, match)
        if not found:
            stats["no prop game"] += 1
            continue
        if len(found) > 1:
            stats["ambiguous (more than one prop game)"] += 1
            continue
        row = found[0]
        if row["actual_start"]:
            stats["already set"] += 1
            continue
        start = match["start"].strftime("%Y-%m-%dT%H:%M:%SZ")
        writes.append((start, row["id"], match_id, row["start_time"]))
        stats["to set"] += 1
    return stats, writes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", default=os.environ.get("LP_DB_PATH") or DEFAULT_DB)
    ap.add_argument("--points", default=os.path.join(ORDERFLOW, "KALSHI_POINTS_*.jsonl"))
    ap.add_argument("--apply", action="store_true", help="back up the DB, then write")
    args = ap.parse_args(argv)

    paths = sorted(glob.glob(args.points))
    if not paths:
        sys.exit(f"no point files match {args.points}")
    matches, joined_late = first_points(paths)
    print(f"{len(paths)} point files; {len(matches) + len(joined_late)} matches; "
          f"{len(joined_late)} skipped because the first point was not recorded")

    con = sqlite3.connect(args.db, timeout=120)
    con.row_factory = sqlite3.Row
    try:
        if args.apply:
            actual_starts.ensure_column(con)
        elif not actual_starts.has_column(con):
            print("prop_games.actual_start does not exist yet; --apply adds it")
        stats, writes = plan(con, matches)
        for key, value in sorted(stats.items()):
            print(f"  {key}: {value}")
        for start, game_id, match_id, scheduled in writes[:10]:
            print(f"  game {game_id}: scheduled {scheduled}, first point {start} (kalshi {match_id})")
        if not args.apply:
            print("dry run: nothing written")
            return 0
        backup = f"{args.db}.bak-actual-starts-{dt.datetime.now(dt.timezone.utc):%Y%m%d%H%M%S}"
        with sqlite3.connect(backup) as dst:
            con.backup(dst)
        print(f"backup: {backup}")
        with con:
            for start, game_id, _, _ in writes:
                con.execute("UPDATE prop_games SET actual_start=? WHERE id=?"
                            " AND COALESCE(actual_start,'')=''", (start, game_id))
        print(f"wrote {len(writes)} actual starts")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
