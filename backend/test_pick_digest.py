import json
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from pick_digest import attach

NOW = datetime(2026, 12, 30, 15, tzinfo=timezone.utc)
START = NOW + timedelta(hours=6)
DAY = START.date().isoformat()
A, B = "Chicago Bulls", "Atlanta Hawks"


def snapshot(db, gid, when, left, right, state="post", complete=True):
    obj = dict(game_id=gid, date=when.isoformat(), state=state, completed=complete,
               away=dict(name=left, abbrev="CHI" if left == A else "OTH", score=115, record="12-5"),
               home=dict(name=right, abbrev="ATL" if right == B else "OPP", score=104, record="9-8"))
    db.execute("INSERT INTO scoreboard_snapshots VALUES (?,?,?,?,?,?,?)",
               ("nba", when.date().isoformat(), gid, json.dumps(obj), state, when.isoformat(), NOW.isoformat()))


@pytest.fixture
def db():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE scoreboard_snapshots(league,game_date,game_id,payload,state,start_time,fetched_at);
    CREATE TABLE game_story(league,game_id,story,generated_at,story_phase);
    CREATE TABLE news_items(league,source,headline,url,published,layer);
    """)
    snapshot(con, "123", START, A, B, "pre", False)
    for i in range(1,6):
        snapshot(con, f"a{i}", NOW-timedelta(days=i), A, "Opponent")
        snapshot(con, f"b{i}", NOW-timedelta(days=i), "Visitor", B)
    con.execute("INSERT INTO game_story VALUES ('nba','123','The saved preview.',?,'preview')", (NOW.isoformat(),))
    con.commit()
    yield con
    con.close()


def match():
    return dict(teamA=A,teamB=B,live=False,finished=False,league="nba",gameId="123",
                matchKey="nba:123",startTime=int(START.timestamp()*1000),eventDate=DAY,
                source="scoreboard_snapshots")


def answer():
    return json.dumps(dict(headline="Can Atlanta Hawks slow Chicago Bulls?", sections=[
        dict(title="Chicago Bulls scoring", text="Chicago Bulls averaged 115.0 points over their last 5 games.", refs=[0]),
        dict(title="Atlanta Hawks defense", text="Atlanta Hawks allowed 115.0 points per game over their last 5.", refs=[0,1])]))


def test_read_only_and_comparison(db):
    db.execute("PRAGMA query_only=ON")
    m = match()
    attach(db,[m],NOW)
    assert m["digest"]["ai"] is False
    assert m["digest"]["preview"] == "The saved preview."
    assert "115.0" in m["digest"]["sections"][0]["text"]
    assert "104.0" in m["digest"]["sections"][1]["text"]
    assert not db.in_transaction


def test_ai_cache_and_news_invalidation(db):
    writer = Mock(return_value=answer())
    attach(db,[match()],NOW,writer)
    m = match()
    attach(db,[m],NOW,writer)
    assert writer.call_count == 1
    assert m["digest"]["ai"]
    original = m["digest"]
    for team, when in (("Other team", NOW), (A, NOW + timedelta(hours=1))):
        db.execute("INSERT INTO news_items VALUES ('nba','Wire',?,'https://example.com',?,'injury')",
                   (team + " news", when.isoformat()))
    m = match()
    attach(db,[m],NOW)
    assert m["digest"] == original
    db.execute("INSERT INTO news_items VALUES ('nba','Wire',?,'https://example.com/2',?,'injury')",
               (A + " injury update", NOW.isoformat()))
    m = match()
    attach(db,[m],NOW)
    assert not m["digest"]["ai"] and m["digest"]["headline"] == A + " injury update"
    assert db.execute("SELECT story FROM game_story").fetchone()[0] == "The saved preview."


@pytest.mark.parametrize("raw", [None, "bad JSON", "null", answer().replace("115.0","155.8"),
                                 answer().replace("[0]", "[99]"), answer().replace("averaged", "ruled out a player and averaged"), answer().replace("allowed","signed Superman and allowed")])
def test_reject_bad_model_copy(db, raw):
    m = match()
    attach(db,[m],NOW,Mock(return_value=raw))
    assert not m["digest"]["ai"]
    assert db.execute("SELECT COUNT(content) FROM pick_digest").fetchone()[0] == 0


def test_no_digest_at_lock_or_for_wrong_fixture(db):
    for overrides in (dict(live=True),dict(finished=True),dict(teamA="Other"),dict(startTime=0)):
        m = dict(match(), **overrides)
        attach(db,[m],NOW)
        assert "digest" not in m
    m = match()
    attach(db,[m],START)
    assert "digest" not in m


def test_nba_report_is_match_scoped_and_replaced(db):
    db.executescript("""
    CREATE TABLE nba_injury_reports(report_url,published_at);
    CREATE TABLE nba_injury_report_teams(report_url,game_date,matchup,team,submitted);
    CREATE TABLE nba_injury_report_entries(report_url,game_date,matchup,team,player_name,status,reason);
    """)
    for i in range(2):
        url = "https://example.com/" + str(i)
        db.execute("INSERT INTO nba_injury_reports VALUES (?,?)",(url,(NOW-timedelta(hours=1-i)).isoformat()))
        db.execute("INSERT INTO nba_injury_report_teams VALUES (?,?,'CHI@ATL','CHI',1)",(url,DAY))
        if i == 0:
            db.execute("INSERT INTO nba_injury_report_entries VALUES (?,?,'CHI@ATL','CHI','Example, Sam','Out','Leg')",(url,DAY))
        m = match()
        attach(db,[m],NOW)
        assert ("Sam Example" in m["digest"]["headline"]) == (i == 0)


def test_nfl_prop_slate_requires_unique_team_codes(db):
    db.execute("DELETE FROM scoreboard_snapshots WHERE game_id='123'")
    db.execute("UPDATE scoreboard_snapshots SET league='nfl'")
    m = dict(match(),league="nfl",teamA="CHI",teamB="ATL",matchKey="nfl:123",source="prop_games")
    attach(db,[m],NOW)
    assert "Chicago Bulls" in m["digest"]["sections"][0]["text"]
    db.execute("UPDATE scoreboard_snapshots SET payload=replace(payload,'Chicago Bulls','Other') WHERE game_id='a1'")
    m.pop("digest")
    attach(db,[m],NOW)
    assert "digest" not in m


def test_predict_route_serves_cached_digest_and_keeps_pick_working(tmp_path, monkeypatch):
    import asyncio
    from contextlib import closing
    from routers.games import predictions
    from test_sports_predict_api import _connection, _create_db, FakeRequest
    path = tmp_path / "slate.db"
    _create_db(path)
    now = datetime.now(timezone.utc)
    start = now + timedelta(hours=1)
    with closing(_connection(path)) as con:
        snapshot(con, "123", start, A, B, "pre", False)
        for i in range(1,6):
            snapshot(con, f"a{i}", now-timedelta(days=i), A, "Opponent")
            snapshot(con, f"b{i}", now-timedelta(days=i), "Visitor", B)
        con.execute("UPDATE scoreboard_snapshots SET fetched_at=?", (now.isoformat(),))
        con.commit()
    monkeypatch.setattr(predictions, "_db", lambda: _connection(path))
    with closing(_connection(path)) as con:
        matches, _ = predictions._sports_slate("nba")
        attach(con, matches, now, Mock(return_value=answer()))
    slate = predictions.sports_predict_slate(league="nba")
    assert slate["matches"][0]["digest"]["ai"] is True
    request = FakeRequest({"league":"nba","matchKey":"nba:123","side":"A"})
    assert asyncio.run(predictions.post_sports_pick(request,"device")).status_code == 200
    assert predictions.sports_predict_slate(league="nba")["matches"][0]["digest"]["ai"] is True
