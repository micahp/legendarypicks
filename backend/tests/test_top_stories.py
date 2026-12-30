"""Invented names only: the ranker must find a story from its coverage, not from who it is about."""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import top_stories as T

NOW = datetime(2026, 5, 10, 18, tzinfo=timezone.utc)
OUTLETS = ["alpha", "bravo", "carol", "delta", "echo", "foxtrot"]
TRADE = ["Sources: Comets trade Pat Vale to the Harbors for Lee Moss", "Comets have traded Pat Vale, a surprise to rivals",
         "Harbors acquire Pat Vale in blockbuster deal", "Pat Vale traded to Harbors as Lee Moss leaves",
         "Grades for the Pat Vale trade with the Harbors", "What the Pat Vale trade means for Lee Moss"]


@pytest.fixture
def con():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE news_items(id INTEGER PRIMARY KEY, league, layer, source, headline, body DEFAULT '',
                 url, published, key_player, first_seen, image_url)""")
    c.execute("CREATE TABLE scoreboard_snapshots(league, game_date, game_id, payload, state)")
    # Ordinary background coverage, one unrelated headline per outlet and day.
    for d in range(10):
        for o in OUTLETS:
            add(c, o, "Notes from the %s desk on day %d" % (o, d), hours=24 * d + 2)
    return c


def add(c, source, headline, hours=3, league="nba", layer="speculation", image=None):
    at = NOW - timedelta(hours=hours)
    n = c.execute("SELECT COUNT(*) FROM news_items").fetchone()[0]
    c.execute("INSERT INTO news_items(league,layer,source,headline,url,published,first_seen,image_url) VALUES(?,?,?,?,?,?,?,?)",
              (league, layer, source, headline, "https://%s.test/%d" % (source, n), at.strftime("%Y-%m-%dT%H:%M:%SZ"),
               at.strftime("%Y-%m-%d %H:%M:%S"), image))


def trade(c, **kw):
    for o, h in zip(OUTLETS, TRADE):
        add(c, o, h, **kw)


def test_a_widely_reported_trade_is_one_story_even_when_labelled_speculation(con):
    trade(con)
    [s] = T.top_stories(con, NOW)
    assert (s["league"], s["kind"], s["source_count"]) == ("nba", "Trade", 6)
    assert "Pat Vale" in s["headline"] and not s["headline"].startswith(("Grades", "What"))


def test_quiet_day_shows_nothing(con):
    assert T.top_stories(con, NOW) == []


def test_one_outlet_or_one_syndicated_headline_is_not_wide_coverage(con):
    for h in TRADE:
        add(con, "alpha", h)
    for o in OUTLETS:
        add(con, o, "Sources: Comets trade Kim Rowe to the Harbors", league="nfl")
    assert T.top_stories(con, NOW) == []


def test_old_story_and_social_posts_do_not_show(con):
    trade(con, hours=40)
    for h in TRADE:
        add(con, "bluesky", h)
    assert T.top_stories(con, NOW) == []


def test_everyday_subject_does_not_win_by_being_common(con):
    for d in range(1, 10):
        for o, h in zip(OUTLETS, TRADE):
            add(con, o, h + " again %d" % d, hours=24 * d + 8)
    trade(con)
    assert T.top_stories(con, NOW) == []


def rounds(c, start):
    for o, h in zip(OUTLETS, ["Ready for the National Bracket quarterfinals this week", "Eight remain in the National Bracket quarterfinals",
                              "Inside the National Bracket quarterfinals with Ridge and Shore", "Bettors like Ridge in the National Bracket quarterfinals",
                              "Weather may hit the National Bracket quarterfinals", "A bye did not help in the National Bracket so far"]):
        add(c, o, h, league="ncaaf", layer="other", hours=20)
    c.execute("INSERT INTO scoreboard_snapshots VALUES('ncaaf',?,'g1',?,'pre')", (start.strftime("%Y-%m-%d"), json.dumps({
        "date": start.strftime("%Y-%m-%dT%H:%MZ"), "subtitle": "National Bracket Quarterfinal",
        "home": {"name": "Shore Gulls"}, "away": {"name": "Ridge Rams"}})))


def test_a_decisive_game_raises_its_round_only_when_close(con):
    rounds(con, NOW + timedelta(hours=26))
    [s] = T.top_stories(con, NOW)
    assert (s["kind"], s["game"]["game_id"]) == ("Postseason", "g1")
    con.execute("DELETE FROM scoreboard_snapshots")
    assert T.top_stories(con, NOW) == []


def test_two_events_in_one_league_do_not_fill_the_section(con):
    trade(con)
    for o, h in zip(OUTLETS, TRADE):
        add(con, o, h.replace("Pat Vale", "Sam Reed").replace("Lee Moss", "Al Dunn").replace("Harbors", "Pines"))
    rounds(con, NOW + timedelta(hours=26))
    assert sorted(s["league"] for s in T.top_stories(con, NOW)) == ["nba", "ncaaf"]


def test_photo_from_another_outlet_must_be_about_the_subject(con):
    trade(con)
    add(con, "golf", "Lee Moss traded with a pick, sources say", image="https://img.test/moss.jpg")
    assert T.top_stories(con, NOW)[0]["image_url"] is None
    add(con, "hotel", "Pat Vale traded on a busy night", image="https://img.test/vale.jpg")
    assert T.top_stories(con, NOW)[0]["image_url"] == "https://img.test/vale.jpg"


def test_a_round_leads_with_the_headline_about_its_next_game(con):
    rounds(con, NOW + timedelta(hours=26))
    con.execute("UPDATE scoreboard_snapshots SET payload=replace(payload,'Quarterfinal\"','Quarterfinal at the Acme Lantern Bowl\"')")
    # A headline naming both teams is about the next game too; leave only the bowl's name to find it.
    con.execute("DELETE FROM news_items WHERE headline LIKE '%Ridge and Shore%'")
    add(con, "golf", "Lantern Bowl to open the National Bracket with two fast teams", league="ncaaf")
    assert T.top_stories(con, NOW)[0]["headline"].startswith("Lantern Bowl")
