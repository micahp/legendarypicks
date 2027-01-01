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


def test_previous_scores_are_separate_and_only_available_videos_are_linked():
    import json
    from settlement import stored_summary
    con = sqlite3.connect(":memory:")
    stored_summary.ensure_table(con)
    video = {"id": "123", "headline": "Game highlights", "originalPublishDate": "2026-12-29T04:00Z",
             "links": {"web": {"href": "https://www.espn.com/video/clip/_/id/123"}},
             "timeRestrictions": {"embargoDate": "2026-12-29T04:00Z", "expirationDate": "2026-12-29T07:00Z"}}
    con.execute("INSERT INTO game_summaries VALUES ('nba','401',?,'post',1,'x','fixture')",
                (json.dumps({"videos":[video]}),))
    inputs = loaders({("nba", YESTERDAY): [_game("401", "post", hs=106, as_=105),
                                           _game("402","post", "Canceled"), _game("403","post",hs=None)],
                      ("nba", TODAY): [_game("404","pre")]})
    out = home_live.live(con, NOW, inputs)
    assert [g["game_id"] for g in out["scoreboard"]] == ["404"]
    assert [g["game_id"] for g in out["previous_finals"]] == ["401"]
    assert out["previous_finals"][0]["highlight"]["url"] == video["links"]["web"]["href"]
    assert out["clips"] == []
    later = home_live.live(con, NOW + dt.timedelta(hours=1), inputs)
    assert "highlight" not in later["previous_finals"][0]
