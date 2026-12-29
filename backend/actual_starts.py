"""When a fight or a tennis match began, as far as we can prove it.

## Why

The prop history rule counts a line only if it was last seen at or before the game's
start (docs/evaluation/prop-history-audit). For team sports the stored `start_time` is
the real kickoff. For UFC and tennis it is the scheduled slot of the card segment or the
order of play, and the fight or match usually begins later. Measured on prod,
2026-09-01 to 2026-12-27: 1,034 of 7,229 UFC/ATP/WTA provider quotes (14%) counted as
pregame. Diego Lopes's bout on 2026-12-13 was stored at 03:20Z and both Bovada and
Underdog still offered it at 04:35Z.

The rule stays as it is. What changes is the clock it reads.

## What we record, and why two timestamps

The scoreboard job (`ingest_scoreboards.py --live`, every minute once a game's
scheduled time has passed) reads ESPN's state for each fight and match. Each game keeps
two observations, never merged into one:

- `last_pre_at`: the last refresh that showed it NOT started. The game had certainly
  not begun at that moment.
- `first_live_at`: the first refresh that showed it live or final. It had certainly
  begun by then.

The real start lies somewhere between them. A pregame-to-final jump (a short fight, a
missed poll) puts `first_live_at` after the END of the game, so it is never used as a
start. History uses `last_pre_at`: a conservative cutoff, because any line last seen
after it may have been seen after the start. (Review, 2026-12-29: c834aaa8 stored the
first live-or-final sighting as the start, so a pregame-to-final jump let in-game
quotes count as pregame.)

A second, verified source: `verified_start`, the start of the first point of a tennis
match as the Kalshi poller recorded it (`backfill_tennis_actual_starts.py`).

The cutoff a game's lines are judged against, in order:
  1. `verified_start`, when a first point was recorded;
  2. `last_pregame_at`, once the game has been seen live or final;
  3. the earlier of `first_live_at` and the scheduled `start_time`, when the game was
     first seen already under way;
  4. the scheduled `start_time`.

`start_time` is never overwritten. The board places a game by it, and the scrapers and
`link_prop_games.apply_start_time` rewrite it to the publisher's scheduled instant.
The `actual_start` column c834aaa8 added is no longer read.

## The ingest guard

A game ESPN has shown live or final is under way, start time or not, and its lines are
refused (`under_way`). A game we cannot watch (not linked to ESPN, or the poller has not
seen it as not-started within `FRESH_PRE`) falls back to the scheduled-time rule.
"""
from __future__ import annotations

import datetime as dt
import sqlite3

# The leagues whose stored start is a schedule estimate rather than the real start.
LEAGUES = ("ufc", "atp", "wta")

# The live poller refreshes every minute once a game's scheduled time has passed. A
# not-started sighting older than this says nothing about now.
FRESH_PRE = dt.timedelta(minutes=10)

SIGHTINGS = """
CREATE TABLE IF NOT EXISTS game_start_sightings(
  league           TEXT NOT NULL,
  game_id          TEXT NOT NULL,
  scheduled_start  TEXT,
  last_pre_at      TEXT,
  first_live_at    TEXT,
  first_live_state TEXT,
  source           TEXT,
  PRIMARY KEY(league, game_id)
)
"""

COLUMNS = ("verified_start", "last_pregame_at", "first_live_at")

NOT_STARTED = {"pre", "scheduled", "status_scheduled"}
UNDER_WAY = {"in", "post"}


def _ts(value):
    if not value:
        return None
    try:
        moment = dt.datetime.fromisoformat(str(value).strip().replace(" ", "T").replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def iso(moment):
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _has_table(con, name):
    return bool(con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def has_columns(con):
    try:
        have = {row[1] for row in con.execute("PRAGMA table_info(prop_games)")}
    except sqlite3.Error:
        return False
    return all(c in have for c in COLUMNS)


def ensure_columns(con):
    """Add the start columns to `prop_games` where missing. True when they exist."""
    if not _has_table(con, "prop_games"):
        return False
    have = {row[1] for row in con.execute("PRAGMA table_info(prop_games)")}
    for column in COLUMNS:
        if column not in have:
            con.execute(f"ALTER TABLE prop_games ADD COLUMN {column} TEXT")
    return True


def start_expr(con, alias="g"):
    """SQL for the cutoff a game's lines are judged against (see the module docstring)."""
    if not has_columns(con):
        return f"{alias}.start_time"
    a = alias
    return (f"(CASE WHEN COALESCE({a}.verified_start, '') != '' THEN {a}.verified_start"
            f" WHEN COALESCE({a}.last_pregame_at, '') != '' THEN {a}.last_pregame_at"
            f" WHEN COALESCE({a}.first_live_at, '') != ''"
            f"  AND (COALESCE({a}.start_time, '') = ''"
            f"       OR substr({a}.first_live_at, 1, 19) < substr({a}.start_time, 1, 19))"
            f"  THEN {a}.first_live_at"
            f" ELSE {a}.start_time END)")


def note_state(con, league, game_id, state, scheduled, fetched_at, source="espn"):
    """Record one scoreboard sighting of a UFC/ATP/WTA game.

    Not-started sightings move `last_pre_at` until the game is first seen live or
    final; that first sighting fixes `first_live_at`, and both stop moving.
    """
    league = (league or "").lower()
    if league not in LEAGUES or not game_id:
        return
    state = (state or "").lower()
    if state not in NOT_STARTED and state not in UNDER_WAY:
        return
    seen = _ts(fetched_at)
    if seen is None:
        return
    fetched_at = iso(seen)
    con.execute(SIGHTINGS)
    row = con.execute(
        "SELECT first_live_at FROM game_start_sightings WHERE league=? AND game_id=?",
        (league, str(game_id))).fetchone()
    if row and row[0]:
        return
    if state in NOT_STARTED:
        con.execute(
            "INSERT INTO game_start_sightings(league, game_id, scheduled_start, last_pre_at, source)"
            " VALUES(?,?,?,?,?) ON CONFLICT(league, game_id) DO UPDATE SET"
            " scheduled_start=excluded.scheduled_start, last_pre_at=excluded.last_pre_at,"
            " source=excluded.source",
            (league, str(game_id), scheduled, fetched_at, source))
    else:
        con.execute(
            "INSERT INTO game_start_sightings(league, game_id, scheduled_start, first_live_at,"
            " first_live_state, source) VALUES(?,?,?,?,?,?) ON CONFLICT(league, game_id) DO UPDATE"
            " SET first_live_at=excluded.first_live_at, first_live_state=excluded.first_live_state,"
            " source=excluded.source",
            (league, str(game_id), scheduled, fetched_at, state, source))


def copy_to_prop_games(con):
    """Give linked UFC/ATP/WTA prop games their sightings once the game is seen under way.

    Only games with `first_live_at` are copied: until then `last_pre_at` is still moving
    and is not yet the last one. Returns rows set.
    """
    if not _has_table(con, "game_start_sightings") or not ensure_columns(con):
        return 0
    marks = ",".join("?" * len(LEAGUES))
    match = ("s.league = prop_games.league AND s.game_id = prop_games.espn_event_id"
             " AND s.first_live_at IS NOT NULL")
    cur = con.execute(
        f"""UPDATE prop_games SET
              last_pregame_at = (SELECT s.last_pre_at FROM game_start_sightings s WHERE {match}),
              first_live_at = (SELECT s.first_live_at FROM game_start_sightings s WHERE {match})
             WHERE league IN ({marks})
               AND COALESCE(first_live_at, '') = ''
               AND COALESCE(espn_event_id, '') != ''
               AND EXISTS (SELECT 1 FROM game_start_sightings s WHERE {match})""",
        LEAGUES)
    return cur.rowcount or 0


def under_way(con, game_id, now):
    """Is this prop game under way? Returns (answer, why).

    True: ESPN showed it live or final, or a verified start has passed. False: the
    poller saw it not started within FRESH_PRE. None: we cannot tell, so the caller
    falls back to the scheduled time.
    """
    have = has_columns(con)
    cols = "league, espn_event_id" + (", verified_start, first_live_at" if have else "")
    row = con.execute(f"SELECT {cols} FROM prop_games WHERE id=?", (game_id,)).fetchone()
    if not row:
        return None, "no such game"
    league, espn_id = row[0], str(row[1] or "")
    if have:
        verified = _ts(row[2])
        if verified and verified <= now:
            return True, "past the verified start"
        if row[3]:
            return True, "seen live or final"
    if not espn_id:
        return None, "not linked to ESPN"
    if not _has_table(con, "game_start_sightings"):
        return None, "never seen by the scoreboard"
    s = con.execute(
        "SELECT last_pre_at, first_live_at FROM game_start_sightings WHERE league=? AND game_id=?",
        (str(league or "").lower(), espn_id)).fetchone()
    if not s:
        return None, "never seen by the scoreboard"
    if s[1]:
        return True, "seen live or final"
    seen = _ts(s[0])
    if seen and dt.timedelta(0) <= now - seen <= FRESH_PRE:
        return False, "seen not started"
    return None, "not seen recently"
