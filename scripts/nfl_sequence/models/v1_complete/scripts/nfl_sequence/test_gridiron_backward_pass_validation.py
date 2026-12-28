import unittest

from gridiron_bridge import _validate_backward_pass_result


class BackwardPassValidationTest(unittest.TestCase):
    def call(self):
        return {
            'situation': {'offense_direction': 1},
            'offense': {'team': 'CHI'},
            'defense': {'team': 'JAX'},
        }

    def result(self, *, final_carrier='rb', possession='CHI', fumble=None,
               turnover=False):
        return {
            'events': [
                {'type': 'pitch_release', 'from': 'qb',
                 'release': {'x': 30}, 'aim': {'x': 29}},
                {'type': 'pitch_acquisition', 'player_id': 'rb'},
            ],
            'result': {
                'carrier_id': final_carrier,
                'possession_team': possession,
                'turnover': turnover,
                'fumble': fumble,
                'backward_pass': {
                    'passer_id': 'qb',
                    'recovery': {'kind': 'air_acquisition', 'player_id': 'rb',
                                 'team': 'O', 'spot': {'x': 29, 'y': 20}},
                    'boundary': None,
                },
            },
        }

    def test_pitch_acquisition_remains_valid_final_carrier(self):
        _validate_backward_pass_result(self.call(), self.result())

    def test_later_fumble_can_change_final_carrier_and_possession(self):
        fumble = {'fumbler_id': 'rb', 'recoverer_id': 'db',
                  'recovery_side': 'D'}
        result = self.result(final_carrier='db', possession='JAX',
                             fumble=fumble, turnover=True)
        _validate_backward_pass_result(self.call(), result)

    def test_unmatched_final_carrier_still_fails_closed(self):
        with self.assertRaisesRegex(ValueError,
                                    'gridiron_backward_pass_recovery_actor_invalid'):
            _validate_backward_pass_result(
                self.call(), self.result(final_carrier='db', possession='JAX'))


if __name__ == '__main__':
    unittest.main()
