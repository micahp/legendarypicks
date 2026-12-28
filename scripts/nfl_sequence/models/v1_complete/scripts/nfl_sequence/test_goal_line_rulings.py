"""Goal-line possession rulings from real Gridiron records reach the next snap.

The records come from test/goal-line-momentum-execution.mjs in Gridiron: live
fumble, pitch and interception plays ruled by the unified engine.
"""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import autonomous_game as ag
import event_expansion_rules as rules
import gridiron_bridge as bridge
import reducer as r

RECORDS = json.loads(Path(__file__).with_name('fixtures_goal_line_rulings.json').read_text())
# Distance from the end zone the recovering team now defends, at the next snap.
NEXT_SNAP = {'fumble_momentum': 1.6, 'pitch_momentum': 1, 'interception_momentum': 1.6,
             'fumble_touchback': 20, 'pitch_touchback': 20, 'interception_touchback': 20}


def apply(name, change=None):
    record = copy.deepcopy(RECORDS[name])
    if change:
        change(record)
    call, result = record['call'], record['result']
    source = object.__new__(ag.AutonomousGameExecution)
    source.exact_legal_placement = True
    source.event_manifest_sha256 = 'f' * 64
    source.snapshot = {'schedule': {'game_id': 'fixture'}}
    before = r.new_series('A', 'B', 10).as_mapping()
    with patch.object(source, '_participants', return_value={}):
        generated = source._map_scrimmage_result(
            call, result, {}, {}, before,
            {'direction': call['situation']['offense_direction'], 'play_index': 1},
            {'selection': 'fixture'}, call['offense']['call']['family'])
    return rules.apply_scrimmage_play(before, generated['event_record']), generated


class GoalLineRulings(unittest.TestCase):
    def test_next_possession(self):
        for name, own_yards in NEXT_SNAP.items():
            with self.subTest(name):
                applied, generated = apply(name)
                self.assertEqual(applied.terminal, 'turnover')
                after = applied.state_after
                self.assertEqual((after['offense'], after['defense'], after['down']), ('B', 'A', 1))
                self.assertAlmostEqual(after['yl'], 100 - own_yards)
                self.assertAlmostEqual(after['togo'], 10)

    def test_touchback_needs_the_engine_ruling(self):
        def drop(record):
            record['result']['events'] = [e for e in record['result']['events'] if e['type'] != 'own_end_zone_ruling']
        for name in ('fumble_touchback', 'pitch_touchback'):
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'gridiron_fumble_touchback_evidence_invalid'):
                apply(name, drop)

    def test_unified_configuration_is_more_than_the_kernel_name(self):
        result = RECORDS['fumble_momentum']['result']
        self.assertEqual(bridge._check_unified_configuration(result),
                         {'scrimmage_kernel': 'unified-local-possession-v1', 'qb_release_mode': 'timed_control'})
        for mode in ('physical_action_experimental', None):
            changed = copy.deepcopy(result)
            changed['diagnostics']['qb_release_mode'] = mode
            with self.assertRaisesRegex(ValueError, 'gridiron_qb_release_mode_mismatch'):
                bridge._check_unified_configuration(changed)
        changed = copy.deepcopy(result)
        changed['diagnostics']['scrimmage_kernel'] = 'split-compatibility'
        with self.assertRaisesRegex(ValueError, 'gridiron_unified_kernel_required'):
            bridge._check_unified_configuration(changed)


if __name__ == '__main__':
    unittest.main()
