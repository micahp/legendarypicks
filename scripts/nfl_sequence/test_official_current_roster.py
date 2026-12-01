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
                con.execute('CREATE TABLE players (name TEXT,nfl_gsis_id TEXT,league TEXT)')
                con.executemany("INSERT INTO players VALUES(?,?,'nfl')",[(name,str(i)) for i,(name,_) in enumerate(lar+kcr)])
            class Fetch:
                def fetch_text(self,url,retry=False):
                    return la if 'therams.com' in url else kc
                def json(self,*a,**k):
                    raise AssertionError('no transaction or ESPN request')
            original = current.capture
            with patch.object(current,'capture',side_effect=lambda *a: original(*a,clock=lambda:NOW)):
                rows,captures,meta = builder.capture_membership_inputs('official-current',
                    SimpleNamespace(db=db,week=13),['KC','LA'],Path(tmp),NOW,Fetch())
            self.assertEqual(110,len(rows))
            self.assertEqual({'official_current_rosters'},set(meta))
            snap = {'schedule':{'week':13},'rosters':{'away':{'team':'KC'},'home':{'team':'LAR'}},
                    'evaluation':{'verified':True,'unverified_inputs':[]}}
            current.attach(snap,captures,CUTOFF)
            self.assertEqual(55,len(snap['rosters']['home']['membership']['players']))
            self.assertFalse(snap['evaluation']['verified'])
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
        rows = current.parse_roster(page)
        with self.assertRaisesRegex(ValueError,'UNMATCHED'):
            current.resolve_identities(rows,{})
        with self.assertRaisesRegex(ValueError,'UNMATCHED'):
            current.resolve_identities(rows,{r['name'].lower():{'id1','id2'} for r in rows})

if __name__ == '__main__':
    unittest.main()
