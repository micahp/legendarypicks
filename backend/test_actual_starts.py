"""UFC and tennis lines are judged against when the fight or match provably began.

The stored start for both is the scheduled slot, and they usually begin later, so real
pregame lines read as seen "after the start" (Diego Lopes on 2026-12-13: stored 03:20Z,
still offered at 04:35Z). The rule is unchanged; its clock is the last moment the game
was proven not started, or a verified first point.

The classes named Review* reproduce the five defects found in review on 2026-12-29
against c834aaa8; each failed on that commit.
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

UTC = dt.timezone.utc


def _tmpdb(test):
    handle = tempfile.NamedTemporaryFile(prefix="actual-starts-", suffix=".db", delete=False)
    handle.close()
    test.addCleanup(lambda: os.path.exists(handle.name) and os.unlink(handle.name))
    return handle.name


def _schema(con):
    con.executescript("""
        CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT,
          espn_id TEXT);
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT,
          away TEXT, espn_event_id TEXT, start_time TEXT, final_home INT, final_away INT);
        CREATE TABLE props(id INTEGER PRIMARY KEY AUTOINCREMENT, game_id INT, player_id INT,
          market TEXT, line REAL, side TEXT, source TEXT, captured_at TEXT, odds INT,
          odds_captured_at TEXT);
        CREATE TABLE prop_results(prop_id INTEGER PRIMARY KEY, actual_value REAL, hit INT,
          settled_at TEXT);
    """)


def _two_sided(con, game_id, captured, line=60.5, player=7, market="significant_strikes"):
    for side, odds in (("over", -115), ("under", -105)):
        cur = con.execute(
            "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds)"
            " VALUES(?,?,?,?,?,'bovada',?,?)", (game_id, player, market, line, side, captured, odds))
        con.execute("INSERT INTO prop_results VALUES(?,?,?,?)",
                    (cur.lastrowid, 71.0, int(side == "over"), "2026-12-13T08:00:00Z"))


def _refresh(path, league, game_date, games, at):
    with mock.patch.dict(os.environ, {"LP_DB_PATH": path}), \
            mock.patch.object(scoreboard_store, "_now", return_value=at):
        scoreboard_store.save(league, game_date, games)


def _ufc_game_db(test, espn_id="401"):
    path = _tmpdb(test)
    con = sqlite3.connect(path)
    _schema(con)
    con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time)"
                " VALUES(46697,'ufc','2026-12-13','Charles Oliveira','Diego Lopes',?,"
                "'2026-12-13T03:20:00Z')", (espn_id,))
    con.commit()
    con.close()
    return path


class SightingsKeepTwoTimestamps(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)

    def row(self):
        return self.con.execute(
            "SELECT last_pre_at, first_live_at, first_live_state FROM game_start_sightings").fetchone()

    def test_pre_moves_until_the_first_live_sighting_then_both_freeze(self):
        for state, at in (("pre", "04:57:40"), ("pre", "04:58:40"), ("in", "04:59:40"),
                          ("pre", "05:00:40"), ("post", "05:20:40")):
            actual_starts.note_state(self.con, "atp", "9", state, None, "2026-12-13T%sZ" % at)
        self.assertEqual(("2026-12-13T04:58:40Z", "2026-12-13T04:59:40Z", "in"), self.row())

    def test_first_seen_already_live_keeps_no_pregame_sighting(self):
        actual_starts.note_state(self.con, "wta", "9", "in", None, "2026-12-13T05:00:00Z")
        self.assertEqual((None, "2026-12-13T05:00:00Z", "in"), self.row())

    def test_team_leagues_are_left_alone(self):
        actual_starts.note_state(self.con, "nba", "9", "pre", None, "2026-12-13T04:00:00Z")
        self.assertIsNone(self.con.execute(
            "SELECT 1 FROM sqlite_master WHERE name='game_start_sightings'").fetchone())


class ReviewPregameToFinalIsNotAStart(unittest.TestCase):
    """Defect 1: pre -> final stored the final sighting as the start, and a quote inside
    that interval counted as pregame."""

    def test_a_quote_between_the_last_pregame_and_the_final_sighting_is_not_pregame(self):
        path = _ufc_game_db(self)
        game = {"game_id": "401", "state": "pre", "date": "2026-12-13T03:00Z"}
        _refresh(path, "ufc", "2026-12-12", [game], dt.datetime(2026, 12, 13, 4, 40, tzinfo=UTC))
        # The poller misses the whole fight and next sees it final.
        _refresh(path, "ufc", "2026-12-12", [dict(game, state="post")],
                 dt.datetime(2026, 12, 13, 4, 48, tzinfo=UTC))
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        _two_sided(con, 46697, "2026-12-13T04:45:00+00:00")
        con.commit()
        self.assertEqual([], prop_quotes.player_quotes(con, 7))
        row = con.execute("SELECT start_time, last_pregame_at, first_live_at FROM prop_games").fetchone()
        self.assertEqual(("2026-12-13T03:20:00Z", "2026-12-13T04:40:00Z", "2026-12-13T04:48:00Z"),
                         tuple(row))

    def test_a_quote_before_the_last_pregame_sighting_counts(self):
        path = _ufc_game_db(self)
        game = {"game_id": "401", "state": "pre", "date": "2026-12-13T03:00Z"}
        _refresh(path, "ufc", "2026-12-12", [game], dt.datetime(2026, 12, 13, 4, 40, tzinfo=UTC))
        _refresh(path, "ufc", "2026-12-12", [dict(game, state="post")],
                 dt.datetime(2026, 12, 13, 4, 48, tzinfo=UTC))
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        _two_sided(con, 46697, "2026-12-13T04:35:00+00:00")
        con.commit()
        quotes = prop_quotes.player_quotes(con, 7)
        self.assertEqual([46697], [q["game_id"] for q in quotes])
        self.assertEqual("2026-12-13T04:40:00Z", quotes[0]["start_time"])


class TheCutoffOrder(unittest.TestCase):
    def cutoff(self, **values):
        con = sqlite3.connect(":memory:")
        _schema(con)
        actual_starts.ensure_columns(con)
        cols = ["start_time"] + list(values)
        con.execute(f"INSERT INTO prop_games(id,{','.join(cols)}) VALUES(1,{','.join('?' * len(cols))})",
                    ["2026-12-13T03:20:00Z"] + list(values.values()))
        return con.execute(f"SELECT {actual_starts.start_expr(con)} FROM prop_games g").fetchone()[0]

    def test_verified_first_point_wins(self):
        self.assertEqual("2026-12-13T05:01:00Z", self.cutoff(
            verified_start="2026-12-13T05:01:00Z", last_pregame_at="2026-12-13T04:59:00Z"))

    def test_first_seen_live_before_the_slot_cuts_off_there(self):
        self.assertEqual("2026-12-13T03:05:00Z", self.cutoff(first_live_at="2026-12-13T03:05:00Z"))

    def test_first_seen_live_after_the_slot_keeps_the_slot(self):
        self.assertEqual("2026-12-13T03:20:00Z", self.cutoff(first_live_at="2026-12-13T05:05:00Z"))

    def test_nothing_seen_is_the_slot(self):
        self.assertEqual("2026-12-13T03:20:00Z", self.cutoff())

    def test_a_db_without_the_columns_reads_the_scheduled_start(self):
        con = sqlite3.connect(":memory:")
        _schema(con)
        self.assertEqual("g.start_time", actual_starts.start_expr(con))


class BovadaWaitsForLiveOnScheduledLeagues(unittest.TestCase):
    past = {"description": "Oliveira vs Lopes", "live": False,
            "startTime": int(dt.datetime(2026, 12, 13, 3, 20, tzinfo=UTC).timestamp() * 1000)}
    now = dt.datetime(2026, 12, 13, 4, 35, tzinfo=UTC)

    def test_a_ufc_bout_past_its_slot_but_not_live_is_still_pregame(self):
        self.assertFalse(event_started(self.past, self.now, "ufc"))

    def test_live_flag_stops_it(self):
        self.assertTrue(event_started(dict(self.past, live=True), self.now, "wta"))

    def test_team_leagues_still_stop_at_start_time(self):
        self.assertTrue(event_started(self.past, self.now, "nba"))


class _Ingest(unittest.TestCase):
    """An ATP match scheduled 10:00Z, linked to ESPN game 501."""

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

    def sight(self, state, at):
        con = sqlite3.connect(self.path)
        actual_starts.note_state(con, "atp", "501", state, "2026-12-23T10:00:00Z", actual_starts.iso(at))
        actual_starts.copy_to_prop_games(con)
        con.commit()
        con.close()

    def ingest(self, now):
        batch = props.PropIngest(
            league="atp", date="2026-12-23", home="Jannik Sinner", away="Carlos Alcaraz",
            espn_event_id="501", start_time="2026-12-23T10:00:00Z",
            props=[{"player_name": "Jannik Sinner", "team": "", "market": "aces",
                    "line": 8.5, "side": "over", "source": "bovada", "odds": -120}])
        fake_now = mock.MagicMock(wraps=dt.datetime)
        fake_now.now.return_value = now
        with mock.patch.object(props, "_resolve_player_for_ingest", return_value=(7, 1.0)), \
                mock.patch("link_prop_games.apply_start_time"), \
                mock.patch.object(props.dt, "datetime", fake_now):
            return props.ingest_props(batch)["status"]


class IngestGuardForScheduledLeagues(_Ingest):
    def test_seen_not_started_a_minute_ago_is_accepted_past_its_slot(self):
        now = dt.datetime(2026, 12, 23, 11, 30, tzinfo=UTC)
        self.sight("pre", now - dt.timedelta(minutes=1))
        self.assertEqual("ok", self.ingest(now))

    def test_seen_live_after_a_short_gap_refuses(self):
        now = dt.datetime(2026, 12, 23, 11, 30, tzinfo=UTC)
        self.sight("pre", now - dt.timedelta(minutes=2))
        self.sight("in", now - dt.timedelta(minutes=1))
        self.assertEqual("refused_started", self.ingest(now))


class ReviewGuardRefusesConfirmedLiveWithNoStart(_Ingest):
    """Defect 2: a game first seen live, or seen live after a gap over ten minutes,
    recorded no start, and the guard accepted its props."""

    def test_first_seen_live_refuses(self):
        now = dt.datetime(2026, 12, 23, 11, 30, tzinfo=UTC)
        self.sight("in", now - dt.timedelta(minutes=1))
        self.assertEqual("refused_started", self.ingest(now))

    def test_seen_live_after_a_long_gap_refuses(self):
        now = dt.datetime(2026, 12, 23, 11, 30, tzinfo=UTC)
        self.sight("pre", now - dt.timedelta(minutes=45))
        self.sight("post", now - dt.timedelta(minutes=1))
        self.assertEqual("refused_started", self.ingest(now))

    def test_not_seen_recently_falls_back_to_the_scheduled_slot(self):
        now = dt.datetime(2026, 12, 23, 11, 30, tzinfo=UTC)
        self.sight("pre", now - dt.timedelta(minutes=45))
        self.assertEqual("refused_started", self.ingest(now))


class _Backfill(unittest.TestCase):
    T = int(dt.datetime(2026, 10, 9, 12, 47, tzinfo=UTC).timestamp())

    def points(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        for row in rows:
            handle.write(json.dumps(row) + "\n")
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def point(self, match, epoch, s=1, g=1, n=1, p1="Stefano Travaglia", p2="Luca Nardi",
              start=True):
        row = {"_match_id": match, "EpochTimeEnd": epoch + 30, "PointWinner": "1",
               "SetNo": s, "GameNo": g, "PointNumber": n, "_p1": p1, "_p2": p2, "_tour": "atp"}
        if start:
            row["EpochTimeStart"] = epoch
        return row

    def db(self, players, games, scoreboard=(), props_on=()):
        path = _tmpdb(self)
        con = sqlite3.connect(path)
        _schema(con)
        con.executemany("INSERT INTO players(id,name,league,espn_id) VALUES(?,?,?,?)", players)
        con.executemany("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time)"
                        " VALUES(?,?,?,?,?,?,?)", games)
        con.execute("CREATE TABLE scoreboard_snapshots(league TEXT, game_date TEXT, game_id TEXT,"
                    " payload TEXT, state TEXT, start_time TEXT, fetched_at TEXT, source TEXT)")
        for league, day, game_id, home, away in scoreboard:
            con.execute("INSERT INTO scoreboard_snapshots(league,game_date,game_id,payload)"
                        " VALUES(?,?,?,?)", (league, day, game_id, json.dumps(
                            {"game_id": game_id, "home": {"athlete_id": home},
                             "away": {"athlete_id": away}})))
        for game_id, player_id in props_on:
            con.execute("INSERT INTO props(game_id,player_id,market,line,side,source,captured_at)"
                        " VALUES(?,?,'aces',4.5,'over','underdog','2026-10-09T11:00:00Z')",
                        (game_id, player_id))
        con.commit()
        con.close()
        return path

    def run_backfill(self, db, rows):
        report = db + ".report.jsonl"
        self.addCleanup(lambda: os.path.exists(report) and os.unlink(report))
        backfill.main(["--db", db, "--points", self.points(rows), "--report", report, "--apply"])
        for name in os.listdir(os.path.dirname(db)):
            if name.startswith(os.path.basename(db) + ".bak-"):
                os.unlink(os.path.join(os.path.dirname(db), name))
        con = sqlite3.connect(db)
        starts = dict(con.execute("SELECT id, verified_start FROM prop_games"))
        con.close()
        with open(report) as fh:
            return starts, [json.loads(line) for line in fh]

    PLAYERS = [(1, "Stefano Travaglia", "atp", "1001"), (2, "Luca Nardi", "atp", "1002")]
    GAME = (51230, "atp", "2026-10-09", "Stefano Travaglia", "Luca Nardi", "901",
            "2026-10-09T10:10:00Z")


class TennisBackfillThroughTheCrosswalks(_Backfill):
    def test_one_match_on_one_linked_prop_game_is_set(self):
        db = self.db(self.PLAYERS, [self.GAME], scoreboard=[("atp", "2026-10-09", "901", "1001", "1002")],
                     props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("A", self.T), self.point("A", self.T + 40, n=2)])
        self.assertEqual({51230: "2026-10-09T12:47:00Z"}, starts)
        self.assertEqual([("set", "via espn event+prop players")],
                         [(r["outcome"], r["reason"]) for r in report])

    def test_a_late_join_is_rejected_and_reported(self):
        db = self.db(self.PLAYERS, [self.GAME], props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("B", self.T, 1, 3, 14)])
        self.assertEqual({51230: None}, starts)
        self.assertEqual("first point not recorded (poller joined mid-match)", report[0]["reason"])

    def test_an_unlinked_name_is_rejected_by_name(self):
        db = self.db(self.PLAYERS, [self.GAME], props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("C", self.T, p2="L. Nardi")])
        self.assertEqual({51230: None}, starts)
        self.assertEqual("rejected", report[0]["outcome"])
        self.assertIn("'L. Nardi'", report[0]["reason"])


class ReviewBackfillSameSurnameAndInitial(_Backfill):
    """Defect 3a: different full names sharing a surname and first initial matched."""

    def test_a_different_player_with_the_same_surname_and_initial_is_not_matched(self):
        players = self.PLAYERS + [(3, "Simone Travaglia", "atp", "1003")]
        db = self.db(players, [self.GAME], scoreboard=[("atp", "2026-10-09", "901", "1001", "1002")],
                     props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("D", self.T, p1="Simone Travaglia")])
        self.assertEqual({51230: None}, starts)
        self.assertEqual("no prop game for this pair within a day", report[0]["reason"])


class ReviewBackfillDuplicates(_Backfill):
    """Defect 3b: two Kalshi matches were both assigned to one prop game."""

    def test_two_kalshi_matches_on_one_prop_game_are_both_rejected(self):
        db = self.db(self.PLAYERS, [self.GAME], scoreboard=[("atp", "2026-10-09", "901", "1001", "1002")],
                     props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("E1", self.T),
                                                self.point("E2", self.T + 3600)])
        self.assertEqual({51230: None}, starts)
        self.assertEqual({("E1", "rejected"), ("E2", "rejected")},
                         {(r["match_id"], r["outcome"]) for r in report})
        self.assertTrue(all(r["reason"].startswith("duplicate: 2 Kalshi matches") for r in report))


class ReviewBackfillNeedsTheStartTime(_Backfill):
    """Defect 3c: a first point with no start time fell back to its end time."""

    def test_a_first_point_with_no_start_time_is_rejected(self):
        db = self.db(self.PLAYERS, [self.GAME], scoreboard=[("atp", "2026-10-09", "901", "1001", "1002")],
                     props_on=[(51230, 1), (51230, 2)])
        starts, report = self.run_backfill(db, [self.point("F", self.T, start=False)])
        self.assertEqual({51230: None}, starts)
        self.assertEqual("first point has no start time", report[0]["reason"])


if __name__ == "__main__":
    unittest.main()
