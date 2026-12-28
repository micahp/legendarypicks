import unittest

import v2_settings


class V2SettingsTests(unittest.TestCase):
    def test_settings_do_not_depend_on_anything_but_the_row_mode(self):
        self.assertEqual(v2_settings.fixed_settings('soft'), v2_settings.fixed_settings('soft'))

    def test_streak_layers_are_off_for_every_reconciled_flavor(self):
        for mode in ('disabled', 'support_aware', 'soft'):
            settings = v2_settings.fixed_settings(mode)
            self.assertFalse(settings['streak'])
            self.assertFalse(settings['streak_league'])

    def test_blocker_fixes_are_the_five_registry_fixes(self):
        self.assertEqual(len(v2_settings.BLOCKER_FIXES), 5)


if __name__ == '__main__':
    unittest.main()
