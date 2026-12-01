"""Offline official log capture -> stored source -> normalized event -> comparison."""
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]), str(HERE.parents[1] / 'backend')]
import official_team_transactions as official
import official_transaction_replay as replay

PAGE = """<table><tr><td>11/28</td><td>Placed OL Bill Murray and TE Davis Allen on Injured Reserve. Signed TE Jack Stoll to Active Roster off 49ers' Practice Squad.</td></tr>
<tr><td>11/24</td><td>Fred Johnson (T) signed to an active roster contract.</td></tr></table>"""
BASE = '2026-11-25T01:00:00Z'
CUTOFF = '2026-12-01T12:00:00Z'


class FakeFetch:
    def fetch_text(self, url, retry=False):
        assert url == 'https://www.therams.com/team/transactions/2026'
        return PAGE


class OfficialReplay(unittest.TestCase):
    def test_capture_and_replay_no_espn_network(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'picks.db'
            with sqlite3.connect(db) as con:
                con.execute('CREATE TABLE players (name TEXT, nfl_gsis_id TEXT, position TEXT, league TEXT)')
                con.executemany('INSERT INTO players VALUES (?,?,?,?)', [
                    ('Bill Murray','id1','OL','nfl'), ('Davis Allen','id2','TE','nfl'),
                    ('Jack Stoll','id3','TE','nfl')])
            clock = lambda: datetime(2026,12,1,10,tzinfo=timezone.utc)
            self.assertEqual([], official.collect(db, {'LAR':'https://www.therams.com'}, 2026, FakeFetch(), clock=clock)[1])
            official.collect(db, {'LAR':'https://www.therams.com'}, 2026, FakeFetch(), clock=clock)
            with sqlite3.connect(db) as con:
                self.assertEqual(1, con.execute('SELECT count(*) FROM official_team_transaction_content').fetchone()[0])
            args = (db, 'LA', BASE, CUTOFF, '2026_13_KC_LA','2026-12-03','2026-11-26')
            result = replay.load_events(*args)
            self.assertEqual([], result['unresolved'])
            self.assertEqual({('ir','id1'),('ir','id2'),('signing_active','id3')},
                             {(e['kind'],e['gsis_id']) for e in result['events']})
            self.assertEqual(3, replay.compare(result, {'events':[],'unresolved':[]})['official_only'].__len__())
            self.assertTrue(replay.load_events(db,'LA',BASE,'2026-12-01T09:00:00Z',*args[4:])['unresolved'])
            self.assertTrue(replay.load_events(db,'LA','2026-11-28T01:00:00Z',CUTOFF,*args[4:])['unresolved'])

    def test_name_first_and_multi_player(self):
        ids = {n.lower(): [{'name': n, 'nfl_gsis_id': n, 'position': 'RB'}] for n in ['E.J. Smith','Nate Carter']}
        values, gaps = replay.normalize('E.J. Smith (RB), Nate Carter (RB) activated via Standard Elevation.', ids)
        self.assertEqual([], gaps)
        self.assertEqual(2, len(values))
        self.assertTrue(replay.normalize('Agreed to terms with an unnamed player.', ids)[1])
        self.assertTrue(replay.normalize('Signed RB Unknown to Practice Squad.', ids)[1])

    def test_empty_or_invalid_table_refused(self):
        with self.assertRaises(ValueError):
            official.parse_log('<html>unavailable</html>', 2026)


if __name__ == '__main__':
    unittest.main()
