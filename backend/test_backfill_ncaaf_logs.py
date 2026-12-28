"""The SportsDataverse fallback for NCAAF player logs: identity, bowls, and staying out of CFBD's way."""
import json
import sqlite3
from unittest import mock

import pandas as pd
import pytest

import backfill_ncaaf_logs as fallback
import ingest_cfbd_logs
from ingest_nfl_logs import ensure_table

SCHEDULE = {
    "1": ("2026-12-05", "REG", "ALP", "BRV"),
    "2": ("2026-12-19", "POST", "ALP", "BRV"),
}


@pytest.fixture
def con(tmp_path):
    con = sqlite3.connect(str(tmp_path / "t.db"))
    con.row_factory = sqlite3.Row
    con.executescript(
        """CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT, espn_id TEXT,
                                active INTEGER DEFAULT 1);
           CREATE TABLE prop_games(league TEXT, date TEXT, espn_event_id TEXT, final_home INTEGER,
                                   cancelled_at TEXT);
           INSERT INTO players(name,team,league,espn_id) VALUES
             ('Al Back Jr.','ALP','ncaaf','101'), ('Bo Catch','BRV','ncaaf','102'), ('Cy Far','CHA','ncaaf','103');
           INSERT INTO prop_games VALUES ('ncaaf','2026-12-05','1',20,NULL), ('ncaaf','2026-12-19','2',30,NULL),
             ('ncaaf','2026-12-26','3',NULL,NULL);""")
    ensure_table(con)
    con.commit()
    yield con
    con.close()


def _release(rows):
    frame = pd.DataFrame([dict({c: None for c in fallback.NUMERIC_COLS}, **r) for r in rows])
    for c in fallback.NUMERIC_COLS:
        frame[c] = pd.to_numeric(frame[c], errors="coerce")
    frame["_n"] = frame.name.map(fallback.norm)
    return frame


def _rosters(rows):
    frame = pd.DataFrame(rows, columns=["_g", "_id", "full_name", "team_abbreviation"])
    frame["_n"] = frame.full_name.map(fallback.norm)
    return frame


ROSTERS = _rosters([("2", "101", "Al Back Jr.", "ALP"), ("2", "102", "Bo Catch", "BRV"),
                    ("9", "103", "Cy Far", "CHA")])


def _rows(con):
    return [dict(r) for r in con.execute("SELECT * FROM player_game_logs ORDER BY game_id, source_player_key")]


def test_a_bowl_is_filled_with_its_teams_type_and_net_rushing(con):
    release = _release([{"_g": "2", "contest_id": 7, "name": "Al Back", "rush_yds_gained": 90, "rush_yds_lost": 8},
                        {"_g": "2", "contest_id": 7, "name": "Bo Catch", "rec": 5}])
    assert fallback.fill(con, ["2"], release, ROSTERS, SCHEDULE, 2026) == 2
    back, catch = _rows(con)
    assert json.loads(back["stats"])["rush_yds"] == 82
    assert (back["game_type"], back["team"], back["opponent"], back["home_away"]) == ("POST", "ALP", "BRV", "home")
    assert (catch["team"], catch["opponent"], catch["home_away"]) == ("BRV", "ALP", "away")


def test_a_name_from_a_team_not_in_the_game_is_never_matched(con):
    release = _release([{"_g": g, "contest_id": 7, "name": "Cy Far", "rec": 5} for g in ("1", "2")])
    assert fallback.fill(con, ["1", "2"], release, ROSTERS, SCHEDULE, 2026) == 0


def test_a_name_two_athletes_share_is_dropped(con):
    rosters = _rosters([("2", "101", "Al Back Jr.", "ALP"), ("2", "102", "Al Back", "BRV")])
    release = _release([{"_g": "2", "contest_id": 7, "name": "Al Back", "rec": 5}])
    assert fallback.fill(con, ["2"], release, rosters, SCHEDULE, 2026) == 0


def test_a_release_game_without_an_id_goes_to_the_game_with_its_players():
    release = _release([{"_g": None, "contest_id": 7, "name": n, "rec": 1} for n in ("Al Back", "Bo Catch")]
                       + [{"_g": None, "contest_id": 8, "name": n, "rec": 1} for n in ("Al Back", "Di Other")])
    held = fallback.players_in_game(ROSTERS, "2", "ALP", "BRV")
    placed = fallback.place_contests(release, {"2": held})
    assert list(placed._g[:2]) == ["2", "2"]
    assert placed._g[2:].isna().all()


def _main(con, calls_left):
    path = con.execute("PRAGMA database_list").fetchone()[2]
    with mock.patch.object(fallback, "_season_from_the_schedule", return_value=2026), \
         mock.patch.object(fallback, "calls_left", side_effect=calls_left) as quota, \
         mock.patch.object(fallback, "fetch_release", side_effect=RuntimeError("asked the release")):
        try:
            return fallback.main(["--db", path]), quota.called
        except RuntimeError as exc:
            return str(exc), quota.called


def _log(con, game, source, stats="{}"):
    con.execute("""INSERT INTO player_game_logs(player_id,league,season,game_no,game_id,stats,source,source_player_key)
                   VALUES(1,'ncaaf',2026,?,?,?,?,'101')""", (game, game, stats, source))
    con.commit()


def test_no_missing_game_means_no_request(con):
    _log(con, "1", "cfbd")
    _log(con, "2", "cfbd")
    assert _main(con, [0]) == (0, False)


def test_cfbd_keeps_recent_games_while_it_has_quota(con):
    con.execute("UPDATE prop_games SET date=date('now','localtime') WHERE final_home IS NOT NULL")
    con.commit()
    with mock.patch.object(fallback, "games_without_logs", return_value={
            "1": con.execute("SELECT date FROM prop_games").fetchone()[0]}):
        assert _main(con, [3000]) == (0, True)
        assert _main(con, [0])[0] == "asked the release"
        assert _main(con, fallback.CfbdError("down"))[0] == "asked the release"


def test_a_game_cfbd_left_empty_is_filled_even_with_quota(con):
    with mock.patch.object(fallback, "games_without_logs", return_value={"2": "2026-01-01"}):
        assert _main(con, [3000])[0] == "asked the release"


def test_a_cfbd_run_keeps_the_bowl_and_takes_over_the_regular_game(con):
    _log(con, "1", fallback.SOURCE, '{"rush_yds":1}')
    _log(con, "2", fallback.SOURCE, '{"rush_yds":2}')
    game = [{"id": "1", "teams": [{"team": "Alpha", "homeAway": "home", "categories": [
        {"name": "rushing", "types": [{"name": "YDS", "athletes": [{"id": "101", "name": "Al", "stat": "50"}]}]}]}]}]

    def answer(url):
        if "/games/players?" in url:
            return game
        if "/games?" in url:
            return [{"id": "1", "startDate": "2026-12-05T00:00:00Z", "completed": True,
                     "homeTeam": "Alpha", "awayTeam": "Bravo"}]
        return [{"school": "Alpha", "abbreviation": "ALP"}, {"school": "Bravo", "abbreviation": "BRV"}]

    path = con.execute("PRAGMA database_list").fetchone()[2]
    with mock.patch.object(ingest_cfbd_logs, "_get_json", side_effect=answer), \
         mock.patch.object(ingest_cfbd_logs, "_school_to_code",
                           side_effect=lambda s, _a: {"Alpha": "ALP", "Bravo": "BRV"}.get(s)):
        ingest_cfbd_logs.ingest(2026, db_path=path)
    regular, bowl = _rows(con)
    assert regular["source"] == "cfbd" and json.loads(regular["stats"])["rush_yds"] == 50
    assert bowl["source"] == fallback.SOURCE and json.loads(bowl["stats"])["rush_yds"] == 2
