"""HTTP routes for earned collectibles (backend/routers/collectibles.py).

The ESPN summary is the real VGK at MIN game of 2026-12-28 (fixtures/espn_nhl_summary_401893012.json),
replayed as live up to a chosen goal so a pick can be placed before the next one. The device ids
and picks are test inputs, not fans.

Run on a host with the app's dependencies: cd backend && python -m pytest -q test_collectibles_api.py
"""
import asyncio
import copy
import json
import os
import sqlite3
from contextlib import closing
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

import collectibles as core
from routers import collectibles as api

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "espn_nhl_summary_401893012.json")
with open(FIXTURE) as fh:
    FINAL = json.load(fh)
GAME = "401893012"
FOLIGNO_1ST = 1798486199000
LORENZ_2ND = 1798488982000


def live_until(ms):
    live = copy.deepcopy(FINAL)
    live["header"]["competitions"][0]["status"]["type"].update({"state": "in", "completed": False})
    live["plays"] = [p for p in live["plays"] if not p.get("scoringPlay") or core._iso_ms(p.get("wallclock")) <= ms]
    return live


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "collectibles.db")
    with closing(sqlite3.connect(path)) as con:
        core.ensure_tables(con)
        con.commit()

    def connect():
        return sqlite3.connect(path)

    with patch.object(api, "_db", connect):
        yield path


def body(response):
    return json.loads(response.body)


def test_options_list_both_rosters_and_goals(db):
    with patch.object(api, "_summary", lambda *_: live_until(FOLIGNO_1ST)):
        out = body(api.live_pick_options(league="nhl", gameId=GAME, x_device_id="d1", authorization=None))
    assert out["state"] == "in" and out["open"] is True
    assert [t["abbrev"] for t in out["teams"]] == ["VGK", "MIN"]
    assert out["goals"][0]["scorer"] == "Marcus Foligno"
    assert all(s["athleteId"] for t in out["teams"] for s in t["skaters"])


def test_options_carry_library_photos_for_top_skaters_and_my_pick(db):
    calls = []

    def fake_photo(con, league, athlete_id, team, opponent, **_):
        calls.append((athlete_id, team, opponent))
        return {"url": "/media/%s.jpg" % athlete_id, "credit": "Test credit"}

    with patch.object(api, "_summary", lambda *_: live_until(FOLIGNO_1ST)):
        asyncio.run(api.post_live_pick(FakeRequest({"league": "nhl", "gameId": GAME, "athleteId": "5080224"}), "d1", None))
        with patch.object(core, "card_photo", fake_photo):
            out = body(api.live_pick_options(league="nhl", gameId=GAME, x_device_id="d1", authorization=None))
    for team in out["teams"]:
        shown = team["skaters"][:api.PHOTO_SKATERS]
        assert all(s["photo"]["url"] == "/media/%s.jpg" % s["athleteId"] for s in shown)
        assert all("photo" not in s for s in team["skaters"][api.PHOTO_SKATERS:])
    assert out["picks"][0]["photo"]["url"] == "/media/5080224.jpg"
    # Each photo is looked up against the other team, the way a card's photo is.
    assert all(opponent and opponent != team for _, team, opponent in calls)


def test_options_photo_is_null_without_a_library_row(db):
    with patch.object(api, "_summary", lambda *_: live_until(FOLIGNO_1ST)):
        out = body(api.live_pick_options(league="nhl", gameId=GAME, x_device_id=None, authorization=None))
    assert all(s["photo"] is None for t in out["teams"] for s in t["skaters"][:api.PHOTO_SKATERS])


def test_upstream_refusal_keeps_live_picks_closed(db):
    failure = HTTPError("https://site.web.api.espn.com", 403, "Forbidden", None, None)
    with patch.object(api, "_summary", side_effect=failure):
        options = api.live_pick_options("nhl", GAME, None, None)
        placed = asyncio.run(api.post_live_pick(
            FakeRequest({"league": "nhl", "gameId": GAME, "athleteId": "5080224"}), "d1", None))
    assert options.status_code == placed.status_code == 503
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("SELECT count(*) FROM live_picks").fetchone()[0] == 0


def test_options_reuse_completed_summary(db):
    from settlement import stored_summary

    with closing(sqlite3.connect(db)) as con:
        stored_summary.ensure_table(con)
        con.execute("INSERT INTO game_summaries VALUES(?, ?, ?, 'post', 1, '', 'espn')",
                    ("nhl", GAME, json.dumps(FINAL)))
        con.commit()
    with patch("espn_client.summary", side_effect=AssertionError("called ESPN")):
        result = api.live_pick_options("nhl", GAME, None, None)
    assert result.status_code == 200
    assert body(result)["state"] == "post"
    assert body(result)["open"] is False


def test_next_goal_crowd_matches_the_card_count(db):
    # Two fans pick before Lorenz's goal, one names him: his card says 1 of 2, and so does the crowd.
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        core.place_next_goal_pick(con, "nhl", GAME, "d1", None, "5080224", live_until(FOLIGNO_1ST), at_ms=FOLIGNO_1ST + 60000)
        core.place_next_goal_pick(con, "nhl", GAME, "d2", None, "5545", live_until(FOLIGNO_1ST), at_ms=FOLIGNO_1ST + 61000)
        core.settle_game_live_picks(con, "nhl", GAME, live_until(LORENZ_2ND), LORENZ_2ND + core.STAND_MS)
        core.place_next_goal_pick(con, "nhl", GAME, "d3", None, "5545", live_until(LORENZ_2ND), at_ms=LORENZ_2ND + 60000)
    card = body(api.my_collectibles(league="nhl", gameId=GAME, x_device_id="d1", authorization=None))["cards"][0]
    crowd = body(api.live_pick_crowd(league="nhl", gameId=GAME))
    goal = next(g for g in crowd["goals"] if g["scorer"] == "Rieger Lorenz")
    assert (goal["picked"], goal["total"]) == (card["rarity"]["count"], card["rarity"]["total"]) == (1, 2)
    assert crowd["openTotal"] == 1 and crowd["open"][0]["athleteId"] == "5545"
    assert "device" not in json.dumps(crowd) and "d1" not in json.dumps(crowd)
    assert api.live_pick_crowd(league="nba", gameId=GAME).status_code == 404


def test_pick_locks_then_refuses_a_second(db):
    with patch.object(api, "_summary", lambda *_: live_until(FOLIGNO_1ST)):
        first = asyncio.run(api.post_live_pick(FakeRequest({"league": "nhl", "gameId": GAME, "athleteId": "5080224"}), "d1", None))
        second = asyncio.run(api.post_live_pick(FakeRequest({"league": "nhl", "gameId": GAME, "athleteId": "5545"}), "d1", None))
    assert first.status_code == 200 and body(first)["athleteName"] == "Rieger Lorenz"
    assert second.status_code == 409


def test_pick_requires_device_and_nhl(db):
    assert asyncio.run(api.post_live_pick(FakeRequest({}), None, None)).status_code == 400
    assert asyncio.run(api.post_live_pick(FakeRequest({"league": "nba", "gameId": GAME, "athleteId": "1"}), "d1", None)).status_code == 400


def test_card_flow_me_and_public(db):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        core.place_next_goal_pick(con, "nhl", GAME, "d1", None, "5080224", live_until(FOLIGNO_1ST), at_ms=FOLIGNO_1ST + 60000)
        core.settle_game_live_picks(con, "nhl", GAME, live_until(LORENZ_2ND), LORENZ_2ND + core.STAND_MS)
    mine = body(api.my_collectibles(league="nhl", gameId=GAME, x_device_id="d1", authorization=None))
    assert [c["name"] for c in mine["cards"]] == ["Rieger Lorenz"]
    shared = body(api.public_card(mine["cards"][0]["code"]))
    assert shared["ribbon"] == "Next goal scorer" and "device" not in json.dumps(shared)
    assert api.public_card("nope").status_code == 404


def _final_on_scoreboard(db):
    with closing(sqlite3.connect(db)) as con:
        con.execute("CREATE TABLE scoreboard_snapshots (league TEXT, game_date TEXT, game_id TEXT, payload TEXT,"
                    " state TEXT, start_time TEXT, fetched_at TEXT)")
        payload = json.dumps({"away": {"abbrev": "VGK", "score": 3.0}, "home": {"abbrev": "MIN", "score": 4.0}})
        con.execute("INSERT INTO scoreboard_snapshots VALUES('nhl','2026-12-28',?,?,'post','2026-12-28T19:00Z','x')",
                    (GAME, payload))
        con.commit()


def test_welcome_pack_once_per_device(db):
    _final_on_scoreboard(db)
    now = core._iso_ms("2026-12-29T00:00:00Z")
    with patch.object(core, "now_ms", lambda: now), patch.object(api, "_summary", lambda *_: FINAL):
        offer = body(api.welcome("w1", None))
        assert offer["claimed"] is False and [g["gameId"] for g in offer["games"]] == [GAME]
        made = asyncio.run(api.claim_welcome(FakeRequest({"gameId": GAME}), "w1", None))
        again = asyncio.run(api.claim_welcome(FakeRequest({"gameId": GAME}), "w1", None))
        after = body(api.welcome("w1", None))
    assert made.status_code == 200 and body(made)["kind"] == "welcome"
    assert again.status_code == 409
    assert after["claimed"] is True and after["games"] == []
    opened = body(api.open_pack(body(made)["code"], "w1", None))
    assert [c["ribbon"] for c in opened["cards"]] == ["Welcome pack"] * 3


def test_welcome_pack_refuses_a_game_not_offered(db):
    _final_on_scoreboard(db)
    out = asyncio.run(api.claim_welcome(FakeRequest({"gameId": "12345"}), "w2", None))
    assert out.status_code == 400
