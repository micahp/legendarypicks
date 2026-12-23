import sqlite3
from pathlib import Path
from unittest import mock

import pytest

import ingest_nhl_logs as ingest


GAME = {
    "game_id": "2026020001",
    "game_date": "2026-09-29",
    "game_state": "OFF",
    "away": "ANA",
    "home": "BOS",
}


def standings_row(team, rank, *, wins=1, losses=0, ot_losses=0):
    games = wins + losses + ot_losses
    return {
        "teamAbbrev": {"default": team},
        "teamName": {"default": f"{team} Club"},
        "seasonId": 20262027,
        "gameTypeId": 2,
        "date": "2026-09-29",
        "leagueSequence": rank,
        "gamesPlayed": games,
        "wins": wins,
        "losses": losses,
        "otLosses": ot_losses,
        "points": wins * 2 + ot_losses,
        "winPctg": wins / games if games else None,
        "pointPctg": (wins * 2 + ot_losses) / (games * 2) if games else None,
        "goalDifferential": wins - losses,
        "streakCode": "W" if wins else "L",
        "streakCount": 1 if games else 0,
        "l10GamesPlayed": games,
        "l10Wins": wins,
        "l10Losses": losses,
        "l10OtLosses": ot_losses,
        "conferenceName": "Eastern",
        "divisionName": "Atlantic",
    }


def schedule_game():
    return {
        "id": 2026020001,
        "gameDate": "2026-09-29",
        "gameState": "OFF",
        "gameType": 2,
        "awayTeam": {"abbrev": "ANA"},
        "homeTeam": {"abbrev": "BOS"},
    }


def test_schedule_population_is_proved_by_two_club_schedules():
    standings = {
        "standings": [
            standings_row("ANA", 1),
            standings_row("BOS", 2, wins=0, losses=1),
        ]
    }
    season = {"data": [{
        "id": 20262027,
        "numberOfGames": 1,
        "totalRegularSeasonGames": 1,
        "startDate": "2026-09-29T17:00:00",
        "regularSeasonEndDate": "2027-04-10T00:00:00",
    }]}

    def fake_get(url):
        if url == ingest.TEAM_DIRECTORY_URL:
            return standings
        if "stats/rest/en/season" in url:
            return season
        return {"currentSeason": 20262027, "games": [schedule_game()]}

    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2), \
            mock.patch.object(ingest, "_get", fake_get):
        result = ingest.fetch_schedule(20262027)

    assert result["season"] == 2027
    assert result["scheduled_games"] == 1
    assert result["games_per_team"] == 1
    assert set(result["completed"]) == {"2026020001"}
    assert result["team_ids"] == {"ANA": "ANA", "BOS": "BOS"}
    assert result["standings"]["season_label"] == "2026-27"
    assert [row["abbrev"] for row in result["standings"]["teams"]] == ["ANA", "BOS"]


def test_schedule_refuses_a_game_missing_from_the_opponents_schedule():
    standings = {
        "standings": [
            standings_row("ANA", 1),
            standings_row("BOS", 2, wins=0, losses=1),
        ]
    }
    season = {"data": [{
        "id": 20262027,
        "numberOfGames": 1,
        "totalRegularSeasonGames": 1,
        "startDate": "2026-09-29T17:00:00",
        "regularSeasonEndDate": "2027-04-10T00:00:00",
    }]}

    def fake_get(url):
        if url == ingest.TEAM_DIRECTORY_URL:
            return standings
        if "stats/rest/en/season" in url:
            return season
        if "/ANA/" in url:
            return {"currentSeason": 20262027, "games": [schedule_game()]}
        other = dict(schedule_game(), id=2026020002)
        return {"currentSeason": 20262027, "games": [other]}

    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2), \
            mock.patch.object(ingest, "_get", fake_get), \
            pytest.raises(ingest.NHLLogIngestError, match="unique games"):
        ingest.fetch_schedule(20262027)


def database(path: Path):
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE players(id INTEGER PRIMARY KEY, league TEXT, nhl_id INTEGER);
        CREATE TABLE team_game_results(
          league TEXT, game_id TEXT, team TEXT, game_date TEXT, opponent TEXT,
          home_away TEXT, score_for REAL, score_against REAL, win INTEGER,
          season INTEGER, status TEXT, source TEXT, run_id TEXT,
          PRIMARY KEY(league,game_id,team)
        );
        CREATE TABLE team_game_stats(
          league TEXT, game_id TEXT, captured_at TEXT, team_abbrev TEXT,
          home_away TEXT, run_id TEXT, source TEXT, shots INTEGER,
          blocked_shots INTEGER, hits INTEGER, takeaways INTEGER,
          giveaways INTEGER, faceoff_pct REAL, powerplay_goals INTEGER,
          powerplay_opps INTEGER, shorthanded_goals INTEGER, penalty_min INTEGER,
          stats TEXT, UNIQUE(league,game_id,team_abbrev)
        );
        CREATE TABLE team_stats_coverage(
          run_id TEXT PRIMARY KEY, league TEXT, season INTEGER,
          season_start TEXT, season_end TEXT, status TEXT,
          expected_teams INTEGER, fetched_teams INTEGER, expected_games INTEGER,
          fetched_games INTEGER, paired_games INTEGER, paired_stat_games INTEGER,
          failure_count INTEGER, completed_at TEXT, source TEXT,
          checked_through TEXT
        );
        CREATE TABLE team_stats_team_inventory(
          run_id TEXT, team_id TEXT, team_abbrev TEXT,
          PRIMARY KEY(run_id,team_id)
        );
        CREATE TABLE team_stats_ingestion_failures(
          run_id TEXT, game_id TEXT, team TEXT, reason TEXT
        );
        """
    )
    connection.executemany(
        "INSERT INTO players VALUES(?,?,?)",
        [(1, "nhl", 101), (2, "nhl", 202)],
    )
    connection.commit()
    connection.close()


def publication():
    team_values = {
        "shots": 30, "blocked_shots": 10, "hits": 20, "takeaways": 5,
        "giveaways": 8, "faceoff_pct": 50.0, "powerplay_goals": 1,
        "powerplay_opps": 3, "shorthanded_goals": 0, "penalty_min": 4,
    }
    return {
        "source_season": 20262027,
        "season": 2027,
        "season_start": "2026-09-29",
        "season_end": "2027-04-10",
        "scheduled_games": 1,
        "games_per_team": 1,
        "teams": {"ANA": "ANA", "BOS": "BOS"},
        "team_ids": {"ANA": "1", "BOS": "2"},
        "standings": {
            "league": "nhl",
            "season": 2027,
            "source_season": 20262027,
            "season_label": "2026-27",
            "standings_date": "2026-09-29",
            "source": "nhle.com:standings/now",
            "teams": [
                {"rank": 1, "abbrev": "ANA", "name": "ANA Club"},
                {"rank": 2, "abbrev": "BOS", "name": "BOS Club"},
            ],
        },
        "completed": {GAME["game_id"]: GAME},
        "completed_games": 1,
        "checked_through": "2026-09-29",
        "player_rows": [
            {"player_id": 1, "source_player_key": "101", "game_id": GAME["game_id"],
             "game_date": GAME["game_date"], "team": "ANA", "opponent": "BOS",
             "home_away": "away", "stats": {"goals": 1, "shots": 3}},
            {"player_id": 2, "source_player_key": "202", "game_id": GAME["game_id"],
             "game_date": GAME["game_date"], "team": "BOS", "opponent": "ANA",
             "home_away": "home", "stats": {"saves": 29, "shotsAgainst": 30}},
        ],
        "result_rows": [
            {"game_id": GAME["game_id"], "game_date": GAME["game_date"],
             "team": "ANA", "opponent": "BOS", "home_away": "away",
             "score_for": 2, "score_against": 1, "win": 1},
            {"game_id": GAME["game_id"], "game_date": GAME["game_date"],
             "team": "BOS", "opponent": "ANA", "home_away": "home",
             "score_for": 1, "score_against": 2, "win": 0},
        ],
        "stat_rows": [
            {"game_id": GAME["game_id"], "team": "ANA", "home_away": "away",
             "values": dict(team_values)},
            {"game_id": GAME["game_id"], "team": "BOS", "home_away": "home",
             "values": dict(team_values)},
        ],
    }


def test_apply_publishes_logs_pairs_stats_and_manifest_together(tmp_path):
    path = tmp_path / "candidate.db"
    database(path)

    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2):
        result = ingest.publish(str(path), publication(), apply=True)

    connection = sqlite3.connect(path)
    assert connection.execute(
        "SELECT COUNT(*) FROM player_game_logs WHERE season=2027"
    ).fetchone()[0] == 2
    assert connection.execute(
        "SELECT COUNT(*) FROM team_game_results WHERE season=2027"
    ).fetchone()[0] == 2
    assert connection.execute(
        "SELECT COUNT(*) FROM team_game_stats WHERE league='nhl'"
    ).fetchone()[0] == 2
    manifest = connection.execute(
        "SELECT status,expected_games,fetched_games,paired_games,paired_stat_games "
        "FROM team_stats_coverage WHERE season=2027"
    ).fetchone()
    assert manifest == ("complete", 1, 1, 1, 1)
    stored = connection.execute(
        "SELECT season,season_label,team_count,source FROM league_standings_snapshots"
    ).fetchone()
    assert stored == (2027, "2026-27", 2, "nhle.com:standings/now")
    assert result["status"] == "published"
    connection.close()


SEASON_LIST = {"seasons": [
    {"id": 20242025, "standingsStart": "2024-10-04", "standingsEnd": "2025-04-17"},
    {"id": 20252026, "standingsStart": "2025-10-07", "standingsEnd": "2026-04-17"},
    {"id": 20262027, "standingsStart": "2026-09-29", "standingsEnd": "2026-10-01"},
]}


def test_current_season_reads_standings_now():
    with mock.patch.object(ingest, "_get", return_value=SEASON_LIST):
        url, source = ingest.standings_endpoint(20262027)
    assert url == ingest.TEAM_DIRECTORY_URL
    assert source == "nhle.com:standings/now"


def test_completed_season_reads_its_own_published_end_date():
    """standings/now would answer for 20252026 with THIS season's table."""
    with mock.patch.object(ingest, "_get", return_value=SEASON_LIST):
        url, source = ingest.standings_endpoint(20252026)
    assert url == "https://api-web.nhle.com/v1/standings/2026-04-17"
    assert source == "nhle.com:standings/2026-04-17"
    # The source must say which endpoint answered, or two snapshots taken from
    # two different URLs are indistinguishable once stored.
    assert source != "nhle.com:standings/now"


def test_a_season_the_league_does_not_publish_fails_closed():
    with mock.patch.object(ingest, "_get", return_value=SEASON_LIST):
        with pytest.raises(ingest.NHLStandingsError, match="does not publish"):
            ingest.standings_endpoint(19992000)


def test_a_season_published_without_an_end_date_fails_closed():
    broken = {"seasons": [{"id": 20262027, "standingsEnd": "2026-10-01"},
                          {"id": 20252026, "standingsEnd": None}]}
    with mock.patch.object(ingest, "_get", return_value=broken):
        with pytest.raises(ingest.NHLStandingsError, match="standingsEnd"):
            ingest.standings_endpoint(20252026)


# --- participants with no nhl_id owner: resolved at the ingest, not by a repair job ---

def identity_database(path: Path, *players):
    """`database()` plus a players table that can carry identities."""
    database(path)
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        DROP TABLE players;
        CREATE TABLE players(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, league TEXT, team TEXT,
          position TEXT, active INTEGER, updated_at TEXT, nhl_id TEXT);
        CREATE TABLE player_source_ids(
          id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
          league TEXT NOT NULL, source_player_key TEXT NOT NULL,
          player_id INTEGER NOT NULL, first_seen TEXT, last_seen TEXT,
          UNIQUE(source, league, source_player_key));
        """
    )
    connection.executemany(
        "INSERT INTO players(name,league,team,position,nhl_id,active) VALUES(?,'nhl',?,?,?,0)",
        players,
    )
    connection.commit()
    connection.close()


def landing(first, last, position):
    return {"firstName": {"default": first}, "lastName": {"default": last},
            "position": position}


def rows_for(key, team="ANA"):
    return [{"source_player_key": key, "team": team, "game_id": GAME["game_id"]}]


def test_a_call_up_with_no_owner_is_minted_and_logged_in_one_publish(tmp_path):
    path = tmp_path / "candidate.db"
    identity_database(path, ("Known Guy", "ANA", "C", "101"))
    with mock.patch.object(ingest, "_get", lambda url: landing("Hoyt", "Stanley", "C")):
        plan = ingest.resolve_unowned_participants(str(path), rows_for("8484409"), ["8484409"])
    assert (len(plan["binds"]), len(plan["mints"])) == (0, 1)

    pub = publication()
    pub["identity_plan"] = plan
    pub["player_rows"][0].update(player_id=None, source_player_key="8484409")
    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2):
        ingest.publish(str(path), pub, apply=True)

    connection = sqlite3.connect(path)
    minted = connection.execute(
        "SELECT id,name,active,nhl_id FROM players WHERE nhl_id='8484409'").fetchall()
    assert [(r[1], r[2], r[3]) for r in minted] == [("Hoyt Stanley", 0, "8484409")]
    logged = connection.execute(
        "SELECT player_id FROM player_game_logs WHERE source_player_key='8484409'").fetchall()
    assert logged == [(minted[0][0],)]
    assert connection.execute(
        "SELECT player_id FROM player_source_ids WHERE source_player_key='8484409'"
    ).fetchall() == [(minted[0][0],)]


def test_an_unbound_same_name_row_is_bound_not_duplicated(tmp_path):
    path = tmp_path / "candidate.db"
    identity_database(path, ("Hoyt Stanley", "ANA", "C", None))
    with mock.patch.object(ingest, "_get", lambda url: landing("Hoyt", "Stanley", "C")):
        plan = ingest.resolve_unowned_participants(str(path), rows_for("8484409"), ["8484409"])
    assert (len(plan["binds"]), len(plan["mints"])) == (1, 0)
    pub = publication()
    pub["identity_plan"] = plan
    pub["player_rows"][0].update(player_id=None, source_player_key="8484409")
    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2):
        ingest.publish(str(path), pub, apply=True)
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT COUNT(*) FROM players").fetchone()[0] == 1
    assert connection.execute("SELECT nhl_id FROM players").fetchone()[0] == "8484409"


def test_a_participant_that_cannot_be_placed_safely_stops_the_run_by_name(tmp_path):
    path = tmp_path / "candidate.db"
    identity_database(path, ("Sam Smith", "ANA", "C", None), ("Sam Smith", "ANA", "C", None))
    with mock.patch.object(ingest, "_get", lambda url: landing("Sam", "Smith", "C")), \
            pytest.raises(ingest.NHLLogIngestError, match="8479999 Sam Smith.*ambiguous"):
        ingest.resolve_unowned_participants(str(path), rows_for("8479999"), ["8479999"])


def test_a_flood_of_unowned_participants_is_not_minted_in_bulk(tmp_path):
    path = tmp_path / "candidate.db"
    identity_database(path)
    keys = [str(8480000 + i) for i in range(ingest.MAX_UNOWNED_PARTICIPANTS + 1)]
    fetched = []

    def fake_get(url):
        fetched.append(url)
        return landing("A", "B", "C")

    with mock.patch.object(ingest, "_get", fake_get), \
            pytest.raises(ingest.NHLLogIngestError, match="not minting identities in bulk"):
        ingest.resolve_unowned_participants(str(path), [], keys)
    assert fetched == []  # refused before asking the league for anyone


def test_a_failed_publish_leaves_no_minted_player_behind(tmp_path):
    path = tmp_path / "candidate.db"
    identity_database(path)
    with mock.patch.object(ingest, "_get", lambda url: landing("Hoyt", "Stanley", "C")):
        plan = ingest.resolve_unowned_participants(str(path), rows_for("8484409"), ["8484409"])
    pub = publication()
    pub["identity_plan"] = plan
    pub["player_rows"][0].update(player_id=None, source_player_key="8484409")
    del pub["stat_rows"]  # the publish fails after the identity is written
    with mock.patch.object(ingest, "EXPECTED_TEAMS", 2), pytest.raises(KeyError):
        ingest.publish(str(path), pub, apply=True)
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT COUNT(*) FROM players").fetchone()[0] == 0
    assert connection.execute("SELECT COUNT(*) FROM player_source_ids").fetchone()[0] == 0


# --- one skater who never took a shift must not block the season ---

def did_not_play(**changes):
    """Zachary L'Heureux in 2026020100, as nhle.com published the line."""
    return {
        "playerId": 8482742, "sweaterNumber": 68, "name": {"default": "Z. L'Heureux"},
        "position": "L", "goals": 0, "assists": 0, "points": 0, "plusMinus": 0, "pim": 0,
        "hits": 0, "powerPlayGoals": 0, "sog": 0, "faceoffWinningPctg": 0.0,
        "toi": "00:00", "blockedShots": 0, "shifts": 0, "giveaways": 0, "takeaways": 0,
        **changes,
    }


def box_with(player):
    def skater(key):
        return did_not_play(playerId=key, toi="12:30", shifts=18)
    return {"playerByGameStats": {
        "awayTeam": {"forwards": [skater(1), player], "defense": [skater(2)]},
        "homeTeam": {"forwards": [skater(3)], "defense": [skater(4)]},
    }}


def test_a_dressed_skater_who_never_played_gets_no_log_and_stops_nothing():
    rows = ingest._player_rows(GAME, box_with(did_not_play()))
    assert [row["source_player_key"] for row in rows] == ["1", "2", "3", "4"]


@pytest.mark.parametrize("changes", [
    {"toi": None}, {"toi": ""}, {"shifts": 3}, {"shifts": None}, {"goals": 1}, {"pim": 2},
])
def test_a_broken_ice_time_still_stops_the_run(changes):
    with pytest.raises(ingest.NHLLogIngestError, match="8482742 has no time on ice"):
        ingest._player_rows(GAME, box_with(did_not_play(**changes)))


def test_a_whole_line_of_zero_ice_times_is_a_broken_box_score():
    box = box_with(did_not_play())
    box["playerByGameStats"]["awayTeam"]["forwards"] += [
        did_not_play(playerId=key) for key in (11, 12)]
    with pytest.raises(ingest.NHLLogIngestError, match="12 has no time on ice"):
        ingest._player_rows(GAME, box)


@pytest.mark.parametrize("failure", [
    ingest.NHLLogIngestError("stored copy is broken"), AttributeError("null player")])
def test_a_broken_stored_game_is_replaced_by_the_leagues_copy(tmp_path, failure):
    path = tmp_path / "candidate.db"
    database(path)
    url = ingest.BOXSCORE_URL.format(game_id=GAME["game_id"])
    fetcher = ingest.paced_http.Fetcher(
        cache_dir=str(tmp_path / "games"), cache_ttl=30 * 86400, host_budget=0)
    fetcher._write_disk(url, {"copy": "stored"})
    fetcher.fetch = lambda url, retry=True: {"copy": "league"}

    def game_rows(game, *, settled):
        if ingest._get(url, settled=settled)["copy"] == "stored":
            raise failure
        return [1, 2], [1, 2], []

    with mock.patch.object(ingest, "_SETTLED_FETCH", fetcher), \
            mock.patch.object(ingest, "fetch_schedule",
                              return_value={"completed": {GAME["game_id"]: GAME}}), \
            mock.patch.object(ingest, "_game_rows", game_rows):
        ingest.build_publication(str(path), source_season=20262027)
    assert fetcher._read_disk(url) == {"copy": "league"}


def test_a_recent_game_is_never_read_from_disk(tmp_path):
    path = tmp_path / "candidate.db"
    database(path)
    today = ingest.dt.datetime.now(ingest.dt.timezone.utc).date().isoformat()
    game = {**GAME, "game_date": today}
    with mock.patch.object(ingest, "fetch_schedule",
                           return_value={"completed": {GAME["game_id"]: game}}), \
            mock.patch.object(ingest, "_game_rows", return_value=([1, 2], [1, 2], [])) as rows:
        ingest.build_publication(str(path), source_season=20262027)
    rows.assert_called_once_with(game, settled=False)
