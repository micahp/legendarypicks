"""Earned collectibles over HTTP: next-goal picks, the fan's cards and packs, public card links.

Spec: docs/specifications/EARNED-COLLECTIBLES.md. Grading and issuing live in
backend/collectibles.py; this module only validates the request and reads the store.

Live picks read the game from ESPN's summary through espn_client's shared 20-second cache, so
many fans on one game cost one publisher request per 20 seconds. Nothing here settles: the
scheduled job (collectibles.py settle, legendarypicks-collectibles.timer) owns all writes
except user actions including picks, claims, redemption and opening packs.
"""
import sqlite3
import time
from contextlib import closing
from typing import Optional
from urllib.error import URLError

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse

import collectibles as core
import pack_rewards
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
    with closing(_con()) as con:
        final = core.completed_summary(con, league, game_id)
    return final or espn_client.summary(league, game_id, fresh_only=True)


def _game_feed_error(exc):
    from paced_http import BudgetExhausted
    if isinstance(exc, (URLError, TimeoutError, BudgetExhausted)):
        return _json({"error": "Game data is temporarily unavailable. Try again shortly."}, 503)
    return _json({"error": "game unavailable: %s" % type(exc).__name__}, 502)


def _unavailable(con):
    if not core.tables_ready(con):
        return _json({"error": "collectibles are not available yet"}, 503)
    return None


# Home's For You shows a portrait beside the skaters it offers (the top PHOTO_SKATERS per team) and
# beside the fan's own picks (docs/specifications/HOME-FOR-YOU-COMMUNITY.md). Each comes from the
# shared athlete library through core.card_photo: a free real photo or None, never generated, and
# a miss only queues the athlete. Every other skater is listed without one to bound the lookups.
PHOTO_SKATERS = 2


def _add_photos(con, league, teams, picks):
    abbrevs = [t.get("abbrev") for t in teams]

    def photo(athlete_id, team):
        opponent = next((a for a in abbrevs if a and a != team), None)
        return core.card_photo(con, league, athlete_id, team, opponent)

    for team in teams:
        for skater in team["skaters"][:PHOTO_SKATERS]:
            skater["photo"] = photo(skater["athleteId"], team.get("abbrev"))
    for pick in picks:
        pick["photo"] = photo(pick.get("athleteId"), pick.get("team"))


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
        return _game_feed_error(exc)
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
    with closing(_con()) as con:
        if device and core.tables_ready(con):
            mine = core.my_live_picks(con, device, _account(authorization), lg, gameId)
        _add_photos(con, lg, teams, mine)
    goals = [{"playId": g["play_id"], "at": g["wallclock_ms"], "period": g["period"], "clock": g["clock"],
              "scorer": g["scorer_name"], "scorerId": g["scorer_id"], "team": g["team_abbrev"]}
             for g in core.goals(summary)]
    open_pick = next((p for p in mine if p["settledAt"] is None), None)
    return _json({"league": lg, "gameId": gameId, "state": info["state"], "detail": info["detail"],
                  "open": info["state"] == "in" and open_pick is None, "teams": teams, "goals": goals,
                  "picks": mine, "standMinutes": core.STAND_MS // 60000})


@router.get("/api/sports/live-picks/crowd")
def live_pick_crowd(league: str = Query(...), gameId: str = Query(...)):
    """How many fans picked each goal's scorer, and who is picked to score next. Reads the store
    only (no publisher request); the game page's Community tab shows it beside the winner picks."""
    lg = league.lower()
    if lg not in core.LIVE_PICK_LEAGUES:
        return _json({"error": "next-goal picks are for NHL games"}, 404)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        return _json(core.next_goal_crowd(con, lg, gameId))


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
        return _game_feed_error(exc)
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
        data = core.my_collection(con, device, _account(authorization),
                                  league.lower() if league else None, gameId)
        if not league and not gameId and pack_rewards.ready(con):
            data["rewards"] = pack_rewards.wallet(con, device)
        return _json(data)


@router.post("/api/collectibles/standard")
async def redeem_standard(request: Request, x_device_id: Optional[str] = Header(None),
                          authorization: Optional[str] = Header(None)):
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    try:
        data = await request.json()
    except ValueError:
        data = None
    if not isinstance(data, dict) or any(type(data.get(k)) is not int or not 0 <= data[k] < 2**31
                                        for k in ("sequence", "cost")):
        return _json({"error": "A valid pack offer is required."}, 400)
    account = _account(authorization)
    if isinstance(authorization, str) and authorization and not account:
        return _json({"error": "Sign in again before redeeming."}, 401)
    with closing(_con()) as con:
        if not core.tables_ready(con) or not pack_rewards.ready(con):
            return _json({"error": "Pack rewards are unavailable."}, 503)
        try:
            return _json(pack_rewards.redeem(con, device, account, data["sequence"], data["cost"]))
        except core.PickError as error:
            return _json({"error": error.message}, error.status)
        except sqlite3.OperationalError:
            return _json({"error": "Rewards temporarily unavailable. Retry this offer."}, 503)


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


@router.get("/api/collectibles/welcome")
def welcome(x_device_id: Optional[str] = Header(None), authorization: Optional[str] = Header(None)):
    """The free welcome pack: whether this fan has it, and the recent NHL finals to pick it from.
    Listing reads the stored scoreboard only."""
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        pack = core.welcome_pack(con, device, _account(authorization))
        games = [] if pack else core.welcome_games(con)
    return _json({"claimed": pack is not None, "pack": pack, "games": games, "days": core.WELCOME_DAYS})


@router.post("/api/collectibles/welcome")
async def claim_welcome(request: Request, x_device_id: Optional[str] = Header(None),
                        authorization: Optional[str] = Header(None)):
    """Claim the one free welcome pack from a chosen recent NHL final. Enforced in the database:
    one per device and one per signed-in account."""
    device = _device(x_device_id)
    if not device:
        return _json({"error": "device id required"}, 400)
    try:
        data = await request.json()
    except Exception:
        data = {}
    game_id = str(data.get("gameId") or "").strip()
    if not game_id:
        return _json({"error": "gameId required"}, 400)
    account = _account(authorization)
    with closing(_con()) as con:
        missing = _unavailable(con)
        if missing:
            return missing
        if core.welcome_pack(con, device, account):
            return _json({"error": "you already have your welcome pack"}, 409)
        if game_id not in {g["gameId"] for g in core.welcome_games(con)}:
            return _json({"error": "pick an NHL game from the last week"}, 400)
    with closing(_con()) as con:
        summary = core._stored_summary(con, "nhl", game_id)
    if not summary or core.game_info(summary)["state"] != "post":
        try:
            summary = _summary("nhl", game_id)
        except Exception as exc:
            return _game_feed_error(exc)
    with closing(_con()) as con:
        try:
            pack = core.claim_welcome_pack(con, "nhl", game_id, device, account, summary)
        except core.PickError as err:
            return _json({"error": err.message}, err.status)
    return _json(pack)
