"""PWHL data from the league's public HockeyTech feeds."""
import datetime
import json
import threading
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/pwhl")
HOST = "https://lscluster.hockeytech.com/feed/index.php"
KEY = "446521baf8c38984"
_lock = threading.Lock()
_cache = {}
_last = 0.0


def feed(params, ttl):
    global _last
    params = {**params, "key": KEY, "client_code": "pwhl"}
    key = urlencode(params)
    with _lock:
        now = time.monotonic()
        if key in _cache and now - _cache[key][0] < ttl:
            return _cache[key][1]
        time.sleep(max(0, 1.1 - (now - _last)))
        try:
            with urlopen(HOST + "?" + key, timeout=12) as response:
                raw = response.read(4_000_001).decode("utf-8").strip()
            if len(raw) > 4_000_000:
                raise ValueError("Feed too large")
            data = json.loads(raw[1:-1] if raw.startswith("(") and raw.endswith(")") else raw)
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "PWHL data unavailable") from exc
        finally:
            _last = time.monotonic()
        _cache[key] = (_last, data)
        return data


def season():
    data = feed({"feed": "statviewfeed", "view": "bootstrap"}, 86400)
    try:
        return int(data["current_season_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "PWHL season unavailable") from exc


def schedule():
    sid = season()
    data = feed({"feed": "modulekit", "view": "schedule", "season_id": sid}, 30)
    try:
        return data["SiteKit"]["Schedule"]
    except (KeyError, TypeError) as exc:
        raise HTTPException(503, "PWHL schedule unavailable") from exc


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
    data = feed({"feed": "statviewfeed", "view": "teams", "groupTeamsBy": "league",
                 "context": "overall", "season": season()}, 300)
    try:
        return [{**r["row"], "team_id": r["prop"]["team_code"]["teamLink"]}
                for section in data[0]["sections"] for r in section["data"]
                if r.get("row", {}).get("team_code")]
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(503, "PWHL standings unavailable") from exc


@router.get("/teams/{team_id}/roster")
def roster(team_id: int):
    if team_id < 1:
        raise HTTPException(400, "Invalid team")
    data = feed({"feed": "modulekit", "view": "roster", "team_id": team_id, "season_id": season()}, 3600)
    try:
        return [{"id": r["player_id"], "name": r["name"], "position": r.get("position"),
                 "number": r.get("tp_jersey_number")} for r in data["SiteKit"]["Roster"]
                if r.get("player_id") and r.get("name")]
    except (KeyError, TypeError) as exc:
        raise HTTPException(503, "PWHL roster unavailable") from exc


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
