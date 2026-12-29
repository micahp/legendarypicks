#!/usr/bin/env python3
"""Set past tennis matches' verified start from the first point Kalshi recorded.

    LP_DB_PATH=data/picks.db python backfill_tennis_actual_starts.py --report out.jsonl            # dry run
    LP_DB_PATH=data/picks.db python backfill_tennis_actual_starts.py --report out.jsonl --apply    # backup, write

## Why

The prop history rule judges a line by the game's start (actual_starts.py). A tennis
match's stored `start_time` is its slot in the order of play, and most matches begin
later. For matches already played, the trade desk's Kalshi poller kept every point with
its time (prediction-market-trading/data/orderflow/KALSHI_POINTS_*.jsonl). The start of
the first point is when play began. The canonical copy of that capture describes it as
2026-10-03 through 2026-10-16 UTC, so this fills those two weeks at most.

## Rules (review, 2026-12-29)

Every match ends in exactly one outcome, written to the report with its reason. Nothing
is dropped without a line saying why.

- Start time: the first point's `EpochTimeStart`, and only that. A first point with no
  start time is rejected; its end time is after play began, so it is never substituted.
- First point: set 1, game 1, point 1. A poller that joined mid-match is rejected, and
  so are two different recorded first points.
- Players: each Kalshi name resolves to exactly one `players` row of its tour by the
  spine's own rule (tennis_event_spine: exact normalized full name, or the same two words
  swapped). Same surname and first initial is NOT the same player. No row, or two, is a
  rejection naming the name.
- Match: the prop game is found through the existing crosswalks: the ESPN match on the
  stored scoreboard whose two athlete ids are those players' `espn_id`s, linked by
  `prop_games.espn_event_id`; and the prop games whose props are priced on both player
  ids. Both within a day of the first point. More than one candidate is a rejection.
- Duplicates: two Kalshi matches resolving to one prop game are both rejected.
- A first point more than 24 hours from the scheduled start is rejected.
- Only an empty `verified_start` is filled. `start_time`, props and results are untouched.
- `--apply` writes a SQLite backup of the DB first, then writes in one transaction.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actual_starts  # noqa: E402
from tennis_sackmann_crosswalk import normalize  # noqa: E402

ORDERFLOW = "/root/prediction-market-trading/data/orderflow"
DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")
MAX_FROM_SCHEDULE = dt.timedelta(hours=24)


def _is_first_point(rec):
    return all(str(rec.get(k) or "").strip() == "1" for k in ("SetNo", "GameNo", "PointNumber"))


def first_points(paths):
    """[{match_id, p1, p2, tour, start, reason}] for every Kalshi match in the files.

    `start` is set only when the match's first point was recorded with a start time;
    otherwise `reason` says why not.
    """
    by_match = collections.OrderedDict()
    for path in paths:
        with open(path) as fh:
            for lineno, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                    match_id = str(rec["_match_id"])
                except (ValueError, KeyError, TypeError):
                    by_match.setdefault(f"{os.path.basename(path)}:{lineno}", []).append(None)
                    continue
                by_match.setdefault(match_id, []).append(rec)
    out = []
    for match_id, recs in by_match.items():
        good = [r for r in recs if r is not None]
        if not good:
            out.append({"match_id": match_id, "p1": None, "p2": None, "tour": "",
                        "start": None, "reason": "unreadable point row"})
            continue
        ref = good[0]
        row = {"match_id": match_id, "p1": ref.get("_p1"), "p2": ref.get("_p2"),
               "tour": str(ref.get("_tour") or "").strip().lower(), "start": None, "reason": None}
        firsts = [r for r in good if _is_first_point(r)]
        if not firsts:
            row["reason"] = "first point not recorded (poller joined mid-match)"
        else:
            starts = {r.get("EpochTimeStart") for r in firsts}
            if any(s in (None, "") for s in starts):
                row["reason"] = "first point has no start time"
            elif len(starts) > 1:
                row["reason"] = "two different first points recorded"
            else:
                try:
                    row["start"] = dt.datetime.fromtimestamp(int(starts.pop()), tz=dt.timezone.utc)
                except (TypeError, ValueError, OverflowError):
                    row["reason"] = "first point start time unreadable"
        out.append(row)
    return out


def _name_keys(name):
    key = normalize(name)
    words = key.split()
    keys = {key}
    if len(words) == 2:
        keys.add(f"{words[1]} {words[0]}")
    return keys


def resolve_player(con, league, name):
    """(players row, None) when exactly one spine row has this name, else (None, reason)."""
    if not normalize(name):
        return None, "no player name"
    keys = _name_keys(name)
    rows = [r for r in con.execute(
        "SELECT id, name, espn_id FROM players WHERE league=?", (league,)) if normalize(r["name"]) in keys]
    if not rows:
        return None, f"no {league} spine player named {name!r}"
    if len(rows) > 1:
        return None, f"{len(rows)} {league} spine players named {name!r}"
    return rows[0], None


def _resolve_pair(con, match):
    leagues = [match["tour"]] if match["tour"] in ("atp", "wta") else ["atp", "wta"]
    found, reasons = [], []
    for league in leagues:
        a, why_a = resolve_player(con, league, match["p1"])
        b, why_b = resolve_player(con, league, match["p2"])
        if a and b:
            found.append((league, a, b))
        else:
            reasons.append(why_a or why_b)
    if len(found) == 1:
        return found[0], None
    if len(found) > 1:
        return None, "both players resolve on both tours"
    return None, "; ".join(r for r in reasons if r)


def _has_table(con, name):
    return bool(con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def candidates(con, match, league, a, b):
    """{prop game id: method} through the ESPN event link and the props' own player ids."""
    day = match["start"].date()
    lo, hi = (day - dt.timedelta(days=1)).isoformat(), (day + dt.timedelta(days=1)).isoformat()
    found = {}
    pair = {str(a["espn_id"] or ""), str(b["espn_id"] or "")}
    if "" not in pair and _has_table(con, "scoreboard_snapshots"):
        for row in con.execute(
                "SELECT game_id, payload FROM scoreboard_snapshots WHERE league=?"
                " AND game_date BETWEEN ? AND ?", (league, lo, hi)):
            try:
                game = json.loads(row["payload"])
            except (TypeError, ValueError):
                continue
            ids = {str((game.get(side) or {}).get("athlete_id") or "") for side in ("home", "away")}
            if ids == pair:
                for pg in con.execute(
                        "SELECT id FROM prop_games WHERE league=? AND espn_event_id=?",
                        (league, str(row["game_id"]))):
                    found.setdefault(pg["id"], set()).add("espn event")
    for pg in con.execute(
            "SELECT g.id FROM prop_games g WHERE g.league=? AND g.date BETWEEN ? AND ?"
            " AND EXISTS (SELECT 1 FROM props p WHERE p.game_id=g.id AND p.player_id=?)"
            " AND EXISTS (SELECT 1 FROM props p WHERE p.game_id=g.id AND p.player_id=?)",
            (league, lo, hi, a["id"], b["id"])):
        found.setdefault(pg["id"], set()).add("prop players")
    return found


def plan(con, matches):
    """One outcome per match: ('set'|'already set'|'rejected', reason, game id, start)."""
    actual = actual_starts.has_columns(con)
    outcomes = []
    for match in matches:
        base = {"match_id": match["match_id"], "p1": match["p1"], "p2": match["p2"],
                "first_point_start": actual_starts.iso(match["start"]) if match["start"] else None}
        if match["reason"]:
            outcomes.append(dict(base, outcome="rejected", reason=match["reason"], game_id=None))
            continue
        resolved, why = _resolve_pair(con, match)
        if not resolved:
            outcomes.append(dict(base, outcome="rejected", reason=why, game_id=None))
            continue
        league, a, b = resolved
        found = candidates(con, match, league, a, b)
        if not found:
            outcomes.append(dict(base, outcome="rejected", game_id=None,
                                 reason="no prop game for this pair within a day"))
            continue
        if len(found) > 1:
            outcomes.append(dict(base, outcome="rejected", game_id=None,
                                 reason=f"ambiguous: prop games {sorted(found)}"))
            continue
        game_id, methods = next(iter(found.items()))
        outcomes.append(dict(base, outcome="match", game_id=game_id, league=league,
                             method="+".join(sorted(methods))))
    # Two Kalshi matches on one prop game: neither can be trusted.
    by_game = collections.Counter(o["game_id"] for o in outcomes if o["outcome"] == "match")
    cols = "start_time" + (", verified_start" if actual else ", NULL AS verified_start")
    for o in outcomes:
        if o["outcome"] != "match":
            continue
        if by_game[o["game_id"]] > 1:
            o.update(outcome="rejected",
                     reason=f"duplicate: {by_game[o['game_id']]} Kalshi matches on prop game {o['game_id']}")
            continue
        row = con.execute(f"SELECT {cols} FROM prop_games WHERE id=?", (o["game_id"],)).fetchone()
        scheduled = actual_starts._ts(row["start_time"])
        start = actual_starts._ts(o["first_point_start"])
        if scheduled and abs(start - scheduled) > MAX_FROM_SCHEDULE:
            o.update(outcome="rejected", reason=f"first point {o['first_point_start']} is more "
                     f"than 24h from the scheduled {row['start_time']}")
        elif row["verified_start"]:
            o.update(outcome="already set", reason=f"verified_start is {row['verified_start']}")
        else:
            o.update(outcome="set", reason=f"via {o['method']}")
    return outcomes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", default=os.environ.get("LP_DB_PATH") or DEFAULT_DB)
    ap.add_argument("--points", default=os.path.join(ORDERFLOW, "KALSHI_POINTS_*.jsonl"))
    ap.add_argument("--report", help="write one JSON line per Kalshi match with its outcome")
    ap.add_argument("--apply", action="store_true", help="back up the DB, then write")
    args = ap.parse_args(argv)

    paths = sorted(glob.glob(args.points))
    if not paths:
        sys.exit(f"no point files match {args.points}")
    matches = first_points(paths)

    con = sqlite3.connect(args.db, timeout=120)
    con.row_factory = sqlite3.Row
    try:
        outcomes = plan(con, matches)
        counts = collections.Counter(o["outcome"] for o in outcomes)
        print(f"{len(paths)} point files, {len(matches)} Kalshi matches: "
              + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        for o in outcomes:
            if o["outcome"] == "rejected":
                print(f"  REJECTED kalshi {o['match_id']} {o['p1']} v {o['p2']}: {o['reason']}")
        if args.report:
            with open(args.report, "w") as fh:
                for o in outcomes:
                    fh.write(json.dumps(o, sort_keys=True, default=str) + "\n")
            print(f"report: {args.report}")
        writes = [o for o in outcomes if o["outcome"] == "set"]
        if not args.apply:
            print(f"dry run: {len(writes)} would be set, nothing written")
            return 0
        backup = f"{args.db}.bak-verified-starts-{dt.datetime.now(dt.timezone.utc):%Y%m%d%H%M%S}"
        with sqlite3.connect(backup) as dst:
            con.backup(dst)
        print(f"backup: {backup}")
        with con:
            actual_starts.ensure_columns(con)
            for o in writes:
                con.execute("UPDATE prop_games SET verified_start=? WHERE id=?"
                            " AND COALESCE(verified_start,'')=''", (o["first_point_start"], o["game_id"]))
        print(f"wrote {len(writes)} verified starts")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
