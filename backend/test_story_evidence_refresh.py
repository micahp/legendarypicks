"""A cached preview must follow the facts it was written from.

December 2026 review: the 76ers-Lakers preview (written Dec 24 00:10 CST) still said
Lakers 22-6, 76ers 19-10 and Doncic 36.5 a night after the records had moved to 23-7 and
19-11. Game detail and News served the identical text because the cache returned any
preview that already had form and stakes, before anything compared it with current data.

These pin the replacement: the facts are fingerprinted, rebuilt on a recheck interval,
and a change rewrites every claim together; a change that cannot be rewritten is
withheld; the timestamp never moves alone; the pregame version survives kickoff.
"""
import datetime as dt
import sqlite3

import pytest

# Six hours out: inside the 48-hour preview window whatever day the suite runs.
KICKOFF = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=6)).strftime("%Y-%m-%dT%H:%MZ")


def _open(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


@pytest.fixture
def env(tmp_path, monkeypatch):
    import _core
    import core_stories
    import espn_client as espn
    import matchup_context

    path = str(tmp_path / "stories.db")
    con = _open(path)
    con.execute("CREATE TABLE player_game_logs(player_id INT, league TEXT, season INT, team TEXT, "
                "game_date TEXT, game_no INT, stats TEXT)")
    con.execute("CREATE TABLE players(id INT, name TEXT)")
    con.execute("CREATE TABLE props(id INT, game_id INT, player_id INT, market TEXT, side TEXT, line REAL)")
    con.execute("CREATE TABLE prop_games(id INT, league TEXT, espn_event_id TEXT)")
    con.commit()
    con.close()

    state = {"standings": [
        {"abbrev": "LAL", "name": "Los Angeles Lakers", "wins": 22, "losses": 6, "win_pct": 0.786,
         "differential": 4.96, "streak": "W2", "last10": "8-2"},
        {"abbrev": "PHI", "name": "Philadelphia 76ers", "wins": 19, "losses": 10, "win_pct": 0.655,
         "differential": -1.59, "streak": "L2", "last10": "6-4"},
    ], "context": ["Doncic: 36.5 points per game, last five 39, 42, 42, 45"],
        "story": "FIRST", "calls": []}

    def chat(system, grounding):
        state["calls"].append(grounding)
        return state["story"]

    monkeypatch.setattr(_core, "_db", lambda: _open(path))
    monkeypatch.setattr(_core, "_deepseek_chat", chat)
    monkeypatch.setattr(espn, "game_result", lambda lg, gid: {})
    monkeypatch.setattr(espn, "summary", lambda lg, gid: {"header": {"season": {"year": 2027, "type": 2}}})
    monkeypatch.setattr(espn, "team_strength_standings",
                        lambda lg, season=None: {"season": 2027, "teams": state["standings"]})
    monkeypatch.setattr(matchup_context, "context_lines", lambda *a, **k: list(state["context"]))
    # NHL has no stakes model, so the only facts are the ones this fixture controls.
    league = "nhl"

    def run(**kw):
        args = dict(home="LAL", away="PHI", state="pre", start_time=KICKOFF)
        args.update(kw)
        return core_stories.generate_game_story(league, "g1", **args)

    def row():
        c = _open(path)
        try:
            return c.execute("SELECT * FROM game_story WHERE league=? AND game_id='g1'", (league,)).fetchone()
        finally:
            c.close()

    def expire_check():
        c = _open(path)
        c.execute("UPDATE game_story SET evidence_checked_at='2000-01-01 00:00:00'")
        c.commit()
        c.close()

    def raw(sql, *params):
        c = _open(path)
        c.execute(sql, params)
        c.commit()
        c.close()

    return dict(state=state, run=run, row=row, expire=expire_check, raw=raw, path=path,
                league=league, core=core_stories)


def test_same_facts_do_not_rewrite_or_restamp(env):
    first = env["run"]()
    assert first["story"] == "FIRST" and len(env["state"]["calls"]) == 1
    written = env["row"]()["generated_at"]
    env["expire"]()
    again = env["run"]()
    assert again["story"] == "FIRST" and again["cached"] is True
    assert len(env["state"]["calls"]) == 1, "unchanged facts must not call the writer"
    row = env["row"]()
    assert row["generated_at"] == written, "the timestamp never updates alone"
    assert row["evidence_checked_at"] != "2000-01-01 00:00:00", "the check itself is recorded"


def test_a_new_final_rewrites_every_claim_together(env):
    env["run"]()
    env["state"]["standings"][0].update(wins=23, losses=7)
    env["state"]["standings"][1].update(wins=19, losses=11)
    env["state"]["story"] = "REWRITTEN"
    env["expire"]()
    out = env["run"]()
    assert out["story"] == "REWRITTEN" and out["cached"] is False
    grounding = env["state"]["calls"][-1]
    assert "23-7" in grounding and "19-11" in grounding


def test_a_corrected_stat_rewrites(env):
    env["run"]()
    env["state"]["context"] = ["Doncic: 36.0 points per game, last five 24, 39, 42, 42, 45"]
    env["state"]["story"] = "CORRECTED"
    env["expire"]()
    assert env["run"]()["story"] == "CORRECTED"


def test_a_late_scratch_in_the_matchup_facts_rewrites(env):
    env["run"]()
    env["state"]["context"] = env["state"]["context"] + ["Injury report: Doncic OUT (ankle)"]
    env["state"]["story"] = "SCRATCH"
    env["expire"]()
    assert env["run"]()["story"] == "SCRATCH"


def test_changed_facts_that_cannot_be_rewritten_are_withheld(env):
    env["run"]()
    written = env["row"]()["generated_at"]
    env["state"]["standings"][0].update(wins=23, losses=7)
    env["state"]["story"] = None  # the writer is down
    env["expire"]()
    out = env["run"]()
    assert out["story"] is None and out["status"] == "withheld_stale"
    assert env["row"]()["generated_at"] == written
    calls = len(env["state"]["calls"])
    # Within the recheck window the stale text stays withheld, with no retry per view.
    assert env["run"]()["story"] is None
    assert len(env["state"]["calls"]) == calls
    # The writer comes back: the next check rewrites.
    env["state"]["story"] = "BACK"
    env["expire"]()
    assert env["run"]()["story"] == "BACK"


def test_a_legacy_row_without_a_fingerprint_is_rechecked(env):
    """The Lakers row: written with form and stakes before fingerprints existed."""
    env["run"]()
    env["raw"]("UPDATE game_story SET evidence_hash=NULL, evidence_checked_at=NULL, has_stakes=1, "
               "story='The No. 2 Lakers (22-6) host a No. 8 76ers side (19-10)'")
    env["state"]["standings"][0].update(wins=23, losses=7)
    env["state"]["story"] = "CURRENT"
    assert env["run"]()["story"] == "CURRENT"


def test_the_pregame_version_survives_kickoff_and_the_recap(env):
    env["run"]()
    live = env["run"](state="in")
    assert live["story"] == "FIRST" and live["frozen"] is True
    assert len(env["state"]["calls"]) == 1, "a live game never rewrites its preview"
    env["state"]["story"] = "RECAP"
    recap = env["run"](state="post")
    assert recap["story"] == "RECAP" and recap["phase"] == "recap"
    pre = env["core"].pregame_story(env["league"], "g1")
    assert pre["story"] == "FIRST"


def test_run_differential_outside_baseball_is_never_published(env):
    env["state"]["story"] = "Washington's plus-9.0 run differential outclasses Columbus."
    out = env["run"]()
    assert out["story"] is None


@pytest.mark.parametrize("board, summary", [("post", "post"), ("in", "post"), ("post", "in")])
def test_an_nfl_recap_never_credits_an_earlier_clinch(env, monkeypatch, board, summary):
    """401873154 had credited Jacksonville with a title won a week earlier."""
    import json
    import espn_client as espn
    core = env["core"]
    asked = []

    def recap_stakes(game_id, scores=None):
        asked.append(scores)
        return ["Jacksonville Jaguars have clinched the AFC South and a playoff spot. This was already "
                "true before this game ended, so this result did not cause it."]
    monkeypatch.setattr(core, "_nfl_recap_stakes", recap_stakes)
    monkeypatch.setattr(espn, "game_result", lambda lg, gid: {
        "state": summary, "scores": {"JAX": 30.0, "DAL": 24.0}, "winner": "JAX", "home": "DAL"})
    env["raw"]("CREATE TABLE nfl_schedule(espn)")
    env["raw"]("CREATE TABLE scoreboard_snapshots(league,game_id,state,payload,fetched_at,start_time,source)")
    payload = dict(game_id="g1", state=board, completed=board == "post", status="Final",
                   away=dict(abbrev="JAX", name="Jacksonville Jaguars", score=30),
                   home=dict(abbrev="DAL", name="Dallas Cowboys", score=24))
    env["raw"]("INSERT INTO scoreboard_snapshots VALUES('nfl','g1',?,?,"
               "'2025-12-20T04:30Z','2025-12-20T01:20Z','espn')", board, json.dumps(payload))
    # Remote state must never replace a verified local box.
    env["raw"]("CREATE TABLE game_summaries(league,espn_event_id,payload,state,completed,fetched_at)")
    sides, blocks = [], []
    for side, name, yards in [("away", "Trevor Lawrence", "141"), ("home", "Dak Prescott", "287")]:
        team = dict(id=side, abbreviation=payload[side]["abbrev"])
        sides.append(dict(team=team, homeAway=side, score=payload[side]["score"]))
        player = dict(athlete=dict(id=name, displayName=name), stats=[yards])
        blocks.append(dict(team=team, statistics=[dict(name="passing", keys=["passingYards"], athletes=[player])]))
    status = dict(type=dict(state="post", completed=True, name="STATUS_FINAL"))
    box = dict(header=dict(competitions=[dict(id="g1", status=status, competitors=sides)]),
               boxscore=dict(players=blocks))
    env["raw"]("INSERT INTO game_summaries VALUES('nfl','g1',?,'post',1,'2025-12-20T04:30Z')", json.dumps(box))
    out = core.generate_game_story("nfl", "g1", home="DAL", away="JAX", state=board,
                                   start_time="2025-12-20T01:20Z")
    assert env["state"]["calls"] == []
    if board == "post":
        assert asked == [{"JAX": 30, "DAL": 24}]
        assert "30-24" in out["story"] and "had already clinched the AFC South" in out["story"]
        assert "This was already true" not in out["story"] and "clinching" not in out["story"]
    else:
        assert not asked and out["story"] is None  # wait for a confirmed local final


class TestDifferentialUnits:
    def test_nfl_and_nba_are_per_game_point_differential(self):
        from core_stories import _differential_fact
        assert _differential_fact("nfl", 7.64) == "point differential +7.6 per game this season"
        assert _differential_fact("nba", -1.59) == "point differential -1.6 per game this season"

    def test_nhl_is_a_season_total_goal_differential(self):
        from core_stories import _differential_fact
        assert _differential_fact("nhl", 66, 36) == "goal differential +66 this season (season total over 36 games)"
        assert _differential_fact("nhl", -16.0) == "goal differential -16 this season (season total)"

    def test_an_untraced_field_is_omitted(self):
        from core_stories import _differential_fact
        assert _differential_fact("ncaaf", 12) is None
        assert _differential_fact("nba", None) is None

    def test_the_grounding_never_says_run_differential_for_hockey(self, env):
        env["run"]()
        grounding = env["state"]["calls"][-1]
        assert "run differential" not in grounding
        assert "goal differential" in grounding
