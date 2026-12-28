import os
import tempfile
import unittest
from pathlib import Path

import gridiron_bridge


class ProfileCacheTests(unittest.TestCase):
    def setUp(self):
        gridiron_bridge._PROFILE_CACHE.clear()
        self.calls = []
        self.orig = gridiron_bridge._profile_uncached
        gridiron_bridge._profile_uncached = lambda *a: self.calls.append(a) or {'pass_rate': 0.6, 'team': a[3]}

    def tearDown(self):
        gridiron_bridge._profile_uncached = self.orig
        gridiron_bridge._PROFILE_CACHE.clear()

    def test_checked_once_per_file_identity_and_rechecked_on_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            prof, man = Path(tmp, 'p.json'), Path(tmp, 'm.json')
            prof.write_text('{}'); man.write_text('{}')
            a = gridiron_bridge._profile(prof, man, 2026, 'KC')
            a['pass_rate'] = 0  # callers get a copy; the cache is not mutated
            b = gridiron_bridge._profile(prof, man, 2026, 'KC')
            self.assertEqual(b['pass_rate'], 0.6)
            self.assertEqual(len(self.calls), 1)
            gridiron_bridge._profile(prof, man, 2026, 'LA')
            self.assertEqual(len(self.calls), 2)  # team is part of the key
            prof.write_text('{"changed": 1}')
            os.utime(prof, ns=(1, 1))
            gridiron_bridge._profile(prof, man, 2026, 'KC')
            self.assertEqual(len(self.calls), 3)  # a changed file is checked again


if __name__ == '__main__':
    unittest.main()
