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


class GameInputs(unittest.TestCase):
    def test_a_game_takes_the_file_from_its_own_folder(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / '2026_13_LA_KC'
            folder.mkdir()
            (folder / 'participation-snap-counts-through-week12.json').write_text(json.dumps(
                {'season': 2026, 'team_snaps': rows_through('LA', 12) + rows_through('KC', 12)}))
            picked = mi.game_inputs(folder, snapshot())
        self.assertTrue(picked['participation_snap_counts'].endswith('through-week12.json'))

    def test_a_folder_with_no_snap_count_file_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(mi.MatchupInputError, 'NOT_EXACTLY_ONE'):
                mi.game_inputs(root, snapshot())

    def test_a_folder_built_for_another_game_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / 'participation-snap-counts-2026-preweek12.json').write_text(json.dumps(
                {'season': 2026, 'team_snaps': rows_through('BUF', 11) + rows_through('KC', 11)}))
            with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_WEEK_MISMATCH'):
                mi.game_inputs(root, snapshot())


class CompletedGames(unittest.TestCase):
    ROWS = [
        {'season': '2026', 'week': '11', 'game_type': 'REG', 'home_team': 'KC', 'away_team': 'CAR', 'home_score': '24', 'away_score': '17'},
        {'season': '2026', 'week': '12', 'game_type': 'REG', 'home_team': 'LA', 'away_team': 'KC', 'home_score': '', 'away_score': ''},
        {'season': '2026', 'week': '12', 'game_type': 'REG', 'home_team': 'TB', 'away_team': 'CAR', 'home_score': '20', 'away_score': '38'},
    ]

    def test_completed_weeks_skip_unscored_games_and_byes(self):
        done = mi.completed_team_weeks(self.ROWS, 2026, 13)
        self.assertEqual([11], done['KC'])   # KC-LA is unscored, so week 12 does not count
        self.assertEqual([12], done['TB'])

    def test_a_team_one_week_behind_its_last_completed_game_is_refused(self):
        folder, path = counts(2026, rows_through('TB', 11) + rows_through('KC', 11))
        with folder:
            completed = mi.completed_team_weeks(self.ROWS, 2026, 13)
            with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_INCOMPLETE'):
                mi.assert_snap_counts_complete(path, completed, ['TB'])

    def test_a_team_with_a_bye_is_not_required_to_have_a_week(self):
        folder, path = counts(2026, rows_through('DEN', 9))
        with folder:
            mi.assert_snap_counts_complete(path, {'DEN': [9]}, ['DEN'])  # no week-10 to 12 games: nothing demanded


if __name__ == '__main__':
    unittest.main()
