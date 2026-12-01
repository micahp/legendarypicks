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
