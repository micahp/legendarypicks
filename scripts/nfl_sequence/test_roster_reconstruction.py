"""Offline roster replay and carry-forward integration checks."""
import json
import sqlite3
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import build_current_snapshots as builder
import transaction_replay as events
import roster_preflight as rp
from compare_roster_reconstruction import compare
from test_roster_preflight import snapshot, set_status, BECK, JOHNSON, AGUILAR

BASE = '2026-11-19T12:00:00Z'
CUTOFF = '2026-11-22T16:30:00Z'


class Reconstruction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.db'
        with sqlite3.connect(self.db) as con:
            con.executescript("""
                CREATE TABLE players (name TEXT, nfl_gsis_id TEXT, position TEXT, league TEXT);
                CREATE TABLE nfl_transactions (id INTEGER PRIMARY KEY,txn_date TEXT,team_abbr TEXT,description TEXT,ingested_at TEXT);
                CREATE TABLE nfl_schedule (gameday TEXT,home_team TEXT,away_team TEXT);
                INSERT INTO nfl_schedule VALUES ('2026-11-15','ARI','KC');
            """)
            con.executemany("INSERT INTO players VALUES(?,?,?,'nfl')", [
                ('Carson Beck', BECK, 'QB'), ('Josh Johnson', JOHNSON, 'QB'),
                ('Joey Aguilar', AGUILAR, 'QB'), ('New Receiver', 'new-wr', 'WR')])

    def insert(self, description, day='2026-11-20', observed='2026-11-20T13:00:00Z', team='ARI'):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO nfl_transactions(txn_date,team_abbr,description,ingested_at) VALUES(?,?,?,?)",
                        (day,team,description,observed))

    def load(self):
        return events.load_events(self.db,'ARI',BASE,CUTOFF,'2026_11_ARI_KC','2026-11-22','2026-11-15')

    def replay(self, snap, evidence):
        for side in ('away','home'):
            snap['rosters'][side]['membership_replay'] = {
                'baseline_at': BASE, 'baseline_sha256': 'a'*64,
                **(evidence if side == 'away' else {'events': [], 'unresolved': []})}
        return snap

    def test_local_events_reach_existing_resolver_and_promote_backup(self):
        self.insert('Placed QB Carson Beck on injured reserve')
        self.insert('Signed WR New Receiver to the active roster')
        self.insert('Elevated QB Joey Aguilar from the practice squad')
        self.insert('Released Josh Johnson', observed='2026-11-23T12:00:00Z')
        evidence = self.load()
        self.assertEqual(evidence['unresolved'], [])
        self.assertEqual(len(evidence['events']), 3)
        snap = snapshot({})
        set_status(snap,'away',AGUILAR,'DEV')
        resolved = rp.resolve(self.replay(snap,evidence))
        players = {p['gsis_id']:p for p in resolved['away']['players']}
        self.assertEqual(players[BECK]['membership'],'RESERVE')
        self.assertFalse(players[BECK]['official_eligible'])
        self.assertEqual(players[AGUILAR]['membership'],'ELEVATED')
        self.assertTrue(players['new-wr']['official_eligible'])
        self.assertEqual(rp.resolved_qb1(resolved['away']),JOHNSON)
        rp.apply_exclusions(snap,resolved)
        self.assertEqual(rp.resolve(snap)['content_hash'],resolved['content_hash'])
        self.assertEqual(rp.exclusions_applied(snap,resolved)[1],'PASS')

    def test_activation_of_reserve_absent_from_depth(self):
        self.insert('Activated New Receiver from injured reserve')
        snap = snapshot({})
        set_status(snap,'away','new-wr','RES','New Receiver','WR')
        result = rp.resolve(self.replay(snap,self.load()))
        self.assertTrue(next(p for p in result['away']['players'] if p['gsis_id']=='new-wr')['official_eligible'])

    def test_ambiguous_and_unsupported_rows_block(self):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO players VALUES('Josh Johnson','duplicate','QB','nfl')")
        self.insert('Released Josh Johnson')
        self.insert('Signed New Receiver')
        self.insert('Released Carson Beck',day='2026-11-19')
        evidence = self.load()
        self.assertEqual(evidence['events'],[])
        self.assertEqual({g['reason'] for g in evidence['unresolved']},
                         {'unresolved_or_ambiguous_identity','unsupported_description','ambiguous_baseline_or_future_effective_day'})
        with self.assertRaisesRegex(ValueError,'ROSTER_REPLAY_UNRESOLVED'):
            rp.resolve(self.replay(snapshot({}),evidence))

    def test_elevation_does_not_leak_to_later_game(self):
        self.insert('Elevated Joey Aguilar from the practice squad')
        evidence = self.load()
        snap = snapshot({})
        set_status(snap,'away',AGUILAR,'DEV')
        snap['schedule']['game_id']='2026_12_ARI_KC'
        result = rp.resolve(self.replay(snap,evidence))
        self.assertEqual(next(p for p in result['away']['players'] if p['gsis_id']==AGUILAR)['membership'],'PRACTICE_SQUAD')

    def test_late_event_refused_if_injected(self):
        self.insert('Released Josh Johnson')
        evidence = self.load()
        evidence['events'][0]['observed_utc']='2026-11-23T12:00:00Z'
        with self.assertRaisesRegex(ValueError,'ROSTER_REPLAY_EVENT_OUTSIDE_WINDOW'):
            rp.resolve(self.replay(snapshot({}),evidence))

    def test_builder_attaches_replay_and_marks_research_only(self):
        self.insert('Placed Carson Beck on injured reserve')
        snap = snapshot({})
        snap['schedule']['gameday']='2026-11-22'
        snap['evaluation']={'verified': True, 'unverified_inputs': []}
        rows = []
        for side in ('away','home'):
            roster = snap['rosters'][side]
            for player in roster['membership']['players']:
                rows.append({'team':roster['team'], 'week':11, 'gsis_id':player['gsis_id'],
                             'full_name':player['name'], 'position':player['position'],
                             'status':player['status'], 'status_description_abbr':None})
        audit = Path(self.tmp.name)/'audit.json'
        feed = {'fetched_utc':BASE,'stored_missing':['fixture gap'],'items':1,'pages':1}
        builder.attach_reconstructed_membership(snap,rows,{'fetched_utc':BASE,'url':'fixture','sha256':'a'*64},
                                                self.db,CUTOFF,audit,feed)
        self.assertFalse(snap['evaluation']['verified'])
        self.assertEqual(snap['evaluation']['class'],'roster_reconstruction_research')
        self.assertEqual(rp.resolved_qb1(rp.resolve(snap)['away']),JOHNSON)
        captured = json.loads(audit.read_text())
        self.assertEqual(captured['away']['events'][0]['source_sha256'],
                         events.digest(captured['away']['events'][0]['source_row']))

    def test_a_complete_feed_fetched_before_the_cutoff_keeps_the_snapshot_verified(self):
        self.insert('Placed Carson Beck on injured reserve')
        snap = snapshot({})
        snap['schedule']['gameday']='2026-11-22'
        snap['evaluation']={'verified': True, 'unverified_inputs': []}
        rows = []
        for side in ('away','home'):
            roster = snap['rosters'][side]
            for player in roster['membership']['players']:
                rows.append({'team':roster['team'], 'week':11, 'gsis_id':player['gsis_id'],
                             'full_name':player['name'], 'position':player['position'],
                             'status':player['status'], 'status_description_abbr':None})
        audit = Path(self.tmp.name)/'audit-complete.json'
        feed = {'fetched_utc':BASE,'stored_missing':[],'items':1,'pages':1}
        builder.attach_reconstructed_membership(snap,rows,{'fetched_utc':BASE,'url':'fixture','sha256':'a'*64},
                                                self.db,CUTOFF,audit,feed)
        self.assertTrue(snap['evaluation']['verified'])
        self.assertEqual(snap['evaluation']['unverified_inputs'],[])

    def test_official_capture_reaches_shared_resolver_without_espn(self):
        import official_team_transactions as official
        from datetime import datetime, timezone

        class Fetch:
            def fetch_text(self, url, retry=False):
                row = ('<tr><td>11/20</td><td>Placed QB Carson Beck on Injured Reserve.</td></tr>'
                       if 'azcardinals' in url else '')
                return '<table>' + row + '<tr><td>11/18</td><td>Previous transaction</td></tr></table>'

        clock = lambda: datetime(2026, 11, 22, 10, tzinfo=timezone.utc)
        self.assertEqual([], official.collect(self.db,
            {'ARI': 'https://www.azcardinals.com', 'KC': 'https://www.chiefs.com'},
            2026, Fetch(), clock=clock)[1])
        snap = snapshot({})
        snap['schedule']['gameday'] = '2026-11-22'
        snap['evaluation'] = {'verified': True, 'unverified_inputs': []}
        rows = []
        for roster in snap['rosters'].values():
            for player in roster['membership']['players']:
                rows.append({'team': roster['team'], 'week': 11, 'gsis_id': player['gsis_id'],
                             'full_name': player['name'], 'position': player['position'],
                             'status': player['status'], 'status_description_abbr': None})
        audit = Path(self.tmp.name) / 'official-audit.json'
        builder.attach_reconstructed_membership(snap, rows, {'fetched_utc': BASE, 'url': 'fixture', 'sha256': 'a'*64},
            self.db, CUTOFF, audit, {'source': 'official_team', 'coverage_verified': False})
        self.assertFalse(snap['evaluation']['verified'])
        self.assertEqual(rp.resolved_qb1(rp.resolve(snap)['away']), JOHNSON)
        captured = json.loads(audit.read_text())
        self.assertEqual(1, len(captured['away']['espn_reconciliation']['official_only']))
        self.assertEqual('official_team', captured['away']['source'])

    def test_reconciled_builder_uses_effective_boundary_not_later_download(self):
        import official_team_transactions as official
        from datetime import datetime, timezone

        class Fetch:
            def fetch_text(self, url, retry=False):
                row = ('<tr><td>11/20</td><td>Placed QB Carson Beck on Injured Reserve.</td></tr>'
                       if 'azcardinals' in url else '')
                return '<table>' + row + '<tr><td>11/18</td><td>Previous transaction</td></tr></table>'

        clock = lambda: datetime(2026, 11, 22, 10, tzinfo=timezone.utc)
        self.assertEqual([], official.collect(self.db,
            {'ARI': 'https://www.azcardinals.com', 'KC': 'https://www.chiefs.com'},
            2026, Fetch(), clock=clock)[1])
        snap = snapshot({})
        snap['schedule']['gameday'] = '2026-11-22'
        snap['evaluation'] = {'verified': True, 'unverified_inputs': []}
        rows = []
        for roster in snap['rosters'].values():
            for player in roster['membership']['players']:
                rows.append({'team': roster['team'], 'week': 11, 'gsis_id': player['gsis_id'],
                             'full_name': player['name'], 'position': player['position'],
                             'status': player['status'], 'status_description_abbr': None})
        feed = {'source': 'official_reconciled', 'coverage_verified': False}
        meta = {'fetched_utc': '2026-11-21T12:00:00Z', 'url': 'fixture', 'sha256': 'a'*64}
        audit = Path(self.tmp.name) / 'reconciled-audit.json'
        with self.assertRaisesRegex(ValueError, 'ROSTER_BASELINE_EFFECTIVE_TIME_REQUIRED'):
            builder.attach_reconstructed_membership(deepcopy(snap), rows, meta, self.db, CUTOFF, audit, feed)
        self.assertFalse(audit.exists())
        with self.assertRaisesRegex(ValueError, 'ROSTER_BASELINE_AFTER_CUTOFF'):
            builder.attach_reconstructed_membership(deepcopy(snap), rows, dict(meta, fetched_utc='2026-11-23T00:00:00Z',
                effective_utc=BASE, effective_basis='fixture'), self.db, CUTOFF, audit, feed)
        builder.attach_reconstructed_membership(snap, rows, dict(meta, effective_utc=BASE, effective_basis='fixture'),
            self.db, CUTOFF, audit, feed)
        self.assertFalse(snap['evaluation']['verified'])
        self.assertEqual(rp.resolved_qb1(rp.resolve(snap)['away']), JOHNSON)
        captured = json.loads(audit.read_text())['away']
        self.assertEqual(BASE,captured['baseline_at'])
        self.assertEqual(meta['fetched_utc'],captured['baseline_acquired_at'])
        self.assertEqual(1,len(captured['events']))
        self.assertTrue(captured['coverage_gaps'])
        self.assertEqual('official_reconciled',captured['source'])

    def test_baseline_hash_and_prior_week_inactive_expiry(self):
        import pandas as pd
        path = Path(self.tmp.name)/'weekly.parquet'
        pd.DataFrame([{'team':'ARI','week':10,'gsis_id':BECK,'full_name':'Carson Beck','position':'QB',
                       'status':'INA','status_description_abbr':'Inactive'}]).to_parquet(path)
        manifest = Path(self.tmp.name)/'manifest.json'
        payload = {'membership_source':'nflverse','games':[{'game_id':'2026_10_ARI_KC'}],
                   'sources':{'weekly_roster':{'path':str(path),'url':'fixture','fetched_utc':BASE,'sha256':builder.file_sha256(path)}}}
        manifest.write_text(json.dumps(payload))
        rows, captures, sources = builder.load_roster_baseline(manifest,2026,11,['ARI'])
        self.assertEqual((rows[0]['week'],rows[0]['status']),(11,'ACT'))
        self.assertEqual(captures,{})
        self.assertEqual(sources['weekly_roster']['baseline_week'],10)
        payload['sources']['weekly_roster']['sha256']='wrong'
        manifest.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError,'ROSTER_BASELINE_HASH_MISMATCH'):
            builder.load_roster_baseline(manifest,2026,11,['ARI'])

    def test_reference_comparison_uses_distinct_membership_and_eligibility(self):
        self.insert('Placed Carson Beck on injured reserve')
        base = snapshot({})
        candidate = self.replay(deepcopy(base),self.load())
        reference = deepcopy(base)
        set_status(reference,'away',BECK,'RES')
        for side in ('away','home'):
            reference['rosters'][side]['membership']['source']='https://example.com/roster'
        result = compare(base,candidate,reference)
        ari=result['teams']['ARI']
        self.assertIn(BECK,ari['baseline_active']['false_positive_ids'])
        self.assertEqual(ari['candidate_active']['precision'],1.0)
        self.assertEqual(ari['candidate_active']['recall'],1.0)
        reference['as_of']='2026-11-22T18:00:00Z'
        with self.assertRaisesRegex(ValueError,'cutoff gap'):
            compare(base,candidate,reference)


if __name__ == '__main__':
    unittest.main()
