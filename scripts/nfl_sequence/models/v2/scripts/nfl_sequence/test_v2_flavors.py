import unittest

import v2_flavors


class V2FlavorTests(unittest.TestCase):
    def test_flavor_args_match_the_registry_extra_flags(self):
        # The registry's reconciled specs add exactly these flags on top of the shared V2 build args.
        expected = {
            'simplified': ['--experimental-row-conditioning', 'disabled', '--slc-disable-layer', 'current_streak_context',
                           '--slc-disable-layer', 'league_streak_splits', '--slc-disable-layer', 'team_streak_splits'],
            'support-aware': ['--experimental-row-conditioning', 'support_aware', '--slc-disable-layer',
                              'current_streak_context', '--slc-disable-layer', 'league_streak_splits',
                              '--slc-disable-layer', 'team_streak_splits'],
            'soft': ['--experimental-row-conditioning', 'soft', '--slc-disable-layer', 'current_streak_context',
                     '--slc-disable-layer', 'league_streak_splits', '--slc-disable-layer', 'team_streak_splits'],
        }
        for flavor, args in expected.items():
            self.assertEqual(v2_flavors.flavor_args(flavor), args, flavor)

    def test_unknown_flavor_is_refused(self):
        with self.assertRaises(KeyError):
            v2_flavors.flavor_args('frozen')


if __name__ == '__main__':
    unittest.main()
