import json
import tempfile
import unittest
from pathlib import Path

import runtime_provenance as rp


class RuntimeProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lock = Path(self.tmp.name) / 'requirements-runtime.lock'
        self.lock.write_text('numpy==2.5.5 \\\n    --hash=sha256:aa\nPyArrow==26.0.1 \\\n    --hash=sha256:bb\n# comment\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_pins_are_normalised_and_hashes_ignored(self):
        self.assertEqual(rp.lock_pins(self.lock), {'numpy': '2.5.5', 'pyarrow': '26.0.1'})

    def test_matching_environment_has_no_mismatch(self):
        described = {'python_version': '3.12.13', 'packages': {'numpy': '2.5.5', 'pyarrow': '26.0.1'}}
        self.assertEqual(rp.mismatches(described, rp.lock_pins(self.lock)), [])

    def test_wrong_python_and_package_are_reported(self):
        described = {'python_version': '3.8.20', 'packages': {'numpy': '1.24.4', 'pyarrow': '26.0.1'}}
        problems = rp.mismatches(described, rp.lock_pins(self.lock))
        self.assertTrue(any('python 3.8.20' in p for p in problems))
        self.assertTrue(any(p.startswith('numpy: locked 2.5.5, installed 1.24.4') for p in problems))
        self.assertFalse(any(p.startswith('pyarrow') for p in problems))

    def test_missing_lock_is_refused(self):
        with self.assertRaises(rp.RuntimeMismatch):
            rp.lock_pins(Path(self.tmp.name) / 'absent.lock')

    def test_probe_is_json_serialisable(self):
        json.dumps(rp.probe())


if __name__ == '__main__':
    unittest.main()
