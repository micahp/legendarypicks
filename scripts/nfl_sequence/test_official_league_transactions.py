"""Matched public-row fixtures, pagination, integrity and existing resolver tests."""
import sqlite3
import tempfile
import unittest
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]), str(HERE.parents[1]/'backend')]
import official_league_transactions as league
import official_team_transactions as team
import official_transaction_replay as replay
import roster_resolution

# Reduced transcriptions of the November 25-30, 2026 official tables.
# Not raw HTML captures. The aliases in this synthetic crosswalk are explicit.
RAMS = """<table><tr><td>11/28</td><td>Placed OL Bill Murray and TE Davis Allen on Injured Reserve. Signed TE Jack Stoll to Active Roster off 49ers' Practice Squad. Signed WR Brennan Presley to Active Roster from Practice Squad. Signed OL Wyatt Bowles to Practice squad.</td></tr>
<tr><td>11/25</td><td>Activated OL Justin Dedich and DE Kobie Turner from Injured Reserve. Activated WR Brennan Presley from Practice Squad (standard elevation).</td></tr>
<tr><td>11/21</td><td>Older transaction</td></tr></table>"""
CHIEFS = """<table><tr><td>11/28</td><td>Cam Ross (WR) signed to the Practice Squad.</td></tr>
<tr><td>11/24</td><td>Older transaction</td></tr></table>"""
EMPTY = '<h2>No Transactions Available</h2><p>No Results.</p>'
START = '2026-11-24T01:00:00Z'
END = '2026-11-30T20:00:00Z'
CLOCK = lambda: datetime(2026,11,30,18,tzinfo=timezone.utc)


def page(rows, next_link=None):
    result = '<table><tr>'+''.join(f'<th>{h}</th>' for h in league.HEADER)+'</tr>'
    for row in rows:
        result += '<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>'
    result += '</table>'
    if next_link:
        result += f'<a href="{next_link}">Next Page</a>'
    return result


class Fetch:
    def __init__(self):
        self.calls = []

    def fetch_text(self,url,retry=False):
        self.calls.append(url)
        if 'therams.com' in url:
            return RAMS
        if 'chiefs.com' in url:
            return CHIEFS
        if '/signings/' in url:
            if '?after=' in url:
                return page([('--','Bills','11/23','Older Player','','Practice Squad')])
            return page([('--','Rams Rams','11/28','Wyatt Bowles','','Practice Squad'),
                         ('--','Rams Rams','11/28','Brennan Presley','','Free Agent Signing'),
                         ('--','Rams Rams','11/28','Jack Stoll','','Free Agent Signing'),
                         ('--','Chiefs Chiefs','11/28','Cameron Ross','','Practice Squad')], '?after=cursor')
        if '/reserve-list/' in url:
            return page([('Rams Rams','Rams Rams','11/28','Davis Allen','','Reserve/Injured'),
                         ('Rams Rams','Rams Rams','11/28','Bill Murray','','Reserve/Injured')])
        return EMPTY


class LeagueComparison(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name)/'db.sqlite'
        self.people = [('Bill Murray','m','OL'),('Davis Allen','a','TE'),('Jack Stoll','s','TE'),
                       ('Brennan Presley','p','WR'),('Wyatt Bowles','b','OL'),('Justin Dedich','d','OL'),
                       ('Kobie Turner','t','DE'),('Cam Ross','r','WR'),('Cameron Ross','r','WR')]
        with sqlite3.connect(self.db) as con:
            con.execute('CREATE TABLE players (name TEXT,nfl_gsis_id TEXT,position TEXT,league TEXT)')
            con.executemany("INSERT INTO players VALUES(?,?,?,'nfl')",self.people)
        self.fetch = Fetch()

    def capture(self):
        result = league.collect(self.db,'2026-11-24','2026-11-30',self.fetch,clock=CLOCK)
        self.assertEqual(7,result['pages'])
        self.assertFalse(result['complete'])
        self.assertEqual([],team.collect(self.db,{'LAR':'https://www.therams.com','KC':'https://www.chiefs.com'},
                         2026,self.fetch,clock=CLOCK)[1])

    def evidence(self,club, cutoff=END):
        # Use previous game November 22 so the November 25 elevation belongs
        # to the target game, rather than incorrectly applying to week 13.
        args = (self.db,club,START,cutoff,'2026_12_KC_LA','2026-11-30','2026-11-22')
        return replay.load_league_events(*args),replay.load_events(*args)

    def test_matched_events_and_missing_activations(self):
        self.capture()
        la,tl = self.evidence('LA')
        kc,tk = self.evidence('KC')
        # The club's 11/24 row is deliberately on the baseline date.
        # It must stay ambiguous even though it is outside the comparison window.
        l = replay.compare_league_team(la,tl)
        k = replay.compare_league_team(kc,tk)
        self.assertEqual(5,l['matched'])
        self.assertEqual(1,k['matched'])
        self.assertEqual([],l['league_only']+k['league_only'])
        self.assertEqual({'activation','elevation'},{r[3] for r in l['team_only']})
        self.assertEqual(3,len(l['team_only']))
        self.assertEqual([],la['unresolved'])
        self.assertFalse(l['complete'])
        # Shared resolver sees both league and club events, not just normalized rows.
        roster = []
        for name,pid,pos in self.people[:7]:
            roster.append({'name':name,'gsis_id':pid,'pos':pos,'membership':
                           'RESERVE' if pid in ('d','t') else ('PRACTICE_SQUAD' if pid=='p' else 'ACTIVE_ROSTER'),
                           'observed_utc':START,'depth_rank':1})
        resolved = roster_resolution.resolve_team('2026_12_KC_LA','LAR',END,roster,la['events'],[])
        by_id = {p['gsis_id']:p for p in resolved['players']}
        self.assertEqual('RESERVE',by_id['m']['membership'])
        self.assertEqual('ACTIVE_ROSTER',by_id['s']['membership'])
        self.assertEqual('RESERVE',by_id['d']['membership'])

    def test_reconcile_reproduces_nine_events_without_duplicate_membership(self):
        self.capture()
        la, tl = self.evidence('LA')
        kc, tk = self.evidence('KC')
        params = dict(baseline_at=START, cutoff=END, game_id='2026_12_KC_LA')
        l = replay.reconcile_official(la, tl, team='LA', **params)
        k = replay.reconcile_official(kc, tk, team='KC', **params)
        self.assertEqual(9, len(l['events']) + len(k['events']))
        self.assertEqual(6, sum(len(e['corroboration']) == 2 for e in l['events'] + k['events']))
        self.assertEqual([], l['unresolved'])
        self.assertTrue(k['unresolved'])  # baseline-day ambiguity remains visible
        self.assertTrue(l['coverage_verified'])  # both logs stored, no gaps
        disagreements = ('league_only', 'team_only', 'league_unresolved', 'team_unresolved')
        self.assertEqual(not any(l['comparison'][k] for k in disagreements), l['comparison']['complete'])
        roster = []
        for name,pid,pos in self.people[:7]:
            roster.append({'name':name,'gsis_id':pid,'pos':pos,'membership':
                           'RESERVE' if pid in ('d','t') else ('PRACTICE_SQUAD' if pid=='p' else 'ACTIVE_ROSTER'),
                           'observed_utc':START,'depth_rank':1})
        resolved = roster_resolution.resolve_team('2026_12_KC_LA','LAR',END,roster,l['events'],[])
        players = {p['gsis_id']:p for p in resolved['players']}
        self.assertEqual('ACTIVE_ROSTER', players['d']['membership'])
        self.assertEqual('ACTIVE_ROSTER', players['t']['membership'])
        self.assertEqual('ACTIVE_ROSTER', players['p']['membership'])
        self.assertEqual([],resolved['blocks'])

    def test_reconcile_conflict_and_source_absence(self):
        self.capture()
        la, tl = self.evidence('LA')
        params = dict(team='LA',baseline_at=START,cutoff=END,game_id='2026_12_KC_LA')
        first = la['events'][0]
        opposite = dict(first,kind='release',id='conflict')
        result = replay.reconcile_official(la,dict(tl,events=tl['events']+[opposite]),**params)
        self.assertTrue(any(g['reason']=='cross_source_same_day_conflict' for g in result['unresolved']))
        missing = {'events':[],'unresolved':[{'reason':'league_transaction_catalog_missing'}]}
        result = replay.reconcile_official(missing,tl,**params)
        self.assertEqual(len(tl['events']),len(result['events']))
        self.assertTrue(result['coverage_gaps'])
        self.assertFalse(result['coverage_verified'])

    def test_cutoff_and_tampered_page(self):
        self.capture()
        self.assertTrue(self.evidence('LA','2026-11-30T17:00:00Z')[0]['unresolved'])
        with sqlite3.connect(self.db) as con:
            con.execute('UPDATE official_team_transaction_content SET html_gzip=?',(b'bad gzip',))
        with self.assertRaises((ValueError,OSError,EOFError)):
            self.evidence('LA')

    def test_missing_or_looped_pagination_refused(self):
        class Loop(Fetch):
            def fetch_text(self,url,retry=False):
                return page([('--','Rams','11/28','A','','Practice Squad')],'?after=cursor')
        with self.assertRaisesRegex(ValueError,'duplicate|loop'):
            league.collect(self.db,'2026-11-24','2026-11-30',Loop(),clock=CLOCK)
        with self.assertRaisesRegex(ValueError,'missing'):
            league.parse_page('<html>unavailable</html>','other','2026-11',league.BASE+'other/2026/11')
        with sqlite3.connect(self.db) as con:
            self.assertEqual(0,con.execute('SELECT count(*) FROM official_league_transaction_batches').fetchone()[0])

    def test_next_cursor_is_percent_encoded(self):
        url = league.BASE + 'signings/2026/11'
        href = '/transactions/league/signings/2026/11?after=AAAH6gAAAAsAAAAZAAAAAAAOqdg='
        self.assertEqual(league.next_target(url, href),
                         'https://www.nfl.com/transactions/league/signings/2026/11?after=AAAH6gAAAAsAAAAZAAAAAAAOqdg%3D')
        with self.assertRaises(ValueError):
            league.next_target(url, '/transactions/league/signings/2026/11')

    def test_trade_and_unknown_label(self):
        row = {'from':'KC','to':'LAR','transaction':'Traded'}
        self.assertEqual(['trade_away'],replay.league_actions(row,'KC'))
        self.assertEqual(['signing_active'],replay.league_actions(row,'LAR'))
        self.assertIsNone(replay.league_actions(dict(row,transaction='Unknown status'),'KC'))


if __name__ == '__main__':
    unittest.main()
