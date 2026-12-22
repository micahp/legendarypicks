"""Synthetic contract tests; not a claim about live outlet coverage."""
import sqlite3
import unittest
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from news_editorial import editorial_feed, ensure_image_column, rank_editorial, https_image

NOW = datetime(2026, 12, 22, 20, tzinfo=timezone.utc)

def article(id, headline, **kw):
    row = dict(id=id, headline=headline, source="espn-nba", league="nba",
               layer="other", key_player=None, published="2026-12-22T19:00:00Z",
               url=f"https://example.org/news/{id}", body="", image_url=None)
    row.update(kw)
    return row

class EditorialTest(unittest.TestCase):
    def test_unseeded_business_story_can_lead_without_transaction_classification(self):
        major = article(1, "Star athlete cuts ties with sportswear company", image_url="https://example.org/image.jpg")
        other = article(2, "Guard makes a shot in Tuesday practice")
        rumor = article(3, "Star athlete cuts ties with sportswear company", layer="speculation")
        post = article(4, "Star athlete cuts ties with sportswear company", source="x")
        feed = rank_editorial([major, other, rumor, post], NOW)
        self.assertEqual([item["id"] for item in feed["featured"]], [1])
        self.assertEqual([item["id"] for item in feed["latest"]], [2])
        self.assertEqual(feed["featured"][0]["source_count"], 1)
        self.assertEqual(feed["featured"][0]["image_url"], major["image_url"])

    def test_sources_are_outlets_not_rows_and_no_duplicate_headlines(self):
        headline = "League board approves new expansion franchise in Las Vegas"
        rows = [article(1, headline), article(2, headline, source="espn"),
                article(3, headline, source="AP"),
                article(4, headline + " vote", league="nhl", source="AP")]
        feed = rank_editorial(rows, NOW)
        self.assertEqual(len(feed["featured"]), 2)
        nba = next(item for item in feed["featured"] if item["league"] == "nba")
        self.assertEqual(nba["source_count"], 2)
        self.assertFalse(feed["latest"])

    def test_empty_old_future_and_latest_order(self):
        stale = article(1, "League expansion vote", published="2026-12-14T19:00:00Z")
        future = article(2, "League expansion vote", published="2026-12-23T19:00:00Z")
        bad = article(3, "League expansion vote", published="unknown")
        self.assertEqual(rank_editorial([stale, future, bad], NOW), {"featured": [], "latest": []})
        a = article(4, "First regular game", published="2026-12-22T09:00:00Z")
        b = article(5, "Another regular game")
        self.assertEqual([x["id"] for x in rank_editorial([a,b], NOW)["latest"]], [5,4])

    def test_database_migration_home_league_and_tennis(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("""CREATE TABLE news_items(id INTEGER,league TEXT,layer TEXT,
            headline TEXT,body TEXT,url TEXT,source TEXT,published TEXT,key_player TEXT)""")
        # Compatibility with a DB from before image migration.
        self.assertEqual(editorial_feed(con, now=NOW)["featured"], [])
        ensure_image_column(con)
        ensure_image_column(con)
        for id, league in enumerate(["nba", "atp", "wta", "esports"], 1):
            row = article(id, f"League {league} expansion vote", league=league)
            cols = list(row)
            con.execute(f"INSERT INTO news_items({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
                        [row[c] for c in cols])
        self.assertEqual({r["league"] for r in editorial_feed(con, "tennis", NOW)["featured"]}, {"atp","wta"})
        self.assertEqual([r["league"] for r in editorial_feed(con, "nba", NOW)["featured"]], ["nba"])
        self.assertNotIn("esports", {r["league"] for r in editorial_feed(con, now=NOW)["featured"]})
        self.assertIn("tennis", editorial_feed(con, now=NOW)["leagues"])

    def test_unsafe_image_rejected(self):
        for value in [None, "javascript:alert(1)", "http://example.com/a", "https://user:pass@example.com/a"]:
            self.assertIsNone(https_image(value))

if __name__ == "__main__":
    unittest.main()
