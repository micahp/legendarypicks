#!/usr/bin/env python3
"""The scoreboard we last read from a publisher, so serving a page costs nothing.

Before this, `/api/{league}/games` called ESPN on every request. A cold `/scores`
load fanned out to 22 upstream requests (11 ESPN leagues x the viewer's today and
tomorrow), and `espn_client`'s Fetcher carries the process-wide per-host budget --
100 requests, then `time.sleep(60)`. That is a batch job's behaviour running
inside the serving process: measured 2026-08-18 on prod, 46 minutes of uptime and
almost no traffic produced **46 sixty-second pauses**, 38 of them inside a seven
second window, because the budget check is unguarded and every caller in flight
sleeps its own minute when the process crosses the ceiling. The board did not
break because ESPN refused us. It broke because we stalled ourselves, and the
cost of a page view scaled with our own traffic.

So publisher traffic is decoupled from user traffic. A timer writes here; the
serving path only reads. Page load becomes SQLite, and the upstream spend becomes
a constant nobody can push up by opening more tabs.

## What is stored, and what is not claimed

One row per game, holding the normalized shape the API already serves, plus:

  `fetched_at`  when the publisher told us this. Returned to the caller as an
                age, because a score with no age is a claim about now that we
                cannot support ([[feedback_stale_data_looks_clean]]).
  `start_time`  so the live poller can find the games that are under way
                without parsing every payload.

`scoreboard_refresh` records that a (league, date) was asked at all, separately
from what came back. "We fetched and the publisher published nothing" and "we
never asked" are different claims, and only the first is the publisher's. A read
of a day we never fetched returns None, and the caller falls through to the live
ladder rather than serving an empty board.
"""
import datetime as dt
import json
import os
import re
import sqlite3
import unicodedata
from contextlib import closing

from espn_client.scoreboard import _slate_day
from history_refresh_common import BUSY_TIMEOUT_SECONDS
import actual_starts

DB = os.environ.get("LP_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")

# A game still not final this long after its published start is not a live game
# any more, it is a row nobody closed out. Polling it forever would make a stuck
# state into a permanent request source.
LIVE_TAIL = dt.timedelta(hours=12)

# How long a (league, date) that published no games at all stays unasked. A day
# with no slate does not sprout one in ten minutes, but a postponement or a late
# addition is real, so this backs off rather than giving up.
EMPTY_BACKOFF = dt.timedelta(hours=3)

# How long a FUTURE slate that has not started stays unasked. Measured
# 2026-08-24: `needs_refresh` answered "N not final" for tomorrow on every
# league carrying a published slate, so the 10-minute schedule run re-fetched
# five leagues' unstarted slates 144 times a day each. The asymmetry is the
# giveaway -- a league publishing NOTHING for tomorrow got the 3h empty
# backoff, while a league publishing a schedule got no backoff at all, so the
# more a publisher told us the more we asked. "Not final" is the right question
# for today, where it means in flight; on a future date it only means "has not
# started yet". A postponement or an added match is real, which is why this
# backs off rather than skipping the day outright, and why any game already
# in flight or final overrides it entirely.
FUTURE_BACKOFF = dt.timedelta(hours=1)

SCHEMA = """
CREATE TABLE IF NOT EXISTS scoreboard_snapshots(
  league     TEXT NOT NULL,
  game_date  TEXT NOT NULL,
  game_id    TEXT NOT NULL,
  payload    TEXT NOT NULL,
  state      TEXT,
  start_time TEXT,
  fetched_at TEXT NOT NULL,
  source     TEXT,
  PRIMARY KEY(league, game_date, game_id)
);
CREATE INDEX IF NOT EXISTS idx_scoreboard_live
  ON scoreboard_snapshots(state, start_time);
CREATE TABLE IF NOT EXISTS tennis_model_locks(
  league TEXT NOT NULL,
  game_date TEXT NOT NULL,
  game_id TEXT NOT NULL,
  start_time TEXT NOT NULL,
  locked_at TEXT NOT NULL,
  projection TEXT NOT NULL,
  model_version TEXT,
  PRIMARY KEY(league, game_id)
);
CREATE TABLE IF NOT EXISTS tennis_match_stats_overrides(
  league       TEXT NOT NULL CHECK(league IN ('atp','wta')),
  game_date    TEXT NOT NULL,
  game_id      TEXT NOT NULL,
  home_aces    INTEGER NOT NULL,
  away_aces    INTEGER NOT NULL,
  source       TEXT NOT NULL,
  source_url   TEXT NOT NULL,
  verified_at  TEXT NOT NULL,
  PRIMARY KEY(league, game_date, game_id)
);
CREATE TABLE IF NOT EXISTS tennis_model_grades(
  league             TEXT NOT NULL CHECK(league IN ('atp','wta')),
  game_id            TEXT NOT NULL,
  winner             TEXT NOT NULL CHECK(winner IN ('correct','incorrect')),
  total_games_error  REAL,
  graded_at          TEXT NOT NULL,
  result_source      TEXT,
  result_game_date   TEXT,
  result_fetched_at  TEXT,
  result_payload_sha256 TEXT,
  PRIMARY KEY(league, game_id)
);
CREATE TABLE IF NOT EXISTS scoreboard_refresh(
  league     TEXT NOT NULL,
  game_date  TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  game_count INTEGER NOT NULL,
  source     TEXT,
  PRIMARY KEY(league, game_date)
);
CREATE TABLE IF NOT EXISTS tennis_draw_snapshots(
  league        TEXT NOT NULL,
  tournament_id TEXT NOT NULL,
  event_name    TEXT NOT NULL,
  bracket_url   TEXT,
  payload       TEXT NOT NULL,
  match_count   INTEGER NOT NULL,
  fetched_at    TEXT NOT NULL,
  source        TEXT,
  PRIMARY KEY(league, tournament_id)
);
CREATE TABLE IF NOT EXISTS tennis_ranking_snapshots(
  tour             TEXT NOT NULL,
  captured_at      TEXT NOT NULL,
  espn_athlete_id  TEXT NOT NULL,
  player_id        INTEGER NOT NULL REFERENCES players(id),
  player_name      TEXT NOT NULL,
  rank             INTEGER NOT NULL,
  previous_rank    INTEGER,
  points           INTEGER,
  source           TEXT,
  PRIMARY KEY(tour, captured_at, espn_athlete_id),
  UNIQUE(tour, captured_at, rank)
);
CREATE INDEX IF NOT EXISTS idx_tennis_rankings_latest
  ON tennis_ranking_snapshots(tour, captured_at DESC, rank);
CREATE INDEX IF NOT EXISTS idx_tennis_rankings_player
  ON tennis_ranking_snapshots(player_id);
CREATE TABLE IF NOT EXISTS soccer_competition_snapshots(
  league       TEXT PRIMARY KEY,
  season       INTEGER NOT NULL,
  payload      TEXT NOT NULL,
  match_count  INTEGER NOT NULL,
  leader_count INTEGER NOT NULL,
  fetched_at   TEXT NOT NULL,
  source       TEXT
);
"""


def _db_path():
    """Resolved per call, not bound at import.

    The suite points LP_DB_PATH at a throwaway file and `conftest.py` restores
    it between tests, so a path captured at import time is whichever module
    happened to import this one first. It is also how a dev run and a prod run
    of the same ingest stay told apart.
    """
    return os.environ.get("LP_DB_PATH") or DB


def _db():
    # This store writes `scoreboard_snapshots` every minute, so it is one half of the
    # contention that made prod's props ingest 500 with `database is locked`. See the
    # note in `_core._db`: the 5s SQLite default is what gave up.
    con = sqlite3.connect(_db_path(), timeout=BUSY_TIMEOUT_SECONDS)
    con.row_factory = sqlite3.Row
    return con


# Research (CP4): pre-match count and total-games distributions frozen when a lock is created.
# Written only by tennis_count_distributions.store_distributions, once per new lock. Old locks
# have no rows here and are never backfilled. Rows are immutable once written.
# Dev-only: init() does not create this table. ensure_distribution_schema() creates it, and
# tennis_lock_sweep calls that only for the dev database (see tennis_lock_sweep.prepare_distributions).
DISTRIBUTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS tennis_model_lock_distributions(
  league        TEXT NOT NULL CHECK(league IN ('atp','wta')),
  game_id       TEXT NOT NULL,
  cell          TEXT NOT NULL CHECK(cell IN ('aces','double_faults','total_games')),
  side          TEXT NOT NULL CHECK(side IN ('home','away','match')),
  model_version TEXT NOT NULL,
  locked_at     TEXT NOT NULL,
  parameters    TEXT NOT NULL,
  support_start INTEGER NOT NULL,
  pmf           TEXT NOT NULL,
  trimmed_mass  REAL NOT NULL,
  PRIMARY KEY(league, game_id, cell, side)
);
CREATE TRIGGER IF NOT EXISTS tennis_model_lock_distributions_immutable_update
BEFORE UPDATE ON tennis_model_lock_distributions
BEGIN
  SELECT RAISE(ABORT, 'frozen lock distributions are immutable');
END;
CREATE TRIGGER IF NOT EXISTS tennis_model_lock_distributions_immutable_delete
BEFORE DELETE ON tennis_model_lock_distributions
BEGIN
  SELECT RAISE(ABORT, 'frozen lock distributions are immutable');
END;
"""


def ensure_distribution_schema(con):
    con.executescript(DISTRIBUTION_SCHEMA)


def init(con=None):
    if con is not None:
        con.executescript(SCHEMA)
        _migrate_draw_snapshot_key(con)
        return
    with closing(_db()) as own:
        own.executescript(SCHEMA)
        own.commit()
        _migrate_draw_snapshot_key(own)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso(moment):
    return moment.isoformat(timespec="seconds")


def _today_for(league):
    """Today, on the same clock `game_date` is keyed by.

    This used to be `_now().date()`, the UTC date, compared against a
    `game_date` that is the America/New_York slate day for every league except
    tennis. The UTC date rolls over at 20:00 ET, so for the four hours from
    8pm to midnight Eastern -- prime time -- tonight's slate compared as
    STRICTLY LESS THAN today and the store answered "day is over and published
    no games". An empty slate that gained a late addition in that window could
    never pick it up, because the backoff that exists for exactly that case was
    skipped.

    `_slate_day` is the same function that decides `game_date`, so this asks the
    question on one ruler. It is league-aware on purpose: tennis buckets by UTC
    and must keep doing so.
    """
    now = _now()
    return _slate_day(league, _iso(now)) or now.date().isoformat()


def _normalize_start(value):
    """A stored start time must be comparable to `_iso(now)` as a string.

    Publishers hand us `2026-08-18T22:35Z`; `datetime.isoformat` writes
    `2026-08-18T22:35:00+00:00`. Those sort correctly against each other only as
    far as the minute, and the live query is a string range -- so the value is
    normalized once here rather than trusted to compare. A date-only value (the
    DB result path publishes day precision deliberately) has no instant and is
    stored as None, so it can never be mistaken for a game that has started.
    """
    if not value:
        return None
    text = str(value)
    if len(text) <= 10:
        return None
    try:
        moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return _iso(moment.astimezone(dt.timezone.utc))


def _played_but_omitted(con, league, game_date, published, source):
    """``(finals, live)``: ids we hold from this publisher that its answer left out.

    Losing a live row is worse than it looks. The rest of the day can then read
    as all final, which stops every later refresh, so the game never returns.

    Rows from another publisher are not covered, because their ids cannot be
    matched and keeping them would show the game twice. Nor is a game this
    publisher has since filed under another day.
    """
    finals, live = [], []
    for game_id, payload, fetched_at, held_source in con.execute(
            "SELECT game_id, payload, fetched_at, source FROM scoreboard_snapshots"
            " WHERE league=? AND game_date=? AND state IN ('post', 'in')",
            (league, game_date)).fetchall():
        if game_id in published or held_source != source:
            continue
        try:
            game = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if game.get("state") != "in" and not is_final(game):
            continue
        if con.execute(
                "SELECT 1 FROM scoreboard_snapshots WHERE league=? AND game_id=?"
                " AND game_date != ? AND game_date LIKE '____-__-__' AND fetched_at >= ?",
                (league, game_id, game_date, fetched_at)).fetchone():
            continue
        (live if game.get("state") == "in" else finals).append(game_id)
    return finals, live


def save(league, game_date, games, source="espn", con=None):
    """Replace the stored slate for one (league, date). Returns rows written.

    A game the publisher has dropped (a postponement, a schedule correction) must
    disappear from our board too, and an upsert alone would leave it there
    forever. A game that was played is different: leaving it out is a partial
    answer, not news. See `_played_but_omitted`.
    """
    league = league.lower()
    fetched_at = _iso(_now())
    own = con is None
    con = con or _db()
    try:
        init(con)
        keep = []
        for game in games or []:
            game_id = str(game.get("game_id") or "")
            if not game_id:
                # Without an id there is nothing to key on, and inventing one
                # would make the same game arrive twice on the next refresh.
                continue
            keep.append(game_id)
            con.execute(
                "INSERT INTO scoreboard_snapshots"
                " (league, game_date, game_id, payload, state, start_time, fetched_at, source)"
                " VALUES (?,?,?,?,?,?,?,?)"
                " ON CONFLICT(league, game_date, game_id) DO UPDATE SET"
                "   payload=excluded.payload, state=excluded.state,"
                "   start_time=excluded.start_time, fetched_at=excluded.fetched_at,"
                "   source=excluded.source",
                (league, game_date, game_id, json.dumps(game),
                 game.get("state"), _normalize_start(game.get("date")),
                 fetched_at, source),
            )
            # The minute a fight or match is first seen under way is its real start
            # (actual_starts). Recording it must never cost the slate its refresh.
            try:
                actual_starts.note_state(con, league, game_id, game.get("state"),
                                         _normalize_start(game.get("date")), fetched_at, source)
            except sqlite3.Error as exc:
                print(f"[scoreboard_store] actual start not recorded: {type(exc).__name__}: {exc}")
        finals, live = _played_but_omitted(con, league, game_date, set(keep), source)
        held = keep + finals + live
        if finals or live:
            print(f"[scoreboard_store] partial answer league={league} date={game_date}: "
                  f"{len(keep)} published, kept {len(finals)} final and {len(live)} live "
                  f"it left out: {','.join((finals + live)[:10])}")
        con.execute(
            "DELETE FROM scoreboard_snapshots WHERE league=? AND game_date=?"
            f" AND game_id NOT IN ({','.join('?' * len(held))})",
            [league, game_date] + held,
        )
        # A kept live row was not refreshed. Leaving the day's read time alone lets
        # it go stale, so a frozen score cannot be served as a live one.
        con.execute(
            "INSERT INTO scoreboard_refresh (league, game_date, fetched_at, game_count, source)"
            " VALUES (?,?,?,?,?)"
            " ON CONFLICT(league, game_date) DO UPDATE SET game_count=excluded.game_count"
            + ("" if live else ", fetched_at=excluded.fetched_at, source=excluded.source"),
            (league, game_date, fetched_at, len(held), source),
        )
        if league in actual_starts.LEAGUES:
            try:
                actual_starts.copy_to_prop_games(con)
            except sqlite3.Error as exc:
                print(f"[scoreboard_store] actual starts not copied: {type(exc).__name__}: {exc}")
        if own:
            con.commit()
        return len(keep)
    finally:
        if own:
            con.close()


def read(league, game_date, con=None):
    """The stored slate, or None if this (league, date) was never fetched.

    None is not an empty slate. A caller that cannot tell the difference will
    serve a blank board for a day nobody ever asked about.
    """
    league = league.lower()
    own = con is None
    con = con or _db()
    try:
        init(con)
        refresh = con.execute(
            "SELECT fetched_at, game_count, source FROM scoreboard_refresh"
            " WHERE league=? AND game_date=?",
            (league, game_date),
        ).fetchone()
        if refresh is None:
            return None
        rows = con.execute(
            "SELECT payload, fetched_at FROM scoreboard_snapshots"
            " WHERE league=? AND game_date=? ORDER BY start_time, game_id",
            (league, game_date),
        ).fetchall()
        games = []
        for row in rows:
            try:
                games.append(json.loads(row["payload"]))
            except (ValueError, TypeError):
                continue
        fetched_at = refresh["fetched_at"]
        try:
            moment = dt.datetime.fromisoformat(fetched_at)
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=dt.timezone.utc)
            age = int((_now() - moment).total_seconds())
        except (ValueError, TypeError):
            age = None
        return {
            "games": games,
            "fetched_at": fetched_at,
            "age_seconds": age,
            "source": refresh["source"],
        }
    except sqlite3.Error as exc:
        print(f"[scoreboard_store] read failed league={league} date={game_date}: "
              f"{type(exc).__name__}: {exc}")
        return None
    finally:
        if own:
            con.close()


def _draw_key_columns(con):
    """Primary-key columns of tennis_draw_snapshots, in key order; empty if the table is absent."""
    rows = con.execute("PRAGMA table_info(tennis_draw_snapshots)").fetchall()
    return [row[1] for row in sorted((row for row in rows if row[5]), key=lambda row: row[5])]


def _migrate_draw_snapshot_key(con):
    """Key tennis_draw_snapshots on (league, tournament_id). Idempotent.

    The old table was keyed on league alone, so a second concurrent draw for a tour could not be
    stored. The rebuild runs in one IMMEDIATE transaction, keeps every row, and checks the row count
    before the old table is dropped. Shanghai and Wuhan survive with their values unchanged.
    """
    keys = _draw_key_columns(con)
    if keys in ([], ["league", "tournament_id"]):
        return
    if keys != ["league"]:
        raise RuntimeError(f"tennis_draw_snapshots has an unexpected key {keys}; refusing to migrate")
    if con.in_transaction:
        con.commit()
    con.execute("BEGIN IMMEDIATE")
    try:
        if _draw_key_columns(con) != ["league"]:
            con.execute("COMMIT")
            return
        before = con.execute("SELECT COUNT(*) FROM tennis_draw_snapshots").fetchone()[0]
        con.execute("""CREATE TABLE tennis_draw_snapshots_keyed(
  league        TEXT NOT NULL,
  tournament_id TEXT NOT NULL,
  event_name    TEXT NOT NULL,
  bracket_url   TEXT,
  payload       TEXT NOT NULL,
  match_count   INTEGER NOT NULL,
  fetched_at    TEXT NOT NULL,
  source        TEXT,
  PRIMARY KEY(league, tournament_id)
)""")
        con.execute(
            "INSERT INTO tennis_draw_snapshots_keyed"
            " (league, tournament_id, event_name, bracket_url, payload, match_count, fetched_at, source)"
            " SELECT league, tournament_id, event_name, bracket_url, payload, match_count, fetched_at, source"
            " FROM tennis_draw_snapshots")
        after = con.execute("SELECT COUNT(*) FROM tennis_draw_snapshots_keyed").fetchone()[0]
        if after != before:
            raise RuntimeError(f"tennis_draw_snapshots migration copied {after} of {before} rows")
        con.execute("DROP TABLE tennis_draw_snapshots")
        con.execute("ALTER TABLE tennis_draw_snapshots_keyed RENAME TO tennis_draw_snapshots")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def _draw_match_in_progress(match):
    """A match being played, or suspended: posted but not completed. Either keeps its draw open."""
    return match.get("state") == "in" or (match.get("state") == "post" and match.get("completed") is False)


def _draw_retired(payload_text, observed_on):
    """True when a stored draw's own matches are all in the past and none is in progress.

    observed_on is the date the publisher was asked about. A draw with a match still scheduled on or
    after that date is never retired, even if the publisher omitted it, because the publisher should still
    list it. A draw with no readable match date is kept: the store does not guess.
    """
    try:
        matches = json.loads(payload_text).get("matches") or []
    except (TypeError, ValueError, AttributeError):
        return False
    dates = [str(match.get("date") or "")[:10] for match in matches if match.get("date")]
    if not dates or max(dates) >= observed_on:
        return False
    return not any(_draw_match_in_progress(match) for match in matches)


def save_tennis_draws(league, draws, source="espn", con=None, observed_on=None):
    """Store every complete major draw the publisher listed for one tour.

    One row per tournament, keyed on (league, tournament_id). Every draw is validated before anything is
    written, and one malformed draw rejects the whole response, as before. An empty response changes
    nothing, so an empty or ambiguous publisher reply never looks like an empty bracket.

    observed_on is the date the publisher was asked about. When it is given, a stored tournament that
    the publisher no longer lists is removed, but only if `_draw_retired` says its matches are finished.
    Without observed_on nothing is removed.
    """
    league = str(league or "").lower()
    if league not in ("atp", "wta"):
        raise ValueError("tennis draw league must be atp or wta")
    draws = list(draws or [])
    if not draws:
        return 0
    seen_tournaments = set()
    total_matches = 0
    for draw in draws:
        matches = list(draw.get("matches") or [])
        ids = [str(match.get("game_id") or "") for match in matches]
        if (not draw.get("tournament_id") or not draw.get("event_name") or not matches
                or int(draw.get("match_count") or 0) != len(matches)
                or any(not game_id for game_id in ids) or len(set(ids)) != len(ids)
                or any(not match.get("round") for match in matches)):
            raise ValueError(f"invalid {league} draw snapshot")
        tournament_id = str(draw["tournament_id"])
        if tournament_id in seen_tournaments:
            raise ValueError(f"duplicate {league} draw tournament id {tournament_id}")
        seen_tournaments.add(tournament_id)
        total_matches += len(matches)

    own = con is None
    con = con or _db()
    try:
        init(con)
        fetched_at = _iso(_now())
        if con.in_transaction:
            con.commit()
        con.execute("BEGIN IMMEDIATE")
        try:
            for draw in draws:
                matches = list(draw.get("matches") or [])
                con.execute(
                    "INSERT INTO tennis_draw_snapshots"
                    " (league, tournament_id, event_name, bracket_url, payload,"
                    "  match_count, fetched_at, source) VALUES (?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(league, tournament_id) DO UPDATE SET"
                    " event_name=excluded.event_name, bracket_url=excluded.bracket_url,"
                    " payload=excluded.payload, match_count=excluded.match_count,"
                    " fetched_at=excluded.fetched_at, source=excluded.source",
                    (league, str(draw["tournament_id"]), str(draw["event_name"]),
                     draw.get("bracket_url"), json.dumps(draw), len(matches),
                     fetched_at, source),
                )
            retired = []
            if observed_on is not None:
                for stored_id, stored_payload in con.execute(
                        "SELECT tournament_id, payload FROM tennis_draw_snapshots WHERE league=?",
                        (league,)).fetchall():
                    if stored_id in seen_tournaments:
                        continue
                    if _draw_retired(stored_payload, str(observed_on)):
                        con.execute("DELETE FROM tennis_draw_snapshots WHERE league=? AND tournament_id=?",
                                    (league, stored_id))
                        retired.append(stored_id)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        if retired:
            print(f"[scoreboard_store] retired {league} draws no longer published: {', '.join(retired)}")
        return total_matches
    finally:
        if own:
            con.close()


def read_tennis_draws(tour=None, con=None):
    """Return persisted draw snapshots for both tours or one requested tour."""
    if tour is not None:
        tour = str(tour).lower()
        if tour not in ("atp", "wta"):
            raise ValueError("tour must be atp or wta")
    own = con is None
    con = con or _db()
    try:
        init(con)
        sql = ("SELECT league, payload, fetched_at, source"
               " FROM tennis_draw_snapshots")
        params = ()
        if tour:
            sql += " WHERE league=?"
            params = (tour,)
        sql += " ORDER BY league, tournament_id"
        rows = con.execute(sql, params).fetchall()
        result = []
        now = _now()
        for row in rows:
            try:
                draw = json.loads(row["payload"])
            except (TypeError, ValueError):
                continue
            try:
                moment = dt.datetime.fromisoformat(row["fetched_at"])
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=dt.timezone.utc)
                age = int((now - moment).total_seconds())
            except (TypeError, ValueError):
                age = None
            draw.update({
                "fetched_at": row["fetched_at"],
                "age_seconds": age,
                "source": row["source"],
            })
            result.append(draw)
        return result
    except sqlite3.Error as exc:
        print(f"[scoreboard_store] read_tennis_draws failed: {type(exc).__name__}: {exc}")
        return []
    finally:
        if own:
            con.close()


def _tennis_name_key(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = value.encode("ascii", "ignore").decode("ascii").casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", value)).strip()


def save_tennis_ranking_spine(tour, identities, con=None):
    """Atomically refresh the current top-150 identity population by ESPN id."""
    tour = str(tour or "").lower()
    if tour not in ("atp", "wta"):
        raise ValueError("tennis spine tour must be atp or wta")
    identities = list(identities or [])
    ids = [str(row.get("espn_id") or "") for row in identities]
    names = [str(row.get("name") or "").strip() for row in identities]
    name_keys = [_tennis_name_key(name) for name in names]
    if (len(identities) != 150 or any(not value for value in ids + names + name_keys)
            or len(set(ids)) != 150 or len(set(name_keys)) != 150
            or any(not isinstance(row.get("active"), bool) for row in identities)):
        raise ValueError(f"invalid {tour} top-150 identity population")

    own = con is None
    con = con or _db()
    try:
        init(con)
        columns = {row[1] for row in con.execute("PRAGMA table_info(players)").fetchall()}
        required = {"id", "name", "team", "league", "espn_id", "active", "updated_at"}
        if not required <= columns:
            raise ValueError(f"players table cannot hold {tour} ranking spine")
        existing = con.execute(
            "SELECT id,name,espn_id FROM players WHERE league=?", (tour,)
        ).fetchall()
        by_id = {}
        by_name = {}
        for row in existing:
            source_id = str(row["espn_id"] or "")
            if source_id:
                if source_id in by_id:
                    raise ValueError(f"duplicate existing {tour} ESPN id {source_id}")
                by_id[source_id] = row
            by_name.setdefault(_tennis_name_key(row["name"]), []).append(row)
        # A new ESPN id may claim exactly one same-name row that has no ESPN id yet: the
        # publisher roster ingest (ingest_tennis_players) creates those for players outside
        # the top 150 and binds the other way by the same unique-name rule. Refusing here
        # failed every DEV run once such a player (Djere, Andreescu on 2026-10-20) entered
        # the top 150. A row already holding a different ESPN id, or two candidate rows,
        # is still a conflict: that is a duplicate for spine_merge, not a binding.
        adopted = set()
        for source_id, name in zip(ids, names):
            current = by_id.get(source_id)
            conflicts = [
                row for row in by_name.get(_tennis_name_key(name), [])
                if current is None or row["id"] != current["id"]
            ]
            if (current is None and len(conflicts) == 1
                    and not str(conflicts[0]["espn_id"] or "")):
                by_id[source_id] = conflicts[0]
                adopted.add(source_id)
            elif conflicts:
                raise ValueError(
                    f"{tour} ESPN id {source_id} conflicts with another stored identity by name"
                )

        updated_at = _iso(_now())
        con.execute("UPDATE players SET active=0, updated_at=? WHERE league=?", (updated_at, tour))
        for identity in identities:
            source_id = str(identity["espn_id"])
            current = by_id.get(source_id)
            if current:
                con.execute(
                    "UPDATE players SET name=?,team=NULL,espn_id=?,active=?,updated_at=?"
                    " WHERE id=?",
                    (identity["name"], source_id, int(identity["active"]), updated_at,
                     current["id"]),
                )
            else:
                con.execute(
                    "INSERT INTO players(name,team,league,espn_id,active,updated_at)"
                    " VALUES(?,NULL,?,?,?,?)",
                    (identity["name"], tour, source_id, int(identity["active"]), updated_at),
                )
        active = con.execute(
            "SELECT COUNT(*) FROM players WHERE league=? AND active=1", (tour,)
        ).fetchone()[0]
        if active != sum(int(row["active"]) for row in identities):
            raise ValueError(f"{tour} active spine count mismatch after publication")
        if own:
            con.commit()
        return {"published": 150, "inserted": sum(1 for value in ids if value not in by_id),
                "adopted": len(adopted)}
    finally:
        if own:
            con.close()


def save_tennis_rankings(tour, rankings, source="espn", con=None):
    """Publish one complete ESPN top-150 snapshot keyed by athlete id.

    ESPN exposes only the current ranking week and caps the response at 150,
    even when a larger limit is requested.  Every capture is therefore kept:
    replacing a row by tour/player would erase the only history we can build.
    Names are display fields resolved from the canonical tennis spine; they
    are never identity keys.
    """
    tour = str(tour or "").lower()
    if tour not in ("atp", "wta"):
        raise ValueError("tennis ranking tour must be atp or wta")
    rankings = list(rankings or [])
    if len(rankings) != 150:
        raise ValueError(f"expected ESPN's complete {tour} top 150, got {len(rankings)}")

    athlete_ids = [str(row.get("espn_athlete_id") or "") for row in rankings]
    ranks = [row.get("rank") for row in rankings]
    if (any(not athlete_id for athlete_id in athlete_ids)
            or len(set(athlete_ids)) != len(athlete_ids)
            or any(not isinstance(rank, int) for rank in ranks)
            or sorted(ranks) != list(range(1, 151))):
        raise ValueError(f"invalid {tour} ranking identity or rank population")

    own = con is None
    con = con or _db()
    try:
        init(con)
        marks = ",".join("?" * len(athlete_ids))
        players = con.execute(
            "SELECT id, name, espn_id FROM players"
            f" WHERE league=? AND espn_id IN ({marks})",
            [tour] + athlete_ids,
        ).fetchall()
        by_espn_id = {str(row["espn_id"]): row for row in players}
        missing = [athlete_id for athlete_id in athlete_ids if athlete_id not in by_espn_id]
        if missing:
            raise ValueError(
                f"{tour} rankings resolve {len(rankings) - len(missing)} of {len(rankings)} "
                f"canonical athletes; refusing partial snapshot"
            )

        captured_at = _iso(_now())
        for row in rankings:
            athlete_id = str(row["espn_athlete_id"])
            player = by_espn_id[athlete_id]
            con.execute(
                "INSERT INTO tennis_ranking_snapshots"
                " (tour, captured_at, espn_athlete_id, player_id, player_name,"
                "  rank, previous_rank, points, source) VALUES (?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(tour, captured_at, espn_athlete_id) DO UPDATE SET"
                " player_id=excluded.player_id, player_name=excluded.player_name,"
                " rank=excluded.rank, previous_rank=excluded.previous_rank,"
                " points=excluded.points, source=excluded.source",
                (tour, captured_at, athlete_id, player["id"], player["name"],
                 row["rank"], row.get("previous_rank"), row.get("points"), source),
            )
        if own:
            con.commit()
        return len(rankings)
    finally:
        if own:
            con.close()


def read_tennis_rankings(tour=None, limit=150, con=None):
    """Read the latest complete capture for one or both tours."""
    if tour is not None:
        tour = str(tour).lower()
        if tour not in ("atp", "wta"):
            raise ValueError("tour must be atp or wta")
    limit = max(1, min(int(limit), 150))
    own = con is None
    con = con or _db()
    try:
        init(con)
        tours = [tour] if tour else ["atp", "wta"]
        result = []
        for selected in tours:
            latest = con.execute(
                "SELECT MAX(captured_at) AS captured_at"
                " FROM tennis_ranking_snapshots WHERE tour=?",
                (selected,),
            ).fetchone()
            captured_at = latest["captured_at"] if latest else None
            if not captured_at:
                continue
            rows = con.execute(
                "SELECT espn_athlete_id, player_id, player_name, rank,"
                " previous_rank, points FROM tennis_ranking_snapshots"
                " WHERE tour=? AND captured_at=? ORDER BY rank LIMIT ?",
                (selected, captured_at, limit),
            ).fetchall()
            try:
                moment = dt.datetime.fromisoformat(captured_at)
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=dt.timezone.utc)
                age = int((_now() - moment).total_seconds())
            except (TypeError, ValueError):
                age = None
            result.append({
                "tour": selected,
                "captured_at": captured_at,
                "age_seconds": age,
                "source": "espn_world_rankings",
                "rankings": [dict(row) for row in rows],
            })
        return result
    finally:
        if own:
            con.close()


def tennis_rankings_need_refresh(tour, max_age=dt.timedelta(hours=24), con=None):
    """Whether a tour lacks a capture made within the bounded daily cadence."""
    own = con is None
    con = con or _db()
    try:
        init(con)
        row = con.execute(
            "SELECT MAX(captured_at) AS captured_at"
            " FROM tennis_ranking_snapshots WHERE tour=?",
            (str(tour).lower(),),
        ).fetchone()
        if not row or not row["captured_at"]:
            return True
        moment = dt.datetime.fromisoformat(row["captured_at"])
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        return _now() - moment >= max_age
    except (TypeError, ValueError):
        return True
    finally:
        if own:
            con.close()


def save_soccer_competition(snapshot, source="espn", con=None):
    """Replace one validated competition hub snapshot atomically."""
    snapshot = dict(snapshot or {})
    league = str(snapshot.get("league") or "").lower()
    if league not in ("mls", "lcup"):
        raise ValueError("soccer competition snapshot must be mls or lcup")
    season = snapshot.get("season")
    if league == "mls":
        groups = list(snapshot.get("groups") or [])
        rows = [row for group in groups for row in (group.get("rows") or [])]
        keys = [str(row.get("abbrev") or "") for row in rows]
        if (not isinstance(season, int) or not groups or not rows
                or any(not key for key in keys) or len(set(keys)) != len(keys)):
            raise ValueError("invalid MLS standings snapshot")
        match_ids = []
        leader_ids = []
    else:
        groups = []
        rounds = list(snapshot.get("rounds") or [])
        leaders = list(snapshot.get("leader_categories") or [])
        match_ids = [
            str(match.get("game_id") or "")
            for round_row in rounds
            for match in (round_row.get("matches") or [])
        ]
        leader_ids = [
            f"{category.get('key')}:{row.get('espn_athlete_id')}"
            for category in leaders
            for row in (category.get("leaders") or [])
        ]
        if (not isinstance(season, int) or not rounds or not match_ids
                or any(not match_id for match_id in match_ids)
                or len(set(match_ids)) != len(match_ids)
                or any(not value.split(":", 1)[-1] for value in leader_ids)
                or len(set(leader_ids)) != len(leader_ids)):
            raise ValueError("invalid Leagues Cup bracket or leaders snapshot")

    own = con is None
    con = con or _db()
    try:
        init(con)
        fetched_at = _iso(_now())
        con.execute(
            "INSERT INTO soccer_competition_snapshots"
            " (league, season, payload, match_count, leader_count, fetched_at, source)"
            " VALUES (?,?,?,?,?,?,?)"
            " ON CONFLICT(league) DO UPDATE SET season=excluded.season,"
            " payload=excluded.payload, match_count=excluded.match_count,"
            " leader_count=excluded.leader_count, fetched_at=excluded.fetched_at,"
            " source=excluded.source",
            (league, season, json.dumps(snapshot), len(match_ids), len(leader_ids),
             fetched_at, source),
        )
        if own:
            con.commit()
        return {
            "matches": len(match_ids),
            "leaders": len(leader_ids),
            "standings": len(rows) if league == "mls" else 0,
        }
    finally:
        if own:
            con.close()


def read_soccer_competition(league, con=None):
    """Read a persisted competition hub snapshot; never fetch a publisher."""
    own = con is None
    con = con or _db()
    try:
        init(con)
        row = con.execute(
            "SELECT payload, fetched_at, source FROM soccer_competition_snapshots"
            " WHERE league=?",
            (str(league).lower(),),
        ).fetchone()
        if not row:
            return None
        snapshot = json.loads(row["payload"])
        snapshot.update({"fetched_at": row["fetched_at"], "source": row["source"]})
        return snapshot
    except (sqlite3.Error, TypeError, ValueError) as exc:
        print(f"[scoreboard_store] read_soccer_competition failed: {type(exc).__name__}: {exc}")
        return None
    finally:
        if own:
            con.close()


def soccer_competition_need_refresh(league, max_age=dt.timedelta(hours=6), con=None):
    own = con is None
    con = con or _db()
    try:
        init(con)
        row = con.execute(
            "SELECT fetched_at FROM soccer_competition_snapshots WHERE league=?",
            (str(league).lower(),),
        ).fetchone()
        if not row:
            return True
        moment = dt.datetime.fromisoformat(row["fetched_at"])
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt.timezone.utc)
        return _now() - moment >= max_age
    except (TypeError, ValueError):
        return True
    finally:
        if own:
            con.close()


def live_targets(now=None, con=None):
    """(league, game_date) pairs holding a game that has started and is not final.

    This is what the live poller refreshes, and it is the whole reason polling
    is cheap: on a quiet morning it returns nothing and the poller spends zero
    requests, while during a slate it returns the one or two leagues actually
    playing rather than all eleven.
    """
    now = now or _now()
    floor = _iso(now - LIVE_TAIL)
    ceiling = _iso(now)
    own = con is None
    con = con or _db()
    try:
        init(con)
        rows = con.execute(
            "SELECT DISTINCT league, game_date FROM scoreboard_snapshots"
            " WHERE (state IS NULL OR state != 'post')"
            "   AND league != 'wc'"
            "   AND start_time IS NOT NULL"
            "   AND start_time <= ? AND start_time >= ?"
            " ORDER BY league, game_date",
            (ceiling, floor),
        ).fetchall()
        return [(row["league"], row["game_date"]) for row in rows]
    except sqlite3.Error as exc:
        print(f"[scoreboard_store] live_targets failed: {type(exc).__name__}: {exc}")
        return []
    finally:
        if own:
            con.close()


RESUMABLE_STATUS = ("suspended", "delayed", "interrupted", "rain")


def _resumable_post_games(con, league, game_date):
    """Count games the store calls finished that the publisher has not finished.

    ESPN reports a suspended match as `state='post'` with `completed=false`.
    Counting state alone therefore ends the refresh for the whole day and freezes
    the snapshot mid-match -- which is how a suspended Shanghai final sat on the
    board for fourteen hours as the permanent record of that day.

    Only resumable statuses count. Postponed, canceled and abandoned are terminal:
    no later request will produce a score, so those must not hold a day open.
    """
    count = 0
    for (payload,) in con.execute(
        "SELECT payload FROM scoreboard_snapshots"
        " WHERE league=? AND game_date=? AND state='post'",
        (league, game_date),
    ):
        try:
            game = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if game.get("completed") is not False:
            continue
        status = str(game.get("status") or game.get("status_detail") or "").lower()
        if any(marker in status for marker in RESUMABLE_STATUS):
            count += 1
    return count


TERMINAL_STATUS = ("postponed", "canceled", "cancelled", "abandoned", "forfeit")

# A start can slip. This long after it, a row still "scheduled" on a day that is
# over is a row nobody closed out rather than a game about to begin.
OVERDUE_AFTER = dt.timedelta(hours=1)


def _status_text(game):
    return str(game.get("status") or game.get("status_detail") or "").lower()


def is_final(game):
    """Did the publisher finish this game? A postponed game is `post` and is not."""
    return game.get("state") == "post" and game.get("completed") is not False


def is_overdue(game):
    """On a day that is over, does this row still owe us a result?

    Postponed, canceled and abandoned are answers. A live row is judged by the
    age of the snapshot, not here.
    """
    status = _status_text(game)
    if any(marker in status for marker in TERMINAL_STATUS):
        return False
    if game.get("state") == "post":
        return (game.get("completed") is False
                and any(marker in status for marker in RESUMABLE_STATUS))
    if game.get("state") == "in":
        return False
    start = _normalize_start(game.get("date"))
    return start is None or _now() - dt.datetime.fromisoformat(start) > OVERDUE_AFTER


def _has_scores(game):
    return all((game.get(side) or {}).get("score") is not None for side in ("home", "away"))


def merge_completed(league, game_date, published, source="espn"):
    """Store a late answer about a day that is over, without losing what we hold.

    `save` replaces the day, which is right for a timer reading a whole slate and
    wrong here: a partial answer would delete finals we already confirmed. So a
    published row updates its own game, a confirmed final only gives way to
    another final, and a game the answer omits stays, unless we hold it on a
    later day because it was moved.

    Returns ``(games, stale)``. ``stale`` are rows the publisher did not confirm
    that are still live or unplayed. While any remain, the day keeps its old
    `fetched_at`, so a frozen live score cannot pass as a fresh one.
    """
    league = league.lower()
    fetched_at = _iso(_now())
    published = {str(g["game_id"]): g for g in published or [] if g.get("game_id")}
    with closing(_db()) as con:
        init(con)
        con.commit()
        con.execute("BEGIN IMMEDIATE")
        try:
            stored, foreign = {}, False
            for row in con.execute(
                    "SELECT game_id, payload, source FROM scoreboard_snapshots"
                    " WHERE league=? AND game_date=? ORDER BY start_time, game_id",
                    (league, game_date)):
                foreign = foreign or (row["source"] or source) != source
                try:
                    stored[row["game_id"]] = json.loads(row["payload"])
                except (TypeError, ValueError):
                    continue
            moved = {row[0] for row in con.execute(
                "SELECT game_id FROM scoreboard_snapshots WHERE league=?"
                " AND game_date > ? AND game_date LIKE '____-__-__'",
                (league, game_date))}

            write, drop = dict(published), set()
            if foreign:
                # Another publisher's ids and team names cannot be matched to
                # these. Take the answer whole when it accounts for every game we
                # hold, and not at all otherwise.
                if sum(map(is_final, published.values())) >= len(stored):
                    drop, stored = set(stored), {}
                else:
                    write = {}
            for game_id, held in stored.items():
                answer = write.get(game_id)
                if answer is None:
                    if game_id in moved and not is_final(held):
                        drop.add(game_id)
                elif is_final(held) and (
                        not is_final(answer) or (_has_scores(held) and not _has_scores(answer))):
                    del write[game_id]

            games = {**{k: v for k, v in stored.items() if k not in drop}, **write}
            stale = [g for k, g in games.items() if k not in write
                     and (g.get("state") == "in" or is_overdue(g))]
            con.executemany(
                "DELETE FROM scoreboard_snapshots WHERE league=? AND game_date=? AND game_id=?",
                [(league, game_date, game_id) for game_id in drop - set(write)])
            con.executemany(
                "INSERT OR REPLACE INTO scoreboard_snapshots"
                " (league, game_date, game_id, payload, state, start_time, fetched_at, source)"
                " VALUES (?,?,?,?,?,?,?,?)",
                [(league, game_date, game_id, json.dumps(game), game.get("state"),
                  _normalize_start(game.get("date")), fetched_at, source)
                 for game_id, game in write.items()])
            con.execute(
                "INSERT INTO scoreboard_refresh (league, game_date, fetched_at, game_count, source)"
                " VALUES (?,?,?,?,?)"
                " ON CONFLICT(league, game_date) DO UPDATE SET game_count=excluded.game_count"
                + ("" if stale or not (write or not games) else
                   ", fetched_at=excluded.fetched_at, source=excluded.source"),
                (league, game_date, fetched_at, len(games), source))
            con.commit()
        except BaseException:
            con.rollback()
            raise
    return list(games.values()), stale


def needs_refresh(league, game_date, empty_backoff=EMPTY_BACKOFF, con=None,
                  future_backoff=FUTURE_BACKOFF):
    """Should the schedule run spend a request on this (league, date)?

    Being in season is not the same as having something new to say. Three cases
    the publisher has already answered, so re-asking buys nothing:

      never fetched      ask, always. A gap must cost a request, not a blank board.
      published nothing  a slate that came back empty is not going to fill in
                         within minutes. Backed off, but not abandoned -- a
                         postponement or a late addition still lands within
                         `empty_backoff`.
      every game final   nothing about a finished day can change. Yesterday's
                         board is fetched once and then never again.

    Returns (True/False, reason). The reason is printed, because a skipped
    request is a decision and an unexplained one is indistinguishable from a bug.
    """
    league = league.lower()
    own = con is None
    con = con or _db()
    try:
        init(con)
        refresh = con.execute(
            "SELECT fetched_at, game_count FROM scoreboard_refresh"
            " WHERE league=? AND game_date=?",
            (league, game_date),
        ).fetchone()
        if refresh is None:
            return True, "never fetched"
        try:
            moment = dt.datetime.fromisoformat(refresh["fetched_at"])
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=dt.timezone.utc)
            age = _now() - moment
        except (ValueError, TypeError):
            return True, "unreadable fetched_at"

        if not refresh["game_count"]:
            if game_date < _today_for(league):
                # An empty day that is OVER stays empty. The backoff exists for
                # a postponement or a late addition, and a finished day can
                # have neither -- so re-asking is a request per viewer for an
                # answer that is already fixed, which is the whole thing this
                # store exists to stop.
                return False, "day is over and published no games"
            if age >= empty_backoff:
                return True, f"empty, last asked {int(age.total_seconds() // 60)}m ago"
            return False, f"published no games {int(age.total_seconds() // 60)}m ago"

        unfinished = con.execute(
            "SELECT COUNT(*) FROM scoreboard_snapshots"
            " WHERE league=? AND game_date=? AND (state IS NULL OR state != 'post')",
            (league, game_date),
        ).fetchone()[0]
        # state='post' is not the same as finished: a suspended match is posted
        # but not completed, and treating it as done ends the day's refresh and
        # freezes the snapshot mid-match.
        unfinished += _resumable_post_games(con, league, game_date)
        if unfinished:
            started = con.execute(
                "SELECT COUNT(*) FROM scoreboard_snapshots"
                " WHERE league=? AND game_date=? AND state IN ('in', 'post')",
                (league, game_date),
            ).fetchone()[0]
            # `started` is what separates "has not begun" from "in flight". The
            # date comparison alone would not: `game_date` is a slate day, so a
            # game can still be running when the league's clock has rolled over.
            # One started game is enough to hand the day straight back to the
            # unfinished path it would otherwise have taken.
            if not started and game_date > _today_for(league):
                minutes = int(age.total_seconds() // 60)
                if age >= future_backoff:
                    return True, f"future slate, last asked {minutes}m ago"
                return False, f"future slate, none started, asked {minutes}m ago"
            return True, f"{unfinished} not final"
        # Older bowl snapshots were normalized before the event headline was
        # retained. Allow a bounded schedule/backfill run to revisit just these
        # slates once. A new snapshot with an explicit null subtitle has already
        # checked the publisher and must not cause repeated requests.
        if league == "ncaaf" and con.execute(
            "SELECT 1 FROM scoreboard_snapshots WHERE league=? AND game_date=?"
            " AND json_extract(payload, '$.competition_type')='Bowl Game'"
            " AND json_type(payload, '$.subtitle') IS NULL LIMIT 1",
            (league, game_date),
        ).fetchone():
            return True, "legacy bowl snapshot missing event note"
        return False, "every game final"
    except sqlite3.Error as exc:
        # A store that cannot answer must not be read as "nothing to do".
        return True, f"store unreadable: {type(exc).__name__}: {exc}"
    finally:
        if own:
            con.close()


def coverage(con=None):
    """One row per stored (league, date): count, age, source. For the audit."""
    own = con is None
    con = con or _db()
    try:
        init(con)
        return con.execute(
            "SELECT league, game_date, game_count, fetched_at, source"
            " FROM scoreboard_refresh ORDER BY game_date DESC, league"
        ).fetchall()
    finally:
        if own:
            con.close()
