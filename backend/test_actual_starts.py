"""UFC and tennis lines are judged against when the fight or match really began.

The stored start for both is the scheduled slot, and they usually begin later, so real
pregame lines read as seen "after the start" (Diego Lopes on 2026-12-13: stored 03:20Z,
still offered at 04:35Z). The rule is unchanged; its clock is `actual_start` when known.
"""
import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_IMPORT_DB = tempfile.NamedTemporaryFile(prefix="actual-starts-import-", suffix=".db", delete=False)
_IMPORT_DB.close()
os.environ.setdefault("LP_DB_PATH", _IMPORT_DB.name)

import actual_starts  # noqa: E402
import backfill_tennis_actual_starts as backfill  # noqa: E402
import prop_quotes  # noqa: E402
import scoreboard_store  # noqa: E402
from bovada_scraper.client import event_started  # noqa: E402
from routers import props  # noqa: E402


def _tmpdb(test):
    handle = tempfile.NamedTemporaryFile(prefix="actual-starts-", suffix=".db", delete=False)
    handle.close()
    test.addCleanup(lambda: os.path.exists(handle.name) and os.unlink(handle.name))
    return handle.name


def _schema(con, actual=True):
    con.executescript("""
        CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT);
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT,
          away TEXT, espn_event_id TEXT, start_time TEXT, final_home INT, final_away INT);
        CREATE TABLE props(id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INT, player_id INT,
          market TEXT, line REAL, side TEXT, source TEXT, captured_at TEXT, odds INT,
          odds_captured_at TEXT);
        CREATE TABLE prop_results(prop_id INTEGER PRIMARY KEY, actual_value REAL, hit INT,
          settled_at TEXT);
    """)
    if actual:
        actual_starts.ensure_column(con)


class RecordsTheMinuteAGameGoesLive(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)

    def started(self):
        row = self.con.execute("SELECT went_live_at FROM game_starts").fetchone()
        return row[0] if row else None

    def test_pre_then_in_a_minute_later_is_the_start(self):
        actual_starts.note_state(self.con, "ufc", "401", "pre", "2026-12-13T03:20:00Z",
                                 "2026-12-13T04:58:40Z")
        got = actual_starts.note_state(self.con, "ufc", "401", "in", "2026-12-13T03:20:00Z",
                                       "2026-12-13T04:59:40Z")
        self.assertEqual("2026-12-13T04:59:40Z", got)
        self.assertEqual("2026-12-13T04:59:40Z", self.started())

    def test_a_start_is_kept_once_recorded(self):
        for state, at in (("pre", "04:58:40"), ("in", "04:59:40"), ("in", "05:00:40"),
                          ("post", "05:20:40")):
            actual_starts.note_state(self.con, "atp", "9", state, None, "2026-12-13T%sZ" % at)
        self.assertEqual("2026-12-13T04:59:40Z", self.started())

    def test_first_seen_already_live_records_nothing(self):
        actual_starts.note_state(self.con, "wta", "9", "in", None, "2026-12-13T05:00:00Z")
        self.assertIsNone(self.started())

    def test_a_change_seen_across_a_long_gap_records_nothing(self):
        actual_starts.note_state(self.con, "wta", "9", "pre", None, "2026-12-13T04:00:00Z")
        actual_starts.note_state(self.con, "wta", "9", "in", None, "2026-12-13T04:30:00Z")
        self.assertIsNone(self.started())

    def test_team_leagues_are_left_alone(self):
        actual_starts.note_state(self.con, "nba", "9", "pre", None, "2026-12-13T04:00:00Z")
        self.assertIsNone(self.con.execute(
            "SELECT 1 FROM sqlite_master WHERE name='game_starts'").fetchone())


class ScoreboardRefreshFillsLinkedPropGames(unittest.TestCase):
    def test_a_live_refresh_sets_actual_start_and_leaves_start_time(self):
        path = _tmpdb(self)
        con = sqlite3.connect(path)
        _schema(con, actual=False)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time)"
                    " VALUES(5,'ufc','2026-12-13','Charles Oliveira','Diego Lopes','401',"
                    "'2026-12-13T03:20:00Z')")
        con.commit()
        con.close()
        game = {"game_id": "401", "state": "pre", "date": "2026-12-13T03:00Z"}
        clock = iter([dt.datetime(2026, 12, 13, 4, 58, 40, tzinfo=dt.timezone.utc),
                      dt.datetime(2026, 12, 13, 4, 59, 40, tzinfo=dt.timezone.utc)])
        with mock.patch.dict(os.environ, {"LP_DB_PATH": path}), \
                mock.patch.object(scoreboard_store, "_now", side_effect=lambda: next(clock)):
            scoreboard_store.save("ufc", "2026-12-12", [game])
            scoreboard_store.save("ufc", "2026-12-12", [dict(game, state="in")])
        con = sqlite3.connect(path)
        start, actual = con.execute(
            "SELECT start_time, actual_start FROM prop_games WHERE id=5").fetchone()
        con.close()
        self.assertEqual("2026-12-13T03:20:00Z", start)
        self.assertTrue(actual.startswith("2026-12-13T04:59:40"))


class TheRuleReadsTheRealStart(unittest.TestCase):
    """Diego Lopes, 2026-12-13: stored 03:20Z, fight began after 04:35Z."""

    def build(self, actual):
        path = _tmpdb(self)
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        _schema(con)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time,"
                    "actual_start) VALUES(46697,'ufc','2026-12-13','Charles Oliveira',"
                    "'Diego Lopes','401','2026-12-13T03:20:00Z',?)", (actual,))
        for at in ("2026-12-13T03:06:00+00:00", "2026-12-13T04:35:00+00:00"):
            for side, odds in (("over", -115), ("under", -105)):
                cur = con.execute(
                    "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds)"
                    " VALUES(46697,7,'significant_strikes',60.5,?,'bovada',?,?)", (side, at, odds))
                con.execute("INSERT INTO prop_results VALUES(?,?,?,?)",
                            (cur.lastrowid, 71.0, int(side == "over"), "2026-12-13T08:00:00Z"))
        con.commit()
        return con

    def test_scheduled_start_throws_the_line_out(self):
        con = self.build(None)
        self.assertEqual([], prop_quotes.player_quotes(con, 7))

    def test_real_start_keeps_the_pregame_line(self):
        con = self.build("2026-12-13T05:01:00Z")
        quotes = prop_quotes.player_quotes(con, 7)
        self.assertEqual([46697], [q["game_id"] for q in quotes])
        self.assertEqual(60.5, quotes[0]["line"])
        self.assertEqual("2026-12-13T05:01:00Z", quotes[0]["start_time"])

    def test_real_start_still_refuses_a_board_seen_after_it(self):
        con = self.build("2026-12-13T04:00:00Z")
        self.assertEqual([], prop_quotes.player_quotes(con, 7))

    def test_a_db_without_the_column_reads_the_scheduled_start(self):
        con = sqlite3.connect(":memory:")
        _schema(con, actual=False)
        self.assertEqual("g.start_time", actual_starts.start_expr(con))


class BovadaWaitsForLiveOnScheduledLeagues(unittest.TestCase):
    past = {"description": "Oliveira vs Lopes", "live": False,
            "startTime": int(dt.datetime(2026, 12, 13, 3, 20,
                                         tzinfo=dt.timezone.utc).timestamp() * 1000)}
    now = dt.datetime(2026, 12, 13, 4, 35, tzinfo=dt.timezone.utc)

    def test_a_ufc_bout_past_its_slot_but_not_live_is_still_pregame(self):
        self.assertFalse(event_started(self.past, self.now, "ufc"))
        self.assertFalse(event_started(self.past, self.now, "atp"))

    def test_live_flag_stops_it(self):
        self.assertTrue(event_started(dict(self.past, live=True), self.now, "wta"))

    def test_team_leagues_still_stop_at_start_time(self):
        self.assertTrue(event_started(self.past, self.now, "nba"))
        self.assertTrue(event_started(self.past, self.now))


class IngestGuardForScheduledLeagues(unittest.TestCase):
    def setUp(self):
        self.path = _tmpdb(self)
        con = sqlite3.connect(self.path)
        _schema(con)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time)"
                    " VALUES(1,'atp','2026-12-23','Jannik Sinner','Carlos Alcaraz','501',"
                    "'2026-12-23T10:00:00Z')")
        con.commit()
        con.close()

        def connection():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c
        patch = mock.patch.object(props, "_db", side_effect=connection)
        patch.start()
        self.addCleanup(patch.stop)

    def batch(self):
        return props.PropIngest(
            league="atp", date="2026-12-23", home="Jannik Sinner", away="Carlos Alcaraz",
            espn_event_id="501", start_time="2026-12-23T10:00:00Z",
            props=[{"player_name": "Jannik Sinner", "team": "", "market": "aces",
                    "line": 8.5, "side": "over", "source": "bovada", "odds": -120}])

    def ingest(self):
        with mock.patch.object(props, "_resolve_player_for_ingest", return_value=(7, 1.0)), \
                mock.patch("link_prop_games.apply_start_time"):
            return props.ingest_props(self.batch())

    def test_a_scheduled_slot_in_the_past_does_not_refuse(self):
        self.assertEqual("ok", self.ingest()["status"])

    def test_a_real_start_in_the_past_refuses(self):
        con = sqlite3.connect(self.path)
        con.execute("UPDATE prop_games SET actual_start='2026-12-23T11:40:00Z'")
        con.commit()
        con.close()
        self.assertEqual("refused_started", self.ingest()["status"])


class TennisHistoryFromKalshiFirstPoint(unittest.TestCase):
    def points(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        for row in rows:
            handle.write(json.dumps(row) + "\n")
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def point(self, match, epoch, s, g, n, p1="Stefano Travaglia", p2="Luca Nardi"):
        return {"_match_id": match, "EpochTimeStart": epoch, "EpochTimeEnd": epoch + 30,
                "PointWinner": "1", "SetNo": s, "GameNo": g, "PointNumber": n,
                "_p1": p1, "_p2": p2, "_tour": "atp"}

    def test_first_point_is_the_start_and_a_late_join_is_skipped(self):
        t = int(dt.datetime(2026, 12, 16, 12, 47, tzinfo=dt.timezone.utc).timestamp())
        path = self.points([self.point("A", t + 60, 1, 1, 2), self.point("A", t, 1, 1, 1),
                            self.point("B", t, 1, 3, 14)])
        matches, late = backfill.first_points([path])
        self.assertEqual({"A"}, set(matches))
        self.assertEqual({"B"}, late)
        self.assertEqual(dt.datetime(2026, 12, 16, 12, 47, tzinfo=dt.timezone.utc),
                         matches["A"]["start"])

    def test_names_match_full_cut_off_or_surname(self):
        self.assertTrue(backfill.same_player("Stefano Travag", "Stefano Travaglia"))
        self.assertTrue(backfill.same_player("S. Travaglia", "Stefano Travaglia"))
        self.assertFalse(backfill.same_player("Luca Travaglia", "Stefano Travaglia"))

    def test_apply_fills_only_the_one_matching_game(self):
        db = _tmpdb(self)
        con = sqlite3.connect(db)
        _schema(con, actual=False)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,start_time) VALUES"
                    "(51230,'atp','2026-12-16','Stefano Travaglia','Luca Nardi',"
                    "'2026-12-16T10:10:00Z'),"
                    "(51231,'atp','2026-12-16','Jannik Sinner','Luca Nardi','2026-12-16T12:00:00Z')")
        con.commit()
        con.close()
        t = int(dt.datetime(2026, 12, 16, 12, 47, tzinfo=dt.timezone.utc).timestamp())
        path = self.points([self.point("A", t, 1, 1, 1)])
        backfill.main(["--db", db, "--points", path, "--apply"])
        con = sqlite3.connect(db)
        rows = con.execute("SELECT id, start_time, actual_start FROM prop_games ORDER BY id").fetchall()
        con.close()
        self.assertEqual([(51230, "2026-12-16T10:10:00Z", "2026-12-16T12:47:00Z"),
                          (51231, "2026-12-16T12:00:00Z", None)], rows)
        for name in os.listdir(os.path.dirname(db)):
            if name.startswith(os.path.basename(db) + ".bak-actual-starts-"):
                os.unlink(os.path.join(os.path.dirname(db), name))


if __name__ == "__main__":
    unittest.main()
