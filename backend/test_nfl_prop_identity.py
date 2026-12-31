import sqlite3

import pytest

import nfl_prop_identity as nfl
from link_prop_games import link_prop_game


@pytest.fixture
def db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""
        CREATE TABLE players(id, league, name, team, active);
        INSERT INTO players VALUES (1,'nfl','Cody Whitehair','LV',1),
            (2,'nfl','Cody White','MIN',1), (3,'nfl','Marvin Harrison','IND',0),
            (4,'nfl','Marvin Harrison Jr.','HOU',1);
        CREATE TABLE nfl_schedule(game_id,gameday,home_team,away_team,gametime,espn);
        INSERT INTO nfl_schedule VALUES ('game','2026-12-26','IND','CIN','16:30','event');
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY,league,date,home,away,start_time,espn_event_id);
        INSERT INTO prop_games VALUES (5,'nfl','2026-12-26','IND','CIN','2026-12-26T21:30Z','event');
    """)
    yield con
    con.close()


def test_full_names_and_game_membership(db):
    assert nfl.candidates(db, "Cody White", "LV", {"LV", "MIN"}) == []
    assert nfl.candidates(db, "Cody White", "MIN", {"LV", "NE"}) == []
    assert nfl.candidates(db, "Cody White", "", {"LV", "MIN"}) == [2]
    assert nfl.candidates(db, "Marvin Harrison", "", {"IND", "HOU"}) == [4]
    assert nfl.candidates(db, "Marvin Harrison Sr.", "HOU", {"IND", "HOU"}) == []


def test_late_book_time_does_not_create_a_second_game(db):
    f = nfl.fixture(db, "2026-12-26", "Indianapolis Colts", "Cincinnati Bengals")
    assert f["start_time"] == "2026-12-26T21:30:00+00:00"
    assert nfl.ensure_game(db, f, nfl.game_row(db, f)) == 5
    game = dict(league="nfl", date=f["date"], home="IND", away="CIN", start_time="2026-12-26T21:37Z")
    event = dict(game_id="event", date=f["start_time"], home={"abbrev": "IND"}, away={"abbrev": "CIN"})
    assert link_prop_game(db, game, [event]) == "event"
    assert link_prop_game(db, game, [event, dict(event, game_id="other")]) == ""
    assert link_prop_game(db, game, [dict(event, date="2026-12-27T21:30Z")]) == ""
    db.execute("INSERT INTO nfl_schedule SELECT * FROM nfl_schedule")
    assert nfl.fixture(db, "2026-12-26", "IND", "CIN") is None


def test_time_zones_come_from_the_helper_the_scheduled_jobs_can_load():
    """The props timer runs Python 3.8, which has no zoneinfo. Importing it directly here stopped
    every RotoWire league from 2026-12-29 to 12-31, because the ingest loads this module mid-run."""
    source = open(nfl.__file__).read()
    assert "from zone_info import ZoneInfo" in source
    assert "zoneinfo" not in source
