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


def assert_snap_counts_match(path, snapshot):
    """Refuse a snap-count file that does not end the week before this game, for both of its teams."""
    schedule = snapshot["schedule"]
    season, week = int(schedule["season"]), int(schedule["week"])
    payload, last = snap_counts_weeks(path)
    if int(payload.get("season", -1)) != season:
        raise MatchupInputError(f"SNAP_COUNTS_SEASON_MISMATCH: {path}: file {payload.get('season')}, game {season}")
    for key in ("home_team", "away_team"):
        team = nfl_team_codes.to_pbp_team_code(schedule[key])
        if last.get(team) != week - 1:
            raise MatchupInputError(
                f"SNAP_COUNTS_WEEK_MISMATCH: {path}: {team} ends at week {last.get(team)}, "
                f"this game needs week {week - 1}")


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


def completed_team_weeks(schedule_rows, season, before_week):
    """{team: sorted weeks with a final score} from schedule rows, for regular-season weeks before `before_week`.

    A team with no game in a week (a bye) has no entry for that week. Unplayed or unscored games do not count."""
    done = {}
    for row in schedule_rows:
        if int(row['season']) != season or row.get('game_type', 'REG') != 'REG':
            continue
        week = int(row['week'])
        if week >= before_week or row.get('home_score') in (None, '') or row.get('away_score') in (None, ''):
            continue
        for side in ('home_team', 'away_team'):
            team = nfl_team_codes.to_pbp_team_code(row[side])
            done.setdefault(team, set()).add(week)
    return {team: sorted(weeks) for team, weeks in done.items()}


def assert_snap_counts_complete(path, completed, teams):
    """Refuse unless each named team's last artifact week equals its last completed week (byes are skipped)."""
    _payload, last = snap_counts_weeks(path)
    for team in teams:
        key = nfl_team_codes.to_pbp_team_code(team)
        weeks = completed.get(key)
        if not weeks:
            continue
        expected = weeks[-1]
        if last.get(key) != expected:
            raise MatchupInputError(
                f'SNAP_COUNTS_INCOMPLETE: {path}: {key} ends at week {last.get(key)}, '
                f'its last completed week is {expected}')
