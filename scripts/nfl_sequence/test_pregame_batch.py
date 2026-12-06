import sys
import sqlite3
import tempfile
from io import StringIO
import unittest
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pregame_batch  # noqa: E402
import simulate_pregame_batch as batch  # noqa: E402


class BatchAggregation(unittest.TestCase):
    def test_boxscores_and_play_rows_default_on_and_replay_flags_are_explicit(self):
        import shlex
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / 'snapshot.json'
            snapshot.write_text('{}')
            with patch.object(batch, 'run_batch') as run:
                batch.main(['--snapshot-file', str(snapshot), '--out', 'out.json'])
            args = run.call_args.args[0]
            self.assertTrue(args.export_boxscores)
            self.assertTrue(args.export_plays)
            replay = shlex.split(batch._reproduction_command(args, 7))
            self.assertIn('--export-boxscores', replay)
            self.assertIn('--export-plays', replay)

            with patch.object(batch, 'run_batch') as run:
                batch.main(['--snapshot-file', str(snapshot), '--out', 'out.json',
                            '--no-export-boxscores', '--no-export-plays'])
            args = run.call_args.args[0]
            self.assertFalse(args.export_boxscores)
            self.assertFalse(args.export_plays)
            replay = shlex.split(batch._reproduction_command(args, 7))
            self.assertIn('--no-export-boxscores', replay)
            self.assertIn('--no-export-plays', replay)

    def test_resume_refuses_to_rerun_completed_seed_for_missing_play_export(self):
        finished = {7: {'outcome': {'status': 'complete'}, 'players': []}}
        with self.assertRaisesRegex(ValueError, 'completed seed 7 has no saved box score'):
            batch._seed_outcome(7, finished, StringIO(), ref=None, profile_manifest={}, snapshot={},
                                export_boxscores=True, export_plays=True)

    def test_slc_batch_defaults_to_ordinary_fixes_and_allows_opt_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot, artifact = Path(tmp) / 'snapshot.json', Path(tmp) / 'artifact.json'
            snapshot.write_text('{}')
            artifact.write_text('{}')
            common = ['--snapshot-file', str(snapshot), '--playcall-artifact', str(artifact), '--out', 'out.json']
            with patch.object(batch, 'run_batch') as run:
                batch.main(common)
            self.assertEqual(run.call_args.args[0].slc_blocker_fix, list(batch.er.BLOCKER_FIXES))
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--no-slc-blocker-fixes'])
            self.assertEqual(run.call_args.args[0].slc_blocker_fix, [])

    def test_experimental_d1_runs_without_paired_control_and_replays_its_inputs(self):
        import shlex
        with tempfile.TemporaryDirectory() as tmp:
            snapshot, artifact, frozen = (Path(tmp) / name for name in ('snapshot.json', 'artifact.json', 'input.gz'))
            for path in (snapshot, artifact, frozen):
                path.write_bytes(b'{}')
            common = ['--snapshot-file', str(snapshot), '--playcall-artifact', str(artifact), '--out', 'out.json']
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--experimental-workload-estimator', 'D1', '--workload-adaptive-input',
                                     str(frozen), '--workload-adaptive-sha256', 'a' * 64])
            args = run.call_args.args[0]
            self.assertIsNone(args.paired_workload_baseline_ledger)
            self.assertEqual(args.workload_adaptive_config['sha256'], 'a' * 64)
            replay = shlex.split(batch._reproduction_command(args, 7))
            self.assertIn('--experimental-workload-estimator', replay)
            self.assertIn('--workload-adaptive-sha256', replay)
            with patch.object(batch, 'run_batch') as run:
                with self.assertRaises(SystemExit):
                    batch.main(common + ['--experimental-workload-estimator', 'C', '--workload-adaptive-input',
                                         str(frozen), '--workload-adaptive-sha256', 'a' * 64])
                run.assert_not_called()

    def test_c_can_pair_against_a_v2_workload_control_without_adaptive_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot, artifact = Path(tmp) / 'snapshot.json', Path(tmp) / 'artifact.json'
            snapshot.write_text('{}')
            artifact.write_text('{}')
            ledger = Path(tmp) / 'default-v2.seeds.jsonl'
            ledger.write_text('{}\n')
            common = ['--snapshot-file', str(snapshot), '--playcall-artifact', str(artifact), '--out', 'out.json']
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--experimental-workload-estimator', 'C',
                                     '--paired-workload-baseline-ledger', str(ledger)])
            args = run.call_args.args[0]
            self.assertEqual(args.experimental_workload_estimator, 'C')
            self.assertEqual(args.paired_workload_baseline_ledger, str(ledger))

    def test_ablation_requires_baseline_root_and_replay_uses_dedicated_flag(self):
        import contextlib
        import io
        import shlex
        with tempfile.TemporaryDirectory() as tmp:
            snapshot, artifact = Path(tmp) / 'snapshot.json', Path(tmp) / 'artifact.json'
            snapshot.write_text('{}')
            artifact.write_text('{}')
            common = ['--snapshot-file', str(snapshot), '--playcall-artifact', str(artifact), '--out', 'out.json']
            with patch.object(batch, 'run_batch') as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    batch.main(common + ['--ablation-restore-sack-mass'])
                run.assert_not_called()
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--ablation-restore-sack-mass', '--expected-stream-root-sha256', 'a' * 64])
            args = run.call_args.args[0]
            self.assertEqual(args.rng_protocol, 'v2')
            replay = shlex.split(batch._reproduction_command(args, 7))
            self.assertIn('--ablation-restore-sack-mass', replay)
            self.assertNotIn('restore_sack_mass', replay)
            self.assertIn('--expected-stream-root-sha256', replay)
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--no-slc-blocker-fixes', '--ablation-restore-sack-mass',
                                     '--expected-stream-root-sha256', 'a' * 64])
            replay = shlex.split(batch._reproduction_command(run.call_args.args[0], 7))
            self.assertIn('--no-slc-blocker-fixes', replay)
            with patch.object(batch, 'run_batch') as run:
                batch.main(common + ['--rng-protocol', 'v1'])
            replay = shlex.split(batch._reproduction_command(run.call_args.args[0], 7))
            self.assertIn('--rng-protocol=v1', replay)

    def test_batch_cli_accepts_an_explicit_noncontiguous_seed_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / 'snapshot.json'
            seeds = Path(tmp) / 'seeds.json'
            snapshot.write_text('{}')
            seeds.write_text('{"seeds": [344, 196, 9]}')
            with patch.object(batch, 'run_batch') as run_batch:
                batch.main(['--snapshot-file', str(snapshot), '--seed-list-file', str(seeds),
                            '--out', str(Path(tmp) / 'out.json')])

        args = run_batch.call_args.args[0]
        self.assertEqual(args.seed_ids, (9, 196, 344))
        self.assertEqual(args.seed_start, 9)
        self.assertEqual(args.games, 3)
        self.assertEqual(args.seed_selection_manifest['kind'], 'explicit_seed_list')

    def test_batch_receiver_only_flag_is_opt_in_and_requires_player_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / 'snapshot.json'
            artifact = Path(tmp) / 'artifact.json'
            snapshot.write_text('{}')
            artifact.write_text('{}')
            common = ['--snapshot-file', str(snapshot), '--games', '1', '--seed-start', '1', '--out', 'out.json',
                      '--playcall-artifact', str(artifact)]
            with patch.object(batch, 'run_batch') as run_batch:
                batch.main(common + ['--playcall-player-outcomes', '--playcall-player-outcomes-receiver-only'])
            self.assertTrue(run_batch.call_args.args[0].playcall_player_outcomes_receiver_only)

            with patch.object(batch, 'run_batch') as run_batch:
                with self.assertRaises(SystemExit):
                    batch.main(common + ['--playcall-player-outcomes-receiver-only'])
            run_batch.assert_not_called()

    def test_player_template_keeps_full_depth_backup_roles(self):
        snapshot = {
            'rosters': {
                'home': {'team': 'SEA', 'players': [
                    {'gsis_id': 'sea-rb1', 'player_name': 'RB One', 'pos_abb': 'RB', 'pos_rank': 1,
                     'group': '3WR 1TE', 'starter': True},
                    {'gsis_id': 'sea-rb2', 'player_name': 'RB Two', 'pos_abb': 'RB', 'pos_rank': 2,
                     'group': '3WR 1TE', 'starter': False},
                    {'gsis_id': 'sea-rb1', 'player_name': 'RB One', 'pos_abb': 'KR', 'pos_rank': 1,
                     'group': 'Special Teams', 'starter': False},
                ]},
                'away': {'team': 'KC', 'players': []},
            },
        }
        players = batch._player_template(snapshot)
        self.assertFalse(players['sea-rb2']['starter'])
        self.assertEqual(players['sea-rb2']['position'], 'RB')
        self.assertEqual(players['sea-rb1']['position'], 'RB')
        self.assertEqual(len(players['sea-rb1']['roster_roles']), 2)
        self.assertEqual(len(players), 2)

    def test_player_template_labels_legacy_depth_chart_roles_without_inventing_a_group(self):
        snapshot = {'rosters': {
            'home': {'team': 'SF', 'players': [{'gsis_id': 'sf-qb', 'player_name': 'QB',
                                                  'pos_abb': 'QB', 'pos_rank': 1}]},
            'away': {'team': 'WSH', 'players': []},
        }}
        players = batch._player_template(snapshot)
        self.assertEqual(players['sf-qb']['roster_roles'][0]['group'], 'unclassified')
        self.assertTrue(players['sf-qb']['starter'])

    def test_all_seeds_are_retained_and_ties_are_in_regulation_distribution(self):
        rows = [
            {'seed': 1, 'status': 'complete_regulation', 'valid_full_game': True, 'complete_game': True,
             'regulation_end_reached': True, 'tied_at_regulation_end': False, 'home_points': 10, 'away_points': 7},
            {'seed': 2, 'status': 'complete_regulation', 'valid_full_game': True, 'complete_game': True,
             'regulation_end_reached': True, 'tied_at_regulation_end': False, 'home_points': 7, 'away_points': 10},
            {'seed': 3, 'status': 'blocked', 'blocker': 'overtime_not_modelled', 'valid_full_game': False,
             'complete_game': False, 'regulation_end_reached': True, 'tied_at_regulation_end': True,
             'home_points': 14, 'away_points': 14},
            {'seed': 4, 'status': 'blocked', 'blocker': 'thin_pool_cell', 'valid_full_game': False,
             'complete_game': False, 'regulation_end_reached': False, 'tied_at_regulation_end': False,
             'home_points': 3, 'away_points': 3},
        ]
        report = pregame_batch.summarize_outcomes(rows, 4, home_market_margin=0, market_total=17)
        self.assertEqual(report['requested_games'], 4)
        self.assertEqual(len(report['outcomes']), 4)
        self.assertEqual(report['valid_full_games'], 2)
        self.assertEqual(report['tied_at_regulation_end'], 1)
        self.assertEqual(report['blocked_before_regulation_end'], 1)
        self.assertEqual(report['valid_full_game_distribution']['scores']['home']['mean'], 8.5)
        self.assertEqual(report['valid_full_game_distribution']['home_minus_away']['mean'], 0)
        self.assertEqual(report['regulation_end_reached_distribution']['sample_games'], 3)
        self.assertAlmostEqual(report['regulation_end_reached_distribution']['win_probability']['tie'], 1 / 3, places=4)
        self.assertEqual(report['blocker_counts'], {'overtime_not_modelled': 1, 'thin_pool_cell': 1})

    def test_market_pushes_and_missing_valid_samples_are_explicit(self):
        rows = [
            {'seed': 10, 'status': 'complete_regulation', 'valid_full_game': True, 'complete_game': True,
             'regulation_end_reached': True, 'tied_at_regulation_end': False, 'home_points': 20, 'away_points': 17},
            {'seed': 11, 'status': 'complete_regulation', 'valid_full_game': True, 'complete_game': True,
             'regulation_end_reached': True, 'tied_at_regulation_end': False, 'home_points': 20, 'away_points': 17},
        ]
        report = pregame_batch.summarize_outcomes(rows, 2, home_market_margin=3, market_total=37)
        settlement = report['valid_full_game_distribution']['market_settlement']
        self.assertEqual(settlement['spread_push_probability'], 1)
        self.assertEqual(settlement['total_push_probability'], 1)
        self.assertEqual(report['valid_full_game_distribution']['most_frequent_exact_score']['probability'], 1)

        blocked = [{'seed': 4, 'status': 'blocked', 'blocker': 'missing_pool', 'valid_full_game': False,
                    'complete_game': False, 'regulation_end_reached': False,
                    'tied_at_regulation_end': False, 'home_points': 0, 'away_points': 0}]
        report = pregame_batch.summarize_outcomes(blocked, 1)
        self.assertEqual(report['valid_full_game_distribution']['sample_games'], 0)
        self.assertEqual(report['valid_full_game_distribution']['scores'], None)

    def test_refuses_missing_or_duplicate_seed_rows(self):
        with self.assertRaisesRegex(ValueError, 'explicit seed outcomes'):
            pregame_batch.summarize_outcomes([], 1)
        with self.assertRaisesRegex(ValueError, 'unique integer seed'):
            pregame_batch.summarize_outcomes([{'seed': 3}, {'seed': 3}], 2)

    def test_regulation_tie_is_not_misreported_as_a_partial_game(self):
        result = batch._record_outcome(12, {
            'status': 'blocked', 'blocker': 'overtime_not_modelled', 'tied': True,
            'regulation_end_reached': False, 'final_quarter': 4, 'final_clock_seconds': 0,
            'complete_game': False, 'valid_full_game': False, 'points': {'A': 24, 'B': 24},
        })
        self.assertTrue(result['regulation_end_reached'])
        self.assertTrue(result['tied_at_regulation_end'])
        self.assertIsNone(result['final_tie'])
        self.assertEqual(result['score_scope'], 'regulation_end_only')

    def test_overtime_final_tie_is_not_misclassified_as_a_regulation_tie(self):
        result = batch._record_outcome(13, {
            'status': 'complete_overtime', 'blocker': None, 'tied': True,
            'regulation_end_reached': True, 'final_quarter': 5, 'final_clock_seconds': 0,
            'complete_game': True, 'valid_full_game': True, 'points': {'A': 24, 'B': 24},
        })

        self.assertFalse(result['tied_at_regulation_end'])
        self.assertTrue(result['final_tie'])
        report = pregame_batch.summarize_outcomes([result], 1)
        self.assertEqual(report['valid_full_games'], 1)
        self.assertEqual(report['tied_at_regulation_end'], 0)
        self.assertEqual(report['final_ties'], 1)

    def test_v1_lock_after_the_simulation_cutoff_is_exploratory(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'locks.db'
            con = sqlite3.connect(db)
            con.executescript('''
                CREATE TABLE game_projections (run_id TEXT, model_version TEXT, proj_home REAL, proj_away REAL,
                    proj_margin REAL, proj_total REAL, p_home_win REAL, locked_at TEXT, home TEXT, away TEXT,
                    season INTEGER, week INTEGER, league TEXT, game_id TEXT, locked INTEGER);
                CREATE TABLE model_runs (run_id TEXT, status TEXT, model TEXT, started_at TEXT, params_json TEXT);
                CREATE TABLE nfl_schedule_versions (game_id TEXT, season INTEGER, game_type TEXT, week INTEGER,
                    gameday TEXT, gametime TEXT, away_team TEXT, home_team TEXT, location TEXT, source TEXT,
                    observed_at TEXT);
            ''')
            con.execute('INSERT INTO game_projections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        ('r1', 'nfl-v1 frozen', 21.0, 17.0, 4.0, 38.0, 0.61,
                         '2025-10-11T12:00:00Z', 'A', 'B', 2025, 5, 'nfl', '2025_05_A_B', 1))
            con.execute('INSERT INTO model_runs VALUES (?, ?, ?, ?, ?)',
                        ('r1', 'ok', 'nfl-ratings-v1', '2025-10-11T11:59:00Z', '{}'))
            con.execute('INSERT INTO nfl_schedule_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        ('2025_05_A_B', 2025, 'REG', 5, '2025-10-11', '12:00', 'B', 'A', 'Home',
                         'test fixture', '2025-10-10 10:00:00'))
            con.commit()
            con.close()

            snapshot = {'as_of': '2025-10-11T11:00:00Z', 'schedule': {
                'game_id': '2025_05_A_B', 'season': 2025, 'week': 5, 'game_type': 'REG',
                'home_team': 'A', 'away_team': 'B',
                'scheduled_kickoff_utc': '2025-10-11T16:00:00Z'}}
            later = batch._baseline_v1(str(db), snapshot)
            self.assertEqual(later['status'], 'exploratory_later_lock')
            self.assertFalse(later['comparable_at_snapshot_cutoff'])
            self.assertGreater(later['snapshot_cutoff_offset_seconds'], 0)

            snapshot['as_of'] = '2025-10-11T12:00:00Z'
            aligned = batch._baseline_v1(str(db), snapshot)
            self.assertEqual(aligned['status'], 'available')
            self.assertTrue(aligned['comparable_at_snapshot_cutoff'])
            self.assertIsNone(aligned['win_probability_sigma_points'])
            self.assertEqual(aligned['stored_parameters_status'], 'sigma_unavailable_or_invalid')
            for malformed in ('not-json', '[]', 'null', '{"sigma": "bad"}', '{"sigma": -1}'):
                with sqlite3.connect(db) as con:
                    con.execute('UPDATE model_runs SET params_json=?', (malformed,))
                result = batch._baseline_v1(str(db), snapshot)
                self.assertIsNone(result['win_probability_sigma_points'])
                self.assertEqual(result['projected_home_points'], 21.0)

    def test_participation_fallback_counters_reach_execution_summary(self):
        result = batch._execution_verification([{'playcall': {'lineup': {
            'AAA': {'field_status': {'call_cell_missing': 2}}}}}], {'enabled_layers': {}, 'layers': {}})
        self.assertEqual(result['fallback_events']['participation_field:call_cell_missing'], 2)

    def test_enabled_layers_without_runtime_counters_fail_closed(self):
        manifest = {'enabled_layers': {'new_layer': True}, 'layers': {}}

        with self.assertRaisesRegex(RuntimeError, 'no runtime counter'):
            batch._execution_verification([], manifest)

    def test_disabled_layer_without_runtime_counter_does_not_block_report(self):
        manifest = {'enabled_layers': {'future_layer': False}, 'layers': {}}

        report = batch._execution_verification([], manifest)

        self.assertEqual(report['layers']['future_layer'], {
            'enabled': False, 'runtime_applications': 0, 'status': 'not_enabled'})

    def test_disabled_layer_with_runtime_applications_fails_closed(self):
        manifest = {'enabled_layers': {'fixed_player_target_carry_shares': False}, 'layers': {}}
        outcomes = [{'playcall': {'layer_execution': {'fixed_player_target_carry_shares': 1}}}]

        with self.assertRaisesRegex(RuntimeError, 'disabled SLC layers reported runtime applications'):
            batch._execution_verification(outcomes, manifest)

    def test_fixed_share_application_is_reported_as_executed_when_enabled(self):
        manifest = {'enabled_layers': {'fixed_player_target_carry_shares': True}, 'layers': {}}
        outcomes = [{'playcall': {'layer_execution': {'fixed_player_target_carry_shares': 1}}}]

        report = batch._execution_verification(outcomes, manifest)

        self.assertEqual(report['layers']['fixed_player_target_carry_shares'], {
            'enabled': True, 'runtime_applications': 1, 'status': 'executed'})

    def test_uses_latest_v1_lock_at_or_before_cutoff_when_a_later_lock_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'locks.db'
            con = sqlite3.connect(db)
            con.executescript('''
                CREATE TABLE game_projections (run_id TEXT, model_version TEXT, proj_home REAL, proj_away REAL,
                    proj_margin REAL, proj_total REAL, p_home_win REAL, locked_at TEXT, home TEXT, away TEXT,
                    season INTEGER, week INTEGER, league TEXT, game_id TEXT, locked INTEGER);
                CREATE TABLE model_runs (run_id TEXT, status TEXT, model TEXT, started_at TEXT, params_json TEXT);
                CREATE TABLE nfl_schedule_versions (game_id TEXT, season INTEGER, game_type TEXT, week INTEGER,
                    gameday TEXT, gametime TEXT, away_team TEXT, home_team TEXT, location TEXT, source TEXT,
                    observed_at TEXT);
            ''')
            for run_id, locked_at, home_points in (
                    ('r-before', '2025-10-11T10:00:00Z', 21.0),
                    ('r-after', '2025-10-11T12:00:00Z', 25.0)):
                con.execute('INSERT INTO game_projections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                            (run_id, 'nfl-v1 frozen', home_points, 17.0, home_points - 17.0,
                             home_points + 17.0, 0.61, locked_at, 'A', 'B', 2025, 5, 'nfl',
                             '2025_05_A_B', 1))
                con.execute('INSERT INTO model_runs VALUES (?, ?, ?, ?, ?)',
                            (run_id, 'ok', 'nfl-ratings-v1', locked_at, '{}'))
            con.execute('INSERT INTO nfl_schedule_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        ('2025_05_A_B', 2025, 'REG', 5, '2025-10-11', '12:00', 'B', 'A', 'Home',
                         'test fixture', '2025-10-10 10:00:00'))
            con.commit()
            con.close()

            snapshot = {'as_of': '2025-10-11T11:00:00Z', 'schedule': {
                'game_id': '2025_05_A_B', 'season': 2025, 'week': 5, 'game_type': 'REG',
                'home_team': 'A', 'away_team': 'B',
                'scheduled_kickoff_utc': '2025-10-11T16:00:00Z'}}
            result = batch._baseline_v1(str(db), snapshot)
            self.assertEqual(result['status'], 'available')
            self.assertEqual(result['run_id'], 'r-before')
            self.assertEqual(result['projected_home_points'], 21.0)

    def test_hash_pinned_schedule_timestamp_allows_exploratory_later_lock_report_without_history_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'locks.db'
            con = sqlite3.connect(db)
            con.executescript('''
                CREATE TABLE game_projections (run_id TEXT, model_version TEXT, proj_home REAL, proj_away REAL,
                    proj_margin REAL, proj_total REAL, p_home_win REAL, locked_at TEXT, home TEXT, away TEXT,
                    season INTEGER, week INTEGER, league TEXT, game_id TEXT, locked INTEGER);
                CREATE TABLE model_runs (run_id TEXT, status TEXT, model TEXT, started_at TEXT, params_json TEXT);
            ''')
            con.execute('INSERT INTO game_projections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        ('r1', 'nfl-v1 frozen', 21.0, 17.0, 4.0, 38.0, 0.61,
                         '2025-10-11T12:00:00Z', 'A', 'B', 2025, 5, 'nfl', '2025_05_A_B', 1))
            con.execute('INSERT INTO model_runs VALUES (?, ?, ?, ?, ?)',
                        ('r1', 'ok', 'nfl-ratings-v1', '2025-10-11T12:00:00Z', '{}'))
            con.commit()
            con.close()

            snapshot = {'as_of': '2025-10-11T11:00:00Z', 'schedule': {
                'game_id': '2025_05_A_B', 'season': 2025, 'week': 5, 'game_type': 'REG',
                'home_team': 'A', 'away_team': 'B', 'location': 'Home', 'gameday': '2025-10-11',
                'ingested_at': '2025-10-10 10:00:00', 'scheduled_kickoff_utc': '2025-10-11T16:00:00Z'}}
            result = batch._baseline_v1(str(db), snapshot)
            self.assertEqual(result['status'], 'exploratory_later_lock')
            self.assertEqual(result['run_id'], 'r1')
            self.assertFalse(result['comparable_at_snapshot_cutoff'])
            self.assertTrue(result['schedule_provenance']['verified'])
            self.assertEqual(result['schedule_provenance']['source'], 'hash_pinned_snapshot_schedule_version')

    def test_pre_cutoff_v1_lock_is_retained_as_exploratory_when_schedule_version_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'locks.db'
            con = sqlite3.connect(db)
            con.executescript('''
                CREATE TABLE game_projections (run_id TEXT, model_version TEXT, proj_home REAL, proj_away REAL,
                    proj_margin REAL, proj_total REAL, p_home_win REAL, locked_at TEXT, home TEXT, away TEXT,
                    season INTEGER, week INTEGER, league TEXT, game_id TEXT, locked INTEGER);
                CREATE TABLE model_runs (run_id TEXT, status TEXT, model TEXT, started_at TEXT, params_json TEXT);
            ''')
            con.execute('INSERT INTO game_projections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        ('r1', 'nfl-v1 frozen', 21.0, 17.0, 4.0, 38.0, 0.61,
                         '2025-10-11T10:00:00Z', 'A', 'B', 2025, 5, 'nfl', '2025_05_A_B', 1))
            con.execute('INSERT INTO model_runs VALUES (?, ?, ?, ?, ?)',
                        ('r1', 'ok', 'nfl-ratings-v1', '2025-10-11T10:00:00Z', '{}'))
            con.commit()
            con.close()

            snapshot = {'as_of': '2025-10-11T11:00:00Z', 'schedule': {
                'game_id': '2025_05_A_B', 'season': 2025, 'week': 5, 'game_type': 'REG',
                'home_team': 'A', 'away_team': 'B', 'location': 'Home', 'gameday': '2025-10-11',
                'ingested_at': '2025-10-26 10:00:01', 'scheduled_kickoff_utc': '2025-10-11T16:00:00Z'}}
            result = batch._baseline_v1(str(db), snapshot)
            self.assertEqual(result['status'], 'exploratory_schedule_unverified')
            self.assertEqual(result['run_id'], 'r1')
            self.assertFalse(result['comparable_at_snapshot_cutoff'])
            self.assertFalse(result['schedule_provenance']['verified'])
            self.assertLessEqual(result['snapshot_cutoff_offset_seconds'], 0)


class OvertimePreflight(unittest.TestCase):
    """A reference without its observed overtime inputs is refused before any seed runs, named by what is missing."""

    def reference(self, pool=(), try_table=None, choice=None):
        from types import SimpleNamespace
        return SimpleNamespace(overtime_pool=None if pool is None else list(pool),
                               overtime_try_p_two=try_table, overtime_p_kick=choice)

    def complete_try_table(self):
        return {label: 0.5 for _, _, label in batch.gs.TRY_MARGIN_BUCKETS}

    def test_a_complete_overtime_reference_passes(self):
        batch.require_overtime_reference(self.reference(pool=[{'outcome': 'run'}],
                                                        try_table=self.complete_try_table(), choice=0.3))

    def test_a_missing_drive_pool_is_refused_by_name(self):
        ref = self.reference(pool=None, try_table=self.complete_try_table(), choice=0.3)
        with self.assertRaisesRegex(batch.OvertimeReferenceMissing, 'overtime drive pool'):
            batch.require_overtime_reference(ref)

    def test_empty_pool_and_invalid_probabilities_are_refused(self):
        table = self.complete_try_table()
        for pool, tries, choice, reason in (
                ([], table, 0.3, 'overtime drive pool'),
                ([{}], {}, 0.3, 'overtime try table'),
                ([{}], {**table, '0': float('nan')}, 0.3, 'overtime try table'),
                ([{}], table, 1.1, 'overtime kick-or-receive model'),
                ([{}], table, True, 'overtime kick-or-receive model')):
            with self.subTest(reason=reason, choice=choice):
                with self.assertRaisesRegex(batch.OvertimeReferenceMissing, reason):
                    batch.require_overtime_reference(self.reference(pool, tries, choice))

    def test_every_missing_input_is_named(self):
        with self.assertRaisesRegex(batch.OvertimeReferenceMissing, 'overtime try table, overtime kick-or-receive model'):
            batch.require_overtime_reference(self.reference(pool=[{'outcome': 'run'}]))


if __name__ == '__main__':
    unittest.main()
