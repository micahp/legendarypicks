"""Regression tests for persistent injury state and the sealed QB-market gate."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO / 'backend'), str(REPO)]
import oracle  # noqa: E402
import roster_preflight  # noqa: E402
import prop_identity  # noqa: E402
import importlib.util  # noqa: E402

V1_PREFLIGHT_PATH = HERE / 'models' / 'v1_complete' / 'scripts' / 'nfl_sequence' / 'roster_preflight.py'
_v1_spec = importlib.util.spec_from_file_location('v1_complete_roster_preflight', V1_PREFLIGHT_PATH)
v1_complete_roster_preflight = importlib.util.module_from_spec(_v1_spec)
_v1_spec.loader.exec_module(v1_complete_roster_preflight)


CUTOFF = '2026-12-13T20:54:56Z'
GAME_ID = '2026_14_NO_CAR'
NO_QB1, NO_QB2, CAR_QB1 = '00-0040743', '00-0035500', '00-0039011'


def market_snapshot(quotes):
    def player(gsis, name, pos, rank, team):
        return {'gsis_id': gsis, 'player_name': name, 'pos_abb': pos, 'pos_rank': rank,
                'team': team, 'snapshot_at': '2026-12-13T15:00:00Z'}

    def team(team, prefix, qb):
        players = [player(qb, f'{team} QB1', 'QB', 1, team),
                   player(NO_QB2 if team == 'NO' else f'{prefix}-QB2', f'{team} QB2', 'QB', 2, team),
                   player(f'{prefix}-RB', f'{team} RB', 'RB', 1, team),
                   player(f'{prefix}-WR1', f'{team} WR1', 'WR', 1, team),
                   player(f'{prefix}-WR2', f'{team} WR2', 'WR', 2, team),
                   player(f'{prefix}-TE', f'{team} TE', 'TE', 1, team),
                   player(f'{prefix}-PK', f'{team} K', 'PK', 1, team)]
        return {'team': team, 'snapshot_at': '2026-12-13T15:00:00Z', 'players': players,
                'membership': {'week': 14, 'players': [
                    {'gsis_id': p['gsis_id'], 'name': p['player_name'],
                     'position': p['pos_abb'], 'status': 'ACT'} for p in players]},
                'injury_report': {'players': [
                    {'gsis_id': qb, 'report_status': 'Questionable',
                     'published_utc': '2026-12-13T14:00:00Z'}], 'obsolete': []}}

    snap = {'as_of': CUTOFF, 'schedule': {'game_id': GAME_ID, 'week': 14,
            'away_team': 'NO', 'home_team': 'CAR', 'espn': '401873999'},
            'rosters': {'away': team('NO', 'NO', NO_QB1), 'home': team('CAR', 'CAR', CAR_QB1)},
            'market_qb_evidence': {'game_id': GAME_ID, 'as_of': CUTOFF,
                'expected_espn_event_id': '401873999', 'matched_espn_event_id': '401873999',
                'method': 'espn_event_id', 'prop_game_id': 88, 'quotes': quotes}}
    return snap


class MarketGate(unittest.TestCase):
    def quote(self, team, gsis, captured='2026-12-13T19:00:00Z'):
        return {'team': team, 'gsis_id': gsis, 'captured_at': captured}

    def test_only_a_different_current_qb_line_is_a_hard_failure(self):
        snap = market_snapshot([self.quote('NO', NO_QB2), self.quote('CAR', CAR_QB1)])
        for gate in (roster_preflight, v1_complete_roster_preflight):
            with self.subTest(gate=gate.__name__):
                rows, _ = gate.check(snap)
                row = next(r for r in rows if r[0] == 'NO resolved QB1 has a passing-yards prop')
                self.assertEqual(row[1], 'FAIL')
                self.assertIn('NO QB2', row[2])
                self.assertTrue(gate.failed(rows))

    def test_old_out_promotes_the_market_priced_backup(self):
        snap = market_snapshot([self.quote('NO', NO_QB2), self.quote('CAR', CAR_QB1)])
        snap['rosters']['away']['injury_report']['players'] = [{
            'gsis_id': NO_QB1, 'report_status': 'Out', 'rotowire_status': 'OUT',
            'published_utc': '2026-12-02T21:37:00Z', 'team': 'NO'
        }]
        for gate in (roster_preflight, v1_complete_roster_preflight):
            rows, resolved = gate.check(snap)
            self.assertEqual(gate.resolved_qb1(resolved['away']), NO_QB2)
            self.assertEqual(next(r[1] for r in rows
                                  if r[0] == 'NO resolved QB1 has a passing-yards prop'), 'PASS')
            self.assertFalse(gate.failed(rows))

    def test_no_qb_line_is_a_warning_but_resolved_qb_line_passes(self):
        snap = market_snapshot([self.quote('CAR', CAR_QB1)])
        for gate in (roster_preflight, v1_complete_roster_preflight):
            rows, _ = gate.check(snap)
            self.assertEqual(next(r[1] for r in rows if r[0] == 'NO resolved QB1 has a passing-yards prop'), 'WARN')
            self.assertFalse(gate.failed(rows))
        snap['market_qb_evidence']['quotes'].append(self.quote('NO', NO_QB1))
        for gate in (roster_preflight, v1_complete_roster_preflight):
            rows, _ = gate.check(snap)
            self.assertEqual(next(r[1] for r in rows if r[0] == 'NO resolved QB1 has a passing-yards prop'), 'PASS')

    def test_new_forecast_snapshots_without_sealed_market_evidence_fail(self):
        for evaluation_class in ('prospective_forecast', 'post_kickoff_finalized'):
            with self.subTest(evaluation_class=evaluation_class):
                snap = market_snapshot([])
                del snap['market_qb_evidence']
                snap['evaluation'] = {'class': evaluation_class}
                for gate in (roster_preflight, v1_complete_roster_preflight):
                    rows, _ = gate.check(snap)
                    self.assertTrue(any(r[0] == 'current QB market evidence available' and r[1] == 'FAIL'
                                        for r in rows))
                    self.assertTrue(gate.failed(rows))



class MarketQuoteFreshness(unittest.TestCase):
    CUTOFF = '2026-11-27T18:30:00Z'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'props.sqlite'
        with sqlite3.connect(self.db) as con:
            con.executescript('''
                CREATE TABLE prop_games (
                    id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT, away TEXT,
                    espn_event_id TEXT
                );
                CREATE TABLE props (game_id INTEGER, player_id INTEGER, market TEXT, captured_at TEXT);
                CREATE TABLE players (id INTEGER PRIMARY KEY, team TEXT, nfl_gsis_id TEXT);
                INSERT INTO prop_games VALUES
                    (88, 'nfl', '2026-11-27', 'Pittsburgh Steelers', 'Denver Broncos', '401873083');
                INSERT INTO players VALUES (1, 'DEN', '00-0039732');
                INSERT INTO players VALUES (2, 'PIT', '00-0034771');
                INSERT INTO props VALUES (88, 1, 'passing_yards', '2026-11-26T18:29:59Z');
                INSERT INTO props VALUES (88, 2, 'passing_yards', '2026-11-27T18:00:00Z');
            ''')

    def tearDown(self):
        self.temp.cleanup()

    def test_only_quotes_within_24_hours_are_current(self):
        evidence = prop_identity.resolve_market_qbs(
            self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', self.CUTOFF)
        self.assertEqual(prop_identity.priced_qbs(evidence), {'PIT': {'00-0034771'}})

    def test_stale_quote_in_sealed_evidence_is_ignored_as_not_current(self):
        evidence = prop_identity.resolve_market_qbs(
            self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', self.CUTOFF)
        evidence['quotes'].append({'team': 'DEN', 'gsis_id': '00-0039732',
                                   'captured_at': '2026-11-26T18:29:59Z'})
        snapshot = {'as_of': self.CUTOFF,
                    'schedule': {'game_id': '2026_12_DEN_PIT', 'espn': '401873083'},
                    'market_qb_evidence': evidence}
        self.assertEqual(prop_identity.validated_priced_qbs(snapshot), {'PIT': {'00-0034771'}})

    def test_quote_without_timezone_is_rejected(self):
        evidence = prop_identity.resolve_market_qbs(
            self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', self.CUTOFF)
        evidence['quotes'][0]['captured_at'] = '2026-11-27T18:00:00'
        snapshot = {'as_of': self.CUTOFF,
                    'schedule': {'game_id': '2026_12_DEN_PIT', 'espn': '401873083'},
                    'market_qb_evidence': evidence}
        with self.assertRaisesRegex(ValueError, 'QUOTE_TIMEZONE_MISSING'):
            prop_identity.validated_priced_qbs(snapshot)


class InjuryCarryForward(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'injuries.sqlite'
        with sqlite3.connect(self.db) as con:
            con.executescript('''
                CREATE TABLE players(id INTEGER PRIMARY KEY, nfl_gsis_id TEXT);
                CREATE TABLE player_source_ids(source_player_key TEXT, player_id INTEGER, source TEXT, league TEXT);
                CREATE TABLE nfl_player_news_updates(
                    rotowire_player_id INTEGER, player_id INTEGER, team TEXT, position TEXT,
                    first_name TEXT, last_name TEXT, injury_status TEXT, published_utc TEXT,
                    first_seen_utc TEXT
                );
                CREATE TABLE nfl_schedule(
                    game_id TEXT, season INTEGER, gameday TEXT, gametime TEXT,
                    home_team TEXT, away_team TEXT, game_type TEXT
                );
                CREATE TABLE player_game_availability(
                    league TEXT, season INTEGER, game_id TEXT, player_id INTEGER,
                    played INTEGER, built_at TEXT
                );
                INSERT INTO players VALUES (1, '00-0040743');
                INSERT INTO nfl_player_news_updates VALUES
                    (77, 1, 'NO', 'QB', 'Tyler', 'Shough', 'OUT',
                     '2026-12-02T21:37:00+00:00', '2026-12-02T21:37:00+00:00');
                INSERT INTO nfl_schedule VALUES
                    ('2026_01_NO_CAR', 2026, '2026-09-10', '20:20', 'CAR', 'NO', 'REG'),
                    ('2026_13_NO_CAR', 2026, '2026-12-06', '13:00', 'CAR', 'NO', 'REG'),
                    ('2026_14_NO_CAR', 2026, '2026-12-13', '13:00', 'CAR', 'NO', 'REG'),
                    ('2027_01_NO_CAR', 2027, '2027-09-10', '20:20', 'CAR', 'NO', 'REG'),
                    ('2027_02_NO_CAR', 2027, '2027-09-17', '20:20', 'CAR', 'NO', 'REG');
                INSERT INTO player_game_availability VALUES
                    ('nfl', 2026, '2026_14_NO_CAR', 1, 1, '2026-12-13T20:50:00+00:00');
                ALTER TABLE nfl_player_news_updates ADD COLUMN return_date TEXT;
            ''')

    def tearDown(self):
        self.temp.cleanup()

    def test_eleven_day_old_out_survives_and_target_game_cannot_clear_it(self):
        report, _ = oracle.rotowire_injury_report(
            self.db, datetime.fromisoformat(CUTOFF.replace('Z', '+00:00')),
            season=2026, target_game_id=GAME_ID)
        self.assertEqual([p['gsis_id'] for p in report['players']], [NO_QB1])
        self.assertEqual(report['players'][0]['report_status'], 'Out')
        self.assertIsNone(report['window_days'])
        self.assertEqual(report['history_scope'], 'all_cutoff_visible_history')

    def test_verified_appearance_in_a_prior_game_clears_old_out(self):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO player_game_availability VALUES (?,?,?,?,?,?)",
                        ('nfl', 2026, '2026_13_NO_CAR', 1, 1, '2026-12-07T22:00:00+00:00'))
        report, _ = oracle.rotowire_injury_report(
            self.db, datetime.fromisoformat(CUTOFF.replace('Z', '+00:00')),
            season=2026, target_game_id=GAME_ID)
        self.assertEqual(report['players'], [])
        self.assertEqual(report['played_after_status_cleared'], 1)
        self.assertEqual(report['obsolete'][0]['reason'], 'player_played_after_injury_status')

    def test_out_state_and_clearance_follow_player_across_seasons(self):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO player_game_availability VALUES (?,?,?,?,?,?)",
                        ('nfl', 2027, '2027_01_NO_CAR', 1, 1, '2027-09-11T02:00:00+00:00'))
        cutoff = datetime.fromisoformat('2027-09-12T12:00:00+00:00')
        report, _ = oracle.rotowire_injury_report(
            self.db, cutoff, season=2027, target_game_id='2027_02_NO_CAR')
        self.assertEqual(report['players'], [])
        self.assertEqual(report['played_after_status_cleared'], 1)

    def _report(self):
        return oracle.rotowire_injury_report(
            self.db, datetime.fromisoformat(CUTOFF.replace('Z', '+00:00')),
            season=2026, target_game_id=GAME_ID)[0]

    def _news(self, status, published, first_seen=None):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO nfl_player_news_updates(rotowire_player_id, player_id, team, position, first_name, last_name, injury_status, published_utc, first_seen_utc) VALUES (77, 1, 'NO', 'QB', 'Tyler', 'Shough', ?, ?, ?)",
                        (status, published, first_seen or published))

    def _game_log(self, game_id, ingested_at, snaps=30):
        with sqlite3.connect(self.db) as con:
            con.execute("CREATE TABLE IF NOT EXISTS player_game_logs(league TEXT, game_id TEXT, player_id INTEGER, "
                        "stats TEXT, ingested_at TEXT)")
            con.execute("INSERT INTO player_game_logs VALUES ('nfl', ?, 1, ?, ?)",
                        (game_id, '{"off_snaps": %d, "def_snaps": 0, "st_snaps": 0}' % snaps, ingested_at))

    def test_newer_item_without_status_clears_out_and_reserve(self):
        # "Activated from IR" and "Good to go" items carry no status: the player has no designation.
        self._news('IR-R', '2026-12-03T18:00:00+00:00')
        self._news('', '2026-12-04T18:00:00+00:00')
        report = self._report()
        self.assertEqual(report['players'], [])
        self.assertEqual(report['cleared_by_newer_news_without_status'], 1)

    def test_item_without_status_at_the_same_time_does_not_clear(self):
        self._news('', '2026-12-02T21:37:00+00:00')
        self.assertEqual([p['gsis_id'] for p in self._report()['players']], [NO_QB1])

    def test_item_without_status_before_the_out_does_not_clear(self):
        self._news('', '2026-12-01T10:00:00+00:00')
        self.assertEqual([p['gsis_id'] for p in self._report()['players']], [NO_QB1])

    def test_item_without_status_published_after_the_cutoff_does_not_clear(self):
        self._news('', '2026-12-14T10:00:00+00:00')
        self.assertEqual([p['gsis_id'] for p in self._report()['players']], [NO_QB1])

    def test_game_log_ingested_before_the_cutoff_clears_old_out(self):
        # player_game_availability is rebuilt whole, so its built_at says nothing about when a game became known.
        self._game_log('2026_13_NO_CAR', '2026-12-07 10:10:46')
        report = self._report()
        self.assertEqual(report['players'], [])
        self.assertEqual(report['played_after_status_cleared'], 1)

    def test_game_log_ingested_after_the_cutoff_or_without_snaps_does_not_clear(self):
        self._game_log('2026_13_NO_CAR', '2026-12-15 15:30:57')
        self._game_log('2026_13_NO_CAR', '2026-12-07 10:10:46', snaps=0)
        self.assertEqual([p['gsis_id'] for p in self._report()['players']], [NO_QB1])

    def test_target_game_log_cannot_clear_the_out(self):
        self._game_log(GAME_ID, '2026-12-13 20:50:00')
        self.assertEqual([p['gsis_id'] for p in self._report()['players']], [NO_QB1])


if __name__ == '__main__':
    unittest.main()
