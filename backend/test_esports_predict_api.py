#!/usr/bin/env python3

import asyncio
import os
import sys
import tempfile
import unittest
from unittest import mock


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Importing the esports router initializes the pick ledger.  Point that isolated
# import-time side effect at a disposable database, never a dev/prod database.
_TEST_DB = tempfile.NamedTemporaryFile(prefix="predict-api-", suffix=".db", delete=False)
_TEST_DB.close()
os.environ["LP_DB_PATH"] = _TEST_DB.name

from routers.esports import predict, picks, slate_state  # noqa: E402


def _match(title, team_a, team_b, start, *, live=False, finished=False):
    return {
        "matchKey": "{}||{}||{}||Test League".format(team_a, team_b, title),
        "teamA": team_a,
        "teamB": team_b,
        "title": title,
        "league": "Test League",
        "startTime": start,
        "logoA": "a.png",
        "logoB": "b.png",
        "live": live,
        "finished": finished,
        "favorite": {"name": team_a, "pct": 55},
        "psId": 123,
        "watch": {"url": "large detail must not leak into the list"},
        "score": {"a": 1, "b": 0},
        "unusedBlob": {"rows": [1, 2, 3]},
    }


class EsportsPredictApiTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_TEST_DB.name)
        except FileNotFoundError:
            pass

    def setUp(self):
        # Original fixtures use milliseconds from the epoch.
        self.enterContext(mock.patch.object(predict.time, "time", return_value=0.75))
        self.upcoming = {
            "source": "fixture",
            "matches": [
                _match("LoL", "Live A", "Live B", 3000, live=True),
                _match("Call of Duty", "COD A", "COD B", 1000),
                _match("Call of Duty", "Old A", "Old B", 500, finished=True),
                _match("CS2", "CS A", "CS B", 2000),
                _match("Valorant", "", "Missing team", 1500),
            ],
        }

    def test_scoped_initials_across_all_titles(self):
        rows = []
        for title in predict._ESPORTS_TITLES.values():
            full = _match(title, "Lynn Vision", "Wept Xyloid Melancholy", 2000)
            short = _match(title, "Wxm", "Lynn Vision", 2000)
            full.update(psId=None, logoA=None, logoB=None, _origin="bovada")
            short.update(league="Other feed", _origin="pandascore")
            rows.extend([full, short])
            # A late source rename can bypass the initial clustering pass.
            live = dict(short, state="live", live=True)
            self.assertEqual([live], slate_state._suppress_display_dupes(
                [dict(full, state="scheduled"), live]))
            for change in ({"teamB": "Other"}, {"startTime": 3000},
                           {"teamA": "WXM Academy"}):
                self.assertEqual(2, len(slate_state._cluster([full, {**short, **change}])))
        merged = slate_state._suppress_display_dupes(slate_state._cluster(rows))
        self.assertEqual(len(predict._ESPORTS_TITLES), len(merged))
        for row in merged:
            self.assertEqual(("b.png", "a.png"), (row["logoA"], row["logoB"]))
        result = predict.build_predict_slate({"matches": merged}, "all")
        self.assertTrue(all(t["match_count"] == 1 for t in result["titles"]))

    def test_stale_unknown_and_started_matches_do_not_consume_slots(self):
        base = self.upcoming["matches"][3]
        rows = [dict(base, startTime=start, matchKey=str(start)) for start in (None, 749, 750, 751)]
        rows.append(dict(base, state="ended_unknown"))
        result = predict.build_predict_slate({"matches": rows}, "cs2")
        self.assertEqual([751], [m["startTime"] for m in result["matches"]])
        self.assertEqual(1, sum(t["match_count"] for t in result["titles"]))

    def test_ambiguous_ledger_key_cannot_offer_a_pick(self):
        base = self.upcoming["matches"][3]
        rows = [base, dict(base, startTime=90000000)]
        self.assertFalse(predict.build_predict_slate({"matches": rows}, "cs2")["matches"])

    def test_server_owns_deadline_for_create_change_and_delete(self):
        row = self.upcoming["matches"][3]
        key = row["matchKey"]
        request = mock.Mock()
        request.json = mock.AsyncMock(return_value={"matchKey": key, "side": "A", "lockAt": 999999})
        def submit():
            return asyncio.run(picks.post_pick(request, "fixture-device")).status_code

        with mock.patch.object(picks, "esports_upcoming", return_value=self.upcoming):
            self.assertEqual(200, submit())
            request.json.return_value["side"] = "B"
            for change in ({"live": True}, {"finished": True}, {"startTime": None},
                           {"startTime": 750}, {"startTime": 749}, {"matchKey": "unknown"}):
                with mock.patch.dict(row, change):
                    self.assertEqual(409, submit())
                    self.assertEqual(409, asyncio.run(picks.delete_pick(key, "fixture-device")).status_code)
            with picks._conn() as db:
                saved = db.execute("SELECT side, lock_at FROM esports_picks WHERE match_key=?", (key,)).fetchone()
                self.assertEqual(("A", 2000), tuple(saved))
            self.assertEqual(200, submit())
            self.assertEqual(200, asyncio.run(picks.delete_pick(key, "fixture-device")).status_code)

    def test_title_alias_returns_only_open_lightweight_rows(self):
        result = predict.build_predict_slate(self.upcoming, title="cod")

        self.assertEqual("call-of-duty", result["selected_title"]["slug"])
        self.assertEqual(1, result["match_count"])
        self.assertEqual("COD A", result["matches"][0]["teamA"])
        self.assertNotIn("watch", result["matches"][0])
        self.assertNotIn("score", result["matches"][0])

    def test_default_selects_a_title_with_a_live_match(self):
        result = predict.build_predict_slate(self.upcoming)

        self.assertEqual("league-of-legends", result["selected_title"]["slug"])
        self.assertEqual(["Live A"], [row["teamA"] for row in result["matches"]])

    def test_all_title_combines_every_supported_open_match_live_first(self):
        result = predict.build_predict_slate(self.upcoming, title="all")

        self.assertEqual({"slug": "all", "label": "All Esports"}, result["selected_title"])
        self.assertEqual(3, result["match_count"])
        self.assertEqual(["Live A", "COD A", "CS A"], [row["teamA"] for row in result["matches"]])
        self.assertEqual(["LoL", "Call of Duty", "CS2"], [row["title"] for row in result["matches"]])

    def test_all_supported_titles_are_stable_even_when_empty(self):
        result = predict.build_predict_slate(self.upcoming, title="overwatch")
        options = {row["slug"]: row for row in result["titles"]}

        self.assertIn("overwatch", options)
        self.assertEqual(0, options["overwatch"]["match_count"])
        self.assertEqual([], result["matches"])

    def test_invalid_title_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            predict.build_predict_slate(self.upcoming, title="not-a-game")

    def test_route_reuses_existing_upcoming_cache(self):
        with mock.patch.object(predict, "esports_upcoming", return_value=self.upcoming):
            result = predict.predict_slate(title="cs2")

        self.assertEqual("counter-strike-2", result["selected_title"]["slug"])
        self.assertEqual(["CS A"], [row["teamA"] for row in result["matches"]])

    def test_league_slate_splits_schedule_and_results_without_full_row_leak(self):
        result = predict.build_league_slate(self.upcoming, title="call-of-duty")

        self.assertEqual("call-of-duty", result["selected_title"]["slug"])
        self.assertEqual(["COD A"], [row["teamA"] for row in result["matches"]])
        self.assertEqual(["Old A"], [row["teamA"] for row in result["results"]])
        self.assertNotIn("unusedBlob", result["matches"][0])
        option = next(row for row in result["titles"] if row["slug"] == "call-of-duty")
        self.assertEqual(1, option["match_count"])
        self.assertEqual(1, option["result_count"])

    def test_league_route_reuses_existing_upcoming_cache(self):
        with mock.patch.object(predict, "esports_upcoming", return_value=self.upcoming):
            result = predict.league_slate("cs2")

        self.assertEqual("counter-strike-2", result["selected_title"]["slug"])
        self.assertEqual(["CS A"], [row["teamA"] for row in result["matches"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
