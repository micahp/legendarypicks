"""The pregame story lead (docs/STRATEGY-pregame-stories.md).

Uses Blake Corum's real December 2026 rushing log, as LP's prop history served it on
2026-12-25, and the 72.5 line in the strategy document's example.
"""
import datetime as dt
import json
import sqlite3

import pytest

import prop_provider_health
import story_lead

NOW = dt.datetime(2026, 12, 25, 18, 0, tzinfo=dt.timezone.utc)
START = "2026-12-26T01:15Z"  # Rams at Seahawks, 7:15 p.m. CT on Christmas

CORUM = [  # newest first: date, opponent, rushing yards (LP /api/props/history, 2026-12-25)
    ("2026-12-20", "DAL", 149), ("2026-12-13", "SF", 93), ("2026-12-03", "KC", 107),
    ("2026-11-25", "GB", 184), ("2026-11-15", "ARI", 100), ("2026-11-08", "WSH", 58),
    ("2026-11-01", "LAC", 73), ("2026-10-25", "LV", 93), ("2026-10-18", "ARI", 42),
    ("2026-10-12", "BUF", 19), ("2026-10-04", "PHI", 14), ("2026-09-27", "DEN", 15),
    ("2026-09-21", "NYG", 79), ("2026-09-10", "SF", 54), ("2026-01-25", "SEA", 55),
    ("2026-01-18", "CHI", 19), ("2026-01-10", "CAR", 45), ("2026-01-04", "ARI", 59),
    ("2025-12-29", "ATL", 18), ("2025-12-18", "SEA", 48), ("2025-12-14", "DET", 71),
    ("2025-12-07", "ARI", 128),
]


def _prop(pid, name, team, market, line, captured, source="prizepicks"):
    return {"player_id": pid, "player_name": name, "player_team": team, "market": market,
            "line": line, "side": "over", "source": source, "captured_at": captured,
            "captured": story_lead._parse(captured)}


@pytest.fixture
def world():
    w = {
        "game": {"game_id": "401873143", "state": "pre", "start_time": START, "season": 2026,
                 "home": {"abbrev": "SEA", "name": "Seattle Seahawks", "record": "9-5"},
                 "away": {"abbrev": "LAR", "name": "Los Angeles Rams", "record": "8-6"},
                 "fetched_at": "2026-12-25T17:55:00Z"},
        "props": [_prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "2026-12-25T12:36:13Z")],
        "history": {4775: CORUM},
        "logs_through": {"LAR": "2026-12-20", "SEA": "2026-12-21"},
        "last_final": {"LAR": "2026-12-20", "SEA": "2026-12-21"},
        "strength": {"SEA": {"streak": "W3"}, "LAR": {"streak": "W1"}},
    }

    def history(lg, pid, market, line):
        return {"games": [{"date": d, "opponent": o, "value": v, "home": None}
                          for d, o, v in w["history"].get(pid, [])]}

    def props(con, lg, gid, start):
        # the real loader drops captures at or after the start; the fixture models the
        # rows a database would hold, so apply the same rule
        return [p for p in w["props"] if p["captured"] < start]

    w["loaders"] = {
        "game": lambda con, lg, gid: dict(w["game"]),
        "props": props,
        "history": history,
        "team_logs_through": lambda con, lg, team: w["logs_through"].get(team),
        "last_final": lambda con, lg, team, before: w["last_final"].get(team),
        "strength": lambda lg, team: w["strength"].get(team),
        "stakes": lambda lg, a, b, season: [],
        "provider_health": lambda con, lg, now: {},
    }
    w["con"] = sqlite3.connect(":memory:")
    w["con"].row_factory = sqlite3.Row
    return w


def lead_of(w, now=NOW):
    return story_lead.refresh_lead(w["con"], "nfl", "401873143", now=now, loaders=w["loaders"])


def test_the_corum_example_is_reproduced_from_the_log(world):
    lead = lead_of(world)["lead"]
    assert lead["headline"] == "Blake Corum ran for 633 yards in five games. Tonight’s line is 72.5."
    assert "Corum averaged 126.6 yards over the last five games." in lead["body"]
    assert "Even the lowest total, 93 against SF, cleared 72.5 by 20.5." in lead["body"]
    assert lead["window_title"] == "How far back you look matters."
    assert lead["window_text"] == ("Corum cleared 72.5 in 5 of the last five games, 7 of the last ten "
                                   "and 8 of the last 20. That means Corum cleared it 3 times in the "
                                   "preceding 15 games.")
    f = lead["featured"]
    assert [(w["games"], w["cleared"], w["pct"]) for w in f["windows"]] == [(5, 5, 100), (10, 7, 70), (20, 8, 40)]
    assert [(r["opponent"], r["value"], r["diff"]) for r in f["last_five"]] == [
        ("DAL", 149, 76.5), ("SF", 93, 20.5), ("KC", 107, 34.5), ("GB", 184, 111.5), ("ARI", 100, 27.5)]
    assert f["provider"] == "PrizePicks" and f["captured_at"] == "2026-12-25T12:36:13Z"
    assert lead["header"] == "Los Angeles Rams at Seattle Seahawks · Fri, Dec 25 · 7:15 pm CT"
    assert lead["stakes"][0] == "The Seattle Seahawks enter at 9-5 on a three-game winning streak."
    assert lead["links"]["history"] == "/player/4775?league=nfl&market=rushing_yards&line=72.5"


def test_a_line_captured_after_the_start_is_not_a_pregame_line(world):
    world["props"] = [_prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "2026-12-26T01:20:00Z")]
    out = lead_of(world)
    assert out["lead"] is None and out["status"] == "no_verified_featured_prop"


def test_a_player_not_on_either_team_is_never_featured(world):
    world["props"] = [_prop(4775, "Blake Corum", "MIN", "rushing_yards", 72.5, "2026-12-25T12:36:13Z")]
    assert lead_of(world)["lead"] is None


def test_a_team_whose_latest_box_score_has_not_landed_is_withheld(world):
    world["last_final"]["LAR"] = "2026-12-24"  # a final the logs do not hold yet
    out = lead_of(world)
    assert out["lead"] is None and out["stale_teams"]["LAR"]["logs_through"] == "2026-12-20"


def test_a_newly_final_game_changes_the_lead_and_its_time(world):
    first = lead_of(world)["lead"]
    later = NOW + dt.timedelta(minutes=20)
    world["history"][4775] = [("2026-12-24", "ARI", 20)] + CORUM
    world["logs_through"]["LAR"] = "2026-12-24"
    world["last_final"]["LAR"] = "2026-12-24"
    second = lead_of(world, now=later)["lead"]
    assert second["headline"] != first["headline"]
    assert second["updated_at"] != first["updated_at"]


def test_unchanged_evidence_never_moves_the_timestamp(world):
    first = lead_of(world)["lead"]
    second = lead_of(world, now=NOW + dt.timedelta(minutes=20))["lead"]  # past the recheck window
    assert second == first and second["updated_at"] == first["updated_at"]


def test_cached_single_card_is_refreshed_before_kickoff(world):
    lead_of(world)
    con = world["con"]
    legacy = json.loads(con.execute("SELECT payload FROM game_story_lead").fetchone()[0])
    legacy.pop("alternatives")
    con.execute("UPDATE game_story_lead SET payload=?, evidence_hash=?",
                (json.dumps(legacy), story_lead._fingerprint(legacy)))

    assert lead_of(world, now=NOW + dt.timedelta(seconds=5))["lead"]["alternatives"] == []


def test_a_moved_line_rebuilds_every_comparison(world):
    lead_of(world)
    world["props"].append(_prop(4775, "Blake Corum", "LAR", "rushing_yards", 99.5, "2026-12-25T17:00:00Z"))
    moved = lead_of(world, now=NOW + dt.timedelta(minutes=20))["lead"]
    assert moved["featured"]["line"] == 99.5
    assert "line is 99.5" in moved["headline"]
    assert [w["cleared"] for w in moved["featured"]["windows"]] == [4, 4, 4]
    assert "99.5 threshold" in moved["caveat"]


def test_a_late_scratch_without_a_line_withholds_the_stored_lead(world):
    lead_of(world)
    world["props"] = []  # the book pulled the player's markets
    out = lead_of(world, now=NOW + dt.timedelta(minutes=20))
    assert out["lead"] is None
    # and News stops titling the preview with it
    assert story_lead.stored_headlines(world["con"], [("nfl", "401873143")]) == {}


def test_kickoff_freezes_the_pregame_version(world):
    pregame = lead_of(world)["lead"]
    world["game"]["state"] = "in"
    world["props"].append(_prop(4775, "Blake Corum", "LAR", "rushing_yards", 99.5, "2026-12-25T17:00:00Z"))
    out = lead_of(world, now=NOW + dt.timedelta(hours=8))
    assert out["frozen"] is True and out["lead"] == pregame


def test_rotowire_relayed_book_is_named():
    assert story_lead.provider_label("rotowire:hardrock-sb") == "Hard Rock (via RotoWire)"
    assert story_lead.provider_label("prizepicks") == "PrizePicks"


def _side(row, side, odds):
    return {**row, "side": side, "odds": odds}


def test_alternate_lines_resolve_to_the_main_line(world):
    # The prop history audit's rule: in the provider's last capture, the two-sided line
    # priced closest to even money is the main line.
    t = "2026-12-25T12:36:13Z"
    rows = []
    for line, over, under in ((52.5, -300, 230), (72.5, -115, -105), (92.5, 210, -270)):
        base = _prop(4775, "Blake Corum", "LAR", "rushing_yards", line, t, "bovada")
        rows += [_side(base, "over", over), _side(base, "under", under)]
    world["props"] = rows
    assert lead_of(world)["lead"]["featured"]["line"] == 72.5


def test_several_one_sided_lines_have_no_main_line_and_the_next_provider_is_used(world):
    t = "2026-12-25T12:36:13Z"
    world["props"] = [
        {**_prop(4775, "Blake Corum", "LAR", "rushing_yards", 52.5, t, "prizepicks"), "odds": -300},
        {**_prop(4775, "Blake Corum", "LAR", "rushing_yards", 92.5, t, "prizepicks"), "odds": 210},
        _prop(4775, "Blake Corum", "LAR", "rushing_yards", 73.5, t, "underdog"),
    ]
    lead = lead_of(world)["lead"]
    assert lead["featured"]["line"] == 73.5 and lead["featured"]["provider"] == "Underdog"


def test_only_the_last_pregame_capture_counts(world):
    world["props"] = [
        _prop(4775, "Blake Corum", "LAR", "rushing_yards", 70.5, "2026-12-25T09:00:00Z"),
        _prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, "2026-12-25T12:36:13Z"),
    ]
    assert lead_of(world)["lead"]["featured"]["line"] == 72.5


def test_a_provider_that_keeps_its_board_up_after_the_start_is_not_used(world):
    t = "2026-12-25T12:36:13Z"
    world["props"] = [
        _prop(4775, "Blake Corum", "LAR", "rushing_yards", 77.5, t, "bovada"),
        _prop(4775, "Blake Corum", "LAR", "rushing_yards", 72.5, t, "rotowire:prizepicks"),
    ]
    # bovada ranks ahead of a RotoWire relay in PROVIDER_ORDER, but most of its recent rows
    # were still on the board after kickoff
    world["loaders"]["provider_health"] = lambda con, lg, now: {
        "bovada": {"rows": 1000, "late": 440, "share": 0.44},
        "rotowire": {"rows": 1000, "late": 0, "share": 0.0}}
    lead = lead_of(world)["lead"]
    assert lead["featured"]["line"] == 72.5
    assert lead["excluded_providers"] == ["bovada"]


def test_provider_health_reads_the_late_share_from_the_rows():
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT,
          away TEXT, espn_event_id TEXT, start_time TEXT);
        CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INTEGER, player_id INTEGER,
          market TEXT, line REAL, side TEXT, source TEXT, captured_at TEXT);
        INSERT INTO prop_games VALUES (1, 'nba', '2026-12-23', 'BOS', 'MIA', 'x', '2026-12-24T00:30:00Z');
    """)
    rows = [("bovada", "2026-12-24T01:30:00+00:00")] * 60 + [("bovada", "2026-12-23T23:00:00+00:00")] * 40
    rows += [("rotowire:draftkings-sb", "2026-12-23T23:40:00+00:00")] * 80
    con.executemany("INSERT INTO props(game_id, player_id, market, line, side, source, captured_at) "
                    "VALUES (1, 1, 'points', 20.5, 'over', ?, ?)", rows)
    con.commit()
    prop_provider_health.publish(con, ("nba", "mlb"), NOW)
    health = story_lead.load_provider_health(con, "nba", NOW)
    assert health["bovada"] == {"rows": 100, "late": 60, "share": 0.6}
    assert health["rotowire"]["share"] == 0.0
    assert story_lead.unusable_providers(health) == {"bovada"}
    assert story_lead.load_provider_health(con, "mlb", NOW) == {}
    with pytest.raises(prop_provider_health.ProviderHealthUnavailable, match="missing or expired"):
        story_lead.load_provider_health(con, "nba", NOW + dt.timedelta(hours=2))

    # The failed recomputation cannot replace the last successful publication.
    con.execute("DROP TABLE props")
    with pytest.raises(sqlite3.OperationalError):
        prop_provider_health.publish(con, ("nba", "mlb"), NOW + dt.timedelta(minutes=30))
    assert prop_provider_health.revision(con, NOW) == story_lead._iso(NOW)
    assert story_lead.load_provider_health(con, "nba", NOW) == health


def test_publication_rechecks_cached_game_leads_and_news_previews(world):
    con = world["con"]
    con.executescript("""
        CREATE TABLE prop_games(id INTEGER, league TEXT, start_time TEXT);
        CREATE TABLE props(game_id INTEGER, source TEXT, captured_at TEXT);
        INSERT INTO prop_games VALUES (1, 'nfl', '2026-12-24T00:00:00Z');
    """)
    world["loaders"]["provider_health"] = story_lead.load_provider_health
    keys = {("nfl", "401873143")}
    assert lead_of(world)["status"] == "provider_health_unavailable"
    prop_provider_health.publish(con, ("nfl",), NOW)
    assert lead_of(world)["lead"]["featured"]["provider_source"] == "prizepicks"
    assert story_lead.stored_headlines(con, list(keys), preview_keys=keys, now=NOW)

    con.executemany("INSERT INTO props VALUES(1, 'prizepicks', '2026-12-24T01:00:00Z')", [()] * 50)
    con.commit()
    updated = NOW + dt.timedelta(minutes=1)
    prop_provider_health.publish(con, ("nfl",), updated)
    assert story_lead.stored_headlines(con, list(keys), preview_keys=keys, now=updated) == {}
    assert lead_of(world, now=updated)["status"] == "no_verified_featured_prop"


def test_publisher_remembers_negative_evaluations_and_rechecks_changed_evidence(world):
    good = world["props"]
    world["props"] = []
    build_calls = []

    def history(*args):
        build_calls.append(args)
        return {"games": [{"date": date, "opponent": opponent, "value": value}
                          for date, opponent, value in CORUM]}

    world["loaders"]["history"] = history
    con = world["con"]
    assert story_lead.get_lead(con, "nfl", "401873143", now=NOW, loaders=world["loaders"])["status"] == "lead_not_published"
    with pytest.MonkeyPatch.context() as patch:
        original = story_lead.build
        generated = []

        def measure(*args, **kwargs):
            generated.append(True)
            return original(*args, **kwargs)

        patch.setattr(story_lead, "build", measure)

        def evaluate(key, minutes):
            now = NOW + dt.timedelta(minutes=minutes)
            return story_lead.refresh_lead(con, "nfl", "401873143", now=now, loaders=world["loaders"],
                                           evidence=lambda *_: key)

        assert evaluate("empty-observation", 0)["status"] == "no_verified_featured_prop"
        assert evaluate("empty-observation", 1)["status"] == "no_verified_featured_prop"
        assert len(generated) == 1
        world["props"] = good
        assert evaluate("arrived-line", 2)["lead"]["featured"]["player"] == "Blake Corum"
        assert len(generated) == 2 and len(build_calls) == 1
        assert evaluate("arrived-line", 3)["lead"]["featured"]["line"] == 72.5
        assert len(generated) == 2 and len(build_calls) == 1


def test_a_cold_streak_is_written_as_one(world):
    world["props"] = [_prop(4775, "Blake Corum", "LAR", "rushing_yards", 190.5, "2026-12-25T12:36:13Z")]
    lead = lead_of(world)["lead"]
    assert lead["headline"] == ("Blake Corum has finished under 190.5 rushing yards in five straight games. "
                                "Tonight’s line is 190.5.")
    assert "Even the highest total, 184 against GB, stayed under 190.5 by 6.5." in lead["body"]


def test_a_whole_number_line_counts_pushes_separately(world):
    world["props"] = [_prop(4775, "Blake Corum", "LAR", "rushing_yards", 93, "2026-12-25T12:36:13Z")]
    f = lead_of(world)["lead"]["featured"]
    w5 = f["windows"][0]
    assert (w5["cleared"], w5["pushes"]) == (4, 1)  # 149, 107, 184, 100 over; 93 exactly


@pytest.mark.parametrize("lg", sorted(story_lead.FEATURE_MARKETS))
def test_same_board_build_records_both_selections_and_freezes_them(world, lg):
    # Controlled histories isolate the sweep bonus from sport-specific floors.
    market, (_, _, _, floor) = next(iter(story_lead.FEATURE_MARKETS[lg].items()))
    world["props"] = [_prop(pid, name, "LAR", market, floor, "2026-12-25T12:36:13Z")
                      for pid, name in [(1, "Sweep"), (2, "Shift")]]
    for pid, hits in [(1, [0]*5 + [1]*7 + [0]*8), (2, [1]*4 + [0]*2 + [1] + [0]*13)]:
        world["history"][pid] = [(d, o, int(floor) + hit) for (d, o, _), hit in zip(CORUM, hits)]
    def read():
        return story_lead.refresh_lead(world["con"], lg, "1", now=NOW, loaders=world["loaders"])
    lead = read()["lead"]
    assert lead["ranking"]["previous_selection"]["player_name"] == "Sweep"
    assert lead["featured"]["player"] == "Shift"
    world["game"].update(state="post", completed=True)
    world["game"]["home"]["score"] = 8.0
    world["game"]["away"]["score"] = 2.0
    world["props"].clear()
    final = read()
    assert final["lead"] == lead
    assert final["current"]["phase"] == "final"


def test_ranked_cards_are_capped_and_frozen_with_the_original(world):
    for i in range(6):
        world["props"].append(_prop(120+i, f"Player {i}", "SEA", "rushing_yards",
                                    50.5+i, "2026-12-25T12:36:13Z"))
        world["history"][120+i] = CORUM
    first = lead_of(world)["lead"]
    assert first["ranking"]["candidates"] == 7
    cards = [first, *first["alternatives"]]
    assert len(cards) == 5
    assert [c["score"] for c in cards] == sorted((c["score"] for c in cards), reverse=True)
    assert len({c["featured"]["player_id"] for c in cards}) == 5
    assert all(f"/player/{c['featured']['player_id']}?" in c["links"]["history"] for c in cards)
    world["props"].clear()
    frozen = lead_of(world, NOW + dt.timedelta(hours=9))
    assert frozen["frozen"] and frozen["lead"]["alternatives"] == first["alternatives"]
