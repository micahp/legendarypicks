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
    now = _now()
    with closing(_db()) as connection:
        starts_at, ends_at = pick_week(connection, day, now)
        pool = build_pool(connection, starts_at, ends_at, now)
    if not pool["games"]:
        raise HTTPException(status_code=404, detail=f"No NBA games published for {pool['week']['label']}")
    return pool


# --- entries, live scoring and the leaderboard (no sign-in: the app's device id owns an entry) ----

import os  # noqa: E402

from fastapi import Body, Header  # noqa: E402

import nba_weekly_entries as entries  # noqa: E402


def _now() -> datetime:
    """Server clock. LP_NBA_WEEKLY_NOW pins it for a local replay of a past week; never set it in prod."""
    pinned = os.environ.get("LP_NBA_WEEKLY_NOW")
    if pinned:
        return _parse_utc(pinned)
    return datetime.now(timezone.utc)


def _refuse(exc: entries.EntryError):
    raise HTTPException(status_code=exc.status, detail=str(exc))


def _current_contest_id(connection, now: datetime) -> str | None:
    """The contest being played: this calendar week's once it has locked; until then, last week's
    (so Monday still shows Sunday's final standings)."""
    today = now.astimezone(ZoneInfo(ZONE)).date()
    for day in (today, today - timedelta(days=7)):
        row = entries.stored_contest(connection, entries.contest_id_for(weekly_window(day)[0]))
        if row is not None and now >= _parse_utc(row["locks_at"]):
            return row["id"]
    return None


def _pick_contest(connection, contest: str | None, day: date | None, now: datetime) -> str:
    if contest:
        return contest
    if day is not None:
        return entries.contest_id_for(weekly_window(day)[0])
    current = _current_contest_id(connection, now)
    if current:
        return current
    return entries.contest_id_for(pick_week(connection, None, now)[0])


@router.get("/api/nba/weekly-lineups/contests/current")
def nba_weekly_current(x_device_id: str | None = Header(None)):
    """Which week takes new lineups and which week is being played, with the caller's entry in each."""
    now = _now()
    with closing(_db()) as connection:
        entries.ensure_schema(connection)
        starts_at, ends_at = pick_week(connection, None, now)
        open_id = entries.contest_id_for(starts_at)
        live_id = _current_contest_id(connection, now)
        owner = None
        try:
            owner = entries.owner_key(x_device_id) if x_device_id else None
        except entries.EntryError:
            owner = None

        def mine(cid):
            return entries.get_entry(connection, cid, owner, now) if owner and cid else None

        return {"as_of": now.isoformat().replace("+00:00", "Z"),
                "open": {"contest_id": open_id, "starts_at": starts_at.isoformat().replace("+00:00", "Z"),
                         "label": _label(starts_at), "entry": mine(open_id)},
                "live": ({"contest_id": live_id, "label": _label(_parse_utc(
                    entries.stored_contest(connection, live_id)["starts_at"])), "entry": mine(live_id),
                          "final": entries.is_finalized(connection, live_id)}
                         if live_id else None)}


@router.get("/api/nba/weekly-lineups/entry")
def nba_weekly_entry(day: date | None = Query(None), contest: str | None = Query(None),
                     x_device_id: str | None = Header(None)):
    now = _now()
    try:
        owner = entries.owner_key(x_device_id)
        with closing(_db()) as connection:
            cid = contest or entries.contest_id_for(pick_week(connection, day, now)[0])
            entry = entries.get_entry(connection, cid, owner, now)
    except entries.EntryError as exc:
        _refuse(exc)
    if entry is None:
        raise HTTPException(status_code=404, detail="No lineup saved for this week")
    return entry


@router.put("/api/nba/weekly-lineups/entry")
def nba_weekly_save_entry(payload: dict = Body(...), day: date | None = Query(None),
                          x_device_id: str | None = Header(None)):
    """Create or replace this device's lineup for the week. Validated by the core rules; 423 after lock."""
    now = _now()
    try:
        owner = entries.owner_key(x_device_id)
        with closing(_db()) as connection:
            starts_at, ends_at = pick_week(connection, day, now)
            pool = build_pool(connection, starts_at, ends_at, now)
            return entries.save_entry(connection, pool, owner, payload.get("picks"), now=now,
                                      display_name=payload.get("display_name"))
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/weekly-lineups/entry/live")
def nba_weekly_live_entry(day: date | None = Query(None), contest: str | None = Query(None),
                          x_device_id: str | None = Header(None)):
    """This device's lineup scored from stored game stats: totals, per-game lines, coverage and rank."""
    now = _now()
    try:
        owner = entries.owner_key(x_device_id)
        with closing(_db()) as connection:
            return entries.live_entry(connection, _pick_contest(connection, contest, day, now), owner, now)
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/weekly-lineups/leaderboard")
def nba_weekly_leaderboard(day: date | None = Query(None), contest: str | None = Query(None),
                           limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                           x_device_id: str | None = Header(None)):
    now = _now()
    try:
        owner = entries.owner_key(x_device_id) if x_device_id else None
        with closing(_db()) as connection:
            return entries.leaderboard_view(connection, _pick_contest(connection, contest, day, now), now,
                                            owner=owner, limit=limit, offset=offset)
    except entries.EntryError as exc:
        _refuse(exc)


@router.get("/api/nba/weekly-lineups/players/{player_id}")
def nba_weekly_player(player_id: int, day: date | None = Query(None), contest: str | None = Query(None)):
    now = _now()
    try:
        with closing(_db()) as connection:
            return entries.player_breakdown(connection, _pick_contest(connection, contest, day, now),
                                            player_id, now)
    except entries.EntryError as exc:
        _refuse(exc)
