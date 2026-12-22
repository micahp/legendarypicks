import unittest
from unittest.mock import Mock, patch
from shared_participation import Policy, configure
from snap_update import SnapCounts, SCHEMA

class PersistentLineupTest(unittest.TestCase):
    def test_stints_persist_by_team_and_prepare_does_not_commit(self):
        field = Mock()
        field.sha256 = 'test'
        field.position_prior = {('RB', '11'): 1.0}
        def advance(team, lineup, group, roster, draw, prev_group=None, slots=None):
            pid = team + '-rb'
            return {pid: lineup.get(pid, 0) + 1}, {'status':'ok','slots':{pid:'RB'}}
        field.advance.side_effect = advance
        policy = Policy.__new__(Policy)
        policy.field = field
        policy.rosters = {t: [{'gsis_id': t+'-'+role, 'pos_abb': pos, 'pos_rank': rank}
                              for role, pos, rank in (('qb', 'QB', 1), ('rb', 'RB', 1), ('te', 'TE', 1),
                                                      ('wr1', 'WR', 1), ('wr2', 'WR', 2), ('wr3', 'WR', 3))]
                          for t in ('MIN','BUF')}
        policy.qbs = {t:t+'-qb' for t in ('MIN','BUF')}
        policy.previous = {}
        policy.update = None
        policy.provenance = {'entry_current':False}
        state = {'down':1,'togo':10,'yl':60}
        one = policy.prepare('MIN', state, 1, group='11')
        self.assertEqual(one['lineup']['MIN-rb'], 1)
        self.assertFalse(policy.previous)
        policy.commit(one)
        other = policy.prepare('BUF', state, 2, group='11')
        self.assertEqual(other['lineup']['BUF-rb'], 1)
        policy.commit(other)
        two = policy.prepare('MIN', state, 3, group='11')
        self.assertEqual(two['lineup']['MIN-rb'], 2)

    def test_explicit_ordinary_group_fails_before_sampling_if_roster_cannot_fill(self):
        field = Mock()
        field.position_prior = {('RB', '11'): 1.0}
        policy = Policy.__new__(Policy)
        policy.field = field
        policy.rosters = {'KC': [{'gsis_id': 'qb', 'pos_abb': 'QB', 'pos_rank': 1},
                                  {'gsis_id': 'rb', 'pos_abb': 'RB', 'pos_rank': 1},
                                  {'gsis_id': 'wr', 'pos_abb': 'WR', 'pos_rank': 1}]}
        policy.qbs = {'KC': 'qb'}
        policy.previous = {}
        with self.assertRaisesRegex(ValueError, 'shared_participation_group_unfillable'):
            policy.prepare('KC', {'down': 1, 'togo': 10, 'yl': 60}, 1, group='11')
        field.advance.assert_not_called()


class ParticipationInputCoverageTest(unittest.TestCase):
    def test_snap_counts_must_cover_both_matchup_teams_before_week(self):
        snapshot = {'schedule': {'season': 2026, 'week': 12},
                    'rosters': {'home': {'team': 'MIN'}, 'away': {'team': 'SF'}}}
        resolved = {side: {'roles': [{'role': 'QB1', 'gsis_id': side + '-qb'}]}
                    for side in ('home', 'away')}
        for label, rows, valid in (
                ('foreign_only', [['KC', 10, 60], ['BUF', 10, 60]], False),
                ('empty', [], False),
                ('future_only', [['MIN', 12, 60], ['SF', 13, 60]], False),
                ('one_team', [['MIN', 10, 60]], False),
                ('league_wide', [['MIN', 10, 60], ['SF', 10, 60], ['KC', 10, 60]], True)):
            with self.subTest(label=label):
                field = Mock(seasons=[2025])
                snaps = SnapCounts({'schema': SCHEMA, 'season': 2026,
                                    'team_snaps': rows, 'player_snaps': [], 'active': []}, 'fixture')
                with patch('shared_participation.v1_complete_roster.eligible_ids', return_value=set()), \
                     patch('shared_participation.v1_complete_roster.eligible_rows', side_effect=lambda r: r['roles']), \
                     patch('shared_participation.pf.starter_qb', side_effect=lambda r: r[0]['gsis_id']), \
                     patch('shared_participation.snap_update.apply') as apply:
                    if valid:
                        configure(field, snapshot, snaps, True, resolved)
                        apply.assert_called_once()
                    else:
                        with self.assertRaisesRegex(ValueError, 'shared_participation_snap_coverage_missing'):
                            configure(field, snapshot, snaps, True, resolved)
                        apply.assert_not_called()


if __name__ == '__main__':
    unittest.main()
