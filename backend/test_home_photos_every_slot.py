"""Every photo the library holds for a Home card's player reaches every slot (Dec 29 carousel).

The players, ids, teams, games, file sizes, focal points and tiers are today's Home edition on
production (generated 2026-12-29T19:32:59Z). Cameron Boozer's only lead photo is a tall portrait
(1070x2296) whose desktop crop check failed, so desktop showed nothing while the phone showed it.
Nicholas Robertson (PIT) stands for a player whose photo is filed under an earlier team, and
Terrence Lewis (OKST) for one with no photo at all, whose card must say why.
"""
import datetime as dt
import json
import sqlite3
import tempfile
from pathlib import Path

import pytest

import editorial_images as lib
import home_edition

NOW = dt.datetime(2026, 12, 29, 19, 32, 59, tzinfo=dt.timezone.utc)


@pytest.fixture
def library(monkeypatch):
    media = Path(tempfile.mkdtemp())
    monkeypatch.setattr(lib, "MEDIA", media)
    con = sqlite3.connect(":memory:")
    lib.init(con)
    con.executescript("""CREATE TABLE athlete_photo_jobs(league TEXT, player_id TEXT, team TEXT, player TEXT,
        priority INTEGER, reason TEXT, status TEXT, attempts INTEGER DEFAULT 0, photos INTEGER DEFAULT 0,
        next_attempt_at TEXT, last_error TEXT, detail_json TEXT, created_at TEXT, updated_at TEXT)""")

    def photo(rid, league, pid, player, team, file, w, h, slots, focal, tier, caption=None):
        (media / file).write_bytes(b"jpeg")
        con.execute("""INSERT INTO athlete_images(id, league, player_id, player, team, opponent, status, kind, file,
                       width, height, attribution, focal_json, validation_json, cost_usd, created_at)
                       VALUES (?,?,?,?,?,'*','usable','photo',?,?,?,'Credit',?,?,0,?)""",
                    (rid, league, str(pid), player, team, file, w, h, json.dumps(focal),
                     json.dumps({"tier": tier, "slots": slots, "caption": caption}), NOW.isoformat()))
        con.commit()
    return con, photo


def boozer(photo):
    # The two photos production serves for him today: the tall one on the phone slot and a small
    # one (714x826) on his game story. Neither passed the desktop crop check.
    photo("free-nba-32066-mem-e66d4e4cf6", "nba", 32066, "Cameron Boozer", "MEM", "recap-nba-312807f8bc9dacbb.jpg",
          1070, 2296, {"hero": False, "mobile": True, "story": True},
          {"hero": {"x": 50, "y": 35}, "mobile": {"x": 50.0, "y": 20.3}, "story": {"x": 50.0, "y": 22.0}}, 4,
          "File photo · Feb 14, 2026")
    photo("free-nba-32066-mem-4654e96ec1", "nba", 32066, "Cameron Boozer", "MEM", "recap-nba-993fce75744d6d53.jpg",
          714, 826, {"hero": False, "mobile": False, "story": True},
          {"hero": {"x": 50, "y": 35}, "mobile": {"x": 50, "y": 35}, "story": {"x": 50.0, "y": 29.2}}, 4,
          "File photo · Feb 14, 2026")


REQ = {"league": "nba", "player": "32066", "team": "MEM", "opponent": "SA", "priority": 1, "name": "Cameron Boozer"}


def test_the_desktop_slot_gets_the_tall_photo_cropped_at_the_face(library):
    con, photo = library
    boozer(photo)
    # The strict read (paid pipeline, card art) still says the hero crop failed.
    assert not lib.lookup(con, {**REQ, "slot": "hero"}, now=NOW, kinds=lib.REAL_PHOTOS)["usable"]
    hero = home_edition.load_image(con, {**REQ, "slot": "hero"}, NOW)["image"]
    mobile = home_edition.load_image(con, {**REQ, "slot": "mobile"}, NOW)["image"]
    assert hero["url"] == mobile["url"] == "/api/editorial/recap-nba-312807f8bc9dacbb.jpg"
    assert hero["fit"] == "recrop" and mobile["fit"] == "slot"
    assert hero["id"] == "free-nba-32066-mem-e66d4e4cf6"  # covers the 780px card; the 714px one would be blown up
    # The face found for the phone crop (a quarter of the way down) placed a third of the way
    # down the 780x420 desktop card, not the default 35% that would cut the head off.
    assert hero["focal"] == {"x": 50.0, "y": 22.8}
    assert mobile["focal"] == {"x": 50.0, "y": 20.3}


def test_a_photo_filed_under_an_earlier_team_serves_and_says_so(library):
    con, photo = library
    photo("free-nhl-26071-tor-1", "nhl", 26071, "Nicholas Robertson", "TOR", "recap-nhl-robertson.jpg",
          1600, 1067, {"hero": True, "mobile": True, "story": True},
          {"hero": {"x": 52, "y": 30}, "mobile": {"x": 55, "y": 40}, "story": {"x": 52, "y": 30}}, 2,
          "File photo · Feb 8, 2025")
    req = {"league": "nhl", "player": "26071", "team": "PIT", "opponent": "CAR", "priority": 2}
    assert not lib.lookup(con, {**req, "slot": "story"}, now=NOW, kinds=lib.REAL_PHOTOS)["usable"]
    for slot in ("story", "hero", "mobile"):
        image = home_edition.load_image(con, {**req, "slot": slot}, NOW)["image"]
        assert image["fit"] == "other_team"
        assert image["caption"] == "File photo · with the Toronto Maple Leafs · Feb 8, 2025"
    # A photo filed under the current team always comes first once the search finds one.
    photo("free-nhl-26071-pit-1", "nhl", 26071, "Nicholas Robertson", "PIT", "recap-nhl-robertson-pit.jpg",
          1600, 1067, {"hero": False, "mobile": True, "story": True},
          {"hero": {"x": 50, "y": 35}, "mobile": {"x": 55, "y": 40}, "story": {"x": 52, "y": 30}}, 3)
    image = home_edition.load_image(con, {**req, "slot": "hero"}, NOW)["image"]
    assert (image["id"], image["fit"]) == ("free-nhl-26071-pit-1", "recrop")


def test_a_card_with_no_photo_says_why(library):
    con, _ = library
    con.execute("""INSERT INTO athlete_photo_jobs(league, player_id, team, status, last_error, next_attempt_at)
                   VALUES ('ncaaf','44890','OKST','none_found','no Commons file found for this athlete',
                   '2027-01-05T03:00:00+00:00')""")
    out = home_edition.load_image(con, {"league": "ncaaf", "player": "44890", "team": "OKST", "opponent": "CLEM",
                                        "slot": "story", "priority": 2}, NOW)
    assert out["image"] is None
    assert out["reason"] == ("no photo of this player in the library; free photo search (OKST): none_found, "
                             "no Commons file found for this athlete, next try 2027-01-05T03:00")


def _game(gid, start, away, home):
    return {"game_id": gid, "date": start, "state": "pre", "status": "pre",
            "home": {"abbrev": home, "name": home}, "away": {"abbrev": away, "name": away}}


def _lead(lg, gid, pid, player, team, score):
    return {"lead": {"league": lg, "game_id": gid, "header": "h", "headline": f"{player} headline", "score": score,
                     "start_time": "2026-12-30T01:00:00Z",
                     "featured": {"player_id": pid, "player": player, "team": team, "market": "points",
                                  "line": 10.5, "windows": [], "chart": []},
                     "links": {"history": "/p", "share": "/s"}}, "frozen": False}


def test_todays_carousel_fills_every_slot_a_held_photo_can_fill(library):
    con, photo = library
    boozer(photo)
    games = {"nba": [_game("401910215", "2026-12-30T01:00Z", "SA", "MEM")],
             "nhl": [_game("401893023", "2026-12-30T00:00Z", "CAR", "PIT")],
             "ncaaf": [_game("401874425", "2026-12-29T22:30Z", "OKST", "CLEM")], "nfl": []}
    leads = {("nba", "401910215"): _lead("nba", "401910215", 32066, "Cameron Boozer", "MEM", 0.9),
             ("nhl", "401893023"): _lead("nhl", "401893023", 26071, "Nicholas Robertson", "PIT", 0.8),
             ("ncaaf", "401874425"): _lead("ncaaf", "401874425", 44890, "Terrence Lewis", "OKST", 0.7)}
    edition = home_edition.build(con, now=NOW, loaders={
        "games": lambda lg, day: games.get(lg, []) if day == "2026-12-29" else [],
        "lead": lambda con, lg, gid, now: leads[(lg, gid)],
        "stories": lambda con, now: [], "around": lambda con, now: [], "board_props": lambda *a: [],
        "provider_health": lambda *a: {}, "trending": lambda *a: [],
    })
    lead = edition["lead"]
    assert lead["featured"]["player"] == "Cameron Boozer"
    assert lead["images"]["hero"]["url"] == lead["images"]["mobile"]["url"]
    assert "image_gaps" not in lead
    for d in edition["discoveries"]:
        assert set(d["image_gaps"]) == {"story", "hero", "mobile"}
        assert d["image_gaps"]["hero"].startswith("no photo of this player in the library")


def test_a_preview_whose_game_cannot_be_read_still_gets_the_players_photo(library):
    con, photo = library
    boozer(photo)
    story = {"kind": "preview", "league": "nba", "game_id": "401910299",
             "lead": {"featured": {"player_id": 32066, "player": "Cameron Boozer", "team": "MEM"}}}

    def unreadable(con, lg, gid):
        raise RuntimeError("no such game")
    edition = home_edition.build(con, now=NOW, loaders={
        "games": lambda lg, day: [], "lead": lambda *a: {"lead": None}, "stories": lambda con, now: [story],
        "around": lambda con, now: [], "board_props": lambda *a: [], "provider_health": lambda *a: {},
        "trending": lambda *a: [], "game": unreadable,
    })
    assert edition["stories"][0]["image"]["id"].startswith("free-nba-32066-mem-")
    assert "image_gap" not in edition["stories"][0]
