"""Read-only NBA weekly lineup pool: this week's published slate and eligible players.

Database only. No provider request happens here. The slate comes from `nba_schedule`
(nba.com scoreboard ingest). The pool comes from the league's one published roster
snapshot (`roster_snapshots` status='published', normally nba.com team rosters), whose
positions keep nba.com's combo values GF and FC. Slot eligibility comes from
`nba_weekly_lineups.position_eligibility`, so the server is the one place that maps a
roster position to G/F/C slots.

Nothing is guessed. A roster player whose position is not a published value is left
out and counted in `excluded`. A team with no game this week has no eligible players.
The roster's capture time is returned so the screen can say how old it is.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query

from _core import _db
from nba_weekly_lineups import (GROUPED_STARTERS, SCORING_VERSION, WEIGHTS, Candidate,
                                SlateGame, instant, position_eligibility, weekly_window)

router = APIRouter()
CONTRACT = "nba-weekly-pool-v1"
ZONE = "America/New_York"

# nba.com scoreboard gameStatus: 1 scheduled, 2 live, 3 final.
_STATUS = {1: "scheduled", 2: "live", 3: "final"}


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return instant(parsed)


def _game_state(status, status_text: str | None) -> str:
    text = (status_text or "").strip().lower()
    if "ppd" in text or "postpon" in text:
        return "postponed"
    if "susp" in text:
        return "suspended"
    if "cancel" in text:
        return "void"
    try:
        return _STATUS.get(int(status), "unknown")
    except (TypeError, ValueError):
        return "unknown"


def _games(connection, starts_at: datetime, ends_at: datetime) -> list[dict]:
    rows = connection.execute(
        """SELECT game_id, start_utc, away_team, home_team, status, status_text,
                  away_score, home_score
             FROM nba_schedule
            WHERE start_utc >= ? AND start_utc < ?
            ORDER BY start_utc, game_id""",
        (starts_at.strftime("%Y-%m-%dT%H:%M:%SZ"), ends_at.strftime("%Y-%m-%dT%H:%M:%SZ")),
    ).fetchall()
    games = []
    local = ZoneInfo(ZONE)
    for row in rows:
        start = _parse_utc(row["start_utc"])
        SlateGame(str(row["game_id"]), start)  # fails closed on a bad id or time
        games.append({
            "id": str(row["game_id"]),
            "start_at": start.isoformat().replace("+00:00", "Z"),
            "day": start.astimezone(local).strftime("%a"),
            "away_team": row["away_team"],
            "home_team": row["home_team"],
            "state": _game_state(row["status"], row["status_text"]),
            "status_text": row["status_text"],
            "away_score": row["away_score"],
            "home_score": row["home_score"],
        })
    return games


def _roster(connection):
    snapshot = connection.execute(
        """SELECT id, source, captured_at, player_count, team_count
             FROM roster_snapshots
            WHERE league='nba' AND status='published'
            ORDER BY id DESC LIMIT 1""").fetchone()
    if snapshot is None:
        raise HTTPException(status_code=503, detail="No published NBA roster snapshot")
    members = connection.execute(
        """SELECT m.player_id, m.team, m.position, m.jersey, m.roster_status,
                  COALESCE(p.name, m.display_name) AS name
             FROM roster_memberships m
             LEFT JOIN players p ON p.id = m.player_id
            WHERE m.snapshot_id = ?
            ORDER BY m.team, name""", (snapshot["id"],)).fetchall()
    return snapshot, members


def _injury_statuses(connection):
    """Each team's player designations from the newest official report that team submitted.

    A player that report does not list has no designation. The status belongs to the game on
    that report row, which is returned with it. No table yet means no injury data, said so.
    """
    has_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_injury_report_teams'").fetchone()
    if not has_table:
        return None, {}
    latest = connection.execute(
        "SELECT MAX(published_at) FROM nba_injury_reports").fetchone()[0]
    team_rows = connection.execute(
        """SELECT t.team, t.report_url, t.game_date, t.matchup, r.published_at
             FROM nba_injury_report_teams t
             JOIN nba_injury_reports r ON r.report_url = t.report_url
            WHERE t.submitted = 1
            ORDER BY r.published_at DESC, t.game_date DESC""").fetchall()
    chosen = {}
    for row in team_rows:
        chosen.setdefault(row["team"], row)
    statuses = {}
    for team, row in chosen.items():
        for e in connection.execute(
                """SELECT player_id, status, reason FROM nba_injury_report_entries
                    WHERE report_url=? AND game_date=? AND team=? AND player_id IS NOT NULL""",
                (row["report_url"], row["game_date"], team)):
            statuses[(team, e["player_id"])] = {
                "status": e["status"], "reason": e["reason"], "game_date": row["game_date"],
                "matchup": row["matchup"], "report_published_at": row["published_at"]}
    report = {"source": "NBA official injury report", "latest_published_at": latest,
              "teams_covered": len(chosen)} if latest else None
    return report, statuses


def build_pool(connection, starts_at: datetime, ends_at: datetime, now: datetime) -> dict:
    connection.row_factory = sqlite3.Row
    games = _games(connection, starts_at, ends_at)
    snapshot, members = _roster(connection)
    injury_report, statuses = _injury_statuses(connection)
    games_by_team: dict[str, list[str]] = {}
    for game in games:
        if game["state"] in {"postponed", "void"}:
            continue
        for team in (game["away_team"], game["home_team"]):
            games_by_team.setdefault(team, []).append(game["id"])

    players, excluded = [], {"no_player_id": 0, "unsupported_position": 0,
                             "not_active": 0, "no_game_this_week": 0}
    for row in members:
        if row["player_id"] is None:
            excluded["no_player_id"] += 1
            continue
        if (row["roster_status"] or "active") != "active":
            excluded["not_active"] += 1
            continue
        try:
            eligible = position_eligibility(row["position"])
        except ValueError:
            excluded["unsupported_position"] += 1
            continue
        game_ids = tuple(games_by_team.get(row["team"], ()))
        if not game_ids:
            excluded["no_game_this_week"] += 1
            continue
        Candidate(int(row["player_id"]), eligible, game_ids)  # same checks as a contest
        players.append({
            "id": int(row["player_id"]),
            "name": row["name"],
            "team": row["team"],
            "position": row["position"],
            "jersey": row["jersey"],
            "eligible_positions": sorted(eligible, key="GFC".index),
            "game_ids": list(game_ids),
            "injury": statuses.get((row["team"], int(row["player_id"]))),
        })
    # Out players go last; the order inside each group is unchanged.
    players.sort(key=lambda p: (p["injury"] or {}).get("status") == "Out")

    playable = [g for g in games if g["state"] not in {"postponed", "void"}]
    locks_at = min((_parse_utc(g["start_at"]) for g in playable), default=None)
    captured = _parse_utc(snapshot["captured_at"])
    return {
        "contract": CONTRACT,
        "week": {
            "starts_at": starts_at.isoformat().replace("+00:00", "Z"),
            "ends_at": ends_at.isoformat().replace("+00:00", "Z"),
            "label": _label(starts_at),
            "locks_at": locks_at.isoformat().replace("+00:00", "Z") if locks_at else None,
            "locked": locks_at is not None and now >= locks_at,
        },
        "slots": [{"id": s.id, "position": s.position} for s in GROUPED_STARTERS],
        "scoring": {"version": SCORING_VERSION,
                    "weights": {k: v / 10 for k, v in WEIGHTS.items()}},
        "games": games,
        "players": players,
        "injury_report": injury_report,
        "roster": {
            "source": snapshot["source"],
            "captured_at": captured.isoformat().replace("+00:00", "Z"),
            "age_days": round((now - captured).total_seconds() / 86400, 1),
            "members": len(members),
            "eligible": len(players),
            "excluded": excluded,
        },
    }


def _label(starts_at: datetime) -> str:
    local = starts_at.astimezone(ZoneInfo(ZONE)).date()
    last = local + timedelta(days=6)
    if local.month == last.month:
        return f"{local:%b} {local.day}-{last.day}"
    return f"{local:%b} {local.day}-{last:%b} {last.day}"


def pick_week(connection, day: date | None, now: datetime) -> tuple[datetime, datetime]:
    """An explicit day picks its week. Otherwise this week until its first game, then next week."""
    if day is not None:
        return weekly_window(day)
    today = now.astimezone(ZoneInfo(ZONE)).date()
    starts_at, ends_at = weekly_window(today)
    connection.row_factory = sqlite3.Row
    games = _games(connection, starts_at, ends_at)
    first = min((_parse_utc(g["start_at"]) for g in games
                 if g["state"] not in {"postponed", "void"}), default=None)
    if first is not None and now >= first:
        return weekly_window(today + timedelta(days=7))
    return starts_at, ends_at


@router.get("/api/nba/weekly-lineups/pool")
def nba_weekly_pool(day: date | None = Query(None, description="Any date in the wanted week (ET)")):
    now = datetime.now(timezone.utc)
    with closing(_db()) as connection:
        starts_at, ends_at = pick_week(connection, day, now)
        pool = build_pool(connection, starts_at, ends_at, now)
    if not pool["games"]:
        raise HTTPException(status_code=404, detail=f"No NBA games published for {pool['week']['label']}")
    return pool
