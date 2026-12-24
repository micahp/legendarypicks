"""NBA daily fantasy salaries and positions, from data the backend already stores. No requests.

SALARY. A player's salary for a slate is set once, when the slate is created (before its first tip),
and never changes for that slate. It comes from his DraftKings points per game over his last
RECENT_GAMES games played this season before the slate's day, read from `player_game_logs` (the
nightly ESPN box score logs, `ingest_nba_logs.py`). Games he did not play are left out of the
average, as DraftKings' FPPG does. `nba_dfs.salary_for` turns FPPG into dollars.

POSITION. ESPN's own position per athlete (PG, SG, SF, PF, C) is read off the same box scores the
backend already fetches: `ingest_nba_logs.py` and the live summary reads both record it in
`nba_espn_positions`. `nba_dfs.eligible_positions` combines it with nba.com's published roster
position.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

import nba_dfs

RECENT_GAMES = 10
_SKIP_TYPES = ("PRE", "ALLSTAR")

POSITION_SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_espn_positions(
  player_id INTEGER PRIMARY KEY, position TEXT NOT NULL, espn_athlete_id TEXT,
  seen_on TEXT NOT NULL, source TEXT NOT NULL);
"""


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(POSITION_SCHEMA)


def record_position(connection, player_id: int, position: str | None, espn_athlete_id: str | None,
                    seen_on: str, source: str) -> None:
    """Keep the newest ESPN position seen for a player. Blank positions are ignored."""
    value = str(position or "").strip().upper()
    if not value or value not in set(nba_dfs.LEAVES) | {"G", "F"}:
        return
    ensure_schema(connection)
    connection.execute(
        """INSERT INTO nba_espn_positions(player_id, position, espn_athlete_id, seen_on, source)
           VALUES (?,?,?,?,?)
           ON CONFLICT(player_id) DO UPDATE SET position=excluded.position,
             espn_athlete_id=excluded.espn_athlete_id, seen_on=excluded.seen_on, source=excluded.source
           WHERE excluded.seen_on >= nba_espn_positions.seen_on""",
        (int(player_id), value, espn_athlete_id, seen_on, source))


def espn_positions(connection, player_ids) -> dict[int, str]:
    ensure_schema(connection)
    ids = [int(p) for p in player_ids]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {int(r[0]): r[1] for r in connection.execute(
        f"SELECT player_id, position FROM nba_espn_positions WHERE player_id IN ({marks})", ids)}


def _season_key(day: date) -> int:
    return day.year + 1 if day.month >= 7 else day.year


def recent_fppg(connection, player_ids, before: date, games: int = RECENT_GAMES) -> dict[int, dict]:
    """player_id -> {"fppg": float|None, "games": n, "through": last game date} from stored logs."""
    ids = [int(p) for p in player_ids]
    out = {pid: {"fppg": None, "games": 0, "through": None} for pid in ids}
    has = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='player_game_logs'").fetchone()
    if not has or not ids:
        return out
    marks = ",".join("?" * len(ids))
    rows = connection.execute(
        f"""SELECT player_id, game_date, stats, game_type FROM player_game_logs
             WHERE league='nba' AND season=? AND game_date < ? AND player_id IN ({marks})
             ORDER BY game_date DESC""",
        (_season_key(before), before.isoformat(), *ids)).fetchall()
    seen: dict[int, list[int]] = {pid: [] for pid in ids}
    through: dict[int, str] = {}
    dates: dict[int, set] = {pid: set() for pid in ids}
    for row in rows:
        pid = int(row[0])
        if len(seen[pid]) >= games or str(row[3] or "").upper() in _SKIP_TYPES or row[1] in dates[pid]:
            continue
        try:
            stats = json.loads(row[2])
        except (TypeError, ValueError):
            continue
        if not isinstance(stats, dict) or not (stats.get("MIN") or 0) > 0:
            continue  # did not play: not part of points per game played
        try:
            points = nba_dfs.fantasy_hundredths({k: stats.get(k) for k in nba_dfs.STAT_KEYS})
        except ValueError:
            continue
        seen[pid].append(points)
        dates[pid].add(row[1])
        through.setdefault(pid, row[1])
    for pid, points in seen.items():
        if points:
            out[pid] = {"fppg": round(sum(points) / len(points) / 100, 2), "games": len(points),
                        "through": through[pid]}
    return out
