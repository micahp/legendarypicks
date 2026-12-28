"""Earned collectibles over HTTP: next-goal picks, the fan's cards and packs, public card links.

Spec: docs/specifications/EARNED-COLLECTIBLES.md. Grading and issuing live in
backend/collectibles.py; this module only validates the request and reads the store.

Live picks read the game from ESPN's summary through espn_client's shared 20-second cache, so
many fans on one game cost one publisher request per 20 seconds. Nothing here settles: the
scheduled job (collectibles.py settle, legendarypicks-collectibles.timer) owns all writes
except placing a pick and opening a pack.
"""
import os
import sqlite3
import time
from contextlib import closing
from typing import Optional

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse

import collectibles as core
from _core import _db

router = APIRouter()


def _json(payload, status=200):
    return JSONResponse(payload, status_code=status, headers={"Cache-Control": "no-store"})


def _device(raw):
    value = str(raw or "").strip()
    return value or None


def _account(authorization):
    if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        return None
    try:
        import competition_store as store
        with store.transaction() as c:
            row = store.user_for(c, authorization[7:], int(time.time()))
    except Exception:
        return None
    return str(row["id"]) if row else None


def _con():
    con = _db()
    con.row_factory = sqlite3.Row
    return con


def _summary(league, game_id):
    import espn_client
    return espn_client.summary(league, game_id)


def _unavailable(con):
    if not core.tables_ready(con):
        return _json({"error": "collectibles are not available yet"}, 503)
    return None


@router.get("/api/sports/live-picks/options")
def live_pick_options(league: str = Query(...), gameId: str = Query(...),
                      x_device_id: Optional[str] = Header(None),
                      authorization: Optional[str] = Header(None)):
    """Who can be picked to score next, the goals so far and this fan's picks on the game."""
    lg = league.lower()
    if lg not in core.LIVE_PICK_LEAGUES:
        return _json({"error": "next-goal picks are for NHL games"}, 404)
    try:
        summary = _summary(lg, gameId)
    except Exception as exc:
        return _json({"error": "game unavailable: %s" % type(exc).__name__}, 502)
    info = core.game_info(summary)
    teams = []
    for side in ("away", "home"):
        team = info[side]
        players = core.skaters(summary).get(team.get("abbrev"), [])
        players.sort(key=lambda p: (-p["season_goals"], -p["shots"], p["name"] or ""))
        teams.append({"abbrev": team.get("abbrev"), "name": team.get("name"), "color": team.get("color"),
                      "altColor": team.get("alt_color"), "score": team.get("score"),
                      "skaters": [{"athleteId": p["athlete_id"], "name": p["name"], "short": p["short"],
                                   "jersey": p["jersey"], "position": p["position"],
                                   "seasonGoals": int(p["season_goals"]), "shots": int(p["shots"])}
                                  for p in players]})
    mine = []
    device = _device(x_device_id)
    if device:
        with closing(_con()) as con:
            if core.tables_ready(con):
                mine = core.my_live_picks(con, device, _account(authorization), lg, gameId)
    goals = [{"playId": g["play_id"], "at": g["wallclock_ms"], "period": g["period"], "clock": g["clock"],
              "scorer": g["scorer_name"], "scorerId": g["scorer_id"], "team": g["team_abbrev"]}
             for g in core.goals(summary)]
    open_pick = next((p for p in mine if p["settledAt"] is None), None)
    return _json({"league": lg, "gameId": gameId, "state": info["state"], "detail": info["detail"],
                  "open": info["state"] == "in" and open_pick is None, "teams": teams, "goals": goals,
                  "picks": mine, "standMinutes": core.STAND_MS // 60000})


@router.post("/api/sports/live-picks")
async def post_live_pick(request: Request, x_device_id: Optional[str] = Header(None),
                         authorization: Optional[str] = Header(None)):
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    try:
        data = await request.json()
    except Exception:
        data = {}
    league = str(data.get("league") or "").lower()
    game_id = str(data.get("gameId") or "").strip()
    athlete_id = str(data.get("athleteId") or "").strip()
    if not game_id or not athlete_id:
        return _json({"error": "league, gameId and athleteId required"}, 400)
    if league not in core.LIVE_PICK_LEAGUES:
        return _json({"error": "next-goal picks are for NHL games"}, 400)
    try:
        summary = _summary(league, game_id)
    except Exception as exc:
        return _json({"error": "game unavailable: %s" % type(exc).__name__}, 502)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        try:
            placed = core.place_next_goal_pick(con, league, game_id, device, _account(authorization),
                                               athlete_id, summary)
        except core.PickError as err:
            return _json({"error": err.message}, err.status)
    return _json(placed)


@router.get("/api/collectibles/me")
def my_collectibles(league: Optional[str] = None, gameId: Optional[str] = None,
                    x_device_id: Optional[str] = Header(None),
                    authorization: Optional[str] = Header(None)):
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        return _json(core.my_collection(con, device, _account(authorization),
                                        league.lower() if league else None, gameId))


@router.post("/api/collectibles/packs/{code}/open")
def open_pack(code: str, x_device_id: Optional[str] = Header(None),
              authorization: Optional[str] = Header(None)):
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        opened = core.open_pack(con, code, device, _account(authorization))
    if not opened:
        return _json({"error": "pack not found"}, 404)
    return _json(opened)


@router.get("/api/collectibles/cards/{code}")
def public_card(code: str):
    """A card anyone with its link can see (the share page). No device or account is shown."""
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        card = core.public_card(con, code)
    if not card:
        return _json({"error": "card not found"}, 404)
    return _json(card)


@router.post("/api/collectibles/claim")
def claim(x_device_id: Optional[str] = Header(None), authorization: Optional[str] = Header(None)):
    """Attach this device's next-goal picks, cards and packs to the signed-in account."""
    device = _device(x_device_id)
    account = _account(authorization)
    if not device:
        return _json({"error": "device id required"}, 400)
    if not account:
        return _json({"error": "sign in to save your collection"}, 401)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        return _json({"claimed": core.claim(con, device, account)})


@router.post("/api/collectibles/preview-pack")
async def preview_pack(request: Request, x_device_id: Optional[str] = Header(None)):
    """Dev only (LP_COLLECTIBLES_PREVIEW=1): a pack labeled "Preview, not earned" from a real final,
    so the rip and reveal can be recorded before a fan earns one. 404 everywhere else."""
    if os.environ.get("LP_COLLECTIBLES_PREVIEW") != "1":
        return _json({"error": "not found"}, 404)
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    try:
        data = await request.json()
    except Exception:
        data = {}
    league = str(data.get("league") or "nhl").lower()
    game_id = str(data.get("gameId") or "").strip()
    if league not in core.LIVE_PICK_LEAGUES:
        return _json({"error": "preview packs are for NHL games"}, 400)
    if not game_id:
        # The app's button sends no game: use the newest NHL final the scoreboard stored.
        with closing(_con()) as con:
            row = con.execute("SELECT game_id FROM scoreboard_snapshots WHERE league=? AND state='post'"
                              " ORDER BY start_time DESC, fetched_at DESC LIMIT 1", (league,)).fetchone()
        if not row:
            return _json({"error": "no finished NHL game is stored yet"}, 409)
        game_id = str(row["game_id"])
    try:
        summary = _summary(league, game_id)
    except Exception as exc:
        return _json({"error": "game unavailable: %s" % type(exc).__name__}, 502)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        pack_id = core.preview_pack(con, league, game_id, device, summary)
        if not pack_id:
            return _json({"error": "you already have a preview pack for that game, or it has fewer than three point-getters"}, 409)
        row = con.execute("SELECT * FROM collectible_packs WHERE id=?", (pack_id,)).fetchone()
    return _json(core.pack_view(dict(row)))
