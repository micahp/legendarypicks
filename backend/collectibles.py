"""Earned collectibles: next-goal picks, called-it cards and game packs.

Spec: docs/specifications/EARNED-COLLECTIBLES.md (Micah's two mockups, 2026-12-28).

Three things are earned, never bought or traded:

* A **called-it card** when a pick is graded correct. For a next-goal-scorer pick it names the
  scorer, the time the pick locked and the time the goal went in. For a game-winner pick
  (``predictions``) it names the team.
* A **game pack** when a fan made at least ``PACK_MIN_PICKS`` picks on one game (the winner pick
  plus next-goal picks) and every graded one was correct. It holds ``PACK_CARDS`` cards of that
  game's real top performers from the completed box score, hidden until the pack is opened.

Grading rule for a next-goal pick: the pick locks at the server time it was received. It wins
only when the first goal whose ESPN ``wallclock`` is later than the lock was scored by the
picked athlete. A goal scored before the lock, even one not yet published when the fan picked,
can never count for that pick. Shootout attempts are not goals. If the game ends with no goal
after the lock, the pick is void (neither right nor wrong).

A live goal is trusted only after it has stood for ``STAND_MS`` of real time (coach's challenges
and video reviews resolve well within that); a completed summary is final and also re-checks
earlier grades. A graded goal that disappears from the completed summary voids the pick and
its card with the reason recorded, never silently.

Nothing here downloads images or calls a generator. Card photos come only from the athlete
image library's usable, free, non-illustration rows (``editorial_images.lookup``, which never
queues a job), and ``LP_CARD_PHOTOS=0`` turns photos off.

This module is stdlib only so its grading can be tested without the web stack; the HTTP
routes live in ``routers/collectibles.py`` and the scheduled job is ``main()`` below.
"""
from __future__ import annotations

import card_image_capture as audit
import datetime as dt
import json
import logging
import os
import secrets
import sqlite3
import sys
import time
from contextlib import closing
from typing import Any, Dict, Iterable, List, Optional, Tuple

log = logging.getLogger("collectibles")

LIVE_PICK_LEAGUES = ("nhl",)
STAND_MS = int(os.environ.get("LP_COLLECTIBLE_STAND_MS", str(5 * 60 * 1000)))
PACK_MIN_PICKS = 3
PACK_CARDS = 3
# The percent shows on a card only from this many fans; below it the card says "N of M".
RARITY_MIN_FANS = 20

# Factual rivalry names for the pack title. Anything not listed is titled by its two teams.
RIVALRIES = {
    ("nhl", frozenset(("EDM", "CGY"))): "Battle of Alberta",
    ("nhl", frozenset(("PHI", "PIT"))): "Battle of Pennsylvania",
    ("nhl", frozenset(("MTL", "QUE"))): "Battle of Quebec",
    ("nhl", frozenset(("NYR", "NYI"))): "Battle of New York",
    ("nhl", frozenset(("FLA", "TB"))): "Battle of Florida",
    ("nhl", frozenset(("BOS", "MTL"))): "Original Six",
    ("nhl", frozenset(("CHI", "DET"))): "Original Six",
    ("nhl", frozenset(("TOR", "MTL"))): "Original Six",
}

SCHEMA_LIVE_PICKS = (
    "CREATE TABLE live_picks ("
    "id INTEGER PRIMARY KEY, league TEXT NOT NULL, game_id TEXT NOT NULL, "
    "device_id TEXT NOT NULL, account_id TEXT, pick_type TEXT NOT NULL, "
    "athlete_id TEXT NOT NULL, athlete_name TEXT, team_abbrev TEXT, jersey TEXT, "
    "locked_at_ms INTEGER NOT NULL, goals_before INTEGER, settled_at INTEGER, result TEXT, "
    "goal_play_id TEXT, goal_wallclock_ms INTEGER, goal_scorer_name TEXT, "
    "crowd_count INTEGER, crowd_total INTEGER, void_reason TEXT)"
)
SCHEMA_CARDS = (
    "CREATE TABLE collectible_cards ("
    "id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, source TEXT NOT NULL UNIQUE, "
    "device_id TEXT, account_id TEXT, kind TEXT NOT NULL, league TEXT NOT NULL, "
    "game_id TEXT NOT NULL, subject TEXT NOT NULL, athlete_id TEXT, athlete_name TEXT, "
    "team_abbrev TEXT, team_name TEXT, team_color TEXT, team_alt_color TEXT, jersey TEXT, "
    "ribbon TEXT NOT NULL, away_abbrev TEXT, home_abbrev TEXT, game_date TEXT, "
    "locked_at_ms INTEGER, event_at_ms INTEGER, event_label TEXT, stat_line TEXT, "
    "goal_play_id TEXT, crowd_count INTEGER, crowd_total INTEGER, pack_id INTEGER, "
    "status TEXT NOT NULL DEFAULT 'active', void_reason TEXT, created_at INTEGER NOT NULL)"
)
SCHEMA_PACKS = (
    "CREATE TABLE collectible_packs ("
    "id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, device_id TEXT NOT NULL, "
    "account_id TEXT, league TEXT NOT NULL, game_id TEXT NOT NULL, title TEXT NOT NULL, "
    "away_abbrev TEXT, home_abbrev TEXT, away_color TEXT, home_color TEXT, game_date TEXT, "
    "picks_correct INTEGER NOT NULL, picks_total INTEGER NOT NULL, card_count INTEGER NOT NULL, "
    "opened_at INTEGER, created_at INTEGER NOT NULL, UNIQUE(device_id, league, game_id))"
)
SCHEMA_FINALS = (
    "CREATE TABLE collectible_finals ("
    "league TEXT NOT NULL, game_id TEXT NOT NULL, finalized_at INTEGER NOT NULL, "
    "PRIMARY KEY(league, game_id))"
)
# Migration 20261228_005: the free welcome pack every user may claim once (Micah, 2026-12-28:
# "all users can pick one pack as a consolation prize"). Kept in its own table so the packs table
# is never altered: a pack is a welcome pack when it has a row here. One per device (primary key)
# and one per signed-in account (partial unique index), enforced by the database.
SCHEMA_WELCOME = (
    "CREATE TABLE collectible_welcome ("
    "device_id TEXT PRIMARY KEY, pack_id INTEGER NOT NULL UNIQUE, account_id TEXT, created_at INTEGER NOT NULL)"
)
WELCOME_INDEXES = (
    ("collectible_welcome_account",
     "CREATE UNIQUE INDEX collectible_welcome_account ON collectible_welcome(account_id) WHERE account_id IS NOT NULL"),
)
WELCOME_DAYS = 7          # a welcome pack can come from an NHL game finished in the last week
WELCOME_GAMES = 20        # the newest this many such games are offered

INDEXES = (
    ("live_picks_game", "CREATE INDEX live_picks_game ON live_picks(league, game_id, settled_at)"),
    ("live_picks_owner", "CREATE INDEX live_picks_owner ON live_picks(device_id, league, game_id)"),
    ("collectible_cards_owner", "CREATE INDEX collectible_cards_owner ON collectible_cards(device_id, account_id)"),
    ("collectible_packs_owner", "CREATE INDEX collectible_packs_owner ON collectible_packs(device_id, account_id)"),
)


def ensure_tables(con: sqlite3.Connection) -> None:
    """Create the four tables for tests and throwaway databases. Real databases get them from
    migrate_schema.py; this never alters an existing table."""
    for name, sql in (("live_picks", SCHEMA_LIVE_PICKS), ("collectible_cards", SCHEMA_CARDS),
                      ("collectible_packs", SCHEMA_PACKS), ("collectible_finals", SCHEMA_FINALS)):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone():
            con.execute(sql)
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='collectible_welcome'").fetchone():
        con.execute(SCHEMA_WELCOME)
    for name, sql in INDEXES + WELCOME_INDEXES:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (name,)).fetchone():
            con.execute(sql)


def tables_ready(con: sqlite3.Connection) -> bool:
    names = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
        "('live_picks','collectible_cards','collectible_packs','collectible_finals')")}
    return len(names) == 4 and _has_table(con, "collectible_welcome")


def now_ms() -> int:
    return int(time.time() * 1000)


def _iso_ms(value: Any) -> Optional[int]:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return int(parsed.timestamp() * 1000)


def _code() -> str:
    return secrets.token_urlsafe(9)


# --------------------------------------------------------------------------- reading a summary

def game_info(summary: Dict[str, Any]) -> Dict[str, Any]:
    """State, teams, colors and start of one ESPN summary."""
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    status = (comp.get("status") or {}).get("type") or {}
    teams = {}
    for c in comp.get("competitors") or []:
        team = c.get("team") or {}
        side = c.get("homeAway")
        if side not in ("home", "away"):
            continue
        teams[side] = {
            "id": str(team.get("id") or ""),
            "abbrev": team.get("abbreviation"),
            "name": team.get("displayName") or team.get("name"),
            "nickname": team.get("nickname") or team.get("shortDisplayName"),
            "color": "#" + team["color"] if team.get("color") else None,
            "alt_color": "#" + team["alternateColor"] if team.get("alternateColor") else None,
            "score": c.get("score"),
            "winner": c.get("winner"),
        }
    start = comp.get("date")
    return {
        "state": status.get("state"),
        "completed": bool(status.get("completed")),
        "detail": status.get("shortDetail") or status.get("detail"),
        "start": start,
        "game_date": _local_date(start),
        "away": teams.get("away") or {},
        "home": teams.get("home") or {},
    }


def _local_date(start: Any) -> Optional[str]:
    """The game's US Central calendar date, as fans and the card read it."""
    ms = _iso_ms(start)
    if ms is None:
        return None
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("America/Chicago")
    except Exception:  # pragma: no cover - zoneinfo is stdlib on 3.9+
        tz = dt.timezone(dt.timedelta(hours=-6))
    return dt.datetime.fromtimestamp(ms / 1000, tz=tz).date().isoformat()


def _is_shootout(play: Dict[str, Any]) -> bool:
    period = play.get("period") or {}
    if str(period.get("displayValue") or "").upper() in ("SO", "S/O", "SHOOTOUT"):
        return True
    kind = play.get("type") or {}
    return "shootout" in str(kind.get("abbreviation") or kind.get("text") or "").lower()


def goals(summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Every goal in the summary with its wallclock and scorer, oldest first.

    A goal without a wallclock or a scorer id cannot grade a pick and is returned with that
    field empty, so the caller can report it rather than guess."""
    info = game_info(summary)
    by_team = {info["away"].get("id"): info["away"], info["home"].get("id"): info["home"]}
    out = []
    for play in summary.get("plays") or []:
        if not play.get("scoringPlay") or _is_shootout(play):
            continue
        scorer = next((p.get("athlete") or {} for p in play.get("participants") or []
                       if p.get("type") == "scorer"), {})
        team = by_team.get(str((play.get("team") or {}).get("id") or ""), {})
        out.append({
            "play_id": str(play.get("id") or ""),
            "wallclock_ms": _iso_ms(play.get("wallclock")),
            "period": (play.get("period") or {}).get("displayValue"),
            "clock": (play.get("clock") or {}).get("displayValue"),
            "scorer_id": str(scorer.get("id")) if scorer.get("id") else None,
            "scorer_name": scorer.get("displayName"),
            "team_abbrev": team.get("abbrev"),
            "away_score": play.get("awayScore"),
            "home_score": play.get("homeScore"),
            "text": play.get("text"),
        })
    out.sort(key=lambda g: (g["wallclock_ms"] is None, g["wallclock_ms"] or 0))
    return out


def _stat(labels: List[str], stats: List[str], label: str) -> float:
    try:
        return float(stats[labels.index(label)])
    except (ValueError, IndexError, TypeError):
        return 0.0


def roster(summary: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Dressed players by team abbreviation from the summary box score, with game stats."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    for team_block in (summary.get("boxscore") or {}).get("players") or []:
        abbrev = (team_block.get("team") or {}).get("abbreviation")
        if not abbrev:
            continue
        seen = set()
        for group in team_block.get("statistics") or []:
            labels = group.get("labels") or []
            name = group.get("name")
            for row in group.get("athletes") or []:
                athlete = row.get("athlete") or {}
                aid = str(athlete.get("id") or "")
                if not aid or aid in seen:
                    continue
                seen.add(aid)
                stats = row.get("stats") or []
                goalie = name == "goalies"
                out.setdefault(abbrev, []).append({
                    "athlete_id": aid,
                    "name": athlete.get("displayName"),
                    "short": athlete.get("shortName"),
                    "jersey": athlete.get("jersey"),
                    "position": (athlete.get("position") or {}).get("abbreviation"),
                    "goalie": goalie,
                    "goals": 0 if goalie else _stat(labels, stats, "G"),
                    "assists": 0 if goalie else _stat(labels, stats, "A"),
                    "shots": 0 if goalie else _stat(labels, stats, "S"),
                    "season_goals": 0 if goalie else _stat(labels, stats, "YTDG"),
                    "saves": _stat(labels, stats, "SV") if goalie else 0,
                    "shots_against": _stat(labels, stats, "SA") if goalie else 0,
                    "played": bool(stats),
                })
    return out


def skaters(summary: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Players a next goal can be picked for: every dressed skater (goalies excluded)."""
    return {team: [p for p in players if not p["goalie"]] for team, players in roster(summary).items()}


# --------------------------------------------------------------------------- grading

def grade_next_goal(locked_at_ms: int, athlete_id: str, game_goals: List[Dict[str, Any]],
                    final: bool, as_of_ms: int) -> Tuple[Optional[str], Optional[Dict[str, Any]], Optional[str]]:
    """(result, goal, reason) for one next-goal pick.

    result is 'win', 'loss', 'void' or None (not gradable yet)."""
    for goal in game_goals:
        if goal["wallclock_ms"] is None:
            # Without a time we cannot tell whether this goal came before or after the lock.
            return (("void", goal, "goal_without_wallclock") if final else (None, None, "goal_without_wallclock"))
        if goal["wallclock_ms"] <= locked_at_ms:
            continue
        if not final and as_of_ms - goal["wallclock_ms"] < STAND_MS:
            return None, goal, "goal_under_review_window"
        if not goal["scorer_id"]:
            return (("void", goal, "goal_without_scorer") if final else (None, goal, "goal_without_scorer"))
        return ("win" if goal["scorer_id"] == str(athlete_id) else "loss"), goal, None
    if final:
        return "void", None, "no_goal_after_lock"
    return None, None, "waiting_for_goal"


# --------------------------------------------------------------------------- images

def card_photo(con: sqlite3.Connection, league: str, espn_athlete_id: Optional[str],
               team: Optional[str], opponent: Optional[str], pack: bool = False,
               jersey: Optional[str] = None, name: Optional[str] = None,
               colors: Tuple[Optional[str], Optional[str]] = (None, None)) -> Optional[Dict[str, Any]]:
    """The card's picture from the shared athlete library (editorial_images.py), or None.

    A pack card shows its paid portrait (card_art.py) once LP_CARD_ART=on and one exists; every
    card otherwise shows the best free real photo (athlete_photo_worker.py), never an
    illustration or a generative edit. A miss queues the athlete on the free photo queue and,
    for a pack card, on the card art queue: one cheap insert each. Nothing is downloaded or
    generated here."""
    if os.environ.get("LP_CARD_PHOTOS", "1") == "0" or not espn_athlete_id or not team:
        return None
    try:
        row = con.execute("SELECT id, name FROM players WHERE league=? AND espn_id=? ORDER BY active DESC, id LIMIT 1",
                          (league, str(espn_athlete_id))).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        log.error("card photo: no LP player for %s ESPN athlete %s; photo cannot be found or queued", league, espn_athlete_id)
        return None
    player_id, player = str(row[0]), name or row[1]
    try:
        import editorial_images
        request = {"league": league, "player": player_id, "team": team, "opponent": opponent or "*", "slot": "mobile"}
        if pack:
            import card_art
            if card_art.serving():
                art = editorial_images.lookup(con, request, kinds=editorial_images.CARD_ART)
                if art.get("usable"):
                    return editorial_images.image_for(art, "mobile")
            card_art.try_enqueue(con, {"league": league, "player_id": player_id, "team": team, "player": player,
                                       "jersey": jersey, "color": colors[0], "alt_color": colors[1], "priority": 1,
                                       "reason": "pack card"})
        result = editorial_images.lookup(con, request, kinds=editorial_images.REAL_PHOTOS)
    except Exception:
        audit.note(league=league, player=player_id, team=team, slot="mobile", error="Card photo lookup failed")
        log.warning("card photo lookup failed for %s %s", league, espn_athlete_id, exc_info=True)
        return None
    item = result.get("item") or {}
    if not result.get("usable") or not item.get("attribution"):
        import athlete_photo_worker
        audit.note(league=league, player=player_id, team=team, slot="mobile", pending=True,
                   refused=[{"reason": "missing attribution"}] if item else [])
        athlete_photo_worker.try_enqueue(con, {"league": league, "player_id": player_id, "team": team,
                                               "player": player, "priority": 1, "reason": "collectible card"})
        return None
    return editorial_images.image_for(result, "mobile")


# --------------------------------------------------------------------------- live picks

class PickError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def place_next_goal_pick(con: sqlite3.Connection, league: str, game_id: str, device_id: str,
                         account_id: Optional[str], athlete_id: str, summary: Dict[str, Any],
                         at_ms: Optional[int] = None) -> Dict[str, Any]:
    """Lock one next-goal pick now. Raises PickError for anything the fan should be told."""
    league = str(league or "").lower()
    if league not in LIVE_PICK_LEAGUES:
        raise PickError(400, "next-goal picks are for NHL games")
    if not device_id:
        raise PickError(400, "device id required")
    info = game_info(summary)
    if info["state"] != "in":
        raise PickError(409, "next-goal picks open when the game is live")
    choice = None
    for team, players in skaters(summary).items():
        for player in players:
            if player["athlete_id"] == str(athlete_id):
                choice = dict(player, team_abbrev=team)
    if not choice:
        raise PickError(400, "pick a skater dressed for this game")
    at = now_ms() if at_ms is None else int(at_ms)
    game_goals = goals(summary)
    con.execute("BEGIN IMMEDIATE")
    try:
        open_row = con.execute(
            "SELECT id, athlete_name, locked_at_ms FROM live_picks WHERE device_id=? AND league=? AND game_id=?"
            " AND pick_type='next_goal' AND settled_at IS NULL ORDER BY id DESC LIMIT 1",
            (device_id, league, str(game_id))).fetchone()
        if open_row:
            # A locked pick stays until the next goal grades it; a new one opens after that goal.
            pending_goal = any((g["wallclock_ms"] or 0) > open_row[2] for g in game_goals)
            if not pending_goal:
                raise PickError(409, "your next-goal pick is locked until the next goal")
            raise PickError(409, "the last goal is still being graded; try again in a few minutes")
        cur = con.execute(
            "INSERT INTO live_picks(league, game_id, device_id, account_id, pick_type, athlete_id,"
            " athlete_name, team_abbrev, jersey, locked_at_ms, goals_before)"
            " VALUES(?,?,?,?, 'next_goal', ?,?,?,?,?,?)",
            (league, str(game_id), device_id, account_id, choice["athlete_id"], choice["name"],
             choice["team_abbrev"], choice["jersey"], at,
             sum(1 for g in game_goals if (g["wallclock_ms"] or 0) <= at)))
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {"id": cur.lastrowid, "league": league, "gameId": str(game_id), "athleteId": choice["athlete_id"],
            "athleteName": choice["name"], "team": choice["team_abbrev"], "jersey": choice["jersey"],
            "lockedAt": at}


def settle_game_live_picks(con: sqlite3.Connection, league: str, game_id: str,
                           summary: Dict[str, Any], as_of_ms: Optional[int] = None) -> Dict[str, Any]:
    """Grade the game's next-goal picks against one summary and issue their cards."""
    as_of = now_ms() if as_of_ms is None else int(as_of_ms)
    info = game_info(summary)
    final = info["state"] == "post" and info["completed"]
    game_goals = goals(summary)
    report = {"league": league, "gameId": str(game_id), "final": final, "settled": 0, "voided": 0,
              "pending": 0, "revoked": 0, "cards": 0, "reasons": {}}
    rows = con.execute(
        "SELECT * FROM live_picks WHERE league=? AND game_id=? AND pick_type='next_goal'"
        + ("" if final else " AND settled_at IS NULL"), (league, str(game_id))).fetchall()
    graded: Dict[int, Tuple[str, Optional[Dict[str, Any]], Optional[str]]] = {}
    for row in rows:
        result, goal, reason = grade_next_goal(row["locked_at_ms"], row["athlete_id"], game_goals, final, as_of)
        if reason:
            report["reasons"][reason] = report["reasons"].get(reason, 0) + 1
        if result is None:
            report["pending"] += 1
            continue
        graded[row["id"]] = (result, goal, reason)
    # The crowd for a goal: every pick graded against that same goal.
    crowd: Dict[str, Dict[str, int]] = {}
    for pick_id, (result, goal, _reason) in graded.items():
        if goal and result in ("win", "loss"):
            row = next(r for r in rows if r["id"] == pick_id)
            bucket = crowd.setdefault(goal["play_id"], {})
            bucket[row["athlete_id"]] = bucket.get(row["athlete_id"], 0) + 1
    t = now_ms()
    for row in rows:
        if row["id"] not in graded:
            continue
        result, goal, reason = graded[row["id"]]
        if row["settled_at"] is not None:
            # Final re-check of an earlier live grade. Only a change is written.
            if row["result"] == result and (goal or {}).get("play_id") == row["goal_play_id"]:
                continue
            report["revoked"] += 1
            reason = "final_summary_changed_goal"
            con.execute("UPDATE collectible_cards SET status='void', void_reason=? WHERE source=?",
                        (reason, "live_pick:%d" % row["id"]))
        bucket = crowd.get((goal or {}).get("play_id"), {})
        total = sum(bucket.values()) if bucket else None
        count = bucket.get(row["athlete_id"]) if bucket else None
        con.execute(
            "UPDATE live_picks SET settled_at=?, result=?, goal_play_id=?, goal_wallclock_ms=?,"
            " goal_scorer_name=?, crowd_count=?, crowd_total=?, void_reason=? WHERE id=?",
            (t, result, (goal or {}).get("play_id"), (goal or {}).get("wallclock_ms"),
             (goal or {}).get("scorer_name"), count, total, reason if result == "void" else None, row["id"]))
        report["settled"] += 1
        if result == "void":
            report["voided"] += 1
        if result == "win" and goal:
            report["cards"] += _issue_next_goal_card(con, dict(row), goal, info, count, total, t)
    con.commit()
    return report


def _issue_next_goal_card(con, pick, goal, info, count, total, t) -> int:
    team = info["away"] if info["away"].get("abbrev") == pick["team_abbrev"] else info["home"]
    cur = con.execute(
        "INSERT OR IGNORE INTO collectible_cards(code, source, device_id, account_id, kind, league,"
        " game_id, subject, athlete_id, athlete_name, team_abbrev, team_name, team_color,"
        " team_alt_color, jersey, ribbon, away_abbrev, home_abbrev, game_date, locked_at_ms,"
        " event_at_ms, event_label, goal_play_id, crowd_count, crowd_total, created_at)"
        " VALUES(?,?,?,?, 'called_it', ?,?, 'athlete', ?,?,?,?,?,?,?, 'Next goal scorer', ?,?,?,?,?,"
        " 'Goal scored', ?,?,?,?)",
        (_code(), "live_pick:%d" % pick["id"], pick["device_id"], pick["account_id"], pick["league"],
         pick["game_id"], pick["athlete_id"], pick["athlete_name"], pick["team_abbrev"], team.get("name"),
         team.get("color"), team.get("alt_color"), pick["jersey"], info["away"].get("abbrev"),
         info["home"].get("abbrev"), info["game_date"], pick["locked_at_ms"], goal["wallclock_ms"],
         goal["play_id"], count, total, t))
    if cur.rowcount == 0:
        # Re-issue after a void (a goal re-graded at the final): reactivate the same card.
        con.execute("UPDATE collectible_cards SET status='active', void_reason=NULL, event_at_ms=?,"
                    " goal_play_id=?, crowd_count=?, crowd_total=? WHERE source=?",
                    (goal["wallclock_ms"], goal["play_id"], count, total, "live_pick:%d" % pick["id"]))
        return 0
    return 1


# --------------------------------------------------------------------------- winner picks

def issue_winner_cards(con: sqlite3.Connection, summaries: Optional[Dict[Tuple[str, str], Dict[str, Any]]] = None) -> int:
    """A called-it card for every correct game-winner pick that has none yet."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='predictions'").fetchone():
        return 0
    cols = {r[1] for r in con.execute("PRAGMA table_info(predictions)")}
    account = "account_id" if "account_id" in cols else "NULL AS account_id"
    rows = con.execute(
        "SELECT id, league, game_id, device_id, " + account + ", side, team_a, team_b, created_at_ms,"
        " lock_at, settled_at, crowd_share_at_lock, event_date FROM predictions"
        " WHERE device_id IS NOT NULL AND result='win' AND settled_at IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM collectible_cards c WHERE c.source='prediction:' || predictions.id)"
    ).fetchall()
    issued = 0
    t = now_ms()
    for row in rows:
        counts = {r[0]: r[1] for r in con.execute(
            "SELECT side, COUNT(*) FROM predictions WHERE league=? AND match_key=(SELECT match_key FROM"
            " predictions WHERE id=?) AND device_id IS NOT NULL GROUP BY side", (row["league"], row["id"]))}
        total = sum(counts.values()) or None
        summary = (summaries or {}).get((row["league"], str(row["game_id"]))) or _stored_summary(con, row["league"], row["game_id"])
        info = game_info(summary) if summary else {"away": {}, "home": {}, "game_date": row["event_date"]}
        team = info["away"] if row["side"] == "A" else info["home"]
        team_name = team.get("name") or (row["team_a"] if row["side"] == "A" else row["team_b"])
        final_line = _final_line(info)
        con.execute(
            "INSERT OR IGNORE INTO collectible_cards(code, source, device_id, account_id, kind, league,"
            " game_id, subject, team_abbrev, team_name, team_color, team_alt_color, ribbon,"
            " away_abbrev, home_abbrev, game_date, locked_at_ms, event_at_ms, event_label, stat_line,"
            " crowd_count, crowd_total, created_at)"
            " VALUES(?,?,?,?, 'called_it', ?,?, 'team', ?,?,?,?, 'Game winner', ?,?,?,?,?, 'Final', ?,?,?,?)",
            (_code(), "prediction:%d" % row["id"], row["device_id"], row["account_id"], row["league"],
             str(row["game_id"]), team.get("abbrev"), team_name, team.get("color"), team.get("alt_color"),
             info["away"].get("abbrev") or row["team_a"], info["home"].get("abbrev") or row["team_b"],
             info.get("game_date") or row["event_date"], row["created_at_ms"], game_end_ms(summary),
             final_line, counts.get(row["side"]), total, t))
        issued += 1
    con.commit()
    return issued


def game_end_ms(summary: Optional[Dict[str, Any]]) -> Optional[int]:
    """When the game ended: the latest play wallclock in a completed summary, else None."""
    if not summary:
        return None
    info = game_info(summary)
    if not (info["state"] == "post" and info["completed"]):
        return None
    stamps = [_iso_ms(p.get("wallclock")) for p in summary.get("plays") or []]
    stamps = [t for t in stamps if t]
    return max(stamps) if stamps else None


def _final_line(info: Dict[str, Any]) -> Optional[str]:
    away, home = info.get("away") or {}, info.get("home") or {}
    try:
        return "%s %d, %s %d" % (away["abbrev"], int(float(away["score"])), home["abbrev"], int(float(home["score"])))
    except (KeyError, TypeError, ValueError):
        return None


def _stored_summary(con: sqlite3.Connection, league: str, game_id: str) -> Optional[Dict[str, Any]]:
    try:
        from settlement import stored_summary
        return stored_summary.load(con, league, str(game_id))
    except Exception:
        return None


def completed_summary(con: sqlite3.Connection, league: str, game_id: str) -> Optional[Dict[str, Any]]:
    summary = _stored_summary(con, league, game_id)
    if summary:
        info = game_info(summary)
        if info["state"] == "post" and info["completed"]:
            return summary
    return None


# --------------------------------------------------------------------------- packs

def top_performers(summary: Dict[str, Any], count: int = PACK_CARDS) -> List[Dict[str, Any]]:
    """The game's top performers from the completed box score: points first (goals break ties),
    and a goalie only when his saves outweigh the skaters left (more than 30 saves on a winning
    night). Deterministic, so the same game always fills the same pack."""
    info = game_info(summary)
    winner = info["home"]["abbrev"] if info["home"].get("winner") else (
        info["away"]["abbrev"] if info["away"].get("winner") else None)
    pool = []
    for team, players in roster(summary).items():
        for p in players:
            if p["goalie"]:
                if p["saves"] >= 30 and team == winner:
                    pool.append((2.5 + p["saves"] / 100.0, p["saves"], 0, team, p))
                continue
            points = p["goals"] + p["assists"]
            if points <= 0:
                continue
            pool.append((points + 0.5 * p["goals"], p["goals"], p["shots"], team, p))
    pool.sort(key=lambda x: (-x[0], -x[1], -x[2], x[4]["name"] or ""))
    out = []
    for _score, _g, _s, team, p in pool[:count]:
        out.append(dict(p, team_abbrev=team, stat_line=_stat_line(p)))
    return out


def _stat_line(p: Dict[str, Any]) -> str:
    if p["goalie"]:
        return "%d saves on %d shots" % (int(p["saves"]), int(p["shots_against"]))
    parts = []
    if p["goals"]:
        parts.append("%d goal%s" % (p["goals"], "" if p["goals"] == 1 else "s"))
    if p["assists"]:
        parts.append("%d assist%s" % (p["assists"], "" if p["assists"] == 1 else "s"))
    return ", ".join(parts)


def pack_title(league: str, info: Dict[str, Any]) -> str:
    pair = frozenset((info["away"].get("abbrev"), info["home"].get("abbrev")))
    return RIVALRIES.get((league, pair)) or "Game Night"


def night_results(con: sqlite3.Connection, league: str, game_id: str) -> Optional[Dict[str, Dict[str, Any]]]:
    """Every fan's graded picks on one game, by device: {"account", "results"}. None while any
    pick on the game is still ungraded, because the night cannot be judged yet."""
    if con.execute("SELECT 1 FROM live_picks WHERE league=? AND game_id=? AND settled_at IS NULL",
                   (league, str(game_id))).fetchone():
        return None
    owners: Dict[str, Dict[str, Any]] = {}
    for row in con.execute("SELECT device_id, account_id, result FROM live_picks WHERE league=? AND game_id=?",
                           (league, str(game_id))).fetchall():
        o = owners.setdefault(row["device_id"], {"account": row["account_id"], "results": []})
        o["account"] = o["account"] or row["account_id"]
        o["results"].append(row["result"])
    if _has_table(con, "predictions"):
        cols = {r[1] for r in con.execute("PRAGMA table_info(predictions)")}
        account = "account_id" if "account_id" in cols else "NULL AS account_id"
        for row in con.execute("SELECT device_id, " + account + ", result, settled_at FROM predictions"
                               " WHERE league=? AND game_id=? AND device_id IS NOT NULL",
                               (league, str(game_id))).fetchall():
            if row["device_id"] not in owners:
                continue  # A winner pick alone cannot reach three picks.
            if row["settled_at"] is None:
                return None  # Wait for the winner pick to be graded before judging the night.
            owners[row["device_id"]]["results"].append(row["result"])
    return owners


def earns_pack(results: List[Optional[str]]) -> bool:
    graded = [r for r in results if r in ("win", "loss")]
    return len(graded) >= PACK_MIN_PICKS and all(r == "win" for r in graded)


def award_packs(con: sqlite3.Connection, league: str, game_id: str, summary: Dict[str, Any]) -> Tuple[int, bool]:
    """At the final: a pack for every fan whose picks on this game were all correct.

    Returns (packs awarded, waiting). Waiting means a pick on the game is not graded yet, so
    the night cannot be judged and the job must look at this game again."""
    info = game_info(summary)
    if not (info["state"] == "post" and info["completed"]):
        return 0, True
    owners = night_results(con, league, game_id)
    if owners is None:
        return 0, True
    performers = None
    awarded = 0
    t = now_ms()
    for device_id, owner in owners.items():
        graded = [r for r in owner["results"] if r in ("win", "loss")]
        if not earns_pack(owner["results"]):
            continue
        if con.execute("SELECT 1 FROM collectible_packs WHERE device_id=? AND league=? AND game_id=?",
                       (device_id, league, str(game_id))).fetchone():
            continue
        if performers is None:
            performers = top_performers(summary)
        if len(performers) < PACK_CARDS:
            # Loud, and retried: a final box score with fewer than three point-getters cannot
            # fill a pack honestly, and we never pad it with players who did nothing.
            log.error("pack for %s %s waits: only %d performers in the box score", league, game_id, len(performers))
            return awarded, True
        cur = con.execute(
            "INSERT INTO collectible_packs(code, device_id, account_id, league, game_id, title, away_abbrev,"
            " home_abbrev, away_color, home_color, game_date, picks_correct, picks_total, card_count, created_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (_code(), device_id, owner["account"], league, str(game_id), pack_title(league, info),
             info["away"].get("abbrev"), info["home"].get("abbrev"), info["away"].get("color"),
             info["home"].get("color"), info["game_date"], len(graded), len(graded), PACK_CARDS, t))
        pack_id = cur.lastrowid
        for slot, p in enumerate(performers):
            team = info["away"] if info["away"].get("abbrev") == p["team_abbrev"] else info["home"]
            con.execute(
                "INSERT OR IGNORE INTO collectible_cards(code, source, device_id, account_id, kind, league,"
                " game_id, subject, athlete_id, athlete_name, team_abbrev, team_name, team_color,"
                " team_alt_color, jersey, ribbon, away_abbrev, home_abbrev, game_date, event_label,"
                " stat_line, pack_id, created_at)"
                " VALUES(?,?,?,?, 'game_night', ?,?, 'athlete', ?,?,?,?,?,?,?, 'Game night', ?,?,?, 'Final', ?,?,?)",
                (_code(), "pack:%d:%d" % (pack_id, slot), device_id, owner["account"], league, str(game_id),
                 p["athlete_id"], p["name"], p["team_abbrev"], team.get("name"), team.get("color"),
                 team.get("alt_color"), p["jersey"], info["away"].get("abbrev"), info["home"].get("abbrev"),
                 info["game_date"], p["stat_line"], pack_id, t))
        awarded += 1
    con.commit()
    return awarded, False


def welcome_games(con: sqlite3.Connection, now: Optional[int] = None) -> List[Dict[str, Any]]:
    """NHL games finished in the last WELCOME_DAYS, newest first, from the stored scoreboard.
    Listing them makes no publisher request."""
    if not _has_table(con, "scoreboard_snapshots"):
        return []
    t = now_ms() if now is None else now
    since = dt.datetime.fromtimestamp((t - WELCOME_DAYS * 86400000) / 1000, tz=dt.timezone.utc).isoformat(timespec="seconds")
    rows = con.execute(
        "SELECT game_id, game_date, start_time, payload FROM scoreboard_snapshots WHERE league='nhl' AND state='post'"
        " AND start_time >= ? ORDER BY start_time DESC, fetched_at DESC", (since,)).fetchall()
    games, seen = [], set()
    for row in rows:
        gid = str(row["game_id"])
        if gid in seen:
            continue
        seen.add(gid)
        try:
            game = json.loads(row["payload"] or "{}")
        except (TypeError, ValueError):
            continue
        away, home = game.get("away") or {}, game.get("home") or {}
        if not away.get("abbrev") or not home.get("abbrev"):
            continue

        def score(side):
            try:
                return int(float(side.get("score")))
            except (TypeError, ValueError):
                return None
        games.append({"gameId": gid, "gameDate": row["game_date"], "start": row["start_time"],
                      "away": away["abbrev"], "home": home["abbrev"], "awayName": away.get("name"),
                      "homeName": home.get("name"), "awayScore": score(away), "homeScore": score(home),
                      "detail": game.get("status_detail") or game.get("status")})
        if len(games) >= WELCOME_GAMES:
            break
    return games


def welcome_pack(con: sqlite3.Connection, device_id: str, account_id: Optional[str]) -> Optional[Dict[str, Any]]:
    where, params = _owner_clause(device_id, account_id, "w")
    row = con.execute("SELECT p.*, 1 AS is_welcome FROM collectible_welcome w JOIN collectible_packs p ON p.id=w.pack_id"
                      " WHERE " + where + " LIMIT 1", params).fetchone()
    return pack_view(dict(row)) if row else None


def claim_welcome_pack(con: sqlite3.Connection, league: str, game_id: str, device_id: str,
                       account_id: Optional[str], summary: Dict[str, Any]) -> Dict[str, Any]:
    """The one free welcome pack for this device and account, from a game the fan chose.

    Its cards are that game's real top performers, sealed until opened, and every one is labeled
    as from a welcome pack: it is a gift for using the app, never counted as earned. The unique
    indexes make a second claim fail even if two requests race."""
    if league != "nhl":
        raise PickError(400, "welcome packs come from NHL games")
    if not device_id:
        raise PickError(400, "device id required")
    if welcome_pack(con, device_id, account_id):
        raise PickError(409, "you already have your welcome pack")
    if str(game_id) not in {g["gameId"] for g in welcome_games(con)}:
        raise PickError(400, "pick an NHL game from the last week")
    info = game_info(summary)
    if not (info["state"] == "post" and info["completed"]):
        raise PickError(409, "that game is not final yet")
    performers = top_performers(summary)
    if len(performers) < PACK_CARDS:
        raise PickError(409, "that game had fewer than three players with points; pick another")
    if con.execute("SELECT 1 FROM collectible_packs WHERE device_id=? AND league=? AND game_id=?",
                   (device_id, league, str(game_id))).fetchone():
        raise PickError(409, "you already have a pack from that game; pick another")
    t = now_ms()
    cur = con.execute(
        "INSERT INTO collectible_packs(code, device_id, account_id, league, game_id, title, away_abbrev,"
        " home_abbrev, away_color, home_color, game_date, picks_correct, picks_total, card_count, created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,0,0,?,?)",
        (_code(), device_id, account_id, league, str(game_id), pack_title(league, info),
         info["away"].get("abbrev"), info["home"].get("abbrev"), info["away"].get("color"),
         info["home"].get("color"), info["game_date"], PACK_CARDS, t))
    pack_id = cur.lastrowid
    try:
        con.execute("INSERT INTO collectible_welcome(device_id, pack_id, account_id, created_at) VALUES(?,?,?,?)",
                    (device_id, pack_id, account_id, t))
    except sqlite3.IntegrityError:
        con.rollback()  # a second claim that raced the first: the pack row goes too
        raise PickError(409, "you already have your welcome pack")
    for slot, p in enumerate(performers):
        team = info["away"] if info["away"].get("abbrev") == p["team_abbrev"] else info["home"]
        con.execute(
            "INSERT INTO collectible_cards(code, source, device_id, account_id, kind, league, game_id, subject,"
            " athlete_id, athlete_name, team_abbrev, team_name, team_color, team_alt_color, jersey, ribbon,"
            " away_abbrev, home_abbrev, game_date, event_label, stat_line, pack_id, created_at)"
            " VALUES(?,?,?,?, 'welcome', ?,?, 'athlete', ?,?,?,?,?,?,?, 'Welcome pack', ?,?,?, 'Final', ?,?,?)",
            (_code(), "welcome:%d:%d" % (pack_id, slot), device_id, account_id, league, str(game_id),
             p["athlete_id"], p["name"], p["team_abbrev"], team.get("name"), team.get("color"),
             team.get("alt_color"), p["jersey"], info["away"].get("abbrev"), info["home"].get("abbrev"),
             info["game_date"], p["stat_line"], pack_id, t))
    con.commit()
    row = con.execute(_PACKS + " WHERE p.id=?", (pack_id,)).fetchone()
    return pack_view(dict(row))


# --------------------------------------------------------------------------- reading for the app

def _owner_clause(device_id: Optional[str], account_id: Optional[str], table: str = "") -> Tuple[str, List[Any]]:
    prefix = table + "." if table else ""
    if account_id:
        return "(%sdevice_id=? OR %saccount_id=?)" % (prefix, prefix), [device_id, account_id]
    return "%sdevice_id=?" % prefix, [device_id]


def display_name(account_id: Optional[str]) -> Optional[str]:
    if not account_id:
        return None
    try:
        import competition_store as store
        with store.transaction() as c:
            row = c.execute("SELECT display_name FROM users WHERE id=?", (account_id,)).fetchone()
        return row[0] if row else None
    except Exception:
        return None


def rarity(count: Optional[int], total: Optional[int]) -> Optional[Dict[str, Any]]:
    if not count or not total:
        return None
    pct = round(100.0 * count / total, 1) if total >= RARITY_MIN_FANS else None
    if count == 1 and total == 1:
        text = "The only fan who called it"
    else:
        text = "%s of %s fans called it" % (format(count, ","), format(total, ","))
    return {"count": count, "total": total, "percent": pct, "text": text}


@audit.capture("collectibles")
def card_view(con: sqlite3.Connection, row: Dict[str, Any], clips: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    opponent = row["home_abbrev"] if row["team_abbrev"] == row["away_abbrev"] else row["away_abbrev"]
    photo = card_photo(con, row["league"], row["athlete_id"], row["team_abbrev"], opponent,
                       pack=row.get("pack_id") is not None, jersey=row.get("jersey"), name=row.get("athlete_name"),
                       colors=(row.get("team_color"), row.get("team_alt_color"))) \
        if row["subject"] == "athlete" else None
    clip = (clips or {}).get(row.get("goal_play_id")) if row.get("goal_play_id") else None
    return {
        "code": row["code"], "kind": row["kind"], "league": row["league"], "gameId": row["game_id"],
        "subject": row["subject"], "athleteId": row["athlete_id"], "name": row["athlete_name"] or row["team_name"],
        "team": row["team_abbrev"], "teamName": row["team_name"], "color": row["team_color"],
        "altColor": row["team_alt_color"], "jersey": row["jersey"], "ribbon": row["ribbon"],
        "away": row["away_abbrev"], "home": row["home_abbrev"], "gameDate": row["game_date"],
        "lockedAt": row["locked_at_ms"], "eventAt": row["event_at_ms"], "eventLabel": row["event_label"],
        "statLine": row["stat_line"], "rarity": rarity(row["crowd_count"], row["crowd_total"]),
        "signature": display_name(row["account_id"]) or "LP fan", "packId": row["pack_id"],
        "status": row["status"], "voidReason": row["void_reason"], "createdAt": row["created_at"],
        "photo": photo, "clip": clip,
    }


def pack_view(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "code": row["code"], "league": row["league"], "gameId": row["game_id"], "title": row["title"],
        "away": row["away_abbrev"], "home": row["home_abbrev"], "awayColor": row["away_color"],
        "homeColor": row["home_color"], "gameDate": row["game_date"], "picksCorrect": row["picks_correct"],
        "picksTotal": row["picks_total"], "cardCount": row["card_count"], "openedAt": row["opened_at"],
        "kind": "welcome" if row.get("is_welcome") else "earned",
        "status": "void" if row.get("cards_held") and not row.get("cards_active") else "active",
        "createdAt": row["created_at"],
    }


def goal_clips(con: sqlite3.Connection, league: str, game_id: str) -> Dict[str, Any]:
    """Official goal clips keyed by ESPN play id (nhl_highlights), for the Watch goal button.
    Only clips nhl_highlights matched to exactly one goal carry a play id; expired ones drop."""
    if league != "nhl":
        return {}
    try:
        import nhl_highlights
        clips = nhl_highlights.read(con, str(game_id), True)
    except Exception:
        return {}
    return {str(clip["playId"]): {k: clip.get(k) for k in ("id", "title", "url", "duration", "source")}
            for clip in clips if clip.get("playId")}


def my_collection(con: sqlite3.Connection, device_id: str, account_id: Optional[str],
                  league: Optional[str] = None, game_id: Optional[str] = None) -> Dict[str, Any]:
    where, params = _owner_clause(device_id, account_id, "c")
    if league:
        where += " AND c.league=?"
        params.append(league)
    if game_id:
        where += " AND c.game_id=?"
        params.append(str(game_id))
    cards = con.execute(
        "SELECT c.* FROM collectible_cards c LEFT JOIN collectible_packs p ON p.id=c.pack_id"
        " WHERE " + where + " AND (c.pack_id IS NULL OR p.opened_at IS NOT NULL)"
        " ORDER BY c.created_at DESC, c.id DESC", params).fetchall()
    pwhere, pparams = _owner_clause(device_id, account_id, "p")
    if league:
        pwhere += " AND p.league=?"
        pparams.append(league)
    if game_id:
        pwhere += " AND p.game_id=?"
        pparams.append(str(game_id))
    packs = con.execute("SELECT * FROM (" + _PACKS + " WHERE " + pwhere + ") WHERE 1" + _LIVE_PACK
                        + " ORDER BY created_at DESC, id DESC", pparams).fetchall()
    clips: Dict[Tuple[str, str], Dict[str, Any]] = {}
    out_cards = []
    for row in cards:
        key = (row["league"], row["game_id"])
        if key not in clips:
            clips[key] = goal_clips(con, *key)
        out_cards.append(card_view(con, dict(row), clips[key]))
    return {"cards": out_cards, "packs": [pack_view(dict(r)) for r in packs]}


_PACKS = ("SELECT p.*, (w.pack_id IS NOT NULL) AS is_welcome,"
          " (SELECT COUNT(*) FROM collectible_cards c WHERE c.pack_id=p.id) AS cards_held,"
          " (SELECT COUNT(*) FROM collectible_cards c WHERE c.pack_id=p.id AND c.status='active') AS cards_active"
          " FROM collectible_packs p LEFT JOIN collectible_welcome w ON w.pack_id=p.id")
# A pack revoked by a corrected result (see corrections) has cards and none active.
_LIVE_PACK = " AND NOT (cards_held > 0 AND cards_active = 0)"


def open_pack(con: sqlite3.Connection, code: str, device_id: str, account_id: Optional[str]) -> Optional[Dict[str, Any]]:
    where, params = _owner_clause(device_id, account_id, "p")
    row = con.execute(_PACKS + " WHERE p.code=? AND " + where, [code] + params).fetchone()
    if not row or (row["cards_held"] and not row["cards_active"]):
        return None  # Not this fan's, or revoked by a corrected result.
    if row["opened_at"] is None:
        con.execute("UPDATE collectible_packs SET opened_at=? WHERE id=?", (now_ms(), row["id"]))
        con.commit()
        row = con.execute(_PACKS + " WHERE p.id=?", (row["id"],)).fetchone()
    cards = con.execute("SELECT * FROM collectible_cards WHERE pack_id=? ORDER BY source", (row["id"],)).fetchall()
    return {"pack": pack_view(dict(row)), "cards": [card_view(con, dict(c)) for c in cards]}


def public_card(con: sqlite3.Connection, code: str) -> Optional[Dict[str, Any]]:
    """A card anyone with its link can open. Sealed pack cards stay hidden."""
    row = con.execute(
        "SELECT c.* FROM collectible_cards c LEFT JOIN collectible_packs p ON p.id=c.pack_id"
        " WHERE c.code=? AND (c.pack_id IS NULL OR p.opened_at IS NOT NULL)", (code,)).fetchone()
    if not row:
        return None
    return card_view(con, dict(row), goal_clips(con, row["league"], row["game_id"]))


def next_goal_crowd(con: sqlite3.Connection, league: str, game_id: str) -> Dict[str, Any]:
    """Anonymous next-goal pick counts for one game, for the game page's Community tab.

    Graded goals use the same numbers a called-it card stores: every pick graded against that goal
    is the total, and those that named its scorer are the count. Open picks are those still
    waiting for the next goal. No device, account or name of a fan is returned."""
    rows = con.execute(
        "SELECT athlete_id, athlete_name, result, goal_play_id, goal_wallclock_ms, goal_scorer_name, settled_at"
        " FROM live_picks WHERE league=? AND game_id=? AND pick_type='next_goal'", (league, str(game_id))).fetchall()
    goals: Dict[str, Dict[str, Any]] = {}
    waiting: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if r[6] is None:
            w = waiting.setdefault(r[0], {"athleteId": r[0], "name": r[1], "count": 0})
            w["count"] += 1
        elif r[2] in ("win", "loss") and r[3]:
            g = goals.setdefault(r[3], {"playId": r[3], "at": r[4], "scorer": r[5], "picked": 0, "total": 0})
            g["total"] += 1
            if r[2] == "win":
                g["picked"] += 1
    return {"league": league, "gameId": str(game_id),
            "goals": sorted(goals.values(), key=lambda g: g["at"] or 0),
            "open": sorted(waiting.values(), key=lambda w: (-w["count"], w["name"] or "")),
            "openTotal": sum(w["count"] for w in waiting.values())}


def my_live_picks(con: sqlite3.Connection, device_id: str, account_id: Optional[str], league: str, game_id: str) -> List[Dict[str, Any]]:
    where, params = _owner_clause(device_id, account_id)
    rows = con.execute("SELECT * FROM live_picks WHERE " + where + " AND league=? AND game_id=? ORDER BY locked_at_ms",
                       params + [league, str(game_id)]).fetchall()
    return [{
        "id": r["id"], "athleteId": r["athlete_id"], "athleteName": r["athlete_name"], "team": r["team_abbrev"],
        "jersey": r["jersey"], "lockedAt": r["locked_at_ms"], "result": r["result"], "settledAt": r["settled_at"],
        "goalPlayId": r["goal_play_id"], "goalAt": r["goal_wallclock_ms"], "goalScorer": r["goal_scorer_name"],
        "voidReason": r["void_reason"], "rarity": rarity(r["crowd_count"], r["crowd_total"]),
    } for r in rows]


def claim(con: sqlite3.Connection, device_id: str, account_id: str) -> int:
    """Attach a device's rows to the account. An account keeps one welcome pack: if it already
    has one, a second device's welcome pack (and its cards) stays with that device."""
    n = 0
    has_welcome = bool(con.execute("SELECT 1 FROM collectible_welcome WHERE account_id=?", (account_id,)).fetchone())
    held = ("SELECT pack_id FROM collectible_welcome WHERE device_id=? AND account_id IS NULL") if has_welcome else None
    n += con.execute("UPDATE live_picks SET account_id=? WHERE device_id=? AND account_id IS NULL",
                     (account_id, device_id)).rowcount
    if held:
        n += con.execute("UPDATE collectible_cards SET account_id=? WHERE device_id=? AND account_id IS NULL"
                         " AND (pack_id IS NULL OR pack_id NOT IN (" + held + "))", (account_id, device_id, device_id)).rowcount
        n += con.execute("UPDATE collectible_packs SET account_id=? WHERE device_id=? AND account_id IS NULL"
                         " AND id NOT IN (" + held + ")", (account_id, device_id, device_id)).rowcount
    else:
        n += con.execute("UPDATE collectible_cards SET account_id=? WHERE device_id=? AND account_id IS NULL",
                         (account_id, device_id)).rowcount
        n += con.execute("UPDATE collectible_packs SET account_id=? WHERE device_id=? AND account_id IS NULL",
                         (account_id, device_id)).rowcount
        n += con.execute("UPDATE collectible_welcome SET account_id=? WHERE device_id=? AND account_id IS NULL",
                         (account_id, device_id)).rowcount
    con.commit()
    return n


# --------------------------------------------------------------------------- corrections
#
# A publisher can correct a final after it was graded (Discussion 82: a pick shown as a win that
# became a loss). routers/games/predictions.py re-grades winner picks settled in the last
# RECHECK_MS against the newest stored final; this section makes the rewards follow.
#
# * A winner card whose pick is no longer a win is voided with CORRECTED; it comes back, the same
#   card with the same code, if a later correction makes the pick a win again.
# * A game pack whose night no longer earns one has every card voided with PACK_REVOKED, and the
#   pack is hidden from the collection; it comes back the same way. collectible_packs itself is
#   never altered: a pack is revoked when it has cards and none is active.
# * A fan whose corrected night now earns a pack gets one from the stored completed summary.
# Welcome packs are gifts, never judged.

CORRECTED = "result_corrected"
PACK_REVOKED = "pack_revoked"
RECHECK_MS = 48 * 3600 * 1000


def reconcile_winner_cards(con: sqlite3.Connection) -> Dict[str, int]:
    out = {"revoked": 0, "reinstated": 0}
    if not _has_table(con, "predictions"):
        return out
    out["revoked"] = con.execute(
        "UPDATE collectible_cards SET status='void', void_reason=? WHERE status='active'"
        " AND source LIKE 'prediction:%' AND EXISTS (SELECT 1 FROM predictions p WHERE"
        " 'prediction:' || p.id = collectible_cards.source AND (p.result IS NULL OR p.result != 'win'))",
        (CORRECTED,)).rowcount
    out["reinstated"] = con.execute(
        "UPDATE collectible_cards SET status='active', void_reason=NULL WHERE status='void' AND void_reason=?"
        " AND source LIKE 'prediction:%' AND EXISTS (SELECT 1 FROM predictions p WHERE"
        " 'prediction:' || p.id = collectible_cards.source AND p.result='win' AND p.settled_at IS NOT NULL)",
        (CORRECTED,)).rowcount
    con.commit()
    return out


def rejudge_packs(con: sqlite3.Connection, league: str, game_id: str) -> Dict[str, int]:
    """Make one game's earned packs match its graded picks as they stand now."""
    out = {"revoked": 0, "reinstated": 0, "awarded": 0, "waiting": 0}
    owners = night_results(con, league, game_id)
    if owners is None:
        out["waiting"] = 1
        return out
    packs = con.execute(
        "SELECT p.id, p.device_id, (SELECT COUNT(*) FROM collectible_cards c WHERE c.pack_id=p.id AND c.status='active') AS active,"
        " (SELECT COUNT(*) FROM collectible_cards c WHERE c.pack_id=p.id) AS cards"
        " FROM collectible_packs p LEFT JOIN collectible_welcome w ON w.pack_id=p.id"
        " WHERE p.league=? AND p.game_id=? AND w.pack_id IS NULL", (league, str(game_id))).fetchall()
    held = set()
    for pack in packs:
        held.add(pack["device_id"])
        earned = earns_pack((owners.get(pack["device_id"]) or {}).get("results") or [])
        if not earned and pack["active"]:
            con.execute("UPDATE collectible_cards SET status='void', void_reason=? WHERE pack_id=? AND status='active'",
                        (PACK_REVOKED, pack["id"]))
            out["revoked"] += 1
        elif earned and pack["cards"] and not pack["active"]:
            con.execute("UPDATE collectible_cards SET status='active', void_reason=NULL WHERE pack_id=? AND void_reason=?",
                        (pack["id"], PACK_REVOKED))
            out["reinstated"] += 1
    con.commit()
    if any(earns_pack(o["results"]) for d, o in owners.items() if d not in held):
        summary = completed_summary(con, league, game_id)
        if summary is None:
            out["waiting"] = 1  # The stored final is missing; the next pass tries again.
        else:
            out["awarded"], waiting = award_packs(con, league, game_id, summary)
            out["waiting"] = int(waiting)
    return out


def reconcile_corrections(con: sqlite3.Connection, now: Optional[int] = None) -> Dict[str, Any]:
    """Revoke and reinstate rewards for every game with a pick graded in the last RECHECK_MS."""
    con.row_factory = sqlite3.Row
    since = (now_ms() if now is None else int(now)) - RECHECK_MS
    report: Dict[str, Any] = {"cards": reconcile_winner_cards(con),
                              "packs": {"revoked": 0, "reinstated": 0, "awarded": 0, "waiting": 0}}
    games = {(r[0], str(r[1])) for r in con.execute(
        "SELECT DISTINCT league, game_id FROM live_picks WHERE settled_at >= ?", (since,))}
    if _has_table(con, "predictions"):
        games |= {(r[0], str(r[1])) for r in con.execute(
            "SELECT DISTINCT league, game_id FROM predictions WHERE device_id IS NOT NULL AND settled_at >= ?", (since,))}
    games |= {(r[0], str(r[1])) for r in con.execute(
        "SELECT DISTINCT league, game_id FROM collectible_packs WHERE created_at >= ?", (since,))}
    for league, game_id in sorted(games):
        for k, v in rejudge_packs(con, league, game_id).items():
            report["packs"][k] += v
    return report


# --------------------------------------------------------------------------- the scheduled job

def games_to_settle(con: sqlite3.Connection) -> List[Tuple[str, str]]:
    """Games with an open next-goal pick, plus graded games not yet re-checked at their final
    (the final re-check also decides that game's packs)."""
    rows = con.execute(
        "SELECT DISTINCT lp.league, lp.game_id FROM live_picks lp WHERE lp.settled_at IS NULL"
        " OR NOT EXISTS (SELECT 1 FROM collectible_finals f WHERE f.league=lp.league AND f.game_id=lp.game_id)"
    ).fetchall()
    return sorted({(r[0], str(r[1])) for r in rows})


def _has_table(con: sqlite3.Connection, name: str) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def run(con: sqlite3.Connection, fetch_summary, as_of_ms: Optional[int] = None) -> Dict[str, Any]:
    """One settlement pass. ``fetch_summary(league, game_id)`` returns a summary or raises."""
    con.row_factory = sqlite3.Row
    report = {"games": [], "errors": [], "winner_cards": 0, "packs": 0}
    summaries = {}
    for league, game_id in games_to_settle(con):
        try:
            summary = completed_summary(con, league, game_id) or fetch_summary(league, game_id)
        except Exception as exc:  # one game's failure never stops the others
            report["errors"].append({"league": league, "gameId": game_id, "error": "%s: %s" % (type(exc).__name__, exc)})
            continue
        summaries[(league, game_id)] = summary
        game_report = settle_game_live_picks(con, league, game_id, summary, as_of_ms)
        info = game_info(summary)
        if info["state"] == "post" and info["completed"]:
            game_report["packs"], waiting = award_packs(con, league, game_id, summary)
            report["packs"] += game_report["packs"]
            if not waiting and not con.execute("SELECT 1 FROM live_picks WHERE league=? AND game_id=? AND settled_at IS NULL",
                               (league, game_id)).fetchone():
                con.execute("INSERT OR REPLACE INTO collectible_finals VALUES(?,?,?)", (league, game_id, now_ms()))
                con.commit()
        report["games"].append(game_report)
    report["winner_cards"] = issue_winner_cards(con, summaries)
    report["corrections"] = reconcile_corrections(con)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    """``settle`` runs one pass. ``settle --has-open`` only answers whether a pass has work:
    exit 0 when some game has a pick to grade or a final to re-check, 3 when none (the timer's
    ExecCondition, so an idle minute makes no publisher request)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] != ["settle"]:
        print("usage: collectibles.py settle [--has-open]", file=sys.stderr)
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from _core import DB
    with closing(sqlite3.connect(DB, timeout=30)) as con:
        con.row_factory = sqlite3.Row
        if not tables_ready(con):
            print(json.dumps({"error": "collectible tables missing; run migrate_all.py --apply"}))
            return 1
        if "--has-open" in argv:
            return 0 if games_to_settle(con) else 3
        import espn_client
        report = run(con, lambda league, game_id: espn_client.summary(league, game_id, fresh_only=True))
    print(json.dumps(report, sort_keys=True, default=str))
    return 1 if report["errors"] and not report["games"] else 0


if __name__ == "__main__":
    sys.exit(main())
