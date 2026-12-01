"""Per-matchup input assertions: snap-count files must end the week before the game, for both teams."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import matchup_inputs as mi  # noqa: E402


def snapshot(home='LA', away='KC', week=13):
    return {'schedule': {'season': 2026, 'week': week, 'home_team': home, 'away_team': away}}


def counts(season, rows):
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / 'snaps.json'
    path.write_text(json.dumps({'season': season, 'team_snaps': rows}))
    return folder, path


def rows_through(team, last_week):
    return [[team, week, 60.0] for week in range(1, last_week + 1)]


class SnapCounts(unittest.TestCase):
    def test_a_file_ending_the_week_before_for_both_teams_matches(self):
        folder, path = counts(2026, rows_through('LA', 12) + rows_through('KC', 12))
        with folder:
            mi.assert_snap_counts_match(path, snapshot())

    def test_a_file_through_an_earlier_week_is_refused(self):
        folder, path = counts(2026, rows_through('LA', 9) + rows_through('KC', 9))
        with folder:
            with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_WEEK_MISMATCH'):
                mi.assert_snap_counts_match(path, snapshot())

    def test_a_file_with_one_team_missing_is_refused(self):
        folder, path = counts(2026, rows_through('KC', 12))
        with folder:
            with self.assertRaisesRegex(mi.MatchupInputError, 'LAR'):
                mi.assert_snap_counts_match(path, snapshot())

    def test_a_file_that_includes_the_game_week_is_refused(self):
        folder, path = counts(2026, rows_through('LA', 13) + rows_through('KC', 13))
        with folder:
            with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_WEEK_MISMATCH'):
                mi.assert_snap_counts_match(path, snapshot())

    def test_a_file_from_another_season_is_refused(self):
        folder, path = counts(2025, rows_through('LA', 12) + rows_through('KC', 12))
        with folder:
            with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_SEASON_MISMATCH'):
                mi.assert_snap_counts_match(path, snapshot())

    def test_los_angeles_under_either_code_matches(self):
        folder, path = counts(2026, rows_through('LAR', 12) + rows_through('KC', 12))
        with folder:
            mi.assert_snap_counts_match(path, snapshot(home='LA'))


if __name__ == '__main__':
    unittest.main()
