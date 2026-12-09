import sqlite3
import unittest
import nfl_fantasy_lifecycle as life


class LifecycleTest(unittest.TestCase):
    def test_open_schedule_and_cutoff(self):
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.execute("CREATE TABLE nfl_schedule (game_id TEXT,season INTEGER,week INTEGER,game_type TEXT,"
                    "gameday TEXT,gametime TEXT,home_score INTEGER,away_score INTEGER)")
        con.executemany("INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?)", [
            ("thu",2026,13,"REG","2026-12-03","20:15",None,None),
            ("sun",2026,13,"REG","2026-12-06","13:00",None,None),
            ("next",2026,14,"REG","2026-12-10","20:15",None,None)])
        now = life.instant("2026-12-06T15:00Z")
        games = life.week_games(con,2026,13)
        self.assertEqual({"sun"}, life.open_games(games,now))
        self.assertEqual((2026,13), life.upcoming_scope(con,now=now))
        slate = {"season":2026,"week":13,"as_of":"2026-12-06T14:00Z",
                 "games":[{"game_id":"sun","kickoff":"2026-12-06T18:00Z"}]}
        life.assert_publishable(con,slate,now)
        with self.assertRaises(ValueError):
            life.assert_publishable(con,slate,life.instant("2026-12-06T18:00Z"))
        slate["games"].append({"game_id":"thu","kickoff":"2026-12-04T01:15Z"})
        with self.assertRaises(ValueError):
            life.assert_publishable(con,slate,now)
        self.assertEqual((2026,14),life.upcoming_scope(con,now=life.instant("2026-12-06T18:01Z")))


if __name__ == "__main__":
    unittest.main()
