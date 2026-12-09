"""Per-matchup validation for the official-current slate: one failed club refuses only the matchups that need it."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import build_current_snapshots as b
import official_current_roster as ocr

GAMES = ['2026_13_ARI_DAL', '2026_13_KC_LA', '2026_13_BUF_NE']


class SlateManifest(unittest.TestCase):
    def test_one_refused_matchup_keeps_the_others_and_the_slate_is_incomplete(self):
        refusals = b.refusals_by_game(['2026_13_ARI_DAL: TEAM_ROSTER_REFUSED ARI: Timeout'])
        slate = b.slate_manifest(GAMES, ['2026_13_KC_LA', '2026_13_BUF_NE'], refusals)
        self.assertFalse(slate['complete'])
        self.assertEqual((slate['requested'], slate['built'], slate['refused']), (3, 2, 1))
        status = {g['game_id']: g for g in slate['games']}
        self.assertEqual(status['2026_13_KC_LA']['status'], 'BUILT')
        self.assertEqual(status['2026_13_ARI_DAL']['status'], 'REFUSED')
        self.assertIn('TEAM_ROSTER_REFUSED ARI', status['2026_13_ARI_DAL']['reason'])

    def test_every_matchup_built_is_complete(self):
        slate = b.slate_manifest(GAMES, GAMES, {})
        self.assertTrue(slate['complete'])
        self.assertEqual(slate['refused'], 0)

    def test_shared_dependency_failure_refuses_every_matchup_and_is_never_complete(self):
        refusals = {g: ['SHARED_DEPENDENCY_FAILED: depth chart download'] for g in GAMES}
        slate = b.slate_manifest(GAMES, [], refusals)
        self.assertFalse(slate['complete'])
        self.assertEqual(slate['built'], 0)
        self.assertTrue(all(g['status'] == 'REFUSED' for g in slate['games']))

    def test_a_refused_matchup_with_no_reason_is_still_reported(self):
        slate = b.slate_manifest(GAMES, GAMES[:1], {})
        missing = [g for g in slate['games'] if g['game_id'] == GAMES[1]][0]
        self.assertEqual(missing['status'], 'REFUSED')
        self.assertEqual(missing['reason'], 'no snapshot was produced')

    def test_empty_request_is_never_complete(self):
        self.assertFalse(b.slate_manifest([], [], {})['complete'])


class RetryOnlyBlocked(unittest.TestCase):
    def test_retry_selects_only_refused_matchups(self):
        slate = b.slate_manifest(GAMES, ['2026_13_KC_LA'], {'2026_13_ARI_DAL': ['TEAM_ROSTER_REFUSED ARI: x']})
        self.assertEqual(b.retry_games(slate), ['2026_13_ARI_DAL', '2026_13_BUF_NE'])

    def test_refusal_lines_group_by_their_game_id(self):
        grouped = b.refusals_by_game(['2026_13_KC_LA: a: b', '2026_13_KC_LA: c', 'no game id here'])
        self.assertEqual(grouped, {'2026_13_KC_LA': ['a: b', 'c']})


class OneFailedClub(unittest.TestCase):
    def test_capture_records_the_failed_club_and_keeps_the_others(self):
        from datetime import datetime, timezone

        class Fetch:
            def fetch_text(self, url, retry=False):
                if 'dallas' in url:
                    raise TimeoutError('club site timed out')
                return '<html></html>'

        sites = {'ARIZONA CARDINALS': 'https://ari.example', 'DALLAS COWBOYS': 'https://dallas.example'}
        codes = {'ARI': 'ARIZONA CARDINALS', 'DAL': 'DALLAS COWBOYS'}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'picks.db'
            sqlite3.connect(db).close()
            sources = Path(tmp) / 'sources'
            sources.mkdir()
            stamp = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
            with mock.patch.object(ocr, 'TEAM_SITES', sites), \
                 mock.patch.object(ocr, 'parse_roster', lambda page: []), \
                 mock.patch.object(ocr, 'resolve_identities', lambda rows, con, club, register=None, overrides=None: []), \
                 mock.patch.object(ocr.nfl_team_codes, 'to_db', lambda t: codes.get(t, t)):
                rows, captures = ocr.capture(db, ['ARI', 'DAL'], 13, sources, stamp, Fetch(),
                                             clock=lambda: stamp)
        self.assertIn('error', captures['DAL'])
        self.assertIn('TimeoutError', captures['DAL']['error'])
        self.assertNotIn('error', captures['ARI'])
        self.assertEqual(rows, [])

    def test_attach_refuses_a_matchup_whose_club_failed(self):
        snapshot = {'rosters': {'away': {'team': 'ARI'}, 'home': {'team': 'DAL'}}, 'schedule': {'week': 13}}
        captures = {'ARI': {'url': 'u', 'error': 'TimeoutError: club site timed out'},
                    'DAL': {'url': 'u', 'fetched_utc': '2026-12-02T20:00:00Z', 'path': '/x', 'sha256': 'x',
                            'players': []}}
        with self.assertRaisesRegex(ValueError, 'TEAM_ROSTER_REFUSED ARI'):
            ocr.attach(snapshot, captures, '2026-12-03T18:00:00Z')

    def test_attach_refuses_a_club_that_was_never_captured(self):
        snapshot = {'rosters': {'away': {'team': 'ARI'}, 'home': {'team': 'DAL'}}, 'schedule': {'week': 13}}
        with self.assertRaisesRegex(ValueError, 'TEAM_ROSTER_NOT_CAPTURED ARI'):
            ocr.attach(snapshot, {}, '2026-12-03T18:00:00Z')



class BuilderFailureIsolation(unittest.TestCase):
    def test_main_keeps_success_after_kicker_and_output_failures(self):
        from contextlib import ExitStack
        from datetime import datetime, timedelta, timezone

        kickoff = datetime.now(timezone.utc) + timedelta(days=1)
        schedule = {
            game: [(None, {'away_team': game.split('_')[2], 'home_team': game.split('_')[3],
                           'gameday': kickoff.date().isoformat(), 'espn': 'fixture'})]
            for game in GAMES
        }

        def download(url, path):
            path.write_bytes(b'fixture')
            return 'fixture-sha'

        def build(db, game, cutoff, **kwargs):
            return {'schedule': {'game_id': game, 'scheduled_kickoff_utc': kickoff.isoformat()},
                    'rosters': {side: {'snapshot_at': cutoff} for side in ('away', 'home')},
                    'roster_resolution': {'content_hash': 'fixture-resolution'},
                    'snapshot_sha256': 'fixture-snapshot'}

        def kickers(args, games, *other, **kwargs):
            if GAMES[0] in games:
                raise ValueError('KICKER_ROWS_REFUSED: ARI')
            (args.out / kwargs.get('filename', 'kicker-table.json')).write_text('{}')

        def write(snap, streaks, path):
            if snap['schedule']['game_id'] == GAMES[2]:
                raise OSError('fixture serialization failure')
            path.write_text(json.dumps(snap))
            return snap

        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            db = Path(tmp) / 'db.sqlite'
            sqlite3.connect(db).close()
            out = Path(tmp) / 'out'
            stack.enter_context(mock.patch('runtime_provenance.enforce'))
            for target, kwargs in (
                ('download', {'side_effect': download}),
                ('schedule_rows', {'return_value': schedule}),
                ('capture_membership_inputs', {'return_value': ([], {}, {})}),
                ('current_depth_by_team', {'return_value': {}}),
                ('attach_observed_elevations', {}),
                ('attach_espn_roster_statuses', {'side_effect': AssertionError('ESPN membership overlay')}),
                ('resolve_market_qbs', {'return_value': {}}),
                ('qb_sets', {'return_value': {}}),
                ('write_kicker_table', {'side_effect': kickers}),
                ('write_runner_file', {'side_effect': write}),
            ):
                stack.enter_context(mock.patch.object(b, target, **kwargs))
            stack.enter_context(mock.patch.object(b.official_weekly_injury_report, 'fetch', return_value={'available_utc': kickoff.isoformat()}))
            stack.enter_context(mock.patch.object(b.official_weekly_injury_report, 'apply'))
            stack.enter_context(mock.patch.object(b.oracle, 'scoreboard_kickoff', return_value=(kickoff, 'fixture')))
            stack.enter_context(mock.patch.object(b.oracle, 'rotowire_injury_report', return_value=(
                {'players': [{'published_utc': kickoff.isoformat()}], 'listed': 1, 'obsolete': []}, [])))
            stack.enter_context(mock.patch.object(b.oracle, 'check_captured_schedule'))
            stack.enter_context(mock.patch.object(b.oracle, 'finalize_model_snapshot', side_effect=lambda snap, qbs: snap))
            stack.enter_context(mock.patch.object(b.oracle, 'build_streaks', return_value=({}, [])))
            stack.enter_context(mock.patch.object(b.pregame_snapshot, 'build', side_effect=build))
            stack.enter_context(mock.patch.object(b.pregame_snapshot, 'input_provenance', return_value={'unverified': []}))
            stack.enter_context(mock.patch.object(ocr, 'attach'))
            stack.enter_context(mock.patch.object(b.roster_preflight, 'check', return_value=([], {})))
            stack.enter_context(mock.patch.object(b.roster_preflight, 'render', return_value='fixture'))
            stack.enter_context(mock.patch.object(b.roster_preflight, 'failed', return_value=[]))
            with self.assertRaisesRegex(SystemExit, 'SLATE_INCOMPLETE'):
                b.main(['--db', str(db), '--week', '13', '--out', str(out),
                        '--membership-source', 'official-current', '--games', *GAMES])
            manifest = json.loads((out / 'manifest.json').read_text())
            slate = json.loads((out / 'slate_manifest.json').read_text())
            self.assertEqual([g['game_id'] for g in manifest['games']], [GAMES[0], GAMES[1]])
            self.assertTrue((out / (GAMES[1] + '.json')).is_file())
            self.assertEqual((slate['built'], slate['refused']), (2, 1))
            self.assertFalse(list(out.glob('*kicker-table.json')))
            self.assertIn('OUTPUT_REFUSED', slate['games'][2]['reason'])
            self.assertFalse(slate['complete'])


if __name__ == '__main__':
    unittest.main()


class ParserFixes(unittest.TestCase):
    def test_combined_club_positions_match_a_stored_group_they_list(self):
        self.assertTrue(ocr._position_ok('OT', 'T/G'))
        self.assertTrue(ocr._position_ok('C', 'G/C'))
        self.assertTrue(ocr._position_ok('G', 'C/G'))
        self.assertFalse(ocr._position_ok('DE', 'C/G'))

    def test_a_position_that_names_no_known_group_never_matches(self):
        self.assertFalse(ocr._position_ok('OT', 'XX'))
        self.assertFalse(ocr._position_ok('', 'OT'))

    def test_waived_no_recall_section_is_known_and_off_the_roster(self):
        self.assertEqual(ocr.SECTIONS['waivers/no recall'], 'CUT')

    def test_eighteen_practice_squad_players_are_accepted(self):
        def row(section, i):
            return f'<tr><td>P{i}</td><td>{i}</td><td>OT</td><td></td><td></td><td></td><td></td><td></td></tr>'
        head = '<tr><th>Player</th><th>#</th><th>Pos</th><th>Ht</th><th>Wt</th><th>Age</th><th>Exp</th><th>College</th></tr>'
        active = ''.join(row('active', i) for i in range(53))
        dev = ''.join(row('dev', i) for i in range(100, 118))
        page = (f'<h2>Active</h2><table>{head}{active}</table>'
                f'<h2>Practice Squad</h2><table>{head}{dev}</table>')
        rows = ocr.parse_roster(page)
        self.assertEqual(sum(1 for r in rows if r['status'] == 'DEV'), 18)


class RegisterMatch(unittest.TestCase):
    def _register(self):
        import pandas as pd
        return pd.DataFrame([
            {'gsis_id': '00-0039324', 'display_name': 'Christian Roland-Wallace', 'first_name': 'Christian',
             'last_name': 'Roland-Wallace', 'common_first_name': 'Christian', 'football_name': 'Christian',
             'position': 'CB', 'latest_team': 'KC'},
            {'gsis_id': '00-0041256', 'display_name': 'Jack Pyburn', 'first_name': 'Jack', 'last_name': 'Pyburn',
             'common_first_name': 'Jack', 'football_name': 'Jack', 'position': 'DE', 'latest_team': 'KC'},
            {'gsis_id': '00-0036159', 'display_name': 'Joshua Uche', 'first_name': 'Joshua', 'last_name': 'Uche',
             'common_first_name': 'Joshua', 'football_name': 'Joshua', 'position': 'LB', 'latest_team': 'MIA'},
            {'gsis_id': '00-0036378', 'display_name': 'Michael Danna', 'first_name': 'Michael', 'last_name': 'Danna',
             'common_first_name': 'Michael', 'football_name': 'Michael', 'position': 'LB', 'latest_team': 'BUF'},
            {'gsis_id': '00-0041000', 'display_name': 'Sam Smith', 'first_name': 'Sam', 'last_name': 'Smith',
             'common_first_name': 'Sam', 'football_name': 'Sam', 'position': 'WR', 'latest_team': 'KC'},
            {'gsis_id': '00-0041001', 'display_name': 'Sam Smith', 'first_name': 'Sam', 'last_name': 'Smith',
             'common_first_name': 'Sam', 'football_name': 'Sam', 'position': 'WR', 'latest_team': 'KC'},
        ])

    def test_a_name_prefix_matches_the_one_register_player(self):
        self.assertEqual(ocr.register_gsis(self._register(), 'KC', 'Chris Roland-Wallace', 'CB'), '00-0039324')

    def test_a_nickname_in_the_crosswalk_matches_the_register(self):
        self.assertEqual(ocr.register_gsis(self._register(), 'BUF', 'Mike Danna', 'OLB'), '00-0036378')

    def test_an_edge_page_position_matches_a_linebacker_in_the_register(self):
        self.assertEqual(ocr.register_gsis(self._register(), 'MIA', 'Josh Uche', 'EDGE'), '00-0036159')

    def test_two_register_players_with_the_same_name_are_ambiguous(self):
        self.assertIsNone(ocr.register_gsis(self._register(), 'KC', 'Sam Smith', 'WR'))

    def test_no_register_means_no_match(self):
        self.assertIsNone(ocr.register_gsis(None, 'KC', 'Chris Roland-Wallace', 'CB'))

    def test_a_different_club_never_matches(self):
        self.assertIsNone(ocr.register_gsis(self._register(), 'DEN', 'Chris Roland-Wallace', 'CB'))


class RegisterPunctuation(unittest.TestCase):
    def test_initials_match_with_or_without_dots(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0039999', 'display_name': 'A.J. Epenesa', 'first_name': 'A.J.',
                             'last_name': 'Epenesa', 'common_first_name': 'A.J.', 'football_name': 'A.J.',
                             'position': 'LB', 'latest_team': 'PHI'}])
        self.assertEqual(ocr.register_gsis(reg, 'PHI', 'A.J. Epenesa', 'OLB'), '00-0039999')
        self.assertEqual(ocr.register_gsis(reg, 'PHI', 'AJ Epenesa', 'OLB'), '00-0039999')


class OwnerOverrides(unittest.TestCase):
    def setUp(self):
        import _core
        patcher = mock.patch.object(_core, '_resolve_player_for_ingest', lambda *a, **k: (None, None))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _con(self):
        con = sqlite3.connect(':memory:')
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT, "
                    "position TEXT, nfl_gsis_id TEXT)")
        con.execute("INSERT INTO players VALUES (5245,'Michael Danna','nfl','BUF','DE','00-0036378')")
        return con

    def test_the_shipped_override_file_loads(self):
        overrides = ocr.load_overrides()
        self.assertEqual(overrides[('CIN', 'T.J. Slaton Jr.')], '00-0036642')
        self.assertEqual(overrides[('NYG', 'C.J. Okoye')], '00-0039176')
        self.assertNotIn(('BUF', 'Mike Danna'), overrides)

    def test_an_override_resolves_an_alias_when_the_row_exists(self):
        con = self._con()
        row = {'name': 'Mike Danna', 'position': 'OLB', 'status': 'ACT', 'jersey': '1', 'status_description': 'active'}
        rows = ocr.resolve_identities([row], con, 'BUF', register=None,
                                      overrides={('BUF', 'Mike Danna'): '00-0036378'})
        self.assertEqual(rows[0]['gsis_id'], '00-0036378')
        self.assertEqual(rows[0]['identity_basis'], 'owner_confirmed_override')

    def test_an_override_without_a_stored_row_is_a_gap(self):
        con = self._con()
        row = {'name': 'Mike Danna', 'position': 'OLB', 'status': 'ACT', 'jersey': '1', 'status_description': 'active'}
        with self.assertRaisesRegex(ValueError, 'OFFICIAL_ROSTER_UNMATCHED'):
            ocr.resolve_identities([row], con, 'BUF', register=None,
                                   overrides={('BUF', 'Mike Danna'): '00-9999999'})

    def test_an_override_is_keyed_to_the_club(self):
        con = self._con()
        row = {'name': 'Mike Danna', 'position': 'OLB', 'status': 'ACT', 'jersey': '1', 'status_description': 'active'}
        with self.assertRaisesRegex(ValueError, 'OFFICIAL_ROSTER_UNMATCHED'):
            ocr.resolve_identities([row], con, 'MIA', register=None,
                                   overrides={('BUF', 'Mike Danna'): '00-0036378'})


class RegisterTeamCodes(unittest.TestCase):
    def test_the_rams_match_the_register_code_la(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0033868', 'display_name': 'Myles Garrett', 'first_name': 'Myles',
                             'last_name': 'Garrett', 'common_first_name': 'Myles', 'football_name': 'Myles',
                             'position': 'LB', 'latest_team': 'LA'}])
        self.assertEqual(ocr.register_gsis(reg, 'LAR', 'Myles Garrett', 'DE'), '00-0033868')

    def test_a_position_difference_does_not_block_a_unique_register_match(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0039061', 'display_name': 'Desjuan Johnson', 'first_name': 'Desjuan',
                             'last_name': 'Johnson', 'common_first_name': 'Desjuan', 'football_name': 'Desjuan',
                             'position': 'LB', 'latest_team': 'LA'}])
        self.assertEqual(ocr.register_gsis(reg, 'LAR', 'Desjuan Johnson', 'DT'), '00-0039061')


class NicknameCrosswalk(unittest.TestCase):
    def test_grouped_nicknames_match(self):
        self.assertTrue(ocr.same_first_name('Nate', 'Nathan'))
        self.assertTrue(ocr.same_first_name('Mike', 'Michael'))
        self.assertTrue(ocr.same_first_name('JuJu', 'Julius'))
        self.assertTrue(ocr.same_first_name('Chris', 'Christian'))
        self.assertTrue(ocr.same_first_name('Josh', 'Joshua'))

    def test_names_outside_a_group_do_not_match(self):
        self.assertFalse(ocr.same_first_name('Dan', 'Michael'))
        self.assertFalse(ocr.same_first_name('Nate', 'Nathaniel-Smith'))

    def test_a_register_nickname_match_needs_one_gsis(self):
        import pandas as pd
        reg = pd.DataFrame([
            {'gsis_id': '00-0036378', 'display_name': 'Michael Danna', 'first_name': 'Michael', 'last_name': 'Danna',
             'common_first_name': 'Michael', 'football_name': 'Michael', 'position': 'LB', 'latest_team': 'BUF'},
            {'gsis_id': '00-0039422', 'display_name': 'Nathan Thomas', 'first_name': 'Nathan', 'last_name': 'Thomas',
             'common_first_name': 'Nathan', 'football_name': 'Nathan', 'position': 'OT', 'latest_team': 'HOU'},
            {'gsis_id': '00-0000001', 'display_name': 'Nathan Thomas', 'first_name': 'Nathan', 'last_name': 'Thomas',
             'common_first_name': 'Nathan', 'football_name': 'Nathan', 'position': 'WR', 'latest_team': 'HOU'},
        ])
        self.assertEqual(ocr.register_gsis(reg, 'BUF', 'Mike Danna', 'OLB'), '00-0036378')
        self.assertIsNone(ocr.register_gsis(reg, 'HOU', 'Nate Thomas', 'OT'))


class MultiWordLastName(unittest.TestCase):
    def test_a_two_word_register_last_name_matches_the_page(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0040967', 'display_name': 'Jacob De Jesus', 'first_name': 'Jacob',
                             'last_name': 'De Jesus', 'common_first_name': 'Jacob', 'football_name': 'Jacob',
                             'position': 'WR', 'latest_team': 'SEA'}])
        self.assertEqual(ocr.register_gsis(reg, 'SEA', 'Jacob De Jesus', 'RB'), '00-0040967')


class EspnAliasLookup(unittest.TestCase):
    def test_an_alias_maps_an_extra_espn_id_to_the_owner_gsis(self):
        import espn_roster
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'picks.db'
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, league TEXT, espn_id TEXT, nfl_gsis_id TEXT)")
            con.execute("CREATE TABLE player_source_ids (source TEXT, league TEXT, source_player_key TEXT, player_id INTEGER)")
            con.execute("INSERT INTO players VALUES (1,'nfl','4038967','00-0036897')")
            con.execute("INSERT INTO players VALUES (2,'nfl','4568981','00-0036897')")
            con.execute("INSERT INTO player_source_ids VALUES ('espn','nfl','4568981',1)")
            con.execute("INSERT INTO players VALUES (3,'nfl',NULL,NULL)")
            con.execute("INSERT INTO player_source_ids VALUES ('espn','nfl','9999999',3)")
            con.commit(); con.close()
            import pandas as pd
            register = pd.DataFrame([
                {'gsis_id': '00-0036897', 'espn_id': '4038967'},
                {'gsis_id': '00-0036897', 'espn_id': None},
            ])
            mapping = espn_roster.gsis_by_espn_id(db, register=register)
        self.assertEqual(mapping['4038967'], '00-0036897')
        self.assertNotIn('4568981', mapping)
        self.assertNotIn('9999999', mapping)

    def test_an_alias_without_a_register_is_not_used(self):
        import espn_roster
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'picks.db'
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, league TEXT, espn_id TEXT, nfl_gsis_id TEXT)")
            con.execute("CREATE TABLE player_source_ids (source TEXT, league TEXT, source_player_key TEXT, player_id INTEGER)")
            con.execute("INSERT INTO players VALUES (1,'nfl','4568981','00-0036897')")
            con.execute("INSERT INTO player_source_ids VALUES ('espn','nfl','4038967',1)")
            con.commit(); con.close()
            self.assertEqual(espn_roster.gsis_by_espn_id(db), {})


class LastNameGroups(unittest.TestCase):
    def test_a_hyphenated_last_name_matches_its_short_form(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0099999', 'display_name': 'Maceo Beard-Aigret', 'first_name': 'Maceo',
                             'last_name': 'Beard-Aigret', 'common_first_name': 'Maceo', 'football_name': 'Maceo',
                             'position': 'SAF', 'latest_team': 'MIN'}])
        self.assertEqual(ocr.register_gsis(reg, 'MIN', 'Maceo Beard', 'S'), '00-0099999')


class IdentityAcceptance(unittest.TestCase):
    def _run(self, basis):
        import hashlib
        raw = b'<html>roster</html>'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'roster.html'
            path.write_bytes(raw)
            player = {'name': 'Mike Danna', 'position': 'OLB', 'status': 'ACT', 'jersey': '1',
                      'gsis_id': '00-0036378', 'identity_basis': basis}
            item = {'url': 'u', 'fetched_utc': '2026-12-02T20:00:00Z', 'path': str(path),
                    'sha256': hashlib.sha256(raw).hexdigest(), 'players': [player]}
            snapshot = {'schedule': {'week': 13}, 'rosters': {
                'away': {'team': 'BUF'}, 'home': {'team': 'NE'}}, 'evaluation': {}}
            captures = {'BUF': item, 'NE': dict(item, players=[dict(player)])}
            with mock.patch.object(ocr, 'parse_roster', lambda page: [{k: v for k, v in player.items() if k not in ('gsis_id', 'identity_basis')}]):
                return ocr.attach(snapshot, captures, '2026-12-03T18:00:00Z')

    def test_a_register_binding_is_verified(self):
        snap = self._run('nflverse_register')
        self.assertTrue(snap['evaluation'].get('verified', True))
        self.assertEqual(snap['evaluation']['official_current_evidence']['unaccepted_identities'], 0)

    def test_an_override_binding_is_verified(self):
        self.assertEqual(self._run('owner_confirmed_override')['evaluation']['official_current_evidence']['unaccepted_identities'], 0)

    def test_a_name_and_position_binding_stays_unverified(self):
        snap = self._run('name_and_position')
        self.assertFalse(snap['evaluation']['verified'])
        self.assertEqual(snap['evaluation']['official_current_evidence']['unaccepted_identities'], 2)


class SpineConfirmedByRegister(unittest.TestCase):
    def _run(self, register):
        import pandas as pd
        con = sqlite3.connect(':memory:')
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT, position TEXT, nfl_gsis_id TEXT)")
        con.execute("INSERT INTO players VALUES (5245,'Michael Danna','nfl','BUF','DE','00-0036378')")
        row = {'name': 'Mike Danna', 'position': 'DE', 'status': 'ACT', 'jersey': '1', 'status_description': 'active'}
        stub = lambda *a, **k: (5245, 'high')
        import _core
        with mock.patch.object(_core, '_resolve_player_for_ingest', stub):
            return ocr.resolve_identities([row], con, 'BUF', register=register)[0]

    def test_a_register_gsis_for_the_same_club_and_name_confirms_the_spine_match(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0036378', 'display_name': 'Michael Danna', 'first_name': 'Michael',
                             'last_name': 'Danna', 'common_first_name': 'Michael', 'football_name': 'Michael',
                             'position': 'LB', 'latest_team': 'BUF'}])
        self.assertEqual(self._run(reg)['identity_basis'], 'spine_confirmed_by_register')

    def test_without_a_register_the_spine_match_stays_spine(self):
        self.assertEqual(self._run(None)['identity_basis'], 'identity_spine:high')

    def test_a_register_for_another_club_also_confirms_the_same_gsis_and_name(self):
        import pandas as pd
        reg = pd.DataFrame([{'gsis_id': '00-0036378', 'display_name': 'Michael Danna', 'first_name': 'Michael',
                             'last_name': 'Danna', 'common_first_name': 'Michael', 'football_name': 'Michael',
                             'position': 'LB', 'latest_team': 'KC'}])
        self.assertEqual(self._run(reg)['identity_basis'], 'spine_confirmed_by_register')


class PasteNameVariants(unittest.TestCase):
    def _reg(self, display, first, last, pos, team, gsis='00-0000001'):
        import pandas as pd
        return pd.DataFrame([{'gsis_id': gsis, 'display_name': display, 'first_name': first, 'last_name': last,
                              'common_first_name': first, 'football_name': first, 'position': pos, 'latest_team': team}])

    def test_fred_matches_frederick(self):
        self.assertTrue(ocr.same_first_name('Fred', 'Frederick'))

    def test_dru_matches_andru(self):
        self.assertTrue(ocr.same_first_name('Dru', 'Andru'))

    def test_brandon_and_brendon_stay_apart(self):
        self.assertFalse(ocr.same_first_name('Brandon', 'Brendon'))

    def test_accents_fold_on_both_sides(self):
        reg = self._reg('Rakeem Nunez-Roches', 'Rakeem', 'Nunez-Roches', 'DT', 'TB')
        self.assertEqual(ocr.register_gsis(reg, 'TB', 'Rakeem Nuñez-Roches', 'DL'), '00-0000001')

    def test_a_hyphenated_register_last_name_matches_one_part(self):
        reg = self._reg('Maceo Beard-Aigret', 'Maceo', 'Beard-Aigret', 'SAF', 'MIN')
        self.assertEqual(ocr.register_gsis(reg, 'MIN', 'Maceo Beard', 'S'), '00-0000001')

    def test_a_confirmation_ignores_the_register_club(self):
        import _core
        reg = self._reg('Michael Danna', 'Michael', 'Danna', 'LB', 'KC', gsis='00-0036378')
        con = sqlite3.connect(':memory:'); con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT, position TEXT, nfl_gsis_id TEXT)")
        con.execute("INSERT INTO players VALUES (5245,'Michael Danna','nfl','BUF','DE','00-0036378')")
        row = {'name': 'Mike Danna', 'position': 'DE', 'status': 'ACT', 'jersey': '1', 'status_description': 'active'}
        with mock.patch.object(_core, '_resolve_player_for_ingest', lambda *a, **k: (5245, 'high')):
            out = ocr.resolve_identities([row], con, 'BUF', register=reg)[0]
        self.assertEqual(out['identity_basis'], 'spine_confirmed_by_register')


class OverrideBeatsSpine(unittest.TestCase):
    def test_a_confirmed_override_on_the_spine_gsis_is_verified(self):
        import _core
        con = sqlite3.connect(':memory:'); con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE players (id INTEGER PRIMARY KEY, name TEXT, league TEXT, team TEXT, position TEXT, nfl_gsis_id TEXT)")
        con.execute("INSERT INTO players VALUES (67006,'Maceo Beard-Aigret','nfl','MIN','DB','00-0040835')")
        row = {'name': 'Maceo Beard', 'position': 'S', 'status': 'DEV', 'jersey': '1', 'status_description': 'practice squad'}
        with mock.patch.object(_core, '_resolve_player_for_ingest', lambda *a, **k: (67006, 'high')):
            out = ocr.resolve_identities([row], con, 'MIN', register=None,
                                         overrides={('MIN', 'Maceo Beard'): '00-0040835'})[0]
        self.assertEqual(out['identity_basis'], 'owner_confirmed_override')



class SpineIsVerified(unittest.TestCase):
    def test_a_spine_only_match_is_verified(self):
        import hashlib
        raw = b'<html>roster</html>'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'roster.html'
            path.write_bytes(raw)
            player = {'name': 'Jevon Holland', 'position': 'S', 'status': 'ACT', 'jersey': '1', 'gsis_id': '00-0036998',
                      'identity_basis': 'identity_spine:high'}
            item = {'url': 'u', 'fetched_utc': '2026-12-02T20:00:00Z', 'path': str(path),
                    'sha256': hashlib.sha256(raw).hexdigest(), 'players': [player]}
            snapshot = {'schedule': {'week': 13}, 'rosters': {'away': {'team': 'NYG'}, 'home': {'team': 'SF'}}, 'evaluation': {}}
            with mock.patch.object(ocr, 'parse_roster', lambda page: [{k: v for k, v in player.items() if k not in ('gsis_id', 'identity_basis')}]):
                snap = ocr.attach(snapshot, {'NYG': item, 'SF': dict(item, players=[dict(player)])}, '2026-12-03T18:00:00Z')
        self.assertEqual(snap['evaluation']['official_current_evidence']['unaccepted_identities'], 0)

    def test_a_name_and_position_match_stays_unverified(self):
        import hashlib
        raw = b'<html>roster</html>'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'roster.html'
            path.write_bytes(raw)
            player = {'name': 'Josh Jones', 'position': 'G', 'status': 'ACT', 'jersey': '1', 'gsis_id': '00-0036363',
                      'identity_basis': 'name_and_position'}
            item = {'url': 'u', 'fetched_utc': '2026-12-02T20:00:00Z', 'path': str(path),
                    'sha256': hashlib.sha256(raw).hexdigest(), 'players': [player]}
            snapshot = {'schedule': {'week': 13}, 'rosters': {'away': {'team': 'SEA'}, 'home': {'team': 'DAL'}}, 'evaluation': {}}
            with mock.patch.object(ocr, 'parse_roster', lambda page: [{k: v for k, v in player.items() if k not in ('gsis_id', 'identity_basis')}]):
                snap = ocr.attach(snapshot, {'SEA': item, 'DAL': dict(item, players=[dict(player)])}, '2026-12-03T18:00:00Z')
        self.assertEqual(snap['evaluation']['official_current_evidence']['unaccepted_identities'], 2)
