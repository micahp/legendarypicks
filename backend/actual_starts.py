"""When a fight or a tennis match actually began, as the publisher showed it.

## Why

The prop history rule counts a line only if it was last seen at or before the game's
start (docs/evaluation/prop-history-audit). For team sports the stored `start_time` is
the real kickoff. For UFC and tennis it is not: it is the time the card segment or the
order of play was scheduled for, and the fight or match usually begins later. Measured
on prod, 2026-09-01 to 2026-12-27: 1,034 of 7,229 UFC/ATP/WTA provider quotes (14%)
counted as pregame. Underdog, which takes a prop down when the event locks, still had
tennis props up hours after the stored "start" -- the matches had not begun. Diego
Lopes's bout on 2026-12-13 was stored at 03:20Z and both Bovada and Underdog still
offered it at 04:35Z.

The rule stays as it is. What changes is the clock it reads: `actual_start`, when we
know it, else the scheduled `start_time`.

## Where the real start comes from

1. Going forward, the scoreboard job (`ingest_scoreboards.py --live`, every minute while
   anything is under way) already reads ESPN's state for each fight and match. The
   first refresh that shows one under way, with a refresh showing it not yet started no
   more than `MAX_GAP` before, is its start. If we did not see the change happen -- the
   first sighting is already live or final -- nothing is recorded. A start we did not
   observe is never guessed.
2. Tennis history: `backfill_tennis_actual_starts.py` reads the time of the first point
   from the Kalshi point files kept on the server.

`start_time` is never overwritten. The board places a game by it, and the scrapers and
`link_prop_games.apply_start_time` rewrite it to the publisher's scheduled instant on
every pass, so the real start lives in its own column.
"""
from __future__ import annotations

import datetime as dt
import sqlite3

# The leagues whose stored start is a schedule estimate rather than the real start.
LEAGUES = ("ufc", "atp", "wta")

# The live poller refreshes every minute once a game's scheduled time has passed; before
# that the schedule run refreshes every 10 minutes. A transition seen across a longer gap
# is too loose to call a start.
MAX_GAP = dt.timedelta(minutes=10)

SCHEMA = """
CREATE TABLE IF NOT EXISTS game_starts(
  league          TEXT NOT NULL,
  game_id         TEXT NOT NULL,
  scheduled_start TEXT,
  last_pre_at     TEXT,
  went_live_at    TEXT,
  source          TEXT,
  PRIMARY KEY(league, game_id)
);
"""

NOT_STARTED = {"pre", "scheduled", "status_scheduled"}
STARTED = {"in", "post"}


def _ts(value):
    if not value:
        return None
    try:
        moment = dt.datetime.fromisoformat(str(value).replace(" ", "T").replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def _iso(moment):
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def has_column(con, table="prop_games", column="actual_start"):
    try:
        return any(row[1] == column for row in con.execute(f"PRAGMA table_info({table})"))
    except sqlite3.Error:
        return False


def ensure_column(con):
    """Add `prop_games.actual_start` if it is missing. Returns True when the column exists."""
    exists = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='prop_games'").fetchone()
    if not exists:
        return False
    if not has_column(con):
        con.execute("ALTER TABLE prop_games ADD COLUMN actual_start TEXT")
    return True


def start_expr(con, alias="g"):
    """SQL for the cutoff a game's lines are judged against: the real start when known."""
    if has_column(con):
        return f"COALESCE(NULLIF({alias}.actual_start, ''), {alias}.start_time)"
    return f"{alias}.start_time"


def note_state(con, league, game_id, state, scheduled, fetched_at, source="espn"):
    """Record one scoreboard sighting. Returns the start if this sighting fixed it, else None."""
    league = (league or "").lower()
    if league not in LEAGUES or not game_id:
        return None
    state = (state or "").lower()
    con.execute(SCHEMA.strip().rstrip(';'))
    row = con.execute(
        "SELECT last_pre_at, went_live_at FROM game_starts WHERE league=? AND game_id=?",
        (league, str(game_id))).fetchone()
    if row and row[1]:
        return None
    if state in NOT_STARTED:
        con.execute(
            "INSERT INTO game_starts(league, game_id, scheduled_start, last_pre_at, source)"
            " VALUES(?,?,?,?,?) ON CONFLICT(league, game_id) DO UPDATE SET"
            " scheduled_start=excluded.scheduled_start, last_pre_at=excluded.last_pre_at,"
            " source=excluded.source",
            (league, str(game_id), scheduled, fetched_at, source))
        return None
    if state in STARTED and row and row[0]:
        seen, before = _ts(fetched_at), _ts(row[0])
        if seen and before and dt.timedelta(0) <= seen - before <= MAX_GAP:
            con.execute(
                "UPDATE game_starts SET went_live_at=?, source=? WHERE league=? AND game_id=?",
                (fetched_at, source, league, str(game_id)))
            return fetched_at
    return None


def _has_table(con):
    return bool(con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_starts'").fetchone())


def copy_to_prop_games(con):
    """Give linked UFC/ATP/WTA prop games the start the scoreboard saw. Returns rows set.

    Only empty `actual_start` values are filled, so a start set from Kalshi's first point
    is never replaced, and running this every minute costs one indexed update.
    """
    if not _has_table(con) or not ensure_column(con):
        return 0
    marks = ",".join("?" * len(LEAGUES))
    cur = con.execute(
        f"""UPDATE prop_games SET actual_start = (
                SELECT s.went_live_at FROM game_starts s
                 WHERE s.league = prop_games.league
                   AND s.game_id = prop_games.espn_event_id
                   AND s.went_live_at IS NOT NULL)
             WHERE league IN ({marks})
               AND COALESCE(actual_start, '') = ''
               AND COALESCE(espn_event_id, '') != ''
               AND EXISTS (SELECT 1 FROM game_starts s
                            WHERE s.league = prop_games.league
                              AND s.game_id = prop_games.espn_event_id
                              AND s.went_live_at IS NOT NULL)""",
        LEAGUES)
    return cur.rowcount or 0


def known_start(con, game_id):
    """The real start stored for one prop game, or None."""
    if not has_column(con):
        return None
    row = con.execute("SELECT actual_start FROM prop_games WHERE id=?", (game_id,)).fetchone()
    return (row[0] or None) if row else None
