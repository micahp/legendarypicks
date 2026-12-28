"""Game stories: the preview before kickoff and the recap after it.

Lifted out of `_core.py`, the last and largest of its unrelated concerns. Owns
`generate_game_story`, the staleness rule that decides a preview has outlived
the game it previews, and the background kicker that writes them.

Like `core_snapshots`, everything it needs from `_core` is imported INSIDE the
function that uses it. `_core.DB` and `_core._db` are patch targets in seven
test files, and a module-level binding would capture the real objects once at
import and make those patches silently ineffective here. A call-time lookup
resolves through `_core`'s namespace on every call, so patches apply and no
import cycle forms — `_core` imports this module, not the other way round.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import threading as _threading
from contextlib import closing

import espn_client as espn
import postgame_runtime
# The 08-12 split moved the prop-form block here and left these two behind in
# core_markets. `routers/props.py` still reached them through `from _core import *`,
# so nothing raised until a code path that ran outside a request did — the recap
# sweep, which then crashed on its first MLB game every three hours for two days.
# core_markets imports nothing, so this is a leaf import and cannot cycle.
from core_markets import _MARKET_STAT_KEY, _base_market


def _db():
    """`_core._db`, resolved at call time so test patches are honoured."""
    from _core import _db as _core_db
    return _core_db()


def _deepseek_chat(*args, **kwargs):
    """`_core._deepseek_chat`, resolved at call time for the same reason."""
    from _core import _deepseek_chat as _chat
    return _chat(*args, **kwargs)


_TIMESTAMP_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}")
_STORY_EVIDENCE_REFRESH_SECONDS = 45


def _story_evidence_refresh_due(last_checked_at, now=None) -> bool:
    if not last_checked_at:
        return True
    try:
        checked = dt.datetime.fromisoformat(str(last_checked_at).replace("Z", "+00:00"))
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=dt.timezone.utc)
        current = now or dt.datetime.now(dt.timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=dt.timezone.utc)
        return (current - checked).total_seconds() >= _STORY_EVIDENCE_REFRESH_SECONDS
    except (TypeError, ValueError, OverflowError):
        return True


def _story_is_stale_preview(generated_at, state, start_time) -> bool:
    """True when a cached story was written BEFORE kickoff and the game has since finished.

    A preview and a recap are different pieces of writing, and the cache could not tell
    them apart: the first story written for a game was final forever, so a game detail page
    kept previewing a match that ended hours ago. There is no column recording which kind a
    row holds, and there does not need to be — a story generated before the opening whistle
    is a preview by construction.

    Both sides are compared in UTC: generated_at is written by SQLite's datetime('now'),
    which is UTC, and ESPN's start time is a Zulu instant."""
    if (state or "").lower() != "post" or not generated_at or not start_time:
        return False
    try:
        written = str(generated_at).strip().replace("T", " ").rstrip("Z")[:16]
        kickoff = str(start_time).strip().replace("T", " ").rstrip("Z")[:16]
        # Both must actually look like timestamps. A lexical compare on anything else is
        # not a time comparison: "12345" sorts before "2026-08-10", which would call a
        # malformed row a stale preview and regenerate it on every single view.
        if not (_TIMESTAMP_PREFIX.match(written) and _TIMESTAMP_PREFIX.match(kickoff)):
            return False
        return written < kickoff
    except Exception:
        return False


_SEASON_YEAR = re.compile(r"\b(19|20)\d{2}\b")


def _season_year_from_name(name):
    m = _SEASON_YEAR.search(str(name or ""))
    return int(m.group(0)) if m else None


def _short_day(game_date):
    """'Aug 18' from a stored game_date, or '' when there is none."""
    if not game_date:
        return ""
    try:
        import datetime as _d
        return _d.date.fromisoformat(str(game_date)[:10]).strftime("%b %-d")
    except Exception:
        return ""


# What the standings row's `differential` field IS, per league, traced to its source.
#
# Every preview called it "run differential", whatever the sport (December 2026 review:
# Bills, Seahawks, Lakers and Capitals previews all did). The label was one string in the
# grounding, so the writer copied it. The number itself differs by source:
#   nfl, nba  our own stores (nfl_standings_store / nba_standings_store) compute
#             (points for - points against) / games played from final scores: a PER-GAME
#             point differential. Seattle's 7.64 = 107 / 14.
#   nhl       ESPN's standings `differential`: the SEASON TOTAL goal differential
#             (Carolina +66 over 36 games on 2026-12-25), not per game.
#   mlb       ESPN's season total run differential.
#   soccer    ESPN's season total goal differential.
# Any other league's field has no traced definition, so it is not stated at all.
_DIFFERENTIAL_UNITS = {
    "nfl": ("point differential", "per_game"),
    "nba": ("point differential", "per_game"),
    "nhl": ("goal differential", "total"),
    "mlb": ("run differential", "total"),
    "mls": ("goal differential", "total"),
    "epl": ("goal differential", "total"),
    "laliga": ("goal differential", "total"),
    "seriea": ("goal differential", "total"),
    "ligamx": ("goal differential", "total"),
    "nwsl": ("goal differential", "total"),
}


def _differential_fact(lg, value, games_played=None):
    """The standings differential as a sentence fragment with its sport's unit, sign and window.

    None when the league's field has no traced definition or the value is missing: an
    unexplained number is omitted rather than named."""
    unit = _DIFFERENTIAL_UNITS.get((lg or "").lower())
    if unit is None or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    label, window = unit
    if window == "per_game":
        return f"{label} {number:+.1f} per game this season"
    shown = f"{int(number):+d}" if number.is_integer() else f"{number:+.1f}"
    games = ""
    try:
        if games_played:
            games = f" over {int(games_played)} games"
    except (TypeError, ValueError):
        games = ""
    return f"{label} {shown} this season (season total{games})"


def _nfl_schedule_row(con, game_id):
    """The schedule row for an NFL game, found by its ESPN event id. None when the schedule does not know the game."""
    return con.execute(
        "SELECT home_team, away_team, season, game_type FROM nfl_schedule WHERE CAST(espn AS TEXT)=?",
        (str(game_id),)).fetchone()


def _nfl_stakes_now(con, game_id):
    """The NFL stakes lines for a game, from our schedule and standings alone: [] when nothing is certain yet, None
    when the schedule does not know the game (the caller then takes the full path, as it always did)."""
    row = _nfl_schedule_row(con, game_id)
    if row is None:
        return None
    if row["game_type"] != "REG":
        return []
    import nfl_standings_store as _nss
    try:
        table = _nss.read_standings(con, season=row["season"])
    except _nss.NFLStandingsError:
        return None
    if not table or all(r["games_played"] == 0 for r in table["teams"]):
        return []  # no games played: no record to state, so no stakes, as the full path would decide
    import stakes as _stakes
    return _stakes.for_matchup("nfl", row["home_team"], row["away_team"], row["season"])


def _nfl_recap_stakes(game_id, scores=None):
    """The stakes lines for a finished NFL game, each marked with whether this result caused it."""
    import stakes as _stakes
    with closing(_db()) as con:
        row = con.execute("SELECT home_team, away_team, gameday, season, game_type FROM nfl_schedule "
                          "WHERE CAST(espn AS TEXT)=?", (str(game_id),)).fetchone()
    if row is None or row["game_type"] != "REG":
        return []
    return _stakes.for_nfl_recap(row["home_team"], row["away_team"], row["gameday"], row["season"],
                                 scores)


def _nfl_standings_for_game(game_id):
    """The NFL standings for the game's season, read from our schedule (no ESPN request). Raises NFLStandingsError
    when the table cannot be trusted, which the caller treats as no records."""
    import nfl_standings_store as _nss
    with closing(_db()) as con:
        row = _nfl_schedule_row(con, game_id)
        season = row["season"] if row is not None else None
        table = _nss.read_standings(con, season=season)
    return table or {"season": season, "teams": []}


def _nba_standings_for_season(season):
    """The NBA standings for a season, read from our schedule (no ESPN request). Raises NBAStandingsError when the
    table cannot be trusted, which the caller treats as no records."""
    import nba_standings_store as _nbas
    with closing(_db()) as con:
        table = _nbas.read_standings(con, season=season)
    return table or {"season": season, "teams": []}


def _nba_facts_as_of(con):
    """The newest regular-season NBA final our schedule holds, as the time it was ingested; None while there is none.

    The NBA standings, and the stakes built on them, change only when a final lands. A story records the value it was
    written from, so it is current while the value is unchanged. A final that lands later changes the value."""
    from nba_standings_store import NOT_KNOCKOUT_SQL
    row = con.execute("SELECT MAX(ingested_at) FROM nba_schedule WHERE season_type='REG' AND status=3 "
                      f"AND {NOT_KNOCKOUT_SQL}").fetchone()
    return row[0] if row else None


def _nba_facts_as_of_now():
    with closing(_db()) as con:
        return _nba_facts_as_of(con)


def _game_start_instant(lg: str, game_id: str):
    """The game's own UTC instant, for callers that did not pass start_time.

    `game_result` does NOT carry a date (measured 2026-08-19: its keys are
    scores/state/winner and nothing else), which is why reading `gr["date"]`
    silently produced no date at all. The scoreboard row has one and two of the
    three callers pass it as `start_time`; the serving route in
    routers/game_extras does not, because it only has a league and a game id.

    The summary payload carries it at `header.competitions[0].date`, and
    `espn.summary` is already fetched for this game with a TTL, so this costs
    no request.
    """
    try:
        d = espn.summary(lg, game_id) or {}
        comps = ((d.get("header") or {}).get("competitions") or [{}])
        return (comps[0] or {}).get("date")
    except Exception:
        return None


def _game_season_year(lg: str, game_id: str):
    """The season this game belongs to, per the publisher — an int year or None.

    Read from the summary payload's header.season, NOT from start_time: an NFL
    game in January belongs to the prior season, and the calendar year of
    kickoff would call last season's logs stale. The summary was already fetched
    by game_result earlier in generate_game_story, so this is an in-memory hit.
    """
    try:
        d = espn.summary(lg, game_id)
        season = (d or {}).get("header", {}).get("season") or {}
        year = season.get("year")
        if isinstance(year, int):
            return year
        return _season_year_from_name(season.get("name"))
    except Exception:
        return None


def _game_season_type(lg: str, game_id: str):
    """The publisher's season type for this game: 1 preseason, 2 regular, 3 postseason.

    Same summary payload as _game_season_year (header.season.type), so no request."""
    try:
        season = ((espn.summary(lg, game_id) or {}).get("header") or {}).get("season") or {}
        value = season.get("type")
        return int(value) if value is not None else None
    except Exception:
        return None


_DETERMINISTIC_PREVIEW_LEAGUES = {"nba", "nfl"}


def _story_engine_game_context(lg: str, game_id: str, home: str | None, away: str | None,
                               state: str | None, start_time: str | None) -> dict:
    """Build engine inputs from the local schedule and captured scoreboard only."""
    with closing(_db()) as con:
        if lg == "nba":
            row = con.execute(
                "SELECT game_id,season,home_team,away_team,start_utc,game_date,ingested_at,source "
                "FROM nba_schedule "
                "WHERE CAST(game_id AS TEXT)=? OR CAST(espn AS TEXT)=? "
                "ORDER BY ingested_at DESC LIMIT 1", (str(game_id), str(game_id))).fetchone()
            start_from_schedule = row["start_utc"] if row else None
        else:
            row = con.execute(
                "SELECT game_id,season,home_team,away_team,gameday,ingested_at,source "
                "FROM nfl_schedule "
                "WHERE CAST(espn AS TEXT)=? OR CAST(game_id AS TEXT)=? "
                "ORDER BY ingested_at DESC LIMIT 1", (str(game_id), str(game_id))).fetchone()
            start_from_schedule = None

        snapshot = None
        local_start = start_time or start_from_schedule
        parsed_local_start = _parse_instant(local_start) if local_start else None
        local_home = home or (row["home_team"] if row else None)
        local_away = away or (row["away_team"] if row else None)
        need_snapshot = not (local_home and local_away and local_start) or lg == "nfl"
        if state is None and (parsed_local_start is None
                              or parsed_local_start <= dt.datetime.now(dt.timezone.utc)):
            need_snapshot = True
        if need_snapshot:
            table_exists = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='scoreboard_snapshots'"
            ).fetchone()
            if table_exists:
                snapshot = con.execute(
                    "SELECT state,start_time,payload,fetched_at FROM scoreboard_snapshots "
                    "WHERE LOWER(league)=? AND game_id=? ORDER BY fetched_at DESC LIMIT 1",
                    (lg, str(game_id)),
                ).fetchone()

    if row is None:
        raise RuntimeError(f"{lg} schedule has no row for event {game_id}")
    if home and row["home_team"] and str(home) != str(row["home_team"]):
        raise RuntimeError(f"{lg} home-team mismatch for event {game_id}")
    if away and row["away_team"] and str(away) != str(row["away_team"]):
        raise RuntimeError(f"{lg} away-team mismatch for event {game_id}")
    try:
        payload = json.loads(snapshot["payload"] or "{}") if snapshot else {}
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"invalid captured scoreboard payload for {lg} event {game_id}") from exc

    home = home or row["home_team"] or (payload.get("home") or {}).get("abbrev")
    away = away or row["away_team"] or (payload.get("away") or {}).get("abbrev")
    state = state or (snapshot["state"] if snapshot else None)
    start_time = start_time or start_from_schedule or (snapshot["start_time"] if snapshot else None)
    season = row["season"]
    if not home or not away:
        raise RuntimeError(f"{lg} schedule is missing team codes for event {game_id}")
    if season is None:
        raise RuntimeError(f"{lg} schedule is missing season for event {game_id}")
    if not start_time or "T" not in str(start_time):
        raise RuntimeError(f"{lg} event {game_id} has no captured kickoff instant")
    schedule_available = _iso_utc_capture(row["ingested_at"])
    if not schedule_available:
        raise RuntimeError(f"{lg} schedule has no valid capture time for event {game_id}")
    if lg == "nfl" and snapshot:
        captured_start = snapshot["start_time"]
        if start_time and _parse_instant(start_time) != _parse_instant(captured_start):
            start_available = "request_observation"
        else:
            start_available = _iso_utc_capture(snapshot["fetched_at"])
        if start_available != "request_observation" and not start_available:
            raise RuntimeError(f"{lg} scoreboard snapshot has no valid capture time for event {game_id}")
    elif lg == "nfl" and start_time:
        # The scoreboard fields passed by the live scoreboard warmer were observed
        # in this request. Runtime replaces this placeholder with its as-of cutoff.
        start_available = "request_observation"
    else:
        start_available = schedule_available
    if lg == "nba" and start_time and row["start_utc"] \
            and _parse_instant(start_time) != _parse_instant(row["start_utc"]):
        start_available = "request_observation"
    schedule_fact = {
        "id": f"{lg}_schedule:{row['game_id']}", "game_id": str(row["game_id"]),
        "available_at": schedule_available, "date": row["game_date"] if lg == "nba" else row["gameday"],
        "source": row["source"], "home": str(row["home_team"]), "away": str(row["away_team"]),
    }
    if lg == "nba":
        schedule_fact["start_utc"] = str(row["start_utc"])
    matchup_evidence = [schedule_fact]
    if start_available:
        matchup_evidence.append({
            "id": f"{lg}_kickoff:{game_id}:{start_time}", "game_id": str(game_id),
            "available_at": start_available, "start_utc": str(start_time),
            "source": "captured_scoreboard" if start_available != "request_observation" else "scoreboard_request",
        })
    return {"league": lg, "game_id": str(game_id), "season": int(season),
            "home": str(home), "away": str(away), "state": state,
            "start_utc": str(start_time), "matchup_evidence": matchup_evidence}


def _iso_utc_capture(value: str | None) -> str | None:
    parsed = _parse_instant(value) if value else None
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z") if parsed else None


def _deterministic_pregame_story(lg: str, game_id: str, refresh: bool, home: str | None,
                                 away: str | None, state: str | None,
                                 start_time: str | None) -> dict | None:
    """Use the CPU renderer for upcoming NBA and NFL previews, keeping its cache separate."""
    if lg not in _DETERMINISTIC_PREVIEW_LEAGUES or (state or "").lower() in {"in", "post"}:
        return None

    game = _story_engine_game_context(lg, game_id, home, away, state, start_time)
    if (game.get("state") or "").lower() in {"in", "post"}:
        return None
    parsed_start = _parse_instant(game["start_utc"])
    if parsed_start is None:
        raise RuntimeError(f"invalid kickoff instant for {lg} event {game_id}: {game['start_utc']}")
    now = dt.datetime.now(dt.timezone.utc)
    if parsed_start <= now:
        if (game.get("state") or "").lower() in {"pre", "scheduled"}:
            return {"league": lg, "game_id": str(game_id), "story": None, "cached": False,
                    "generator": "deterministic", "status": "kickoff_elapsed"}
        return {"league": lg, "game_id": str(game_id), "story": None, "cached": False,
                "generator": "deterministic", "status": "kickoff_elapsed_state_unknown"}
    if _too_early_for_preview(game["start_utc"], now=now):
        return {"league": lg, "game_id": str(game_id), "story": None, "cached": False,
                "generator": "deterministic", "status": "outside_preview_window"}

    as_of = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    from _core import DB
    from story_engine_runtime import generate_and_store_preview
    return generate_and_store_preview(DB, game, as_of=as_of, refresh=refresh)


def _deterministic_story_engine_enabled() -> bool:
    """Read the rollout setting at call time instead of capturing it during module import."""
    return os.environ.get("LP_DETERMINISTIC_STORY_ENGINE", "0").strip().lower() in {
        "1", "true", "yes", "on"}


def _deterministic_story_failure(lg: str, game_id: str, exc: Exception) -> dict:
    """Record deterministic failures and serve an existing cache without invoking a model."""
    cached_story = None
    cached_at = None
    try:
        from _core import DB
        from story_engine_runtime import get_cached_fallback, record_generation_failure
        record_generation_failure(DB, lg, game_id, exc)
        cached_story, cached_at = get_cached_fallback(DB, lg, game_id)
    except Exception as persistence_error:
        print(f"[story] deterministic failure record/cache lookup failed {lg} {game_id}: "
              f"{type(persistence_error).__name__}")
    print(f"[story] deterministic generation failed {lg} {game_id}: {type(exc).__name__}")
    return {"league": lg, "game_id": str(game_id), "story": cached_story,
            "cached": bool(cached_story), "cached_at": cached_at,
            "generator": "deterministic", "status": "failed"}


# A preview is written for the game a reader is about to watch, from facts that are true
# then. The first preview hook wrote one the moment a scoreboard showed the game: NBA
# 401902644 (Heat at Raptors, played in Quebec City, preseason, 2026-10-03) was written on 2026-08-17 from last
# season's final records and marked final forever. Nothing earlier than this is written,
# and a cached preview written earlier than this before its own tip is not served.
PREVIEW_HORIZON_HOURS = 48


def _parse_instant(value):
    import datetime as _d
    try:
        instant = _d.datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except Exception:
        return None
    return instant if instant.tzinfo else instant.replace(tzinfo=_d.timezone.utc)


def _too_early_for_preview(start_time, now=None) -> bool:
    """True when tip is more than PREVIEW_HORIZON_HOURS away. Unknown start: False."""
    import datetime as _d
    start = _parse_instant(start_time) if start_time else None
    if start is None:
        return False
    now = now or _d.datetime.now(_d.timezone.utc)
    return start - now > _d.timedelta(hours=PREVIEW_HORIZON_HOURS)


def _preview_written_too_early(generated_at, start_time) -> bool:
    """True when a cached story was written more than the horizon before this game's tip.

    generated_at is SQLite datetime('now'), UTC with no zone. Unknown either side: False."""
    import datetime as _d
    written = _parse_instant(str(generated_at or "").replace(" ", "T")) if generated_at else None
    start = _parse_instant(start_time) if start_time else None
    if written is None or start is None:
        return False
    return start - written > _d.timedelta(hours=PREVIEW_HORIZON_HOURS)


def _standings_out_of_season(standings_season, game_season) -> bool:
    """True when the published standings belong to another season than this game.

    Before a season's first game the standings document still serves last season (measured
    2026-08-17: NBA, MLB, NHL). Only True when both are known."""
    return (standings_season is not None and game_season is not None
            and standings_season != game_season)


def _no_games_played(rows) -> bool:
    """True when a standings table has rows and not one team has a win or a loss."""
    return bool(rows) and not any((r.get("wins") or 0) + (r.get("losses") or 0) for r in rows)


def _logs_predate_season(game_season, newest_log_season) -> bool:
    """True when a league's newest game log is older than the season a game is in.

    Only True when BOTH are known: an unknown game season or an unknown newest
    log must not suppress the form section on a guess.
    """
    return (game_season is not None and newest_log_season is not None
            and newest_log_season < game_season)


_PUBLISHED_RECORD = re.compile(r"^\d+-\d+(?:-\d+)?$")


def _nfl_preview_records(con, game_id):
    """Use the same captured pregame row as the featured prop."""
    from story_lead import load_game
    try:
        game = load_game(con, "nfl", game_id) or {}
    except (sqlite3.Error, TypeError, ValueError):
        return {}
    if game.get("state") not in ("pre", "scheduled") or game.get("completed"):
        return {}
    records = {}
    for key in ("away", "home"):
        side = game.get(key) or {}
        record = str(side.get("record") or "").strip()
        if side.get("abbrev") and _PUBLISHED_RECORD.fullmatch(record):
            records[side["abbrev"]] = record
    return records


def _preview_record(row, published):
    record = f"{row['wins']}-{row['losses']}"
    if row.get("ties"):
        record += f"-{row['ties']}"
    return published or record


def _drops_tie(text, records):
    for record in records.values():
        parts = record.split("-")
        if len(parts) == 3 and int(parts[2]) and "-".join(parts[:2]) not in records.values():
            if re.search(rf"(?<![\d-]){parts[0]}[-–]{parts[1]}(?!\d|[-–]\d)", text or ""):
                return True
    return False


def _finished_scoreboard_records(lg: str, game_id: str):
    """Published post-game records from the completed scoreboard row, keyed by abbrev.

    Standings are cached for 15 minutes and can still describe the pregame table
    immediately after a final. The game's scoreboard row is refreshed through the
    finish and publishes each side's record including that result.
    """
    with closing(_db()) as con:
        if not con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='scoreboard_snapshots'").fetchone():
            return {}
        row = con.execute(
            "SELECT state,payload FROM scoreboard_snapshots "
            "WHERE league=? AND game_id=? ORDER BY fetched_at DESC LIMIT 1",
            (lg.lower(), str(game_id)),
        ).fetchone()
    if not row or row["state"] != "post":
        return {}
    try:
        payload = (json.loads(row["payload"])
                   if isinstance(row["payload"], str) else row["payload"])
    except (TypeError, ValueError):
        return {}
    if not isinstance(payload, dict) or payload.get("completed") is not True:
        return {}
    records = {}
    for side in ("away", "home"):
        team = payload.get(side) or {}
        abbrev = str(team.get("abbrev") or "").strip()
        record = str(team.get("record") or "").strip()
        if abbrev and _PUBLISHED_RECORD.fullmatch(record):
            records[abbrev] = {
                "record": record,
                "name": team.get("name") or abbrev,
            }
    return records


def _result_sentence(scores: dict, winner, names: dict):
    """One plain sentence stating a two-sided result, from the scores and winner the writer is handed.

    None unless the winner is one of the two sides: a result nobody reported is not written down.
    `names` maps abbrev to the club's name; a side without one is written as its abbrev.
    """
    if len(scores) != 2 or any(v is None for v in scores.values()):
        return None
    show = lambda ab: names.get(ab) or ab
    fmt = lambda v: str(int(v)) if float(v).is_integer() else str(v)
    a, b = scores
    if not winner:
        return f"{show(a)} and {show(b)} drew {fmt(scores[a])}-{fmt(scores[b])}."
    if winner not in (a, b):
        return None
    if scores[a] == scores[b]:
        # A tie with a winner was decided another way (a shootout). The score alone does not say how.
        return None
    won, lost = (a, b) if winner == a else (b, a)
    return f"{show(won)} beat {show(lost)} {fmt(scores[won])}-{fmt(scores[lost])}."


# How long a preview's facts are trusted before they are rebuilt and compared again. The
# rebuild reads our database and ESPN documents that are already TTL-cached; the model is
# called only when the facts actually changed.
_EVIDENCE_RECHECK_SECONDS = int(os.environ.get("LP_STORY_EVIDENCE_RECHECK_SECONDS", "900"))


def _utc_now_sqlite() -> str:
    """UTC now in SQLite's datetime('now') shape, the format every generated_at row already has."""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _iso_z(value):
    """A stored UTC stamp ("2026-12-24 06:10:11") served with its offset, or None."""
    parsed = _parse_instant(str(value).replace(" ", "T")) if value else None
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ") if parsed else None


def _evidence_fingerprint(grounding: str) -> str:
    """Fingerprint of the facts a story is written from.

    The grounding is the complete set of claims the writer may use (records, differential,
    streaks, stakes, dated player form, matchup context, result). If any of them changes,
    the fingerprint changes and the story is rewritten as a whole, so its claims are always
    recomputed together. A timestamp is never part of it."""
    import hashlib
    return hashlib.sha256((grounding or "").encode("utf-8")).hexdigest()


def _evidence_recheck_due(checked_at, now=None) -> bool:
    if not checked_at:
        return True
    checked = _parse_instant(str(checked_at).replace(" ", "T"))
    if checked is None:
        return True
    now = now or dt.datetime.now(dt.timezone.utc)
    return (now - checked).total_seconds() >= _EVIDENCE_RECHECK_SECONDS


def _mark_evidence_checked(lg, game_id, facts_as_of=None):
    with closing(_db()) as con:
        con.execute("UPDATE game_story SET evidence_checked_at=?, evidence_stale=0, facts_as_of=? "
                    "WHERE league=? AND game_id=?", (_utc_now_sqlite(), facts_as_of, lg, game_id))
        con.commit()


def _ensure_pregame_table(con):
    con.execute("""CREATE TABLE IF NOT EXISTS game_story_pregame(
        league TEXT, game_id TEXT, story TEXT, generated_at TEXT, evidence_hash TEXT,
        grounding TEXT, PRIMARY KEY(league, game_id))""")


def pregame_story(lg: str, game_id: str):
    """The last preview written before kickoff, exactly as published, or None."""
    try:
        with closing(_db()) as con:
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='game_story_deterministic'").fetchone():
                preview = con.execute("SELECT story, generated_at FROM game_story_deterministic "
                                      "WHERE league=? AND game_id=?", (lg.lower(), str(game_id))).fetchone()
                start = _parse_instant(_snapshot_state(lg, game_id)[1])
                written = _parse_instant(preview["generated_at"]) if preview else None
                if preview and preview["story"] and written and start and written < start:
                    return {"story": preview["story"], "generated_at": _iso_z(preview["generated_at"])}
            row = con.execute("SELECT story, generated_at FROM game_story_pregame "
                              "WHERE league=? AND game_id=?", (lg.lower(), str(game_id))).fetchone()
    except sqlite3.OperationalError:
        return None
    if not row or not row["story"]:
        return None
    return {"story": row["story"], "generated_at": _iso_z(row["generated_at"])}


def _snapshot_state(lg: str, game_id: str):
    """(state, start_time) from the newest captured scoreboard row; (None, None) without one."""
    try:
        with closing(_db()) as con:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                               "AND name='scoreboard_snapshots'").fetchone():
                return None, None
            row = con.execute("SELECT state, start_time FROM scoreboard_snapshots "
                              "WHERE league=? AND game_id=? ORDER BY fetched_at DESC LIMIT 1",
                              (lg.lower(), str(game_id))).fetchone()
    except Exception:
        return None, None
    return (row["state"], row["start_time"]) if row else (None, None)


def _kicked_off(state, start_time, now=None) -> bool:
    """True once the game is live, or its start has passed and it is not known to be final."""
    st = (state or "").lower()
    if st == "in":
        return True
    if st in ("post", "pre", "scheduled"):
        # A published pre state past its start time is a delay, not a kickoff.
        return False
    start = _parse_instant(start_time) if start_time else None
    if start is None:
        return False
    return start <= (now or dt.datetime.now(dt.timezone.utc))


def _story_response(lg, game_id, story, cached, generated_at, phase, **extra) -> dict:
    out = {"league": lg, "game_id": str(game_id), "story": story, "cached": cached,
           "generated_at": _iso_z(generated_at), "phase": phase}
    out.update(extra)
    return out


def _withheld_response(lg, game_id, stale_generated_at) -> dict:
    """No story: the facts behind the stored one changed and it has not been rewritten yet."""
    return {"league": lg, "game_id": str(game_id), "story": None, "cached": False,
            "status": "withheld_stale", "withheld_generated_at": _iso_z(stale_generated_at)}


def _local_final(con, lg, game_id):
    data = postgame_runtime.serve(con, lg, str(game_id), _nfl_recap_stakes, _utc_now_sqlite())
    if not data:
        return _story_response(lg, game_id, None, False, None, "recap", status="unverified_final")
    return _story_response(lg, game_id, phase="recap", **data)


def generate_game_story(lg: str, game_id: str, refresh: bool = False,
                        home: str = None, away: str = None,
                        state: str = None, start_time: str = None) -> dict:
    """Generate or fetch a cached story for one game.

    Upcoming NBA and NFL games use the local deterministic story engine and its
    separate evidence-backed cache. NBA/NFL finals use local captures. Other leagues keep the
    existing story path. Shared by the /story endpoint and the pregeneration job.

    home/away (team abbrevs) let the pre-game path work: a scheduled game has no
    `scores` yet, so the team abbrevs come from the scoreboard instead.

    state/start_time come from the same scoreboard row and cost no extra request. They are
    what lets a preview be replaced by a recap once the game is final — without them the
    behaviour is exactly as before, so every existing caller keeps working."""
    lg = lg.lower()
    # Resolve the local scoreboard before either generator. A preview cache
    # or missing schedule row must never obscure a confirmed final.
    if state is None or start_time is None or lg in postgame_runtime.LEAGUES:
        snap_state, snap_start = _snapshot_state(lg, game_id)
        if lg in postgame_runtime.LEAGUES and any(
                (value or "").lower() in ("post", "final", "completed") for value in (snap_state, state)):
            state = "post"
        state = state or snap_state
        start_time = start_time or snap_start
    deterministic_enabled = _deterministic_story_engine_enabled()
    if (deterministic_enabled and lg in _DETERMINISTIC_PREVIEW_LEAGUES
            and (state or "").lower() not in {"in", "post"}):
        try:
            deterministic = _deterministic_pregame_story(
                lg, game_id, refresh, home, away, state, start_time)
        except Exception as exc:
            return _deterministic_story_failure(lg, game_id, exc)
        if deterministic is not None:
            return deterministic
    kicked_off = _kicked_off(state, start_time)
    preview_mode = (state or "").lower() != "post" and not kicked_off
    cached = None
    stale_preview = False
    with closing(_db()) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS game_story(
            league TEXT, game_id TEXT, story TEXT, generated_at TEXT, has_form INTEGER DEFAULT 0,
            PRIMARY KEY(league, game_id))""")
        cols = [c["name"] for c in con.execute("PRAGMA table_info(game_story)")]
        if "has_form" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN has_form INTEGER DEFAULT 0")
            con.commit()
        # has_stakes: story was written WITH the stakes context (stakes.py). A has_form story
        # from before the stakes engine is provisional the same way thin pre-form stories
        # were: regenerate once stakes are computable, then it's final.
        if "has_stakes" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN has_stakes INTEGER DEFAULT 0")
            con.commit()
        # form_suppressed: the form section was SKIPPED because the league's newest
        # player_game_logs season is older than this game's season (mls/ncaaf/nfl logs
        # stop at 2025). has_form stays 1 when matchup context is present, so the cache
        # would otherwise treat the story as final and it would never come back to pick
        # up the form it was denied the day the logs catch up. This flag is the reason
        # it is allowed — and required — to regenerate once.
        if "form_suppressed" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN form_suppressed INTEGER DEFAULT 0")
            con.commit()
        # facts_as_of: for an NBA story, the newest regular-season final it was written from (see _nba_facts_as_of).
        if "facts_as_of" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN facts_as_of TEXT")
            con.commit()
        # deterministic: the recap was written without a model (see _result_sentence). Final once written.
        if "deterministic" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN deterministic INTEGER DEFAULT 0")
            con.commit()
        if "story_phase" not in cols:
            con.execute("ALTER TABLE game_story ADD COLUMN story_phase TEXT")
            con.commit()
        # evidence_hash: fingerprint of the exact facts the story was written from (see
        # _evidence_fingerprint). evidence_checked_at: when those facts were last rebuilt and
        # compared. evidence_stale: the facts changed and a rewrite failed, so the old text is
        # withheld rather than served. generated_at only ever moves with the text.
        for column, ddl in (("evidence_hash", "TEXT"), ("evidence_checked_at", "TEXT"),
                            ("evidence_stale", "INTEGER DEFAULT 0")):
            if column not in cols:
                con.execute(f"ALTER TABLE game_story ADD COLUMN {column} {ddl}")
                con.commit()
        _ensure_pregame_table(con)
        if lg in postgame_runtime.LEAGUES and (state or "").lower() == "post":
            return _local_final(con, lg, game_id)
        preview_records = _nfl_preview_records(con, game_id) if lg == "nfl" and preview_mode else {}
        if not refresh:
            cached = con.execute(
                "SELECT story, has_form, has_stakes, form_suppressed, generated_at, facts_as_of, deterministic, story_phase, "
                "evidence_hash, evidence_checked_at, evidence_stale "
                "FROM game_story WHERE league=? AND game_id=?", (lg, game_id)).fetchone()
            if cached and kicked_off and (state or "").lower() != "post" and cached["story_phase"] != "recap":
                # The game has started. The pregame version is preserved as written; it is never
                # rewritten from live facts, which would turn a preview into a live blog.
                return _story_response(lg, game_id, cached["story"], True, cached["generated_at"],
                                       "preview", frozen=True)
            if cached and _drops_tie(cached["story"], preview_records):
                cached = None  # bypass even a fresh legacy preview that omitted a tie
            if (cached and preview_mode and not cached["deterministic"]
                    and not cached["form_suppressed"] and cached["evidence_hash"]
                    and not _evidence_recheck_due(cached["evidence_checked_at"])):
                # Checked against current facts within the recheck window.
                if cached["evidence_stale"]:
                    return _withheld_response(lg, game_id, cached["generated_at"])
                return _story_response(lg, game_id, cached["story"], True, cached["generated_at"],
                                       cached["story_phase"] or "preview")
            if cached and cached["deterministic"]:
                # Final: the result cannot change, and fetching the game again on every sweep is the
                # ESPN spend the fallback exists to stop.
                return {"league": lg, "game_id": game_id, "story": cached["story"], "cached": True}
            stale_preview = cached and (
                ((state or "").lower() == "post" and cached["story_phase"] == "preview")
                or _story_is_stale_preview(cached["generated_at"], state, start_time)
                or ((state or "").lower() != "post"
                    and _preview_written_too_early(cached["generated_at"], start_time)))
            if (cached and not preview_mode and cached["has_form"] and not cached["form_suppressed"]
                    and not stale_preview):
                import stakes as _stakes_mod
                # Final unless this league HAS a stakes model and the story predates it —
                # that one case regenerates once (below) and becomes final with has_stakes=1.
                if cached["has_stakes"] or lg not in _stakes_mod.SUPPORTED:
                    return {"league": lg, "game_id": game_id, "story": cached["story"], "cached": True}
                recap = (state or "").lower() == "post" or cached["story_phase"] == "recap"
                if lg == "nfl" and (_nfl_recap_stakes(game_id) if recap else _nfl_stakes_now(con, game_id)) == []:
                    # Nothing new since the story was written: no stakes are certain, the form is already in it.
                    return {"league": lg, "game_id": game_id, "story": cached["story"], "cached": True}
                if lg == "nba" and cached["facts_as_of"] == _nba_facts_as_of(con):
                    # No regular-season final has landed since this story was written, so the standings it was
                    # written from still stand. Nothing new to say, and no ESPN request.
                    return {"league": lg, "game_id": game_id, "story": cached["story"], "cached": True}

    try:
        gr = espn.game_result(lg, game_id)
        teams = list((gr.get("scores") or {}).keys())
    except Exception:
        gr, teams = {}, []
    if lg in postgame_runtime.LEAGUES and (gr.get("state") or "").lower() in ("post", "final", "completed"):
        with closing(_db()) as con:
            return _local_final(con, lg, game_id)
    # Pre-game fallback: a scheduled game has no scores yet — use the scoreboard's
    # home/away abbrevs so we can still write the preview when the game is discovered.
    if len(teams) != 2 and away and home:
        teams = [away, home]
    # A finished scoreless game (UFC, tennis walkover): the summary endpoint 404s for
    # these, so `gr` carries nothing and teams would be empty. The scoreboard snapshot
    # has both sides — use it, or the generator bails before ever grounding the result.
    if len(teams) != 2:
        try:
            from _core import _snapshot_result_info
            snap_teams = _snapshot_result_info(lg, game_id)
            if snap_teams and snap_teams.get("home_name") and snap_teams.get("away_name"):
                teams = [snap_teams["home_name"], snap_teams["away_name"]]
        except Exception:
            pass
    if len(teams) != 2:
        return {"league": lg, "game_id": game_id,
                "story": cached["story"] if cached else None, "cached": bool(cached)}
    _start = start_time or _game_start_instant(lg, game_id)
    finished_now = (state or gr.get("state") or "").lower() == "post"
    if not finished_now and (gr.get("state") or state or "pre").lower() == "pre" \
            and _too_early_for_preview(_start):
        # Too early to write a preview, and a cached one written too early is not served.
        keep = cached["story"] if cached and not stale_preview else None
        return {"league": lg, "game_id": game_id, "story": keep, "cached": bool(keep)}

    game_season = _game_season_year(lg, game_id)
    season_type = _game_season_type(lg, game_id)
    preseason = season_type == 1
    final_records = (_finished_scoreboard_records(lg, game_id)
                     if finished_now and not preseason else {})
    # Records, streak, last-10 and rank are only facts about THIS game if the standings are
    # from this game's season. Before the first game they are last season's.
    facts_as_of = None  # NBA only: read before the standings, so a final that lands during generation is not missed
    try:
        if lg == "nfl":
            standings = _nfl_standings_for_game(game_id)
        elif lg == "nba":
            facts_as_of = _nba_facts_as_of_now()
            standings = _nba_standings_for_season(game_season)
        else:
            standings = espn.team_strength_standings(lg)
        standings_season = standings.get("season")
        strength_rows = standings.get("teams") or []
    except Exception:
        standings_season, strength_rows = None, []
    # A rolled-over table where nobody has played is no record either. Measured 2026-10-02
    # 21:10 CDT: ESPN's NBA standings already served 2026-27 with all 30 teams 0-0, the
    # season check passed, and the "quality rank" handed over was a position among 30 ties:
    # the 401902644 preview called Miami "ranked seventh in the league to Toronto's 14th".
    # And a table we could not read is no record: ESPN answered 403 on 2026-10-02 22:00 CDT
    # and the writer was handed "None-None" for both clubs.
    records_stale = (not strength_rows
                     or _standings_out_of_season(standings_season, game_season)
                     or _no_games_played(strength_rows))
    smap = {} if records_stale else {r["abbrev"]: r for r in strength_rows if r.get("abbrev")}
    _rank = {} if records_stale else {r["abbrev"]: i + 1 for i, r in enumerate(strength_rows)}

    def facts(ab):
        if finished_now and not preseason:
            published = final_records.get(ab)
            if published:
                return (f"{published['name']} ({ab}): post-game record "
                        f"{published['record']}.")
            return f"{ab}: no published post-game record (do not cite one)."
        if records_stale:
            return f"{ab}: no games played yet this season (no record to cite)."
        if ab not in smap:
            return f"{ab}: no published record (do not cite one)."
        s = smap[ab]
        record = f"{s.get('wins')}-{s.get('losses')}"
        if lg == "nfl" and preview_mode and not preseason:
            canonical = _preview_record(s, preview_records.get(ab))
            preview_records[ab] = canonical
            if canonical != _preview_record(s, None):
                # Do not combine a scoreboard record with form from a different table.
                return f"{s.get('name', ab)} ({ab}): {canonical}."
            record = canonical
        rk = f", quality rank #{_rank[ab]} of {len(_rank)}" if ab in _rank else ""
        # ".500 winning percentage", not "0.5 win%". Measured 2026-08-19: two of
        # three runs turned `0.5 win%` into "leads the AL West by half a game",
        # a standings claim that is nowhere in the facts, and Liquid made the
        # same misread as "a +0.5 win percentage edge". A bare 0.5 beside a
        # division lead reads as games-back to anyone who knows the sport.
        wp = s.get("win_pct")
        try:
            wp = f"{float(wp):.3f}".lstrip("0")
        except (TypeError, ValueError):
            wp = str(wp)
        diff = _differential_fact(lg, s.get("differential"), s.get("games_played"))
        return (f"{s.get('name', ab)} ({ab}): {record}, "
                f"{wp} winning percentage, streak {s.get('streak')}, "
                f"last-10 {s.get('last10')}"
                f"{', ' + diff if diff else ''}{rk}")
    # THE DATE OF THIS GAME. Without it the writer has no anchor for "yesterday",
    # "Tuesday" or "the series opener", and a model with no date produces one
    # anyway: measured 2026-08-19, every candidate model named a weekday for the
    # last meeting and every one was wrong. The last-five results carry their own
    # dates now too (matchup_context._when), so relative language is checkable.
    # New York day, DST-aware, because that is how every game in the store is
    # bucketed and a UTC date is the previous evening in the US.
    when = ""
    story_date = None
    if _start:
        try:
            from espn_client.scoreboard import _ny_date
            import datetime as _d
            _m = _d.datetime.fromisoformat(str(_start).replace("Z", "+00:00"))
            story_date = _ny_date(_m)
            when = f" Date: {story_date.strftime('%A %b %-d, %Y')}."
        except Exception:
            when = ""
    grounding = (f"Matchup: {teams[0]} vs {teams[1]}. Game state: {gr.get('state')}.{when}\n"
                 f"{facts(teams[0])}\n{facts(teams[1])}")
    if preseason:
        grounding += ("\nPHASE: PRESEASON EXHIBITION. The result does not count toward the "
                      "standings and nothing is at stake in the table. Write it as an exhibition.")

    # Host city/venue was never in the grounding, so nothing stopped the writer from
    # guessing one out of its own knowledge of where a team is usually based. Reported
    # 2026-08-30: MLB 401816747 (Nationals home at Nationals Park, Washington -- ESPN's
    # own venue data) came back "Two also-rans meet in Miami", because the Marlins were
    # named first in `teams` and the model defaulted to "the team named first is playing
    # at home" -- true often enough in this league's writing to pass unnoticed, false
    # here since Washington was hosting. Ground it explicitly instead of leaving the
    # model to infer a location from team identity.
    host_abbrev = gr.get("home") or home
    if host_abbrev and host_abbrev in teams:
        grounding += f"\nHost: {host_abbrev} — this game is played at {host_abbrev}'s home venue."

    # THE RESULT. It was never in the grounding — `gr` carried scores and a winner and none
    # of it was passed on, so a finished game's facts said only "state: post". The soccer
    # recaps read fine because matchup_context's form line happens to include the scoreline;
    # MLB has no such line, so the Reds-Nationals recap opened on a prop and never said the
    # Nationals won 7-1. A recap that omits the score is not a recap.
    scores = gr.get("scores") or {}
    result = None  # the plain result sentence, the fallback recap when no model answers
    if scores and (gr.get("state") or "").lower() == "post":
        line = ", ".join(f"{ab} {int(v) if float(v).is_integer() else v}"
                         for ab, v in scores.items())
        winner = gr.get("winner")
        grounding += (f"\nFINAL SCORE: {line}."
                      + (f" {winner} won." if winner else " The game was drawn."))
        result = _result_sentence(scores, winner, {ab: rec["name"] for ab, rec in final_records.items()})
    # A finished game with NO score (UFC, tennis walkover) must still be grounded on
    # who won. `gr` carries no winner for these (UFC's summary endpoint 404s), so read
    # the scoreboard snapshot — the same payload the board already serves. Never leave
    # a finished game's result to the model to invent.
    if (not scores) and (state or gr.get("state") or "").lower() == "post":
        try:
            from _core import _snapshot_result_info
            snap = _snapshot_result_info(lg, game_id)
            if snap:
                winner_name = snap.get("winner_name") or snap.get("winner_abbrev")
                if snap.get("is_draw"):
                    grounding += "\nRESULT: The match was drawn."
                    result = "The match was drawn."
                elif winner_name:
                    detail = []
                    if snap.get("outcome_method"):
                        detail.append(snap["outcome_method"])
                        if snap.get("outcome_round"):
                            detail.append(f"R{snap['outcome_round']}")
                            if snap.get("outcome_clock"):
                                detail.append(snap["outcome_clock"])
                    elif snap.get("sets", {}).get("home") and snap.get("sets", {}).get("away"):
                        # Name each side's set line so the order cannot be misread:
                        # "Parks won sets 1-6, 6-4, 2-6" vs "Eala won 6-4..." — a bare
                        # "1-6 | 6-4 | 2-6" was read backwards by the model (measured
                        # 2026-08-20, the winner's first set became the loser's).
                        hn = snap.get("home_name") or "home"
                        an = snap.get("away_name") or "away"
                        hs = snap["sets"]["home"] or []
                        as_ = snap["sets"]["away"] or []
                        if len(hs) == len(as_):
                            sets_line = "; ".join(
                                f"{hn} {h}-{a} {an}" for h, a in zip(hs, as_))
                            detail.append(f"({sets_line})")
                    suffix = f" ({', '.join(detail)})" if detail else ""
                    grounding += f"\nRESULT: {winner_name} won{suffix}."
                    result = f"{winner_name} won{suffix}."
                elif snap.get("sets", {}).get("home") is not None:
                    # Sets present but no winner derivable (e.g. abandoned mid-match) —
                    # state the sets, not a guess.
                    grounding += "\nRESULT: sets " + " | ".join(
                        f"{h}-{a}" for h, a in zip(
                            snap["sets"]["home"] or [], snap["sets"]["away"] or [])) + "."
        except Exception:
            pass

    # Stakes: what each team is playing for in THIS game (stakes.py — certain facts only).
    is_recap = finished_now or (gr.get("state") or "").lower() == "post"
    try:
        import stakes as _stakes
        if preseason or records_stale:
            stakes_lines = []
        elif lg == "nfl" and is_recap:
            # Only a confirmed final is a result; the scoreboard can say "post" before the summary does.
            stakes_lines = _nfl_recap_stakes(
                game_id, scores if (gr.get("state") or "").lower() == "post" else None)
        else:
            stakes_lines = _stakes.for_matchup(lg, teams[0], teams[1],
                                               game_season if season_type == 2 else None)
    except Exception:
        stakes_lines = []
    if stakes_lines:
        heading = "What's at stake in this game:"
        if is_recap and lg == "nfl":
            heading = ("Where the teams stand after this game (say this game caused a line only where "
                       "the line says this result settled it):")
        elif is_recap and lg in ("mlb", "nba"):
            heading = ("Where the teams stand now (nothing here says this game caused it, so never "
                       "write that it did):")
        grounding += f"\n{heading}\n" + "\n".join(stakes_lines)

    # Player form, from the prop board first and then from our own game logs.
    #
    # The prop path stays because it is TARGETED: it surfaces the players whose markets we
    # actually price, which is what a reader of this product is looking at. But it was the
    # only path, and props exist for MLB, MLS, UFC and the World Cup — nowhere else. Every
    # NBA, NFL and NHL story was written with an empty form section while 232,669 player
    # game logs sat one table over. player_form reads those directly, keyed on the two
    # clubs, and states the season it read so an out-of-date league (MLS logs stop at 2025)
    # cannot be passed off as current.
    # The form section is only honest if the logs are from the season this game
    # is in. MLS logs stop at 2025 while 2026 games are being previewed; the
    # season label player_form adds was being stripped by the writer, so "last
    # five" from nine months ago read as current form (measured: game 761719,
    # "Kelvin Yeboah ... no goals in his last five matches" — those five are
    # 2025-09-14..2025-11-25). Suppress the whole section instead: a preview
    # with no form line is honest; one with last year's form presented as this
    # year's is not. The records and the matchup context are current and stay.
    with closing(_db()) as con:
        newest_log_season = con.execute(
            "SELECT MAX(season) FROM player_game_logs WHERE league=?", (lg,)).fetchone()[0]
    logs_stale = _logs_predate_season(game_season, newest_log_season)

    form_lines, seen = [], set()
    if not logs_stale:
        with closing(_db()) as con:
            prs = con.execute(
                """SELECT pl.id, pl.name, p.market, COUNT(*) c FROM props p
                  JOIN prop_games g ON g.id = p.game_id JOIN players pl ON pl.id = p.player_id
                  WHERE g.espn_event_id = ? GROUP BY pl.id, p.market ORDER BY c DESC""",
                (str(game_id),)).fetchall()
            for r in prs:
                if r["id"] in seen or len(form_lines) >= 8:
                    continue
                sk = _MARKET_STAT_KEY.get(lg, {}).get(_base_market(r["market"]))
                if not sk:
                    continue
                logs = con.execute(
                    """SELECT stats, game_date FROM player_game_logs WHERE player_id=?
                       ORDER BY COALESCE(game_date,'') DESC, CAST(game_no AS INTEGER) DESC LIMIT 5""",
                    (r["id"],)).fetchall()
                # `sk` is a stat key OR a list of them: two MLB markets are compound
                # ("total_hits,_runs_and_rbis" -> ["H","R","RBI"]). The chart path in
                # routers/props.py already reads both shapes; this one assumed a string
                # and raised `unhashable type: 'list'` the moment it saw a compound —
                # which is every MLB slate, so no story ever got past this line.
                # Same rule as the chart, deliberately: sum the keys treating a missing
                # one as 0, and keep the game only if at least one key was published.
                vals = []
                for x in logs:
                    st = json.loads(x["stats"])
                    if isinstance(sk, list):
                        if any(st.get(k) is not None for k in sk):
                            vals.append((_short_day(x["game_date"]),
                                         sum(st.get(k) or 0 for k in sk)))
                    else:
                        if st.get(sk) is not None:
                            vals.append((_short_day(x["game_date"]), st[sk]))
                if len(vals) >= 3:
                    # DATED, not a bare array. A list of five numbers under the heading
                    # "most recent first" was read BACKWARDS by every model tested
                    # (2026-08-19): Mike Trout's combined H+R+RBI ran
                    # [0, 0, 1, 1, 5] newest-first, and three different models called the
                    # 5 "his last game" when it was five games ago. Sports game logs are
                    # universally printed oldest-first, so the label loses to the
                    # convention. That inverts hot and cold streaks, which is the single
                    # claim these stories lead with.
                    shown = ", ".join(f"{d} {v}" if d else str(v) for d, v in vals)
                    form_lines.append(
                        f"{r['name']} — last 5 {_base_market(r['market'])}: {shown}")
                    seen.add(r["id"])

            if len(form_lines) < 6:
                try:
                    import player_form as _pform
                    for line in _pform.lines(lg, teams, con=con, as_of=story_date):
                        if len(form_lines) >= 6:
                            break
                        form_lines.append(line)
                except Exception:
                    pass
    if form_lines:
        grounding += "\nRecent player form (each value is dated; newest first):\n" + "\n".join(form_lines)

    # Matchup context: team form, who is producing, and — for a tournament that pairs two
    # leagues — how those leagues are faring against each other. All of it read off the
    # summary payload this game already fetches. Soccer has no props, so form_lines above
    # is always empty there and a Leagues Cup story was being written from strength ranks
    # alone: "#7 in the 36-team table" instead of "Santos have lost five straight".
    try:
        import matchup_context as _mctx
        context_lines = _mctx.context_lines(
            lg, game_id, state=state or gr.get("state"), current_season=not records_stale)
    except Exception:
        context_lines = []
    if context_lines:
        grounding += "\nMatchup context:\n" + "\n".join(context_lines)

    # Settled props are NOT given to the recap writer.
    #
    # They were, briefly, and the rendered page settled the question. The Reds-Nationals
    # recap came out as "CJ Abrams's 0 total bases cashed the under on his 1.5 total bases
    # line, as the Nationals, riding a three-game win streak, faced the Reds" — three prop
    # outcomes and not one mention of the 7-1 result. Handing a writer the most specific
    # numbers in the pile makes it write about them, and a prop is never the biggest thing
    # that happened in a game.
    #
    # The panel below the recap now carries every settled line with its actual value, which
    # is a better home for it: complete rather than a sampled three, and it cannot crowd out
    # the score. Re-enabling is one flag if the recap ever earns it back.
    RECAP_MENTIONS_PROPS = False
    settled_lines = []
    if RECAP_MENTIONS_PROPS and (
            (state or "").lower() == "post" or (gr.get("state") or "").lower() == "post"):
        try:
            with closing(_db()) as con:
                for r in con.execute(
                        """SELECT pl.name, p.market, p.line, p.side, r.actual_value, r.hit
                           FROM props p
                           JOIN prop_games pg ON pg.id = p.game_id
                           JOIN players pl ON pl.id = p.player_id
                           JOIN prop_results r ON r.prop_id = p.id
                           WHERE pg.espn_event_id = ? AND r.hit IS NOT NULL
                           GROUP BY pl.id, p.market, p.side
                           ORDER BY r.hit DESC LIMIT 6""", (str(game_id),)):
                    verdict = "HIT" if r["hit"] else "missed"
                    settled_lines.append(
                        f"{r['name']} {_base_market(r['market'])} {r['side']} {r['line']}: "
                        f"actual {r['actual_value']} — {verdict}.")
        except Exception:
            settled_lines = []
    if settled_lines:
        grounding += ("\nHow our published props landed in this game (state these exactly as "
                      "given; never round or restate a line):\n" + "\n".join(settled_lines))

    # Regenerate a cached story ONLY when genuinely new context arrived since it was written
    # (form for a pre-form story, stakes for a pre-stakes story). Otherwise keep it — never
    # burn an LLM call re-writing the same blurb, and never loop when a source is down.
    evidence_hash = _evidence_fingerprint(grounding)
    evidence_changed = False
    if cached and preview_mode and not stale_preview:
        if cached["evidence_hash"] == evidence_hash:
            # Same facts as the text was written from: the text stands. Record the check
            # only; generated_at stays, because nothing in the story changed.
            _mark_evidence_checked(lg, game_id, facts_as_of if lg == "nba" else cached["facts_as_of"])
            return _story_response(lg, game_id, cached["story"], True, cached["generated_at"], "preview")
        # The facts moved (a final landed, a stat was corrected, a line moved, a player was
        # ruled out), or the row predates fingerprints. Every claim is rewritten together.
        evidence_changed = True
    elif cached:
        new_form = ((bool(form_lines or context_lines) and not cached["has_form"])
                    # A suppressed-form story is deliberately not final: the moment the
                    # logs catch up to the game's season it regenerates once and takes
                    # the form it was denied, then becomes final with form_suppressed=0.
                    or (bool(form_lines) and cached["form_suppressed"]))
        new_stakes = bool(stakes_lines) and not cached["has_stakes"]
        if not new_form and not new_stakes and not stale_preview:
            if lg == "nba":
                # Record the facts this check was made from, so the next request is answered from the cache.
                with closing(_db()) as wcon:
                    wcon.execute("UPDATE game_story SET facts_as_of=? WHERE league=? AND game_id=?",
                                 (facts_as_of, lg, game_id))
                    wcon.commit()
            return _story_response(lg, game_id, cached["story"], True, cached["generated_at"],
                                   cached["story_phase"] or ("recap" if finished_now else "preview"))

    # Nothing to write from. With no record, form or stakes (a preseason opener before any
    # game is played) the only facts are the matchup, the date and the phase, and the writer
    # said exactly that: 401902644 came back "there is no factual basis for a preview of this
    # matchup". No preview is honest; a paragraph about having nothing to say is not. A
    # stored story for such a game was written from facts that are no longer given, so it
    # goes too, and the page shows nothing.
    finished_game = (state or "").lower() == "post" or (gr.get("state") or "").lower() == "post"
    if records_stale and not form_lines and not stakes_lines and not finished_game:
        with closing(_db()) as con:
            con.execute("DELETE FROM game_story WHERE league=? AND game_id=?", (lg, game_id))
            con.commit()
        return {"league": lg, "game_id": game_id, "story": None, "cached": False}

    # A finished game gets a recap, not a preview. Without this the writer keeps setting up
    # a match whose result is sitting in the facts it was handed — "Chicago look to advance"
    # under a scoreline that says they already did.
    finished = (state or "").lower() == "post" or (gr.get("state") or "").lower() == "post"
    opening = ("You are a sharp sports writer. This game is OVER — write the recap, in past "
               "tense, using ONLY the facts given. The FINAL SCORE and who won come first; "
               "a recap that does not say who won is not a recap. Then what decided it and "
               "what it changed. "
               if finished else
               "You are a sharp sports writer. Set up this matchup using ONLY the facts given. ")
    system = (opening +
              "Lead priority: (1) "
              + ("a standings line this result settled" if finished else "what's at stake in this game") +
              ", (2) a player or team on a clear "
              "hot or cold run, (3) record/quality context, including where these two clubs "
              "sit in the competition. Name the players the facts name. A fact marked "
              "BACKGROUND is true of every game in the competition — it is scenery, not the "
              "story, and belongs in this card only if this game is what changed it. Be "
              "specific with numbers, but NEVER "
              "state the same stat twice in different units, and never pad — if the facts are "
              "thin, one sharp sentence beats four generic ones. 1-4 sentences. Do NOT invent "
              "injuries, trades, lineup news, or a host city/venue — only the Host fact (if "
              "given) says who is playing at home; never assume it from a team's usual city. "
              "No clichés, no hype, plain confident tone.")
    if any(r.count("-") == 2 for r in preview_records.values()):
        system += " Keep all three parts of a win-loss-tie record, including ties."
    story = _deepseek_chat(system, grounding)
    if story and _drops_tie(story, preview_records):
        story = None
    if story and lg != "mlb" and "run differential" in story.lower():
        # Runs are baseball's unit. The grounding no longer says it, so a story that does was
        # not written from the facts given; it is discarded, never published.
        print(f"[story] discarded {lg} {game_id}: wrote 'run differential' outside baseball")
        story = None
    deterministic = False
    if not story and finished and result and (not cached or stale_preview):
        # No model answered. A finished game with no story gets the result sentence rather than
        # nothing, and a preview that now predates the final is replaced by it. A stored recap
        # is never overwritten by this: when the model fails it is kept, as before.
        story = result
        deterministic = True
    written_at = None
    if story:
        written_at = _utc_now_sqlite()
        with closing(_db()) as con:
            con.execute("INSERT OR REPLACE INTO game_story(league, game_id, story, generated_at, has_form, has_stakes, "
                        "form_suppressed, facts_as_of, deterministic, story_phase, evidence_hash, "
                        "evidence_checked_at, evidence_stale) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0)",
                        (lg, game_id, story, written_at, 1 if (form_lines or context_lines) else 0,
                         1 if stakes_lines else 0, 1 if logs_stale else 0, facts_as_of,
                         1 if deterministic else 0, "recap" if finished else "preview",
                         evidence_hash, written_at))
            if not finished and not _kicked_off(state, _start):
                # The pregame version, kept as written once the game starts: a shared claim
                # must still be checkable after the preview gives way to a recap.
                _ensure_pregame_table(con)
                con.execute("INSERT OR REPLACE INTO game_story_pregame(league, game_id, story, generated_at, "
                            "evidence_hash, grounding) VALUES (?,?,?,?,?,?)",
                            (lg, game_id, story, written_at, evidence_hash, grounding))
            con.commit()
    elif cached and evidence_changed:
        # The facts behind the cached preview changed and it could not be rewritten. Serving it
        # would publish claims we know are out of date, so it is withheld until a rewrite lands.
        with closing(_db()) as con:
            con.execute("UPDATE game_story SET evidence_stale=1, evidence_checked_at=? "
                        "WHERE league=? AND game_id=?", (_utc_now_sqlite(), lg, game_id))
            con.commit()
        return _withheld_response(lg, game_id, cached["generated_at"])
    elif cached:
        # generation failed this time — keep the previous story rather than blanking it
        return _story_response(lg, game_id, cached["story"], True, cached["generated_at"],
                               cached["story_phase"] or ("recap" if finished else "preview"))
    return _story_response(lg, game_id, story, False, written_at,
                           "recap" if finished else "preview",
                           has_form=bool(form_lines or context_lines))


import threading as _threading
_story_inflight: set = set()
_story_lock = _threading.Lock()
_MAX_STORY_WORKERS = 3
_story_sema = _threading.Semaphore(_MAX_STORY_WORKERS)

def kick_game_stories(lg: str, games: list, *, refresh_evidence: bool = False):
    """Fire-and-forget: when a league scoreboard is fetched, warm the preview cache
    for any games we don't have a story for yet. Each generation runs in a daemon
    thread (bounded by a semaphore) so the /games response returns immediately and the
    preview is ready — or generating — by the time the user opens the game.

    This is the 'write the preview whenever we find out about the game' hook: games are
    lazy-loaded via /api/{league}/games, so that fetch is exactly when we find out.
    Scoreboard ingestion can set `refresh_evidence=True` to recheck cached NBA/NFL
    previews. The runtime writes a new scored revision only when the evidence hash changes."""
    lg = lg.lower()
    ids = [(str(g.get("game_id")), (g.get("home") or {}).get("abbrev"),
            (g.get("away") or {}).get("abbrev"), g.get("state"), g.get("date"))
           for g in (games or []) if g.get("game_id")]
    if not ids:
        return
    gid_list = [i[0] for i in ids]
    legacy_preview = set()
    legacy_checked = {}
    deterministic_cached = {}
    final_checked = set()
    deterministic_checked = {}
    deterministic_failure_checked = {}
    try:
        with closing(_db()) as con:
            con.execute("""CREATE TABLE IF NOT EXISTS game_story(
                league TEXT, game_id TEXT, story TEXT, generated_at TEXT,
                PRIMARY KEY(league, game_id))""")
            qs = ",".join("?" * len(gid_list))
            cached = {r[0]: r[1] for r in con.execute(
                f"SELECT game_id, generated_at FROM game_story WHERE league=? AND game_id IN ({qs})",
                [lg] + gid_list)}
            story_cols = {r[1] for r in con.execute("PRAGMA table_info(game_story)")}
            if lg in postgame_runtime.LEAGUES and {"story_phase", "deterministic", "evidence_hash"} <= story_cols:
                final_checked = {r[0] for r in con.execute(
                    f"SELECT game_id FROM game_story WHERE league=? AND game_id IN ({qs}) "
                    "AND deterministic=1 AND story_phase='recap' AND evidence_hash IS NOT NULL",
                    [lg] + gid_list)}
            if "story_phase" in story_cols:
                legacy_preview = {r[0] for r in con.execute(
                    f"SELECT game_id FROM game_story WHERE league=? AND game_id IN ({qs}) AND story_phase='preview'",
                    [lg] + gid_list)}
            if "evidence_checked_at" in story_cols:
                legacy_checked = {r[0]: r[1] for r in con.execute(
                    f"SELECT game_id, evidence_checked_at FROM game_story WHERE league=? AND game_id IN ({qs})",
                    [lg] + gid_list)}
            if lg in _DETERMINISTIC_PREVIEW_LEAGUES:
                try:
                    columns = {r[1] for r in con.execute(
                        "PRAGMA table_info(game_story_deterministic)")}
                    checked_column = "last_checked_at" if "last_checked_at" in columns else "''"
                    rows = con.execute(
                        f"SELECT game_id, generated_at, {checked_column} "
                        f"FROM game_story_deterministic WHERE league=? AND game_id IN ({qs})",
                        [lg] + gid_list,
                    )
                    for row in rows:
                        deterministic_cached[row[0]] = row[1]
                        deterministic_checked[row[0]] = row[2]
                except sqlite3.OperationalError as exc:
                    if "no such table" not in str(exc).lower():
                        raise
                cooldown_table = con.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='game_story_deterministic_failure_cooldowns'"
                ).fetchone()
                if cooldown_table:
                    failed_rows = con.execute(
                        "SELECT game_id,last_failed_at "
                        "FROM game_story_deterministic_failure_cooldowns "
                        f"WHERE league=? AND game_id IN ({qs})",
                        [lg] + gid_list,
                    )
                    deterministic_failure_checked.update(
                        (row[0], row[1]) for row in failed_rows)
    except Exception:
        cached = {}
    if (refresh_evidence and lg in _DETERMINISTIC_PREVIEW_LEAGUES
            and _deterministic_story_engine_enabled()):
        # Start with never-checked and oldest-checked games so a large slate can
        # progress across scoreboard polls despite the bounded worker count.
        ids.sort(key=lambda item: max(
            (str(value) for value in (deterministic_checked.get(item[0]),
                                      deterministic_failure_checked.get(item[0])) if value),
            default="",
        ))
    deferred = 0
    for gid, home, away, state, start_time in ids:
        # A cached story is enough UNLESS it is a preview of a game that has since ended —
        # then this scoreboard load is exactly when we find out the recap is owed, the same
        # way it is when we first find out the game exists.
        if (state or "pre").lower() == "pre" and _too_early_for_preview(start_time):
            continue
        state_key = (state or "pre").lower()
        if lg in _DETERMINISTIC_PREVIEW_LEAGUES and _deterministic_story_engine_enabled():
            if state_key in {"post", "in"}:
                cached_at = cached.get(gid) or deterministic_cached.get(gid)
            else:
                # Legacy LLM rows are intentionally ignored for upcoming NBA and NFL
                # games so the CPU renderer can warm its own separate cache.
                cached_at = deterministic_cached.get(gid)
        else:
            cached_at = cached.get(gid)
        cache_is_current = (cached_at
                            and not (state_key == "post" and gid in legacy_preview)
                            and not _story_is_stale_preview(cached_at, state, start_time)
                            and not (state_key != "post"
                                     and _preview_written_too_early(cached_at, start_time)))
        if state_key == "post" and lg in postgame_runtime.LEAGUES:
            cache_is_current = gid in final_checked
        recheck_deterministic_inputs = (
            refresh_evidence and lg in _DETERMINISTIC_PREVIEW_LEAGUES
            and _deterministic_story_engine_enabled() and state_key not in {"in", "post"})
        if (recheck_deterministic_inputs and any(
                checked and not _story_evidence_refresh_due(checked)
                for checked in (deterministic_checked.get(gid),
                                deterministic_failure_checked.get(gid)))):
            continue
        # An upcoming game's legacy preview is current only while its facts were compared
        # recently: a final, a corrected stat or a moved line must reach it without a reader
        # having to open the page first.
        recheck_legacy_evidence = (
            not (lg in _DETERMINISTIC_PREVIEW_LEAGUES and _deterministic_story_engine_enabled())
            and state_key == "pre" and bool(cached_at)
            and _evidence_recheck_due(legacy_checked.get(gid)))
        if cache_is_current and not recheck_deterministic_inputs and not recheck_legacy_evidence:
            continue
        with _story_lock:
            if gid in _story_inflight:
                continue
            # The semaphore limits active generations, but alone it still lets
            # a historical slate create one waiting thread per game. Bound the
            # threads and pending work together; a later scoreboard pass retries
            # anything deferred here.
            if len(_story_inflight) >= _MAX_STORY_WORKERS:
                deferred += 1
                continue
            _story_inflight.add(gid)
        def _run(gid=gid, home=home, away=away, state=state, start_time=start_time):
            try:
                with _story_sema:
                    generate_game_story(lg, gid, home=home, away=away,
                                        state=state, start_time=start_time)
            except Exception as e:
                print(f"[story] bg gen failed {lg} {gid}: {e}")
            finally:
                with _story_lock:
                    _story_inflight.discard(gid)
        _threading.Thread(target=_run, daemon=True).start()
    if deferred:
        print(f"[story] deferred {deferred} games; {_MAX_STORY_WORKERS} stories already in flight")
    try:
        import story_lead
        story_lead.warm_leads(lg, games)
    except Exception as exc:
        print(f"[story-lead] warm failed {lg}: {type(exc).__name__}")


# Export the underscore-prefixed helpers; `from _core import *` must keep
# reaching them and the default import-* rule hides a leading underscore.
__all__ = [n for n in dir() if not n.startswith("__")]
