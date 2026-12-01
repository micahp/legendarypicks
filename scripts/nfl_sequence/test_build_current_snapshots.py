"""Prop preflight must resolve stored full team names and exact ESPN event IDs."""
import sqlite3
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


if __name__ == '__main__':
    unittest.main()
