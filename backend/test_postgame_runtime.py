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
        assert result["phase"] == "recap"
        assert result["headline"] == want["headline"], url
        if b["game"]["league"] == "nfl":
            assert result["generator"] == "postgame-nfl-v1"
            for team in b["teams"]:
                players = [p for p in b["players"] if p["team_id"] == team["id"]]
                for stat in ("passing_yards", "rushing_yards"):
                    pool = [p for p in players if stat in p["stats"]]
                    if pool:
                        high = max(p["stats"][stat] for p in pool)
                        assert any(p["name"] in result["story"] for p in pool if p["stats"][stat] == high)
                        assert f"{high} yard" in result["story"]
            continue
        assert result["generator"] == "postgame-v0.3"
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
    assert first["story"] is None
    con.execute("UPDATE game_summaries SET completed=1")
    con.commit()
    rich = client.get(url).json()
    assert "Verified consequence." in rich["story"]
    assert "Unknown" not in rich["story"] and "Old title" not in rich["story"]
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


def sunday_games():
    # Transcribed from the nine LP game pages, not raw publisher responses.
    # Synthetic IDs and capture times only exercise local joins and cutoff checks.
    path = Path(__file__).parent / "testdata/nfl_recap_2026_12_27.psv"
    lines = iter(path.read_text().splitlines())
    for away, home in zip(lines, lines, strict=True):
        yield [away.split("|"), home.split("|")]


def sunday_seed(con, pair):
    gid = "401873" + pair[0][0]
    score = dict(game_id=gid, state="post", completed=True, status="Final", season_type=2,
                 status_detail="Final/OT" if gid.endswith("149") else "Final")
    sides, blocks, totals = [], [], []
    for side, data in zip(("away", "home"), pair):
        _, club, points, record, total, qb, split, yards, td, picks, rb, carries, rush, rtd, *rec = data
        code, name = club.split(" ", 1)
        team = dict(id=code, abbreviation=code)
        score[side] = dict(name=name, abbrev=code, score=int(points), record=record)
        sides.append(dict(homeAway=side, team=team, score=points))
        totals.append(dict(team=team, statistics=[dict(name="rushingYards", displayValue=total)]))
        groups = [
            ("passing", qb, ["C/ATT", "YDS", "TD", "INT"], [split, yards, td, picks]),
            ("rushing", rb, ["CAR", "YDS", "TD"], [carries, rush, rtd]),
        ]
        if rec:
            groups.append(("receiving", rec[0], ["YDS"], rec[1:]))
        stats = [dict(name=group, labels=labels, athletes=[
            dict(athlete=dict(id=player, displayName=player), stats=values)])
            for group, player, labels, values in groups]
        blocks.append(dict(team=team, statistics=stats))
    status = dict(type=dict(state="post", completed=True, name="STATUS_FINAL"))
    box = dict(header=dict(competitions=[dict(id=gid, status=status, competitors=sides)]),
               boxscore=dict(players=blocks, teams=totals))
    at = "2026-12-28T06:00:00Z"
    con.execute("INSERT INTO scoreboard_snapshots VALUES(?,?,?,?,?,?,?)",
                ("nfl", gid, "post", json.dumps(score), at, "2026-12-27T18:00:00Z", "espn"))
    con.execute("INSERT INTO game_summaries VALUES(?,?,?,?,?,?,?)",
                ("nfl", gid, json.dumps(box), "post", 1, at, "espn_summary"))
    con.commit()
    return f"/api/game/nfl/{gid}/story"


def test_sunday_both_offenses(app):
    con, client = app
    games = list(sunday_games())
    assert len(games) == 9
    for pair in games:
        url = sunday_seed(con, pair)
        result = client.get(url).json()
        story = result["story"]
        for side in pair:
            assert side[5] in story and side[10] in story
            assert side[6].replace("/", " of ") + " passes for " + side[7] + " yards" in story
            assert f"{side[12]} yards" in story and f"on {side[11]} carries" in story
            if side[3]:
                assert f"({side[3]})" in story
        if "154/" in url:
            assert "177 yards to 78" in story and "three touchdowns but threw two interceptions" in story
            assert "clinched" not in story
        if "149/" in url:
            assert "in overtime" in story
        if "151/" in url:
            assert "shut out" in story and "Garrett Wilson" in story
        assert client.get(url).json()["cached"]


def test_sunday_corrected_and_conflicting_box(app, monkeypatch):
    con, client = app
    url = sunday_seed(con, next(sunday_games()))
    con.execute("CREATE TABLE nfl_schedule(espn)")
    import stakes
    monkeypatch.setattr(core_stories, "_nfl_recap_stakes", lambda *a: [
        "Jacksonville Jaguars have clinched the AFC South and a playoff spot. " + stakes._NFL_ALREADY])
    assert "had already clinched" in client.get(url).json()["story"]
    box = json.loads(con.execute("SELECT payload FROM game_summaries").fetchone()[0])
    group = box["boxscore"]["players"][0]["statistics"][0]
    group["athletes"][0]["stats"][1] = "142"
    group["athletes"].insert(0, dict(athlete=dict(id="trick", displayName="Trick play"),
                                     stats=["1/1", "60", "1", "0"]))
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(box),))
    con.commit()
    result = client.get(url).json()
    assert not result["cached"] and "142 yards" in result["story"] and "Trick play" not in result["story"]
    box["header"]["competitions"][0]["competitors"][0]["score"] = "31"
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(box),))
    con.commit()
    assert client.get(url).json()["story"] is None
    from datetime import datetime, timezone
    from game_story_feed import game_story_feed
    con.row_factory = sqlite3.Row
    con.execute("ALTER TABLE scoreboard_snapshots ADD COLUMN game_date TEXT DEFAULT '2026-12-27'")
    con.execute("UPDATE game_story SET generated_at='2026-12-28T06:00:00Z'")
    con.commit()
    now = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
    assert game_story_feed(con, now=now) == []
    box["header"]["competitions"][0]["competitors"][0]["score"] = "30"
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(box),))
    con.commit()
    restored = client.get(url).json()
    assert restored["story"] == result["story"] and not restored["cached"]
    con.execute("UPDATE game_story SET generated_at='2026-12-28T06:00:00Z'")
    assert game_story_feed(con, now=now)[0]["body"] == restored["story"]


def test_rushing_qb_and_two_backs(app):
    con, client = app
    url = sunday_seed(con, next(sunday_games()))
    raw = json.loads(con.execute("SELECT payload FROM game_summaries").fetchone()[0])
    group = raw["boxscore"]["players"][0]["statistics"][1]
    group["athletes"].extend([
        dict(athlete=dict(id="Trevor Lawrence", displayName="Trevor Lawrence"), stats=["6", "81", "0"]),
        dict(athlete=dict(id="other", displayName="Other runner"), stats=["15", "17", "0"])])
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(raw),))
    con.commit()
    story = client.get(url).json()["story"]
    assert story.count("Trevor Lawrence") == 1 and "81 yards" in story
    assert "J.K. Dobbins ran for 79 yards" in story and "Other runner" not in story


def test_incomplete_regular_season_box_and_label_variants(app):
    con, client = app
    url = sunday_seed(con, next(sunday_games()))
    raw = json.loads(con.execute("SELECT payload FROM game_summaries").fetchone()[0])
    groups = raw["boxscore"]["players"][1]["statistics"]
    passing = groups.pop(0)
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(raw),))
    con.commit()
    assert client.get(url).json()["story"] is None
    passing.pop("labels")
    passing["keys"] = ["completions/passingAttempts", "passingYards", "passingTouchdowns", "interceptions"]
    groups.append(passing)
    con.execute("UPDATE game_summaries SET payload=?", (json.dumps(raw),))
    con.commit()
    assert "Dak Prescott completed 26 of 41 passes for 287 yards" in client.get(url).json()["story"]


# Frozen public LP schedule and box-score fields. The optional host check reads
# the actual stored summaries via mode=ro and writes only to the test database.
DIVISIONS = {
    "NFC South": "CAR NO TB ATL", "NFC West": "SEA SF LAR ARI",
    "NFC North": "CHI DET GB MIN", "NFC East": "NYG WSH DAL PHI",
    "AFC North": "CLE PIT BAL CIN", "AFC West": "KC DEN LV LAC",
    "AFC East": "NYJ NE BUF MIA", "AFC South": "JAX IND TEN HOU",
}


def seed_schedule(con):
    import csv
    path = Path(__file__).parent / "testdata/nfl_schedule_as_of_2026_12_27.csv"
    with path.open() as fh:
        games = list(csv.DictReader(fh))
    assert len({g["espn"] for g in games}) == len(games) == 272
    con.executescript("""
        CREATE TABLE nfl_schedule(espn,gameday,gametime,away_team,home_team,away_score INTEGER,
                                  home_score INTEGER,season,game_type);
        CREATE TABLE nfl_teams(team,conference,division,team_name,season);
    """)
    names = {row[1].split(" ", 1)[0]: row[1].split(" ", 1)[1] for pair in sunday_games() for row in pair}
    con.executemany("INSERT INTO nfl_teams VALUES(?,?,?,?,2026)",
                    [(team, div[:3], div, names.get(team, team))
                     for div, clubs in DIVISIONS.items() for team in clubs.split()])
    con.executemany("INSERT INTO nfl_schedule VALUES(:espn,:gameday,:gametime,:away_team,:home_team,"
                    "NULLIF(:away_score,''),NULLIF(:home_score,''),2026,'REG')", games)
    con.commit()


def copy_host_inputs(con, path):
    from contextlib import closing
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as src:
        src.execute("PRAGMA query_only=ON")
        src.execute("BEGIN")
        for table, columns, where in [
            ("nfl_schedule", "espn,gameday,gametime,away_team,home_team,away_score,home_score,season,game_type",
             "season=2026 AND game_type='REG'"),
            ("nfl_teams", "team,conference,division,team_name,season", "season=2026"),
        ]:
            con.execute(f"CREATE TABLE {table} ({columns})")
            rows = src.execute(f"SELECT {columns} FROM {table} WHERE {where}").fetchall()
            assert len(rows) == (272 if table == "nfl_schedule" else 32)
            con.executemany(f"INSERT INTO {table} VALUES({','.join('?' for _ in rows[0])})", rows)
        for pair in sunday_games():
            gid = "401873" + pair[0][0]
            for table, key, columns in [
                ("scoreboard_snapshots", "game_id", "league,game_id,state,payload,fetched_at,start_time,source"),
                ("game_summaries", "espn_event_id", "league,espn_event_id,payload,state,completed,fetched_at,source"),
            ]:
                row = src.execute(f"SELECT {columns} FROM {table} WHERE league='nfl' AND {key}=? "
                                  "ORDER BY fetched_at DESC LIMIT 1", (gid,)).fetchone()
                assert row, (table, gid)
                con.execute(f"INSERT INTO {table} ({columns}) VALUES({','.join('?' for _ in row)})", row)
    con.commit()


def test_nine_playoff_recaps(app):
    import os
    con, client = app
    host = os.environ.get("LP_RECAP_VERIFY_DB")
    if host:
        copy_host_inputs(con, host)
    else:
        seed_schedule(con)
    champions = {"JAX": "AFC South", "CAR": "NFC South", "SF": "NFC West"}
    eliminated = {"DAL", "ATL", "TB", "ARI", "NO", "BAL", "MIA", "LAC", "TEN"}
    division_only = {"NE": "AFC East", "NYJ": "AFC East", "LV": "AFC West"}
    for pair in sunday_games():
        gid = "401873" + pair[0][0]
        url = f"/api/game/nfl/{gid}/story" if host else sunday_seed(con, pair)
        result = client.get(url).json()
        story = result["story"]
        assert story and result["generator"] == "postgame-nfl-v1", (gid, result)
        scores = sorted((int(row[2]) for row in pair), reverse=True)
        assert f"{scores[0]}-{scores[1]}" in story
        expected = 0
        for row in pair:
            team, name = row[1].split(" ", 1)
            assert row[5] in story and row[10] in story and f"({row[3]})" in story, (gid, story)
            assert f"{row[6].replace('/', ' of ')} passes for {row[7]} yards" in story
            assert f"{row[10]} ran for {row[12]} yards" in story and f"on {row[11]} carries" in story
            if team in champions:
                assert f"{name} had already clinched the {champions[team]}" in story
            elif team in eliminated:
                assert f"{name} had already been eliminated from playoff contention" in story
            elif team in division_only:
                assert f"{name} were already out of the race for the {division_only[team]}" in story
            else:
                continue
            expected += 1
        assert expected and story.count("already") == expected, (gid, story)
        assert "This result" not in story and "It is not known" not in story
        assert client.get(url).json()["cached"]
        if host:
            print("Stored inputs", gid, story)


def test_forced_tie_ignores_later_scores_and_never_uses_a_coin(app, monkeypatch):
    import nfl_seeding
    import stakes
    con, _ = app
    seed_schedule(con)
    monkeypatch.setattr(nfl_seeding, "_coin", lambda *args: pytest.fail("coin toss in a recap"))
    before = core_stories._nfl_recap_stakes("401873144", {"CAR": 16, "PIT": 6})
    assert any("Panthers have clinched" in line and stakes._NFL_ALREADY in line for line in before)
    con.execute("UPDATE nfl_schedule SET home_score=50,away_score=1 WHERE gameday>'2026-12-27'")
    con.commit()
    assert core_stories._nfl_recap_stakes("401873144") == before
    assert core_stories._nfl_recap_stakes("401873144", {"CAR": 6, "PIT": 16}) == []
    # A third contender can force a multi-club tie. The two-team proof cannot settle it.
    games, teams = stakes._nfl_season(2026)
    for g in games:
        if g["gameday"] >= "2026-12-27":
            g.update(home_score=None, away_score=None)
    lo, hi = stakes._nfl_bounds(games, teams)
    assert stakes._forced_division("CAR", games, teams, lo, hi, 2026) == "CAR"
    assert stakes._forced_division("CAR", games, teams, lo, dict(hi, NO=8), 2026) is None
    monkeypatch.setattr(nfl_seeding, "DIVISION_STEPS", nfl_seeding.DIVISION_STEPS[:2])
    assert stakes._forced_division("CAR", games, teams, lo, hi, 2026) is None
