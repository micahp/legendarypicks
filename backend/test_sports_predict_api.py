import asyncio
import datetime as dt
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest
from fastapi import HTTPException

import routers.games as games
from routers.games import predictions


PREDICTION_COLUMNS = """
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    league TEXT NOT NULL,
    game_id TEXT NOT NULL,
    predicted_winner TEXT NOT NULL,
    created_at TEXT NOT NULL,
    correct INTEGER,
    device_id TEXT,
    match_key TEXT,
    side TEXT,
    team_a TEXT,
    team_b TEXT,
    event_date TEXT,
    created_at_ms INTEGER,
    lock_at INTEGER,
    settled_at INTEGER,
    result TEXT,
    points REAL,
    crowd_share_at_lock REAL
"""


class FakeRequest:
    def __init__(self, payload):
        self.payload = payload

    async def json(self):
        return self.payload


def _payload(game_id, start, state="pre", home_score=None, away_score=None, winner=None):
    return json.dumps({
        "game_id": game_id,
        "date": start,
        "state": state,
        "home": {"name": "Home", "abbrev": "HOM", "score": home_score, "winner": winner == "home", "seed": 1},
        "away": {"name": "Away", "abbrev": "AWY", "score": away_score, "winner": winner == "away"},
    })


def _create_db(path):
    with closing(sqlite3.connect(path)) as con:
        con.execute(f"CREATE TABLE predictions ({PREDICTION_COLUMNS})")
        con.execute("""CREATE TABLE scoreboard_snapshots (
            league TEXT, game_date TEXT, game_id TEXT, payload TEXT,
            state TEXT, start_time TEXT, fetched_at TEXT
        )""")
        con.execute("""CREATE TABLE prop_games (
            id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT, away TEXT,
            espn_event_id TEXT, start_time TEXT
        )""")


def _connection(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _body(response):
    return json.loads(response.body)


def test_stored_slate_uses_nearest_day_and_supports_soccer_draw(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    now = dt.datetime(2026, 10, 30, 12, 0, tzinfo=dt.timezone.utc)
    first = now + dt.timedelta(hours=2)
    later = now + dt.timedelta(days=1)
    with closing(_connection(path)) as con:
        for game_id, start in (("one", first), ("two", later)):
            iso = start.isoformat()
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                "mls", start.date().isoformat(), game_id, _payload(game_id, iso), "pre", iso, iso,
            ))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        slate, source = predictions._sports_slate("mls", int(now.timestamp() * 1000))
    assert source == "scoreboard_snapshots"
    assert [match["gameId"] for match in slate] == ["one"]
    assert slate[0]["allowDraw"] is True
    assert slate[0]["seedA"] is None
    assert slate[0]["seedB"] == 1


def test_evening_game_stays_open_after_utc_midnight(tmp_path):
    # Dec 24 7:15 PM CT kickoff is Dec 25 01:15 UTC; ESPN files it under Dec 24.
    path = tmp_path / "predict.db"
    _create_db(path)
    now = dt.datetime(2026, 12, 25, 0, 40, tzinfo=dt.timezone.utc)
    with closing(_connection(path)) as con:
        for game_id, day, start in (
            ("tonight", "2026-12-24", now + dt.timedelta(minutes=35)),
            ("tomorrow", "2026-12-25", now + dt.timedelta(hours=17)),
        ):
            iso = start.isoformat()
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                "nfl", day, game_id, _payload(game_id, iso), "pre", iso, iso,
            ))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        slate, _ = predictions._sports_slate("nfl", int(now.timestamp() * 1000))
    assert [match["gameId"] for match in slate] == ["tonight"]


def test_prop_fallback_requires_exact_publisher_event_id(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    start = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)
    with closing(_connection(path)) as con:
        con.execute("INSERT INTO prop_games VALUES(1,'nfl',?,'Home','Away','',?)", (start.date().isoformat(), start.isoformat()))
        con.execute("INSERT INTO prop_games VALUES(2,'nfl',?,'Home','Away','event-2',?)", (start.date().isoformat(), start.isoformat()))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        slate, source = predictions._sports_slate("nfl")
    assert source == "prop_games"
    assert [match["gameId"] for match in slate] == ["event-2"]


def test_slate_includes_live_games_and_nearest_upcoming_day(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    now = dt.datetime(2026, 10, 30, 12, 0, tzinfo=dt.timezone.utc)
    live_start = now - dt.timedelta(minutes=30)
    next_start = now + dt.timedelta(hours=2)
    later_start = now + dt.timedelta(days=1)
    with closing(_connection(path)) as con:
        for game_id, start, state in (
            ("live", live_start, "in"),
            ("next", next_start, "pre"),
            ("later", later_start, "pre"),
        ):
            iso = start.isoformat()
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                "mlb", start.date().isoformat(), game_id,
                _payload(game_id, iso, state), state, iso, iso,
            ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        slate, source = predictions._sports_slate("mlb", int(now.timestamp() * 1000))

    assert source == "scoreboard_snapshots"
    assert [match["gameId"] for match in slate] == ["live", "next"]
    assert [match["live"] for match in slate] == [True, False]


def test_grouped_slate_combines_leagues_and_grouped_ledger_filters(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    now = dt.datetime.now(dt.timezone.utc)
    start = now + dt.timedelta(hours=2)
    iso = start.isoformat()
    with closing(_connection(path)) as con:
        for league in ("mls", "lcup"):
            game_id = f"{league}-one"
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                league, start.date().isoformat(), game_id,
                _payload(game_id, iso), "pre", iso, iso,
            ))
            con.execute("""INSERT INTO predictions(
                league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at
            ) VALUES(?,?, 'x',?,'device',?,'A','Away','Home',?,1,2)""", (
                league, game_id, iso, f"{league}:{game_id}", start.date().isoformat(),
            ))
        con.execute("""INSERT INTO predictions(
            league,game_id,predicted_winner,created_at,device_id,match_key,side,
            team_a,team_b,event_date,created_at_ms,lock_at
        ) VALUES('nba','nba-one','x',?,'device','nba:nba-one','A','Away','Home',?,1,2)""", (
            iso, start.date().isoformat(),
        ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        slate = predictions.sports_predict_slate(leagues="mls,lcup,wc")
        picks = _body(predictions.get_my_sports_picks(None, "device", "mls,lcup,wc"))

    assert {match["league"] for match in slate["matches"]} == {"mls", "lcup"}
    assert {pick["league"] for pick in picks["picks"]} == {"mls", "lcup"}


def test_wnba_is_not_an_offered_prediction_league():
    with pytest.raises(HTTPException) as raised:
        predictions.sports_predict_slate(league="wnba")
    assert raised.value.status_code == 404


def test_pick_upserts_per_device_and_reveals_crowd(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    start = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)
    iso = start.isoformat()
    with closing(_connection(path)) as con:
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", ("mls", start.date().isoformat(), "one", _payload("one", iso), "pre", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        first = asyncio.run(predictions.post_sports_pick(FakeRequest({"league": "mls", "matchKey": "mls:one", "side": "A"}), "device-1"))
        changed = asyncio.run(predictions.post_sports_pick(FakeRequest({"league": "mls", "matchKey": "mls:one", "side": "D"}), "device-1"))
        other = asyncio.run(predictions.post_sports_pick(FakeRequest({"league": "mls", "matchKey": "mls:one", "side": "B"}), "device-2"))
        crowd = predictions.get_sports_crowd("mls", "mls:one")
    assert first.status_code == changed.status_code == other.status_code == 200
    assert _body(crowd) == {"countA": 0, "countB": 1, "countDraw": 1, "total": 2, "shareA": 0.0}
    with closing(_connection(path)) as con:
        assert con.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 2


def test_non_soccer_draw_is_rejected(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    start = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)
    iso = start.isoformat()
    with closing(_connection(path)) as con:
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", ("nba", start.date().isoformat(), "one", _payload("one", iso), "pre", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        response = asyncio.run(predictions.post_sports_pick(FakeRequest({"league": "nba", "matchKey": "nba:one", "side": "D"}), "device"))
    assert response.status_code == 400
    assert _body(response)["error"] == "draw is not an outcome for this league"


def test_live_game_is_visible_but_rejected_by_pick_endpoint(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=15)
    iso = start.isoformat()
    with closing(_connection(path)) as con:
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nhl", start.date().isoformat(), "live-one",
            _payload("live-one", iso, "in"), "in", iso, iso,
        ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        slate, _ = predictions._sports_slate("nhl")
        response = asyncio.run(predictions.post_sports_pick(
            FakeRequest({"league": "nhl", "matchKey": "nhl:live-one", "side": "A"}),
            "device",
        ))

    assert slate[0]["live"] is True
    assert response.status_code == 409
    assert _body(response)["error"] == "game is locked"


def test_stored_final_settles_without_publisher_fetch(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    iso = ended.isoformat()
    with closing(_connection(path)) as con:
        for device, side in (("minority", "A"), ("majority-1", "B"), ("majority-2", "B")):
            con.execute("""INSERT INTO predictions(
                league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at
            ) VALUES('nba','final','x',?,?,?,?,?,?,?,?,?)""", (iso, device, "nba:final", side, "Away", "Home", ended.date().isoformat(), 1, 2))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", ("nba", ended.date().isoformat(), "final", _payload("final", iso, "post", "91", "100", "away"), "post", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)):
        assert predictions.settle_sports_picks() == {
            "settled": 3, "voided": 0, "pending": 0, "corrected": 0, "unsettleable": [],
        }
    with closing(_connection(path)) as con:
        rows = con.execute("SELECT device_id,result,points FROM predictions ORDER BY device_id").fetchall()
    assert [(row["device_id"], row["result"]) for row in rows] == [("majority-1", "loss"), ("majority-2", "loss"), ("minority", "win")]
    assert rows[2]["points"] > 1.0


def test_non_draw_league_ties_void_both_sides_end_to_end(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    iso = ended.isoformat()
    leagues = ("nfl", "ncaaf", "nba", "mlb", "nhl", "atp", "wta")
    with closing(_connection(path)) as con:
        for league in leagues:
            for side in ("A", "B"):
                con.execute("""INSERT INTO predictions(
                    league,game_id,predicted_winner,created_at,device_id,match_key,side,
                    team_a,team_b,event_date,created_at_ms,lock_at
                ) VALUES(?,?, 'x',?,?,?,?,?,?,?,?,?)""", (
                    league, f"{league}-tie", iso, f"{league}-{side}",
                    f"{league}:{league}-tie", side, "Away", "Home",
                    ended.date().isoformat(), 1, 2,
                ))
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                league, ended.date().isoformat(), f"{league}-tie",
                _payload(f"{league}-tie", iso, "post", "17", "17"),
                "post", iso, iso,
            ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        report = predictions.settle_sports_picks()

    assert report == {
        "settled": 14, "voided": 14, "pending": 0, "corrected": 0, "unsettleable": [],
    }
    with closing(_connection(path)) as con:
        rows = con.execute(
            "SELECT settled_at,result,points,correct FROM predictions ORDER BY id"
        ).fetchall()
    assert all(row["settled_at"] is not None for row in rows)
    assert all(row["result"] == "void" for row in rows)
    assert all(row["points"] is None and row["correct"] is None for row in rows)


def test_settlement_reports_unsettleable_final_and_retryable_pending(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    iso = ended.isoformat()
    with closing(_connection(path)) as con:
        for game_id in ("broken", "waiting"):
            con.execute("""INSERT INTO predictions(
                league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at
            ) VALUES('nfl',?,'x',?,'device',?,'A','Away','Home',?,1,2)""", (
                game_id, iso, f"nfl:{game_id}", ended.date().isoformat(),
            ))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nfl", ended.date().isoformat(), "broken", "{not-json", "post", iso, iso,
        ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        report = predictions.settle_sports_picks()

    assert report == {
        "settled": 0,
        "voided": 0,
        "pending": 1,
        "corrected": 0,
        "unsettleable": [{
            "league": "nfl", "gameId": "broken", "matchKey": "nfl:broken",
            "reason": "invalid_snapshot_json",
        }],
    }


def test_get_my_picks_is_read_only_and_post_settles(tmp_path):
    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    iso = ended.isoformat()
    with closing(_connection(path)) as con:
        con.execute("""INSERT INTO predictions(
            league,game_id,predicted_winner,created_at,device_id,match_key,side,
            team_a,team_b,event_date,created_at_ms,lock_at
        ) VALUES('nba','final','x',?,'device','nba:final','A','Away','Home',?,1,2)""", (
            iso, ended.date().isoformat(),
        ))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nba", ended.date().isoformat(), "final",
            _payload("final", iso, "post", "91", "100", "away"),
            "post", iso, iso,
        ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        before = _body(predictions.get_my_sports_picks(None, "device"))
        settled = _body(predictions.settle_sports_picks_endpoint())
        after = _body(predictions.get_my_sports_picks(None, "device"))

    assert before["picks"][0]["settledAt"] is None
    assert before["picks"][0]["result"] is None
    assert settled == {
        "settled": 1, "voided": 0, "pending": 0, "unsettleable": [],
    }
    assert after["picks"][0]["result"] == "win"


def test_scheduled_settle_script_grades_open_picks_from_stored_finals(tmp_path, capsys):
    import settle_sports_picks

    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)
    iso = ended.isoformat()
    with closing(_connection(path)) as con:
        for device, side in (("picked-away", "A"), ("picked-home", "B")):
            con.execute("""INSERT INTO predictions(
                league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at
            ) VALUES('nhl','g1','x',?,?,'nhl:g1',?,'Away','Home',?,1,2)""", (
                iso, device, side, ended.date().isoformat(),
            ))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nhl", ended.date().isoformat(), "g1",
            _payload("g1", iso, "post", "4", "2", "home"), "post", iso, iso,
        ))
        con.commit()

    with patch.object(games, "_db", lambda: _connection(path)):
        assert settle_sports_picks.main() == 0
        mine = _body(predictions.get_my_sports_picks(None, "picked-home"))

    assert json.loads(capsys.readouterr().out)["settled"] == 2
    assert mine["picks"][0]["result"] == "win"
    assert mine["record"] == {"wins": 1, "losses": 0, "voids": 0, "streak": 1}


def test_a_corrected_final_regrades_recent_picks_and_their_rewards(tmp_path, capsys):
    """Discussion 82: a final corrected after grading. The pick is re-graded, settled_at moves
    so readers refresh it, the winner card is revoked, and a second correction reinstates it."""
    import collectibles
    import settle_sports_picks

    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    iso = ended.isoformat()
    with closing(_connection(path)) as con:
        collectibles.ensure_tables(con)
        con.execute("""INSERT INTO predictions(
            league,game_id,predicted_winner,created_at,device_id,match_key,side,
            team_a,team_b,event_date,created_at_ms,lock_at
        ) VALUES('nba','g9','x',?,'fan','nba:g9','A','Away','Home',?,1,2)""", (iso, ended.date().isoformat()))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nba", ended.date().isoformat(), "g9", _payload("g9", iso, "post", "99", "101", "away"), "post", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)), patch("_core.DB", str(path)):
        assert settle_sports_picks.main() == 0
        first = json.loads(capsys.readouterr().out)
        assert (first["settled"], first["winner_cards"]) == (1, 1)
        with closing(_connection(path)) as con:
            graded_at = con.execute("SELECT settled_at FROM predictions").fetchone()[0]
            # The publisher corrects the final: the home side won. scoreboard_store upserts one
            # row per game and day, so the corrected payload replaces the old one.
            later = (ended + dt.timedelta(minutes=40)).isoformat()
            con.execute("UPDATE scoreboard_snapshots SET payload=?, fetched_at=? WHERE game_id='g9'",
                        (_payload("g9", iso, "post", "103", "101", "home"), later))
            con.commit()
        assert settle_sports_picks.main() == 0
        second = json.loads(capsys.readouterr().out)
        assert second["corrected"] == 1
        assert second["reward_corrections"]["cards"] == {"revoked": 1, "reinstated": 0}
        mine = _body(predictions.get_my_sports_picks(None, "fan"))
        assert mine["picks"][0]["result"] == "loss"
        with closing(_connection(path)) as con:
            row = con.execute("SELECT settled_at, points, correct FROM predictions").fetchone()
            assert row["settled_at"] >= graded_at and (row["points"], row["correct"]) == (0.0, 0)
            card = con.execute("SELECT status, void_reason FROM collectible_cards").fetchone()
            assert tuple(card) == ("void", collectibles.CORRECTED)
            con.execute("UPDATE scoreboard_snapshots SET payload=?, fetched_at=? WHERE game_id='g9'",
                        (_payload("g9", iso, "post", "99", "101", "away"), (ended + dt.timedelta(minutes=80)).isoformat()))
            con.commit()
        assert settle_sports_picks.main() == 0
        third = json.loads(capsys.readouterr().out)
        assert (third["corrected"], third["reward_corrections"]["cards"]["reinstated"]) == (1, 1)
        with closing(_connection(path)) as con:
            assert tuple(con.execute("SELECT COUNT(*), MIN(status) FROM collectible_cards").fetchone()) == (1, "active")


def test_contradictory_publisher_data_never_revokes_a_valid_reward(tmp_path, capsys):
    """A newer scoreboard row that disagrees with the ESPN summary stored at the final, or with
    the same game filed under another day, leaves the grade and the card as they are."""
    import collectibles
    import settle_sports_picks
    from settlement import stored_summary

    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    iso, day = ended.isoformat(), ended.date().isoformat()
    summary = {"header": {"competitions": [{"status": {"type": {"completed": True}}, "competitors": [
        {"homeAway": "home", "score": "99", "winner": False}, {"homeAway": "away", "score": "101", "winner": True}]}]}}
    with closing(_connection(path)) as con:
        collectibles.ensure_tables(con)
        stored_summary.ensure_table(con)
        con.execute("INSERT INTO game_summaries VALUES('nba','g7',?,'post',1,?,'test')", (json.dumps(summary), iso))
        con.execute("""INSERT INTO predictions(
            league,game_id,predicted_winner,created_at,device_id,match_key,side,
            team_a,team_b,event_date,created_at_ms,lock_at
        ) VALUES('nba','g7','x',?,'fan','nba:g7','A','Away','Home',?,1,2)""", (iso, day))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nba", day, "g7", _payload("g7", iso, "post", "99", "101", "away"), "post", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)), patch("_core.DB", str(path)):
        assert settle_sports_picks.main() == 0
        assert json.loads(capsys.readouterr().out)["winner_cards"] == 1
        # The scoreboard row now says the home side won; the summary captured at the final says away.
        with closing(_connection(path)) as con:
            con.execute("UPDATE scoreboard_snapshots SET payload=?, fetched_at=? WHERE game_id='g7'",
                        (_payload("g7", iso, "post", "103", "101", "home"), (ended + dt.timedelta(minutes=30)).isoformat()))
            con.commit()
        assert settle_sports_picks.main() == 0
        report = json.loads(capsys.readouterr().out)
        assert report["corrected"] == 0
        assert {"league": "nba", "gameId": "g7", "matchKey": "nba:g7", "reason": "recheck_conflicting_finals"} in report["unsettleable"]
        assert report["reward_corrections"]["cards"] == {"revoked": 0, "reinstated": 0}
        # Without the summary, two scoreboard rows for the game that disagree also block it.
        with closing(_connection(path)) as con:
            con.execute("DELETE FROM game_summaries")
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                "nba", "2099-01-01", "g7", _payload("g7", iso, "post", "99", "101", "away"), "post", iso, iso))
            con.commit()
        assert settle_sports_picks.main() == 0
        assert json.loads(capsys.readouterr().out)["corrected"] == 0
        with closing(_connection(path)) as con:
            assert con.execute("SELECT result FROM predictions").fetchone()[0] == "win"
            assert tuple(con.execute("SELECT status, void_reason FROM collectible_cards").fetchone()) == ("active", None)


def test_a_final_whose_winner_flag_contradicts_its_score_is_never_graded_or_regraded(tmp_path, capsys):
    """Review of 13c46c85: one NFL final, away 24, home 17, home flagged the winner. Neither the
    first grade nor a re-grade may accept it."""
    import collectibles
    import settle_sports_picks

    assert predictions._published_outcome("nfl", json.loads(_payload("x", "t", "post", "17", "24", "home"))) == (
        None, "winner_flag_conflicts_with_score")
    path = tmp_path / "predict.db"
    _create_db(path)
    ended = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
    iso, day = ended.isoformat(), ended.date().isoformat()
    with closing(_connection(path)) as con:
        collectibles.ensure_tables(con)
        for game_id in ("first", "later"):
            con.execute("""INSERT INTO predictions(
                league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at
            ) VALUES('nfl',?,'x',?,'fan',?,'A','Away','Home',?,1,2)""", (game_id, iso, f"nfl:{game_id}", day))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nfl", day, "first", _payload("first", iso, "post", "17", "24", "home"), "post", iso, iso))
        con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
            "nfl", day, "later", _payload("later", iso, "post", "17", "24", "away"), "post", iso, iso))
        con.commit()
    with patch.object(games, "_db", lambda: _connection(path)), patch("_core.DB", str(path)):
        # First grade: the contradictory final is refused; the consistent one is graded (a win).
        assert settle_sports_picks.main() == 0
        first = json.loads(capsys.readouterr().out)
        assert first["settled"] == 1 and first["winner_cards"] == 1
        assert {"league": "nfl", "gameId": "first", "matchKey": "nfl:first",
                "reason": "winner_flag_conflicts_with_score"} in first["unsettleable"]
        # Re-grade: the graded game's final turns into the same contradiction. The win, its card stay.
        with closing(_connection(path)) as con:
            con.execute("UPDATE scoreboard_snapshots SET payload=?, fetched_at=? WHERE game_id='later'",
                        (_payload("later", iso, "post", "17", "24", "home"), (ended + dt.timedelta(minutes=20)).isoformat()))
            con.commit()
        assert settle_sports_picks.main() == 0
        second = json.loads(capsys.readouterr().out)
        assert second["corrected"] == 0
        assert {"league": "nfl", "gameId": "later", "matchKey": "nfl:later",
                "reason": "recheck_winner_flag_conflicts_with_score"} in second["unsettleable"]
        assert second["reward_corrections"]["cards"] == {"revoked": 0, "reinstated": 0}
        with closing(_connection(path)) as con:
            rows = {r["game_id"]: (r["result"], r["settled_at"] is not None) for r in con.execute("SELECT game_id, result, settled_at FROM predictions")}
            assert rows == {"first": (None, False), "later": ("win", True)}
            assert tuple(con.execute("SELECT status FROM collectible_cards").fetchone()) == ("active",)


def _seed_live_and_final(path):
    _create_db(path)
    now = dt.datetime.now(dt.timezone.utc)
    with closing(_connection(path)) as con:
        con.execute("ALTER TABLE predictions ADD COLUMN account_id TEXT")
        for gid, state, away, home in (("live", "in", "54", "50"), ("done", "post", "124", "97")):
            iso = (now - dt.timedelta(hours=1)).isoformat()
            con.execute("""INSERT INTO predictions(league,game_id,predicted_winner,created_at,device_id,match_key,side,
                team_a,team_b,event_date,created_at_ms,lock_at) VALUES('nba',?,'x',?,'phone-1',?,'A','Away','Home',?,1,2)""",
                (gid, iso, "nba:" + gid, now.date().isoformat()))
            con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)", (
                "nba", now.date().isoformat(), gid,
                _payload(gid, iso, state, home, away, "away" if state == "post" else None), state, iso, iso))
        con.commit()


def test_my_picks_carry_the_stored_game_state_and_score(tmp_path):
    path = tmp_path / "predict.db"
    _seed_live_and_final(path)
    with patch.object(games, "_db", lambda: _connection(path)):
        body = _body(predictions.get_my_sports_picks(None, "phone-1"))
    by_key = {p["matchKey"]: p for p in body["picks"]}
    assert by_key["nba:live"]["gameState"] == "in"
    assert (by_key["nba:live"]["scoreA"], by_key["nba:live"]["scoreB"]) == (54.0, 50.0)
    assert (by_key["nba:done"]["scoreA"], by_key["nba:done"]["scoreB"]) == (124.0, 97.0)
    assert body["account"] is False


def test_signed_in_picks_follow_the_account_to_another_phone(tmp_path):
    path = tmp_path / "predict.db"
    _seed_live_and_final(path)
    with patch.object(games, "_db", lambda: _connection(path)), \
            patch.object(predictions, "_account_id", lambda auth: "acct-7" if auth == "Bearer t" else None):
        guest_other_phone = _body(predictions.get_my_sports_picks(None, "phone-2"))
        assert guest_other_phone["picks"] == []
        claimed = _body(predictions.claim_device_picks("phone-1", "Bearer t"))
        assert claimed == {"claimed": 2}
        other_phone = _body(predictions.get_my_sports_picks(None, "phone-2", None, "Bearer t"))
        refused = predictions.claim_device_picks("phone-2", None)
    assert sorted(p["matchKey"] for p in other_phone["picks"]) == ["nba:done", "nba:live"]
    assert other_phone["account"] is True
    assert refused.status_code == 401
