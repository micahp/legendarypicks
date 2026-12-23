"""NBA weekly lineups: persisted contests and entries, live scoring, leaderboard and finalization.

OWNERSHIP WITHOUT SIGN-IN. An entry belongs to an `owner_key`. Today that is the app's device id
(`device:<X-Device-Id>`), the same identity the app already sends for UFC picks and draft notes. Shared
sign-in is being built separately, so `account_id` is a nullable column: `attach_account` binds a
device's entries to an account id later without changing any entry. A guest id is never treated as an
account. The owner key is never returned to anyone.

ONE ENTRY PER OWNER PER CONTEST. A contest is one Monday-to-Monday (ET) week. Entries can be created
and replaced until the lock, which is the first playable game's scheduled start, checked against the
server clock inside the same transaction as the write. After lock an entry cannot change.

FROZEN ELIGIBILITY. Each save records the picked players' team, slot eligibility and eligible game ids in
`nba_weekly_contest_players` (refreshed by every save before lock, never after). Scoring builds the core
`Contest` from those frozen rows, so a roster move after lock cannot change whose games count.

SCORING. All arithmetic is the pure core (`nba_weekly_lineups`): exact tenths, one contribution per
player/game shared by every entry, missing evidence never zero, ranks withheld before lock or while any
entered player's required evidence is missing. Inputs come from `nba_weekly_stats` (DB only).

FINALIZATION. When every game in the contest is final (or an organizer `void`) and every entry's score is
final, `finalize` stores the standings in `nba_weekly_results` with a revision. A later stat correction
that changes any total stores a new revision and keeps the previous one in `nba_weekly_result_history`.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta

from nba_weekly_lineups import (GROUPED_STARTERS, SCORING_VERSION, Candidate, Contest, SlateGame,
                                instant, leaderboard, score_lineup, weekly_window)
import nba_weekly_stats as stats

MAX_LIVE_AGE = timedelta(minutes=15)
OPEN_LEAD = timedelta(days=7)
_OWNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_weekly_contests(
  id TEXT PRIMARY KEY, starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, opens_at TEXT NOT NULL,
  locks_at TEXT NOT NULL, scoring_version TEXT NOT NULL, slots TEXT NOT NULL, games TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nba_weekly_contest_players(
  contest_id TEXT NOT NULL REFERENCES nba_weekly_contests(id), player_id INTEGER NOT NULL,
  name TEXT, team TEXT NOT NULL, position TEXT, eligible_positions TEXT NOT NULL, game_ids TEXT NOT NULL,
  recorded_at TEXT NOT NULL, PRIMARY KEY (contest_id, player_id));
CREATE TABLE IF NOT EXISTS nba_weekly_entries(
  id TEXT PRIMARY KEY, contest_id TEXT NOT NULL REFERENCES nba_weekly_contests(id),
  owner_key TEXT NOT NULL, account_id TEXT, display_name TEXT NOT NULL, picks TEXT NOT NULL,
  revision INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE (contest_id, owner_key));
CREATE INDEX IF NOT EXISTS idx_nba_weekly_entries_account ON nba_weekly_entries(account_id);
CREATE TABLE IF NOT EXISTS nba_weekly_entry_history(
  entry_id TEXT NOT NULL, revision INTEGER NOT NULL, picks TEXT NOT NULL, saved_at TEXT NOT NULL,
  PRIMARY KEY (entry_id, revision));
CREATE TABLE IF NOT EXISTS nba_weekly_results(
  contest_id TEXT NOT NULL, entry_id TEXT NOT NULL, rank INTEGER NOT NULL, points_tenths INTEGER NOT NULL,
  revision INTEGER NOT NULL, finalized_at TEXT NOT NULL, PRIMARY KEY (contest_id, entry_id));
CREATE TABLE IF NOT EXISTS nba_weekly_result_history(
  contest_id TEXT NOT NULL, revision INTEGER NOT NULL, finalized_at TEXT NOT NULL, reason TEXT NOT NULL,
  standings TEXT NOT NULL, PRIMARY KEY (contest_id, revision));
"""


class EntryError(ValueError):
    """A request the rules refuse. `status` is the HTTP status the API answers with."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    stats.ensure_schema(connection)


def owner_key(device_id: str | None) -> str:
    value = (device_id or "").strip()
    if not _OWNER.fullmatch(value):
        raise EntryError("A device id (X-Device-Id, 8 to 64 letters, digits, - or _) is required", 400)
    return f"device:{value}"


def _iso(value: datetime) -> str:
    return instant(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return instant(datetime.fromisoformat(str(value).replace("Z", "+00:00")))


def contest_id_for(starts_at: datetime) -> str:
    from zoneinfo import ZoneInfo
    return f"nba-week-{starts_at.astimezone(ZoneInfo('America/New_York')).date().isoformat()}"


def _default_name(owner: str) -> str:
    return "Guest " + hashlib.sha256(owner.encode()).hexdigest()[:4].upper()


def _clean_name(name: str | None, owner: str) -> str:
    text = re.sub(r"\s+", " ", str(name or "")).strip()
    if not text:
        return _default_name(owner)
    if len(text) > 24 or not re.fullmatch(r"[\w .'\-]+", text):
        raise EntryError("Display name: up to 24 letters, digits, spaces, . ' or -")
    return text


# --- contests -----------------------------------------------------------------------------------

def pool_contest(pool: dict) -> Contest:
    """The core Contest for a published weekly pool (the same pool the app shows)."""
    playable = [g for g in pool["games"] if g["state"] not in {"postponed", "void"}]
    if not playable or not pool["week"]["locks_at"]:
        raise EntryError("No playable NBA games this week", 404)
    starts_at = _parse(pool["week"]["starts_at"])
    candidates = tuple(Candidate(p["id"], frozenset(p["eligible_positions"]), tuple(p["game_ids"]))
                       for p in pool["players"])
    return Contest(contest_id_for(starts_at), starts_at, _parse(pool["week"]["ends_at"]),
                   starts_at - OPEN_LEAD, _parse(pool["week"]["locks_at"]),
                   tuple(SlateGame(g["id"], _parse(g["start_at"])) for g in playable),
                   candidates, GROUPED_STARTERS)


def _upsert_contest(connection, contest: Contest, pool: dict, now: datetime) -> None:
    games = [{k: g[k] for k in ("id", "start_at", "day", "away_team", "home_team")}
             for g in pool["games"] if g["state"] not in {"postponed", "void"}]
    connection.execute(
        """INSERT INTO nba_weekly_contests(id, starts_at, ends_at, opens_at, locks_at, scoring_version, slots,
                                           games, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET locks_at=excluded.locks_at, games=excluded.games,
                                         updated_at=excluded.updated_at
           WHERE ? < nba_weekly_contests.locks_at""",
        (contest.id, _iso(contest.starts_at), _iso(contest.ends_at), _iso(contest.opens_at),
         _iso(contest.locks_at), SCORING_VERSION,
         json.dumps([{"id": s.id, "position": s.position} for s in contest.slots]), json.dumps(games),
         _iso(now), _iso(now), _iso(now)))


def stored_contest(connection, contest_id: str):
    ensure_schema(connection)
    return connection.execute("SELECT * FROM nba_weekly_contests WHERE id=?", (contest_id,)).fetchone()


def contest_for_day(connection, day: date) -> sqlite3.Row | None:
    starts_at, _ = weekly_window(day)
    return stored_contest(connection, contest_id_for(starts_at))


def scoring_contest(connection, row) -> Contest | None:
    """The frozen Contest for scoring: stored games and every player any entry picked."""
    players = connection.execute(
        "SELECT * FROM nba_weekly_contest_players WHERE contest_id=?", (row["id"],)).fetchall()
    if not players:
        return None
    games = json.loads(row["games"])
    game_ids = {g["id"] for g in games}
    candidates = []
    for p in players:
        ids = tuple(g for g in json.loads(p["game_ids"]) if g in game_ids)
        if ids:
            candidates.append(Candidate(int(p["player_id"]), frozenset(json.loads(p["eligible_positions"])), ids))
    return Contest(row["id"], _parse(row["starts_at"]), _parse(row["ends_at"]), _parse(row["opens_at"]),
                   _parse(row["locks_at"]), tuple(SlateGame(g["id"], _parse(g["start_at"])) for g in games),
                   tuple(candidates), GROUPED_STARTERS)


# --- entries ------------------------------------------------------------------------------------

def _public_entry(row, contest_row, now: datetime) -> dict:
    return {"id": row["id"], "contest_id": row["contest_id"], "display_name": row["display_name"],
            "picks": json.loads(row["picks"]), "revision": row["revision"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "locked": now >= _parse(contest_row["locks_at"]), "locks_at": contest_row["locks_at"],
            "account_linked": row["account_id"] is not None}


def save_entry(connection, pool: dict, owner: str, picks: dict, *, now: datetime,
               display_name: str | None = None) -> dict:
    """Create or replace the owner's entry for the pool's week. Refuses after lock (423)."""
    ensure_schema(connection)
    contest = pool_contest(pool)
    if not isinstance(picks, dict) or not all(isinstance(v, int) and not isinstance(v, bool)
                                              for v in picks.values()):
        raise EntryError("picks must map each slot to an NBA player id")
    if connection.in_transaction:
        connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    try:
        if not instant(now) < instant(contest.locks_at):
            raise EntryError("This week's lineups locked at the first tip-off", 423)
        try:
            roster = contest.validate_submission(picks, now)
        except ValueError as exc:
            raise EntryError(str(exc)) from exc
        _upsert_contest(connection, contest, pool, now)
        by_id = {p["id"]: p for p in pool["players"]}
        for _, pid in roster:
            p = by_id[pid]
            connection.execute(
                """INSERT OR REPLACE INTO nba_weekly_contest_players VALUES (?,?,?,?,?,?,?,?)""",
                (contest.id, pid, p["name"], p["team"], p["position"], json.dumps(p["eligible_positions"]),
                 json.dumps(p["game_ids"]), _iso(now)))
        clean = json.dumps(dict(roster))
        existing = connection.execute(
            "SELECT * FROM nba_weekly_entries WHERE contest_id=? AND owner_key=?", (contest.id, owner)).fetchone()
        if existing is None:
            entry_id = secrets.token_hex(8)
            name = _clean_name(display_name, owner)
            connection.execute(
                "INSERT INTO nba_weekly_entries VALUES (?,?,?,?,?,?,?,?,?)",
                (entry_id, contest.id, owner, None, name, clean, 1, _iso(now), _iso(now)))
            revision = 1
        else:
            entry_id, revision = existing["id"], existing["revision"] + 1
            name = _clean_name(display_name, owner) if display_name else existing["display_name"]
            connection.execute(
                "UPDATE nba_weekly_entries SET picks=?, display_name=?, revision=?, updated_at=? WHERE id=?",
                (clean, name, revision, _iso(now), entry_id))
        connection.execute("INSERT INTO nba_weekly_entry_history VALUES (?,?,?,?)",
                           (entry_id, revision, clean, _iso(now)))
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    row = connection.execute("SELECT * FROM nba_weekly_entries WHERE id=?", (entry_id,)).fetchone()
    return _public_entry(row, stored_contest(connection, contest.id), now)


def get_entry(connection, contest_id: str, owner: str, now: datetime) -> dict | None:
    ensure_schema(connection)
    contest_row = stored_contest(connection, contest_id)
    if contest_row is None:
        return None
    row = connection.execute("SELECT * FROM nba_weekly_entries WHERE contest_id=? AND owner_key=?",
                             (contest_id, owner)).fetchone()
    return _public_entry(row, contest_row, now) if row else None


def attach_account(connection, owner: str, account_id: str) -> int:
    """Bind every entry this device owns to a shared-auth account id. Returns entries changed."""
    ensure_schema(connection)
    if not account_id or not str(account_id).strip():
        raise EntryError("account id required")
    cur = connection.execute(
        "UPDATE nba_weekly_entries SET account_id=? WHERE owner_key=? AND (account_id IS NULL OR account_id=?)",
        (account_id, owner, account_id))
    connection.commit()
    return cur.rowcount


# --- scoring views ------------------------------------------------------------------------------

def _entries(connection, contest_id: str):
    return connection.execute(
        "SELECT * FROM nba_weekly_entries WHERE contest_id=? ORDER BY created_at, id", (contest_id,)).fetchall()


def _board(connection, row, now: datetime):
    contest = scoring_contest(connection, row)
    entries = _entries(connection, row["id"])
    if contest is None or not entries:
        return contest, entries, [], {}
    obs = stats.observations(connection, [g.id for g in contest.games], now)
    standings = leaderboard(contest, {e["id"]: json.loads(e["picks"]) for e in entries}, obs,
                            now=now, max_live_age=MAX_LIVE_AGE)
    return contest, entries, standings, {g.game_id: g for g in obs}


def _counts(score) -> dict:
    states = [c.state for c in score.contributions]
    return {"final": sum(s in {"final", "dnp"} for s in states), "live": sum(s == "live" for s in states),
            "upcoming": sum(s in {"scheduled", "delayed"} for s in states),
            "unavailable": sum(s in {"unknown", "stale", "missing_stats", "postponed", "suspended"}
                               for s in states)}


def _contest_state(contest_row, now: datetime, standings, obs) -> str:
    if now < _parse(contest_row["locks_at"]):
        return "open"
    if standings and all(s.score.final for s in standings):
        return "final"
    return "live"


def _points(tenths):
    return None if tenths is None else tenths / 10


def _game_row(game: dict, team: str, obs_row) -> dict:
    away = game["away_team"] == team
    out = {"id": game["id"], "day": game["day"], "start_at": game["start_at"], "away": away,
           "opponent": game["home_team"] if away else game["away_team"], "state": "scheduled",
           "status": None, "team_score": None, "opponent_score": None}
    if obs_row is not None:
        out["state"], out["status"] = obs_row["state"], obs_row["status_detail"]
        scores = {obs_row["home_team"]: obs_row["home_score"], obs_row["away_team"]: obs_row["away_score"]}
        out["team_score"], out["opponent_score"] = scores.get(team), scores.get(out["opponent"])
    return out


_STATE_LABELS = {"final": "Final", "dnp": "Did not play", "live": "Live", "scheduled": "Upcoming",
                 "delayed": "Delayed", "stale": "Live data stale", "missing_stats": "Stats missing",
                 "unknown": "No data yet", "postponed": "Postponed", "suspended": "Suspended", "void": "Void"}


def _contribution_rows(connection, contest_row, contest, score, player_meta, now):
    games = {g["id"]: g for g in json.loads(contest_row["games"])}
    pids = {c.player_id for c in score.contributions}
    lines = stats.player_lines(connection, games, pids, now)
    status = stats.game_status(connection, games, now)
    rows = []
    for c in score.contributions:
        meta = player_meta[c.player_id]
        line = lines.get((c.player_id, c.game_id))
        state = c.state
        reason = None
        if line is not None and line["dnp_reason"]:
            reason = line["dnp_reason"]
        if state == "live" and line is not None and not line["entered"]:
            reason = reason or "not_entered"
        row = _game_row(games[c.game_id], meta["team"], status.get(c.game_id))
        row.update({"player_id": c.player_id, "game_id": c.game_id, "scoring_state": state,
                    "label": _STATE_LABELS.get(state, state), "reason": reason,
                    "points": _points(c.points_tenths), "observed_at": _iso(c.observed_at) if c.observed_at else None,
                    "source": c.source, "minutes": line["minutes"] if line is not None else None,
                    "stats": ({k: line[col] for k, col in stats.STAT_COLUMNS.items()}
                              if line is not None and line["pts"] is not None else None)})
        rows.append(row)
    return rows


def _player_meta(connection, contest_id):
    return {int(r["player_id"]): {"id": int(r["player_id"]), "name": r["name"], "team": r["team"],
                                  "position": r["position"], "eligible_positions": json.loads(r["eligible_positions"])}
            for r in connection.execute("SELECT * FROM nba_weekly_contest_players WHERE contest_id=?", (contest_id,))}


def _rank_of(standings, entry_id):
    return next((s for s in standings if s.entry_id == entry_id), None)


def live_entry(connection, contest_id: str, owner: str, now: datetime) -> dict:
    """The owner's lineup scored now: per slot, per game, with totals, coverage and rank."""
    ensure_schema(connection)
    contest_row = stored_contest(connection, contest_id)
    if contest_row is None:
        raise EntryError("No entries for this week yet", 404)
    entry = connection.execute("SELECT * FROM nba_weekly_entries WHERE contest_id=? AND owner_key=?",
                               (contest_id, owner)).fetchone()
    if entry is None:
        raise EntryError("You have no lineup for this week", 404)
    contest, entries, standings, obs = _board(connection, contest_row, now)
    mine = _rank_of(standings, entry["id"])
    score = mine.score
    meta = _player_meta(connection, contest_id)
    rows = _contribution_rows(connection, contest_row, contest, score, meta, now)
    picks = json.loads(entry["picks"])
    slots = []
    for slot in contest.slots:
        pid = picks[slot.id]
        mine_rows = [r for r in rows if r["player_id"] == pid]
        known = [r["points"] for r in mine_rows if r["points"] is not None]
        slots.append({"slot": slot.id, "player": meta[pid], "games": mine_rows,
                      "points": round(sum(known), 1) if known else None,
                      **{k: v for k, v in _player_counts(mine_rows).items()}})
    return {"contest": _contest_summary(contest_row, now, standings, obs, len(entries)),
            "entry": _public_entry(entry, contest_row, now),
            "points": _points(score.observed_tenths), "coverage_complete": score.coverage_complete,
            "final": score.final, "rank": mine.rank, "entries": len(entries),
            "counts": _counts(score), "slots": slots,
            "timeline": _timeline(rows, contest_row)}


def _player_counts(rows):
    return {"games_final": sum(r["scoring_state"] in {"final", "dnp"} for r in rows),
            "games_live": sum(r["scoring_state"] == "live" for r in rows),
            "games_left": sum(r["scoring_state"] in {"scheduled", "delayed"} for r in rows)}


def _timeline(rows, contest_row):
    """Cumulative earned points by ET day of the week (Mon..Sun), from finished and live games."""
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    per_day = {d: 0.0 for d in days}
    has = {d: False for d in days}
    for r in rows:
        if r["points"] is not None:
            per_day[r["day"]] += r["points"]
            has[r["day"]] = True
    out, total = [], 0.0
    last = max((i for i, d in enumerate(days) if has[d]), default=-1)
    for i, d in enumerate(days):
        total += per_day[d]
        out.append({"day": d, "points": round(total, 1) if i <= last else None})
    return out


def _contest_summary(contest_row, now, standings, obs, entry_count):
    games = json.loads(contest_row["games"])
    states = [obs[g["id"]].state if g["id"] in obs else "scheduled" for g in games]
    return {"id": contest_row["id"], "starts_at": contest_row["starts_at"], "ends_at": contest_row["ends_at"],
            "locks_at": contest_row["locks_at"], "state": _contest_state(contest_row, now, standings, obs),
            "scoring_version": contest_row["scoring_version"], "entries": entry_count,
            "games": {"total": len(games), "final": states.count("final"), "live": states.count("live"),
                      "upcoming": sum(s in {"scheduled", "delayed"} for s in states),
                      "other": sum(s not in {"final", "live", "scheduled", "delayed"} for s in states)},
            "as_of": _iso(now)}


def leaderboard_view(connection, contest_id: str, now: datetime, *, owner: str | None = None,
                     limit: int = 50, offset: int = 0) -> dict:
    """Ranked entries (names and totals only; nobody's picks are exposed) plus the caller's own row."""
    ensure_schema(connection)
    contest_row = stored_contest(connection, contest_id)
    if contest_row is None:
        raise EntryError("No entries for this week yet", 404)
    contest, entries, standings, obs = _board(connection, contest_row, now)
    by_id = {e["id"]: e for e in entries}
    mine = None
    if owner:
        mine_row = next((e for e in entries if e["owner_key"] == owner), None)
        mine = mine_row["id"] if mine_row else None
    ranked = [s for s in standings]
    if ranked and ranked[0].rank is not None:
        ranked.sort(key=lambda s: (s.rank, by_id[s.entry_id]["display_name"]))
    else:
        ranked.sort(key=lambda s: by_id[s.entry_id]["created_at"])

    def row(s):
        return {"entry_id": s.entry_id, "rank": s.rank, "name": by_id[s.entry_id]["display_name"],
                "points": _points(s.score.observed_tenths), "final": s.score.final,
                "coverage_complete": s.score.coverage_complete, "you": s.entry_id == mine,
                "player_games": _counts(s.score)}

    results = connection.execute(
        "SELECT MAX(revision), MAX(finalized_at) FROM nba_weekly_results WHERE contest_id=?",
        (contest_id,)).fetchone()
    withheld = None
    if ranked and ranked[0].rank is None:
        withheld = ("Ranks start at lock" if now < _parse(contest_row["locks_at"])
                    else "Ranks are held until every entered player's stats are in")
    return {"contest": _contest_summary(contest_row, now, standings, obs, len(entries)),
            "rows": [row(s) for s in ranked[offset:offset + limit]], "total": len(ranked),
            "offset": offset, "limit": limit,
            "you": next((row(s) for s in ranked if s.entry_id == mine), None),
            "ranks_withheld": withheld,
            "finalized": ({"revision": results[0], "finalized_at": results[1]} if results[0] else None)}


def player_breakdown(connection, contest_id: str, player_id: int, now: datetime) -> dict:
    """One contest player's games this week: state, stat line and fantasy points per game."""
    ensure_schema(connection)
    contest_row = stored_contest(connection, contest_id)
    if contest_row is None:
        raise EntryError("No entries for this week yet", 404)
    meta = _player_meta(connection, contest_id)
    if player_id not in meta:
        raise EntryError("That player is in no lineup this week", 404)
    contest = scoring_contest(connection, contest_row)
    # The core scores whole lineups; score any real entry holding this player. The player's own
    # contributions do not depend on who else is in that lineup.
    entry = next((e for e in _entries(connection, contest_id) if player_id in json.loads(e["picks"]).values()), None)
    obs = stats.observations(connection, [g.id for g in contest.games], now)
    picks = json.loads(entry["picks"])
    score = score_lineup(contest, picks, obs, now=now, max_live_age=MAX_LIVE_AGE)
    rows = [r for r in _contribution_rows(connection, contest_row, contest, score, meta, now)
            if r["player_id"] == player_id]
    known = [r["points"] for r in rows if r["points"] is not None]
    return {"contest": {"id": contest_id, "as_of": _iso(now)}, "player": meta[player_id], "games": rows,
            "points": round(sum(known), 1) if known else None, **_player_counts(rows),
            "scoring_version": contest_row["scoring_version"]}


def is_finalized(connection, contest_id: str) -> bool:
    ensure_schema(connection)
    return connection.execute("SELECT 1 FROM nba_weekly_results WHERE contest_id=? LIMIT 1",
                              (contest_id,)).fetchone() is not None


# --- finalization -------------------------------------------------------------------------------

def finalize(connection, contest_id: str, now: datetime) -> dict:
    """Store final standings once every entry is final; a changed total stores a new revision."""
    ensure_schema(connection)
    contest_row = stored_contest(connection, contest_id)
    if contest_row is None:
        return {"status": "no_contest"}
    contest, entries, standings, obs = _board(connection, contest_row, now)
    if not standings:
        return {"status": "no_entries"}
    games = json.loads(contest_row["games"])
    if not all(g["id"] in obs and obs[g["id"]].state in {"final", "void"} for g in games):
        return {"status": "not_final"}
    if not all(s.score.final and s.rank is not None for s in standings):
        return {"status": "incomplete"}
    table = [{"entry_id": s.entry_id, "rank": s.rank, "points_tenths": s.score.observed_tenths} for s in standings]
    previous = connection.execute(
        "SELECT standings, revision FROM nba_weekly_result_history WHERE contest_id=? ORDER BY revision DESC LIMIT 1",
        (contest_id,)).fetchone()
    if previous is not None and json.loads(previous["standings"]) == table:
        return {"status": "unchanged", "revision": previous["revision"]}
    revision = (previous["revision"] + 1) if previous else 1
    reason = "first_final" if previous is None else "stat_correction"
    connection.execute("INSERT INTO nba_weekly_result_history VALUES (?,?,?,?,?)",
                       (contest_id, revision, _iso(now), reason, json.dumps(table)))
    connection.execute("DELETE FROM nba_weekly_results WHERE contest_id=?", (contest_id,))
    connection.executemany("INSERT INTO nba_weekly_results VALUES (?,?,?,?,?,?)",
                           [(contest_id, r["entry_id"], r["rank"], r["points_tenths"], revision, _iso(now))
                            for r in table])
    connection.commit()
    return {"status": "finalized", "revision": revision, "reason": reason, "entries": len(table)}
