"""PWHL data from the league's public HockeyTech feeds."""
import datetime
import json
import threading
import time
from http.client import HTTPException as HTTPClientError
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/pwhl")
HOST = "https://lscluster.hockeytech.com/feed/index.php"
KEY = "446521baf8c38984"
MAX_WAIT = 3      # seconds a request may wait for another feed call
RETRY_AFTER = 30  # seconds before a failed feed is asked again
STALE_FOR = 300   # seconds past its ttl a cached value may cover a failure
_lock = threading.Lock()
_cache = {}
_failed = {}
_last = 0.0


def feed(params, ttl, read, label):
    """read(payload), cached for ttl. A payload that read() rejects is never cached.

    A slow or failing feed must not hold the API's shared worker threads, so callers
    wait at most MAX_WAIT for the lock and a failure is remembered for RETRY_AFTER.
    """
    global _last
    params = {**params, "key": KEY, "client_code": "pwhl"}
    key = urlencode(params)

    def cached(extra=0):
        hit = _cache.get(key)
        return hit if hit and time.monotonic() - hit[0] < ttl + extra else None

    def fallback(cause=None):
        hit = cached(STALE_FOR)
        if hit:
            return hit[1]
        raise HTTPException(503, f"PWHL {label} unavailable") from cause

    def waiting():
        return key in _failed and time.monotonic() - _failed[key] < RETRY_AFTER

    hit = cached()
    if hit:
        return hit[1]
    if waiting() or not _lock.acquire(timeout=MAX_WAIT):
        return fallback()
    try:
        hit = cached()
        if hit:
            return hit[1]
        if waiting():
            return fallback()
        time.sleep(max(0, 1.1 - (time.monotonic() - _last)))
        try:
            with urlopen(HOST + "?" + key, timeout=8) as response:
                raw = response.read(4_000_001).decode("utf-8").strip()
            if len(raw) > 4_000_000:
                raise ValueError("Feed too large")
            value = read(json.loads(raw[1:-1] if raw.startswith("(") and raw.endswith(")") else raw))
        except (OSError, HTTPClientError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            _failed[key] = time.monotonic()
            return fallback(exc)
        finally:
            _last = time.monotonic()
        _failed.pop(key, None)
        _cache[key] = (_last, value)
        return value
    finally:
        _lock.release()


def season():
    return feed({"feed": "statviewfeed", "view": "bootstrap"}, 86400,
                lambda data: int(data["current_season_id"]), "season")


def schedule():
    return feed({"feed": "modulekit", "view": "schedule", "season_id": season()}, 30,
                lambda data: [dict(r) for r in data["SiteKit"]["Schedule"]], "schedule")


def team(row, side):
    prefix = "home" if side == "home" else "visiting"
    return {"id": row.get(prefix + "_team"), "name": row.get(prefix + "_team_name"),
            "abbrev": row.get(prefix + "_team_code"), "score": None}


def game(row):
    state = "post" if row.get("final") == "1" else "in" if row.get("started") == "1" else "pre"
    home, away = team(row, "home"), team(row, "away")
    if state != "pre":
        home["score"], away["score"] = row.get("home_goal_count"), row.get("visiting_goal_count")
    tbd = row.get("time_tbd") == "1" or row.get("date_tbd") == "1"
    return {"game_id": "pwhl_" + str(row["game_id"]), "date": row.get("date_played") if tbd else row.get("GameDateISO8601"),
            "date_precision": "day" if tbd else "time", "state": state,
            "status": row.get("game_status"), "status_detail": row.get("game_status"),
            "home": home, "away": away, "venue": row.get("venue_name")}


@router.get("/games")
def games(date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")):
    try:
        datetime.date.fromisoformat(date)
    except ValueError as exc:
        raise HTTPException(400, "Invalid date") from exc
    # Include UTC-adjacent dates for offset-aware client filtering.
    out = []
    for row in schedule():
        value = row.get("GameDateISO8601") or row.get("date_played", "")
        try:
            day = (datetime.datetime.fromisoformat(value).astimezone(datetime.timezone.utc).date().isoformat()
                   if row.get("time_tbd") != "1" else row.get("date_played"))
        except (TypeError, ValueError):
            continue
        if day == date:
            out.append(game(row))
    return out


@router.get("/standings")
def standings():
    return feed({"feed": "statviewfeed", "view": "teams", "groupTeamsBy": "league",
                 "context": "overall", "season": season()}, 300, read_standings, "standings")


def read_standings(data):
    return [{**r["row"], "team_id": r["prop"]["team_code"]["teamLink"]}
            for section in data[0]["sections"] for r in section["data"]
            if r.get("row", {}).get("team_code")]


@router.get("/teams/{team_id}/roster")
def roster(team_id: int):
    if str(team_id) not in {str(t["team_id"]) for t in standings()}:
        raise HTTPException(404, "Team not found")
    return feed({"feed": "modulekit", "view": "roster", "team_id": team_id, "season_id": season()},
                3600, read_roster, "roster")


def read_roster(data):
    # The feed ends the player list with a nested list of team staff.
    return [{"id": r["player_id"], "name": r["name"], "position": r.get("position"),
             "number": r.get("tp_jersey_number")} for r in data["SiteKit"]["Roster"]
            if isinstance(r, dict) and r.get("player_id") and r.get("name")]


@router.get("/schedule-dates")
def schedule_dates(anchor: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")):
    try:
        datetime.date.fromisoformat(anchor)
    except ValueError as exc:
        raise HTTPException(400, "Invalid date") from exc
    dates = sorted({r.get("GameDateISO8601") for r in schedule()
                    if r.get("GameDateISO8601") and r.get("time_tbd") != "1"})
    return {"past_event_starts": [d for d in dates if d[:10] < anchor][-14:],
            "future_event_starts": [d for d in dates if d[:10] > anchor][:14]}
