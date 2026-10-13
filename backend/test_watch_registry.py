#!/usr/bin/env python3
"""Contract tests for the Watch source registry; no network or managed DB required."""

import json
import os
import sys
import tempfile
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from routers.watch_registry import (  # noqa: E402
    WATCH_SOURCES,
    public_broadcasts,
    public_sources,
    validate_broadcasts,
    validate_registry,
)
from routers.watch import router as watch_router  # noqa: E402


class WatchRegistryTests(unittest.TestCase):
    def test_public_contract_exposes_only_enabled_sources(self):
        payload = public_sources()

        self.assertEqual("watch-source-v1", payload["schemaVersion"])
        self.assertEqual({"pwhl-youtube", "fiba-youtube", "fifa-plus"},
                         {row["id"] for row in payload["sources"]})
        self.assertIn("discovery metadata only", payload["publicationRule"])

    def test_event_specific_sources_are_not_claimed_as_generally_free(self):
        payload = {row["id"]: row for row in public_sources()["sources"]}

        self.assertEqual("event_specific", payload["fiba-youtube"]["availability"])
        self.assertEqual("event_specific", payload["fifa-plus"]["availability"])
        self.assertIn("Do not auto-publish", payload["fiba-youtube"]["titlePolicy"])

    def test_invalid_embed_source_fails_before_publication(self):
        bad = ({
            "id": "bad", "delivery": "youtube_embed", "availability": "always_free",
            "official_url": "https://example.test", "evidence_url": "https://example.test/evidence",
            "title_policy": "must verify", "channel": None,
        },)
        with self.assertRaisesRegex(ValueError, "official channel handle"):
            validate_registry(bad)

    def test_registry_is_exposed_by_a_read_only_route(self):
        routes = {route.path: route.methods for route in watch_router.routes}
        self.assertEqual({"GET"}, routes["/api/watch/sources"])
        self.assertEqual({"GET"}, routes["/api/watch/broadcasts"])

    def test_broadcast_contract_only_returns_concrete_verified_embeds(self):
        # Isolate from whatever the collector last wrote: this asserts the SEED
        # fallback contract, so point the snapshot path at a file that is not there.
        os.environ["LP_WATCH_SNAPSHOT"] = os.path.join(HERE, "data", "no-such-watch-snapshot.json")
        payload = public_broadcasts()

        self.assertEqual("watch-broadcast-v1", payload["schemaVersion"])
        self.assertEqual("seed", payload["source"])
        self.assertEqual(1, len(payload["broadcasts"]))
        self.assertEqual("WhVHB8C9mPY", payload["broadcasts"][0]["videoId"])
        self.assertEqual("ended", payload["broadcasts"][0]["status"])

    def test_collector_snapshot_is_served_and_malformed_one_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "watch_broadcasts.json")
            os.environ["LP_WATCH_SNAPSHOT"] = path

            with open(path, "w") as fh:
                json.dump({"broadcasts": [{
                    "id": "fiba-youtube-Gx0c_0FnFCU", "sourceId": "fiba-youtube",
                    "title": "LIVE - KB stars v Denso Iris | FIBA Women's Basketball League Asia 2026",
                    "competition": "FIBA Women's Basketball League Asia 2026",
                    "videoId": "Gx0c_0FnFCU", "status": "live",
                    "checkedAt": "2026-10-13T11:00:00Z",
                }]}, fh)
            payload = public_broadcasts()
            self.assertEqual("collector", payload["source"])
            self.assertEqual(["Gx0c_0FnFCU"], [b["videoId"] for b in payload["broadcasts"]])

            # A malformed snapshot must not become a broken board: fall back to seed.
            with open(path, "w") as fh:
                fh.write("{not json")
            payload = public_broadcasts()
            self.assertEqual("seed", payload["source"])
            self.assertEqual("WhVHB8C9mPY", payload["broadcasts"][0]["videoId"])

    def test_unverified_broadcast_cannot_be_published(self):
        bad = ({
            "id": "bad", "source_id": "fiba-youtube", "title": "Bad", "competition": "Test",
            "video_id": "abc123", "status": "live", "checked_at": "2026-08-21T00:00:00Z",
            "embed_verified": False, "free_verified": True, "official_verified": True,
        },)
        with self.assertRaisesRegex(ValueError, "publication checks"):
            validate_broadcasts(bad)


if __name__ == "__main__":
    unittest.main()
