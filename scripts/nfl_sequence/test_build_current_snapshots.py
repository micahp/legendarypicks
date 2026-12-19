"""Prop preflight must resolve stored full team names and exact ESPN event IDs."""
import sqlite3
import hashlib
from unittest.mock import patch, Mock
from types import SimpleNamespace
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import build_current_snapshots as builder
from prop_identity import resolve_market_qbs, validated_priced_qbs


class CutoffElevations(unittest.TestCase):
    def test_crosswalk_elevation_requires_observation_by_cutoff_and_no_later_reversion(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'news.sqlite'
            with sqlite3.connect(str(path)) as con:
                con.executescript('''
                    CREATE TABLE players (id INTEGER, nfl_gsis_id TEXT);
                    CREATE TABLE nfl_player_news_updates (
                        update_id INTEGER, player_id INTEGER, team TEXT, match TEXT, headline TEXT,
                        notes TEXT, published_utc TEXT, first_seen_utc TEXT);
                    INSERT INTO players VALUES (1, '00-0034161');
                    INSERT INTO nfl_player_news_updates VALUES
                       (10, 1, 'MIA', 'crosswalk', 'Elevated for Week 12',
                        'Elevated from the practice squad', '2026-11-28T21:25:22Z',
                        '2026-11-28T21:30:05.332215Z');
                ''')
            snap = {'schedule': {'week': 12}, 'rosters': {
                'away': {'team': 'NYJ', 'membership': {'players': []}},
                'home': {'team': 'MIA', 'membership': {'players': [
                    {'gsis_id': '00-0034161', 'status': 'DEV'}]}}}}
            early = datetime(2026, 11, 28, 21, 30, 5, tzinfo=timezone.utc)
            builder.attach_observed_elevations(snap, path, early)
            self.assertEqual(snap['rosters']['home']['membership_events'], [])
            cutoff = datetime(2026, 11, 29, 12, 30, 55, tzinfo=timezone.utc)
            builder.attach_observed_elevations(snap, path, cutoff)
            event, = snap['rosters']['home']['membership_events']
            self.assertEqual(event['gsis_id'], '00-0034161')
            self.assertEqual(event['observed_utc'], '2026-11-28T21:30:06Z')
            with sqlite3.connect(str(path)) as con:
                con.execute('INSERT INTO nfl_player_news_updates VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                            (11, 1, 'MIA', 'crosswalk', 'Back to practice squad', 'Reverted',
                             '2026-11-29T10:00:00Z', '2026-11-29T10:01:00Z'))
            builder.attach_observed_elevations(snap, path, cutoff)
            self.assertEqual(snap['rosters']['home']['membership_events'], [])


class TargetGameInjuryWiring(unittest.TestCase):
    def test_snapshot_builder_uses_injury_state_excluding_its_own_game(self):
        report = {'players': [{'gsis_id': '00-0040743', 'report_status': 'Out'}], 'obsolete': []}
        frozen = {'schedule': {'game_id': '2026_14_NO_CAR'}}
        with patch.object(builder.oracle, 'rotowire_injury_report', return_value=(report, [])) as injury, \
                patch.object(builder.pregame_snapshot, 'build', return_value=frozen) as build:
            result, unmatched = builder.build_game_snapshot(
                'picks.sqlite', '2026_14_NO_CAR', '2026-12-13T20:54:56Z', season=2026,
                kickoff_utc='2026-12-13T18:00:00Z', kickoff_source_url='https://example.test/kickoff',
                archive_schedule={}, archive_depth={}, evaluation='post_kickoff_finalized')
        self.assertIs(result, frozen)
        self.assertEqual(unmatched, [])
        injury.assert_called_once_with(
            'picks.sqlite', datetime(2026, 12, 13, 20, 54, 56, tzinfo=timezone.utc),
            season=2026, target_game_id='2026_14_NO_CAR')
        self.assertIs(build.call_args.kwargs['injury_report'], report)


class MarketQuarterbacks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'props.sqlite'
        with sqlite3.connect(str(self.db)) as con:
            con.executescript('''
                CREATE TABLE prop_games (
                    id INTEGER PRIMARY KEY, league TEXT, date TEXT, home TEXT, away TEXT,
                    espn_event_id TEXT
                );
                CREATE TABLE props (
                    game_id INTEGER, player_id INTEGER, market TEXT, captured_at TEXT
                );
                CREATE TABLE players (
                    id INTEGER PRIMARY KEY, team TEXT, nfl_gsis_id TEXT
                );
                INSERT INTO prop_games VALUES (
                    32927, 'nfl', '2026-11-27', 'Pittsburgh Steelers',
                    'Denver Broncos', '401873083'
                );
                INSERT INTO players VALUES (16511, 'DEN', '00-0039732');
                INSERT INTO players VALUES (19303, 'PIT', '00-0034771');
                INSERT INTO props VALUES (32927, 16511, 'passing_yards', '2026-11-27T17:00:00Z');
                INSERT INTO props VALUES (32927, 19303, 'passing_yards', '2026-11-27T17:00:00Z');
            ''')

    def tearDown(self):
        self.temp.cleanup()

    def test_uses_exact_event_id_when_props_store_full_team_names(self):
        self.assertEqual(
            builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', as_of='2026-11-27T18:30:00Z'),
            {'DEN': {'00-0039732'}, 'PIT': {'00-0034771'}},
        )

    def test_falls_back_to_canonical_team_name_match(self):
        self.assertEqual(
            builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', as_of='2026-11-27T18:30:00Z'),
            {'DEN': {'00-0039732'}, 'PIT': {'00-0034771'}},
        )

    def test_conflicting_known_event_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'conflicting ESPN'):
            builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', '999999999',
                               as_of='2026-11-27T18:30:00Z')

    def test_exact_event_wrong_teams_is_refused(self):
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE prop_games SET away='Kansas City Chiefs'")
        with self.assertRaisesRegex(ValueError, 'conflicts with matchup'):
            builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083',
                               as_of='2026-11-27T18:30:00Z')

    def test_frozen_market_evidence_is_rechecked(self):
        snapshot = {'as_of': '2026-11-27T18:30:00Z', 'schedule': {
            'game_id': '2026_12_DEN_PIT', 'espn': '401873083'}}
        snapshot['market_qb_evidence'] = resolve_market_qbs(
            self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', snapshot['as_of'])
        self.assertEqual(validated_priced_qbs(snapshot), {'DEN': {'00-0039732'}, 'PIT': {'00-0034771'}})
        snapshot['market_qb_evidence']['quotes'][0]['captured_at'] = '2026-11-27T18:30:01Z'
        with self.assertRaisesRegex(ValueError, 'QUOTE_AFTER_CUTOFF'):
            validated_priced_qbs(snapshot)
        del snapshot['market_qb_evidence']
        with self.assertRaisesRegex(ValueError, 'EVIDENCE_MISSING'):
            validated_priced_qbs(snapshot)

    def test_late_quotes_are_excluded(self):
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE props SET captured_at='2026-11-27T18:30:01Z' WHERE player_id=16511")
        self.assertEqual(builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083',
                                            as_of='2026-11-27T18:30:00Z'), {'PIT': {'00-0034771'}})

    def test_quotes_older_than_24_hours_are_not_current_market_evidence(self):
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE props SET captured_at='2026-11-26T18:29:59Z' WHERE player_id=16511")
        self.assertEqual(builder.market_qbs(self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083',
                                            as_of='2026-11-27T18:30:00Z'), {'PIT': {'00-0034771'}})

    def test_stale_quotes_in_a_sealed_snapshot_do_not_count_as_current(self):
        snapshot = {'as_of': '2026-11-27T18:30:00Z', 'schedule': {
            'game_id': '2026_12_DEN_PIT', 'espn': '401873083'}}
        snapshot['market_qb_evidence'] = resolve_market_qbs(
            self.db, '2026_12_DEN_PIT', '2026-11-27', '401873083', snapshot['as_of'])
        quotes = snapshot['market_qb_evidence']['quotes']
        quotes[:] = [quote for quote in quotes if quote['team'] != 'DEN']
        quotes.append({'team': 'DEN', 'gsis_id': '00-0039732',
                       'captured_at': '2026-11-26T18:29:59Z'})
        self.assertEqual(validated_priced_qbs(snapshot), {'PIT': {'00-0034771'}})

    def test_missing_event_and_matchup_returns_empty(self):
        self.assertEqual(builder.market_qbs(self.db, '2026_12_KC_BUF', '2026-11-27', '999999999',
                                            as_of='2026-11-27T18:30:00Z'), {})

    def test_roster_status_facts_are_attached_by_gsis_to_only_the_matching_team(self):
        players_db = Path(self.temp.name) / 'players.sqlite'
        with sqlite3.connect(str(players_db)) as con:
            con.execute('CREATE TABLE players(league TEXT,nfl_gsis_id TEXT,injury_status TEXT,last_news_date TEXT,'
                        'team TEXT,espn_id TEXT,updated_at TEXT)')
            con.executemany('INSERT INTO players VALUES(?,?,?,?,?,?,?)', [
                ('nfl', '00-0040153', 'INJURY_RESERVE', '1795746262000', 'DEN', '4603189', '2026-11-27T10:10:44+00:00'),
                ('nfl', '00-0034771', 'ACTIVE', None, 'PIT', '4361087', '2026-11-27T10:10:44+00:00'),
            ])
        shared_report = {'players': []}
        snap = {'rosters': {
            'away': {'team': 'DEN', 'players': [{'gsis_id': '00-0040153'}], 'injury_report': shared_report},
            'home': {'team': 'PIT', 'players': [{'gsis_id': '00-0034771'}], 'injury_report': shared_report},
        }}
        added = builder.attach_espn_roster_statuses(
            snap, players_db, datetime(2026, 11, 27, 17, 7, 40, tzinfo=timezone.utc))
        self.assertIsNot(snap['rosters']['away']['injury_report'], snap['rosters']['home']['injury_report'])
        self.assertEqual([p['gsis_id'] for p in snap['rosters']['away']['injury_report']['players']], ['00-0040153'])
        self.assertEqual(snap['rosters']['home']['injury_report']['players'], [])
        self.assertEqual([p['gsis_id'] for p in added], ['00-0040153'])

class BoundedSnapshotInputs(unittest.TestCase):
    def test_default_membership_acquisition_never_fetches_espn_roster(self):
        args = SimpleNamespace(season=2026, week=13, db='unused.db')
        with tempfile.TemporaryDirectory() as tmp, patch.object(builder, 'download', return_value='a'*64), \
                patch.object(builder, 'weekly_roster_rows', return_value=[{'gsis_id': 'a'}]), \
                patch.object(builder.espn_roster, 'gsis_by_espn_id', side_effect=AssertionError('ESPN identity lookup')):
            fetch = Mock()
            rows, captures, sources = builder.capture_membership_inputs(
                builder.DEFAULT_MEMBERSHIP_SOURCE, args, ['KC', 'LA'], Path(tmp),
                datetime(2026, 11, 30, 15, tzinfo=timezone.utc), fetch)
            self.assertEqual(builder.DEFAULT_MEMBERSHIP_SOURCE, 'nflverse')
            self.assertEqual(rows, [{'gsis_id': 'a'}])
            self.assertEqual(captures, {})
            self.assertEqual(set(sources), {'weekly_roster'})
            fetch.json.assert_not_called()

    def test_weekly_roster_projection_matches_legacy_membership(self):
        import pandas as pd
        from copy import deepcopy
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'weekly.parquet'
            rows = [
                ('KC', 12, 'old', 'ACT'), ('KC', 13, 'a', 'ACT'),
                ('LA', 13, 'b', 'DEV'), ('BUF', 13, 'other', 'ACT'),
                ('KC', 13, 'c', 'RES'), ('LA', 13, None, 'ACT'),
            ]
            frame = pd.DataFrame(rows, columns=['team', 'week', 'gsis_id', 'status'])
            frame['full_name'] = frame['gsis_id']
            frame['position'] = 'QB'
            frame['status_description_abbr'] = None
            frame.to_parquet(path)
            snapshot = {'schedule': {'week': 13}, 'rosters': {'away': {'team': 'KC'}, 'home': {'team': 'LA'}}}
            expected = builder.roster_preflight.attach_membership(deepcopy(snapshot), frame.to_dict('records'), 'same')
            bounded = builder.weekly_roster_rows(path, ['KC', 'LAR'], 13, batch_size=2)
            actual = builder.roster_preflight.attach_membership(deepcopy(snapshot), bounded, 'same')
            self.assertEqual(actual, expected)
            self.assertEqual(len(bounded), 4)

    def test_file_hash_does_not_read_entire_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.db'
            raw = b'abc' * (builder.CHUNK_BYTES + 1)
            path.write_bytes(raw)
            with patch.object(Path, 'read_bytes', side_effect=AssertionError('unbounded read')):
                self.assertEqual(builder.file_sha256(path), hashlib.sha256(raw).hexdigest())

    def test_current_depth_matches_archive_latest_across_batches(self):
        import pandas as pd
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'depth.parquet'
            captured = datetime(2026, 11, 30, 15, tzinfo=timezone.utc)
            cutoff = captured
            rows = [
                ('KC', '2026-11-28T12:00:00Z', 'old', 1),
                ('LA', '2026-11-30T12:00:00Z', 'a', 1),
                ('KC', '2026-11-30T12:00:00Z', 'b', 1),
                ('LA', '2026-11-30T12:00:00Z', 'c', 2),
                ('KC', '2026-11-30T12:00:00Z', 'd', 2),
                ('KC', '2026-12-01T12:00:00Z', 'future', 1),
                ('BUF', '2026-11-30T12:00:00Z', 'unrelated', 1),
                ('LA', '2026-11-30T13:00:00Z', None, 1),
            ]
            frame = pd.DataFrame(rows, columns=['team', 'dt', 'gsis_id', 'pos_rank'])
            frame['player_name'] = frame['gsis_id']
            frame['pos_abb'] = 'QB'
            frame.to_parquet(path)
            old = builder.oracle.archive_depth_by_team(Path(tmp) / 'none', extra_parquet=[(path, captured)])
            actual = builder.current_depth_by_team(path, ['KC', 'LA'], cutoff, captured, batch_size=2)
            self.assertEqual(set(actual), {'KC', 'LA', 'LAR'})
            for team in actual:
                stamp = max(t for t in old[team] if t <= cutoff)
                self.assertEqual(actual[team], {stamp: old[team][stamp]})

    def test_roster_capture_after_cutoff_refused(self):
        snap = {'schedule': {'week': 13}, 'rosters': {'away': {'team': 'KC'}, 'home': {'team': 'LA'}}}
        captures = {'KC': {'fetched_utc': '2026-11-30T15:00:01Z'}}
        with self.assertRaisesRegex(ValueError, 'ESPN_ROSTER_AFTER_CUTOFF'):
            builder.attach_espn_membership(snap, captures, '2026-11-30T15:00:00Z')


class OfficialVerification(unittest.TestCase):
    CLEAN = {'coverage_verified': True, 'unresolved': [], 'comparison': {'complete': True}}

    def test_both_logs_clean_and_baseline_not_operator_supplied_is_verified(self):
        reasons = builder.official_unverified_reasons({'source': 'official_reconciled'},
                                                      {'away': dict(self.CLEAN), 'home': dict(self.CLEAN)}, {})
        self.assertEqual([], reasons)

    def test_operator_supplied_baseline_stays_unverified(self):
        reasons = builder.official_unverified_reasons({'source': 'official_reconciled'},
                                                      {'away': dict(self.CLEAN), 'home': dict(self.CLEAN)},
                                                      {'effective_time_operator_supplied': True})
        self.assertEqual(1, len(reasons))
        self.assertIn('operator-supplied', reasons[0])

    def test_one_official_log_or_unreconciled_items_stay_unverified(self):
        team_only = builder.official_unverified_reasons({'source': 'official_team'}, {'away': dict(self.CLEAN)}, {})
        self.assertTrue(any('one official log' in r for r in team_only))
        dirty = {'coverage_verified': True, 'unresolved': [{'reason': 'x'}], 'comparison': {'complete': False}}
        reasons = builder.official_unverified_reasons({'source': 'official_reconciled'}, {'away': dirty}, {})
        self.assertTrue(any('not fully reconciled' in r for r in reasons))
        self.assertTrue(any('unresolved' in r for r in reasons))


if __name__ == '__main__':
    unittest.main()
