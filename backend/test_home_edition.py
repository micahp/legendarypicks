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
    assert all(d["images"] == {"story": None} for d in ed["discoveries"])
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


def _priced(pid, name, team, market, line, side, source, odds, t="2026-12-25T18:00:00Z"):
    return {**_prop(pid, name, team, market, line, side, source, t), "odds": odds}


def _priced_world():
    w = world()
    w["props"]["401873143"] += [
        # the PrizePicks price is nominal (-137 both sides) and never counts as odds
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "over", "rotowire:prizepicks", -137),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "under", "rotowire:prizepicks", -137),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "over", "rotowire:draftkings-sb", -115),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "under", "rotowire:draftkings-sb", -105),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "over", "rotowire:betmgm-sb", 105),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "under", "rotowire:betmgm-sb", -135),
        # FanDuel moved to 73.5 at its last capture: its earlier 72.5 price was not on offer
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "over", "rotowire:fanduel-sb", 150,
                t="2026-12-25T12:00:00Z"),
        _priced(4775, "Blake Corum", "LAR", "rushing_yards", 73.5, "over", "rotowire:fanduel-sb", -110),
        _priced(77, "Kenneth Walker III", "SEA", "rushing_yards", 61.5, "over", "bovada", -120),
        _priced(77, "Kenneth Walker III", "SEA", "rushing_yards", 61.5, "under", "bovada", -110),
    ]
    return w


def test_odds_are_the_best_sportsbook_price_on_the_exact_line_at_each_books_last_capture():
    w = _priced_world()
    rows = home_edition.research(w["con"], now=NOW, loaders=w["loaders"])["rows"]
    corum = [r for r in rows if r["player"] == "Blake Corum"][0]
    assert corum["odds"] == {"over": {"price": 105, "book": "BetMGM"},
                             "under": {"price": -105, "book": "DraftKings"}, "books": 2}
    nacua = [r for r in rows if r["player"] == "Puka Nacua"][0]
    assert nacua["odds"] is None and nacua["ev"] is None  # only a DFS line: no price, no EV


def test_ev_uses_the_last_20_hit_rate_at_the_best_price_for_the_better_side():
    w = _priced_world()
    rows = home_edition.research(w["con"], now=NOW, loaders=w["loaders"])["rows"]
    corum = [r for r in rows if r["player"] == "Blake Corum"][0]
    # over in 8 of 20: over EV 0.4 x 1.05 - 0.6 = -0.18; under EV 0.6 x (100/105) - 0.4 = +0.1714
    assert corum["ev"]["side"] == "under" and corum["ev"]["games"] == 20
    assert corum["ev"]["pct"] == 17.1 and corum["ev"]["book"] == "DraftKings"
    assert home_edition.ev_of([{"games": 5, "cleared": 5, "pushes": 0, "pct": 100}], corum["odds"]) is None
    # a push returns the stake: 10 games, 5 over, 1 push, 4 under, at +100 both sides
    even = {"over": {"price": 100, "book": "X"}, "under": {"price": 100, "book": "X"}}
    ev = home_edition.ev_of([{"games": 10, "cleared": 5, "pushes": 1, "pct": 50}], even)
    assert ev["side"] == "over" and ev["value"] == 0.1


def test_a_locked_row_shows_its_odds_but_not_its_ev():
    w = _priced_world()
    rows = home_edition.research(w["con"], now=NOW, loaders=w["loaders"])["rows"]
    walker = [r for r in rows if r["player"] == "Kenneth Walker III"][0]
    assert walker["odds"]["over"] == {"price": -120, "book": "Bovada"}
    assert walker["windows"] is None and walker["ev"] is None


def test_sorting_puts_blanks_last_in_both_directions_and_breaks_ties_by_player():
    rows = [{"player": "B", "market": "m", "line": 2.0, "odds": None, "ev": {"value": 0.1}, "windows": None},
            {"player": "A", "market": "m", "line": 2.0, "odds": None, "ev": None, "windows": None},
            {"player": "C", "market": "m", "line": 9.0, "odds": None, "ev": {"value": -0.2}, "windows": None}]
    assert [r["player"] for r in home_edition.sort_rows(rows, "ev", "desc")] == ["B", "C", "A"]
    assert [r["player"] for r in home_edition.sort_rows(rows, "ev", "asc")] == ["C", "B", "A"]
    assert [r["player"] for r in home_edition.sort_rows(rows, "line", "asc")] == ["A", "B", "C"]
    assert [r["player"] for r in home_edition.sort_rows(rows, "", "desc")] == ["B", "A", "C"]


def test_a_pro_sort_by_ev_ranks_every_matching_row_not_only_the_page():
    w = _priced_world()
    home_edition._windows_cache.clear()
    calls = []

    def history(lg, pid, market, line):
        calls.append(pid)
        # Walker cleared 61.5 in 15 of his last 20
        values = [70.0] * 15 + [40.0] * 5 if pid == 77 else [10.0] * 20
        return {"games": [{"date": f"2026-12-{i + 1:02d}", "value": v} for i, v in enumerate(values)]}
    w["loaders"]["history"] = history
    out = home_edition.research(w["con"], now=NOW, loaders=w["loaders"], pro=True, sort="ev", limit=1)
    assert out["total"] > 1 and out["sort"] == "ev" and out["dir"] == "desc"
    top = out["rows"][0]
    # Walker over: 0.75 x (100/120) - 0.25 = +0.375, the best on the board
    assert top["player"] == "Kenneth Walker III" and top["ev"]["side"] == "over" and top["ev"]["pct"] == 37.5
    home_edition.research(w["con"], now=NOW, loaders=w["loaders"], pro=True, sort="ev", limit=1)
    assert calls.count(77) == 1  # the second sort reads the day's cache
