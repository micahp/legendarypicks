"""In-memory replay using actual audit keys and synthetic lines, rosters and stats."""
import sqlite3

import pytest
import repair_nfl_props as repair
import nfl_prop_identity as nfl
import settlement
from test_ingest_rotowire_props import create_schema


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


@pytest.fixture
def replay(tmp_path):
    path = tmp_path / "copy.db"
    create_schema(path)
    con = connect(path)
    con.executescript("""
        ALTER TABLE players ADD COLUMN espn_id TEXT;
        ALTER TABLE players ADD COLUMN nfl_gsis_id TEXT;
        ALTER TABLE prop_games ADD COLUMN final_home INTEGER;
        ALTER TABLE prop_games ADD COLUMN final_away INTEGER;
        CREATE TABLE player_source_ids(source,league,source_player_key,player_id);
        CREATE TABLE prop_results(prop_id INTEGER PRIMARY KEY,actual_value REAL,hit,settled_at);
        CREATE TABLE player_game_logs(league,game_id,player_id,team,stats);
        CREATE TABLE player_game_availability(league,game_id,player_id,team,played);
        CREATE TABLE nfl_snap_counts(season,week,player_id,team,off_snaps,def_snaps,st_snaps);
        CREATE TABLE game_summaries(league,espn_event_id,payload,state,completed,fetched_at,source);
        CREATE INDEX test_props ON props(game_id,player_id,market,line,side,source);
        DELETE FROM nfl_schedule;
    """)
    pairs, scope = repair.manifest()
    for old, pair in pairs.items():
        for side in ("stored", "right"):
            con.execute("""INSERT INTO players(id,name,team,league,espn_id,nfl_gsis_id)
                         VALUES(?,?,?,'nfl',?,?)""",
                        [pair[side+"_"+k] for k in ("id","name","team","espn_id","gsis_id")])
        if pair["rotowire_key"]:
            con.execute("INSERT INTO player_source_ids VALUES('rotowire','nfl',?,?)",
                        (pair["rotowire_key"], old))
    games, logs = set(), set()
    for pid, r in scope.items():
        gid, new = int(r["prop_game_id"]), int(r["right_player_id"])
        season, week, away, home = r["nfl_game_id"].split("_")
        if gid not in games:
            con.execute("INSERT INTO nfl_schedule VALUES(?,?,?,?,?,?,'13:00',?)",
                        (r["nfl_game_id"], int(season), int(week), r["date"], away, home, r["event"]))
            f = nfl.fixture(con, r["date"], home, away)
            con.execute("INSERT INTO prop_games VALUES(?,'nfl',?,?,?,?,?,24,10)",
                        (gid, r["date"], home, away, r["event"], f["start_time"]))
            games.add(gid)
        if (new, gid) not in logs:
            club = pairs[int(r["player_id"])]["right_team"]
            con.execute("""INSERT INTO player_game_logs VALUES('nfl',?,?,?,
                         '{"rec":4,"targets":6,"rec_yds":52,"def_sacks":0.5}')""",
                        (r["nfl_game_id"], new, club if club in (home, away) else away))
            logs.add((new, gid))
        con.execute("""INSERT INTO props(id,game_id,player_id,market,line,side,source,captured_at)
                     VALUES(?,?,?,?,?,'over',?,'2026-08-31T20:00Z')""",
                    (pid, gid, int(r["player_id"]), r["market"], pid/1000000, r["source"]))
    con.commit()
    yield con, pairs, scope
    con.close()


def test_full_manifest_rollback_apply_repeat(replay):
    con, pairs, scope = replay
    plan = repair.run(*replay)
    assert len(plan["changes"]) == 5772 and not plan["held"]
    assert len(plan["bindings"]) == 13
    assert plan["outcomes"][915839] == [0.5, 0]
    assert nfl.binding(con, "17736") == 16129
    assert not con.execute("SELECT 1 FROM prop_results").fetchone()
    repair.run(*replay, apply=plan["digest"])
    assert nfl.binding(con, "17736") == 16130
    assert con.execute("SELECT player_id FROM props WHERE id=915839").fetchone()[0] == 16130
    again = repair.run(*replay)
    assert not again["changes"] and set(again["held"].values()) == {"already_corrected"}


def test_drift_existing_grade_duplicates_and_unrelated_lines(replay):
    con, pairs, scope = replay
    args = (con, {16129:pairs[16129]}, {pid:scope[pid] for pid in (915839,915840)})
    plan = repair.run(*args)
    con.execute("INSERT INTO prop_results VALUES(915840,3,1,'original')")
    con.execute("""INSERT INTO props(game_id,player_id,market,line,side,source,captured_at)
        SELECT game_id,16130,market,line,side,source,captured_at FROM props WHERE id=915839""")
    con.commit()
    with pytest.raises(ValueError, match="differs"):
        repair.run(*args, apply=plan["digest"])
    assert nfl.binding(con, "17736") == 16129
    assert repair.run(*args)["held"] == {915839:"duplicate_line",915840:"owner_changed_or_graded"}
    con.execute("DELETE FROM props WHERE game_id=1097 AND player_id=16130")
    con.commit()
    repair.run(*args, apply=repair.run(*args)["digest"])
    assert tuple(con.execute("SELECT * FROM prop_results WHERE prop_id=915840").fetchone()) == (
        915840,3,1,"original")
    assert con.execute("SELECT count(*) FROM prop_results").fetchone()[0] == 2


@pytest.mark.parametrize("sql,reason", [
    ("UPDATE players SET nfl_gsis_id='x' WHERE id=16130","publisher_ids_changed"),
    ("UPDATE player_source_ids SET player_id=123 WHERE source_player_key='17736'","source_key_conflict"),
    ("UPDATE props SET captured_at='2026-10-10' WHERE id=915839","late_or_unknown_capture"),
    ("UPDATE player_game_logs SET team='MIN' WHERE player_id=16130","missing_or_conflicting_roster"),
    ("INSERT INTO player_game_availability VALUES('nfl','2026_01_NE_SEA',16129,'MIN',1)",
     "old_player_present"),
])
def test_holds(replay, sql, reason):
    con, pairs, scope = replay
    con.execute(sql)
    con.commit()
    assert repair.run(con, {16129:pairs[16129]}, {915839:scope[915839]})["held"][915839] == reason


def test_api_refresh_and_grade_after_identity_drift(tmp_path, monkeypatch):
    from routers import props
    path = tmp_path / "api.db"
    create_schema(path)
    con = connect(path)
    con.executescript("""
        ALTER TABLE players ADD COLUMN espn_id TEXT;
        ALTER TABLE prop_games ADD COLUMN final_home INTEGER;
        ALTER TABLE prop_games ADD COLUMN final_away INTEGER;
        CREATE TABLE prop_results(prop_id INTEGER PRIMARY KEY,actual_value REAL,hit,settled_at);
        CREATE TABLE game_summaries(league,espn_event_id,payload,state,completed,fetched_at,source);
        UPDATE nfl_schedule SET gameday='2099-09-13';
        INSERT INTO players(id,name,team,league,espn_id) VALUES(1,'Cody White','SF','nfl','123'),
            (2,'Cody Whitehair','LAR','nfl','234');
    """)
    monkeypatch.setattr(props, "_db", lambda: connect(path))
    batch = props.PropIngest(league="nfl",date="2099-09-13",home="LAR",away="SF",
        props=[dict(player_name="Cody White",team="SF",market="receptions",line=2.5,
                    side="over", source="bovada")])
    assert props.ingest_props(batch)["ingested"] == 1
    assert props.ingest_props(batch)["refreshed"] == 1
    assert con.execute("SELECT count(*) FROM nfl_prop_evidence").fetchone()[0] == 1
    from datetime import datetime
    con.execute("""CREATE TABLE prop_odds_snapshots(prop_id,side,odds,odds_opp,captured_at,de_vig_status)""")
    con.commit()
    stamp = datetime.fromisoformat("2099-09-13T17:00:00+00:00").timestamp()
    odds = props.CaptureOddsIn(league="nfl", props=[dict(batch.props[0], odds=-110,
                              home_team="LAR", away_team="SF", start_time=stamp)])
    assert props.capture_odds(odds)["snapshots"] == 1
    con.execute("UPDATE prop_games SET final_home=10,final_away=20")
    con.execute("UPDATE props SET player_id=2")
    assert settlement.settle_game(con, 1)["identity_holds"] == {1:"capture_identity_changed"}
    assert not con.execute("SELECT * FROM prop_results").fetchall()
    con.close()


def test_conflicting_active_namesake_and_refresh(tmp_path, monkeypatch):
    import ingest_rotowire_props as rw
    from test_ingest_rotowire_props import payload
    path = tmp_path / "namesake.db"
    create_schema(path)
    monkeypatch.setattr(rw, "DB", str(path))
    con = connect(path)
    con.executescript("""
        UPDATE nfl_schedule SET home_team='SEA',away_team='MIN' WHERE home_team='LAR';
        INSERT INTO players(id,name,team,league) VALUES
            (16129,'Byron Murphy','MIN','nfl'),(16130,'Byron Murphy II','SEA','nfl');
    """)
    rows, _ = rw.parse(payload(player_name="Byron Murphy", team="SEA", home="SEA", away="MIN",
                       link="https://www.rotowire.com/football/player/byron-murphy-17736"), "nfl")
    now = "2026-09-12T00:00Z"
    assert rw.ingest(rows, "nfl", captured_at=now)["new"] == 4
    assert rw.ingest(rows, "nfl", captured_at=now)["refreshed"] == 4
    assert rw.ingest([dict(r,team="MIN") for r in rows], "nfl", captured_at=now)["unresolved_player_rows"] == 4
    assert nfl.binding(con, "17736") == 16130
    assert con.execute("SELECT count(*) FROM nfl_prop_evidence WHERE player_id=16130").fetchone()[0] == 4
    assert con.execute("SELECT reason FROM unresolved_players").fetchone()[0] == "source_identity_conflict"
    con.execute("UPDATE nfl_prop_evidence SET player_id=16129")
    con.commit()
    with pytest.raises(ValueError, match="prior identity"):
        rw.ingest(rows, "nfl", captured_at="2026-09-12T01:00Z")
    assert con.execute("SELECT DISTINCT captured_at FROM props").fetchone()[0] == now
    con.close()


def test_stored_player_on_another_club_that_week_does_not_block_the_move(replay):
    # Snap counts are weekly. Byron Murphy (MIN cornerback) playing for Minnesota in
    # another game of the same week shows the Seattle prop is not his, so the move stands.
    con, pairs, scope = replay
    con.execute("INSERT INTO nfl_snap_counts VALUES(2026,1,16129,'MIN',60,0,0)")
    con.commit()
    plan = repair.run(con, {16129:pairs[16129]}, {915839:scope[915839]})
    assert plan["held"] == {} and 915839 in plan["changes"]
    # Snaps for a club in this game still hold the prop for review.
    con.execute("UPDATE nfl_snap_counts SET team='SEA' WHERE player_id=16129")
    con.commit()
    assert repair.run(con, {16129:pairs[16129]}, {915839:scope[915839]})["held"][915839] == "old_player_present"
