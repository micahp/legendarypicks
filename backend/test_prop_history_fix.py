"""Last X stats count games, and Bovada stops feeding them lines from games under way.

Fixture: one NBA player, five finished games. Each game has DraftKings' two-sided main
line, a Bovada alternate ladder last seen before tip, and on the newest game Bovada's
board rescraped after tip plus an in-game line. Before 2026-12-26 the Performance tab
counted every one of those rows; now it counts one pregame main line per game.
"""
import datetime as dt
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_IMPORT_DB = tempfile.NamedTemporaryFile(prefix="prop-fix-import-", suffix=".db", delete=False)
_IMPORT_DB.close()
os.environ.setdefault("LP_DB_PATH", _IMPORT_DB.name)

from routers import props  # noqa: E402
import prop_quotes  # noqa: E402
from bovada_scraper.client import event_started  # noqa: E402

# game day -> (DraftKings line, actual points)
GAMES = {13: (28.5, 36.0), 16: (26.5, 36.0), 18: (28.5, 35.0), 20: (26.5, 35.0),
         23: (26.5, 26.0)}


def _schema(con):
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


def _prop(con, game, line, side, source, captured, odds, actual):
    cur = con.execute(
        "INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds) "
        "VALUES(?,?,?,?,?,?,?,?)", (game, 7, "points", line, side, source, captured, odds))
    hit = None if actual == line else int((actual > line) == (side == "over"))
    con.execute("INSERT INTO prop_results VALUES(?,?,?,?)",
                (cur.lastrowid, actual, hit, "2026-12-%02dT06:00:00Z" % 24))


def build(path):
    con = sqlite3.connect(path)
    _schema(con)
    con.execute("INSERT INTO players VALUES(7,'Jayson Tatum','BOS','nba')")
    for day, (dk_line, actual) in GAMES.items():
        start = "2026-12-%02dT00:30:00Z" % (day + 1)
        before = "2026-12-%02dT00:10:00+00:00" % (day + 1)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time) "
                    "VALUES(?,?,?,?,?,?,?)", (day, "nba", "2026-12-%02d" % day, "BOS", "OPP",
                                              str(day), start))
        _prop(con, day, dk_line, "over", "rotowire:draftkings-sb", before, -110, actual)
        _prop(con, day, dk_line, "under", "rotowire:draftkings-sb", before, -110, actual)
        # Bovada's ladder: many rungs, each settled. Six rows per game on its own.
        for rung, (o, u) in {dk_line - 4: (-200, 160), dk_line: (-115, -105),
                             dk_line + 4: (170, -210)}.items():
            _prop(con, day, rung, "over", "bovada", before, o, actual)
            _prop(con, day, rung, "under", "bovada", before, u, actual)
    # Newest game: Bovada rescraped after tip, and posted an in-game line.
    _prop(con, 23, 22.5, "over", "bovada", "2026-12-24T01:35:00+00:00", -110, 26.0)
    _prop(con, 23, 22.5, "under", "bovada", "2026-12-24T01:35:00+00:00", -110, 26.0)
    con.commit()
    con.close()


class LastXCountsGames(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="prop-fix-", suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        build(self.path)

        def connection():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c
        patch = mock.patch.object(props, "_db", side_effect=connection)
        patch.start()
        self.addCleanup(patch.stop)

    def test_one_quote_per_game_from_the_first_provider_in_order(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        quotes = prop_quotes.player_quotes(con, 7, "points")
        self.assertEqual([23, 20, 18, 16, 13], [q["game_id"] for q in quotes])
        self.assertEqual({"rotowire:draftkings-sb"}, {q["provider"] for q in quotes})
        self.assertEqual([26.5, 26.5, 28.5, 26.5, 28.5], [q["line"] for q in quotes])

    def test_performance_l5_is_five_games_not_five_rows(self):
        perf = {(r["market"], r["side"]): r for r in props.player_performance(7, "points")["performance"]}
        over = perf[("points", "over")]
        self.assertEqual(5, over["total_settled"])
        self.assertEqual(5, over["games"])
        self.assertEqual(0.8, over["hit_rate_l5"])        # 36, 36, 35, 35 over; 26 under 26.5
        self.assertEqual(0.2, perf[("points", "under")]["hit_rate_l5"])
        self.assertEqual(["rotowire:draftkings-sb"], over["providers"])

    def test_bovada_counts_when_it_is_the_only_pregame_provider(self):
        con = sqlite3.connect(self.path)
        con.execute("DELETE FROM props WHERE source='rotowire:draftkings-sb'")
        con.commit()
        con.close()
        perf = {(r["market"], r["side"]): r for r in props.player_performance(7, "points")["performance"]}
        over = perf[("points", "over")]
        # Game 23's Bovada board was rescraped after tip, so it cannot be rebuilt and is
        # left out. The other four use the rung closest to even odds, never the ladder.
        self.assertEqual(4, over["games"])
        self.assertEqual(["bovada"], over["providers"])
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        lines = [q["line"] for q in prop_quotes.player_quotes(con, 7, "points")]
        self.assertEqual([26.5, 28.5, 26.5, 28.5], lines)

    def test_player_history_is_one_row_per_game(self):
        res = props.player_prop_history(7, market="points", without=None, with_=None)
        self.assertEqual(5, len(res["history"]))
        self.assertEqual(5, res["total_settled"])
        self.assertEqual(0.8, res["hit_rate"])
        self.assertNotIn(22.5, [h["line"] for h in res["history"]])


class BovadaRefusesGamesUnderWay(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 24, 1, 0, tzinfo=dt.timezone.utc)

    def test_a_game_past_its_start_is_under_way(self):
        start_ms = int(dt.datetime(2026, 12, 24, 0, 30, tzinfo=dt.timezone.utc).timestamp() * 1000)
        self.assertTrue(event_started({"startTime": start_ms}, self.NOW))

    def test_bovadas_live_flag_is_enough(self):
        future_ms = int(dt.datetime(2026, 12, 25, 0, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
        self.assertTrue(event_started({"startTime": future_ms, "live": True}, self.NOW))

    def test_an_upcoming_game_is_kept(self):
        future_ms = int(dt.datetime(2026, 12, 24, 3, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
        self.assertFalse(event_started({"startTime": future_ms, "live": False}, self.NOW))

    def test_an_unreadable_start_is_not_treated_as_started(self):
        self.assertFalse(event_started({"startTime": None}, self.NOW))

    def test_the_scraper_skips_events_under_way_before_parsing(self):
        from bovada_scraper import cli
        upcoming = {"description": "A @ B", "startTime": 4102444800000, "live": False,
                    "competitors": [], "displayGroups": []}
        under_way = {"description": "C @ D", "startTime": 1, "live": True,
                     "competitors": [], "displayGroups": []}
        parsed = []
        with mock.patch.object(cli, "fetch_events", return_value=[upcoming, under_way]), \
                mock.patch.object(cli, "parse_player_props",
                                  side_effect=lambda ev, key: parsed.append(ev["description"]) or []), \
                mock.patch.object(cli, "_load_backoff", return_value={}), \
                mock.patch.object(cli, "_save_backoff"), \
                mock.patch.object(cli, "_record_result"), \
                mock.patch.object(cli, "_should_fetch", return_value=(True, "")), \
                mock.patch.object(sys, "argv", ["bovada_scraper", "nba"]), \
                self.assertRaises(SystemExit):
            cli.main()
        self.assertEqual(["A @ B"], parsed)
        self.assertEqual(1, cli.STARTED_EVENTS_SKIPPED["nba"])


class IngestRefusesGamesUnderWay(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="prop-fix-ingest-", suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        con = sqlite3.connect(self.path)
        _schema(con)
        con.execute("INSERT INTO prop_games(id,league,date,home,away,espn_event_id,start_time) "
                    "VALUES(1,'nba','2026-12-23','Boston Celtics','Orlando Magic','401',"
                    "'2026-12-24T00:30:00Z')")
        con.execute("INSERT INTO props(game_id,player_id,market,line,side,source,captured_at,odds)"
                    " VALUES(1,7,'points',26.5,'over','bovada','2026-12-24T00:10:00+00:00',-110)")
        con.commit()
        con.close()

        def connection():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c
        patch = mock.patch.object(props, "_db", side_effect=connection)
        patch.start()
        self.addCleanup(patch.stop)

    def _batch(self, **kw):
        fields = dict(league="nba", date="2026-12-23", home="Boston Celtics",
                      away="Orlando Magic", espn_event_id="401",
                      props=[{"player_name": "Jayson Tatum", "team": "BOS", "market": "points",
                              "line": 26.5, "side": "over", "source": "bovada", "odds": -120}])
        fields.update(kw)
        return props.PropIngest(**fields)

    def _stored(self):
        con = sqlite3.connect(self.path)
        try:
            return con.execute("SELECT captured_at, odds FROM props").fetchall()
        finally:
            con.close()

    def test_the_providers_own_start_time_refuses_the_batch(self):
        res = props.ingest_props(self._batch(start_time="2026-12-24T00:30:00Z"))
        self.assertEqual("refused_started", res["status"])
        self.assertEqual(1, res["refused_started"])
        self.assertEqual([("2026-12-24T00:10:00+00:00", -110)], self._stored())

    def test_a_placeholder_stored_start_does_not_refuse_a_batch_with_its_own_start(self):
        # UFC cards and tennis days can be stored at 00:00Z of the event date. A batch
        # that says its own start is still ahead must not be refused by that placeholder.
        future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).isoformat()
        with mock.patch.object(props, "_resolve_player_for_ingest", return_value=(7, 1.0)), \
                mock.patch("link_prop_games.apply_start_time"):
            res = props.ingest_props(self._batch(start_time=future))
        self.assertEqual("ok", res["status"])
        self.assertEqual(1, res["ingested"] + res["refreshed"])

    def test_the_stored_start_time_refuses_a_batch_without_one(self):
        res = props.ingest_props(self._batch(start_time=None))
        self.assertEqual("refused_started", res["status"])
        self.assertEqual(1, res["game_id"])
        # The pregame sighting is not moved past tip.
        self.assertEqual([("2026-12-24T00:10:00+00:00", -110)], self._stored())


if __name__ == "__main__":
    unittest.main()
