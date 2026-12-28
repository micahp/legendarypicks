"""Rules of the prop history audit, one test per rule in docs/STRATEGY-monetization.md."""
import datetime as dt
import sqlite3

import audit_prop_history as audit

START = "2026-12-23T00:30:00Z"
NOW = dt.datetime(2026, 12, 25, 16, 0, tzinfo=dt.timezone.utc)


def row(line, side, minutes, *, source="bovada", odds=None, status="graded", actual=26.0,
        game_id=1, player_id=7, market="points", start=START, game_date="2026-12-22",
        player_name="Player Seven"):
    """A prop row last seen `minutes` relative to the start (negative = before)."""
    seen = audit.parse_ts(start or START) + dt.timedelta(minutes=minutes)
    hit = None
    if status == "graded":
        hit = actual > line if side == "over" else actual < line
    return {
        "prop_id": hash((line, side, minutes, source, game_id, player_id, market)),
        "league": "nba", "game_id": game_id, "game_date": game_date, "start_time": start,
        "home": "Home", "away": "Away", "player_id": player_id, "player_name": player_name,
        "player_team": "HOM", "market": market, "line": line, "side": side, "source": source,
        "captured_at": seen.isoformat(), "odds": odds,
        "actual_value": actual if status in ("graded", "push") else None,
        "hit": hit, "settled_at": None if status == "pending" else "2026-12-23T05:00:00Z",
        "result_status": status, "first_seen": None,
    }


def pair(line, minutes, over_odds, under_odds, **kw):
    return [row(line, "over", minutes, odds=over_odds, **kw),
            row(line, "under", minutes, odds=under_odds, **kw)]


def only(units):
    assert len(units) == 1, units
    return units[0]


def test_a_board_scraped_again_after_the_start_does_not_count():
    # The in-game line (seen 65 minutes after tip) is settled in the database. The
    # rescrape also moved every still-posted pregame line past the cutoff, so the one
    # line left "before" tip is a remnant, not the main line, and nothing counts.
    rows = pair(36.5, -200, -110, -110) + pair(22.5, 65, -110, -110)
    unit = only(audit.audit_units(rows, NOW))
    assert unit["verdict"] == "overwritten_after_start"
    assert "line" not in unit
    assert unit["rows_after_cutoff"] == 2
    assert unit["rows_after_cutoff_settled"] == 2
    assert unit["lines_only_after_cutoff"] == 1
    assert unit["rows_after_cutoff_over_30m"] == 2


def test_a_unit_seen_only_after_the_start_is_not_usable():
    unit = only(audit.audit_units(pair(24.5, 6, -110, -110), NOW))
    assert unit["verdict"] == "after_cutoff_only"


def test_the_main_line_is_the_one_closest_to_even_in_the_last_pregame_capture():
    rows = (pair(28.5, -60, -110, -110)        # pulled before tip: not on offer at the cutoff
            + pair(26.5, -10, -240, 180)
            + pair(27.5, -10, -115, -105)
            + pair(29.5, -10, 140, -170))
    unit = only(audit.audit_units(rows, NOW))
    assert unit["line"] == 27.5
    assert unit["line_reason"] == "closest_to_even"
    assert unit["lines_pregame"] == 4 and unit["lines_in_last_capture"] == 3
    assert unit["age_minutes"] == 10.0


def test_several_lines_without_odds_are_ambiguous_not_guessed():
    rows = [row(20.5, "over", -10), row(21.5, "over", -10)]
    assert only(audit.audit_units(rows, NOW))["verdict"] == "ambiguous_line"


def test_an_exact_tie_for_the_main_line_is_ambiguous():
    rows = pair(20.5, -10, -110, -110) + pair(21.5, -10, -110, -110)
    unit = only(audit.audit_units(rows, NOW))
    assert unit["verdict"] == "ambiguous_line"
    assert unit["line_reason"] == "tie_for_main_line"


def test_pushes_voids_and_unsettled_games_are_kept_apart():
    push = only(audit.audit_units(pair(26.0, -5, -110, -110, status="push"), NOW))
    assert push["verdict"] == "usable_push" and push["outcome"] == "push"
    void = only(audit.audit_units(pair(26.5, -5, -110, -110, status="void"), NOW))
    assert void["verdict"] == "void"
    pending = only(audit.audit_units(pair(26.5, -5, -110, -110, status="pending"), NOW))
    assert pending["verdict"] == "unsettled"


def test_a_game_without_a_start_time_has_no_cutoff():
    unit = only(audit.audit_units([row(20.5, "over", -5, start=None)], NOW))
    assert unit["verdict"] == "no_start_time"


def test_providers_are_judged_separately():
    rows = (pair(24.5, -5, -110, -110, source="rotowire:draftkings-sb")
            + pair(24.5, 6, -110, -110))
    verdicts = {u["source"]: u["verdict"] for u in audit.audit_units(rows, NOW)}
    assert verdicts == {"rotowire:draftkings-sb": "usable", "bovada": "after_cutoff_only"}


def test_duplicate_rows_are_counted():
    rows = pair(24.5, -5, -110, -110) + [row(24.5, "over", -40, odds=-110)]
    assert only(audit.audit_units(rows, NOW))["duplicate_rows"] == 1


def _week(provider="rotowire:draftkings-sb"):
    """Three past games and today's board for one player and market."""
    games = [("2026-12-17T00:30:00Z", 22.5, 25.0, "graded"),
             ("2026-12-19T00:30:00Z", 24.5, 23.0, "graded"),
             ("2026-12-21T00:30:00Z", 23.5, None, "graded")]   # quote only after tip
    rows = []
    for gid, (start, line, actual, status) in enumerate(games, start=1):
        minutes = 20 if actual is None else -15
        rows += pair(line, minutes, -110, -110, source=provider, game_id=gid, start=start,
                     actual=actual or 30.0, status=status, game_date=start[:10])
    rows += pair(24.0, -60, -110, -110, source=provider, game_id=9,
                 start="2026-12-26T01:00:00Z", status="pending", game_date="2026-12-25")
    return rows


def test_both_views_use_the_same_games_and_never_fill_a_missing_quote():
    comps = audit.two_views(audit.audit_units(_week(), NOW), min_games=1,
                            provider="rotowire:draftkings-sb")
    comp = only(comps)
    assert comp["today_line"] == 24.0
    assert comp["eligible_past"] == 3 and comp["usable_past"] == 2 and comp["missing_past"] == 1
    assert comp["missing_reasons"] == {"after_cutoff_only": 1}
    # 25 over 22.5, 23 under 24.5 against the recorded lines...
    assert comp["vs_recorded_line"] == {"over": 1, "under": 1, "push": 0}
    # ...and 25 over, 23 under 24.0 today: same two games, nothing from the missing one.
    assert comp["vs_today_line"] == {"over": 1, "under": 1, "push": 0}
    assert [g["date"] for g in comp["games"]] == ["2026-12-17", "2026-12-19"]


def test_the_two_views_can_disagree_on_the_same_game():
    rows = pair(20.5, -15, -110, -110, game_id=1, actual=22.0,
                source="rotowire:draftkings-sb")
    rows += pair(24.5, -60, -110, -110, game_id=9, start="2026-12-26T01:00:00Z",
                 status="pending", source="rotowire:draftkings-sb")
    comp = only(audit.two_views(audit.audit_units(rows, NOW), 1, "rotowire:draftkings-sb"))
    assert comp["games"][0]["vs_recorded"] == "over"
    assert comp["games"][0]["vs_today"] == "under"
    assert comp["games_where_views_differ"] == 1


def test_another_providers_history_is_not_borrowed():
    rows = _week(provider="rotowire:fanduel-sb")
    rows += pair(24.0, -60, -110, -110, source="rotowire:draftkings-sb", game_id=9,
                 start="2026-12-26T01:00:00Z", status="pending")
    assert audit.two_views(audit.audit_units(rows, NOW), 1, "rotowire:draftkings-sb") == []


def test_one_game_graded_to_two_values_is_reported():
    rows = (pair(24.5, -5, -110, -110, source="rotowire:draftkings-sb", actual=26.0)
            + pair(24.5, -5, -110, -110, source="rotowire:fanduel-sb", actual=25.0))
    conflicts = audit.conflicting_actuals(rows)
    assert len(conflicts) == 1
    assert set(conflicts[0]["values"]) == {"26.0", "25.0"}


def test_coverage_counts_usable_over_eligible_and_skips_unstarted_games():
    table = audit.coverage(audit.audit_units(_week(), NOW))
    assert len(table) == 1
    cell = table[0]
    assert (cell["eligible"], cell["usable"], cell["after_cutoff_only"]) == (3, 2, 1)


def test_the_database_loader_reads_the_same_rows_read_only(tmp_path):
    path = str(tmp_path / "picks.db")
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE players(id INTEGER PRIMARY KEY, name TEXT, team TEXT, league TEXT);
        CREATE TABLE prop_games(id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT,
          away TEXT, espn_event_id TEXT, start_time TEXT, final_home INT, final_away INT);
        CREATE TABLE props(id INTEGER PRIMARY KEY, game_id INT, player_id INT, market TEXT,
          line REAL, side TEXT, source TEXT, captured_at TEXT, odds INT, odds_captured_at TEXT);
        CREATE TABLE prop_results(prop_id INTEGER PRIMARY KEY, actual_value REAL, hit INT,
          settled_at TEXT);
        CREATE TABLE prop_odds_snapshots(id INTEGER PRIMARY KEY, prop_id INT, side TEXT,
          odds INT, odds_opp INT, captured_at TEXT, is_close INT, de_vig_status TEXT);
        INSERT INTO players VALUES(7,'Player Seven','HOM','nba');
        INSERT INTO prop_games VALUES(1,'nba','2026-12-22','Home','Away',NULL,
          '2026-12-23T00:30:00Z',NULL,NULL);
        INSERT INTO props VALUES(1,1,7,'points',24.5,'over','bovada',
          '2026-12-23T00:20:00+00:00',-110,NULL);
        INSERT INTO props VALUES(2,1,7,'points',24.5,'under','bovada',
          '2026-12-23T00:20:00+00:00',-110,NULL);
        INSERT INTO props VALUES(3,1,7,'points',24.5,'over','rotowire:betr',
          '2026-12-23T00:20:00+00:00',NULL,NULL);
        INSERT INTO prop_results VALUES(1,26,1,'x');
        INSERT INTO prop_results VALUES(2,26,0,'x');
        INSERT INTO prop_results VALUES(3,NULL,NULL,'x');
        INSERT INTO prop_odds_snapshots VALUES(1,1,'over',-115,NULL,
          '2026-12-22T18:00:00+00:00',0,'single');
    """)
    con.commit()
    con.close()
    rows = audit.load_db(path, ["nba"], "2026-12-20", "2026-12-24")
    status = {r["prop_id"]: r["result_status"] for r in rows}
    assert status == {1: "graded", 2: "graded", 3: "void"}
    units = {u["source"]: u for u in audit.audit_units(rows, NOW)}
    assert units["bovada"]["verdict"] == "usable"
    assert units["bovada"]["first_seen"].startswith("2026-12-22T18:00")
    assert units["rotowire:betr"]["verdict"] == "void"


def test_the_main_line_from_today_is_the_same_rule_as_history():
    rows = (pair(26.5, -60, -240, 180, game_id=9, start="2026-12-26T01:00:00Z",
                 status="pending", game_date="2026-12-25")
            + pair(27.5, -60, -115, -105, game_id=9, start="2026-12-26T01:00:00Z",
                   status="pending", game_date="2026-12-25"))
    unit = only(audit.audit_units(rows, NOW))
    assert unit["verdict"] == "not_started" and unit["line"] == 27.5


def test_rotowire_quotes_are_checked_against_the_last_archived_payload(tmp_path):
    """Ids, not names: the relay's game and player keys go through the stored crosswalks."""
    import gzip
    import json
    import os

    db = str(tmp_path / "picks.db")
    con = sqlite3.connect(db)
    con.executescript("""
        CREATE TABLE prop_game_source_ids(id INTEGER PRIMARY KEY, source TEXT, league TEXT,
          source_game_key TEXT, game_id INT, first_seen TEXT, last_seen TEXT);
        CREATE TABLE player_source_ids(id INTEGER PRIMARY KEY, source TEXT, league TEXT,
          source_player_key TEXT, player_id INT, first_seen TEXT, last_seen TEXT);
        INSERT INTO prop_game_source_ids VALUES(1,'rotowire','nba','g1',1,'x','x');
        INSERT INTO player_source_ids VALUES(1,'rotowire','nba','123',7,'x','x');
    """)
    con.commit()
    con.close()

    start = audit.parse_ts(START)

    def payload(line):
        return {
            "events": [{"eventID": "ev1", "gameID": "g1", "homeTeam": "HOM", "awayTeam": "AWY",
                        "eventTime": int(start.timestamp())}],
            "entities": [{"entityID": "e1", "eventID": "ev1", "name": "Player Seven",
                          "team": "HOM", "link": "/basketball/player/player-seven-123"}],
            "markets": [{"marketID": 34, "sport": "NBA", "category": "Game",
                         "marketName": "Assists"}],
            "props": [{"marketID": 34, "entities": ["e1"],
                       "lines": [{"line": line, "over": -110, "under": -110,
                                  "book": "draftkings-sb"}]}],
        }

    archive = tmp_path / "archive"
    archive.mkdir()
    for name, line, minutes in (("rotowire-2026-12-22.json.gz", 6.5, -300),
                                ("rotowire-2026-12-22-snap233000.json.gz", 5.5, -60),
                                ("rotowire-2026-12-23-snap010000.json.gz", 9.5, 30)):
        path = archive / name
        with gzip.open(path, "wt") as fh:
            json.dump(payload(line), fh)
        stamp = (start + dt.timedelta(minutes=minutes)).timestamp()
        os.utime(path, (stamp, stamp))

    rows = pair(5.5, -20, -110, -110, source="rotowire:draftkings-sb", market="assists")
    units = audit.audit_units(rows, NOW)
    result = audit.check_rotowire_archive(db, str(archive), units)
    assert result["tally"] == {"matches_last_snapshot": 1}

    moved = pair(6.5, -20, -110, -110, source="rotowire:draftkings-sb", market="assists")
    result = audit.check_rotowire_archive(db, str(archive), audit.audit_units(moved, NOW))
    assert result["tally"] == {"differs_from_last_snapshot": 1}
    assert result["examples"][0]["snapshot"] == [5.5]
