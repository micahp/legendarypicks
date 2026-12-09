import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
import hashlib

import official_weekly_injury_report as report
import roster_preflight


class OfficialWeeklyInjuryReportTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = datetime(2026, 12, 3, 5, 43, tzinfo=timezone.utc)
        self.document = '<script type="application/ld+json">' + json.dumps({
            '@type': 'NewsArticle',
            'headline': 'NFL Week 13 injury report: Player statuses for all 14 games of the 2026 season',
            'datePublished': '2026-12-02T18:49:58Z',
            'dateModified': '2026-12-02T21:21:01Z',
            'articleBody': ('NFL.com tracks player statuses for all 14 games in Week 13 of the 2026 NFL season.\n\n'
                            'CHIEFS\nOUT: G Trey Smith (ankle)\n\nRAMS\nOUT: OL Coleman Shelton (hamstring)'),
        }) + '</script>'

    def test_parses_cutoff_valid_week_and_team_statuses(self):
        parsed = report.parse_document(self.document, 2026, 13, self.cutoff)
        self.assertEqual(parsed['teams'], ['KC', 'LAR'])
        self.assertEqual(parsed['players'], [
            {'team': 'KC', 'name': 'Trey Smith', 'report_status': 'Out'},
            {'team': 'LAR', 'name': 'Coleman Shelton', 'report_status': 'Out'},
        ])

    def test_refuses_report_modified_after_cutoff(self):
        document = self.document.replace('2026-12-02T21:21:01Z', '2026-12-03T06:00:00Z')
        with self.assertRaisesRegex(ValueError, 'AFTER_CUTOFF'):
            report.parse_document(document, 2026, 13, self.cutoff)

    def test_player_list_commas_inside_injury_text_do_not_split_names(self):
        document = self.document.replace('G Trey Smith (ankle)', 'G Trey Smith (ankle, foot), QB Patrick Mahomes (knee)')
        parsed = report.parse_document(document, 2026, 13, self.cutoff)
        self.assertEqual([p['name'] for p in parsed['players']], ['Trey Smith', 'Patrick Mahomes', 'Coleman Shelton'])

    def test_an_unclosed_status_note_keeps_the_player_and_records_the_repair(self):
        # The publisher's own text for Week 13 read 'OUT: TE Colston Loveland (knee(' and failed the whole report.
        document = self.document.replace('G Trey Smith (ankle)', 'TE Colston Loveland (knee(')
        parsed = report.parse_document(document, 2026, 13, self.cutoff)
        self.assertEqual(parsed['players'][0], {'team': 'KC', 'name': 'Colston Loveland', 'report_status': 'Out'})
        self.assertEqual(parsed['source_repairs'], ['OUT: TE Colston Loveland (knee('])

    def test_a_stray_closing_parenthesis_is_still_refused(self):
        document = self.document.replace('G Trey Smith (ankle)', 'G Trey Smith (ankle))')
        with self.assertRaisesRegex(ValueError, 'UNBALANCED_PARENS'):
            report.parse_document(document, 2026, 13, self.cutoff)

    def test_official_complete_report_clears_stale_status_and_marks_trey_out(self):
        snap = {'pregame_snapshot': {'schedule': {'game_id': '2026_13_KC_LA'}, 'rosters': {
            'away': {'team': 'KC', 'membership': {'players': [
                {'gsis_id': '00-0036660', 'name': 'Trey Smith'},
                {'gsis_id': '00-0038134', 'name': 'Kenneth Walker III'},
            ]}, 'injury_report': {
                'players': [{'gsis_id': '00-0038134', 'team': 'KC', 'report_status': 'Out',
                             'rotowire_status': 'INACTIVE'}],
                'unscoped_inactives': [{'gsis_id': '00-0038134', 'team': 'KC'}],
            }},
            'home': {'team': 'LAR', 'membership': {'players': [
                {'gsis_id': '00-0034567', 'name': 'Coleman Shelton'},
            ]}, 'injury_report': None},
        }}}
        shared = snap['pregame_snapshot']['rosters']['away']['injury_report']
        snap['pregame_snapshot']['rosters']['home']['injury_report'] = shared
        parsed = report.parse_document(self.document, 2026, 13, self.cutoff)
        parsed['sha256'] = 'a' * 64

        report.apply(snap, parsed)

        rows = {p['gsis_id']: p for p in shared['players']}
        self.assertNotIn('00-0038134', rows)
        self.assertEqual(rows['00-0036660']['report_status'], 'Out')
        self.assertEqual(rows['00-0036660']['source'], 'official_nfl_weekly_report')
        self.assertEqual(shared['unscoped_inactives'], [])
        self.assertEqual(shared['official_complete_teams'], ['KC', 'LAR'])

    def test_frozen_tnf_snapshot_resolves_trey_out_and_walker_eligible(self):
        path = Path(__file__).resolve().parents[2] / 'docs/research/tnf-2026-12-03/snapshot/prospective-merged.json'
        snapshot = json.loads(path.read_text())
        document = self.document.encode()
        parsed = report.parse_document(document.decode(), 2026, 13,
                                       datetime.fromisoformat(snapshot['pregame_snapshot']['as_of'].replace('Z', '+00:00')))
        parsed['sha256'] = hashlib.sha256(document).hexdigest()

        report.apply(snapshot, parsed)
        resolved = roster_preflight.resolve(snapshot)
        players = {p['gsis_id']: p for p in resolved['away']['players']}

        self.assertFalse(players['00-0036660']['official_eligible'])
        self.assertEqual(players['00-0036660']['exclusion_reason'], 'injury_out')
        self.assertTrue(players['00-0038134']['official_eligible'])
        self.assertIsNone(players['00-0038134']['exclusion_reason'])


if __name__ == '__main__':
    unittest.main()
