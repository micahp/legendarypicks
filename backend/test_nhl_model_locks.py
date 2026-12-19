"""Tests for isolated NHL per-model locking and official-result grading."""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from fastapi import HTTPException, Response

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nhl_model_store import (NHLModelError, LOCK_LEAD, ensure_schema, grade_result, lock_feed,
                             normalize_official_result, export_locked, read_feed, DEFAULT_FEED,
                             insert_forecasts, forecast_keys, NHLModelError,
                             export_previews, preview_feed, latest_game_lines, latest_standings,
                             write_standings, parse_time, model_pick, american_to_decimal,
                             no_vig_pair, backfill_picks, expected_value, freeze_pick,
                             grade_pick, grade_game_lines, RULE_VERSION, export_record_page)
from grade_nhl_models import grade_due, main as grade_main
from capture_nhl_game_lines import TEAM_CODES, game_lines, refresh_lines
from routers import nhl_model
from routers.nhl_model import locks_payload

UTC = dt.timezone.utc
LOCK_AT = dt.datetime(2026, 10, 14, 16, 30, tzinfo=UTC)
GAME_ID = "2026020106"
MODEL_KEYS = ("B3_elo", "B5_xg_poisson", "B7_elo_xg_poisson")


def market_matrix(balanced=False):
    """Synthetic frozen score probabilities for settlement-rule tests."""
    matrix = [[0.0] * 8 for _ in range(8)]
    if balanced:
        matrix[2][3] = 0.5
        matrix[3][4] = 0.5
    else:
        matrix[2][3] = 0.6
        matrix[3][3] = 0.2  # tied statistical total 6 becomes official total 7
        matrix[3][4] = 0.2
    return matrix


def feed():
    models = {}
    for i, key in enumerate(MODEL_KEYS):
        models[key] = {
            "forecast_id": "forecast-%d" % i,
            "home_expected_goals": 3.0 + i / 10,
            "away_expected_goals": 2.7,
            "projected_total_goals": 5.7 + i / 10,
            "projected_goal_differential_home": 0.3 + i / 10,
            "home_win_probability": 0.55 + i / 100,
            "p_over_5.5": 0.51,
            "p_over_6.5": 0.35,
            "p_home_minus_1_5": 0.26,
            "p_home_plus_1_5": 0.8,
            "p_away_minus_1_5": 0.2,
            "p_away_plus_1_5": 0.74,
            "joint_score_probability_matrix_home_rows_away_columns": market_matrix(),
        }
    game = {
        "game_id": int(GAME_ID), "game_date": "2026-10-14",
        "scheduled_start_utc": "2026-10-14T18:00:00Z",
        "home_team": "WSH", "away_team": "MTL",
        "forecasted_at_utc": "2026-10-14T15:00:00Z",
        "feature_snapshot": {"as_of_utc": "2026-10-14T14:59:00Z", "elo_pre_game": {"home": 1500, "away": 1500}},
        "models": models,
        "markets": {"source": "Kalshi", "captured_at_utc": "2026-10-14T14:55:00Z", "usable": True},
    }
    return {"model_version": "nhl-prospective-2026-27-v1", "source": "test fixture", "games": [game]}


def final_document(game_id=GAME_ID):
    # Field shape checked against NHL's /v1/gamecenter/2026020002/landing payload.
    return {
        "id": int(game_id), "gameState": "OFF",
        "homeTeam": {"abbrev": "WSH", "score": 3},
        "awayTeam": {"abbrev": "MTL", "score": 2},
        "summary": {"scoring": [
            {"periodDescriptor": {"periodType": "REG"}, "goals": [
                {"teamAbbrev": {"default": "WSH"}}, {"teamAbbrev": {"default": "MTL"}},
                {"teamAbbrev": {"default": "WSH"}}, {"teamAbbrev": {"default": "MTL"}},
            ]},
            {"periodDescriptor": {"periodType": "OT"}, "goals": []},
            {"periodDescriptor": {"periodType": "SO"}, "goals": [
                {"teamAbbrev": {"default": "WSH"}},
            ]},
        ]},
    }


FIXTURE_FORECASTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures",
                                 "nhl_forecasts_first_two_games.jsonl")


def fixture_forecasts() -> list:
    """The first two real forecast games (six rows); their score distributions are in the research folder."""
    with open(FIXTURE_FORECASTS, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def store_fixture_forecasts(con) -> None:
    insert_forecasts(con, fixture_forecasts())


class NHLModelLocks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = sqlite3.connect(os.path.join(self.tmp.name, "nhl-model.db"))
        self.con.row_factory = sqlite3.Row
        ensure_schema(self.con)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def _insert_line(self, captured, home_puck_line, home_puck_price=200, away_puck_price=-240,
                     total_line=6.5, over_price=-115, under_price=-105,
                     home_moneyline=-128, away_moneyline=107):
        self.con.execute(
            "INSERT INTO nhl_game_lines (game_id, source, captured_at_utc, home_team, away_team, "
            "home_puck_line, home_puck_price, away_puck_price, total_line, over_price, under_price, "
            "home_moneyline, away_moneyline) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (GAME_ID, "bovada", captured, "WSH", "MTL", home_puck_line, home_puck_price,
             away_puck_price, total_line, over_price, under_price, home_moneyline, away_moneyline))
        self.con.commit()

    def _lock_record_game(self, game_id, start_utc):
        document = feed()
        game = document["games"][0]
        start = dt.datetime.fromisoformat(start_utc.replace("Z", "+00:00")).astimezone(UTC)
        game["game_id"] = int(game_id)
        game["game_date"] = start.date().isoformat()
        game["scheduled_start_utc"] = start_utc
        game["forecasted_at_utc"] = (start - dt.timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        game["feature_snapshot"]["as_of_utc"] = (start - dt.timedelta(hours=2, minutes=1)).isoformat().replace("+00:00", "Z")
        game["markets"]["captured_at_utc"] = (start - dt.timedelta(hours=2)).isoformat().replace("+00:00", "Z")
        lock_feed(self.con, document, start - LOCK_LEAD)

    def test_lock_stores_one_immutable_row_per_model_at_t90(self):
        report = lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual((report["due_games"], report["locked_rows"]), (1, 3))
        rows = self.con.execute("SELECT model_key,locked_at_utc FROM nhl_game_projections ORDER BY model_key").fetchall()
        self.assertEqual({row["model_key"] for row in rows}, set(MODEL_KEYS))
        self.assertEqual({row["locked_at_utc"] for row in rows}, {"2026-10-14T16:30:00Z"})
        market = self.con.execute("SELECT market_snapshot_json FROM nhl_game_projections LIMIT 1").fetchone()[0]
        self.assertFalse(json.loads(market)["comparison_usable_at_lock"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE nhl_game_projections SET home_win_probability=.99")

    def test_record_api_pages_complete_local_dates_and_only_the_selected_model(self):
        for game_id, start in (
            (2026020101, "2026-10-01T04:00:00Z"),
            (2026020102, "2026-10-02T00:00:00Z"),
            (2026020103, "2026-10-02T04:00:00Z"),
            (2026020104, "2026-10-03T00:00:00Z"),
            (2026020105, "2026-10-04T00:00:00Z"),
        ):
            self._lock_record_game(game_id, start)
        result = {"official_home_goals": 3, "official_away_goals": 2,
                  "statistical_home_goals": 3, "statistical_away_goals": 2,
                  "home_team": "WSH", "away_team": "MTL",
                  "official_winner": "home", "shootout_decided": 0}
        grade_result(self.con, "2026020105", result, dt.datetime(2026, 10, 5, tzinfo=UTC),
                     "a" * 64, "fixture")
        self.con.commit()

        first = export_record_page(self.con, 2026, "B3_elo", 2, None, "America/Chicago")
        self.assertEqual([game["game_id"] for game in first["games"]], [2026020105, 2026020104])
        self.assertEqual(first["next_before"], "2026-10-02")
        self.assertTrue(first["has_more"])
        self.assertTrue(all(list(game["models"]) == ["B3_elo"] for game in first["games"]))
        self.assertEqual(first["games"][0]["result"]["official_home_goals"], 3)
        self.assertEqual(first["games"][0]["models"]["B3_elo"]["grade"]["official_winner"], "home")

        second = export_record_page(self.con, 2026, "B3_elo", 2, first["next_before"], "America/Chicago")
        self.assertEqual([game["game_id"] for game in second["games"]],
                         [2026020103, 2026020102, 2026020101])
        self.assertFalse(second["has_more"])
        self.assertIsNone(second["next_before"])

        with mock.patch.object(nhl_model, "MODEL_DB", self.con.execute("PRAGMA database_list").fetchone()[2]):
            response = nhl_model.nhl_model_record(Response(), 2026, "B5_xg_poisson", 2,
                                                  None, "America/Chicago")
        payload = json.loads(response.body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["model"], "B5_xg_poisson")
        self.assertEqual(len(payload["games"]), 2)

    def test_record_page_rejects_invalid_model_date_count_and_timezone(self):
        for kwargs, message in (
            ({"model": "unknown"}, "unknown NHL model"),
            ({"days": 0}, "days must be between"),
            ({"before": "yesterday"}, "before must be an ISO local date"),
            ({"timezone_name": "Mars/Olympus"}, "unknown timezone"),
        ):
            args = {"season": 2026, "model": "B7_elo_xg_poisson", "days": 7,
                    "before": None, "timezone_name": "UTC"}
            args.update(kwargs)
            with self.assertRaisesRegex(ValueError, message):
                export_record_page(self.con, **args)

        with self.assertRaises(HTTPException) as error:
            nhl_model.nhl_model_record(Response(), 2026, "unknown", 7, None, "UTC")
        self.assertEqual(error.exception.status_code, 422)

    def _db_feed(self):
        store_fixture_forecasts(self.con)
        return read_feed(DEFAULT_FEED, os.path.join(self.tmp.name, "nhl-model.db"))

    def test_stored_forecasts_read_back_as_a_complete_three_model_set(self):
        ledger = self._db_feed()
        self.assertEqual(ledger["source"], "nhl_forecasts table")
        self.assertEqual(ledger["model_version"], "nhl-prospective-2026-27-v1")
        self.assertGreaterEqual(len(ledger["games"]), 2)
        for game in ledger["games"]:
            self.assertEqual(set(game["models"]), set(MODEL_KEYS))
            self.assertTrue(game["feature_snapshot"].get("model_artifact_sha256"))

    def test_stored_forecast_score_distributions_survive_the_lock_and_api_export(self):
        ledger = self._db_feed()
        game = ledger["games"][0]
        lock_at = parse_time(game["scheduled_start_utc"]) - LOCK_LEAD
        lock_feed(self.con, {**ledger, "games": [game]}, lock_at)
        payload = export_locked(self.con, 2026)
        forecast = payload["games"][0]["models"]["B7_elo_xg_poisson"]
        self.assertEqual(len(forecast["joint_score_probability_matrix_home_rows_away_columns"]), 21)
        self.assertEqual(len(forecast["home_goal_marginal_probabilities"]), 21)

    def test_repeat_is_idempotent_but_changed_feed_cannot_rewrite_lock(self):
        lock_feed(self.con, feed(), LOCK_AT)
        repeat = lock_feed(self.con, feed(), LOCK_AT + dt.timedelta(minutes=1))
        self.assertEqual((repeat["locked_rows"], repeat["already_locked"]), (0, 3))
        changed = feed()
        changed["games"][0]["models"]["B3_elo"]["home_win_probability"] = .99
        with self.assertRaisesRegex(NHLModelError, "different immutable snapshot"):
            lock_feed(self.con, changed, LOCK_AT)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_game_projections").fetchone()[0], 3)

    def test_lock_waits_for_t90_and_a_forecast_after_puck_drop_fails_closed(self):
        # Before T-90 a game is a projection, not a lock: the odds may still move and nothing
        # counts yet. At T-90 it locks. A forecast created after the scheduled start is still
        # rejected outright.
        early = lock_feed(self.con, feed(), LOCK_AT - dt.timedelta(minutes=1))
        self.assertEqual((early["locked_rows"], early["not_due"], early["due_games"]), (0, 1, 0))
        due = lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual((due["due_games"], due["locked_rows"]), (1, 3))
        late = feed()
        late["games"][0]["forecasted_at_utc"] = "2026-10-14T18:01:00Z"
        with self.assertRaisesRegex(NHLModelError, "after the scheduled game"):
            lock_feed(self.con, late, LOCK_AT)

    def test_a_game_that_reaches_its_start_unlocked_is_recorded_as_missed_once(self):
        report = lock_feed(self.con, feed(), dt.datetime(2026, 10, 14, 18, 5, tzinfo=UTC))
        self.assertEqual((report["locked_rows"], report["outside_window"], report["missed_window"],
                          report["missed_model_rows"]), (0, 1, 1, 3))
        again = lock_feed(self.con, feed(), dt.datetime(2026, 10, 14, 18, 6, tzinfo=UTC))
        self.assertEqual((again["missed_window"], again["missed_model_rows"]), (0, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_projection_lock_events").fetchone()[0], 3)

    def test_feature_snapshot_created_after_lock_is_rejected(self):
        late_feature = feed()
        late_feature["games"][0]["forecasted_at_utc"] = "2026-10-14T16:32:00Z"
        late_feature["games"][0]["feature_snapshot"]["as_of_utc"] = "2026-10-14T16:31:00Z"
        with self.assertRaisesRegex(NHLModelError, "created after the lock timestamp"):
            lock_feed(self.con, late_feature, LOCK_AT)

    def test_shootout_winner_and_statistical_score_are_separate(self):
        result = normalize_official_result(GAME_ID, final_document())
        self.assertEqual(result["official_winner"], "home")
        self.assertEqual((result["official_home_goals"], result["official_away_goals"]), (3, 2))
        self.assertEqual((result["statistical_home_goals"], result["statistical_away_goals"]), (2, 2))
        self.assertEqual(result["shootout_decided"], 1)

    def test_not_final_waits_and_mismatched_score_summary_fails(self):
        pending = final_document()
        pending["gameState"] = "LIVE"
        self.assertIsNone(normalize_official_result(GAME_ID, pending))
        bad = final_document()
        bad["homeTeam"]["score"] = 4
        with self.assertRaisesRegex(NHLModelError, "does not reconcile"):
            normalize_official_result(GAME_ID, bad)

    def test_grading_is_per_model_and_keeps_official_winner_separate(self):
        lock_feed(self.con, feed(), LOCK_AT)
        result = normalize_official_result(GAME_ID, final_document())
        count = grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1),
                             "a" * 64, "fixture")
        self.assertEqual(count, 3)
        grades = self.con.execute("""SELECT model_key,official_winner,official_home_goals,
            statistical_home_goals,statistical_away_goals,shootout_decided FROM nhl_projection_grades""").fetchall()
        self.assertEqual(len(grades), 3)
        self.assertEqual({(row["official_winner"], row["official_home_goals"], row["statistical_home_goals"],
                           row["statistical_away_goals"], row["shootout_decided"]) for row in grades},
                         {("home", 3, 2, 2, 1)})

    def test_daily_grader_waits_four_hours_and_is_idempotent(self):
        lock_feed(self.con, feed(), LOCK_AT)
        calls = []
        def fetch(gid):
            calls.append(gid)
            return final_document(gid), "b" * 64
        before_grace = LOCK_AT + dt.timedelta(hours=3, minutes=59)
        report = grade_due(self.con, before_grace, False, fetch)
        self.assertEqual((report["graded_games"], calls), (0, []))
        after_grace = LOCK_AT + dt.timedelta(days=1)
        report = grade_due(self.con, after_grace, True, fetch)
        self.assertEqual((report["graded_games"], report["graded_model_rows"]), (1, 3))
        again = grade_due(self.con, after_grace, True, fetch)
        self.assertEqual((again["locked_games"], again["graded_games"], calls.count(GAME_ID)), (0, 0, 1))

    def test_public_export_contains_lock_and_separate_grade(self):
        lock_feed(self.con, feed(), LOCK_AT)
        result = normalize_official_result(GAME_ID, final_document())
        grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1), "c" * 64, "fixture")
        exported = export_locked(self.con, 2026)
        game = exported["games"][0]
        self.assertEqual(set(game["models"]), set(MODEL_KEYS))
        self.assertEqual(game["models"]["B3_elo"]["grade"]["official_home_goals"], 3)
        self.assertEqual(game["models"]["B3_elo"]["grade"]["statistical_home_goals"], 2)

    def test_game_lines_are_graded_and_every_valid_forecast_has_a_pick_without_a_quote(self):
        lock_feed(self.con, feed(), LOCK_AT)
        result = normalize_official_result(GAME_ID, final_document())
        grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1), "d" * 64, "fixture")
        export = export_locked(self.con, 2026)["games"][0]
        for model_key in MODEL_KEYS:
            forecast = export["models"][model_key]
            # A missing sportsbook quote does not suppress a selection.
            self.assertIsNotNone(forecast["pick"])
            self.assertEqual(forecast["pick_status"], "selected")
            lines = forecast["line_grades"]
            self.assertEqual(lines["version"], "line-brier-v1")
            self.assertEqual(lines["reference"]["home_minus_1_5"]["outcome"], 0)
            self.assertEqual(lines["reference"]["away_minus_1_5"]["outcome"], 0)
            # The shootout-deciding goal is excluded from statistical targets.
            self.assertEqual(lines["reference"]["over_5_5"]["outcome"], 0)
            self.assertEqual(lines["locked_market"], {})
        self.assertEqual({row[0] for row in self.con.execute("SELECT price FROM nhl_model_picks")}, {None})

    def test_official_total_market_probability_accounts_for_shootout_goal(self):
        # The forecast matrix has 80% on 3-3 (shootout results in 4-3)
        # and 20% on 3-2 (final total 5).
        matrix = [[0.0] * 5 for _ in range(5)]
        matrix[3][3] = .8
        matrix[3][2] = .2
        forecast = {
            "p_home_minus_1_5": 0.0, "p_away_minus_1_5": 0.0,
            "p_over_5.5": .8, "p_over_6.5": 0.0,
            "p_home_plus_1_5": 1.0, "p_away_plus_1_5": 1.0,
            "joint_score_probability_matrix_home_rows_away_columns": matrix,
        }
        grade = {"official_home_goals": 4, "official_away_goals": 3,
                 "statistical_home_goals": 3, "statistical_away_goals": 3}
        quote = {"home_puck_line": -1.5, "home_puck_price": 110, "away_puck_price": -130,
                 "total_line": 6.5, "over_price": -110, "under_price": -110}
        lines = grade_game_lines(forecast, grade, GAME_ID, quote, True)
        self.assertAlmostEqual(lines["locked_market"]["total_over"]["probability"], .8)
        self.assertEqual(lines["locked_market"]["total_over"]["outcome"], 1)
        self.assertEqual(lines["reference"]["over_6_5"]["outcome"], 0)
        self.assertEqual(lines["locked_market"]["puck_home_cover"]["outcome"], 0)

    def test_total_pick_uses_the_projected_total_rule_not_the_posted_market_total(self):
        matrix = [[0.0] * 8 for _ in range(8)]
        matrix[2][2] = .3  # 4 goals: under wins
        matrix[2][3] = .3  # 5 goals: under wins
        matrix[3][3] = .2  # 6 statistical goals, 7 official after shootout
        matrix[4][2] = .2  # 6 official goals: push
        forecast = {
            "game_id": int(GAME_ID), "home_win_probability": .5,
            "projected_total_goals": 5.8,
            "p_home_minus_1_5": .2, "p_home_plus_1_5": .8,
            "p_away_minus_1_5": .2, "p_away_plus_1_5": .8,
            "p_over_5.5": .4, "p_over_6.5": 0,
            "joint_score_probability_matrix_home_rows_away_columns": matrix,
        }
        quote = {"source": "bovada", "captured_at_utc": "2026-10-14T16:29:00Z",
                 "total_line": 6.0, "over_price": -110, "under_price": -110}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        # The forecast picks Over 5.5 even though the book only posted a 6.0 total.
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("total", "over", 5.5))
        self.assertAlmostEqual(pick["model_probability"], .4)
        self.assertIsNone(pick["price"])

    def test_total_pick_survives_a_missing_probability_and_unmatched_market_line(self):
        forecast = {"projected_total_goals": 6.2}
        quote = {"total_line": 5.5, "over_price": -110, "under_price": -110}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("total", "under", 6.5))
        self.assertIsNone(pick["model_probability"])
        self.assertIsNone(pick["price"])

    def test_favorite_moneyline_remains_a_pick_without_a_posted_moneyline_price(self):
        forecast = {"projected_goal_differential_home": 1.0,
                    "projected_total_goals": 5.9, "home_win_probability": .62}
        quote = {"home_puck_line": -1.5, "home_moneyline": None, "away_moneyline": None}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("ml", "home", None))
        self.assertEqual(pick["model_probability"], .62)
        self.assertIsNone(pick["price"])

    def test_underdog_edge_keeps_the_existing_one_decimal_rounding_convention(self):
        quote = {"home_puck_line": -1.5}
        below_rounded_threshold = model_pick(
            "WSH", "MTL", {"projected_goal_differential_home": .46,
                            "home_win_probability": .6, "projected_total_goals": 5.8}, quote, GAME_ID)
        above_rounded_threshold = model_pick(
            "WSH", "MTL", {"projected_goal_differential_home": .44,
                            "home_win_probability": .6, "projected_total_goals": 5.8}, quote, GAME_ID)
        self.assertEqual((below_rounded_threshold["market"], below_rounded_threshold["side"]), ("ml", "home"))
        self.assertEqual((above_rounded_threshold["market"], above_rounded_threshold["side"],
                          above_rounded_threshold["line"]), ("spread", "away", 1.5))

    def test_total_fallback_keeps_the_existing_five_point_five_and_six_point_five_thresholds(self):
        expected = ((5.5, "under", 5.5), (5.6, "over", 5.5), (6.0, "over", 5.5),
                    (6.01, "under", 6.5), (6.5, "under", 6.5), (6.6, "over", 6.5))
        for projected, side, line in expected:
            with self.subTest(projected_total=projected):
                pick = model_pick("WSH", "MTL", {"projected_total_goals": projected}, None, GAME_ID)
                self.assertEqual((pick["side"], pick["line"]), (side, line))

    def test_total_pick_push_is_neither_win_nor_loss(self):
        result = {"official_home_goals": 4, "official_away_goals": 2, "official_winner": "home"}
        for side in ("over", "under"):
            settled = grade_pick({"market": "total", "side": side, "line": 6.0}, result)
            self.assertEqual(settled, {"won": None, "push": True, "settlement": "push"})
        self.assertEqual(grade_pick({"market": "total", "side": "under", "line": 6.5}, result)["settlement"], "won")
        self.assertEqual(grade_pick({"market": "total", "side": "over", "line": 6.5}, result)["settlement"], "lost")

    def test_whole_goal_market_push_is_not_misgraded_as_a_loss(self):
        matrix = [[0.0] * 5 for _ in range(5)]
        matrix[3][3] = 1.0
        forecast = {"p_home_minus_1_5": .1, "p_away_minus_1_5": .1,
                    "p_over_5.5": .8, "p_over_6.5": .3,
                    "joint_score_probability_matrix_home_rows_away_columns": matrix}
        grade = {"official_home_goals": 4, "official_away_goals": 3,
                 "statistical_home_goals": 3, "statistical_away_goals": 3}
        quote = {"total_line": 7.0, "over_price": -110, "under_price": -110}
        lines = grade_game_lines(forecast, grade, GAME_ID, quote, True)
        self.assertTrue(lines["locked_market"]["total_over"]["push"])
        self.assertNotIn("brier", lines["locked_market"]["total_over"])

    def test_unlocked_projection_stays_visible_after_lock_cutoff_until_lock_exists(self):
        early = dt.datetime(2026, 10, 14, 14, 0, tzinfo=UTC)
        report = preview_feed(self.con, feed(), early)
        self.assertEqual((report["preview_rows"], report["not_previewable"]), (3, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_game_projections").fetchone()[0], 0)
        previews = export_previews(self.con, 2026, early)
        self.assertEqual(len(previews), 1)
        self.assertEqual(set(previews[0]["models"]), set(MODEL_KEYS))
        self.assertTrue(all(model["preview"] for model in previews[0]["models"].values()))
        self.assertEqual(export_locked(self.con, 2026)["games"], [])
        during_game = dt.datetime(2026, 10, 14, 23, 45, tzinfo=UTC)
        self.assertEqual(len(export_previews(self.con, 2026, during_game)), 1)

        inside = dt.datetime(2026, 10, 14, 16, 45, tzinfo=UTC)
        refresh = preview_feed(self.con, feed(), inside)
        self.assertEqual(refresh["not_previewable"], 1)
        self.assertEqual(len(export_previews(self.con, 2026, inside)), 1)

        lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual(export_previews(self.con, 2026, early), [])
        self.assertEqual(len(export_locked(self.con, 2026)["games"]), 1)
        self.assertEqual(preview_feed(self.con, feed(), inside)["already_locked"], 3)
        self.assertEqual(export_previews(self.con, 2026, inside), [])

    def test_latest_bovada_snapshot_wins_and_parser_reads_full_game_lines(self):
        for captured, line in (("2026-10-14T14:00:00Z", -1.0), ("2026-10-14T14:54:42Z", -1.5)):
            self.con.execute("INSERT INTO nhl_game_lines (game_id, source, captured_at_utc, home_team, away_team, "
                             "home_puck_line, total_line) VALUES (?,?,?,?,?,?,?)",
                             (GAME_ID, "bovada", captured, "WSH", "MTL", line, 6.5))
        self.con.commit()
        latest = latest_game_lines(self.con)[GAME_ID]
        self.assertEqual((latest["captured_at_utc"], latest["home_puck_line"]), ("2026-10-14T14:54:42Z", -1.5))
        event = {"displayGroups": [{"description": "Game Lines", "markets": [
            {"description": "Moneyline", "period": {"description": "Game"},
             "outcomes": [{"type": "A", "price": {"american": "+107"}}, {"type": "H", "price": {"american": "-128"}}]},
            {"description": "Puck Line", "period": {"description": "Game"},
             "outcomes": [{"type": "A", "price": {"handicap": "1.5", "american": "-235"}},
                          {"type": "H", "price": {"handicap": "-1.5", "american": "+195"}}]},
            {"description": "Total", "period": {"description": "Game"},
             "outcomes": [{"type": "O", "price": {"handicap": "6.5", "american": "-115"}},
                          {"type": "U", "price": {"handicap": "6.5", "american": "-105"}}]},
        ]}, {"description": "Alternate Lines", "markets": [
            {"description": "Total", "period": {"description": "Game"},
             "outcomes": [{"type": "O", "price": {"handicap": "4.5", "american": "-550"}}]},
        ]}]}
        lines = game_lines(event)
        self.assertEqual((lines["home_puck_line"], lines["home_puck_price"], lines["away_puck_price"]), (-1.5, 195, -235))
        self.assertEqual((lines["total_line"], lines["over_price"], lines["under_price"]), (6.5, -115, -105))
        self.assertEqual((lines["home_moneyline"], lines["away_moneyline"]), (-128, 107))
        self.assertEqual(TEAM_CODES["Washington Capitals"], "WSH")

    def test_forecast_insert_refuses_a_repeat_and_a_partial_set(self):
        rows = fixture_forecasts()
        first_game = [r for r in rows if r["game_id"] == rows[0]["game_id"]]
        insert_forecasts(self.con, first_game)
        with self.assertRaises(NHLModelError):
            insert_forecasts(self.con, first_game)
        other = [r for r in rows if r["game_id"] != rows[0]["game_id"]]
        with self.assertRaises(NHLModelError):
            insert_forecasts(self.con, other[:2])
        self.assertEqual(len(forecast_keys(self.con)), 3)
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("DELETE FROM nhl_forecasts")
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("UPDATE nhl_forecasts SET game_date='x'")

    def test_feed_refuses_a_stored_forecast_that_no_longer_matches_its_hash(self):
        store_fixture_forecasts(self.con)
        self.con.execute("DROP TRIGGER nhl_forecast_immutable_update")
        self.con.execute("UPDATE nhl_forecasts SET record_json=replace(record_json, '\"home_team\"', '\"home_teamx\"') "
                         "WHERE rowid=1")
        self.con.commit()
        with self.assertRaises(NHLModelError):
            read_feed(DEFAULT_FEED, os.path.join(self.tmp.name, "nhl-model.db"))

    def test_applied_daily_grade_run_also_refreshes_upcoming_previews(self):
        store_fixture_forecasts(self.con)
        self.con.commit()
        path = os.path.join(self.tmp.name, "nhl-model.db")
        with mock.patch("grade_nhl_models.fetch_standings", return_value=[]):
            code = grade_main(["--db", path, "--feed", DEFAULT_FEED, "--now", "2026-10-14T12:00:00Z", "--apply"])
        self.assertEqual(code, 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_game_previews").fetchone()[0],
                         len(read_feed(DEFAULT_FEED, path)["games"]) * 3)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_game_projections").fetchone()[0], 0)

    def test_latest_standings_keeps_the_newest_snapshot_per_team(self):
        def team(day, wins, points):
            return {"teamAbbrev": {"default": "WSH"}, "date": day, "seasonId": 20262027, "gamesPlayed": wins + 3,
                    "wins": wins, "losses": 3, "otLosses": 0, "points": points}
        write_standings(self.con, [team("2026-10-13", 3, 6)], "2026-10-13T08:00:00Z")
        write_standings(self.con, [team("2026-10-14", 4, 8)], "2026-10-14T08:00:00Z")
        latest = latest_standings(self.con, 2026)["WSH"]
        self.assertEqual((latest["wins"], latest["points"], latest["standings_date"]), (4, 8, "2026-10-14"))

    def test_read_api_reads_only_the_standalone_database_and_empty_state_is_explicit(self):
        missing = locks_payload(os.path.join(self.tmp.name, "not-created.sqlite3"), 2026)
        self.assertEqual((missing["state"], missing["games"]), ("awaiting_first_lock", []))
        lock_feed(self.con, feed(), LOCK_AT)
        path = os.path.join(self.tmp.name, "nhl-model.db")
        self.con.commit()
        payload = locks_payload(path, 2026)
        self.assertEqual(payload["state"], "available")
        self.assertEqual(set(payload["games"][0]["models"]), set(MODEL_KEYS))

    def test_positive_ev_selection_follows_the_underdog_plus_one_point_five_rule(self):
        forecast = {"projected_goal_differential_home": 0.3, "projected_total_goals": 5.8,
                    "home_win_probability": 0.55, "p_over_5.5": 0.51, "p_over_6.5": 0.35,
                    "p_home_minus_1_5": 0.26, "p_home_plus_1_5": 0.8,
                    "p_away_minus_1_5": 0.2, "p_away_plus_1_5": 0.74,
                    "joint_score_probability_matrix_home_rows_away_columns": market_matrix()}
        quote = {"source": "bovada", "captured_at_utc": "2026-10-14T16:00:00Z",
                 "home_puck_line": 1.5, "home_puck_price": 200, "away_puck_price": -240,
                 "total_line": 6.5, "over_price": -115, "under_price": -105,
                 "home_moneyline": -128, "away_moneyline": 107}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        # The projected-margin rule selects home +1.5 independently of other markets.
        self.assertEqual((pick["market"], pick["side"], pick["line"], pick["price"]),
                         ("spread", "home", 1.5, 200))
        self.assertAlmostEqual(pick["model_probability"], 0.8)
        self.assertAlmostEqual(pick["expected_value"], expected_value(0.8, 200))
        self.assertAlmostEqual(pick["edge"], 0.8 - no_vig_pair(200, -240)[0])
        # The expected value is computed at the offered price, so it is not the edge.
        self.assertNotAlmostEqual(pick["expected_value"], pick["edge"])

    def test_negative_ev_selection_is_still_a_model_pick(self):
        # Every price is -110, but the frozen rule still selects the underdog +1.5.
        forecast = {"projected_goal_differential_home": 0.0, "projected_total_goals": 6.2,
                    "home_win_probability": 0.5, "p_over_5.5": 0.5, "p_over_6.5": 0.5,
                    "p_home_minus_1_5": 0.2, "p_home_plus_1_5": 0.5,
                    "p_away_minus_1_5": 0.2, "p_away_plus_1_5": 0.5,
                    "joint_score_probability_matrix_home_rows_away_columns": market_matrix(balanced=True)}
        quote = {"source": "bovada", "captured_at_utc": "2026-10-14T16:00:00Z",
                 "home_puck_line": -1.5, "home_puck_price": -110, "away_puck_price": -110,
                 "total_line": 6.5, "over_price": -110, "under_price": -110,
                 "home_moneyline": -110, "away_moneyline": -110}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        self.assertIsNotNone(pick)
        # This is the rule's selection even though the archived price implies negative EV.
        self.assertLess(pick["expected_value"], 0)

    def test_selected_line_without_a_posted_price_keeps_the_pick_and_probability(self):
        forecast = {"projected_goal_differential_home": 0.3, "projected_total_goals": 5.8,
                    "home_win_probability": 0.55, "p_home_plus_1_5": 0.8,
                    "p_away_plus_1_5": 0.74, "p_over_5.5": 0.51, "p_over_6.5": 0.35}
        quote = {"source": "bovada", "captured_at_utc": "2026-10-14T16:00:00Z",
                 "home_puck_line": 1.5, "home_puck_price": None, "away_puck_price": None}
        pick = model_pick("WSH", "MTL", forecast, quote, GAME_ID)
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("spread", "home", 1.5))
        self.assertAlmostEqual(pick["model_probability"], 0.8)
        self.assertIsNone(pick["price"])
        self.assertIsNone(pick["edge"])
        self.assertIsNone(pick["expected_value"])

    def test_missing_pick_probability_stays_missing_in_storage(self):
        lock_feed(self.con, feed(), LOCK_AT)
        self.con.execute("DROP TRIGGER nhl_pick_immutable_delete")
        self.con.execute("DELETE FROM nhl_model_picks")
        game = feed()["games"][0]
        forecast = dict(game["models"]["B3_elo"])
        forecast.pop("p_away_plus_1_5")
        quote = {"source": "bovada", "captured_at_utc": "2026-10-14T16:29:00Z",
                 "home_puck_line": -1.5, "home_puck_price": -110, "away_puck_price": -110}
        self._insert_line("2026-10-14T16:29:00Z", -1.5, -110, -110)
        report = {"pick_rows": 0, "already_picked": 0, "missing_picks": 0}
        freeze_pick(self.con, game, "B3_elo", "nhl-prospective-2026-27-v1", forecast,
                    quote, LOCK_AT, "lock", report)
        row = self.con.execute("SELECT model_probability FROM nhl_model_picks").fetchone()
        self.assertIsNone(row["model_probability"])
        self.assertIsNone(export_locked(self.con, 2026)["games"][0]["models"]["B3_elo"]["pick"]["model_probability"])

    def test_legacy_not_null_probability_schema_migrates_without_rewriting_picks(self):
        lock_feed(self.con, feed(), LOCK_AT)
        self.con.execute("DROP TRIGGER nhl_pick_immutable_update")
        self.con.execute("DROP TRIGGER nhl_pick_immutable_delete")
        self.con.execute("UPDATE nhl_model_picks SET rule_version='goal-diff-1' WHERE model_key='B3_elo'")
        columns = [row[1] for row in self.con.execute("PRAGMA table_info(nhl_model_picks)")]
        original = [tuple(row) for row in self.con.execute(
            "SELECT %s FROM nhl_model_picks ORDER BY model_key" % ",".join(columns))]

        self.con.execute("DROP INDEX idx_nhl_pick_start")
        ddl = self.con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='nhl_model_picks'").fetchone()[0]
        legacy_ddl = ddl.replace("CREATE TABLE nhl_model_picks", "CREATE TABLE nhl_model_picks_legacy", 1)
        legacy_ddl = legacy_ddl.replace("model_probability REAL,", "model_probability REAL NOT NULL,", 1)
        self.con.execute(legacy_ddl)
        names = ",".join(columns)
        self.con.execute("INSERT INTO nhl_model_picks_legacy (%s) SELECT %s FROM nhl_model_picks" % (names, names))
        self.con.execute("DROP TABLE nhl_model_picks")
        self.con.execute("ALTER TABLE nhl_model_picks_legacy RENAME TO nhl_model_picks")
        self.con.commit()

        ensure_schema(self.con)
        migrated = [tuple(row) for row in self.con.execute(
            "SELECT %s FROM nhl_model_picks ORDER BY model_key" % ",".join(columns))]
        self.assertEqual(migrated, original)
        probability_column = next(row for row in self.con.execute("PRAGMA table_info(nhl_model_picks)")
                                  if row[1] == "model_probability")
        self.assertEqual(probability_column[3], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE nhl_model_picks SET side='under'")

    def test_forecast_without_a_supported_selection_has_an_explicit_missing_state(self):
        self.assertIsNone(model_pick("WSH", "MTL", {"projected_total_goals": None}, None, GAME_ID))
        self._insert_line("2026-10-14T16:29:00Z", -1.5)
        lock_feed(self.con, feed(), LOCK_AT)
        self.con.execute("DROP TRIGGER nhl_pick_immutable_delete")
        self.con.execute("DELETE FROM nhl_model_picks")
        self._insert_line("2026-10-14T16:31:00Z", 1.5)
        model = export_locked(self.con, 2026)["games"][0]["models"]["B3_elo"]
        self.assertIsNone(model["pick"])
        self.assertEqual(model["pick_status"], "missing")
        self.assertEqual(model["locked_quote"]["captured_at_utc"], "2026-10-14T16:29:00Z")

    def test_no_quote_still_yields_a_model_pick(self):
        report = lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual((report["locked_rows"], report["pick_rows"], report["missing_picks"]), (3, 3, 0))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_model_picks").fetchone()[0], 3)
        model = export_locked(self.con, 2026)["games"][0]["models"]["B3_elo"]
        self.assertIsNotNone(model["pick"])
        self.assertEqual(model["pick_status"], "selected")
        self.assertIsNone(self.con.execute(
            "SELECT price FROM nhl_model_picks WHERE model_key='B3_elo'").fetchone()[0])
        self.assertEqual(model["home_expected_goals"], 3.0)

    def test_lock_freezes_a_pick_and_its_quote_even_after_market_movement(self):
        # Captured one minute before the lock; this quote establishes the frozen Vegas line.
        self._insert_line("2026-10-14T16:29:00Z", 1.5)
        self._insert_line("2026-10-14T16:00:00Z", 1.5)
        report = lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual((report["locked_rows"], report["pick_rows"]), (3, 3))
        picks = self.con.execute("SELECT * FROM nhl_model_picks").fetchall()
        self.assertEqual({row["market"] for row in picks}, {"spread"})
        self.assertEqual({row["side"] for row in picks}, {"home"})
        self.assertEqual({row["line"] for row in picks}, {1.5})
        self.assertEqual({row["price"] for row in picks}, {200})
        self.assertEqual({row["line_captured_at_utc"] for row in picks}, {"2026-10-14T16:29:00Z"})
        self.assertEqual({row["quote_age_seconds"] for row in picks}, {60})
        self.assertEqual({row["provenance"] for row in picks}, {"lock"})
        self.assertEqual({row["rule_version"] for row in picks}, {RULE_VERSION})
        self.assertEqual({row["settlement_basis"] for row in picks}, {"official_final_score"})
        self.assertTrue(all(row["expected_value"] > 0 for row in picks))

        # The quote itself is frozen, and it is the one captured at lock.
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_frozen_quotes").fetchone()[0], 1)
        model = export_locked(self.con, 2026)["games"][0]["models"]["B7_elo_xg_poisson"]
        exported = model["pick"]
        self.assertEqual(model["pick_status"], "selected")
        for field in ("priced", "qualifies", "price", "quote_fresh", "quote_age_seconds",
                      "market_probability", "edge", "expected_value"):
            self.assertNotIn(field, exported)
        audit = self.con.execute(
            "SELECT price,quote_age_seconds,market_probability,edge,expected_value "
            "FROM nhl_model_picks WHERE model_key='B7_elo_xg_poisson'").fetchone()
        self.assertEqual(audit["price"], 200)
        self.assertEqual(audit["quote_age_seconds"], 60)
        self.assertIsNotNone(audit["market_probability"])
        self.assertIsNotNone(audit["edge"])
        self.assertIsNotNone(audit["expected_value"])
        self.assertEqual(exported["protocol_version"], "legacy-immediate")
        self.assertEqual(exported["quote"]["captured_at_utc"], "2026-10-14T16:29:00Z")
        self.assertEqual(exported["quote"]["home_puck_line"], 1.5)
        self.assertEqual(exported["quote"]["total_line"], 6.5)

        # A line posted after the lock must not move the frozen pick or its quote, and
        # re-running the lock must not re-price an already-locked row from that later line.
        self._insert_line("2026-10-14T17:00:00Z", -1.5)
        repeat = lock_feed(self.con, feed(), LOCK_AT + dt.timedelta(minutes=1))
        self.assertEqual((repeat["locked_rows"], repeat["pick_rows"], repeat["already_picked"]), (0, 0, 0))
        after_market_move = export_locked(self.con, 2026)["games"][0]["models"]["B7_elo_xg_poisson"]
        self.assertEqual(after_market_move["pick"]["side"], "home")
        self.assertEqual(after_market_move["locked_quote"]["captured_at_utc"], "2026-10-14T16:29:00Z")
        self.assertEqual({row[0] for row in self.con.execute("SELECT line_captured_at_utc FROM nhl_model_picks")},
                         {"2026-10-14T16:29:00Z"})
        self.assertEqual({row[0] for row in self.con.execute("SELECT captured_at_utc FROM nhl_frozen_quotes")},
                         {"2026-10-14T16:29:00Z"})
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE nhl_model_picks SET side='under'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE nhl_frozen_quotes SET total_line=9")

    def test_record_grades_the_frozen_pick_against_its_own_market(self):
        self._insert_line("2026-10-14T16:00:00Z", -1.5)
        lock_feed(self.con, feed(), LOCK_AT)
        result = normalize_official_result(GAME_ID, final_document())
        grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1), "d" * 64, "fixture")
        model = export_locked(self.con, 2026)["games"][0]["models"]["B3_elo"]
        pick = model["pick"]
        # Rule 1: the away +1.5 cover clears the printed edge. Official 3-2 is a
        # one-goal home win, so away +1.5 covers.
        self.assertEqual((pick["market"], pick["side"], pick["line"]),
                         ("spread", "away", 1.5))
        self.assertEqual(pick["quote"]["away_puck_price"], -240)
        self.assertEqual(model["grade"]["official_winner"], "home")
        self.assertTrue(pick["result"]["won"])

    def test_all_three_models_keep_independent_picks_and_grades(self):
        payload = feed()
        models = payload["games"][0]["models"]
        models["B3_elo"]["projected_goal_differential_home"] = 0.3
        models["B3_elo"]["home_win_probability"] = 0.6
        models["B5_xg_poisson"]["projected_goal_differential_home"] = 0.6
        models["B5_xg_poisson"]["home_win_probability"] = 0.65
        models["B7_elo_xg_poisson"]["projected_goal_differential_home"] = 0.6
        models["B7_elo_xg_poisson"]["home_win_probability"] = 0.45
        models["B7_elo_xg_poisson"]["projected_total_goals"] = 5.8
        self._insert_line("2026-10-14T16:29:00Z", -1.5)
        lock_feed(self.con, payload, LOCK_AT)
        result = normalize_official_result(GAME_ID, final_document())
        grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1), "a" * 64, "fixture")

        exported = export_locked(self.con, 2026)["games"][0]["models"]
        self.assertEqual(set(exported), set(MODEL_KEYS))
        picks = {key: exported[key]["pick"] for key in MODEL_KEYS}
        self.assertEqual((picks["B3_elo"]["market"], picks["B3_elo"]["side"], picks["B3_elo"]["line"]),
                         ("spread", "away", 1.5))
        self.assertEqual((picks["B5_xg_poisson"]["market"], picks["B5_xg_poisson"]["side"]),
                         ("ml", "home"))
        self.assertEqual((picks["B7_elo_xg_poisson"]["market"], picks["B7_elo_xg_poisson"]["side"],
                          picks["B7_elo_xg_poisson"]["line"]), ("total", "over", 5.5))
        self.assertTrue(picks["B3_elo"]["result"]["won"])
        self.assertTrue(picks["B5_xg_poisson"]["result"]["won"])
        self.assertFalse(picks["B7_elo_xg_poisson"]["result"]["won"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_model_picks").fetchone()[0], 3)

    def test_official_pick_settlement_covers_wins_losses_and_pushes(self):
        result = {"official_home_goals": 3, "official_away_goals": 2, "official_winner": "home"}
        self.assertEqual(grade_pick({"market": "ml", "side": "home", "line": None}, result)["settlement"], "won")
        self.assertEqual(grade_pick({"market": "ml", "side": "away", "line": None}, result)["settlement"], "lost")
        self.assertEqual(grade_pick({"market": "spread", "side": "away", "line": 1.5}, result)["settlement"], "won")
        self.assertEqual(grade_pick({"market": "spread", "side": "home", "line": -1.5}, result)["settlement"], "lost")
        self.assertEqual(grade_pick({"market": "total", "side": "under", "line": 5.5}, result)["settlement"], "won")
        self.assertEqual(grade_pick({"market": "total", "side": "over", "line": 5.5}, result)["settlement"], "lost")
        self.assertEqual(grade_pick({"market": "total", "side": "over", "line": 5.0}, result),
                         {"won": None, "push": True, "settlement": "push"})

    def test_a_whole_total_can_never_push_the_pick(self):
        # The leeway rules only ever name a half line (5.5 or 6.5), so a pick cannot push.
        # A posted 6.0 total is therefore not the line the pick names.
        self.con.execute(
            "INSERT INTO nhl_game_lines (game_id, source, captured_at_utc, home_team, away_team, "
            "total_line, over_price, under_price) VALUES (?,?,?,?,?,?,?,?)",
            (GAME_ID, "bovada", "2026-10-14T16:29:00Z", "WSH", "MTL", 6.0, -110, -110))
        self.con.commit()
        lock_feed(self.con, feed(), LOCK_AT)
        before = export_locked(self.con, 2026)["games"][0]["models"]["B7_elo_xg_poisson"]["pick"]
        self.assertEqual((before["market"], before["side"], before["line"]), ("total", "over", 5.5))
        self.assertEqual(before["rule_version"], RULE_VERSION)
        self.assertEqual(before["push_probability"], 0)
        # The book posted 6.0, so the model's 5.5 selection has no posted price.
        self.assertEqual(before["quote"]["total_line"], 6.0)
        self.assertIsNone(self.con.execute(
            "SELECT price FROM nhl_model_picks WHERE model_key='B7_elo_xg_poisson'").fetchone()[0])
        result = {"official_home_goals": 4, "official_away_goals": 2,
                  "statistical_home_goals": 4, "statistical_away_goals": 2,
                  "home_team": "WSH", "away_team": "MTL",
                  "official_winner": "home", "shootout_decided": 0}
        grade_result(self.con, GAME_ID, result, LOCK_AT + dt.timedelta(days=1), "f" * 64, "fixture")
        export = export_locked(self.con, 2026)["games"][0]["models"]["B7_elo_xg_poisson"]["pick"]
        self.assertFalse(export["result"]["push"])
        rows = self.con.execute("SELECT rule_version, push_probability FROM nhl_model_picks").fetchall()
        self.assertTrue(all(row["rule_version"] == RULE_VERSION for row in rows))

    def test_read_api_carries_the_frozen_pick_and_its_quote(self):
        self._insert_line("2026-10-14T16:29:00Z", -1.5)
        lock_feed(self.con, feed(), LOCK_AT)
        self.con.commit()
        payload = locks_payload(os.path.join(self.tmp.name, "nhl-model.db"), 2026)
        model = payload["games"][0]["models"]["B7_elo_xg_poisson"]
        pick = model["pick"]
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("ml", "home", None))
        self.assertEqual(model["pick_status"], "selected")
        for field in ("priced", "qualifies", "price", "quote_fresh", "quote_age_seconds",
                      "market_probability", "edge", "expected_value"):
            self.assertNotIn(field, pick)
        self.assertIsNone(pick["result"])
        self.assertEqual(pick["quote"]["captured_at_utc"], "2026-10-14T16:29:00Z")

    def test_a_stale_fallback_quote_does_not_suppress_the_pick(self):
        # The refresh failed, so the newest quote is an hour old. It is frozen and its real
        # age is recorded as audit metadata. The pick still follows the frozen hierarchy.
        self._insert_line("2026-10-14T15:30:00Z", -1.5)
        report = lock_feed(self.con, feed(), LOCK_AT)
        self.assertEqual((report["locked_rows"], report["pick_rows"]), (3, 3))
        pick = export_locked(self.con, 2026)["games"][0]["models"]["B3_elo"]["pick"]
        self.assertIsNotNone(pick)
        audit = self.con.execute(
            "SELECT quote_age_seconds,expected_value FROM nhl_model_picks WHERE model_key='B3_elo'").fetchone()
        self.assertEqual(audit["quote_age_seconds"], 3600)
        self.assertGreater(audit["expected_value"], 0)
        for field in ("quote_fresh", "quote_age_seconds", "expected_value", "edge"):
            self.assertNotIn(field, pick)

    def test_backfill_preserves_existing_picks_and_freezes_the_quote_they_used(self):
        self._insert_line("2026-10-14T14:00:00Z", 1.5)
        lock_feed(self.con, feed(), LOCK_AT)
        columns = "game_id,model_key,market,side,line,price,rule_version"
        frozen = [tuple(row) for row in self.con.execute(
            "SELECT %s FROM nhl_model_picks ORDER BY model_key" % columns)]
        # Simulate a database locked before the frozen-quote table existed.
        self.con.execute("DROP TRIGGER nhl_frozen_quote_immutable_delete")
        self.con.execute("DELETE FROM nhl_frozen_quotes")
        self.con.commit()
        report = backfill_picks(self.con, 2026)
        self.assertEqual((report["already_picked"], report["quotes_frozen"], report["quotes_missing"]),
                         (3, 3, 0))
        # History is untouched: same picks, same rule version, no rewrite.
        self.assertEqual([tuple(row) for row in self.con.execute(
            "SELECT %s FROM nhl_model_picks ORDER BY model_key" % columns)], frozen)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_frozen_quotes").fetchone()[0], 1)
        self.assertEqual(backfill_picks(self.con, 2026)["pick_rows"], 0)

    def test_backfill_does_not_reconstruct_a_missing_historical_pick(self):
        self._insert_line("2026-10-14T14:00:00Z", 1.5)
        lock_feed(self.con, feed(), LOCK_AT)
        self.con.execute("DROP TRIGGER nhl_pick_immutable_delete")
        self.con.execute("DELETE FROM nhl_model_picks")
        self.con.commit()
        report = backfill_picks(self.con, 2026)
        self.assertEqual((report["pick_rows"], report["missing_picks"]), (0, 3))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_model_picks").fetchone()[0], 0)
        exported = export_locked(self.con, 2026)["games"][0]["models"]
        self.assertTrue(all(exported[key]["pick_status"] == "missing" for key in MODEL_KEYS))
        again = backfill_picks(self.con, 2026)
        self.assertEqual((again["pick_rows"], again["missing_picks"]), (0, 3))

    def test_preview_pick_is_derived_for_display_and_never_stored(self):
        early = dt.datetime(2026, 10, 14, 14, 0, tzinfo=UTC)
        self._insert_line("2026-10-14T13:00:00Z", 1.5)
        preview_feed(self.con, feed(), early)
        previews = export_previews(self.con, 2026, early)
        model = previews[0]["models"]["B3_elo"]
        pick = model["pick"]
        self.assertEqual((pick["market"], pick["side"], pick["line"]), ("spread", "home", 1.5))
        self.assertEqual(model["pick_status"], "selected")
        self.assertTrue(model["preview"])
        self.assertIsNone(pick["result"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_model_picks").fetchone()[0], 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM nhl_frozen_quotes").fetchone()[0], 0)


def bovada_event():
    return {"description": "Montreal Canadiens @ Washington Capitals", "startTime": 1792020600000,
            "competitors": [{"name": "Washington Capitals", "home": True}, {"name": "Montreal Canadiens", "home": False}],
            "displayGroups": [{"description": "Game Lines", "markets": [
                {"description": "Puck Line", "period": {"description": "Game"},
                 "outcomes": [{"type": "A", "price": {"handicap": "1.5", "american": "-235"}},
                              {"type": "H", "price": {"handicap": "-1.5", "american": "+195"}}]},
                {"description": "Total", "period": {"description": "Game"},
                 "outcomes": [{"type": "O", "price": {"handicap": "6.5", "american": "-115"}},
                              {"type": "U", "price": {"handicap": "6.5", "american": "-105"}}]},
            ]}]}


class NHLLineRefresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "nhl-model.db")
        con = sqlite3.connect(self.db)
        ensure_schema(con)
        store_fixture_forecasts(con)
        con.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_bovada_is_fetched_only_when_the_newest_snapshot_is_older_than_fifteen_minutes(self):
        now = dt.datetime(2026, 10, 14, 15, 0, tzinfo=UTC)
        quiet = lambda *args: None
        def fetch(sport, league):
            return [bovada_event()]
        def no_fetch(sport, league):
            raise AssertionError("Bovada must not be fetched while the newest snapshot is fresh")
        first = refresh_lines(self.db, DEFAULT_FEED, fetch, now, log=quiet)
        self.assertEqual((first["refreshed"], first["rows"]), (True, 1))
        fresh = refresh_lines(self.db, DEFAULT_FEED, no_fetch, now + dt.timedelta(minutes=10), log=quiet)
        self.assertEqual(fresh["reason"], "fresh")
        stale = refresh_lines(self.db, DEFAULT_FEED, fetch, now + dt.timedelta(minutes=16), log=quiet)
        self.assertEqual((stale["refreshed"], stale["rows"]), (True, 1))


if __name__ == "__main__":
    unittest.main()
