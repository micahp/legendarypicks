"""The homepage live refresh (home_live.py) and the slate rules it shares with the edition."""
import datetime as dt
import sqlite3

import home_edition
import home_live

NOW = dt.datetime(2026, 12, 29, 6, 30, tzinfo=dt.timezone.utc)  # 12:30 am CT, Dec 29
TODAY, YESTERDAY = "2026-12-29", "2026-12-28"


def _game(gid, state, status="", detail="", home="CHI", away="GB", hs=0, as_=0, date="2026-12-29T01:00Z"):
    return {"game_id": gid, "date": date, "state": state, "status": status, "status_detail": detail,
            "home": {"abbrev": home, "name": home, "score": hs}, "away": {"abbrev": away, "name": away, "score": as_}}


def loaders(days, catalog=None, finals=None, nhl=None):
    return {
        "games": lambda lg, day: days.get((lg, day), []),
        "espn_game_id": lambda con, lg, gid: None,
        "nfl_catalog": lambda event: (catalog or {}).get(event, {"clips": []}),
        "nfl_final_clips": lambda con, event: (finals or {}).get(event, []),
        "nhl_clips": lambda con, gid, final: (nhl or {}).get(gid, []),
    }


def run(days, **kw):
    return home_live.live(sqlite3.connect(":memory:"), now=NOW, loaders=loaders(days, **kw))


def test_a_game_still_live_after_central_midnight_stays_on_the_slate():
    days = {("nfl", YESTERDAY): [_game("401", "in", detail="4th - 2:00"), _game("402", "post", detail="Final")],
            ("nfl", TODAY): []}
    out = run(days)
    assert [(g["game_id"], g["carried"]) for g in out["scoreboard"]] == [("401", True)]


def test_a_delayed_game_from_yesterday_is_carried_but_a_plain_stale_pregame_row_is_not():
    days = {("nfl", YESTERDAY): [_game("401", "pre", status="STATUS_DELAYED", detail="Delayed"),
                                 _game("403", "pre", detail="7:15 PM")]}
    ids = [g["game_id"] for g in run(days)["scoreboard"]]
    assert ids == ["401"]


def test_schedule_exceptions_are_flagged_and_a_cancellation_is_never_final():
    days = {("nfl", TODAY): [_game("1", "post", status="STATUS_CANCELED", detail="Canceled"),
                             _game("2", "pre", status="STATUS_POSTPONED", detail="Postponed"),
                             _game("3", "in", detail="Rain delay"),
                             _game("4", "post", detail="Final/OT")]}
    flags = {g["game_id"]: g["flag"] for g in run(days)["scoreboard"]}
    assert flags == {"1": "canceled", "2": "postponed", "3": "delayed", "4": None}


def test_a_league_outage_is_named_so_the_page_keeps_its_previous_rows():
    def games(lg, day):
        if lg == "nba":
            raise RuntimeError("down")
        return [_game("401", "in")] if (lg, day) == ("nfl", TODAY) else []
    L = loaders({})
    L["games"] = games
    out = home_live.live(sqlite3.connect(":memory:"), now=NOW, loaders=L)
    assert out["failed"] == ["nba"]
    assert [g["game_id"] for g in out["scoreboard"]] == ["401"]


def test_clips_are_publisher_links_keyed_to_the_lp_game_and_deduped():
    days = {("nfl", TODAY): [_game("401873154", "post", detail="Final"), _game("401873155", "pre")]}
    clip = {"id": "abc", "title": "Abdullah goes ahead", "url": "https://www.nfl.com/videos/abdullah",
            "playId": "4018731544114", "type": "In Game Highlight", "thumbnail": "https://static.www.nfl.com/x",
            "duration": 31, "published": "2026-12-28T04:40:00Z"}
    comp = {"id": "def", "title": "Jaguars vs. Cowboys highlights", "url": "https://www.nfl.com/videos/game",
            "playId": None, "type": "Game Highlight", "published": "2026-12-28T05:10:00Z"}
    espn = {"id": "espn-9", "title": "Jaguars highlights", "url": "https://www.espn.com/video/clip/_/id/9",
            "playId": None, "duration": 90, "published": "2026-12-28T05:20:00Z", "expires": "2026-12-31T00:00:00Z"}
    out = run(days, catalog={"401873154": {"clips": [clip, clip, comp]}}, finals={"401873154": [espn]})
    rows = [(c["game_id"], c["provider"], c["clip_id"], c["kind"], c["play_id"]) for c in out["clips"]]
    assert rows == [("401873154", "nfl.com", "abc", "play", "4018731544114"),
                    ("401873154", "nfl.com", "def", "compilation", None),
                    ("401873154", "espn", "espn-9", "compilation", None)]
    assert all(c["playback"] == {"kind": "link"} for c in out["clips"])
    assert all(c["occurred_at"] is None for c in out["clips"])  # no source gives the play's wall clock


def test_no_clip_is_read_for_a_game_that_has_not_started():
    calls = []
    L = loaders({("nfl", TODAY): [_game("401873155", "pre")]})
    L["nfl_catalog"] = lambda event: calls.append(event) or {"clips": []}
    home_live.live(sqlite3.connect(":memory:"), now=NOW, loaders=L)
    assert calls == []


def test_one_broken_catalog_does_not_blank_the_others():
    days = {("nhl", TODAY): [_game("1", "in", home="CAR", away="PIT"), _game("2", "in", home="TOR", away="MTL")]}
    good = {"id": "espn-1", "title": "Sebastian Aho scores", "url": "https://www.espn.com/video/clip/_/id/1",
            "playId": "77", "published": "2026-12-29T02:00:00Z"}
    L = loaders(days)
    L["nhl_clips"] = lambda con, gid, final: [good] if gid == "2" else (_ for _ in ()).throw(ValueError("bad"))
    out = home_live.live(sqlite3.connect(":memory:"), now=NOW, loaders=L)
    assert [c["game_id"] for c in out["clips"]] == ["2"]
    assert "clips_nhl_1" in out["absent"]


def test_the_edition_keeps_yesterdays_finals_only_when_a_recap_names_them():
    days = {("nfl", YESTERDAY): [_game("402", "post", detail="Final"), _game("405", "post", detail="Final")],
            ("nfl", TODAY): [_game("410", "pre")]}
    L = {**loaders(days),
         "lead": lambda con, lg, gid, now: {"lead": None},
         "stories": lambda con, now: [{"id": "r", "kind": "recap", "league": "nfl", "game_id": "402", "title": "x"}],
         "around": lambda con, now: [], "board_props": lambda con, lg, gid, start: [],
         "provider_health": lambda con, lg, now: {}, "trending": lambda con, day: []}
    ed = home_edition.build(sqlite3.connect(":memory:"), now=NOW, loaders=L)
    assert [g["game_id"] for g in ed["recent_finals"]] == ["402"]
    assert [g["game_id"] for g in ed["scoreboard"]] == ["410"]


def test_stored_basketball_cuts_are_link_only_and_scoped_to_league_and_game():
    import json
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE game_summaries(league, espn_event_id, payload)")
    video = {"id": 5, "headline": "Game highlights", "duration": 91,
             "originalPublishDate": "2020-01-01T00:00:00Z",
             "timeRestrictions": {"embargoDate": "2020-01-01T00:00:00Z", "expirationDate": "2099-01-01T00:00:00Z"},
             "links": {"web": {"href": "https://www.espn.com/video/clip/_/id/5"}}}
    for league, event in [("nba", "1"), ("nba", "2"), ("ncaaf", "1")]:
        con.execute("INSERT INTO game_summaries VALUES(?,?,?)", (league, event, json.dumps({"videos": [video]})))
    slate = [dict(_game("1", "post"), league="nba"), dict(_game("2", "pre"), league="nba")]
    [clip] = home_live.clips_for(con, slate, {}, {})
    assert (clip["league"], clip["game_id"], clip["kind"], clip["duration"]) == ("nba", "1", "compilation", 91)
    assert clip["playback"] == {"kind": "link"}


def test_nfl_context_uses_only_existing_summary_and_exact_event():
    import espn_client
    import time
    from unittest.mock import patch
    event = "401873154"
    days = {("nfl", TODAY): [_game(event, "in")]}
    clip = dict(id="abc", title="Late score", url="https://www.nfl.com/videos/abc", playId=event + "4114")
    def get():
        return run(days, catalog={event: {"clips": [clip]}})["clips"][0]
    url = espn_client._SITE.format(path="football/nfl") + "/summary?event=" + event
    summary = {"header": {"id": event}, "plays": [
        dict(id=event+"4113", homeScore=21, awayScore=7, period={"number": 4}),
        dict(id=event+"4114", homeScore=21, awayScore=13, period={"number": 4}, clock={"displayValue": "1:15"},
             type={"text": "Passing Touchdown"})]}
    with patch.dict(espn_client._CACHE, {url: (time.time() + 10, summary)}), patch.object(espn_client, "summary") as upstream:
        assert get()["play_score"]["before"] == {"away": 7, "home": 21}
        summary["header"]["id"] = "wrong"
        assert get()["play_score"] is None
        upstream.assert_not_called()


def test_reel_snapshot_reaches_home_only_for_that_final():
    from unittest.mock import patch
    import os
    import json
    import home_reels
    import tempfile
    event = "401"
    days = {("nba", TODAY): [_game(event, "post", detail="Final", home="BOS", away="MIA", hs=99, as_=94)]}
    with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"LP_HOME_REELS": root + "/reels.json"}):
        row = dict(game_id=event, league="nba", provider="youtube", kind="compilation", headline="Game highlights",
                   clip_id="abcdefghijk", verified=NOW.isoformat(), source_url="https://www.youtube.com/watch?v=abcdefghijk",
                   playback={"kind": "youtube", "id": "abcdefghijk"})
        home_reels.location().write_text(json.dumps([row]))
        assert run(days)["clips"] == [row]
        days[("nba", TODAY)][0]["state"] = "in"
        assert not run(days)["clips"]
