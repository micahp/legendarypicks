"""The homepage edition (home_edition.py): one page joining pregame stories and prop research."""
import datetime as dt
import sqlite3

import home_edition
import story_lead

NOW = dt.datetime(2026, 12, 25, 20, 45, tzinfo=dt.timezone.utc)


def _game(lg, gid, start, state, away, home):
    return {"game_id": gid, "date": start, "state": state, "status": state,
            "home": {"abbrev": home, "name": home, "record": "9-5", "score": 0},
            "away": {"abbrev": away, "name": away, "record": "8-6", "score": 0}}


def _lead(lg, gid, player_id, player, team, market, line, windows, score=None):
    lead = {"league": lg, "game_id": gid, "header": f"{gid} header", "headline": f"{player} headline",
            "start_time": "2026-12-26T01:15:00Z",
            "featured": {"player_id": player_id, "player": player, "team": team, "market": market,
                         "market_label": market, "line": line, "provider": "PrizePicks",
                         "windows": [{"games": n, "cleared": k, "pushes": 0, "pct": round(100 * k / n)}
                                     for n, k in windows],
                         "chart": [], "last_five": []},
            "links": {"history": f"/player/{player_id}?league={lg}&market={market}&line={line}"}}
    if score is not None:
        lead["score"] = score
    return lead


def _prop(pid, name, team, market, line, side="over", source="prizepicks", t="2026-12-25T18:00:00Z"):
    return {"player_id": pid, "player_name": name, "player_team": team, "market": market,
            "line": line, "side": side, "source": source, "captured_at": t,
            "captured": story_lead._parse(t)}


def world(**over):
    games = {
        "nfl": [_game("nfl", "401873141", "2026-12-25T18:00Z", "in", "GB", "CHI"),
                _game("nfl", "401873143", "2026-12-26T01:15Z", "pre", "LAR", "SEA")],
        "nba": [_game("nba", "401909099", "2026-12-25T22:00Z", "pre", "PHI", "LAL")],
        "nhl": [], "ncaaf": [],
    }
    leads = {
        ("nfl", "401873141"): {"lead": _lead("nfl", "401873141", 1, "Caleb Williams", "CHI", "passing_yards",
                                            220.5, [(5, 5), (10, 9), (20, 18)], 0.9), "frozen": True},
        ("nfl", "401873143"): {"lead": _lead("nfl", "401873143", 4775, "Blake Corum", "LAR", "rushing_yards",
                                            72.5, [(5, 5), (10, 7), (20, 8)], 0.85), "frozen": False},
        ("nba", "401909099"): {"lead": _lead("nba", "401909099", 9, "Tyrese Maxey", "PHI", "assists",
                                            5.5, [(5, 0), (10, 3), (20, 8)]), "frozen": False},
    }
    props = {
        "401873143": [_prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5),
                      _prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "under"),
                      _prop(77, "Kenneth Walker III", "SEA", "rushing_yards", 61.5),
                      _prop(78, "Puka Nacua", "LAR", "receptions", 6.5),
                      _prop(79, "Aaron Donald", "MIN", "tackles", 3.5)],  # not on either team
        "401909099": [_prop(9, "Tyrese Maxey", "PHI", "assists", 5.5),
                      _prop(10, "LeBron James", "LAL", "points", 24.5, source="bovada")],
    }
    w = {"games": games, "leads": leads, "props": props,
         "trending": [], "around": [{"league": "nfl", "headline": "Charbonnet out", "url": "u",
                                     "source": "espn-nfl", "published": "2026-12-24T22:17:21Z",
                                     "layer": "injury"}],
         "health": {}}
    w.update(over)
    w["loaders"] = {
        "games": lambda lg, day: w["games"].get(lg, []),
        "lead": lambda con, lg, gid, now: w["leads"].get((lg, gid), {"lead": None}),
        "stories": lambda con, now: [{"id": "s1", "title": "Story"}],
        "around": lambda con, now: w["around"],
        "board_props": lambda con, lg, gid, start: w["props"].get(gid, []),
        "provider_health": lambda con, lg, now: w["health"],
        "trending": lambda con, day: w["trending"],
    }
    w["con"] = sqlite3.connect(":memory:")
    return w


def build(w):
    return home_edition.build(w["con"], now=NOW, loaders=w["loaders"])


def test_the_lead_is_the_best_upcoming_game_not_a_started_one():
    ed = build(world())
    assert ed["lead"]["featured"]["player"] == "Blake Corum"
    assert ed["lead"]["frozen"] is False
    # the started game's frozen lead is still a discovery, after the upcoming ones
    assert [d["featured"]["player"] for d in ed["discoveries"]] == ["Tyrese Maxey", "Caleb Williams"]


def test_a_lead_without_a_stored_score_is_ranked_from_its_windows():
    w = world()
    w["leads"][("nfl", "401873143")]["lead"]["score"] = 0.5
    ed = build(w)
    # Maxey has no stored score: 0/5 against 8/20 scores 0.4 + 0.25 (a clean streak) + 0.05
    # (a full 20 games) = 0.7, ahead of Corum's stored 0.5
    assert ed["lead"]["featured"]["player"] == "Tyrese Maxey"


def test_when_every_game_has_started_the_frozen_lead_is_served_as_frozen():
    w = world()
    for g in w["games"]["nfl"] + w["games"]["nba"]:
        g["state"] = "in"
    for v in w["leads"].values():
        v["frozen"] = True
    ed = build(w)
    assert ed["lead"]["frozen"] is True and ed["lead"]["featured"]["player"] == "Caleb Williams"


def test_free_research_cards_unlock_only_their_rows():
    ed = build(world())
    free = {(c["player"], c["market"]) for c in ed["free_research"]}
    assert ("Blake Corum", "rushing_yards") in free
    rows = home_edition.research(world()["con"], now=NOW, loaders=world()["loaders"])["rows"]
    corum = [r for r in rows if r["player"] == "Blake Corum"][0]
    walker = [r for r in rows if r["player"] == "Kenneth Walker III"][0]
    assert corum["free"] and [x["cleared"] for x in corum["windows"]] == [5, 7, 8]
    assert not walker["free"] and walker["windows"] is None and walker["line"] == 61.5


def test_the_board_keeps_only_players_in_the_game_and_names_every_market():
    rows = home_edition.research(world()["con"], now=NOW, loaders=world()["loaders"])["rows"]
    names = {r["player"] for r in rows}
    assert "Aaron Donald" not in names
    assert {r["market_label"] for r in rows if r["player"] == "Puka Nacua"} == {"Receptions"}


def test_the_board_leaves_out_a_provider_the_audit_rule_excludes():
    w = world(health={"bovada": {"rows": 900, "late": 700, "share": 0.78}})
    rows = home_edition.research(w["con"], now=NOW, loaders=w["loaders"])["rows"]
    assert "LeBron James" not in {r["player"] for r in rows}


def test_missing_provider_health_withholds_only_the_affected_leagues_research():
    w = world()

    def health(con, league, now):
        if league == "nba":
            raise home_edition.ProviderHealthUnavailable("NBA provider health unavailable")
        return {}

    w["loaders"]["provider_health"] = health
    edition = build(w)
    assert {game["league"] for game in edition["scoreboard"]} == {"nba", "nfl"}
    assert {row["league"] for row in edition["research"]["rows"]} == {"nfl"}
    assert "research_nba" in edition["absent"]
    research = home_edition.research(w["con"], league="nba", now=NOW, loaders=w["loaders"], edition=edition)
    assert research["rows"] == []
    assert research["absent"]["research_nba"] == "NBA provider health unavailable"


def test_edition_cache_expires_when_published_provider_health_changes(monkeypatch):
    import prop_provider_health
    from routers import home

    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE prop_games(id INTEGER, league TEXT, start_time TEXT);
        CREATE TABLE props(game_id INTEGER, source TEXT, captured_at TEXT);
    """)
    now = dt.datetime.now(dt.timezone.utc)
    monkeypatch.setattr(home, "_edition_cache", {"payload": None, "at": 0.0, "health_revision": None})
    builds = []

    def build_edition(con, now):
        builds.append(prop_provider_health.revision(con, now))
        return {"revision": builds[-1]}

    monkeypatch.setattr(home_edition, "build", build_edition)
    prop_provider_health.publish(con, ("nba",), now - dt.timedelta(minutes=31))
    first = home._edition(con)
    assert first["revision"] is not None
    assert home._edition(con) is first

    prop_provider_health.publish(con, ("nba",), now - dt.timedelta(minutes=1))
    second = home._edition(con)
    assert second["revision"] != first["revision"]
    assert home._edition(con) is second

    con.execute("DELETE FROM prop_provider_health")
    assert home._edition(con) == {"revision": None}
    assert len(builds) == 3


def test_a_started_game_has_no_rows_on_the_research_board():
    rows = home_edition.research(world()["con"], now=NOW, loaders=world()["loaders"])["rows"]
    assert all(r["game_id"] != "401873141" for r in rows)


def test_search_matches_player_team_and_market_words():
    w = world()
    res = home_edition.research(w["con"], q="corum rush", now=NOW, loaders=w["loaders"])
    assert [r["player"] for r in res["rows"]] == ["Blake Corum"]
    res = home_edition.research(w["con"], league="nba", now=NOW, loaders=w["loaders"])
    assert {r["league"] for r in res["rows"]} == {"nba"}


def test_trending_is_absent_until_research_is_opened_then_counts_opens():
    w = world()
    ed = build(w)
    assert ed["trending"] == [] and ed["absent"]["trending"] == "no research opened yet today"
    con = sqlite3.connect(":memory:")
    for _ in range(3):
        assert home_edition.record_open(con, "nfl", 4775, "rushing_yards", NOW)
    assert home_edition.record_open(con, "nba", 9, "assists", NOW)
    assert not home_edition.record_open(con, "nfl", 4775, "rushing yards; drop", NOW)
    w["loaders"]["trending"] = lambda c, day: home_edition.load_trending(con, day)
    ed = build(w)
    assert [(t["market"], t["opens"]) for t in ed["trending"]] == [("rushing_yards", 3), ("assists", 1)]
    assert ed["trending"][0]["line"] == 72.5


def test_a_league_outage_is_named_not_blank():
    w = world()
    def games(lg, day):
        if lg == "nba":
            raise RuntimeError("down")
        return w["games"].get(lg, [])
    w["loaders"]["games"] = games
    ed = build(w)
    assert ed["absent"]["scoreboard_nba"].startswith("scoreboard read failed")
    assert {g["league"] for g in ed["scoreboard"]} == {"nfl"}


def test_images_come_from_the_library_by_player_team_opponent_and_slot():
    import editorial_images
    w = world()
    seen = []

    def image(con, request, now):
        seen.append(request)
        approved = {("4775", "SEA", "hero")}
        key = (request["player"], request["opponent"], request["slot"])
        return {"image": {"id": "x", "url": "/editorial/x.jpg"} if key in approved else None}
    w["loaders"]["image"] = image
    ed = build(w)
    assert ed["lead"]["images"] == {"hero": {"id": "x", "url": "/editorial/x.jpg"}, "mobile": None}
    assert all(d["images"] == {"story": None, "hero": None, "mobile": None} for d in ed["discoveries"])
    # the opponent is the other team in the game, read from the scoreboard; the queue priority
    # follows the place on the page (lead 1, discoveries 2)
    keys = ("league", "player", "team", "opponent", "slot", "priority")
    got = [{k: r[k] for k in keys} for r in seen]
    assert {"league": "nfl", "player": "4775", "team": "LAR", "opponent": "SEA", "slot": "hero", "priority": 1} in got
    assert {"league": "nba", "player": "9", "team": "PHI", "opponent": "LAL", "slot": "story", "priority": 2} in got
    assert next(r for r in seen if r["slot"] == "hero")["name"] == "Blake Corum"


def test_a_library_failure_leaves_the_page_on_team_colors():
    w = world()
    def broken(con, request, now):
        raise OSError("media folder missing")
    w["loaders"]["image"] = broken
    ed = build(w)
    assert ed["lead"]["images"]["hero"] is None and ed["absent"]["images"].startswith("image library unavailable")


def test_a_finished_nfl_day_keyed_by_nflverse_ids_still_finds_its_leads():
    w = world()
    w["games"]["nfl"][1]["game_id"] = "2026_16_LA_SEA"
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE nfl_schedule(game_id TEXT, espn REAL)")
    con.execute("INSERT INTO nfl_schedule VALUES ('2026_16_LA_SEA', 401873143.0)")
    w["con"] = con
    ed = build(w)
    assert ed["lead"]["featured"]["player"] == "Blake Corum"
    assert any(g["game_id"] == "401873143" and g["link"] == "/game/nfl/401873143" for g in ed["scoreboard"])


def test_games_come_out_of_the_scoreboard_route_response(monkeypatch):
    """The route answers with a JSONResponse. Reading it as a list blanked the whole page."""
    from routers.games import scoreboard as route
    game = _game("nba", "1", "2026-12-26T01:15:00Z", "pre", "BOS", "NYK")
    monkeypatch.setattr(route, "_scoreboard_snapshot", lambda lg, day: ([game], 5))
    day = dt.date.today().isoformat()
    assert [g["game_id"] for g in home_edition.load_games("nba", day)] == ["1"]


def test_a_recap_story_keeps_the_photo_chosen_for_its_headline_and_queues_nothing():
    """NFL recap photos (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md): Home passes the
    recap's own image and score graphic through unchanged and asks the library for nothing."""
    w = world()
    seen = []
    w["loaders"]["image"] = lambda con, request, now: seen.append(request) or {"image": None}
    photo = {"id": "commons:9000", "tier": 2, "archive_caption": "File photo · Nov 7, 2024"}
    graphic = {"kind": "score", "away": {"abbrev": "CLE", "score": 20}, "home": {"abbrev": "BAL", "score": 23}}
    w["loaders"]["stories"] = lambda con, now: [{"id": "game:nfl:401873149:recap", "kind": "recap", "league": "nfl",
                                                "game_id": "401873149", "title": "Justice Hill runs for 102 yards",
                                                "image": photo, "fallback": graphic,
                                                "lead": {"featured": {"player_id": 1, "team": "BAL"}}}]
    ed = build(w)
    story, = ed["stories"]
    assert story["image"] is photo and story["fallback"] is graphic
    assert not [r for r in seen if r["team"] == "BAL"]


def test_home_only_sends_one_ranked_card_per_game():
    w = world()
    for result in w["leads"].values():
        result["lead"]["alternatives"] = [{"headline": "Same game"}]
    ed = build(w)
    slides = [ed["lead"], *ed["discoveries"]]
    assert all("alternatives" not in slide for slide in slides)
    assert [(s["league"], s["game_id"]) for s in slides] == [
        (c["league"], c["game_id"]) for c in ed["free_research"]]


def _asks(w):
    asked = {"player": [], "team": []}
    w["loaders"]["image"] = lambda con, r, now: asked["player"].append((r["player"], r["team"], r["slot"])) or {"image": None}
    w["loaders"]["team_image"] = lambda con, lg, teams, slot, now: asked["team"].append((lg, teams, slot)) or {"id": "t"}
    return asked


def _finish(w, subject):
    w["games"]["nfl"] = w["games"]["nfl"][:0] + [g for g in w["games"]["nfl"] if g["game_id"] == "401873143"]
    w["games"]["nba"] = []
    lead = w["leads"][("nfl", "401873143")]
    w["leads"][("nfl", "401873143")] = {**lead, "frozen": True, "current": {
        "phase": "final", "headline": "Final", "team": "SEA", "rank": 50, "resolution": None, "subject": subject}}


def test_a_finished_lead_shows_the_player_in_its_headline_not_the_pregame_player():
    w = world()
    asked = _asks(w)
    _finish(w, {"kind": "player", "lp_id": "77", "team": "SEA", "name": "Kenneth Walker III"})
    ed = build(w)
    assert asked["player"] == [("77", "SEA", "hero"), ("77", "SEA", "mobile")]
    assert ed["lead"]["images"] == {"hero": None, "mobile": None}  # no other player under his headline
    assert not asked["team"]


def test_a_finished_team_headline_shows_a_player_of_the_winner_first():
    w = world()
    asked = _asks(w)
    _finish(w, {"kind": "team", "lp_id": None, "team": "SEA"})
    ed = build(w)
    assert ed["lead"]["images"] == {"hero": {"id": "t"}, "mobile": {"id": "t"}}
    assert [t[1][0] for t in asked["team"]] == ["SEA", "SEA"] and not asked["player"]


def test_previews_for_tomorrow_get_a_photo_too():
    w = world()
    asked = _asks(w)
    w["loaders"]["game"] = lambda con, lg, gid: {"home": {"abbrev": "CHA"}, "away": {"abbrev": "ORL"}}
    preview = {"kind": "preview", "league": "nba", "game_id": "401910212", "title": "What to watch"}
    w["loaders"]["stories"] = lambda con, now: [
        dict(preview), {**preview, "lead": {"featured": {"player_id": 5, "team": "ORL", "player": "Paolo Banchero"}}}]
    team, player = build(w)["stories"]
    assert team["image"] == {"id": "t"} and asked["team"] == [("nba", ["CHA", "ORL"], "story")]
    assert player["image"] is None and ("5", "ORL", "story") in asked["player"]
