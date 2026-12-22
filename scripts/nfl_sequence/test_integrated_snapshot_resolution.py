"""Keep current roster checks strict across the known frozen Week 13 annotation change."""
import copy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
MODEL = HERE / 'models/v1_complete/scripts/nfl_sequence'
VERSION = MODEL.parents[1]
sys.path[:0] = [str(MODEL), str(VERSION), str(VERSION / 'backend')]
import autonomous_game  # noqa: E402
import gridiron_bridge  # noqa: E402
import roster_preflight  # noqa: E402


def resolution(*, stale_flag=True):
    player = {'gsis_id': 'player-1', 'official_eligible': True,
              'flags': ['previous_game_out_no_current_report'] if stale_flag else []}
    players = [player]
    side = {'players': players, 'roles': [{'role': 'QB1', 'gsis_id': 'player-1', 'status': 'ASSIGNED'}],
            'blocks': [], 'content_hash': roster_preflight._digest(players),
            'input_fingerprint': roster_preflight._digest(players)}
    body = {'home': copy.deepcopy(side), 'away': copy.deepcopy(side), 'matchup_blocks': []}
    hash_basis = {key: (value.get('content_hash') if isinstance(value, dict) else value)
                  for key, value in body.items()}
    return {**body, 'content_hash': roster_preflight._digest(hash_basis)}


class IntegratedSnapshotResolutionTest(unittest.TestCase):
    def test_declares_the_singleback_offensive_position_for_every_slot(self):
        self.assertEqual(set(gridiron_bridge.OFFENSE_PERSONNEL_POSITIONS),
                         {'QB', 'RB', 'LT', 'LG', 'C', 'RG', 'RT', 'TE', 'WR', 'WR1', 'WR2', 'WR3'})
        self.assertEqual(gridiron_bridge.OFFENSE_PERSONNEL_POSITIONS['QB'], 'QB')
        self.assertTrue(all(gridiron_bridge.OFFENSE_PERSONNEL_POSITIONS[slot] == 'OL'
                            for slot in ('LT', 'LG', 'C', 'RG', 'RT')))

    def test_accepts_only_the_known_removed_inactive_annotation(self):
        frozen = resolution(stale_flag=True)
        current = resolution(stale_flag=False)
        self.assertTrue(autonomous_game._same_resolution_after_inactive_annotation_migration(frozen, current))

    def test_rejects_changed_eligibility_or_role(self):
        frozen = resolution(stale_flag=True)
        changed = resolution(stale_flag=False)
        changed['home']['players'][0]['official_eligible'] = False
        changed['home']['content_hash'] = roster_preflight._digest(changed['home']['players'])
        changed['content_hash'] = roster_preflight._digest({k: (v.get('content_hash') if isinstance(v, dict) else v)
                                                            for k, v in changed.items() if k != 'content_hash'})
        self.assertFalse(autonomous_game._same_resolution_after_inactive_annotation_migration(frozen, changed))

        changed = resolution(stale_flag=False)
        changed['home']['roles'][0]['gsis_id'] = 'other-player'
        changed['content_hash'] = roster_preflight._digest({k: (v.get('content_hash') if isinstance(v, dict) else v)
                                                            for k, v in changed.items() if k != 'content_hash'})
        self.assertFalse(autonomous_game._same_resolution_after_inactive_annotation_migration(frozen, changed))

    def test_rejects_unknown_flag_changes_and_invalid_frozen_hash(self):
        frozen = resolution(stale_flag=True)
        changed = resolution(stale_flag=False)
        changed['home']['players'][0]['flags'] = ['new_unreviewed_flag']
        changed['home']['content_hash'] = roster_preflight._digest(changed['home']['players'])
        changed['content_hash'] = roster_preflight._digest({k: (v.get('content_hash') if isinstance(v, dict) else v)
                                                            for k, v in changed.items() if k != 'content_hash'})
        self.assertFalse(autonomous_game._same_resolution_after_inactive_annotation_migration(frozen, changed))

        frozen['content_hash'] = '0' * 64
        self.assertFalse(autonomous_game._same_resolution_after_inactive_annotation_migration(
            frozen, resolution(stale_flag=False)))


if __name__ == '__main__':
    unittest.main()
