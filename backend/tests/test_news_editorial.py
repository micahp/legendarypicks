"""Synthetic contract tests; not a claim about live outlet coverage."""
import sqlite3
import unittest
from unittest.mock import patch
import os
import tempfile
import xml.etree.ElementTree as ET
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
    def test_outlets_show_their_own_names_not_storage_keys(self):
        from news_editorial import _publisher
        cases = {"espn-nba": "ESPN", "sbnation": "SB Nation", "awfulannouncing": "Awful Announcing",
                 "cbs sports": "CBS Sports", "the athletic": "The Athletic", "the-athletic": "The Athletic",
                 "yahoo sports": "Yahoo Sports", "si.com": "Sports Illustrated", "Hoops Rumors": "Hoops Rumors",
                 "pro hockey rumors": "Pro Hockey Rumors", "house of the house": "House of the House"}
        for key, name in cases.items():
            self.assertEqual(_publisher({"source": key}), name, key)
        major = article(1, "Center signs extension with contender", source="cbs sports")
        twin = article(2, "Center signs extension with contender", source="cbssports")
        feed = rank_editorial([major, twin], NOW)
        story = (feed["featured"] + feed["latest"])[0]
        self.assertEqual(story["source"], "CBS Sports")
        self.assertEqual(story["source_count"], 1)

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
            row = article(id, f"League {league} expansion vote", league=league, source="espn-" + league)
            cols = list(row)
            con.execute(f"INSERT INTO news_items({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
                        [row[c] for c in cols])
        self.assertEqual({r["league"] for r in editorial_feed(con, "tennis", NOW)["featured"]}, {"atp","wta"})
        self.assertEqual([r["league"] for r in editorial_feed(con, "nba", NOW)["featured"]], ["nba"])
        self.assertNotIn("esports", {r["league"] for r in editorial_feed(con, now=NOW)["featured"]})
        self.assertIn("tennis", editorial_feed(con, now=NOW)["leagues"])

    def test_home_ranks_only_the_readers_leagues_together(self):
        # Four leagues each with a strong story: ranked across all, another league can take one
        # of the three featured places; ranked over the reader's leagues, it cannot.
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("""CREATE TABLE news_items(id INTEGER,league TEXT,layer TEXT,
            headline TEXT,body TEXT,url TEXT,source TEXT,published TEXT,key_player TEXT,image_url TEXT)""")
        for id, league in enumerate(["mls", "nba", "nfl", "ufc", "atp"], 1):
            row = article(id, f"{league} board approves expansion record deal", league=league, source="espn-" + league)
            cols = list(row)
            con.execute(f"INSERT INTO news_items({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
                        [row[c] for c in cols])
        mine = editorial_feed(con, now=NOW, only=["nba", "nfl"])
        self.assertEqual({r["league"] for r in mine["featured"] + mine["latest"]}, {"nba", "nfl"})
        self.assertEqual({r["league"] for r in editorial_feed(con, now=NOW, only=["tennis"])["featured"]}, {"atp"})
        self.assertIn("mls", editorial_feed(con, now=NOW)["leagues"])

    def test_publisher_images_and_ingestion_roundtrip(self):
        from ingest_league_news.fetch import espn_image, rss_image, parse_og_image
        from ingest_league_news.store import upsert
        from news_classifier import classify
        image = "https://example.org/cover.jpg"
        self.assertEqual(espn_image({"images": [{"url": image}]}), image)
        self.assertEqual(espn_image({"athletes": [{"id": 4, "headshot": {"href": image}}]}), image)
        self.assertIsNone(espn_image({"athletes": [{"headshot": {"href": image}}]}))
        self.assertEqual(rss_image(ET.fromstring(
            f'<item xmlns:m="http://search.yahoo.com/mrss/"><m:thumbnail url="{image}"/></item>')), image)
        self.assertEqual(parse_og_image(f'<meta property="og:image" content="{image}">'), image)
        self.assertIsNone(parse_og_image('<meta property="og:image" content="javascript:alert(1)">'))
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"LP_DB_PATH": directory + "/test.db"}):
            # Force the standalone news-table path; do not initialize unrelated
            # application tables or use a managed DB in this unit test.
            with patch.dict(sys.modules, {"_core": None}):
                row = article(1, "Nike cuts ties with Kevin Durant", image_url=image)
                row.update(classify(row["headline"], "nba"))
                self.assertEqual(upsert([row]), (1, 0))
                row.update(image_url=None, league="unclassified")
                self.assertEqual(upsert([row]), (0, 1))
            with sqlite3.connect(os.environ["LP_DB_PATH"]) as con:
                con.row_factory = sqlite3.Row
                result = editorial_feed(con, "nba", NOW)["featured"][0]
                self.assertEqual(result["image_url"], image)
                self.assertEqual(result["headline"], row["headline"])

    def test_open_query_conflict_does_not_assign_arbitrary_league(self):
        from ingest_league_news.collect import collect_open_news
        rows = [article(1, "Unclear headline", league_hint="nba"),
                article(1, "Unclear headline", league_hint="nhl")]
        with patch("ingest_league_news.collect.collect_news_search", return_value=rows) as collector:
            output = collect_open_news()
            self.assertEqual(len(output), 1)
            self.assertIsNone(output[0]["league_hint"])
            self.assertTrue(any(q["league_hint"] == "nba" and "when:1d" in q["seed"]
                                for q in collector.call_args.args[0]))

    def test_rewritten_event_earns_one_feature_and_keeps_other_events_separate(self):
        rows = [
            article(1, "Jordan Lane loses lifetime Acme deal", source="Daily"),
            article(2, "Acme terminates partnership with Jordan Lane", source="Wire"),
            article(3, "Jordan Lane attorney criticizes Acme for terminating deal", source="Post"),
            article(4, "Acme ends Jordan Lane endorsement", source="Daily"),
            article(5, "Jordan Lane signs new Acme deal", source="Ledger"),
            article(6, "Jordan Lane loses lifetime Zenith deal", source="Gazette"),
            article(7, "Jordan Lane denies Acme ends lifetime deal", source="Bulletin"),
            article(8, "Jordan Lane sprains ankle before Acme tournament", layer="injury"),
        ]
        for batch in (rows, rows[::-1]):
            feed = rank_editorial(batch, NOW)
            lead = feed["featured"][0]
            self.assertNotEqual(lead["id"], 3)
            self.assertEqual(lead["source_count"], 3)
            self.assertEqual({s["source"] for s in lead["sources"]}, {"Daily", "Wire", "Post"})
            self.assertEqual(lead["headline"], rows[lead["id"] - 1]["headline"])
            ids = {x["id"] for x in feed["featured"][1:] + feed["latest"]}
            self.assertEqual(ids, {5, 6, 7, 8})

    def test_similar_deals_have_distinct_participants(self):
        for first, second in [
            ("New York Knicks sign Alex Gray to contract", "New York Knicks sign Bill Lowe to contract"),
            ("Jordan Lane loses lifetime Acme deal", "Jordan Lane loses lifetime Zenith deal"),
        ]:
            feed = rank_editorial([article(1, first), article(2, second)], NOW)
            self.assertEqual(len(feed["featured"] + feed["latest"]), 2)

    def test_expansion_approval_and_reaction_merge_without_merging_another_market(self):
        rows = [
            article(1, "Las Vegas fans celebrate NBA expansion as city prepares for new franchise", source="KSNV"),
            article(2, "NBA owners unanimously approve Las Vegas expansion team", source="ESPN"),
            article(3, "NBA owners approve Mexico City expansion team", source="Wire"),
            article(4, "NBA considers new arena as Las Vegas nears expansion vote", source="Gazette"),
        ]
        result = rank_editorial(rows, NOW)
        self.assertEqual({row["id"] for row in result["featured"] + result["latest"]}, {2, 3, 4})
        self.assertEqual(next(row["source_count"] for row in result["featured"] if row["id"] == 2), 2)

    def test_same_publisher_game_and_injury_headlines_merge(self):
        rows = [
            article(1, "Stars forward Jason Robertson exits win in first period with lower-body injury", layer="injury"),
            article(2, "Stars beat Flames 5-2 but lose top scorer Jason Robertson to injury", layer="injury"),
            article(3, "Stars say Jason Robertson could return from injury next week", layer="injury"),
        ]
        result = rank_editorial(rows, NOW)
        self.assertEqual(len(result["featured"] + result["latest"]), 2)
        self.assertIn(3, {row["id"] for row in result["featured"] + result["latest"]})

    def test_professional_and_college_context(self):
        from news_classifier import classify, classify_publisher
        for headline, league in [
            ("Oklahoma City Thunder reach playoff round", "nba"),
            ("Detroit Pistons beat Oklahoma City", "nba"),
            ("NBA playoff race in Michigan", "nba"),
            ("Red Wings return to Michigan", "nhl"),
            ("Pistons win playoff game in Michigan", "nba"),
            ("NFL playoff race in Georgia", "nfl"),
            ("Oklahoma Sooners make College Football Playoff", "ncaaf"),
            ("Michigan Wolverines advance in CFP", "ncaaf"),
            ("Playoff bracket released", "unclassified"),
        ]:
            self.assertEqual(classify(headline)["league"], league, headline)
        for source, league in [("espn-nba", "nba"), ("espn-ncaaf", "ncaaf"),
                               ("espn-nfl", "nfl"), ("espn-nhl", "nhl")]:
            self.assertEqual(classify_publisher("Oklahoma playoff update", source)["league"], league)
        self.assertEqual(classify("College football playoff begins", "nba")["league"], "ncaaf")

    def test_old_league_errors_are_corrected_before_sql_partition(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        con.execute("""CREATE TABLE news_items(id INTEGER,league TEXT,layer TEXT,
            headline TEXT,body TEXT,url TEXT,source TEXT,published TEXT,key_player TEXT)""")
        con.execute("""INSERT INTO news_items VALUES(1,'ncaaf','other','Pistons beat Thunder',
                    '', 'https://example.org/game','espn-nba','2026-12-22T18:00:00Z',NULL)""")
        self.assertEqual(editorial_feed(con, "nba", NOW)["latest"][0]["league"], "nba")
        self.assertEqual(editorial_feed(con, "ncaaf", NOW)["latest"], [])
        self.assertEqual(con.execute("SELECT league FROM news_items").fetchone()[0], "ncaaf")

    def test_unsafe_image_rejected(self):
        for value in [None, "javascript:alert(1)", "http://example.com/a", "https://user:pass@example.com/a"]:
            self.assertIsNone(https_image(value))

if __name__ == "__main__":
    unittest.main()
