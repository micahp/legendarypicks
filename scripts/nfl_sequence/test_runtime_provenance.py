import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import runtime_provenance as rp

CANONICAL = '/root/envs/lp-py312/bin/python'
LEGACY = '/root/envs/lp-standard/bin/python'


def described(python='3.12.13', prefix='/venv/a', packages=None, overrides=None):
    return {'python_version': python, 'python_executable': f'{prefix}/bin/python', 'prefix': prefix,
            'env_overrides': overrides or {},
            'packages': packages or {'numpy': {'version': '2.4.4', 'location': f'{prefix}/lib/site-packages'}}}


class RuntimeProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lock = Path(self.tmp.name) / 'requirements-runtime.lock'
        self.lock.write_text('numpy==2.4.4 \\\n    --hash=sha256:aa\nPyArrow==26.0.1 \\\n    --hash=sha256:bb\n# comment\n')
        self.pins = rp.lock_pins(self.lock)

    def tearDown(self):
        self.tmp.cleanup()

    def test_pins_are_normalised_and_hashes_ignored(self):
        self.assertEqual(self.pins, {'numpy': '2.4.4', 'pyarrow': '26.0.1'})

    def test_matching_environment_has_no_mismatch(self):
        d = described(packages={'numpy': {'version': '2.4.4', 'location': '/venv/a/lib/site-packages'},
                                'pyarrow': {'version': '26.0.1', 'location': '/venv/a/lib/site-packages'}})
        self.assertEqual(rp.mismatches(d, self.pins, '3.12.13'), [])

    def test_patch_version_must_be_exact(self):
        problems = rp.mismatches(described(python='3.12.3'), self.pins, '3.12.13')
        self.assertTrue(any('not exactly 3.12.13' in p for p in problems))

    def test_locked_version_mismatch_is_reported(self):
        d = described(packages={'numpy': {'version': '1.24.4', 'location': '/venv/a/lib/site-packages'}})
        self.assertTrue(any(p.startswith('numpy: locked 2.4.4, installed 1.24.4') for p in rp.mismatches(d, self.pins, '3.12.13')))

    def test_package_loaded_from_outside_the_environment_is_reported(self):
        d = described(packages={'numpy': {'version': '2.4.4', 'location': '/root/.local/lib/python3.12/site-packages'}})
        self.assertTrue(any('outside prefix' in p for p in rp.mismatches(d, self.pins, '3.12.13')))

    def test_environment_overrides_are_reported(self):
        d = described(overrides={'PYTHONPATH': '/x'})
        self.assertTrue(any('environment overrides PYTHONPATH' in p for p in rp.mismatches(d, self.pins, '3.12.13')))

    def test_two_venvs_sharing_one_binary_keep_distinct_identities(self):
        binary = Path(self.tmp.name) / 'uv-python' / 'bin' / 'python3.12'
        binary.parent.mkdir(parents=True)
        binary.write_text('#!/bin/sh\n')
        first = Path(self.tmp.name) / 'envA' / 'bin' / 'python'
        second = Path(self.tmp.name) / 'envB' / 'bin' / 'python'
        for link in (first, second):
            link.parent.mkdir(parents=True)
            link.symlink_to(binary)
        self.assertEqual(os.path.realpath(first), os.path.realpath(second))
        self.assertNotEqual(rp.expected_prefix(str(first)), rp.expected_prefix(str(second)))

    def test_prefix_must_own_the_interpreter_path(self):
        with mock.patch.object(rp, 'probe', return_value=described(prefix='/elsewhere')), \
             mock.patch.object(rp, 'lock_pins', return_value=self.pins), \
             mock.patch.object(rp, 'required_python', return_value='3.12.13'), \
             mock.patch.dict(os.environ, {}, clear=False):
            with self.assertRaises(rp.RuntimeMismatch) as ctx:
                rp.preflight(None)
            self.assertIn('is not the venv', str(ctx.exception))

    def test_canonical_files_cannot_be_overridden(self):
        for key in ('LP_RUNTIME_LOCK', 'LP_PYTHON_VERSION_FILE'):
            with self.subTest(key=key), mock.patch.dict(os.environ, {key: '/tmp/fake'}, clear=True):
                with self.assertRaisesRegex(rp.RuntimeMismatch, key):
                    rp.preflight()
        self.assertEqual(rp.LOCK_PATH, rp.REPO_ROOT / 'backend' / 'requirements-runtime.lock')
        self.assertEqual(rp.PYTHON_VERSION_FILE, rp.REPO_ROOT / '.python-version')

    def test_verified_export_provenance_does_not_call_git(self):
        with mock.patch.object(rp, 'engine_commit', side_effect=AssertionError('unexpected git')):
            p = rp.provenance(described(), verified_engine_commit='a'*40,
                              model_commits={'model': 'b'*40}, inputs={'snapshot': 'c'*64})
        self.assertEqual(p['engine_commit'], 'a'*40)
        with self.assertRaises(ValueError):
            rp.provenance(described(), model_commits={}, inputs={})

    def test_missing_lock_is_refused(self):
        with self.assertRaises(rp.RuntimeMismatch):
            rp.lock_pins(Path(self.tmp.name) / 'absent.lock')

    def test_version_file_must_name_an_exact_patch(self):
        version = Path(self.tmp.name) / '.python-version'
        version.write_text('3.12\n')
        with self.assertRaises(rp.RuntimeMismatch):
            rp.required_python(version)
        version.write_text('3.12.13\n')
        self.assertEqual(rp.required_python(version), '3.12.13')

    @unittest.skipUnless(os.path.exists(CANONICAL), 'canonical environment not installed')
    def test_real_canonical_environment_passes_and_legacy_is_refused(self):
        self.assertEqual(rp.preflight(CANONICAL)['python_version'], '3.12.13')
        if os.path.exists(LEGACY):
            with self.assertRaises(rp.RuntimeMismatch):
                rp.preflight(LEGACY)


if __name__ == '__main__':
    unittest.main()
