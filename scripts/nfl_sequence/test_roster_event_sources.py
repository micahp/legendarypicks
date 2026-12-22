"""Cutoff-visible elevations and the shared roster-evidence step, against a real news table.

Both snapshot builders call roster_event_sources.attach_roster_evidence. The parity case runs the Oracle direct
builder on the same news database and the same cutoff, and checks the roster it resolves matches the shared step.
"""
import copy
import csv
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'backend')]
import oracle  # noqa: E402
import pregame_snapshot  # noqa: E402
import roster_event_sources as res  # noqa: E402
import roster_preflight as rp  # noqa: E402
from test_roster_preflight import BECK, CUTOFF, JOHNSON, set_status, snapshot  # noqa: E402

KICKER = 'ARI-PK'
CUTOFF_DT = pregame_snapshot.parse_as_of(CUTOFF)
ELEVATED = 'Elevated for Week 11'


def news_db(folder, updates):
    path = Path(folder) / 'news.sqlite'
    with sqlite3.connect(str(path)) as con:
        con.executescript('''
            CREATE TABLE players (id INTEGER, nfl_gsis_id TEXT);
            CREATE TABLE nfl_player_news_updates (
                update_id INTEGER, player_id INTEGER, team TEXT, match TEXT, headline TEXT,
                notes TEXT, published_utc TEXT, first_seen_utc TEXT);
        ''')
        con.execute('INSERT INTO players VALUES (1, ?)', (KICKER,))
        con.executemany('INSERT INTO nfl_player_news_updates VALUES (?, 1, ?, ?, ?, ?, ?, ?)',
                        [(u['update_id'], 'ARI', 'crosswalk', u.get('headline', ELEVATED),
                          u.get('notes', 'Elevated from the practice squad'), u['published'], u['seen'])
                         for u in updates])
    return path


def elevation(update_id, published, seen):
    return {'update_id': update_id, 'published': published, 'seen': seen}


def dev_kicker_snapshot(injuries=None):
    snap = snapshot(injuries or {})
    set_status(snap, 'away', KICKER, 'DEV')
    return snap


def kicker(resolved):
    return next(p for p in resolved['away']['players'] if p['gsis_id'] == KICKER)


class DuplicateReports(unittest.TestCase):
    def test_repeated_reports_of_one_elevation_make_one_event_and_the_player_is_elevated(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z'),
                                  elevation(11, '2026-11-22T16:05:00Z', '2026-11-22T16:05:09Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        events = snap['rosters']['away']['membership_events']
        self.assertEqual(1, len(events))
        self.assertEqual('2026-11-22T16:00:05Z', events[0]['observed_utc'])
        player = kicker(rp.resolve(snap))
        self.assertEqual('ELEVATED', player['membership'])
        self.assertTrue(player['official_eligible'])
        self.assertEqual([], rp.resolve(snap)['away']['blocks'])


class Reversion(unittest.TestCase):
    def test_a_reversion_visible_by_the_cutoff_removes_the_elevation(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z')])
            with sqlite3.connect(str(db)) as con:
                con.execute('INSERT INTO nfl_player_news_updates VALUES (11, 1, ?, ?, ?, ?, ?, ?)',
                            ('ARI', 'crosswalk', 'Back to practice squad', 'Reverted', '2026-11-22T16:10:00Z',
                             '2026-11-22T16:10:02Z'))
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual([], snap['rosters']['away']['membership_events'])
        self.assertFalse(kicker(rp.resolve(snap))['official_eligible'])

    def test_a_reversion_after_the_cutoff_does_not_change_the_elevation(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z')])
            with sqlite3.connect(str(db)) as con:
                con.execute('INSERT INTO nfl_player_news_updates VALUES (11, 1, ?, ?, ?, ?, ?, ?)',
                            ('ARI', 'crosswalk', 'Back to practice squad', 'Reverted', '2026-11-22T16:45:00Z',
                             '2026-11-22T16:45:02Z'))
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual(1, len(snap['rosters']['away']['membership_events']))
        self.assertTrue(kicker(rp.resolve(snap))['official_eligible'])


class OutStatus(unittest.TestCase):
    def test_an_out_designation_keeps_an_elevated_player_ineligible(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z')])
            snap = dev_kicker_snapshot({KICKER: 'Out'})
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        player = kicker(rp.resolve(snap))
        self.assertEqual('ELEVATED', player['membership'])
        self.assertFalse(player['official_eligible'])
        self.assertEqual('injury_out', player['exclusion_reason'])


class PostCutoffEvidence(unittest.TestCase):
    def test_a_report_published_after_the_cutoff_is_not_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:30:01Z', '2026-11-22T16:30:01Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual([], snap['rosters']['away']['membership_events'])

    def test_a_report_first_seen_after_the_cutoff_is_not_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:30:04Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual([], snap['rosters']['away']['membership_events'])

    def test_a_fractional_observation_past_the_cutoff_is_not_rounded_back_inside_it(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:29:59.500000Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual(1, len(snap['rosters']['away']['membership_events']))
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:30:00.100000Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        self.assertEqual([], snap['rosters']['away']['membership_events'])


class HashReconciliation(unittest.TestCase):
    def test_attached_evidence_is_inside_the_sealed_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z')])
            snap = pregame_snapshot.reseal(dev_kicker_snapshot())
            before = snap['snapshot_sha256']
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
            sealed = pregame_snapshot.reseal(copy.deepcopy(snap))
        self.assertNotEqual(before, sealed['snapshot_sha256'])
        self.assertEqual(sealed['snapshot_sha256'], pregame_snapshot.reseal(copy.deepcopy(sealed))['snapshot_sha256'])

    def test_changing_one_observation_changes_the_sealed_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z')])
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
            first = pregame_snapshot.reseal(copy.deepcopy(snap))['snapshot_sha256']
        snap['rosters']['away']['membership_events'][0]['observed_utc'] = '2026-11-22T16:00:07Z'
        self.assertNotEqual(first, pregame_snapshot.reseal(copy.deepcopy(snap))['snapshot_sha256'])


class ReplayAndNewsTogether(unittest.TestCase):
    def test_an_elevation_seen_by_both_mechanisms_counts_once_at_the_earliest_observation(self):
        import roster_preflight
        replay = [{'id': 'replay-elevation', 'kind': 'elevation', 'gsis_id': KICKER,
                   'observed_utc': '2026-11-22T16:00:04Z', 'effective_utc': '2026-11-22T16:00:04Z'}]
        news = [{'id': 'rotowire-elevation-10-' + KICKER, 'kind': 'elevation', 'gsis_id': KICKER,
                 'observed_utc': '2026-11-22T16:00:05Z'}]
        combined = roster_preflight.combine_events(replay, news)
        self.assertEqual(['replay-elevation'], [e['id'] for e in combined])

    def test_a_transaction_event_survives_the_news_elevation_step(self):
        import roster_preflight
        ir = {'id': 'replay-ir-1', 'kind': 'ir', 'gsis_id': JOHNSON,
              'observed_utc': '2026-11-22T15:00:00Z', 'effective_utc': '2026-11-22T15:00:00Z'}
        news = [{'id': 'rotowire-elevation-10-' + KICKER, 'kind': 'elevation', 'gsis_id': KICKER,
                 'observed_utc': '2026-11-22T16:00:05Z'}]
        combined = roster_preflight.combine_events([ir], news)
        self.assertEqual({'replay-ir-1', 'rotowire-elevation-10-' + KICKER}, {e['id'] for e in combined})


class BuilderParity(unittest.TestCase):
    def test_oracle_and_the_shared_step_resolve_the_same_roster_from_the_same_evidence(self):
        import pandas as pd
        base = dev_kicker_snapshot({BECK: 'Out'})
        weekly = [{'team': base['rosters'][side]['team'], 'week': 11, 'gsis_id': p['gsis_id'],
                   'full_name': p['player_name'], 'position': p['pos_abb'],
                   'status': 'DEV' if p['gsis_id'] == KICKER else 'ACT', 'status_description_abbr': None}
                  for side in ('away', 'home') for p in base['rosters'][side]['players']]
        with tempfile.TemporaryDirectory() as folder:
            db = news_db(folder, [elevation(10, '2026-11-22T16:00:00Z', '2026-11-22T16:00:05Z'),
                                  elevation(11, '2026-11-22T16:03:00Z', '2026-11-22T16:03:04Z')])
            shared = copy.deepcopy(base)
            res.attach_roster_evidence(shared, db, CUTOFF_DT, weekly, 'shared')
            roster = db.parent / 'weekly.parquet'
            roster.write_bytes(b'frozen')
            conn = MagicMock()
            conn.execute.return_value.fetchone.return_value = {'game_id': '2026_11_ARI_KC', 'gameday': '2026-11-22',
                                                               'espn': '123'}
            with patch.object(oracle, 'connect', return_value=conn), \
                 patch.object(oracle, 'scoreboard_kickoff',
                              return_value=(datetime(2026, 11, 22, 18, tzinfo=timezone.utc), 'source')), \
                 patch.object(pregame_snapshot, 'build', side_effect=lambda *a, **k: copy.deepcopy(base)), \
                 patch('prop_identity.resolve_market_qbs', return_value={
                     'game_id': '2026_11_ARI_KC', 'as_of': CUTOFF,
                     'expected_espn_event_id': '123', 'matched_espn_event_id': '123',
                     'method': 'espn_event_id', 'prop_game_id': 32927,
                     'quotes': [{'team': 'ARI', 'gsis_id': JOHNSON, 'captured_at': CUTOFF},
                                {'team': 'KC', 'gsis_id': '00-0033873', 'captured_at': CUTOFF}]}), \
                 patch.object(pd, 'read_parquet', return_value=pd.DataFrame(weekly)):
                built = oracle.build_snapshot(str(db), '2026_11_ARI_KC', CUTOFF, fetch=object(),
                                              weekly_roster=roster, weekly_roster_available_at=CUTOFF,
                                              injury_report={'players': []}, injury_available_at=CUTOFF)
        self.assertEqual(shared['rosters']['away']['membership_events'], built['rosters']['away']['membership_events'])

        def view(snapshot):
            resolved = rp.resolve(snapshot)
            return {side: [(p['gsis_id'], p['membership'], p['official_eligible'], p['exclusion_reason'])
                           for p in resolved[side]['players']] for side in ('away', 'home')}

        self.assertEqual(view(shared), view(built))
        self.assertEqual('ELEVATED', kicker(rp.resolve(built))['membership'])
        self.assertEqual(built['roster_resolution']['content_hash'], rp.resolve(built)['content_hash'])


class DirectCapturedSnapshot(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.db = root / 'fixture.sqlite'
        self.schedule_csv = root / 'games.csv'
        self.scoreboard = root / 'scoreboard-evidence.json'
        self.depth = root / 'depth.parquet'
        self.weekly = root / 'weekly.parquet'
        self.row = {'game_id': '2026_11_ARI_KC', 'season': 2026, 'week': 11, 'game_type': 'REG',
                    'gameday': '2026-11-22', 'gametime': '13:00', 'away_team': 'ARI', 'home_team': 'KC', 'espn': '123'}
        with self.schedule_csv.open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(self.row))
            writer.writeheader()
            writer.writerow(self.row)
        self.record = {'game_id': self.row['game_id'], 'url': 'https://example.test/scoreboard',
                       'source': 'fixture', 'age_seconds': 10, 'observed_utc': CUTOFF,
                       'event': {'game_id': '123', 'state': 'pre', 'completed': False, 'status': 'scheduled',
                                 'date': '2026-11-22T18:00:00Z', 'away': {'abbrev': 'ARI'},
                                 'home': {'abbrev': 'KC'}}}
        self.scoreboard.write_text(json.dumps([self.record]))
        base = dev_kicker_snapshot({BECK: 'Out'})
        players = [p for roster in base['rosters'].values() for p in roster['players']]
        pd.DataFrame([dict(p, dt=p['snapshot_at']) for p in players]).to_parquet(self.depth, index=False)
        pd.DataFrame([{'team': p['team'], 'week': 11, 'gsis_id': p['gsis_id'],
                       'full_name': p['player_name'], 'position': p['pos_abb'],
                       'status': 'DEV' if p['gsis_id'] == KICKER else 'ACT',
                       'status_description_abbr': None} for p in players]).to_parquet(self.weekly, index=False)
        with sqlite3.connect(self.db) as con:
            con.executescript('''
                CREATE TABLE nfl_schedule (game_id TEXT, season INTEGER, week INTEGER, game_type TEXT,
                    gameday TEXT, gametime TEXT, away_team TEXT, home_team TEXT, espn TEXT);
                CREATE TABLE players (id INTEGER, nfl_gsis_id TEXT, team TEXT);
                CREATE TABLE nfl_player_news_updates (update_id INTEGER, player_id INTEGER, team TEXT,
                    match TEXT, headline TEXT, notes TEXT, published_utc TEXT, first_seen_utc TEXT);
                CREATE TABLE prop_games (id INTEGER, league TEXT, away TEXT, home TEXT, espn_event_id TEXT, date TEXT);
                CREATE TABLE props (game_id INTEGER, player_id INTEGER, market TEXT, captured_at TEXT);
            ''')
            con.execute('INSERT INTO nfl_schedule VALUES (?,?,?,?,?,?,?,?,?)', tuple(self.row.values()))
            con.executemany('INSERT INTO players VALUES (?,?,?)',
                            [(i, p['gsis_id'], p['team']) for i, p in enumerate(players, 1)])
            con.execute("INSERT INTO nfl_player_news_updates SELECT 10,id,'ARI','crosswalk','Elevated for Week 11',"
                        "'Elevated from the practice squad','2026-11-22T16:00:00Z','2026-11-22T16:00:05Z' "
                        "FROM players WHERE nfl_gsis_id=?", (KICKER,))
            con.execute("INSERT INTO prop_games VALUES (1,'nfl','ARI','KC','123','2026-11-22')")
            con.execute("INSERT INTO props SELECT 1,id,'passing_yards',? FROM players WHERE nfl_gsis_id IN (?,?)",
                        (CUTOFF, JOHNSON, '00-0033873'))
        self.injury = base['rosters']['away']['injury_report']
        self.args = dict(weekly_roster=self.weekly, weekly_roster_available_at=CUTOFF,
                         injury_report=self.injury, injury_available_at=CUTOFF, depth_parquet=self.depth,
                         depth_available_at=CUTOFF, schedule_csv=self.schedule_csv, schedule_available_at=CUTOFF,
                         scoreboard_evidence=self.scoreboard)

    def test_direct_build_loads_and_satisfies_family_snapshot_input_checks(self):
        from prop_identity import validated_priced_qbs
        with patch.object(oracle, 'scoreboard_kickoff', side_effect=AssertionError('live scoreboard used')):
            snap = oracle.build_snapshot(self.db, self.row['game_id'], CUTOFF, **self.args)
        self.assertIs(snap['evaluation']['verified'], True)
        self.assertEqual(hashlib.sha256(self.schedule_csv.read_bytes()).hexdigest(),
                         snap['schedule']['capture_provenance']['sha256'])
        self.assertEqual(hashlib.sha256(self.scoreboard.read_bytes()).hexdigest(),
                         snap['schedule']['scoreboard_capture']['sha256'])
        path = self.db.parent / 'snapshot.json'
        path.write_text(json.dumps(snap))
        loaded = pregame_snapshot.load_frozen_snapshot(path)
        checks, resolved = rp.check(loaded, validated_priced_qbs(loaded))
        self.assertEqual([], rp.failed(checks + [rp.exclusions_applied(loaded, resolved)]))
        self.assertEqual(loaded['roster_resolution']['content_hash'], resolved['content_hash'])
        self.assertEqual('ELEVATED', kicker(resolved)['membership'])

    def test_late_scoreboard_capture_is_refused(self):
        self.record['observed_utc'] = '2026-11-22T16:30:01Z'
        self.scoreboard.write_text(json.dumps([self.record]))
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF: scoreboard'):
            oracle.build_snapshot(self.db, self.row['game_id'], CUTOFF, **self.args)

    def test_late_schedule_capture_is_refused(self):
        self.args['schedule_available_at'] = '2026-11-22T16:30:01Z'
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_SOURCE_AFTER_CUTOFF: schedule'):
            oracle.build_snapshot(self.db, self.row['game_id'], CUTOFF, **self.args)

    def test_mismatched_scoreboard_kickoff_is_refused(self):
        self.record['event']['date'] = '2026-11-22T18:05:00Z'
        self.scoreboard.write_text(json.dumps([self.record]))
        with self.assertRaisesRegex(ValueError, 'SCOREBOARD_CAPTURE_KICKOFF_MISMATCH'):
            oracle.build_snapshot(self.db, self.row['game_id'], CUTOFF, **self.args)

    def test_missing_capture_is_refused(self):
        del self.args['scoreboard_evidence']
        with self.assertRaisesRegex(ValueError, 'SNAPSHOT_VERIFIED_CAPTURE_INPUTS_REQUIRED'):
            oracle.build_snapshot(self.db, self.row['game_id'], CUTOFF, **self.args)


if __name__ == '__main__':
    unittest.main()


class ElevationWording(unittest.TestCase):
    """Week 15 2026: PIT's Badgley was reported as "Elevated from practice squad" and was missed."""

    def _db(self, folder, headline, published):
        db = news_db(folder, [{'update_id': 20, 'published': published, 'seen': published,
                               'headline': headline,
                               'notes': 'The Cardinals elevated him from the practice squad Saturday.'}])
        with sqlite3.connect(str(db)) as con:
            con.executescript('''CREATE TABLE nfl_schedule (gameday TEXT, gametime TEXT, home_team TEXT, away_team TEXT);
                                 INSERT INTO nfl_schedule VALUES ('2026-11-15', '16:05', 'ARI', 'SEA');''')
        return db

    def _events(self, headline, published):
        with tempfile.TemporaryDirectory() as folder:
            db = self._db(folder, headline, published)
            snap = dev_kicker_snapshot()
            res.attach_observed_elevations(snap, db, CUTOFF_DT)
        return snap, snap['rosters']['away']['membership_events']

    def test_headline_without_a_week_after_the_previous_game_counts(self):
        snap, events = self._events('Elevated from practice squad', '2026-11-21T20:51:07Z')
        self.assertEqual(1, len(events))
        self.assertTrue(kicker(rp.resolve(snap))['official_eligible'])

    def test_headline_without_a_week_before_the_previous_game_does_not_count(self):
        _, events = self._events('Elevated from practice squad', '2026-11-14T20:00:00Z')
        self.assertEqual([], events)

    def test_headline_naming_another_week_does_not_count(self):
        _, events = self._events('Gets elevated for Week 10', '2026-11-21T20:51:07Z')
        self.assertEqual([], events)

    def test_other_wording_for_this_week_counts(self):
        _, events = self._events('Gets elevated for Week 11', '2026-11-21T20:51:07Z')
        self.assertEqual(1, len(events))
