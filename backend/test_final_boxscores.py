#!/usr/bin/env python3
"""An NBA/NHL game that has been played has a box score and a scoring timeline.

Reported 2026-12-28 on NHL 401892999 (Penguins at Hurricanes, Dec 26, final
2-8): the game page's Box Score and Play-by-Play tabs were empty. Those tabs
read team_game_stats and scoring_plays by ESPN id, and the only writer was the
game page's own fallback, gated on `not team_stats and not context`. From
2026-08-27 the page took its context from the scoreboard snapshot first, so
context was never empty and the capture never ran again, for any NBA/NHL game.

These tests build exactly that state (a finished game known only to the
scoreboard snapshot) and require both tabs' data to appear: from the stored
completed summary with no publisher request, from ESPN when nothing is stored,
once per finished game, and from the scheduled capture with no page view.
"""
import copy
import importlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import closing
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_IMPORT_DB = tempfile.NamedTemporaryFile(prefix="finalbox-", suffix=".db", delete=False)
_IMPORT_DB.close()
os.environ["LP_DB_PATH"] = _IMPORT_DB.name

import _core  # noqa: E402
import core_snapshots  # noqa: E402
import capture_final_boxscores as job  # noqa: E402
from routers.games import game_detail as gd  # noqa: E402

GAME = "401892999"


def _summary(state="post", completed=True, goals=10):
    """A trimmed ESPN NHL summary: PIT (away) 2, CAR (home) 8."""
    plays = []
    home = away = 0
    for n in range(goals):
        if n in (3, 7):
            away += 1
            team = {"id": "16", "abbreviation": "PIT"}
        else:
            home += 1
            team = {"id": "7", "abbreviation": "CAR"}
        plays.append({
            "id": f"g{n}", "scoringPlay": True, "period": {"number": 1 + n // 4,
                                                          "displayValue": f"{1 + n // 4}"},
            "clock": {"displayValue": f"{10 + n}:00"}, "type": {"text": "Goal"},
            "text": f"Goal {n}", "team": team, "homeScore": home, "awayScore": away,
            "participants": [{"athlete": {"displayName": f"Scorer {n}"}}],
        })
        plays.append({"id": f"s{n}", "scoringPlay": False, "text": "Shot",
                      "period": {"number": 1}, "clock": {"displayValue": "1:00"}})

    def team_box(abbrev, tid, side, shots):
        return {"team": {"id": tid, "abbreviation": abbrev}, "homeAway": side,
                "statistics": [{"name": "shotsTotal", "displayValue": str(shots)},
                               {"name": "hits", "displayValue": "20"},
                               {"name": "faceoffPercent", "displayValue": "51.2"},
                               {"name": "powerPlayGoals", "displayValue": "1"}]}
    return {
        "header": {"competitions": [{
            "status": {"type": {"state": state, "completed": completed}},
            "competitors": [
                {"homeAway": "home", "team": {"id": "7", "abbreviation": "CAR"}},
                {"homeAway": "away", "team": {"id": "16", "abbreviation": "PIT"}},
            ]}]},
        "boxscore": {"teams": [team_box("PIT", "16", "away", 24),
                               team_box("CAR", "7", "home", 41)]},
        "gameInfo": {"venue": {"fullName": "Lenovo Center", "address": {"city": "Raleigh"}},
                     "attendance": "18700", "officials": []},
        "plays": plays,
    }


def _snapshot_payload(state):
    return json.dumps({
        "game_id": GAME, "date": "2026-12-27T00:00Z", "state": state,
        "status": "Final", "status_detail": "Final", "period": 3, "clock": "0:00",
        "home": {"abbrev": "CAR", "name": "Carolina Hurricanes", "score": 8.0, "winner": True},
        "away": {"abbrev": "PIT", "name": "Pittsburgh Penguins", "score": 2.0, "winner": False},
    })


class _Db(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(prefix="finalbox-", suffix=".db", delete=False)
        self.path = handle.name
        handle.close()
        self.addCleanup(lambda: os.path.exists(self.path) and os.unlink(self.path))
        previous = os.environ.get("LP_DB_PATH")

        def restore():
            if previous is None:
                os.environ.pop("LP_DB_PATH", None)
            else:
                os.environ["LP_DB_PATH"] = previous
            importlib.reload(_core)

        self.addCleanup(restore)
        os.environ["LP_DB_PATH"] = self.path
        importlib.reload(_core)
        import scoreboard_store
        with closing(_core._db()) as con:
            con.executescript(scoreboard_store.SCHEMA)
            con.commit()
        # Strength priors are a publisher read unrelated to this defect.
        p = mock.patch.object(gd, "_strength_for", return_value=None)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(gd.espn, "game_result",
                              side_effect=AssertionError("state comes from the snapshot"))
        p.start()
        self.addCleanup(p.stop)
        self.fetches = []

    def snapshot(self, state="post", game_id=GAME, date="2026-12-26",
                 start="2026-12-27T00:00Z", league="nhl"):
        with closing(_core._db()) as con:
            con.execute("INSERT OR REPLACE INTO scoreboard_snapshots(league, game_date, game_id,"
                        " payload, state, start_time, fetched_at, source)"
                        " VALUES(?,?,?,?,?,?,datetime('now'),'espn')",
                        (league, date, game_id, _snapshot_payload(state), state, start))
            con.commit()

    def store_summary(self, summary, game_id=GAME, league="nhl"):
        from settlement import stored_summary
        with closing(_core._db()) as con:
            stored_summary.ensure_table(con)
            con.execute("INSERT INTO game_summaries(league,espn_event_id,payload,state,"
                        "completed,fetched_at,source) VALUES(?,?,?,?,?,datetime('now'),"
                        "'espn_summary')", (league, game_id, json.dumps(summary), "post", 1))
            con.commit()

    def publisher(self, summary=None, error=None):
        def fetch(league, game_id):
            self.fetches.append((league, game_id))
            if error:
                raise error
            return copy.deepcopy(summary)
        p = mock.patch.object(core_snapshots.espn, "summary", side_effect=fetch)
        p.start()
        self.addCleanup(p.stop)

    def rows(self, sql, *args):
        with closing(_core._db()) as con:
            return [tuple(r) for r in con.execute(sql, args).fetchall()]


class AFinishedNhlGamePageShowsBothTabs(_Db):
    def test_the_reported_state_reproduces_empty_tabs_without_the_capture(self):
        """Guard on the fixture: with no capture possible, the page has nothing."""
        self.snapshot("post")
        self.publisher(error=RuntimeError("403"))
        out = gd.get_game_detail("nhl", GAME)
        self.assertEqual(out["state"], "post")
        self.assertEqual(out["context"]["home_team"], "Carolina Hurricanes")
        self.assertEqual(out["team_stats"], [])
        self.assertEqual(out["scoring_plays"], [])

    def test_stored_completed_summary_fills_both_tabs_with_no_publisher_request(self):
        self.snapshot("post")
        self.store_summary(_summary())
        self.publisher(error=AssertionError("a stored final must need no publisher"))
        out = gd.get_game_detail("nhl", GAME)
        self.assertEqual(self.fetches, [])
        by_side = {t["home_away"]: t for t in out["team_stats"]}
        self.assertEqual((by_side["away"]["team_abbrev"], by_side["away"]["shots"]), ("PIT", 24))
        self.assertEqual((by_side["home"]["team_abbrev"], by_side["home"]["shots"]), ("CAR", 41))
        self.assertEqual(len(out["scoring_plays"]), 10, "every goal, no non-scoring plays")
        last = out["scoring_plays"][-1]
        self.assertEqual((last["away_score"], last["home_score"]), (2, 8))
        self.assertEqual(out["context"]["home_team"], "CAR")

    def test_with_nothing_stored_espn_is_asked_once_per_finished_game(self):
        self.snapshot("post")
        self.publisher(_summary())
        first = gd.get_game_detail("nhl", GAME)
        second = gd.get_game_detail("nhl", GAME)
        self.assertEqual(self.fetches, [("nhl", GAME)])
        self.assertEqual(len(first["team_stats"]), 2)
        self.assertEqual(len(second["team_stats"]), 2, "no duplicate team rows")
        self.assertEqual(len(second["scoring_plays"]), 10, "no duplicate goals")

    def test_a_box_captured_mid_game_is_replaced_once_the_game_is_final(self):
        self.snapshot("in")
        self.publisher(_summary(state="in", completed=False, goals=4))
        live = gd.get_game_detail("nhl", GAME)
        self.assertEqual(len(live["scoring_plays"]), 4)
        self.snapshot("post")
        core_snapshots.espn.summary.side_effect = lambda lg, gid: copy.deepcopy(_summary())
        final = gd.get_game_detail("nhl", GAME)
        self.assertEqual(len(final["scoring_plays"]), 10)
        self.assertEqual(len(final["team_stats"]), 2)
        self.assertEqual(self.rows("SELECT status FROM final_box_captures"), [("captured",)])

    def test_the_captured_plays_never_change_the_published_final(self):
        """A shootout's rows carry the shootout tally, so their MAX is not the final."""
        self.snapshot("post")
        summary = _summary()
        summary["plays"] = [p for p in summary["plays"] if p["id"] != "g9"]
        self.store_summary(summary)
        self.publisher(error=AssertionError("stored"))
        for _ in range(2):
            out = gd.get_game_detail("nhl", GAME)
            self.assertEqual(out["final_score"], {"home": 8, "away": 2})
        self.assertEqual(out["scoring_plays"][-1]["home_score"], 7, "the plays do disagree")

    def test_goals_read_in_the_order_they_were_scored(self):
        """7:16 comes before 12:38 in the same period; as text it does not."""
        self.snapshot("post")
        summary = _summary()
        goals = [p for p in summary["plays"] if p["scoringPlay"]]
        for goal, clock in zip(goals, ["7:16", "7:36", "12:38", "15:48"]):
            goal["period"], goal["clock"] = {"number": 1}, {"displayValue": clock}
        self.store_summary(summary)
        self.publisher(error=AssertionError("stored"))
        plays = gd.get_game_detail("nhl", GAME)["scoring_plays"]
        self.assertEqual([p["clock"] for p in plays[:4]], ["7:16", "7:36", "12:38", "15:48"])
        totals = [p["away_score"] + p["home_score"] for p in plays]
        self.assertEqual(totals, sorted(totals))

    def test_a_final_summary_without_plays_keeps_the_stored_goals(self):
        self.snapshot("post")
        core_snapshots.capture_box_from_summary("nhl", GAME, _summary(state="in", completed=False))
        empty = dict(_summary(), plays=[])
        result = core_snapshots.capture_box_from_summary("nhl", GAME, empty)
        self.assertFalse(result["final"])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM scoring_plays"), [(10,)])
        self.assertEqual(self.rows("SELECT COUNT(*) FROM final_box_captures"), [(0,)])

    def test_a_game_that_has_not_started_asks_no_publisher(self):
        self.snapshot("pre")
        self.publisher(error=AssertionError("pre-game must not fetch a box"))
        out = gd.get_game_detail("nhl", GAME)
        self.assertEqual(out["team_stats"], [])
        self.assertEqual(self.fetches, [])

    def test_a_season_backfill_row_keeps_its_own_columns(self):
        """An existing team row is updated in place, not deleted and rewritten."""
        with closing(_core._db()) as con:
            cols = {r[1] for r in con.execute("PRAGMA table_info(team_game_stats)")}
            if "run_id" not in cols:
                con.execute("ALTER TABLE team_game_stats ADD COLUMN run_id TEXT")
            con.execute("INSERT INTO team_game_stats(league,game_id,captured_at,team_abbrev,"
                        "home_away,run_id) VALUES('nhl',?,'2026-12-27T00:00:00+00:00','CAR',"
                        "'home','season-run-1')", (GAME,))
            con.commit()
        self.snapshot("post")
        self.store_summary(_summary())
        self.publisher(error=AssertionError("stored"))
        gd.get_game_detail("nhl", GAME)
        self.assertEqual(
            self.rows("SELECT team_abbrev, shots, run_id FROM team_game_stats ORDER BY team_abbrev"),
            [("CAR", 41, "season-run-1"), ("PIT", 24, None)])


class TheScheduledCaptureNeedsNoPageView(_Db):
    def run_job(self, **kw):
        return job.run(out=io.StringIO(), **kw)

    def test_finished_games_are_captured_newest_first_and_only_once(self):
        self.snapshot("post", game_id="g-old", date="2026-12-20", start="2026-12-21T00:00Z")
        self.snapshot("post", game_id=GAME)
        self.snapshot("in", game_id="g-live", date="2026-12-27", start="2026-12-28T00:00Z")
        self.snapshot("post", game_id="n-1", league="nba")
        self.store_summary(_summary())
        self.publisher(_summary())
        counts = self.run_job(lookback_days=30)
        self.assertEqual(counts["captured"], 3)
        self.assertEqual(counts["from_stored"], 1, "the stored summary is used, not refetched")
        self.assertNotIn(("nhl", GAME), self.fetches)
        self.assertNotIn(("nhl", "g-live"), self.fetches, "a live game is not a final")
        again = self.run_job(lookback_days=30)
        self.assertEqual(again["candidates"], 0)
        self.assertEqual(
            self.rows("SELECT COUNT(*) FROM scoring_plays WHERE league='nhl' AND game_id=?", GAME),
            [(10,)])

    def test_the_limit_takes_the_newest_games_first(self):
        self.snapshot("post", game_id="g-old", date="2026-12-20", start="2026-12-21T00:00Z")
        self.snapshot("post", game_id=GAME)
        self.publisher(_summary())
        self.run_job(lookback_days=30, limit=1)
        self.assertEqual(self.fetches, [("nhl", GAME)])

    def test_the_fan_out_is_paced(self):
        self.snapshot("post")
        self.publisher(_summary())
        with mock.patch.object(job.espn, "batch_pacing", wraps=job.espn.batch_pacing) as pacing:
            self.run_job(lookback_days=30)
        pacing.assert_called_once()

    def test_postponed_games_are_retried_rather_than_marked_captured(self):
        self.snapshot("post")
        self.publisher(_summary(state="post", completed=False, goals=0))
        counts = self.run_job(lookback_days=30)
        self.assertEqual(counts["not_completed"], 1)
        self.assertEqual(self.rows("SELECT status FROM final_box_captures"), [("not_completed",)])
        self.assertEqual(self.run_job(lookback_days=30)["candidates"], 0, "retried after a day")

    def test_a_walled_publisher_is_a_failed_run_not_a_quiet_one(self):
        self.snapshot("post")
        self.publisher(error=RuntimeError("403 Forbidden"))
        with mock.patch.object(sys, "stderr", io.StringIO()), \
                mock.patch.object(sys, "stdout", io.StringIO()):
            self.assertEqual(job.main(["--lookback-days", "30"]), 1)
        self.assertEqual(self.rows("SELECT COUNT(*) FROM final_box_captures"), [(0,)])


if __name__ == "__main__":
    unittest.main()
