#!/usr/bin/env python3
"""ingest_nfl_longest_plays.py -- each player's longest completion, catch and run per game.

nflverse publishes no longest-play column in its weekly box score, so this is the one NFL
prop family we derive. It reads the published play-by-play file, not our `nfl_pbp` table:
that table is regular season only, and prod keeps two seasons of it.

Writes three keys into the stats of player_game_logs rows that already exist:

    pass_long   longest completion thrown, with yards after the catch and after a lateral
    rec_long    longest catch, or longest gain after taking a lateral from a catch
    rush_long   longest run, or longest gain after taking a lateral from a run

The rules were measured, not assumed: on 191 ESPN box scores from 2026 rush_long matched
LONG on 1,534 of 1,534 lines and rec_long on 3,043 of 3,045.

  * A two-point try is not a gain. Plays wiped out by a penalty carry no yards in the file.
  * Overtime counts. Negative gains count: a lone catch for -8 is a longest of -8.
  * A play with two laterals names only the first lateral player in this file, so someone's
    yards are missing. EVERY value is therefore gated: the plays found for a player must
    add up to his published weekly total, and match its count, or the key is left out and
    the miss is counted. Missing stays missing; it is never written as zero.
  * Zero is written only when he had the chance and got nothing: a target with no catch, an
    attempt with no completion, or an offensive snap for a player who runs or catches.

Usage:
    LP_DB_PATH=<db> python3 ingest_nfl_longest_plays.py --year 2026 [--dry-run]
    LP_DB_PATH=<db> python3 ingest_nfl_longest_plays.py --from-year 2010 --year 2025
"""
import argparse
import collections
import json
import os
import sqlite3
import sys
import time
import urllib.request

from ingest_nfl_weekly_stats import CACHE_MAX_AGE_S, DB, _num, fetch

PBP_URL = ("https://github.com/nflverse/nflverse-data/releases/download/"
           "pbp/play_by_play_{year}.parquet")
_PLAY_COLS = [
    "week", "two_point_attempt", "complete_pass",
    "passer_player_id", "passing_yards", "receiver_player_id", "receiving_yards",
    "rusher_player_id", "rushing_yards",
    "lateral_receiver_player_id", "lateral_receiving_yards",
    "lateral_rusher_player_id", "lateral_rushing_yards",
]
_WEEK_COLS = ["player_id", "week", "position", "completions", "attempts", "passing_yards",
              "receptions", "targets", "receiving_yards", "carries", "rushing_yards"]
# key -> (published count, published yards, published chances)
_KINDS = {
    "pass_long": ("completions", "passing_yards", "attempts"),
    "rec_long": ("receptions", "receiving_yards", "targets"),
    "rush_long": ("carries", "rushing_yards", "carries"),
}
# Whose empty line is a real zero when he only has snaps to show for it.
_ZERO_POSITIONS = {
    "pass_long": {"QB"},
    "rec_long": {"WR", "TE", "RB", "FB", "HB"},
    "rush_long": {"QB", "WR", "RB", "FB", "HB"},
}
# More misses than this means the rule or a file is wrong, not a rare lateral. The worst
# season from 2010 on is 8 of 7,050.
MAX_WITHHELD_SHARE = 0.005


def fetch_pbp(year, cache_dir):
    path = os.path.join(cache_dir, "play_by_play_{}.parquet".format(year))
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > CACHE_MAX_AGE_S:
        # Renamed into place: a cut-off download must not be read as the cache next time.
        urllib.request.urlretrieve(PBP_URL.format(year=year), path + ".part")
        os.replace(path + ".part", path)
    return path


def read(path, columns):
    import pyarrow.parquet as pq

    missing = sorted(set(columns) - set(pq.ParquetFile(path).schema.names))
    if missing:
        raise RuntimeError("{} is missing expected columns: {}".format(path, missing))
    return pq.read_table(path, columns=columns).to_pylist()


def gains(plays):
    """{(player, week): {key: [gain, ...]}} and the same for the count of own plays."""
    found = collections.defaultdict(lambda: {k: [] for k in _KINDS})
    own = collections.Counter()

    def add(player, week, key, yards, is_own=True):
        if player and yards is not None and yards == yards:
            found[(player, week)][key].append(_num(yards))
            own[(player, week, key)] += is_own

    for p in plays:
        if p["two_point_attempt"] == 1:
            continue
        week = int(p["week"])
        if p["complete_pass"] == 1:
            add(p["passer_player_id"], week, "pass_long", p["passing_yards"])
            add(p["receiver_player_id"], week, "rec_long", p["receiving_yards"])
        add(p["lateral_receiver_player_id"], week, "rec_long", p["lateral_receiving_yards"], False)
        add(p["rusher_player_id"], week, "rush_long", p["rushing_yards"])
        add(p["lateral_rusher_player_id"], week, "rush_long", p["lateral_rushing_yards"], False)
    return found, own


def longest(plays, weekly):
    """{(gsis, week): ({key: value}, position)} plus [(gsis, week, key)] withheld."""
    found, own = gains(plays)
    out, withheld = {}, []
    for row in weekly:
        if not row["player_id"]:
            continue
        at = (row["player_id"], int(row["week"]))
        values = {}
        for key, (count, yards, chances) in _KINDS.items():
            mine = found[at][key] if at in found else []
            if sum(mine) != (_num(row[yards]) or 0) or own[(*at, key)] != (_num(row[count]) or 0):
                withheld.append((*at, key))
            elif mine:
                values[key] = max(mine)
            elif _num(row[chances]):
                values[key] = 0
        out[at] = (values, row["position"])
    return out, withheld


def write(con, year, computed, withheld):
    """Set, correct or remove the three keys on stored rows. Returns counts."""
    held = set(withheld)
    counts = collections.Counter()
    updates = []
    for rowid, gsis, game_no, raw in con.execute(
            "SELECT id, source_player_key, game_no, stats FROM player_game_logs "
            "WHERE league='nfl' AND season=? AND source_player_key IS NOT NULL", (year,)):
        at = (gsis, int(game_no))
        if at not in computed:
            counts["stored rows not in the published file"] += 1
            continue
        values, position = computed[at]
        old = json.loads(raw)
        new = {k: v for k, v in old.items() if k not in _KINDS}
        for key in _KINDS:
            if key in values:
                new[key] = values[key]
            elif ((*at, key) not in held and position in _ZERO_POSITIONS[key]
                    and (old.get("off_snaps") or 0) > 0):
                new[key] = 0
            counts[key] += key in new
        if new != old:
            updates.append((json.dumps(new), rowid))
    with con:
        con.executemany("UPDATE player_game_logs SET stats=? WHERE id=?", updates)
    counts["rows changed"] = len(updates)
    return counts


def ingest(con, year, cache_dir, dry_run=False):
    weekly = read(fetch(year, cache_dir), _WEEK_COLS)
    plays = read(fetch_pbp(year, cache_dir), _PLAY_COLS)
    computed, withheld = longest(plays, weekly)
    total = sum(len(v) for v, _ in computed.values()) + len(withheld)
    print("  {}: {} longest plays, {} withheld because the plays do not add up to the "
          "published total".format(year, total - len(withheld), len(withheld)))
    if not total or len(withheld) > max(5, MAX_WITHHELD_SHARE * total):
        raise RuntimeError("{}: withheld {} of {}; nothing written".format(
            year, len(withheld), total))
    if dry_run:
        print("  dry run: nothing written")
        return None
    counts = write(con, year, computed, withheld)
    print("  " + ", ".join("{} {}".format(k, v) for k, v in sorted(counts.items())))
    if not counts["rec_long"]:
        raise RuntimeError("{}: no stored row took a longest catch".format(year))
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--from-year", type=int, help="also every season from this one up to --year")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cache-dir", default="/tmp")
    args = ap.parse_args(argv)
    con = sqlite3.connect(DB, timeout=120)
    try:
        for year in range(args.from_year or args.year, args.year + 1):
            ingest(con, year, args.cache_dir, args.dry_run)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
