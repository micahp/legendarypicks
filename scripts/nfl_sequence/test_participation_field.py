"""The lineup table: hash refusal, grouping transitions, leave hazards, count-driven substitution and bench eligibility."""
import json
import random
import tempfile
import unittest
from pathlib import Path

import participation_field as pf


def _data(**overrides):
    data = {
        'schema': pf.SCHEMA,
        'league_transitions': [['1|long|red', 'START', {'11': 9.0, '12': 1.0}],
                               ['1|long|red', '11', {'11': 8.0, '12': 2.0}],
                               ['1|long|red', '12', {'11': 1.0, '12': 9.0}]],
        'team_transitions': [['KC', '1|long|red', '11', {'11': 2.0}]],
        'leave_counts': [['held', 'WR', 1, 0.0, 100.0], ['held', 'WR', 3, 40.0, 100.0],
                         ['changed', 'WR', 1, 0.0, 100.0], ['swap', 'WR', 0, 0.0, 100.0]],
        'appearances': [['rb1', 'KC', '11', 8.0], ['wr1', 'KC', '11', 20.0]],
        'team_plays': [['KC', '11', 40.0]],
        'position_prior': [['RB', '11', 0.5], ['WR', '11', 0.25]],
    }
    data.update(overrides)
    return data


def _player(gsis_id, pos, rank=1):
    return {'gsis_id': gsis_id, 'pos_abb': pos, 'pos_rank': rank}


def _roster():
    return [_player('rb1', 'RB'), _player('rb2', 'RB', 2), _player('fb1', 'FB'),
            _player('te1', 'TE'), _player('te2', 'TE', 2),
            _player('wr1', 'WR'), _player('wr2', 'WR', 2), _player('wr3', 'WR', 3), _player('wr4', 'WR', 4),
            _player('qb1', 'QB')]


def _field(**overrides):
    return pf.Field(_data(**overrides), 'h' * 64)


class Cells(unittest.TestCase):
    def test_buckets_match_the_model_cells(self):
        self.assertEqual(pf.cell_of(3, 7, 18), '3|long|red')
        self.assertEqual(pf.cell_of(1, 10, 75), '1|xl|own')
        self.assertEqual(pf.cell_of(None, None, None), 'na|na|na')

    def test_a_grouping_counts_its_five_skill_players(self):
        self.assertEqual(pf.group_counts('11'), {'RB': 1, 'TE': 1, 'WR': 3, 'QB': 0})
        self.assertEqual(pf.group_counts('22'), {'RB': 2, 'TE': 2, 'WR': 1, 'QB': 0})

    def test_a_sixth_lineman_takes_a_skill_spot(self):
        self.assertEqual(pf.group_counts('12-OL6'), {'RB': 1, 'TE': 2, 'WR': 1, 'QB': 0})
        self.assertEqual(pf.group_counts('21-OL7'), {'RB': 2, 'TE': 1, 'WR': 0, 'QB': 0})

    def test_a_second_qb_is_counted_and_takes_a_skill_spot(self):
        self.assertEqual(pf.group_counts('11-QB2'), {'RB': 1, 'TE': 1, 'WR': 2, 'QB': 1})
        self.assertEqual(pf.group_counts('11-OL6-QB2'), {'RB': 1, 'TE': 1, 'WR': 1, 'QB': 1})

    def test_unreadable_codes_raise(self):
        for code in ('1', '11-XX', '11-QB0', '33-OL6', 'ab'):
            with self.assertRaises(ValueError, msg=code):
                pf.group_counts(code)


class Loading(unittest.TestCase):
    def _write(self, data):
        handle = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8')
        json.dump(data, handle)
        handle.close()
        return Path(handle.name)

    def test_a_table_with_another_hash_is_refused(self):
        path = self._write(_data())
        with self.assertRaises(ValueError):
            pf.Field.load(path, '0' * 64)
        field = pf.Field.load(path, pf.sha256_file(path))
        self.assertEqual(field.sha256, pf.sha256_file(path))

    def test_a_wrong_schema_is_refused(self):
        with self.assertRaises(ValueError):
            pf.Field(_data(schema='lp.nfl.participation-field.v1'), 'x')


class GroupingTransitions(unittest.TestCase):
    def test_the_previous_grouping_moves_the_next_one(self):
        field = _field()
        stays = field.group_probs('ARI', '1|long|red', '11')  # no team data: the league transition decides
        self.assertGreater(stays['11'], stays['12'])
        after_twelve = field.group_probs('ARI', '1|long|red', '12')
        self.assertGreater(after_twelve['12'], after_twelve['11'])

    def test_a_team_with_its_own_data_leans_toward_it(self):
        field = _field(team_transitions=[['KC', '1|long|red', '11', {'12': 30.0}]])
        self.assertGreater(field.group_probs('KC', '1|long|red', '11')['12'],
                           field.group_probs('ARI', '1|long|red', '11')['12'])

    def test_an_unseen_situation_is_counted_not_filled(self):
        field = _field()
        self.assertIsNone(field.draw_group('KC', '11', '4|xl|deep', random.Random(1)))
        self.assertEqual(field.status['no_league_cell'], 1)


class Hazards(unittest.TestCase):
    def test_a_longer_stint_leaves_more_often_in_the_fitted_table(self):
        field = _field()
        self.assertGreater(field.leave_prob('held', 'WR', 3), field.leave_prob('held', 'WR', 1))

    def test_swap_churn_is_one_rate_for_the_class(self):
        field = _field()
        self.assertEqual(field.leave_prob('swap', 'WR', 1), field.leave_prob('swap', 'WR', 5))


class Advance(unittest.TestCase):
    def test_an_empty_lineup_fills_the_grouping_exactly(self):
        field = _field()
        nxt, record = field.advance('KC', {}, '11', _roster(), random.Random(2), prev_group=pf.START)
        self.assertEqual(record['status'], 'ok')
        classes = [pf.SKILL[next(p['pos_abb'] for p in _roster() if p['gsis_id'] == pid)] for pid in nxt]
        self.assertEqual(sorted(classes), ['RB', 'TE', 'WR', 'WR', 'WR'])
        self.assertEqual(set(nxt.values()), {1})  # every entrant starts a stint of one

    def test_a_held_grouping_with_no_hazard_keeps_the_lineup_and_counts_the_stint(self):
        field = _field(leave_counts=[])
        lineup = {'rb1': 2, 'te1': 3, 'wr1': 1, 'wr2': 4, 'wr3': 1}
        nxt, record = field.advance('KC', lineup, '11', _roster(), random.Random(3), prev_group='11')
        self.assertEqual(nxt, {'rb1': 3, 'te1': 4, 'wr1': 2, 'wr2': 5, 'wr3': 2})
        self.assertEqual(record['entrants'], [])

    def test_a_grouping_change_moves_only_the_counts_that_change(self):
        field = _field(leave_counts=[])
        lineup = {'rb1': 1, 'te1': 1, 'wr1': 1, 'wr2': 1, 'wr3': 1}
        nxt, record = field.advance('KC', lineup, '12', _roster(), random.Random(4), prev_group='11')
        self.assertEqual(record['entrants'], ['te2'])  # TE 1 to 2
        self.assertEqual(len(record['count_removed']), 1)  # WR 3 to 2
        self.assertIn('rb1', nxt)

    def test_a_zero_usage_receiver_on_the_roster_can_enter(self):
        field = _field(leave_counts=[])
        roster = [p for p in _roster() if p['gsis_id'] != 'wr4'] + [_player('wr9', 'WR', 9)]  # wr9: no appearances
        lineup = {'rb1': 1, 'te1': 1, 'wr1': 1, 'wr2': 1, 'wr3': 1}
        nxt, record = field.advance('KC', lineup, '10', roster, random.Random(5), prev_group='11')
        self.assertIn('wr9', record['entrants'])  # 10 means four receivers, so one receiver enters from the bench

    def test_a_short_bench_is_recorded_not_filled_silently(self):
        field = _field(leave_counts=[])
        roster = [p for p in _roster() if p['pos_abb'] != 'TE']
        nxt, record = field.advance('KC', {}, '11', roster, random.Random(6), prev_group=pf.START)
        self.assertEqual(record['status'], 'short')
        self.assertEqual(record['short'], {'TE': 1})
        self.assertEqual(field.status['short'], 1)

    def test_a_surplus_receiver_who_can_line_up_at_tight_end_fills_the_short_slot(self):
        field = _field(leave_counts=[])
        roster = [_player('rb1', 'RB'), _player('d', 'TE'), _player('e', 'TE')] + [
            row for pid in ('a', 'b', 'c') for row in (_player(pid, 'TE', 2), _player(pid, 'WR', 1))]
        lineup = {'rb1': 1, 'd': 1, 'a': 1, 'b': 1, 'c': 1}  # 11 on the field: TE d, and a, b, c as receivers
        slots = {'rb1': 'RB', 'd': 'TE', 'a': 'WR', 'b': 'WR', 'c': 'WR'}
        for seed in range(1, 21):
            nxt, record = field.advance('KC', lineup, '13', roster, random.Random(seed), prev_group='11', slots=slots)
            self.assertEqual(record['status'], 'ok', f'seed {seed}')  # 13 needs three tight ends and one receiver
            self.assertEqual(sorted(record['slots'].values()), ['RB', 'TE', 'TE', 'TE', 'WR'], f'seed {seed}')
            self.assertEqual(sorted(nxt), sorted(record['slots']), f'seed {seed}')

    def test_a_grouping_the_roster_cannot_field_is_not_drawn(self):
        field = _field(leave_counts=[], league_transitions=[['1|long|red', pf.START, {'11': 1.0, '13': 3.0}]])
        roster = [_player('rb1', 'RB'), _player('d', 'TE'), _player('e', 'TE')] + [_player(p, 'WR', 1) for p in ('w1', 'w2', 'w3')]
        identities = pf.offense_identities(roster)
        self.assertFalse(pf.roster_can_fill('13', identities, None))  # 13 needs three tight ends; the roster has two
        self.assertTrue(pf.roster_can_fill('11', identities, None))
        unfiltered = {field.draw_group('KC', pf.START, '1|long|red', random.Random(seed)) for seed in range(1, 41)}
        self.assertIn('13', unfiltered)  # the table alone draws it
        can_fill = lambda group: pf.roster_can_fill(group, identities, None)
        drawn = {field.draw_group('KC', pf.START, '1|long|red', random.Random(seed), can_fill=can_fill) for seed in range(1, 41)}
        self.assertEqual(drawn, {'11'})
        self.assertIsNone(field.draw_group('KC', pf.START, '1|long|red', random.Random(1), can_fill=lambda group: False))
        self.assertEqual(field.status['no_fillable_group'], 1)


class OneOffensiveIdentity(unittest.TestCase):
    """One identity per player with every offensive role he has; one slot per player per snap; returner rows change nothing."""
    RETURNER_ROWS = [_player('wr1', 'PR', 1), _player('rb1', 'KR', 1), _player('wr2', 'KR', 2)]
    HYBRID_ROWS = [_player('hy1', 'RB', 2), _player('hy1', 'WR', 5)]  # a WR/RB hybrid: both roles, one player
    GROUPS = ('11', '12', '10', '11', '12')

    def augmented(self, reverse=False, hybrid=False):
        rows = _roster() + self.RETURNER_ROWS + (self.HYBRID_ROWS if hybrid else [])
        return list(reversed(rows)) if reverse else rows

    def walk(self, roster, seed):
        field = _field()
        rng = random.Random(seed)
        lineup, slots, previous, steps = {}, None, pf.START, []
        for group in self.GROUPS:
            lineup, record = field.advance('KC', lineup, group, roster, rng, prev_group=previous, slots=slots)
            slots = record['slots']
            previous = group
            steps.append((sorted(lineup.items()), record))
        return steps

    def test_a_returner_row_adds_no_role_and_a_hybrid_keeps_both(self):
        rows = pf.offense_identities(self.augmented(hybrid=True))
        self.assertEqual(sorted(rows), sorted({p['gsis_id'] for p in _roster()} | {'hy1'}))
        self.assertEqual(rows['wr1']['roles'], {'WR': 1})
        self.assertEqual(rows['rb1']['roles'], {'RB': 1})
        self.assertEqual(rows['hy1']['roles'], {'RB': 2, 'WR': 5})

    def test_adding_or_reordering_returner_rows_leaves_the_draws_unchanged(self):
        for seed in range(1, 41):
            base = self.walk(_roster(), seed)
            self.assertEqual(self.walk(self.augmented(), seed), base, f'seed {seed}')
            self.assertEqual(self.walk(self.augmented(reverse=True), seed), base, f'reversed, seed {seed}')

    def test_a_duplicate_role_row_adds_no_selection_weight(self):
        for seed in range(1, 41):
            self.assertEqual(self.walk(_roster() + [_player('wr1', 'WR', 1)], seed), self.walk(_roster(), seed),
                             f'seed {seed}')

    def test_each_player_fills_one_slot_and_the_classes_match_the_grouping(self):
        for seed in range(1, 41):
            for lineup, record in self.walk(self.augmented(hybrid=True), seed):
                on = [pid for pid, _stint in lineup]
                self.assertEqual(sorted(on), sorted(record['slots']), f'seed {seed}')  # one slot for each on-field player
                self.assertEqual(len(record['entrants']), len(set(record['entrants'])), f'seed {seed}')
                classes = list(record['slots'].values())
                want = pf.group_counts(record['group'])
                self.assertEqual({c: classes.count(c) for c in ('RB', 'TE', 'WR')},
                                 {c: want[c] for c in ('RB', 'TE', 'WR')}, f'seed {seed} group {record["group"]}')

    def test_a_hybrid_fills_either_role(self):
        roles_used = set()
        for seed in range(1, 201):
            for lineup, record in self.walk(self.augmented(hybrid=True), seed):
                if 'hy1' in record['slots']:
                    roles_used.add(record['slots']['hy1'])
        self.assertEqual(roles_used, {'RB', 'WR'})  # both roles occur over the draws; one slot per snap is tested above


class EntryWeight(unittest.TestCase):
    """The bench-draw weight: the table rate unless the research flag is on and a current-season share exists."""

    def test_flag_off_keeps_the_table_rate(self):
        f = _field()
        f.entry_share[('ARI', '00-1')] = 0.9
        self.assertEqual(f.rate('00-1', 'ARI', '11', 'RB'), f.entry_weight('00-1', 'ARI', '11', 'RB'))

    def test_flag_on_uses_the_current_share_when_present(self):
        f = _field()
        f.entry_current = True
        f.entry_share[('ARI', '00-1')] = 0.42
        self.assertEqual(0.42, f.entry_weight('00-1', 'ARI', '11', 'RB'))

    def test_flag_on_falls_back_to_the_table_rate_when_absent(self):
        f = _field()
        f.entry_current = True
        self.assertEqual(f.rate('00-1', 'ARI', '11', 'RB'), f.entry_weight('00-1', 'ARI', '11', 'RB'))

    def test_the_leave_rate_is_not_changed_by_the_entry_flag(self):
        f = _field()
        before = f.rate('00-1', 'ARI', '11', 'RB')
        f.entry_current = True
        f.entry_share[('ARI', '00-1')] = 0.9
        self.assertEqual(before, f.rate('00-1', 'ARI', '11', 'RB'))


class FeasibleRotation(unittest.TestCase):
    def test_no_bench_vetoes_proposed_exits_and_preserves_stints(self):
        field = _field()
        field.leave_prob = lambda *args: 1.0
        roster = [_player('qb1', 'QB'), _player('rb1', 'RB'), _player('te1', 'TE'),
                  *[_player(f'wr{i}', 'WR', i) for i in range(1, 4)]]
        lineup = {p['gsis_id']: 3 for p in roster if p['pos_abb'] != 'QB'}
        nxt, record = field.advance('KC', lineup, '11', roster, random.Random(1), prev_group='11')
        self.assertEqual(record['status'], 'ok')
        self.assertEqual(nxt, {pid: 4 for pid in lineup})
        self.assertEqual(record['rotation_vetoed'], sorted(lineup))
        self.assertEqual(record['leavers'], [])
        self.assertEqual(record['entrants'], [])
        self.assertEqual(field.status['short'], 0)

    def test_real_shortage_still_fails(self):
        field = _field()
        roster = [_player('qb1', 'QB'), _player('rb1', 'RB'),
                  *[_player(f'wr{i}', 'WR', i) for i in range(1, 4)]]
        _, record = field.advance('KC', {}, '11', roster, random.Random(2))
        self.assertEqual(record['status'], 'short')
        self.assertEqual(record['short'], {'TE': 1})

    def test_hybrid_can_move_to_fill_another_slot(self):
        field = _field()
        field.leave_prob = lambda *args: 0.0
        roster = [_player('qb1', 'QB'), _player('hy', 'RB'), _player('hy', 'WR'),
                  _player('rb2', 'RB'), _player('te1', 'TE'),
                  _player('wr1', 'WR'), _player('wr2', 'WR')]
        lineup = {'hy': 2, 'te1': 2, 'wr1': 2, 'wr2': 2}
        slots = {'hy': 'RB', 'te1': 'TE', 'wr1': 'WR', 'wr2': 'WR'}
        nxt, record = field.advance('KC', lineup, '11', roster, random.Random(3),
                                    prev_group='11', slots=slots)
        self.assertEqual(record['status'], 'ok')
        self.assertEqual(record['slots']['hy'], 'WR')
        self.assertEqual(record['slots']['rb2'], 'RB')
        self.assertEqual(nxt['hy'], 3)

if __name__ == '__main__':
    unittest.main()
