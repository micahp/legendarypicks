"""Exercise real HTTP and SQL paths. Reconstruct the publisher shape from archived facts."""
import json
from pathlib import Path
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

import _core
import core_stories
from routers import game_extras
from settlement.stored_summary import ensure_table

ROOT = Path(__file__).resolve().parents[1] / "docs/research/postgame-content-demo-2026-11-10"


def rows(name):
    return [json.loads(line) for line in (ROOT / name).read_text().splitlines()]


@pytest.fixture
def app(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setattr(_core, "DB", str(path))
    monkeypatch.delenv("LP_DETERMINISTIC_STORY_ENGINE", raising=False)
    def forbidden(*args, **kwargs):
        pytest.fail("final requested a model or ESPN")
    monkeypatch.setattr(_core, "_deepseek_chat", forbidden)
    monkeypatch.setattr(core_stories.espn, "game_result", forbidden)
    monkeypatch.setattr(core_stories.espn, "summary", forbidden)
    api = FastAPI()
    api.include_router(game_extras.router)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE scoreboard_snapshots(league,game_id,state,payload,fetched_at,start_time,source)")
    ensure_table(con)
    with TestClient(api) as client:
        yield con, client
    con.close()


def seed(con, b):
    game = b["game"]
    league, gid = game["league"], game["game_id"]
    score = dict(game_id=gid, state="post", status="Final", completed=True, status_detail=game["status_detail"])
    sides, blocks = [], []
    groups = {"points": {"points": "points", "rebounds": "rebounds"}} if league == "nba" else {
        "passing": {"passingYards": "passing_yards", "passingTouchdowns": "passing_touchdowns"},
        "receiving": {"receivingYards": "receiving_yards"}, "rushing": {"rushingYards": "rushing_yards"}}
    for t in b["teams"]:
        tid = t["publisher_team_id"]
        score[t["side"]] = dict(abbrev=t["id"], name=t["name"], score=float(t["score"]))
        periods = b.get("segments", {}).get("period_scores", {}).get(tid, [])
        team = dict(abbreviation=t["id"], id=tid)
        sides.append(dict(homeAway=t["side"], team=team, score=str(t["score"]),
                          linescores=[dict(displayValue=str(i)) for i in periods]))
        stats = []
        for group, fields in groups.items():
            athletes = [dict(athlete=dict(id=p["id"], displayName=p["name"]),
                             stats=[str(p["stats"].get(k, "")) for k in fields.values()])
                        for p in b["players"] if p["team_id"] == t["id"] and set(fields.values()) & p["stats"].keys()]
            stats.append(dict(name=group, keys=list(fields), athletes=athletes))
        blocks.append(dict(team=team, statistics=stats))
    status = dict(type=dict(state="post", completed=True, name="STATUS_FINAL"))
    box = dict(header=dict(competitions=[dict(id=gid, status=status, competitors=sides)]),
               boxscore=dict(players=blocks))
    con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)",
                (league,gid,"post",json.dumps(score),b["sources"][0]["captured_at"],game["start_utc"],"espn"))
    con.execute("INSERT INTO game_summaries VALUES(?,?,?,?,?,?,?)",
                (league,gid,json.dumps(box),"post",1,b["sources"][1]["captured_at"],"espn_summary"))
    con.commit()
    return f"/api/game/{league}/{gid}/story"


def test_all_100_archived_games_through_http(app):
    con, client = app
    expected = {(r["league"], r["game_id"]): r for r in rows("heldout-v03-results.jsonl")}
    assert len(expected) == 100
    for b in rows("heldout-fixtures.jsonl"):
        url = seed(con, b)
        want = expected.pop((b["game"]["league"], b["game"]["game_id"]))
        result = client.get(url).json()
        assert result["phase"] == "recap" and result["generator"] == "postgame-v0.3"
        assert result["headline"] == want["headline"], url
        assert result["story"] == " ".join([want["lede"], *want["paragraphs"]]), url
    assert not expected


def test_late_box_and_corrections(app, monkeypatch):
    con, client = app
    b = rows("heldout-fixtures.jsonl")[0]
    url = seed(con, b)
    con.execute("CREATE TABLE nfl_schedule(espn)")
    monkeypatch.setattr(core_stories, "_nfl_recap_stakes", lambda *a: [
        "Old title. This was already true before this game ended, so this result did not cause it.",
        "Unknown. It is not known which result settled this, so do not say that this game did.",
        "Verified consequence. This result settled it."])
    con.execute("UPDATE game_summaries SET completed=0")
    con.commit()
    first = client.get(url).json()
    assert "Stroud" not in first["story"]
    assert "Verified consequence." in first["story"]
    assert "Unknown" not in first["story"] and "Old title" not in first["story"]
    con.execute("UPDATE game_summaries SET completed=1")
    con.commit()
    rich = client.get(url).json()
    assert "Stroud" in rich["story"] and not rich["cached"]
    assert client.get(url + "?refresh=true").json()["cached"]
    con.execute("UPDATE game_summaries SET payload=json_set(payload,'$.header.competitions[0].id','wrong')")
    con.commit()
    assert client.get(url).json()["story"] == first["story"]
    con.execute("UPDATE scoreboard_snapshots SET payload=json_set(payload,'$.status_detail','Canceled')")
    con.commit()
    assert client.get(url).json()["story"] is None


def test_preview_survives_and_legacy_recap_is_replaced(app):
    con, client = app
    b = next(b for b in rows("heldout-fixtures.jsonl") if b["game"]["league"] == "nba")
    url = seed(con, b)
    gid = b["game"]["game_id"]
    con.execute("CREATE TABLE game_story_deterministic(league,game_id,story,generated_at)")
    con.execute("INSERT INTO game_story_deterministic VALUES('nba',?,'Original preview','2026-10-01 12:00:00')", (gid,))
    con.execute("CREATE TABLE game_story(league,game_id,story,generated_at,PRIMARY KEY(league,game_id))")
    con.execute("INSERT INTO game_story VALUES('nba',?,'Incorrect recap','2026-11-11 21:00:00')", (gid,))
    con.commit()
    result = client.get(url).json()
    assert result["pregame"]["story"] == "Original preview"
    assert "Incorrect recap" not in result["story"] and "Booker" in result["story"]
    assert con.execute("SELECT story FROM game_story_deterministic").fetchone()[0] == "Original preview"
    assert con.execute("SELECT story,story_phase,deterministic FROM game_story").fetchone() == (
        result["story"], "recap", 1)
    con.execute("UPDATE game_story_deterministic SET generated_at='2031-01-01 00:00:00'")
    con.commit()
    assert "pregame" not in client.get(url).json()
