"""NBA daily fantasy: stored slates, entries, late swap, live scoring, leaderboard and finalization.

SLATES. One per Eastern calendar day (`nba-dfs-YYYY-MM-DD`), built from `nba_schedule` and the
published nba.com roster when it is first asked for, which must be before its first tip. Building it
freezes the player pool: each player's game, opponent, daily-fantasy positions and salary
(`nba_dfs_salaries`). Nothing about a slate's pool or salaries changes after that.

OWNERSHIP WITHOUT SIGN-IN. An entry belongs to `device:<X-Device-Id>`, the identity the app already
sends. `account_id` stays empty until shared sign-in binds it (`attach_account`). One entry per device
per slate. The owner key is never returned.

ENTERING AND LATE SWAP. A new entry is accepted until the slate's first tip. After that, the entry can
still change any slot whose player has not tipped, to a player who has not tipped (`nba_dfs`), checked
against the server clock inside the write transaction. A player the NBA's official injury report lists
as Out for this slate's game cannot be added (he can stay where he already is, and the screen shows
him red so he can be swapped before his game).

SCORING. `nba_dfs` does the arithmetic from `nba_weekly_stats` observations (stored ESPN summary reads,
one per game per refresh, no request here). Ranks are live from the first tip and held while any
entered player's started game has no fresh read.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from zone_info import ZoneInfo

import nba_dfs
import nba_dfs_salaries as salaries
import nba_weekly_stats as stats
from nba_weekly_lineups import instant

MAX_LIVE_AGE = timedelta(minutes=15)
SHOW_DAYS_AHEAD = 1  # the lobby offers today's slate and tomorrow's
_OWNER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_dfs_slates(
  id TEXT PRIMARY KEY, day TEXT NOT NULL UNIQUE, first_lock TEXT NOT NULL, last_lock TEXT NOT NULL,
  games TEXT NOT NULL, scoring_version TEXT NOT NULL, salary_cap INTEGER NOT NULL,
  salary_basis TEXT NOT NULL, excluded TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS nba_dfs_slate_players(
  slate_id TEXT NOT NULL REFERENCES nba_dfs_slates(id), player_id INTEGER NOT NULL,
  name TEXT NOT NULL, team TEXT NOT NULL, opponent TEXT NOT NULL, home INTEGER NOT NULL,
  game_id TEXT NOT NULL, positions TEXT NOT NULL, espn_position TEXT, roster_position TEXT,
  salary INTEGER NOT NULL, fppg REAL, games_played INTEGER NOT NULL, fppg_through TEXT,
  PRIMARY KEY (slate_id, player_id));
CREATE TABLE IF NOT EXISTS nba_dfs_entries(
  id TEXT PRIMARY KEY, slate_id TEXT NOT NULL REFERENCES nba_dfs_slates(id),
  owner_key TEXT NOT NULL, account_id TEXT, display_name TEXT NOT NULL, picks TEXT NOT NULL,
  revision INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE (slate_id, owner_key));
CREATE INDEX IF NOT EXISTS idx_nba_dfs_entries_owner ON nba_dfs_entries(owner_key);
CREATE INDEX IF NOT EXISTS idx_nba_dfs_entries_account ON nba_dfs_entries(account_id);
CREATE TABLE IF NOT EXISTS nba_dfs_entry_history(
  entry_id TEXT NOT NULL, revision INTEGER NOT NULL, picks TEXT NOT NULL, saved_at TEXT NOT NULL,
  PRIMARY KEY (entry_id, revision));
CREATE TABLE IF NOT EXISTS nba_dfs_results(
  slate_id TEXT NOT NULL, entry_id TEXT NOT NULL, rank INTEGER NOT NULL, points_hundredths INTEGER NOT NULL,
  revision INTEGER NOT NULL, finalized_at TEXT NOT NULL, PRIMARY KEY (slate_id, entry_id));
CREATE TABLE IF NOT EXISTS nba_dfs_result_history(
  slate_id TEXT NOT NULL, revision INTEGER NOT NULL, finalized_at TEXT NOT NULL, reason TEXT NOT NULL,
  standings TEXT NOT NULL, PRIMARY KEY (slate_id, revision));
"""


class EntryError(ValueError):
    """A request the rules refuse. `status` is the HTTP status; `code` names the rule."""

    def __init__(self, message: str, status: int = 422, code: str = "invalid"):
        super().__init__(message)
        self.status = status
        self.code = code


_LOCK_CODES = {"entries_closed", "locked", "slot_locked", "player_locked"}


def ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    stats.ensure_schema(connection)
    salaries.ensure_schema(connection)


def owner_key(device_id: str | None) -> str:
    value = (device_id or "").strip()
    if not _OWNER.fullmatch(value):
        raise EntryError("A device id (X-Device-Id, 8 to 64 letters, digits, - or _) is required", 400)
    return f"device:{value}"


def _iso(value: datetime) -> str:
    return instant(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return instant(datetime.fromisoformat(str(value).replace("Z", "+00:00")))


def et_day(now: datetime) -> date:
    return instant(now).astimezone(ZoneInfo(nba_dfs.ZONE)).date()


def _default_name(owner: str) -> str:
    return "Guest " + hashlib.sha256(owner.encode()).hexdigest()[:4].upper()


def _clean_name(name: str | None, owner: str) -> str:
    text = re.sub(r"\s+", " ", str(name or "")).strip()
    if not text:
        return _default_name(owner)
    if len(text) > 24 or not re.fullmatch(r"[\w .'\-]+", text):
        raise EntryError("Display name: up to 24 letters, digits, spaces, . ' or -")
    return text


# --- building a slate -----------------------------------------------------------------------------

def _schedule_state(status, status_text) -> str:
    text = (status_text or "").strip().lower()
    if "ppd" in text or "postpon" in text:
        return "postponed"
    if "cancel" in text:
        return "void"
    if "susp" in text:
        return "suspended"
    return {1: "scheduled", 2: "live", 3: "final"}.get(int(status) if str(status).isdigit() else -1, "unknown")


def _scheduled_games(connection, day: date) -> list[dict]:
    starts_at, ends_at = nba_dfs.slate_window(day)
    rows = connection.execute(
        """SELECT game_id, start_utc, away_team, home_team, status, status_text FROM nba_schedule
            WHERE start_utc >= ? AND start_utc < ? ORDER BY start_utc, game_id""",
        (_iso(starts_at), _iso(ends_at))).fetchall()
    games = []
    for r in rows:
        if _schedule_state(r["status"], r["status_text"]) in {"postponed", "void"}:
            continue
        games.append({"id": str(r["game_id"]), "start_at": _iso(_parse(r["start_utc"])),
                      "away_team": r["away_team"], "home_team": r["home_team"]})
    return games


def _roster(connection):
    snap = connection.execute(
        """SELECT id, source, captured_at FROM roster_snapshots
            WHERE league='nba' AND status='published' ORDER BY id DESC LIMIT 1""").fetchone()
    if snap is None:
        raise EntryError("No published NBA roster yet", 503)
    members = connection.execute(
        """SELECT m.player_id, m.team, m.position, m.roster_status, COALESCE(p.name, m.display_name) AS name
             FROM roster_memberships m LEFT JOIN players p ON p.id = m.player_id
            WHERE m.snapshot_id=? AND m.player_id IS NOT NULL ORDER BY m.team, name""", (snap["id"],)).fetchall()
    return snap, members


def stored_slate(connection, day: date):
    ensure_schema(connection)
    return connection.execute("SELECT * FROM nba_dfs_slates WHERE day=?", (day.isoformat(),)).fetchone()


def build_slate(connection, day: date, now: datetime):
    """Create the day's slate and freeze its pool and salaries. Only before its first tip."""
    ensure_schema(connection)
    existing = stored_slate(connection, day)
    if existing is not None:
        return existing
    if day > et_day(now) + timedelta(days=SHOW_DAYS_AHEAD):
        return None  # any reader can name a day; one the lobby does not offer yet must not freeze salaries early
    games = _scheduled_games(connection, day)
    if not games:
        return None
    first = min(_parse(g["start_at"]) for g in games)
    if instant(now) >= first:
        return None  # salaries are set before a slate opens; a slate is never created mid-day
    snap, members = _roster(connection)
    game_of = {}
    for g in games:
        game_of[g["away_team"]] = (g, g["home_team"], 0)
        game_of[g["home_team"]] = (g, g["away_team"], 1)
    active = [m for m in members if (m["roster_status"] or "active") == "active" and m["team"] in game_of]
    espn = salaries.espn_positions(connection, [m["player_id"] for m in active])
    fppg = salaries.recent_fppg(connection, [m["player_id"] for m in active], day)
    excluded = {"no_position": 0, "not_active": sum(1 for m in members if (m["roster_status"] or "active")
                                                    != "active" and m["team"] in game_of)}
    rows = []
    for m in active:
        pid = int(m["player_id"])
        try:
            positions = nba_dfs.eligible_positions(espn.get(pid), m["position"])
        except nba_dfs.RuleError:
            excluded["no_position"] += 1
            continue
        g, opponent, home = game_of[m["team"]]
        f = fppg[pid]
        rows.append((pid, m["name"], m["team"], opponent, home, g["id"], json.dumps(positions), espn.get(pid),
                     m["position"], nba_dfs.salary_for(f["fppg"]), f["fppg"], f["games"], f["through"]))
    if not rows:
        return None
    sid = nba_dfs.slate_id(day)
    basis = {"method": "DraftKings points per game played, last games this season before the slate day",
             "recent_games": salaries.RECENT_GAMES, "dollars_per_point": 1000 / nba_dfs.POINTS_PER_THOUSAND,
             "min": nba_dfs.MIN_SALARY, "max": nba_dfs.MAX_SALARY, "roster_source": snap["source"],
             "roster_captured_at": snap["captured_at"]}
    connection.execute(
        "INSERT INTO nba_dfs_slates VALUES (?,?,?,?,?,?,?,?,?,?)",
        (sid, day.isoformat(), _iso(first), _iso(max(_parse(g["start_at"]) for g in games)), json.dumps(games),
         nba_dfs.SCORING_VERSION, nba_dfs.SALARY_CAP, json.dumps(basis), json.dumps(excluded), _iso(now)))
    connection.executemany("INSERT INTO nba_dfs_slate_players VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           [(sid, *r) for r in rows])
    connection.commit()
    return stored_slate(connection, day)


def slate_rules(connection, row) -> nba_dfs.Slate:
    games = tuple(nba_dfs.Game(g["id"], _parse(g["start_at"])) for g in json.loads(row["games"]))
    players = tuple(nba_dfs.Player(int(p["player_id"]), tuple(json.loads(p["positions"])), p["game_id"],
                                   int(p["salary"]), p["team"])
                    for p in connection.execute("SELECT * FROM nba_dfs_slate_players WHERE slate_id=?", (row["id"],)))
    return nba_dfs.Slate(row["id"], games, players, int(row["salary_cap"]))


def _players(connection, slate_id: str) -> dict[int, sqlite3.Row]:
    return {int(p["player_id"]): p for p in connection.execute(
        "SELECT * FROM nba_dfs_slate_players WHERE slate_id=?", (slate_id,))}


# --- injury report ----------------------------------------------------------------------------------

def injuries(connection, day: date) -> dict[int, dict]:
    """player_id -> official designation for his game on `day`, from the newest report in which his
    team submitted a row for that day's game. A team that has not submitted for that game has none."""
    has = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_injury_report_teams'").fetchone()
    if not has:
        return {}
    chosen = {}
    for row in connection.execute(
            """SELECT t.team, t.report_url, r.published_at FROM nba_injury_report_teams t
                 JOIN nba_injury_reports r ON r.report_url = t.report_url
                WHERE t.submitted = 1 AND t.game_date = ? ORDER BY r.published_at DESC""", (day.isoformat(),)):
        chosen.setdefault(row["team"], row)
    out = {}
    for team, row in chosen.items():
        for e in connection.execute(
                """SELECT player_id, status, reason FROM nba_injury_report_entries
                    WHERE report_url=? AND game_date=? AND team=? AND player_id IS NOT NULL""",
                (row["report_url"], day.isoformat(), team)):
            out[int(e["player_id"])] = {"status": e["status"], "reason": e["reason"],
                                        "report_published_at": row["published_at"]}
    return out


_LETTER = {"Out": "O", "Doubtful": "D", "Questionable": "Q", "Probable": "P"}


def _injury_view(injury):
    if not injury or injury["status"] == "Available":
        return None
    return {"status": injury["status"], "letter": _LETTER.get(injury["status"]), "reason": injury["reason"],
            "report_published_at": injury["report_published_at"]}


def _blocked(injury_map) -> dict[int, str]:
    return {pid: "Out" for pid, i in injury_map.items() if i["status"] == "Out"}


def _sitting_out(connection, row, now) -> set[int]:
    """Players ruled Out who have not checked in. The box wins: one who has checked in is playing."""
    out = list(_blocked(injuries(connection, date.fromisoformat(row["day"]))))
    lines = stats.player_lines(connection, [g["id"] for g in json.loads(row["games"])], out, now) if out else {}
    return set(out) - {pid for (pid, _), line in lines.items() if line["entered"]}


def _players_live(contributions, sitting_out) -> int:
    return sum(1 for c in contributions if c.state == "live" and c.player_id not in sitting_out)


# --- views ------------------------------------------------------------------------------------------

def _state(row, now, final: bool) -> str:
    if instant(now) < _parse(row["first_lock"]):
        return "open"
    if final:
        return "final"
    return "live"


def _entries(connection, slate_id: str):
    return connection.execute(
        "SELECT * FROM nba_dfs_entries WHERE slate_id=? ORDER BY created_at, id", (slate_id,)).fetchall()


def _drafted(entries) -> dict[int, float]:
    if not entries:
        return {}
    counts: dict[int, int] = {}
    for e in entries:
        for pid in json.loads(e["picks"]).values():
            counts[pid] = counts.get(pid, 0) + 1
    return {pid: round(100 * n / len(entries), 1) for pid, n in counts.items()}


def _game_states(connection, row, now):
    games = json.loads(row["games"])
    status = stats.game_status(connection, [g["id"] for g in games], now)
    out = {}
    for g in games:
        obs = status.get(g["id"])
        start = _parse(g["start_at"])
        out[g["id"]] = {"id": g["id"], "start_at": g["start_at"], "away_team": g["away_team"],
                        "home_team": g["home_team"],
                        "state": obs["state"] if obs is not None else ("scheduled" if now < start else "unknown"),
                        "status": obs["status_detail"] if obs is not None else None,
                        "away_score": obs["away_score"] if obs is not None else None,
                        "home_score": obs["home_score"] if obs is not None else None,
                        "locked": now >= start}
    return out


def slate_summary(connection, row, now, owner: str | None = None) -> dict:
    entries = _entries(connection, row["id"])
    games = _game_states(connection, row, now)
    finalized = is_finalized(connection, row["id"])
    mine = next((e for e in entries if owner and e["owner_key"] == owner), None)
    out_players = []
    if mine and not finalized:
        sitting, players = _sitting_out(connection, row, now), _players(connection, row["id"])
        for pid in json.loads(mine["picks"]).values():
            if pid in sitting:
                game = games[players[pid]["game_id"]]
                out_players.append({"player_id": pid, "name": players[pid]["name"],
                                    "start_at": game["start_at"], "locked": game["locked"]})
    return {"id": row["id"], "day": row["day"], "first_lock": row["first_lock"], "last_lock": row["last_lock"],
            "state": _state(row, now, finalized), "salary_cap": row["salary_cap"],
            "scoring_version": row["scoring_version"], "entries": len(entries),
            "games": list(games.values()), "entry_id": mine["id"] if mine else None,
            "out_players": out_players, "as_of": _iso(now)}


def lobby(connection, now: datetime, owner: str | None = None) -> dict:
    """Today's and tomorrow's slates (built on first sight if before their first tip)."""
    ensure_schema(connection)
    today = et_day(now)
    slates, missing = [], []
    for offset in range(SHOW_DAYS_AHEAD + 1):
        day = today + timedelta(days=offset)
        row = build_slate(connection, day, now)
        if row is not None:
            slates.append(slate_summary(connection, row, now, owner))
        elif _scheduled_games(connection, day):
            missing.append({"day": day.isoformat(), "reason": "started_without_contest"
                            if offset == 0 else "not_ready"})
    return {"as_of": _iso(now), "slates": slates, "unavailable": missing}


def pool_view(connection, day: date, now: datetime) -> dict:
    ensure_schema(connection)
    row = build_slate(connection, day, now)
    if row is None:
        raise EntryError(f"No NBA contest for {day.isoformat()}", 404, "no_slate")
    games = _game_states(connection, row, now)
    entries = _entries(connection, row["id"])
    drafted = _drafted(entries) if now >= _parse(row["first_lock"]) else {}
    hurt = injuries(connection, day)
    players = []
    for p in _players(connection, row["id"]).values():
        pid = int(p["player_id"])
        injury = _injury_view(hurt.get(pid))
        g = games[p["game_id"]]
        players.append({"id": pid, "name": p["name"], "team": p["team"], "opponent": p["opponent"],
                        "home": bool(p["home"]), "game_id": p["game_id"], "start_at": g["start_at"],
                        "positions": json.loads(p["positions"]),
                        "position_label": nba_dfs.position_label(json.loads(p["positions"])),
                        "salary": p["salary"], "fppg": p["fppg"], "games_played": p["games_played"],
                        "injury": injury, "addable": not g["locked"] and not (injury and injury["status"] == "Out"),
                        "locked": g["locked"], "drafted_pct": drafted.get(pid) if drafted else None})
    players.sort(key=lambda p: (-p["salary"], p["name"]))
    return {"slate": slate_summary(connection, row, now), "players": players,
            "slots": [{"id": s, "accepts": sorted(nba_dfs.SLOT_ACCEPTS[s], key=nba_dfs.LEAVES.index)}
                      for s in nba_dfs.SLOTS],
            "scoring": {"version": nba_dfs.SCORING_VERSION,
                        "points": {k: v / 100 for k, v in nba_dfs.WEIGHTS.items()},
                        "double_double": nba_dfs.DOUBLE_DOUBLE / 100, "triple_double": nba_dfs.TRIPLE_DOUBLE / 100},
            "salary_basis": json.loads(row["salary_basis"]), "excluded": json.loads(row["excluded"]),
            "injury_report": {"source": "NBA official injury report", "teams_reported": len(
                {p["team"] for p in players if p["id"] in hurt})}}


def _public_entry(row, slate_row, now) -> dict:
    return {"id": row["id"], "slate_id": row["slate_id"], "day": slate_row["day"],
            "display_name": row["display_name"], "picks": json.loads(row["picks"]), "revision": row["revision"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
            "entries_closed": now >= _parse(slate_row["first_lock"]),
            "account_linked": row["account_id"] is not None}


def save_entry(connection, day: date, owner: str, picks, *, now: datetime, display_name: str | None = None) -> dict:
    """Create the device's lineup (before first tip) or late-swap it (players not yet tipped)."""
    ensure_schema(connection)
    if not isinstance(picks, dict):
        raise EntryError("picks must map each slot to a player id")
    row = build_slate(connection, day, now)
    if row is None:
        raise EntryError(f"No NBA contest for {day.isoformat()}", 404, "no_slate")
    slate = slate_rules(connection, row)
    blocked = _blocked(injuries(connection, day))
    if connection.in_transaction:
        connection.commit()
    connection.execute("BEGIN IMMEDIATE")
    try:
        existing = connection.execute("SELECT * FROM nba_dfs_entries WHERE slate_id=? AND owner_key=?",
                                      (row["id"], owner)).fetchone()
        previous = json.loads(existing["picks"]) if existing else None
        try:
            clean = slate.validate_save(picks, previous, now, blocked)
        except nba_dfs.RuleError as exc:
            raise EntryError(str(exc), 423 if exc.code in _LOCK_CODES else 422, exc.code) from exc
        text = json.dumps(clean)
        if existing is None:
            entry_id, revision = secrets.token_hex(8), 1
            connection.execute("INSERT INTO nba_dfs_entries VALUES (?,?,?,?,?,?,?,?,?)",
                               (entry_id, row["id"], owner, None, _clean_name(display_name, owner), text, 1,
                                _iso(now), _iso(now)))
        else:
            entry_id, revision = existing["id"], existing["revision"] + 1
            name = _clean_name(display_name, owner) if display_name else existing["display_name"]
            connection.execute("UPDATE nba_dfs_entries SET picks=?, display_name=?, revision=?, updated_at=? WHERE id=?",
                               (text, name, revision, _iso(now), entry_id))
        connection.execute("INSERT INTO nba_dfs_entry_history VALUES (?,?,?,?)", (entry_id, revision, text, _iso(now)))
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    entry = connection.execute("SELECT * FROM nba_dfs_entries WHERE id=?", (entry_id,)).fetchone()
    return _public_entry(entry, row, now)


def get_entry(connection, day: date, owner: str, now: datetime) -> dict | None:
    row = stored_slate(connection, day)
    if row is None:
        return None
    entry = connection.execute("SELECT * FROM nba_dfs_entries WHERE slate_id=? AND owner_key=?",
                               (row["id"], owner)).fetchone()
    return _public_entry(entry, row, now) if entry else None


def attach_account(connection, owner: str, account_id: str) -> int:
    ensure_schema(connection)
    if not account_id or not str(account_id).strip():
        raise EntryError("account id required")
    cur = connection.execute(
        "UPDATE nba_dfs_entries SET account_id=? WHERE owner_key=? AND (account_id IS NULL OR account_id=?)",
        (account_id, owner, account_id))
    connection.commit()
    return cur.rowcount


# --- scoring views ----------------------------------------------------------------------------------

def _board(connection, row, now):
    slate = slate_rules(connection, row)
    entries = _entries(connection, row["id"])
    obs = stats.observations(connection, [g.id for g in slate.games], now)
    standings = nba_dfs.leaderboard(slate, {e["id"]: json.loads(e["picks"]) for e in entries}, obs,
                                    now=now, max_live_age=MAX_LIVE_AGE)
    return slate, entries, standings


def _pts(hundredths):
    return None if hundredths is None else round(hundredths / 100, 2)


_LABEL = {"final": "Final", "dnp": "Did not play", "live": "Live", "scheduled": "Not started",
          "delayed": "Delayed", "stale": "Live stats are late", "missing_stats": "Stats missing",
          "unknown": "No stats yet", "postponed": "Postponed", "suspended": "Suspended", "void": "Void"}


def live_entry(connection, day: date, owner: str, now: datetime) -> dict:
    """The device's lineup scored now, DraftKings-style: per slot the player, game, stat line, FPTS."""
    ensure_schema(connection)
    row = stored_slate(connection, day)
    if row is None:
        raise EntryError(f"No NBA contest for {day.isoformat()}", 404, "no_slate")
    entry = connection.execute("SELECT * FROM nba_dfs_entries WHERE slate_id=? AND owner_key=?",
                               (row["id"], owner)).fetchone()
    if entry is None:
        raise EntryError("You have no lineup for this slate", 404, "no_entry")
    slate, entries, standings = _board(connection, row, now)
    mine = next(s for s in standings if s.entry_id == entry["id"])
    players = _players(connection, row["id"])
    games = _game_states(connection, row, now)
    lines = stats.player_lines(connection, list(games), [c.player_id for c in mine.score.contributions], now)
    hurt = injuries(connection, day)
    drafted = _drafted(entries) if now >= _parse(row["first_lock"]) else {}
    slots, salary = [], 0
    for c in mine.score.contributions:
        p = players[c.player_id]
        salary += p["salary"]
        line = lines.get((c.player_id, c.game_id))
        g = games[c.game_id]
        reason = line["dnp_reason"] if line is not None and line["dnp_reason"] else None
        if c.state == "live" and line is not None and not line["entered"]:
            # ESPN lists every bench player as COACH'S DECISION until they check in; it only means that at the final.
            reason = "not_entered" if reason in (None, "COACH'S DECISION") else reason
        injury = _injury_view(hurt.get(c.player_id))
        slots.append({"slot": c.slot, "player_id": c.player_id, "name": p["name"], "team": p["team"],
                      "opponent": p["opponent"], "home": bool(p["home"]),
                      "position_label": nba_dfs.position_label(json.loads(p["positions"])), "salary": p["salary"],
                      "game": g, "state": c.state, "label": _LABEL.get(c.state, c.state), "reason": reason,
                      "points": _pts(c.points), "stats": c.stats, "bonus": nba_dfs.bonus_label(c.stats or {}),
                      "minutes": line["minutes"] if line is not None else None,
                      "locked": g["locked"], "injury": injury,
                      "swap_suggested": bool(injury and injury["status"] == "Out" and not g["locked"]),
                      "drafted_pct": drafted.get(c.player_id)})
    return {"slate": slate_summary(connection, row, now, owner), "entry": _public_entry(entry, row, now),
            "points": _pts(mine.score.points), "complete": mine.score.complete, "final": mine.score.final,
            "rank": mine.rank, "entries": len(entries), "salary_used": salary,
            "salary_left": int(row["salary_cap"]) - salary,
            "players_left": sum(1 for s in slots if not s["locked"]),
            "players_live": _players_live(mine.score.contributions, _sitting_out(connection, row, now)),
            "slots": slots,
            "ranks_withheld": None if mine.rank is not None else _withheld(row, now)}


def _withheld(row, now):
    if now < _parse(row["first_lock"]):
        return "Ranks start at the first tip-off"
    return "Ranks are held until every started player's stats are in"


def leaderboard_view(connection, day: date, now: datetime, *, owner: str | None = None,
                     limit: int = 50, offset: int = 0) -> dict:
    ensure_schema(connection)
    row = stored_slate(connection, day)
    if row is None:
        raise EntryError(f"No NBA contest for {day.isoformat()}", 404, "no_slate")
    slate, entries, standings = _board(connection, row, now)
    by_id = {e["id"]: e for e in entries}
    mine = next((e["id"] for e in entries if owner and e["owner_key"] == owner), None)
    ranked = list(standings)
    if ranked and ranked[0].rank is not None:
        ranked.sort(key=lambda s: (s.rank, by_id[s.entry_id]["display_name"]))
    else:
        ranked.sort(key=lambda s: by_id[s.entry_id]["created_at"])

    sitting = _sitting_out(connection, row, now)

    def view(s):
        live = _players_live(s.score.contributions, sitting)
        left = sum(1 for c in s.score.contributions if c.state in {"scheduled", "delayed"})
        return {"entry_id": s.entry_id, "rank": s.rank, "name": by_id[s.entry_id]["display_name"],
                "points": _pts(s.score.points), "final": s.score.final, "you": s.entry_id == mine,
                "players_live": live, "players_left": left}

    results = connection.execute("SELECT MAX(revision), MAX(finalized_at) FROM nba_dfs_results WHERE slate_id=?",
                                 (row["id"],)).fetchone()
    return {"slate": slate_summary(connection, row, now, owner),
            "rows": [view(s) for s in ranked[offset:offset + limit]], "total": len(ranked),
            "offset": offset, "limit": limit, "you": next((view(s) for s in ranked if s.entry_id == mine), None),
            "ranks_withheld": None if (ranked and ranked[0].rank is not None) or not ranked else _withheld(row, now),
            "finalized": {"revision": results[0], "finalized_at": results[1]} if results[0] else None}


def my_contests(connection, owner: str, now: datetime) -> dict:
    """The device's entries, DraftKings-style: Upcoming, Live and Completed."""
    ensure_schema(connection)
    out = {"upcoming": [], "live": [], "completed": [], "as_of": _iso(now)}
    for e in connection.execute(
            """SELECT e.*, s.day FROM nba_dfs_entries e JOIN nba_dfs_slates s ON s.id = e.slate_id
                WHERE e.owner_key=? ORDER BY s.day DESC""", (owner,)).fetchall():
        row = connection.execute("SELECT * FROM nba_dfs_slates WHERE id=?", (e["slate_id"],)).fetchone()
        summary = slate_summary(connection, row, now, owner)
        item = {"slate_id": row["id"], "day": row["day"], "first_lock": row["first_lock"],
                "games": len(summary["games"]), "entries": summary["entries"], "entry_id": e["id"]}
        if summary["state"] == "open":
            out["upcoming"].append(item)
            continue
        _, entries, standings = _board(connection, row, now)
        mine = next(s for s in standings if s.entry_id == e["id"])
        item.update({"points": _pts(mine.score.points), "rank": mine.rank,
                     "players_left": sum(1 for c in mine.score.contributions if c.state in {"scheduled", "delayed"}),
                     "players_live": _players_live(mine.score.contributions, _sitting_out(connection, row, now))})
        out["completed" if summary["state"] == "final" else "live"].append(item)
    return out


def is_finalized(connection, slate_id: str) -> bool:
    return connection.execute("SELECT 1 FROM nba_dfs_results WHERE slate_id=? LIMIT 1", (slate_id,)).fetchone() is not None


def finalize(connection, day: date, now: datetime) -> dict:
    """Store final standings once every game is final and every entry scored; a changed total later
    (a stat correction) stores a new revision and keeps the previous one."""
    ensure_schema(connection)
    row = stored_slate(connection, day)
    if row is None:
        return {"status": "no_slate"}
    slate, entries, standings = _board(connection, row, now)
    if not standings:
        return {"status": "no_entries"}
    status = stats.game_status(connection, [g.id for g in slate.games], now)
    if not all(g.id in status and status[g.id]["state"] in {"final", "void"} for g in slate.games):
        return {"status": "not_final"}
    if not all(s.score.final and s.rank is not None for s in standings):
        return {"status": "incomplete"}
    table = [{"entry_id": s.entry_id, "rank": s.rank, "points_hundredths": s.score.points} for s in standings]
    previous = connection.execute(
        "SELECT standings, revision FROM nba_dfs_result_history WHERE slate_id=? ORDER BY revision DESC LIMIT 1",
        (row["id"],)).fetchone()
    if previous is not None and json.loads(previous["standings"]) == table:
        return {"status": "unchanged", "revision": previous["revision"]}
    revision = previous["revision"] + 1 if previous else 1
    reason = "first_final" if previous is None else "stat_correction"
    connection.execute("INSERT INTO nba_dfs_result_history VALUES (?,?,?,?,?)",
                       (row["id"], revision, _iso(now), reason, json.dumps(table)))
    connection.execute("DELETE FROM nba_dfs_results WHERE slate_id=?", (row["id"],))
    connection.executemany("INSERT INTO nba_dfs_results VALUES (?,?,?,?,?,?)",
                           [(row["id"], r["entry_id"], r["rank"], r["points_hundredths"], revision, _iso(now))
                            for r in table])
    connection.commit()
    return {"status": "finalized", "revision": revision, "reason": reason, "entries": len(table)}
