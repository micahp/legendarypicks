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


def schedule_db(games):
    import sqlite3
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / 'schedule.sqlite'
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE nfl_schedule (season INT, week INT, game_type TEXT, home_team TEXT, away_team TEXT)')
    conn.executemany('INSERT INTO nfl_schedule VALUES (2026, ?, ?, ?, ?)', games)
    conn.commit()
    conn.close()
    return folder, path


class ByeWeek(unittest.TestCase):
    def tearDown(self):
        mi.use_schedule_db(None)

    def games(self, ind_plays_13):
        games = [(w, 'REG', 'IND', 'KC') for w in range(1, 13)] + [(w, 'REG', 'LA', 'PHI') for w in range(1, 14)]
        games += [(13, 'REG', 'IND', 'KC')] if ind_plays_13 else []
        return games

    def test_a_team_on_a_bye_ends_on_its_last_game_when_the_schedule_shows_the_bye(self):
        folder, path = counts(2026, rows_through('IND', 12) + rows_through('LA', 13))
        db_folder, db = schedule_db(self.games(False))
        mi.use_schedule_db(db)
        mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14))
        folder.cleanup(); db_folder.cleanup()

    def test_a_missing_week_is_refused_when_the_schedule_says_the_team_played(self):
        folder, path = counts(2026, rows_through('IND', 12) + rows_through('LA', 13))
        db_folder, db = schedule_db(self.games(True))
        mi.use_schedule_db(db)
        with self.assertRaisesRegex(mi.MatchupInputError, 'IND ends at week 12, this game needs week 13'):
            mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14))
        folder.cleanup(); db_folder.cleanup()

    def test_a_bye_is_not_assumed_without_a_schedule_database(self):
        folder, path = counts(2026, rows_through('IND', 12) + rows_through('LA', 13))
        with self.assertRaisesRegex(mi.MatchupInputError, 'IND ends at week 12'):
            mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14))
        folder.cleanup()

    def test_recorded_bye_evidence_is_enough_in_a_process_with_no_schedule_database(self):
        folder, path = counts(2026, rows_through('IND', 12) + rows_through('LA', 13))
        db_folder, db = schedule_db(self.games(False))
        mi.use_schedule_db(db)
        evidence = mi.snap_count_expectations(snapshot(home='LA', away='IND', week=14))
        self.assertEqual(evidence, {'IND': 12})
        mi.use_schedule_db(None)  # a fresh process, as the run command is
        mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14), expected_last=evidence)
        with self.assertRaisesRegex(mi.MatchupInputError, 'IND ends at week 12'):
            mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14))
        folder.cleanup(); db_folder.cleanup()

    def test_recorded_evidence_cannot_name_a_week_that_is_not_before_the_game(self):
        folder, path = counts(2026, rows_through('IND', 14) + rows_through('LA', 13))
        with self.assertRaisesRegex(mi.MatchupInputError, 'SNAP_COUNTS_BYE_EVIDENCE_INVALID'):
            mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14), expected_last={'IND': 14})
        folder.cleanup()

    def test_a_game_with_no_bye_records_no_evidence(self):
        db_folder, db = schedule_db(self.games(True))
        mi.use_schedule_db(db)
        self.assertEqual(mi.snap_count_expectations(snapshot(home='LA', away='IND', week=14)), {})
        db_folder.cleanup()

    def test_a_file_that_stops_before_the_last_game_is_still_refused(self):
        folder, path = counts(2026, rows_through('IND', 11) + rows_through('LA', 13))
        db_folder, db = schedule_db(self.games(False))
        mi.use_schedule_db(db)
        with self.assertRaisesRegex(mi.MatchupInputError, 'IND ends at week 11, this game needs week 12'):
            mi.assert_snap_counts_match(path, snapshot(home='LA', away='IND', week=14))
        folder.cleanup(); db_folder.cleanup()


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


if __name__ == '__main__':
    unittest.main()
