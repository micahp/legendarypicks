"""Direct current-roster capture and existing builder integration (offline)."""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import official_current_roster as current
import build_current_snapshots as builder

NOW = datetime(2026,12,1,13,tzinfo=timezone.utc)
CUTOFF = '2026-12-01T13:01:00Z'

def table(section,rows):
    return '<h4>'+section+'</h4><table><caption>'+section+'</caption><tr>'+''.join(
        '<th>'+x+'</th>' for x in current.HEADER)+'</tr>'+''.join(
        '<tr>'+''.join('<td>'+x+'</td>' for x in (name,str(i),pos,'6-0','200','24','1','School'))+'</tr>'
        for i,(name,pos) in enumerate(rows))+'</table>'

def fixture(prefix):
    active = [(prefix+' Player '+str(i),'WR') for i in range(53)]
    reserve = [(prefix+' Reserve','K')]
    practice = [(prefix+' Practice','K')]
    return table('Active',active)+table('Reserve/Injured',reserve)+table('Practice Squad',practice), active+reserve+practice

class OfficialCurrent(unittest.TestCase):
    def test_direct_builder_capture_without_transaction_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/'test.db'
            la, lar = fixture('LA')
            kc, kcr = fixture('KC')
            with sqlite3.connect(db) as con:
                con.execute('CREATE TABLE players (id INTEGER PRIMARY KEY,name TEXT,nfl_gsis_id TEXT,league TEXT,team TEXT,position TEXT)')
                con.execute('CREATE TABLE name_alias (player_id INTEGER, alias_norm TEXT)')
                con.execute('CREATE TABLE unresolved_players (id INTEGER PRIMARY KEY, source TEXT, raw_name TEXT, league TEXT, team TEXT, first_seen TEXT, count INTEGER DEFAULT 1)')
                con.executemany("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES(?,?,'nfl',?,?)",
                                [(name,str(i),'LAR',pos) for i,(name,pos) in enumerate(lar)]+
                                [(name,str(len(lar)+i),'KC',pos) for i,(name,pos) in enumerate(kcr)])
            class Fetch:
                def fetch_text(self,url,retry=False):
                    return la if 'therams.com' in url else kc
                def json(self,*a,**k):
                    raise AssertionError('no transaction or ESPN request')
            original = current.capture
            with patch.object(current,'capture',side_effect=lambda *a, **k: original(*a,clock=lambda:NOW,**k)):
                rows,captures,meta = builder.capture_membership_inputs('official-current',
                    SimpleNamespace(db=db,week=13),['KC','LA'],Path(tmp),NOW,Fetch())
            self.assertEqual(110,len(rows))
            self.assertEqual({'official_current_rosters'},set(meta))
            snap = {'schedule':{'week':13},'rosters':{'away':{'team':'KC'},'home':{'team':'LAR'}},
                    'evaluation':{'verified':True,'unverified_inputs':[]}}
            current.attach(snap,captures,CUTOFF)
            self.assertEqual(55,len(snap['rosters']['home']['membership']['players']))
            self.assertEqual(0,snap['evaluation']['official_current_evidence']['unaccepted_identities'])  # spine matches are verified
            self.assertTrue(snap['evaluation']['verified'])  # spine-only identities are verified
            with self.assertRaisesRegex(ValueError,'AFTER_CUTOFF'):
                current.attach(snap,captures,'2026-12-01T12:59:59Z')
            Path(captures['LA']['path']).write_text('changed')
            with self.assertRaisesRegex(ValueError,'HASH_MISMATCH'):
                current.attach(snap,captures,CUTOFF)

    def test_incomplete_unknown_and_ambiguous_pages_refused(self):
        page, _ = fixture('LA')
        with self.assertRaisesRegex(ValueError,'COUNT_INVALID'):
            current.parse_roster(table('Active',[('Only Player','K')]))
        with self.assertRaisesRegex(ValueError,'UNKNOWN_OR_DUPLICATE_SECTION'):
            current.parse_roster(page+table('Unknown status',[('New Player','K')]))
        active = [('Act Player '+str(i),'WR') for i in range(49)]
        practice19 = [('Ps Player '+str(i),'WR') for i in range(19)]
        parsed = current.parse_roster(table('Active',active)+table('Practice Squad',practice19))
        self.assertEqual(19, sum(r['status'] == 'DEV' for r in parsed))  # BAL 2026-12-20: 19 listed, accepted
        practice23 = [('Ps Player '+str(i),'WR') for i in range(23)]
        with self.assertRaisesRegex(ValueError,'COUNT_INVALID'):
            current.parse_roster(table('Active',active)+table('Practice Squad',practice23))
        traded = current.parse_roster(page+table('TRD',[('Traded Player','LB')]))
        self.assertEqual(['TRD'], [r['status'] for r in traded if r['name'] == 'Traded Player'])  # MIN 2026-12-20
        rows = current.parse_roster(page)
        with sqlite3.connect(':memory:') as empty:
            empty.row_factory = sqlite3.Row
            empty.execute('CREATE TABLE players (id INTEGER PRIMARY KEY,name TEXT,nfl_gsis_id TEXT,league TEXT,team TEXT,position TEXT)')
            empty.execute('CREATE TABLE name_alias (player_id INTEGER, alias_norm TEXT)')
            empty.execute('CREATE TABLE unresolved_players (id INTEGER PRIMARY KEY, source TEXT, raw_name TEXT, league TEXT, team TEXT, first_seen TEXT, count INTEGER DEFAULT 1)')
            with self.assertRaisesRegex(ValueError,'UNMATCHED'):
                current.resolve_identities(rows,empty,'KC')

class OfficialIdentityEvidence(unittest.TestCase):
    def memory_db(self):
        con = sqlite3.connect(':memory:')
        con.row_factory = sqlite3.Row
        con.execute('CREATE TABLE players (id INTEGER PRIMARY KEY,name TEXT,nfl_gsis_id TEXT,league TEXT,team TEXT,position TEXT)')
        con.execute('CREATE TABLE name_alias (player_id INTEGER, alias_norm TEXT)')
        con.execute('CREATE TABLE unresolved_players (id INTEGER PRIMARY KEY, source TEXT, raw_name TEXT, league TEXT, team TEXT, first_seen TEXT, count INTEGER DEFAULT 1)')
        return con

    def test_stored_other_club_is_recorded_and_the_page_sets_current_club(self):
        con = self.memory_db()
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('Kenneth Walker','00-0033695','nfl','JAX','RB')")
        out = current.resolve_identities([{'name': 'Kenneth Walker', 'status': 'ACT', 'position': 'RB'}], con, 'KC')
        self.assertEqual(('00-0033695', 'JAX', 'KC'), (out[0]['gsis_id'], out[0]['stored_team'], out[0]['page_club']))

    def test_same_name_different_position_is_a_different_person(self):
        con = self.memory_db()
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('David Long Jr.','00-0035292','nfl','DET','ILB')")
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('David Long','00-0035665','nfl','LAR','CB')")
        out = current.resolve_identities([{'name': 'David Long Jr.', 'status': 'DEV', 'position': 'CB'}], con, 'LAR')
        self.assertEqual('00-0035665', out[0]['gsis_id'])
        self.assertEqual('name_and_position', out[0]['identity_basis'])

    def test_override_wins_over_a_name_match_to_a_different_player(self):
        # BAL 2026-12-20: the name match chose the father; the override names the son's GSIS.
        con = self.memory_db()
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('Lardarius Webb','00-0027060','nfl','BAL','CB')")
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('Ladarius Webb Jr.','00-0040993','nfl','BAL','DB')")
        row = [{'name': 'Lardarius Webb Jr.', 'status': 'DEV', 'position': 'CB'}]
        out = current.resolve_identities(row, con, 'BAL', overrides={('BAL', 'Lardarius Webb Jr.'): '00-0040993'})
        self.assertEqual(('00-0040993', 'owner_confirmed_override'), (out[0]['gsis_id'], out[0]['identity_basis']))

    def test_name_with_no_position_match_refuses(self):
        con = self.memory_db()
        con.execute("INSERT INTO players(name,nfl_gsis_id,league,team,position) VALUES('David Long Jr.','00-0035292','nfl','DET','ILB')")
        with self.assertRaisesRegex(ValueError, 'UNMATCHED'):
            current.resolve_identities([{'name': 'David Long Jr.', 'status': 'DEV', 'position': 'CB'}], con, 'LAR')

if __name__ == '__main__':
    unittest.main()
