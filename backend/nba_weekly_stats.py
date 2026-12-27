"""NBA weekly lineups: per-game player stats from the ESPN game summary, persisted once per game.

WHERE THE NUMBERS COME FROM. The ESPN `/summary` payload the backend already fetches for the game
page (`espn_client.summary`, the shared paced and cached fetcher) carries the full box score:
`boxscore.players[].statistics[0]` with `labels` (MIN, REB, AST, STL, BLK, TO, PTS, ...) and one
`athletes[]` row per listed player, each with `didNotPlay` and `stats` in label order. This module
reads that payload. It never fetches per lineup or per user: `refresh_games` asks for each game's
summary at most once per run, and a completed summary already stored in `game_summaries` (by
`ingest_game_summaries.py`) is reused with no request at all.

IDENTITY. ESPN athlete id -> canonical `players.id` through `players.espn_id` (league nba), then
`player_source_ids(source='espn')`. Only if both miss, a unique exact name match among the published
roster members of that same team binds the athlete, and the binding is recorded in
`player_source_ids` so the next run needs no name. Anything else is stored as unresolved and counted:
an unresolved lineup player scores as missing, never as zero.

WHAT IS STORED.
- `nba_weekly_game_observations`: one row per summary read (state, status, counts, payload hash).
- `nba_weekly_player_game_stats`: the latest line per (game, player), keyed by `nba_schedule.game_id`.
- `nba_weekly_stat_corrections`: every change to a line that was already final (correction receipts).
- `nba_weekly_unresolved_athletes`: athletes that could not be bound to a canonical player.

INACTIVE PLAYERS. ESPN's box lists the players who dressed (with DNP rows for those who sat) and
leaves inactive and injured players out entirely. A player absent from a FINAL box is recorded as an
explicit DNP with reason `inactive_not_listed` only when the box is proven complete: both teams' listed
player points add up to the final score. Otherwise the player stays missing and ranks are withheld.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable

from nba_weekly_lineups import GameObservation, PlayerLine, instant
from nba_dfs_salaries import record_position as record_espn_position
from team_codes import UnknownTeamCode, normalize

SOURCE = "espn_summary"
SCORING_LABELS = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "TO": "TO"}
STAT_COLUMNS = {"PTS": "pts", "REB": "reb", "AST": "ast", "STL": "stl", "BLK": "blk", "TO": "tov",
                "3PM": "fg3m"}
# A final game is re-read for publisher corrections at most once per CORRECTION_RECHECK, for
# CORRECTION_WINDOW after its first final read (so at most 6 extra reads a game), then never again.
# Corrections after that need an explicit `recheck_finals` run.
CORRECTION_WINDOW = timedelta(hours=6)
CORRECTION_RECHECK = timedelta(hours=1)

SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_weekly_game_observations(
  game_id TEXT NOT NULL, espn_event_id TEXT NOT NULL, observed_at TEXT NOT NULL,
  state TEXT NOT NULL, status_name TEXT, status_detail TEXT,
  home_team TEXT, away_team TEXT, home_score INTEGER, away_score INTEGER,
  box_complete INTEGER NOT NULL DEFAULT 0, athletes_listed INTEGER NOT NULL DEFAULT 0,
  athletes_resolved INTEGER NOT NULL DEFAULT 0, inactive_recorded INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
  PRIMARY KEY (game_id, observed_at));
CREATE TABLE IF NOT EXISTS nba_weekly_player_game_stats(
  game_id TEXT NOT NULL, player_id INTEGER NOT NULL, espn_athlete_id TEXT,
  team TEXT NOT NULL, player_name TEXT, state TEXT NOT NULL,
  did_not_play INTEGER NOT NULL, dnp_reason TEXT, entered INTEGER NOT NULL DEFAULT 1, minutes TEXT,
  pts INTEGER, reb INTEGER, ast INTEGER, stl INTEGER, blk INTEGER, tov INTEGER, fg3m INTEGER,
  observed_at TEXT NOT NULL, source TEXT NOT NULL,
  PRIMARY KEY (game_id, player_id));
CREATE TABLE IF NOT EXISTS nba_weekly_stat_corrections(
  game_id TEXT NOT NULL, player_id INTEGER NOT NULL, observed_at TEXT NOT NULL,
  previous TEXT NOT NULL, current TEXT NOT NULL, source TEXT NOT NULL,
  PRIMARY KEY (game_id, player_id, observed_at));
CREATE TABLE IF NOT EXISTS nba_weekly_unresolved_athletes(
  game_id TEXT NOT NULL, espn_athlete_id TEXT NOT NULL, name TEXT, team TEXT,
  observed_at TEXT NOT NULL, PRIMARY KEY (game_id, espn_athlete_id));
"""


class SummaryError(ValueError):
    """A summary that cannot be read as a box score for the game it was fetched for."""


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    columns = {r[1] for r in connection.execute("PRAGMA table_info(nba_weekly_player_game_stats)")}
    if "fg3m" not in columns:  # made threes, added for daily-fantasy scoring
        connection.execute("ALTER TABLE nba_weekly_player_game_stats ADD COLUMN fg3m INTEGER")
    connection.execute("""CREATE TABLE IF NOT EXISTS player_source_ids(
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, league TEXT NOT NULL,
        source_player_key TEXT NOT NULL, player_id INTEGER NOT NULL,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_player_source_ids "
                       "ON player_source_ids(source, league, source_player_key)")


def _iso(value: datetime) -> str:
    return instant(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return instant(datetime.fromisoformat(str(value).replace("Z", "+00:00")))


def _count(value) -> int:
    text = str(value).strip()
    if not re.fullmatch(r"\d+", text):
        raise SummaryError(f"counting stat is not a whole number: {value!r}")
    return int(text)


def _made(value) -> int:
    """ESPN made-attempted ("4-9") -> made. Anything else is refused."""
    text = str(value).strip()
    m = re.fullmatch(r"(\d+)-(\d+)", text)
    if not m or int(m.group(1)) > int(m.group(2)):
        raise SummaryError(f"made-attempted stat is not readable: {value!r}")
    return int(m.group(1))


def _name_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9 ]", "", text.lower().replace("-", " "))
    return " ".join(w for w in text.split() if w not in {"jr", "sr", "ii", "iii", "iv"})


def game_state(status_type: dict) -> str:
    """ESPN status.type -> the core's normalized game state. Final only when ESPN says completed."""
    name = str(status_type.get("name") or "").upper()
    state = status_type.get("state")
    if "POSTPONED" in name or "CANCELED" in name or "CANCELLED" in name:
        return "postponed"
    if "SUSPENDED" in name:
        return "suspended"
    if "DELAYED" in name:
        return "delayed"
    if state == "pre":
        return "scheduled"
    if state == "in":
        return "live"
    if state == "post":
        return "final" if status_type.get("completed") is True else "unknown"
    return "unknown"


def parse_summary(payload: dict) -> dict:
    """Read one ESPN NBA summary. Returns game status, teams, scores and every listed athlete line.

    Raises SummaryError on anything that does not read as an NBA box: a stats row whose length does not
    match its labels, a missing scoring label, or a non-numeric counting stat. Nothing is defaulted.
    """
    if not isinstance(payload, dict):
        raise SummaryError("summary payload is not an object")
    competition = ((payload.get("header") or {}).get("competitions") or [None])[0]
    if not isinstance(competition, dict):
        raise SummaryError("summary has no competition header")
    status_type = (competition.get("status") or {}).get("type") or {}
    teams, scores = {}, {}
    for competitor in competition.get("competitors") or []:
        side = competitor.get("homeAway")
        try:
            code = normalize("nba", (competitor.get("team") or {}).get("abbreviation") or "")
        except UnknownTeamCode as exc:
            raise SummaryError(str(exc)) from exc
        teams[side] = code
        score = competitor.get("score")
        scores[code] = _count(score) if score not in (None, "") else None
    if set(teams) != {"home", "away"}:
        raise SummaryError("summary does not name a home and an away team")
    state = game_state(status_type)
    lines = []
    for block in ((payload.get("boxscore") or {}).get("players") or []):
        try:
            team = normalize("nba", (block.get("team") or {}).get("abbreviation") or "")
        except UnknownTeamCode as exc:
            raise SummaryError(str(exc)) from exc
        if team not in scores:
            raise SummaryError(f"box score team {team} is not in this game")
        for group in block.get("statistics") or []:
            labels = group.get("labels") or group.get("names") or []
            missing = [k for k in (*SCORING_LABELS.values(), "3PT") if k not in labels]
            if missing:
                raise SummaryError(f"box score labels lack {missing}")
            index = {label: i for i, label in enumerate(labels)}
            for row in group.get("athletes") or []:
                athlete = row.get("athlete") or {}
                athlete_id = str(athlete.get("id") or "").strip()
                if not athlete_id:
                    raise SummaryError("athlete row without an id")
                stats = row.get("stats") or []
                dnp = row.get("didNotPlay") is True
                line = {"espn_athlete_id": athlete_id, "name": athlete.get("displayName"), "team": team,
                        "position": (athlete.get("position") or {}).get("abbreviation"),
                        "did_not_play": dnp, "dnp_reason": (row.get("reason") or None) if dnp else None,
                        "entered": bool(stats), "minutes": None, "stats": None}
                if stats:
                    if len(stats) != len(labels):
                        raise SummaryError(f"athlete {athlete_id}: {len(stats)} stats for {len(labels)} labels")
                    line["stats"] = {key: _count(stats[index[label]]) for key, label in SCORING_LABELS.items()}
                    line["stats"]["3PM"] = _made(stats[index["3PT"]])
                    line["minutes"] = stats[index["MIN"]] if "MIN" in index else None
                    if dnp:
                        raise SummaryError(f"athlete {athlete_id}: DNP row carries stats")
                lines.append(line)
    if len({l["espn_athlete_id"] for l in lines}) != len(lines):
        raise SummaryError("athlete listed twice in one box score")
    box_complete = False
    if state == "final" and lines:
        totals = {team: 0 for team in scores}
        for line in lines:
            totals[line["team"]] += (line["stats"] or {}).get("PTS", 0)
        box_complete = all(scores[t] is not None and totals[t] == scores[t] for t in scores)
    return {"state": state, "status_name": status_type.get("name"),
            "status_detail": status_type.get("detail") or status_type.get("shortDetail"),
            "home_team": teams["home"], "away_team": teams["away"],
            "home_score": scores.get(teams["home"]), "away_score": scores.get(teams["away"]),
            "lines": lines, "box_complete": box_complete}


def _roster_by_team(connection, teams: Iterable[str]) -> dict[str, list[sqlite3.Row]]:
    snapshot = connection.execute(
        "SELECT id FROM roster_snapshots WHERE league='nba' AND status='published' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    result = {team: [] for team in teams}
    if snapshot is None:
        return result
    for row in connection.execute(
            """SELECT m.player_id, m.team, COALESCE(p.name, m.display_name) AS name
                 FROM roster_memberships m LEFT JOIN players p ON p.id = m.player_id
                WHERE m.snapshot_id = ? AND m.player_id IS NOT NULL""", (snapshot[0],)):
        if row["team"] in result:
            result[row["team"]].append(row)
    return result


def _contest_players_by_team(connection, game_id: str) -> dict[str, set[int]]:
    """Players frozen into a contest for this game. They count as roster members for the inactive rule."""
    has = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_weekly_contest_players'").fetchone()
    result: dict[str, set[int]] = {}
    if has:
        for row in connection.execute("SELECT player_id, team, game_ids FROM nba_weekly_contest_players"):
            if game_id in json.loads(row["game_ids"]):
                result.setdefault(row["team"], set()).add(int(row["player_id"]))
    daily = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_dfs_slate_players'").fetchone()
    if daily:
        for row in connection.execute(
                "SELECT player_id, team FROM nba_dfs_slate_players WHERE game_id=?", (game_id,)):
            result.setdefault(row["team"], set()).add(int(row["player_id"]))
    return result


def resolve_athletes(connection, lines: list[dict], now: datetime) -> dict[str, int]:
    """ESPN athlete id -> canonical player id. Name evidence only within the athlete's own team roster."""
    ids = [l["espn_athlete_id"] for l in lines]
    resolved: dict[str, int] = {}
    if not ids:
        return resolved
    marks = ",".join("?" * len(ids))
    for row in connection.execute(
            f"SELECT id, espn_id FROM players WHERE league='nba' AND espn_id IN ({marks})", ids):
        resolved[str(row["espn_id"])] = int(row["id"])
    for row in connection.execute(
            f"""SELECT source_player_key, player_id FROM player_source_ids
                 WHERE source='espn' AND league='nba' AND source_player_key IN ({marks})""", ids):
        resolved.setdefault(str(row["source_player_key"]), int(row["player_id"]))
    pending = [l for l in lines if l["espn_athlete_id"] not in resolved]
    if not pending:
        return resolved
    rosters = _roster_by_team(connection, {l["team"] for l in pending})
    taken = set(resolved.values())
    stamp = _iso(now)
    for line in pending:
        key = _name_key(line["name"])
        matches = [r for r in rosters.get(line["team"], []) if _name_key(r["name"]) == key]
        if len(matches) != 1 or int(matches[0]["player_id"]) in taken:
            continue
        player_id = int(matches[0]["player_id"])
        resolved[line["espn_athlete_id"]] = player_id
        taken.add(player_id)
        connection.execute(
            """INSERT INTO player_source_ids(source, league, source_player_key, player_id, first_seen, last_seen)
               VALUES ('espn', 'nba', ?, ?, ?, ?)
               ON CONFLICT(source, league, source_player_key) DO UPDATE SET last_seen=excluded.last_seen""",
            (line["espn_athlete_id"], player_id, stamp, stamp))
    return resolved


def _line_values(row) -> dict:
    return {"state": row["state"], "did_not_play": row["did_not_play"], "dnp_reason": row["dnp_reason"],
            **{col: row[col] for col in STAT_COLUMNS.values()}}


def store_summary(connection, game_id: str, espn_event_id: str, payload: dict, *, observed_at: datetime,
                  source: str = SOURCE) -> dict:
    """Persist one summary read for one game. Returns counts. Caller owns the transaction."""
    ensure_schema(connection)
    parsed = parse_summary(payload)
    stamp = _iso(observed_at)
    resolved = resolve_athletes(connection, parsed["lines"], observed_at)
    listed_players: set[int] = set()
    written = corrections = unresolved = 0

    def upsert(player_id, line, did_not_play, reason, entered, stats):
        nonlocal written, corrections
        previous = connection.execute(
            "SELECT * FROM nba_weekly_player_game_stats WHERE game_id=? AND player_id=?",
            (game_id, player_id)).fetchone()
        values = {"state": parsed["state"], "did_not_play": int(did_not_play), "dnp_reason": reason,
                  **{col: (stats or {}).get(key) for key, col in STAT_COLUMNS.items()}}
        if previous is not None and previous["state"] == "final" and _line_values(previous) != values:
            connection.execute(
                "INSERT OR REPLACE INTO nba_weekly_stat_corrections VALUES (?,?,?,?,?,?)",
                (game_id, player_id, stamp, json.dumps(_line_values(previous)), json.dumps(values), source))
            corrections += 1
        connection.execute(
            """INSERT OR REPLACE INTO nba_weekly_player_game_stats
               (game_id, player_id, espn_athlete_id, team, player_name, state, did_not_play, dnp_reason,
                entered, minutes, pts, reb, ast, stl, blk, tov, fg3m, observed_at, source)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (game_id, player_id, line.get("espn_athlete_id"), line["team"], line.get("name"), parsed["state"],
             int(did_not_play), reason, int(entered), line.get("minutes"),
             *[values[c] for c in STAT_COLUMNS.values()], stamp, source))
        written += 1

    for line in parsed["lines"]:
        player_id = resolved.get(line["espn_athlete_id"])
        if player_id is None:
            unresolved += 1
            connection.execute(
                "INSERT OR REPLACE INTO nba_weekly_unresolved_athletes VALUES (?,?,?,?,?)",
                (game_id, line["espn_athlete_id"], line["name"], line["team"], stamp))
            continue
        listed_players.add(player_id)
        record_espn_position(connection, player_id, line.get("position"), line["espn_athlete_id"],
                             stamp[:10], source)
        if line["did_not_play"]:
            upsert(player_id, line, parsed["state"] == "final", line["dnp_reason"], False, None)
        elif line["stats"] is None:
            # Listed but no stat row: in a live game that is "has not entered yet".
            upsert(player_id, line, parsed["state"] == "final", "listed_no_stats" if parsed["state"] == "final"
                   else None, False, None)
        else:
            upsert(player_id, line, False, None, True, line["stats"])

    inactive = 0
    teams = (parsed["home_team"], parsed["away_team"])
    listed_by_team = {t: sum(1 for l in parsed["lines"] if l["team"] == t) for t in teams}
    if parsed["state"] in {"live", "suspended"}:
        # Not on a team's live box (inactive, or not dressed): nothing earned so far. Provisional; the
        # final read decides DNP or missing. Only when that team's box is actually published.
        for team, rows in _roster_by_team(connection, teams).items():
            if listed_by_team[team] < 5:
                continue
            for row in rows:
                if int(row["player_id"]) not in listed_players:
                    upsert(int(row["player_id"]), {"team": team, "name": row["name"]}, False, "not_listed",
                           False, None)
    if parsed["state"] == "final" and parsed["box_complete"]:
        members: dict[int, tuple[str, str | None]] = {}
        for team, rows in _roster_by_team(connection, teams).items():
            for row in rows:
                members[int(row["player_id"])] = (team, row["name"])
        for team, players in _contest_players_by_team(connection, game_id).items():
            if team in teams:
                for pid in players:
                    members.setdefault(pid, (team, None))
        for player_id, (team, name) in sorted(members.items()):
            if player_id in listed_players:
                continue
            upsert(player_id, {"team": team, "name": name}, True, "inactive_not_listed", False, None)
            inactive += 1

    connection.execute(
        """INSERT OR REPLACE INTO nba_weekly_game_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (game_id, str(espn_event_id), stamp, parsed["state"], parsed["status_name"], parsed["status_detail"],
         parsed["home_team"], parsed["away_team"], parsed["home_score"], parsed["away_score"],
         int(parsed["box_complete"]), len(parsed["lines"]), len(parsed["lines"]) - unresolved, inactive, source,
         hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()))
    return {"state": parsed["state"], "listed": len(parsed["lines"]), "written": written,
            "unresolved": unresolved, "inactive": inactive, "corrections": corrections,
            "box_complete": parsed["box_complete"]}


def _latest_observation(connection, game_id: str, now: datetime | None = None):
    sql = "SELECT * FROM nba_weekly_game_observations WHERE game_id=?"
    args: list = [game_id]
    if now is not None:
        sql += " AND observed_at <= ?"
        args.append(_iso(now))
    return connection.execute(sql + " ORDER BY observed_at DESC LIMIT 1", args).fetchone()


def _scoreboard_state(connection, espn_event_id: str):
    has = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scoreboard_snapshots'").fetchone()
    if not has:
        return None
    row = connection.execute(
        "SELECT state FROM scoreboard_snapshots WHERE league='nba' AND game_id=? ORDER BY fetched_at DESC LIMIT 1",
        (str(espn_event_id),)).fetchone()
    return row[0] if row else None


def _stored_completed_summary(connection, espn_event_id: str):
    has = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='game_summaries'").fetchone()
    if not has:
        return None
    row = connection.execute(
        "SELECT payload, fetched_at FROM game_summaries WHERE league='nba' AND espn_event_id=? AND completed=1",
        (str(espn_event_id),)).fetchone()
    return (json.loads(row[0]), row[1]) if row else None


def games_to_read(connection, starts_at: datetime, ends_at: datetime, now: datetime, *,
                  recheck_finals: bool = False) -> list[sqlite3.Row]:
    """Games in the window that need a summary read now. One entry per game, never per lineup.

    A game qualifies once its scheduled start has passed (and ESPN's scoreboard, when we hold it, does
    not still say `pre`), until it has been final for CORRECTION_WINDOW.
    """
    ensure_schema(connection)
    rows = connection.execute(
        """SELECT game_id, espn, start_utc FROM nba_schedule
            WHERE start_utc >= ? AND start_utc < ? AND start_utc <= ?
            ORDER BY start_utc, game_id""", (_iso(starts_at), _iso(ends_at), _iso(now))).fetchall()
    wanted = []
    for row in rows:
        if not row["espn"]:
            continue
        latest = _latest_observation(connection, row["game_id"])
        if latest is not None and latest["state"] == "final" and not recheck_finals:
            first_final = connection.execute(
                "SELECT MIN(observed_at) FROM nba_weekly_game_observations WHERE game_id=? AND state='final'",
                (row["game_id"],)).fetchone()[0]
            if now - _parse(first_final) >= CORRECTION_WINDOW:
                continue
            if now - _parse(latest["observed_at"]) < CORRECTION_RECHECK:
                continue
        if _scoreboard_state(connection, row["espn"]) == "pre":
            continue
        wanted.append(row)
    return wanted


def refresh_games(connection, starts_at: datetime, ends_at: datetime, *, now: datetime,
                  fetch_summary: Callable[[str, str], dict], recheck_finals: bool = False) -> dict:
    """Read each qualifying game's summary once and persist it. Returns per-run counts."""
    counts = {"games": 0, "fetched": 0, "reused_stored": 0, "failed": 0, "written": 0,
              "unresolved": 0, "inactive": 0, "corrections": 0}
    # A tipped game with no ESPN event id cannot be read; it is counted so the gap is visible
    # (its lineup players stay unknown and ranks stay withheld), never skipped silently.
    counts["no_espn_id"] = connection.execute(
        """SELECT COUNT(*) FROM nba_schedule WHERE start_utc >= ? AND start_utc < ? AND start_utc <= ?
             AND (espn IS NULL OR espn = '')""", (_iso(starts_at), _iso(ends_at), _iso(now))).fetchone()[0]
    for row in games_to_read(connection, starts_at, ends_at, now, recheck_finals=recheck_finals):
        counts["games"] += 1
        stored = _stored_completed_summary(connection, row["espn"])
        try:
            if stored is not None:
                payload = stored[0]
                counts["reused_stored"] += 1
            else:
                payload = fetch_summary("nba", row["espn"])
                counts["fetched"] += 1
            result = store_summary(connection, row["game_id"], row["espn"], payload, observed_at=now)
            connection.commit()
        except Exception as exc:  # one bad game must not stop the rest; it is counted and reported
            connection.rollback()
            counts["failed"] += 1
            counts.setdefault("errors", []).append(f"{row['game_id']}: {exc}")
            continue
        for key in ("written", "unresolved", "inactive", "corrections"):
            counts[key] += result[key]
    return counts


def observations(connection, game_ids: Iterable[str], now: datetime) -> list[GameObservation]:
    """Latest stored observation per game, as the core's GameObservation (DB only, no request).

    A game with no read yet whose scheduled start (nba_schedule) is still ahead is `scheduled`, as of
    now; one whose start has passed with no read stays absent, which the core scores as unknown.
    A live box row whose player has not entered yet is zero so far; a final DNP is an explicit DNP.
    """
    ensure_schema(connection)
    result = []
    for game_id in game_ids:
        obs = _latest_observation(connection, game_id, now)
        if obs is None:
            start = connection.execute("SELECT start_utc FROM nba_schedule WHERE game_id=?", (game_id,)).fetchone()
            if start is not None and start[0] and _parse(start[0]) > instant(now):
                result.append(GameObservation(game_id, "scheduled", instant(now), "nba_schedule"))
            continue
        players = []
        if obs["state"] in {"live", "final", "suspended"}:
            for row in connection.execute(
                    "SELECT * FROM nba_weekly_player_game_stats WHERE game_id=? AND observed_at <= ?",
                    (game_id, obs["observed_at"])):
                if row["observed_at"] != obs["observed_at"]:
                    continue  # a player only present in an older read is not evidence for this one
                if obs["state"] == "final" and row["did_not_play"]:
                    players.append(PlayerLine(int(row["player_id"]), None, did_not_play=True))
                elif row["pts"] is None:
                    zeros = {k: 0 for k in STAT_COLUMNS}
                    players.append(PlayerLine(int(row["player_id"]), zeros if obs["state"] != "final" else None))
                elif any(row[c] is None for c in STAT_COLUMNS.values()):
                    players.append(PlayerLine(int(row["player_id"]), None))  # incomplete line: missing
                else:
                    players.append(PlayerLine(int(row["player_id"]),
                                              {k: int(row[c]) for k, c in STAT_COLUMNS.items()}))
        result.append(GameObservation(game_id, obs["state"], _parse(obs["observed_at"]), obs["source"],
                                      tuple(players)))
    return result


def player_lines(connection, game_ids: Iterable[str], player_ids: Iterable[int], now: datetime) -> dict:
    """(player_id, game_id) -> stored display row (stats, minutes, DNP reason) at its latest read."""
    ensure_schema(connection)
    game_ids, player_ids = list(game_ids), list(player_ids)
    if not game_ids or not player_ids:
        return {}
    out = {}
    for game_id in game_ids:
        obs = _latest_observation(connection, game_id, now)
        if obs is None:
            continue
        marks = ",".join("?" * len(player_ids))
        for row in connection.execute(
                f"""SELECT * FROM nba_weekly_player_game_stats
                     WHERE game_id=? AND observed_at=? AND player_id IN ({marks})""",
                (game_id, obs["observed_at"], *player_ids)):
            out[(int(row["player_id"]), game_id)] = row
    return out


def game_status(connection, game_ids: Iterable[str], now: datetime) -> dict:
    """game_id -> latest stored observation row (state, score, status text)."""
    ensure_schema(connection)
    return {gid: obs for gid in game_ids if (obs := _latest_observation(connection, gid, now)) is not None}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
