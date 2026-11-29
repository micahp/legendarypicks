import unittest

from reconcile_rating_identities import reconcile, REQUIRED


class RatingIdentityTests(unittest.TestCase):
    def setUp(self):
        def team(code, *ids):
            return {'schema': 'lp-nfl-resolved-roster-2', 'team': code,
                    'players': [{'gsis_id': pid, 'official_eligible': True,
                                 'membership': 'ACTIVE_ROSTER', 'exclusion_reason': None}
                                for pid in ids]}
        self.snapshot = {'as_of': '2026-11-29T12:00:00Z',
                         'schedule': {'season': 2026, 'week': 12, 'game_type': 'REG',
                                      'home_team': 'LAR', 'away_team': 'IND'},
                         'roster_resolution': {'home': team('LAR', 'a', 'b'), 'away': team('IND', 'c')}}
        self.columns = [*REQUIRED, 'espn_id', 'pfr_id', 'draft_year', 'status']
        self.identities = [{'gsis_id': 'a', 'display_name': 'Existing A', 'espn_id': '10'},
                           {'gsis_id': 'c', 'display_name': 'Existing C'}]
        self.weekly = [{'gsis_id': 'b', 'full_name': 'B Jr.', 'position': 'RB',
                        'birth_date': '2001-01-02', 'height': '5-11', 'weight': '210',
                        'years_exp': '0', 'espn_id': '11', 'season': '2026', 'week': '12',
                        'game_type': 'REG', 'team': 'LA', 'status': 'DEV'}]

    def run_reconcile(self):
        return reconcile(self.snapshot, self.columns, self.identities, self.weekly,
                         lambda team: 'LAR' if team == 'LA' else team)

    def test_exact_id_preserves_originals_and_source_fields(self):
        rows, audit = self.run_reconcile()
        self.assertEqual(rows[:2], self.identities)
        self.assertEqual(len(audit), 1)
        self.assertEqual(rows[2]['gsis_id'], 'b')
        self.assertEqual(rows[2]['height'], '71')
        self.assertEqual(rows[2]['years_of_experience'], '0')
        self.assertEqual(rows[2]['status'], 'DEV')
        self.assertEqual(rows[2]['draft_year'], '')
        self.assertEqual(audit[0]['source_row'], self.weekly[0])

    def test_no_name_matching_or_wrong_week(self):
        self.weekly[0]['gsis_id'] = 'other'
        with self.assertRaisesRegex(ValueError, 'weekly_row_count:0'):
            self.run_reconcile()
        self.weekly[0].update(gsis_id='b', week='13')
        with self.assertRaisesRegex(ValueError, 'weekly_row_count:0'):
            self.run_reconcile()

    def test_wrong_team_and_duplicate_rows_fail(self):
        self.weekly[0]['team'] = 'IND'
        with self.assertRaisesRegex(ValueError, 'weekly_team_mismatch'):
            self.run_reconcile()
        self.weekly[0]['team'] = 'LA'
        self.weekly.append(dict(self.weekly[0]))
        with self.assertRaisesRegex(ValueError, 'weekly_row_count:2'):
            self.run_reconcile()

    def test_secondary_id_collision_and_missing_mass_fail(self):
        self.weekly[0]['espn_id'] = '10'
        with self.assertRaisesRegex(ValueError, 'secondary_id_conflict:espn_id'):
            self.run_reconcile()
        self.weekly[0].update(espn_id='11', weight='')
        with self.assertRaisesRegex(ValueError, 'missing_published_fields:weight'):
            self.run_reconcile()

    def test_ineligible_player_not_added(self):
        self.snapshot['roster_resolution']['home']['players'][1]['official_eligible'] = False
        rows, audit = self.run_reconcile()
        self.assertEqual(rows, self.identities)
        self.assertEqual(audit, [])


if __name__ == '__main__':
    unittest.main()
