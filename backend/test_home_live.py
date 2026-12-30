"""The homepage live refresh (home_live.py) and the slate rules it shares with the edition."""
import datetime as dt
import json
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


# ── the started game's card shows the game page's last pregame line ─────────────────────────

def _lead_db(rows):
    con = sqlite3.connect(":memory:")
    con.execute("""CREATE TABLE game_story_lead(league TEXT, game_id TEXT, payload TEXT, evidence_hash TEXT,
        built_at TEXT, checked_at TEXT, withheld INTEGER DEFAULT 0, input_hash TEXT, evaluation TEXT,
        PRIMARY KEY(league, game_id))""")
    for lg, gid, payload, withheld in rows:
        con.execute("INSERT INTO game_story_lead(league,game_id,payload,built_at,withheld) VALUES(?,?,?,?,?)",
                    (lg, gid, json.dumps(payload), "2026-12-29T23:05:00Z", withheld))
    return con


def _stored_lead(gid, player, line, captured, start="2026-12-30T00:00:00Z"):
    return {"league": "nhl", "game_id": gid, "header": f"{gid} header", "headline": f"{player} cleared {line}.",
            "body": "b", "window_title": "", "window_text": "", "caveat": "c", "stakes": [], "start_time": start,
            "featured": {"player_id": 25766, "player": player, "team": "DET", "market": "shots",
                         "market_label": "Shots on goal", "line": line, "side": "over", "provider": "BetMGM (via RotoWire)",
                         "provider_source": "rotowire:betmgm-sb", "captured_at": captured,
                         "windows": [{"games": 5, "cleared": 2, "pct": 40}], "chart": [], "last_five": []},
            "alternatives": [{"headline": "same-game alternative"}],
            "links": {"history": "/player/25766?league=nhl&market=shots&line=1.5", "props": "/game/nhl/x#props",
                      "share": f"/game/nhl/{gid}?story=lead"}}


def test_a_started_featured_game_carries_the_game_pages_last_pregame_lead():
    # Dec 29: DET at NYR (401893022) is live; the morning edition featured Dach points 0.5,
    # captured Dec 28. The game page's last pregame lead is Dach shots 1.5, captured Dec 29.
    live_now = dt.datetime(2026, 12, 30, 1, 0, tzinfo=dt.timezone.utc)
    day = "2026-12-29"
    games = [_game("401893022", "in", detail="2nd", home="NYR", away="DET", date="2026-12-30T00:00Z"),
             _game("401893023", "in", detail="2nd", home="PIT", away="CAR", date="2026-12-30T00:00Z"),
             _game("401893026", "pre", detail="9:00 PM", home="COL", away="STL", date="2026-12-30T02:00Z"),
             _game("401893027", "in", detail="1st", home="UTA", away="NJ", date="2026-12-30T00:00Z")]
    con = _lead_db([
        ("nhl", "401893022", _stored_lead("401893022", "Kirby Dach", 1.5, "2026-12-29T19:06:41Z"), 0),
        # Withheld rows and lines last seen after the start are never served.
        ("nhl", "401893023", _stored_lead("401893023", "Withheld", 0.5, "2026-12-29T19:06:41Z"), 1),
        ("nhl", "401893027", _stored_lead("401893027", "After start", 0.5, "2026-12-30T00:05:00Z"), 0),
        # A game that has not started keeps the edition's own lead.
        ("nhl", "401893026", _stored_lead("401893026", "Upcoming", 2.5, "2026-12-29T19:06:41Z", "2026-12-30T02:00:00Z"), 0),
    ])
    L = loaders({("nhl", day): games})
    L["edition_leads"] = lambda con: {("nhl", "401893022"), ("nhl", "401893023"), ("nhl", "401893026"), ("nhl", "401893027")}
    out = home_live.live(con, now=live_now, loaders=L)
    assert [(l["game_id"], l["featured"]["player"], l["featured"]["line"]) for l in out["leads"]] == \
        [("401893022", "Kirby Dach", 1.5)]
    card = out["leads"][0]
    assert card["featured"]["captured_at"] == "2026-12-29T19:06:41Z"
    assert card["updated_at"] == "2026-12-29T23:05:00Z"
    assert "alternatives" not in card and "provider_source" not in card["featured"]
    # A game the edition did not feature is not read at all.
    L["edition_leads"] = lambda con: set()
    assert home_live.live(con, now=live_now, loaders=L)["leads"] == []


def test_no_stored_leads_table_means_no_leads_and_no_error():
    L = loaders({("nfl", TODAY): [_game("401", "in")]})
    L["edition_leads"] = lambda con: {("nfl", "401")}
    out = home_live.live(sqlite3.connect(":memory:"), now=NOW, loaders=L)
    assert out["leads"] == [] and "leads" not in out["absent"]


def test_featured_games_come_from_the_published_edition_next_to_the_database(tmp_path):
    import home_edition_store
    db = tmp_path / "picks.db"
    con = sqlite3.connect(db)
    edition = {"contract": "home-edition-v1", "day": "2026-12-29",
               "lead": {"league": "nba", "game_id": "401910215"}, "discoveries": [{"league": "nhl", "game_id": 401893023}]}
    home_edition_store.publish(str(db), edition, [])
    assert home_live.load_edition_leads(con) == {("nba", "401910215"), ("nhl", "401893023")}
    assert home_live.load_edition_leads(sqlite3.connect(tmp_path / "other.db")) == set()
