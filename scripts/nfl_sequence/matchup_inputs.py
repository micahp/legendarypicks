"""Per-matchup input assertions: a game's per-team input file must cover that game's teams through the week before it.

A file built for another game, or for an earlier or later week, is refused. Nothing is substituted.
"""
import json
from pathlib import Path

from scripts import nfl_team_codes


class MatchupInputError(ValueError):
    pass


def snap_counts_weeks(path):
    """{team: last week in the file}. Rows are [team, week, value] in team_snaps."""
    payload = json.loads(Path(path).read_text())
    last = {}
    for team, week, _value in payload.get("team_snaps") or []:
        key = nfl_team_codes.to_pbp_team_code(team)
        last[key] = max(last.get(key, 0), int(week))
    return payload, last


_SCHEDULE_DB = None


def use_schedule_db(path):
    """Name the database whose nfl_schedule table says which weeks a team played. None restores the strict rule."""
    global _SCHEDULE_DB
    _SCHEDULE_DB = str(path) if path else None


def team_game_weeks(db_path, season):
    """{team: set of weeks it played} from nfl_schedule, in the codes the snap-count files use."""
    import sqlite3
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT week, home_team, away_team FROM nfl_schedule "
                            "WHERE season = ? AND game_type = 'REG'", (int(season),)).fetchall()
    finally:
        conn.close()
    weeks = {}
    for week, home, away in rows:
        for team in (home, away):
            weeks.setdefault(nfl_team_codes.to_pbp_team_code(team), set()).add(int(week))
    return weeks


def _expected_last_week(team, season, week):
    """The week a team's snap counts must end on: the week before this game, or its last game before a bye."""
    if _SCHEDULE_DB is None:
        return week - 1
    played = [w for w in team_game_weeks(_SCHEDULE_DB, season).get(team, ()) if w < week]
    # A team with no schedule rows is not trusted to have had a bye: keep the strict rule.
    return max(played) if played else week - 1


def snap_count_expectations(snapshot):
    """{team: week its snap counts must end on} for each team of this game that was on a bye the week before.

    Empty when no schedule database is named, or when neither team had a bye. A prepared input records this, so a
    later process (for example the run command, on another host) checks the same thing without the database."""
    if _SCHEDULE_DB is None:
        return {}
    schedule = snapshot["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    found = {}
    for key in ("home_team", "away_team"):
        team = nfl_team_codes.to_pbp_team_code(schedule[key])
        expected = _expected_last_week(team, season, week)
        if expected != week - 1:
            found[team] = expected
    return found


def assert_snap_counts_match(path, snapshot, expected_last=None):
    """Refuse a snap-count file that does not end the week before this game, for both of its teams.

    A team on a bye the week before is expected to end on its last game, and only when the schedule shows that
    bye: from a database named with use_schedule_db, or from expected_last, the evidence a prepared input recorded.
    A missing week without that evidence still fails."""
    schedule = snapshot["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    payload, last = snap_counts_weeks(path)
    if int(payload.get("season", -1)) != season:
        raise MatchupInputError(f"SNAP_COUNTS_SEASON_MISMATCH: {path}: file {payload.get('season')}, game {season}")
    for key in ("home_team", "away_team"):
        team = nfl_team_codes.to_pbp_team_code(schedule[key])
        expected = (expected_last or {}).get(team)
        if expected is None:
            expected = _expected_last_week(team, season, week)
        elif not 1 <= int(expected) <= week - 1:
            raise MatchupInputError(f"SNAP_COUNTS_BYE_EVIDENCE_INVALID: {team} expected week {expected}, game week {week}")
        if last.get(team) != expected:
            raise MatchupInputError(
                f"SNAP_COUNTS_WEEK_MISMATCH: {path}: {team} ends at week {last.get(team)}, "
                f"this game needs week {expected}")


SNAP_COUNTS_GLOB = 'participation-snap-counts*.json'


def game_inputs(game_dir, snapshot):
    """The per-team inputs for one game, taken only from that game's own folder, and checked against that game.

    The folder must hold exactly one snap-count file. A file shared from another game's folder is never used."""
    folder = Path(game_dir)
    found = sorted(folder.glob(SNAP_COUNTS_GLOB))
    if len(found) != 1:
        raise MatchupInputError(f'GAME_INPUTS_SNAP_COUNTS_NOT_EXACTLY_ONE: {folder}: {[p.name for p in found]}')
    assert_snap_counts_match(found[0], snapshot)
    return {'participation_snap_counts': str(found[0])}
