#!/usr/bin/env python3
"""The registry exists to make an unschedulable or uncheckable job impossible to add.

These tests assert that refusal, not the happy path. A registry that accepts a job nobody
can verify is the defect it was built to remove: `ingest_soccer_logs.py` existed, worked,
was tested, and ran never, and nothing anywhere noticed for 28 days.
"""
import datetime as dt
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ingest_registry
import monitor_ingest_freshness as monitor
import run_ingest_jobs
import run_props_ingest


def _job(**overrides):
    job = {
        "id": "example",
        "cadence_min": 60,
        "timeout_sec": 600,
        "host_lock": "espn",
        "steps": [["ingest_example.py"]],
        "needs_api_base": False,
        "freshness": [{
            "table": "player_game_logs",
            "date_column": "game_date",
            "stale_hours": 48,
            "label": "example rows",
        }],
    }
    job.update(overrides)
    return job


class TheShippedRegistryIsValid(unittest.TestCase):
    def test_the_real_registry_validates(self):
        ingest_registry.validate()

    def test_every_shipped_job_declares_a_freshness_target(self):
        for job in ingest_registry.JOBS:
            self.assertTrue(job["freshness"], job["id"])

    def test_every_shipped_step_names_a_script_that_exists(self):
        """A step naming a missing script would schedule a job that can only ever fail."""
        here = os.path.dirname(os.path.abspath(__file__))
        for job in ingest_registry.JOBS:
            for step in job["steps"]:
                script = step[0]
                if script.startswith("-"):
                    continue
                self.assertTrue(os.path.isfile(os.path.join(here, script)),
                                "{}: {} does not exist".format(job["id"], script))

    def test_tennis_v2_capture_and_grading_runs_on_the_ingest_timer(self):
        job = next(j for j in ingest_registry.JOBS
                   if j["id"] == "tennis_v2_research_ledger")
        self.assertEqual(job["cadence_min"], 30)
        self.assertEqual(job["host_lock"], "tennis_model")
        self.assertEqual(job["steps"], [["tennis_v2_research_ledger.py", "--days", "7"]])
        self.assertTrue(any(
            target["table"] == "ingest_runs"
            and "tennis_v2_research_ledger" in target.get("where", "")
            for target in job["freshness"]
        ))

    def test_game_winner_picks_have_a_scheduled_grader(self):
        job = next(j for j in ingest_registry.JOBS if j["id"] == "sports_picks_settlement")
        self.assertEqual(job["cadence_min"], 30)
        self.assertEqual(job["steps"], [["settle_sports_picks.py"]])
        self.assertEqual(job["host_lock"], "sports_picks")
        self.assertEqual(job["databases"], ["dev"])
        self.assertIn("sports_picks_settlement", job["freshness"][0]["where"])

    def test_home_prop_preview_has_a_weekly_publisher_job(self):
        job = next(j for j in ingest_registry.JOBS if j["id"] == "home_prop_refresh")
        self.assertEqual(job["cadence_min"], 10080)
        self.assertEqual(job["steps"], [["home_prop_refresh.py", "--apply"]])
        self.assertEqual(job["freshness"][0]["table"], "home_prop_cache")

    def test_nba_schedule_refresh_runs_on_both_databases(self):
        job = next(j for j in ingest_registry.JOBS if j["id"] == "nba_schedule")
        self.assertEqual(job["databases"], ["dev", "prod"])
        self.assertEqual(job["cadence_min"], 30)
        self.assertEqual(job["host_lock"], "nba_com")
        self.assertEqual(job["steps"], [["ingest_nba_schedule.py", "--open", "--apply"]])

    def test_nba_recent_player_logs_run_on_the_ingest_timer(self):
        job = next(j for j in ingest_registry.JOBS if j["id"] == "nba_player_logs")
        self.assertEqual(job["databases"], ["dev", "prod"])
        self.assertEqual(job["cadence_min"], 360)
        self.assertEqual(job["host_lock"], "espn")
        self.assertEqual(job["steps"], [["ingest_nba_logs.py", "--recent-days", "14"],
                                        ["ingest_nba_season_from_logs.py", "--apply"]])
        self.assertTrue(any(
            target["table"] == "ingest_runs"
            and "nba_player_logs" in target["where"]
            for target in job["freshness"]
        ))

    def test_sportsdataverse_nba_boxscores_run_on_the_ingest_timer(self):
        job = next(j for j in ingest_registry.JOBS
                   if j["id"] == "nba_sportsdataverse_logs")
        self.assertEqual(job["databases"], ["dev"])
        self.assertEqual(job["cadence_min"], 360)
        self.assertEqual(job["host_lock"], "sportsdataverse")
        self.assertEqual(job["steps"], [["ingest_nba_sportsdataverse.py", "--recent-seasons", "2"]])
        self.assertTrue(any(
            target["table"] == "ingest_runs"
            and "nba_sportsdataverse_logs" in target["where"]
            for target in job["freshness"]
        ))

    def test_published_roster_cutover_argument_tracks_the_runtime_gate(self):
        step = ingest_registry._published_roster_step
        with mock.patch.dict(os.environ, {"LP_MLS_CUTOVER": ""}):
            self.assertEqual(step(), ["ingest_published_rosters.py", "--apply"])
        for value in ("1", "true", "YES", " on "):
            with mock.patch.dict(os.environ, {"LP_MLS_CUTOVER": value}):
                self.assertEqual(
                    step(),
                    ["ingest_published_rosters.py", "--apply", "--mls-cutover"],
                )
        for value in ("0", "false", "off", "unexpected"):
            with mock.patch.dict(os.environ, {"LP_MLS_CUTOVER": value}):
                self.assertEqual(step(), ["ingest_published_rosters.py", "--apply"])


class ARegistryRefusesWhatCannotBeChecked(unittest.TestCase):
    def test_a_job_with_no_freshness_target_is_refused(self):
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(freshness=[])])

    def test_a_freshness_target_missing_its_threshold_is_refused(self):
        broken = [{"table": "t", "date_column": "d", "label": "x"}]
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(freshness=broken)])

    def test_a_non_positive_stale_hours_is_refused(self):
        broken = [{"table": "t", "date_column": "d", "label": "x", "stale_hours": 0}]
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(freshness=broken)])

    def test_a_job_with_no_steps_is_refused(self):
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(steps=[])])

    def test_a_missing_required_key_is_refused(self):
        for key in ("cadence_min", "timeout_sec", "host_lock", "steps", "freshness"):
            job = _job()
            del job[key]
            with self.assertRaises(ingest_registry.RegistryError, msg=key):
                ingest_registry.validate([job])

    def test_duplicate_ids_are_refused(self):
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(), _job()])

    def test_a_non_positive_cadence_is_refused(self):
        with self.assertRaises(ingest_registry.RegistryError):
            ingest_registry.validate([_job(cadence_min=0)])


class OneEngineNotTwo(unittest.TestCase):
    """The whole point of the thin runner: no second copy of the ledger or the locks."""

    def test_the_jobs_runner_drives_the_props_engine(self):
        self.assertIs(run_ingest_jobs.run_props_ingest, run_props_ingest)

    def test_listing_jobs_shows_the_jobs_not_the_props_providers(self):
        ids = run_props_ingest._provider_ids(ingest_registry.JOBS)
        self.assertEqual(ids, ingest_registry.job_ids())
        self.assertNotIn("bovada", ids)

    def test_the_props_registry_is_untouched_by_default(self):
        """The live props timer must behave exactly as before this change."""
        self.assertEqual(run_props_ingest._provider_ids(),
                         [p["id"] for p in run_props_ingest.PROVIDERS])
        self.assertIn("bovada", run_props_ingest._provider_ids())

    def test_freshness_targets_carry_the_job_that_feeds_them(self):
        for target in ingest_registry.freshness_targets():
            self.assertIn("job", target)
            self.assertIn(target["job"], ingest_registry.job_ids())


class DatabaseScopedJobs(unittest.TestCase):
    def test_prod_fantasy_scoring_takes_every_second_firing(self):
        job = next(j for j in ingest_registry.JOBS if j["id"] == "nba_dfs_live_stats")
        floor = job["cadence_min"] - run_props_ingest.CADENCE_EARLY_TOLERANCE_MIN
        self.assertGreater(floor, 42.4)     # 99th percentile gap between prod firings, 2026-12-12 to 12-26
        self.assertLess(floor, 44.7)        # shortest gap across two firings

    def test_prod_selects_nba_schedule_but_not_sportsdataverse(self):
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            prod_path = os.path.join(tmp, "picks.db")
            open(prod_path, "wb").close()
            with mock.patch.dict(os.environ, {"LP_DB_PATH": prod_path}):
                selected, excluded = run_props_ingest._select_jobs_for_database(
                    ingest_registry.JOBS, os.environ["LP_DB_PATH"]
                )
                selected_ids = {job["id"] for job in selected}
                excluded_ids = {job["id"] for job in excluded}
                # final_boxscores is dev-only until production writes are approved.
                nba_ids = {"nba_sportsdataverse_logs", "final_boxscores"}
                self.assertTrue(nba_ids.isdisjoint(selected_ids))
                self.assertTrue(nba_ids.issubset(excluded_ids))
                self.assertIn("nba_schedule", selected_ids)
                self.assertIn("nba_player_logs", selected_ids)
                self.assertIn("nba_injury_report", selected_ids)
                self.assertIn("nba_dfs_live_stats", selected_ids)

                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(run_ingest_jobs.main(["--list"]), 0)
                listing = output.getvalue()
                self.assertIn("nba_schedule", listing)
                self.assertIn("nba_player_logs", listing)
                self.assertNotIn("nba_sportsdataverse_logs", listing)
                self.assertIn("skipped_scope=3 (database=prod)", listing)

                for job_id in sorted(nba_ids):
                    output = io.StringIO()
                    with mock.patch.object(
                        run_props_ingest, "_try_lock", return_value=io.StringIO()
                    ), contextlib.redirect_stdout(output):
                        self.assertEqual(
                            run_ingest_jobs.main(
                                ["--only", job_id, "--dry-run"]
                            ),
                            0,
                        )
                    self.assertIn(
                        "Skipping {}: skipped_scope (database=prod allowed=dev)".format(job_id),
                        output.getvalue(),
                    )


class TheMonitorFailsClosed(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "t.db")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE player_game_logs(league TEXT, game_date TEXT)")
        con.commit()
        con.close()
        self.now = dt.datetime(2026, 9, 6, 12, 0, tzinfo=dt.timezone.utc)
        self.target = {"job": "j", "label": "rows", "table": "player_game_logs",
                       "date_column": "game_date", "stale_hours": 48}

    def _levels(self, targets=None):
        return [lvl for lvl, _ in monitor.check(
            "test", self.db, targets or [self.target], now=self.now)]

    def _insert(self, date):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO player_game_logs VALUES('mls', ?)", (date,))
        con.commit()
        con.close()

    def test_fresh_rows_pass(self):
        self._insert("2026-09-05")
        self.assertEqual(self._levels(), ["OK"])

    def test_stale_rows_alert(self):
        self._insert("2026-08-08")
        self.assertEqual(self._levels(), ["ALERT"])

    def test_an_empty_table_alerts_rather_than_passing(self):
        """No rows is the loudest stale, not a vacuous pass."""
        self.assertEqual(self._levels(), ["ALERT"])

    def test_a_missing_table_alerts(self):
        missing = dict(self.target, table="table_that_does_not_exist")
        self.assertEqual(self._levels([missing]), ["ALERT"])

    def test_a_missing_database_alerts(self):
        result = monitor.check("test", os.path.join(self.dir, "nope.db"), [self.target])
        self.assertEqual([lvl for lvl, _ in result], ["ALERT"])

    def test_an_unparseable_date_alerts_rather_than_reading_as_fresh(self):
        self._insert("not-a-date")
        self.assertEqual(self._levels(), ["ALERT"])

    def test_hour_precision_so_a_settlement_gap_is_visible(self):
        """A settlement stall is hours, not days. Day granularity could not see the real
        defect: prod settled nothing for 14.5h against a 6h threshold."""
        target = dict(self.target, date_column="game_date", stale_hours=6)
        self._insert("2026-09-06T03:00:00+00:00")
        self.assertEqual(self._levels([target]), ["ALERT"])

    def test_a_timestamp_inside_the_threshold_is_fresh(self):
        target = dict(self.target, stale_hours=6)
        self._insert("2026-09-06T09:00:00+00:00")
        self.assertEqual(self._levels([target]), ["OK"])

    def test_prospective_capture_health_reports_minutes_since_success(self):
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE ingest_runs(provider TEXT, status TEXT, finished_at TEXT)")
        con.execute("INSERT INTO ingest_runs VALUES(?,?,?)", (
            "tennis_v2_research_ledger", "ok", "2026-09-06T11:47:00+00:00"))
        con.commit()
        con.close()
        target = {
            "job": "tennis_v2_research_ledger",
            "label": "tennis V2 prospective forecasts and grades",
            "table": "ingest_runs",
            "date_column": "finished_at",
            "where": "provider = 'tennis_v2_research_ledger' AND status = 'ok'",
            "stale_hours": 2,
            "age_label": "last successful prospective capture",
        }

        result = monitor.check("test", self.db, [target], now=self.now)

        self.assertEqual(result[0][0], "OK")
        self.assertIn("last successful prospective capture 13m ago", result[0][1])

    def test_a_bare_date_is_read_as_the_START_of_that_day(self):
        """Never fresher than reality: a date-only value must not round in our favour."""
        self.assertEqual(monitor._parse_when("2026-09-06"),
                         dt.datetime(2026, 9, 6, 0, 0, tzinfo=dt.timezone.utc))


class StaleMeansBehindThePublisher(unittest.TestCase):
    """2026-10-06: MLS on an international break and Leagues Cup finished alerted hourly
    as 101h and 701h stale while we held every match FotMob had finished."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "t.db")
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE player_game_logs(league TEXT, game_date TEXT)")
        con.execute("INSERT INTO player_game_logs VALUES('mls', '2026-10-02T00:00:00+00:00')")
        con.execute("CREATE TABLE publisher_schedule(league TEXT, publisher TEXT,"
                    " newest_finished TEXT, finished_count INTEGER, checked_at TEXT)")
        con.commit()
        con.close()
        self.now = dt.datetime(2026, 10, 6, 6, 0, tzinfo=dt.timezone.utc)
        self.target = {"job": "j", "label": "mls", "table": "player_game_logs",
                       "date_column": "game_date", "where": "league = 'mls'",
                       "stale_hours": 48,
                       "published": {"league": "mls", "publisher": "fotmob"}}

    def _publish(self, newest, checked):
        con = sqlite3.connect(self.db)
        con.execute("INSERT INTO publisher_schedule VALUES('mls', 'fotmob', ?, 404, ?)",
                    (newest, checked))
        con.commit()
        con.close()

    def _levels(self):
        return [lvl for lvl, _ in monitor.check("test", self.db, [self.target], now=self.now)]

    def test_a_break_with_everything_held_passes(self):
        self._publish("2026-10-02", "2026-10-06T05:40:00+00:00")
        self.assertEqual(self._levels(), ["OK"])

    def test_behind_the_publisher_past_the_threshold_alerts(self):
        self._publish("2026-10-03", "2026-10-06T05:40:00+00:00")
        self.assertEqual(self._levels(), ["ALERT"])

    def test_behind_the_publisher_inside_the_threshold_passes(self):
        self._publish("2026-10-05", "2026-10-06T05:40:00+00:00")
        self.assertEqual(self._levels(), ["OK"])

    def test_a_dead_ingest_cannot_read_as_caught_up(self):
        self._publish("2026-10-02", "2026-10-03T05:40:00+00:00")
        self.assertEqual(self._levels(), ["ALERT"])

    def test_no_recorded_schedule_alerts(self):
        self.assertEqual(self._levels(), ["ALERT"])

    def test_a_missing_schedule_table_alerts(self):
        con = sqlite3.connect(self.db)
        con.execute("DROP TABLE publisher_schedule")
        con.commit()
        con.close()
        self.assertEqual(self._levels(), ["ALERT"])


if __name__ == "__main__":
    unittest.main()
