#!/usr/bin/env python3
"""backfill_ncaaf_logs.py -- fill NCAAF player game logs from the SportsDataverse
`ncaa_mfb_player_stats` release when CFBD cannot.

Why this exists
---------------
`ingest_cfbd_logs.py` is the primary source, but the CFBD key has a monthly call
quota and answers HTTP 429 once it is spent (2026-10-04, and again 2026-12-06).
It also asks for the regular season only, so bowl games never arrive from it.

`ncaa_mfb_player_stats` is the stats.ncaa.org player-statistics release: one row
per player per game per category, with `espn_game_id` -- the same join key our
logs use. It needs no API key and is republished daily, a day behind the games.

What this does
--------------
Finds completed games in our schedule that have no player log rows. With none, it
exits without a request. A game counts when CFBD is out of quota, or when CFBD has
had GRACE_DAYS to fill it and did not. Only those games are filled: rows already
present are left alone, and a later CFBD run overwrites these rows with its own.

Measured 2026-12-24 against the 2026 player-games present in both sources:

    rush_yds  99.3% exact    pass_yds  98.7% exact    rec_yds  99.6% exact
    rec       99.8% exact    rush_td  >99.9% exact    pass_td  99.8% exact
    rec_td    99.9% exact    att       99.3% exact    tackles  98.9% exact

Usage:
    LP_DB_PATH=.../picks.dev.db venv/bin/python backfill_ncaaf_logs.py [--dry-run]
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import urllib.request

import pandas as pd

from cfbd_shared import CfbdError, _season_from_the_schedule, calls_left
from fbs_data_refresh import DATA_ROOT, DOWNLOAD, RELEASES, UA, _gh_json
from ingest_cfbd_logs import _spine_index, _team_code
from league_stats import queue_unresolved_player

LEAGUE = "ncaaf"
SOURCE = "ncaa_mfb_player_stats"
CACHE_DIR = os.path.join(DATA_ROOT, "ncaaf-logs")
# (release tag, asset). The stats, who was on each game's roster, and the schedule.
RELEASE_FILES = (
    (SOURCE, "ncaa_mfb_player_stats_{y}.parquet"),
    ("espn_cfb_game_rosters", "game_rosters_{y}.parquet"),
    ("cfb_schedules", "cfb_schedules_{y}.parquet"),
)
CFBD_RUN_CALLS = 140  # one ingest_cfbd_logs.py run; fewer calls than this left is out of quota
GRACE_DAYS = 2
# A release row without a game id is placed by its names. The right game holds 84% or more of them
# and the next one 60% or less, because it shares one team (34 games measured 2026-12-24).
CONTEST_MATCH = 0.75

# The stat map. Every target is one of our existing keys, so a backfilled row is
# indistinguishable in shape from a CFBD row.
#
#   rush_yds is `rush_yds_gained - rush_yds_lost`, not `rush_yds_gained`.
#   Verified from the release itself: `yds_rush` is (gained - lost) / attempts
#   (e.g. attempts 5, gained 9, lost 1 -> yds_rush 1.60 = 8/5), so the net is
#   the total. This matters for the NCAA sack convention the plan flags: sacks
#   reduce rushing totals under college accounting, unlike the NFL's net
#   treatment, so which column you take changes the number.
STAT_MAP = [
    # (release column, our key, kind)  kind: "sum" adds across categories
    ("rush_yds_gained", "rush_yds", "net"),
    ("rush_yds_lost", "rush_yds", "net_neg"),
    ("rush_tds", "rush_td", "sum"),
    ("pass_yards", "pass_yds", "sum"),
    ("pass_attempts", "att", "sum"),
    ("pass_tds", "pass_td", "sum"),
    ("interceptions", "intc", "sum"),
    ("rec", "rec", "sum"),
    ("receiving_yards", "rec_yds", "sum"),
    ("rec_td", "rec_td", "sum"),
    ("tackles", "tackles", "sum"),
    ("int", "def_int", "sum"),
    ("fgm", "fgm", "sum"),
    ("fga", "fga", "sum"),
]

NUMERIC_COLS = sorted({c for c, _k, _t in STAT_MAP})


def norm(s):
    """Lowercase letters only, without a generation suffix: the two publishers disagree on "Jr." and commas."""
    words = re.sub(r"[^a-z ]", "", (s or "").lower().replace("-", " ")).split()
    if len(words) > 2 and words[-1] in ("jr", "sr", "ii", "iii", "iv", "v"):
        words.pop()
    return "".join(words)


def _game_key(value):
    return None if pd.isna(value) or str(value) == "None" else str(int(value))


def games_without_logs(con, season):
    """{ESPN event id: date} for completed games of the season that have no player log row."""
    return dict(con.execute(
        """SELECT espn_event_id, date FROM prop_games AS g
           WHERE league=? AND date>=? AND date<? AND final_home IS NOT NULL
             AND cancelled_at IS NULL AND COALESCE(espn_event_id,'')<>''
             AND NOT EXISTS (SELECT 1 FROM player_game_logs AS l
                             WHERE l.league=g.league AND l.game_id=g.espn_event_id)""",
        (LEAGUE, "%d-08-01" % season, "%d-03-01" % (season + 1))).fetchall())


def fetch_release(season):
    """Paths of the release files plus a stamp of their publish times. Unchanged files are not downloaded again."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    paths, stamps = [], []
    for tag, asset_t in RELEASE_FILES:
        asset = asset_t.format(y=season)
        meta = next((a for a in _gh_json(RELEASES % tag).get("assets") or []
                     if a["name"] == asset), None)
        if meta is None:
            raise RuntimeError("release %s has no asset %s" % (tag, asset))
        path = os.path.join(CACHE_DIR, asset)
        stamp_path = path + ".updated_at"
        held = open(stamp_path).read() if os.path.exists(stamp_path) and os.path.exists(path) else None
        if held != meta["updated_at"]:
            request = urllib.request.Request(DOWNLOAD % (tag, asset), headers=UA)
            with urllib.request.urlopen(request, timeout=300) as response:
                data = response.read()
            if len(data) != meta["size"]:
                raise RuntimeError("%s: got %d bytes, release says %d" % (asset, len(data), meta["size"]))
            with open(path + ".part", "wb") as handle:
                handle.write(data)
            os.replace(path + ".part", path)
            with open(stamp_path, "w") as handle:
                handle.write(meta["updated_at"])
        paths.append(path)
        stamps.append(meta["updated_at"])
    return paths, " ".join(stamps)


def load_release(path):
    df = pd.read_parquet(path)
    df["_g"] = df.espn_game_id.map(_game_key)
    df["_n"] = df.name.map(norm)
    for c in NUMERIC_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def load_rosters(path):
    df = pd.read_parquet(path, columns=["athlete_id", "full_name", "game_id", "team_abbreviation"])
    df = df.dropna(subset=["athlete_id", "full_name", "game_id", "team_abbreviation"])
    df["_g"] = df.game_id.map(_game_key)
    df["_n"] = df.full_name.map(norm)
    df["_id"] = df.athlete_id.map(lambda x: str(int(x)))
    return df


def load_schedule(path):
    """{game id: (date, game type, home abbreviation, away abbreviation)}"""
    df = pd.read_parquet(path, columns=["game_id", "start_date", "season_type",
                                        "home_abbreviation", "away_abbreviation"])
    return {_game_key(r.game_id): (str(r.start_date)[:10],
                                   "REG" if str(r.season_type).lower().startswith("reg") else "POST",
                                   r.home_abbreviation, r.away_abbreviation)
            for r in df.itertuples(index=False)}


def players_in_game(rosters, game, home, away):
    """{name: (athlete id, team)} for one game, from its own roster or, without one, the two teams' other games.

    The release carries no athlete id. A name is matched only inside the game's two teams, never across the
    league: 17,489 of 18,366 league-wide name matches pointed at a player whose team was not in the game. A
    name held by two athletes is dropped rather than guessed.
    """
    rows = rosters[rosters._g == game]
    if rows.empty:
        rows = rosters[rosters.team_abbreviation.isin([home, away])]
    held = {}
    for name, athlete_id, team in zip(rows._n, rows._id, rows.team_abbreviation):
        held.setdefault(name, {})[athlete_id] = team
    return {name: next(iter(ids.items())) for name, ids in held.items() if len(ids) == 1}


def place_contests(release, players):
    """Give a release game with no espn_game_id the id of the wanted game whose players it lists."""
    have = set(release._g.dropna())
    for contest, rows in release[release._g.isna()].groupby("contest_id"):
        names = set(rows._n)
        for game, held in players.items():
            if game not in have and len(names & set(held)) >= CONTEST_MATCH * len(names):
                release.loc[rows.index, "_g"] = game
                have.add(game)
                break
    return release


def aggregate(resolved):
    """One row per (game, athlete): our stat keys summed across categories."""
    rows = []
    for (g, aid), grp in resolved.groupby(["_g", "_id"]):
        stats = {}
        for col, key, kind in STAT_MAP:
            vals = grp[col].dropna()
            if not len(vals):
                continue
            if kind == "sum":
                v = vals.sum()
            elif kind == "net":
                v = vals.sum()
            elif kind == "net_neg":
                continue  # applied to rush_yds below
            else:
                continue
            stats[key] = int(v) if float(v).is_integer() else round(float(v), 3)
        # rush_yds is gained minus lost, so fold the negative in here
        lost = grp["rush_yds_lost"].dropna()
        if "rush_yds" in stats and len(lost):
            net = stats["rush_yds"] - lost.sum()
            stats["rush_yds"] = int(net) if float(net).is_integer() else round(float(net), 3)
        if not stats:
            continue
        rows.append(dict(game_no=g, athlete_id=aid, name=grp.name.iloc[0],
                         team_abbr=grp._team_abbr.iloc[0], stats=stats))
    return rows


def fill(con, games, release, rosters, schedule, season, dry_run=False):
    """Insert log rows for the given games. Returns the number of rows written (or that would be)."""
    games = [g for g in games if g in schedule]
    players = {g: players_in_game(rosters, g, *schedule[g][2:]) for g in games}
    release = place_contests(release, players)
    wanted = release[release._g.isin(games)].copy()
    hits = [players[g].get(n) for g, n in zip(wanted._g, wanted._n)]
    wanted["_id"] = [h[0] if h else None for h in hits]
    wanted["_team_abbr"] = [h[1] if h else None for h in hits]
    unnamed = wanted[wanted._id.isna()].drop_duplicates(["_g", "_n"])
    spine = _spine_index(con)

    written, unresolved = {}, 0
    for r in aggregate(wanted.dropna(subset=["_id"])):
        player_id = spine.get(r["athlete_id"])
        date, game_type, home, away = schedule[r["game_no"]]
        team = _team_code(r["team_abbr"])
        if player_id is None:
            unresolved += 1
            if not dry_run:
                queue_unresolved_player(con, source=SOURCE, raw_name=r["name"], league=LEAGUE, team=team,
                                        source_player_key=r["athlete_id"], reason="absent_from_spine")
            continue
        at_home = r["team_abbr"] == home
        written[r["game_no"]] = written.get(r["game_no"], 0) + 1
        if dry_run:
            continue
        con.execute(
            """INSERT INTO player_game_logs
               (player_id, league, season, game_no, game_id, game_date, team,
                opponent, home_away, game_type, stats, source, source_player_key)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(league, source_player_key, season, game_no) DO NOTHING""",
            (player_id, LEAGUE, season, r["game_no"], r["game_no"], date, team,
             _team_code(away if at_home else home), "home" if at_home else "away", game_type,
             json.dumps(r["stats"], separators=(",", ":")), SOURCE, r["athlete_id"]))
    con.commit()
    for g in sorted(games, key=lambda g: schedule[g][0]):
        print("  %s %s %s-%s %s: %d rows" % (schedule[g][0], g, *schedule[g][2:], schedule[g][1], written.get(g, 0)))
    print("%s %d rows in %d of %d games; %d players not in our spine (%s); %d names (team lines included) not on either roster" % (
        "would write" if dry_run else "wrote", sum(written.values()), len(written), len(games), unresolved,
        "not queued" if dry_run else "queued", len(unnamed)))
    return sum(written.values())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("LP_DB_PATH"))
    ap.add_argument("--season", type=int, help="Default: the season of the newest scheduled game")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not args.db or not os.path.exists(args.db):
        sys.exit("database not found: %s" % args.db)
    season = args.season or _season_from_the_schedule(args.db)

    con = sqlite3.connect(args.db, timeout=60)
    con.row_factory = sqlite3.Row
    games = games_without_logs(con, season)
    if not games:
        print("every completed %d game has logs" % season)
        return 0
    try:
        left = calls_left()
    except (CfbdError, RuntimeError) as exc:
        print("CFBD did not answer (%s); treating it as unavailable" % exc)
        left = 0
    if left >= CFBD_RUN_CALLS:
        overdue = (dt.date.today() - dt.timedelta(days=GRACE_DAYS)).isoformat()
        games = {g: d for g, d in games.items() if d <= overdue}
        if not games:
            print("CFBD has %d calls left and fills the newest games itself" % left)
            return 0
    print("CFBD calls left: %d; %d completed games have no logs" % (left, len(games)))

    paths, stamp = fetch_release(season)
    # The same files cannot fill a game they did not fill last time.
    tried_path = os.path.join(CACHE_DIR, "tried-%s.json" % os.path.basename(args.db))
    tried = {"stamp": stamp, "games": sorted(games)}
    if not args.dry_run and os.path.exists(tried_path) and json.load(open(tried_path)) == tried:
        print("the release has not changed since these games were last tried")
        return 0
    fill(con, games, load_release(paths[0]), load_rosters(paths[1]), load_schedule(paths[2]),
         season, args.dry_run)
    if not args.dry_run:
        tried["games"] = sorted(g for g in games_without_logs(con, season) if g in games)
        with open(tried_path, "w") as handle:
            json.dump(tried, handle)
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
