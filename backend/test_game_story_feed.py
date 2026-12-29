import json
import sqlite3
import unittest
from datetime import datetime, timezone

from game_story_feed import game_story_feed, list_cards

NOW = datetime(2026, 12, 21, 16, tzinfo=timezone.utc)


class FeedTests(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        CREATE TABLE scoreboard_snapshots(league TEXT, game_date TEXT, game_id TEXT,
          payload TEXT, state TEXT, start_time TEXT, fetched_at TEXT, source TEXT,
          PRIMARY KEY(league,game_date,game_id));
        CREATE TABLE game_story(league TEXT, game_id TEXT, story TEXT,
          generated_at TEXT, deterministic INTEGER, story_phase TEXT, PRIMARY KEY(league,game_id));
        CREATE TABLE game_story_deterministic(league TEXT, game_id TEXT, story TEXT,
          generated_at TEXT, PRIMARY KEY(league,game_id));
        """)

    def snapshot(self, gid, state="pre", *, start="2026-12-21T20:00:00Z",
                 fetched="2026-12-21T15:00:00Z", completed=False,
                 status="Scheduled", league="nba", day="2026-12-21"):
        payload = {"game_id": gid, "state": state, "completed": completed, "status": status,
                   "away": {"name": "Away", "winner": False, "score": 98},
                   "home": {"name": "Home", "winner": True, "score": 102}}
        self.con.execute("INSERT OR REPLACE INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?,?)",
                         (league, day, gid, json.dumps(payload), state, start, fetched, "espn"))

    def legacy(self, gid, story, at="2026-12-21 14:00:00", phase=None, deterministic=0, league="nba"):
        self.con.execute("INSERT INTO game_story VALUES(?,?,?,?,?,?)",
                         (league, gid, story, at, deterministic, phase))

    def final(self, gid, **kwargs):
        self.snapshot(gid, "post", start="2026-12-21T12:00:00Z", completed=True, status="Final", **kwargs)

    def cards(self, **kwargs):
        return game_story_feed(self.con, now=NOW, **kwargs)

    def test_preview_uses_deterministic_cache_and_recap_replaces_it(self):
        self.snapshot("1")
        self.legacy("1", "Older preview")
        self.con.execute("INSERT INTO game_story_deterministic VALUES(?,?,?,?)",
                         ("nba", "1", "Accepted preview", "2026-12-21 15:00:00"))
        self.assertEqual(self.cards()[0]["body"], "Accepted preview")
        self.final("1")
        self.assertEqual(self.cards(), [])
        self.con.execute("UPDATE game_story SET story='Full recap', story_phase='recap', generated_at='2026-12-21 15:00:00'")
        card, = self.cards()
        self.assertEqual(card["title"], "Home defeats Away, 102-98")
        self.assertEqual(card["body"], "Full recap")
        self.assertEqual(card["kind"], "recap")
        self.assertNotIn("body", list_cards(self.con, now=NOW)["stories"][0])

    def test_nba_normalized_legacy_payload_did_not_have_winner_flag(self):
        self.final("1")
        self.legacy("1", "NBA recap", phase="recap")
        payload = json.loads(self.con.execute("SELECT payload FROM scoreboard_snapshots").fetchone()[0])
        for side in ("home", "away"):
            del payload[side]["winner"]
        self.con.execute("UPDATE scoreboard_snapshots SET payload=?", (json.dumps(payload),))
        self.assertEqual(self.cards()[0]["title"], "Home defeats Away, 102-98")

    def test_midgame_preview_and_unverified_final_are_not_recaps(self):
        self.final("1")
        self.legacy("1", "Written during play", "2026-12-21 13:00:00", "preview")
        self.final("2")
        self.legacy("2", "Ambiguous old row", "2026-12-21 13:00:00")
        self.snapshot("3", "post", start="2026-12-21T12:00:00Z", completed=False, status="Postponed")
        self.legacy("3", "Not played", phase="recap")
        self.snapshot("4", start="2026-12-21T12:00:00Z")
        self.legacy("4", "Expired scheduled game", "2026-12-21 10:00:00")
        self.snapshot("5", "in")
        self.legacy("5", "Live")
        self.assertEqual(self.cards(), [])

    def test_legacy_final_positive_evidence_and_league_identity(self):
        self.final("1")
        self.legacy("1", "Recap with a final observation", "2026-12-21 15:10:00")
        self.final("1", league="nfl")
        self.legacy("1", "Result fallback", deterministic=1, league="nfl")
        self.assertEqual({row["id"] for row in self.cards()}, {"game:nba:1:recap", "game:nfl:1:recap"})
        self.assertEqual(len(self.cards(league="nfl", game_id="1")), 1)
        self.assertEqual(len(list_cards(self.con, now=NOW, limit=1)["stories"]), 1)

    def test_newer_snapshot_suppresses_old_eligible_duplicate(self):
        self.snapshot("1", day="2026-12-20")
        self.legacy("1", "Preview")
        self.snapshot("1", "post", fetched="2026-12-21T15:30:00Z", status="Canceled")
        self.assertEqual(self.cards(), [])

    def test_old_schema_and_empty_caches(self):
        self.con.execute("DROP TABLE game_story")
        self.con.execute("DROP TABLE game_story_deterministic")
        self.snapshot("1")
        self.assertEqual(self.cards(), [])
        self.con.execute("CREATE TABLE game_story(league TEXT,game_id TEXT,story TEXT,generated_at TEXT)")
        self.con.execute("INSERT INTO game_story VALUES('nba','1','Original preview','2026-12-21 14:00:00')")
        self.assertEqual(self.cards()[0]["kind"], "preview")


if __name__ == "__main__":
    unittest.main()


class FinalEnrichmentTests(unittest.TestCase):
    """docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md: list and detail share one enrichment."""

    def setUp(self):
        import test_recap_photos as fx
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.addCleanup(self.con.close)
        fx.schema(self.con)

    def test_a_preview_lead_failure_still_titles_the_recap_by_its_final(self):
        from unittest.mock import patch
        import game_story_feed as feed
        import story_lead
        now = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
        with patch.object(story_lead, "stored_headlines", side_effect=RuntimeError("lead store down")):
            card, = feed.list_cards(self.con, now=now, league="nfl")["stories"]
            with patch.object(feed, "datetime", wraps=datetime) as clock:
                clock.now.return_value = now
                detail = feed.detail(self.con, "nfl", "401873149", "recap")
        self.assertTrue(card["title"].startswith("Justice Hill runs for 102 yards"))
        self.assertEqual(detail["title"], card["title"])
        self.assertIn("body", detail)
        self.assertNotIn("lead", card)
