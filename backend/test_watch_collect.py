#!/usr/bin/env python3
"""Contract tests for the Watch collector; no network and no managed DB required.

Every test injects ``fetch``/``verify`` so the suite proves the PUBLICATION GATE,
not YouTube's uptime.  The gates are the product here: a wrong or dead video
reaching the player is the failure this file exists to make impossible.
"""

import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import watch_collect as wc  # noqa: E402


PWHL = {
    "id": "pwhl-youtube", "publisher": "Professional Women's Hockey League",
    "platform": "youtube", "delivery": "youtube_embed", "channel": "@thepwhlofficial",
    "official_url": "https://www.youtube.com/@thepwhlofficial",
    "availability": "always_free", "territory_note": "x", "title_policy": "x",
    "evidence_url": "https://www.thepwhl.com/x", "enabled": True,
}
FIBA = {
    "id": "fiba-youtube", "publisher": "FIBA Basketball",
    "platform": "youtube", "delivery": "youtube_embed", "channel": "@FIBA",
    "official_url": "https://www.youtube.com/@FIBA",
    "availability": "event_specific", "territory_note": "x", "title_policy": "x",
    "evidence_url": "https://www.fiba.basketball/x", "enabled": True,
}
FIFA = {
    "id": "fifa-plus", "publisher": "FIFA+", "platform": "fifa_plus",
    "delivery": "external_free", "channel": None,
    "official_url": "https://www.plus.fifa.com/",
    "availability": "event_specific", "territory_note": "x", "title_policy": "x",
    "evidence_url": "https://ipt.fifa.com/x", "enabled": True,
}

GAME = {"videoId": "Gx0c_0FnFCU", "status": "upcoming",
        "title": "LIVE - KB stars v Denso Iris | FIBA Women's Basketball League Asia 2026 | Group Phase"}
LIVE_GAME = {"videoId": "AAAAAAAAAAA", "status": "live",
             "title": "MONTREAL @ OTTAWA | 2026 PWHL"}
SHOW = {"videoId": "BBBBBBBBBBB", "status": "upcoming",
        "title": "MONTREAL @ OTTAWA GAME 4 REACTION | WALTER CUP FINALS"}
NOW = dt.datetime(2026, 10, 13, 12, 0, 0, tzinfo=dt.timezone.utc)


def ok_fetch(_handle):
    return [GAME]


def ok_verify(_video_id, _handle):
    return True, "ok"


class TitleGateTests(unittest.TestCase):
    def test_show_and_press_content_is_rejected(self):
        for title in ("2026 PWHL Draft | June 17, 2026",
                      "MONTREAL @ OTTAWA GAME 4 REACTION | WALTER CUP FINALS",
                      "PWHL SAN JOSE EXPANSION ANNOUNCEMENT: MAY 19, 2026",
                      "SEMI FINAL RECAP! USA AND CANADA ADVANCE",
                      "How to watch the Walter Cup Final"):
            ok, why = wc.event_title_ok(title)
            self.assertFalse(ok, title)
            self.assertIn("show/press content", why)

    def test_a_real_fixture_passes(self):
        for title in ("LIVE - Flamengo v Defensor Sporting | Liga Sudamericana de Baloncesto FIBA 2026 | Group Phase",
                      "MONTREAL @ OTTAWA | 2026 PWHL",
                      "OTTAWA - MONTREAL | PWHL"):
            ok, why = wc.event_title_ok(title)
            self.assertTrue(ok, "%s -> %s" % (title, why))

    def test_a_title_with_no_opponent_separator_is_rejected(self):
        # No show keyword, so this fails on the separator alone -- that is the
        # check under test.  A title carrying BOTH signals is rejected by the
        # show gate first (see test_show_and_press_content_is_rejected).
        for title in ("PWHL SEASON TWO WALTER CUP FINAL",
                      "USA TAKES GOLD IN MILAN CORTINA 2026"):
            ok, why = wc.event_title_ok(title)
            self.assertFalse(ok, title)
            self.assertIn("opponent", why)

    def test_empty_title_is_rejected(self):
        self.assertFalse(wc.event_title_ok("")[0])


class CompetitionTests(unittest.TestCase):
    def test_three_part_title_takes_the_competition_not_the_stage(self):
        got = wc._competition_from_title(
            "LIVE - KB stars v Denso Iris | FIBA Women's Basketball League Asia 2026 | Group Phase",
            "FIBA Basketball")
        self.assertEqual("FIBA Women's Basketball League Asia 2026", got)

    def test_two_part_title_takes_the_second_segment(self):
        self.assertEqual("2026 PWHL",
                         wc._competition_from_title("MONTREAL @ OTTAWA | 2026 PWHL", "PWHL"))

    def test_no_separator_falls_back_to_the_publisher(self):
        self.assertEqual("PWHL", wc._competition_from_title("MONTREAL @ OTTAWA", "PWHL"))


class GateOneTests(unittest.TestCase):
    def test_external_free_source_is_skipped_and_publishes_nothing(self):
        wc.WATCH_SOURCES = (FIFA,)
        payload = wc.build_snapshot(fetch=ok_fetch, verify=ok_verify, now=NOW)
        self.assertEqual([], payload["broadcasts"])
        self.assertIn("link-out destination", payload["checks"][0]["note"])

    def test_disabled_source_is_not_checked(self):
        wc.WATCH_SOURCES = (dict(PWHL, enabled=False),)
        payload = wc.build_snapshot(fetch=ok_fetch, verify=ok_verify, now=NOW)
        self.assertEqual([], payload["checks"])


class GateThreeTests(unittest.TestCase):
    def test_failed_verification_publishes_nothing(self):
        wc.WATCH_SOURCES = (PWHL,)
        payload = wc.build_snapshot(
            fetch=lambda _h: [dict(LIVE_GAME)],
            verify=lambda _v, _h: (False, "embedding not permitted (oEmbed refused)"),
            now=NOW)
        self.assertEqual([], payload["broadcasts"])
        self.assertEqual(1, len(payload["errors"]))
        self.assertIn("oEmbed refused", payload["errors"][0]["error"])

    def test_event_specific_requires_the_per_event_free_check(self):
        wc.WATCH_SOURCES = (FIBA,)
        original = wc.per_event_free
        try:
            wc.per_event_free = lambda _v: (False, "video is paid or members-only, not free")
            payload = wc.build_snapshot(fetch=ok_fetch, verify=ok_verify, now=NOW)
        finally:
            wc.per_event_free = original
        self.assertEqual([], payload["broadcasts"])
        self.assertIn("members-only", payload["errors"][0]["error"])

    def test_event_specific_publishes_once_free_is_confirmed(self):
        wc.WATCH_SOURCES = (FIBA,)
        original = wc.per_event_free
        try:
            wc.per_event_free = lambda _v: (True, "ok")
            payload = wc.build_snapshot(fetch=ok_fetch, verify=ok_verify, now=NOW)
        finally:
            wc.per_event_free = original
        self.assertEqual(1, len(payload["broadcasts"]))
        self.assertEqual("event_specific", payload["broadcasts"][0]["availability"])

    def test_always_free_does_not_spend_a_free_check_request(self):
        wc.WATCH_SOURCES = (PWHL,)
        calls = []
        original = wc.per_event_free
        try:
            wc.per_event_free = lambda v: (calls.append(v), (True, "ok"))[1]
            wc.build_snapshot(fetch=lambda _h: [dict(LIVE_GAME)], verify=ok_verify, now=NOW)
        finally:
            wc.per_event_free = original
        self.assertEqual([], calls)


class CarryForwardTests(unittest.TestCase):
    def test_discovery_failure_carries_last_verified_with_its_original_age(self):
        wc.WATCH_SOURCES = (PWHL,)
        previous = {"broadcasts": [{
            "id": "pwhl-youtube-OLDVIDEOID", "sourceId": "pwhl-youtube",
            "title": "OTTAWA @ MONTREAL | PWHL", "competition": "PWHL",
            "videoId": "OLDVIDEOID", "status": "live",
            "checkedAt": "2026-10-13T11:00:00Z", "availability": "always_free",
        }]}

        def boom(_handle):
            raise OSError("channel page unreachable")

        payload = wc.build_snapshot(previous=previous, fetch=boom, verify=ok_verify, now=NOW)

        self.assertEqual(1, len(payload["broadcasts"]))
        # The original checkedAt survives, so the reader can see the true age.
        self.assertEqual("2026-10-13T11:00:00Z", payload["broadcasts"][0]["checkedAt"])
        self.assertEqual(1, len(payload["errors"]))
        self.assertIn("OSError", payload["errors"][0]["error"])
        self.assertIn("carried forward", payload["checks"][0]["note"])

    def test_a_failed_source_never_substitutes_a_different_video(self):
        wc.WATCH_SOURCES = (PWHL,)
        previous = {"broadcasts": [{
            "id": "pwhl-youtube-OLDVIDEOID", "sourceId": "pwhl-youtube",
            "title": "OTTAWA @ MONTREAL | PWHL", "competition": "PWHL",
            "videoId": "OLDVIDEOID", "status": "live",
            "checkedAt": "2026-10-13T11:00:00Z",
        }]}

        def boom(_handle):
            raise OSError("down")

        payload = wc.build_snapshot(previous=previous, fetch=boom, verify=ok_verify, now=NOW)
        self.assertEqual({"OLDVIDEOID"}, {r["videoId"] for r in payload["broadcasts"]})


class SnapshotTests(unittest.TestCase):
    def test_snapshot_is_live_first_and_self_describing(self):
        wc.WATCH_SOURCES = (PWHL,)
        payload = wc.build_snapshot(
            fetch=lambda _h: [dict(GAME), dict(LIVE_GAME)], verify=ok_verify, now=NOW)
        self.assertEqual("watch-broadcast-v1", payload["schemaVersion"])
        self.assertEqual("watch-source-v1", payload["registryVersion"])
        self.assertTrue(payload["generated_at"].endswith("Z"))
        self.assertEqual("live", payload["broadcasts"][0]["status"])

    def test_write_is_atomic_and_leaves_no_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "watch_broadcasts.json")
            wc.WATCH_SOURCES = (PWHL,)
            payload = wc.build_snapshot(
                fetch=lambda _h: [dict(LIVE_GAME)], verify=ok_verify, now=NOW)
            wc.write_snapshot(payload, path)
            self.assertTrue(os.path.exists(path))
            self.assertFalse(os.path.exists(path + ".partial"))
            with open(path) as fh:
                self.assertEqual(1, len(json.load(fh)["broadcasts"]))

    def test_identical_content_is_rewritten_so_generated_at_proves_liveness(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "watch_broadcasts.json")
            wc.WATCH_SOURCES = (PWHL,)
            first = wc.build_snapshot(fetch=lambda _h: [dict(LIVE_GAME)], verify=ok_verify, now=NOW)
            wc.write_snapshot(first, path)
            later = NOW + dt.timedelta(minutes=10)
            second = wc.build_snapshot(previous=first, fetch=lambda _h: [dict(LIVE_GAME)],
                                       verify=ok_verify, now=later)
            wc.write_snapshot(second, path)
            with open(path) as fh:
                stored = json.load(fh)
            self.assertEqual(second["generated_at"], stored["generated_at"])
            self.assertNotEqual(first["generated_at"], stored["generated_at"])

    def test_snapshot_carries_the_fields_the_watch_page_renders(self):
        wc.WATCH_SOURCES = (FIBA,)
        original = wc.per_event_free
        try:
            wc.per_event_free = lambda _v: (True, "ok")
            payload = wc.build_snapshot(fetch=ok_fetch, verify=ok_verify, now=NOW)
        finally:
            wc.per_event_free = original
        row = payload["broadcasts"][0]
        for field in ("id", "sourceId", "title", "competition", "videoId", "status", "checkedAt"):
            self.assertIn(field, row)
        self.assertEqual("FIBA Women's Basketball League Asia 2026", row["competition"])


class PageReadTests(unittest.TestCase):
    def _free(self, html):
        with mock.patch.object(wc, "_get", return_value=html):
            return wc.per_event_free("abc")[0]

    def test_a_login_wall_is_not_read_as_free(self):
        self.assertFalse(self._free('"playabilityStatus":{"status":"LOGIN_REQUIRED"'))
        self.assertTrue(self._free('"playabilityStatus":{"status":"LIVE_STREAM_OFFLINE"'))

    def test_an_empty_channel_is_a_failed_fetch(self):
        with mock.patch.object(wc, "_channel_streams", return_value=[]):
            with self.assertRaises(RuntimeError):
                wc.channel_streams("@FIBA")

    def test_scheduled_start_is_utc_or_none(self):
        with mock.patch.object(wc, "_get", return_value='"scheduledStartTime":"1798310700"'):
            self.assertEqual("2026-12-26T18:45:00Z", wc.scheduled_start("abc"))
        with mock.patch.object(wc, "_get", return_value="nothing"):
            self.assertIsNone(wc.scheduled_start("abc"))

    def test_upcoming_games_are_listed_soonest_first(self):
        games = [dict(GAME, videoId="later"), dict(GAME, videoId="sooner")]
        times = {"later": "2026-12-27T20:45:00Z", "sooner": "2026-12-26T18:45:00Z"}
        with mock.patch.object(wc, "WATCH_SOURCES", wc.WATCH_SOURCES[:1]):
            payload = wc.build_snapshot(fetch=lambda _h: games, verify=ok_verify, now=NOW, starts=times.get)
        self.assertEqual(["sooner", "later"], [row["videoId"] for row in payload["broadcasts"]])


if __name__ == "__main__":
    unittest.main()
