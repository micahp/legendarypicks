"""The automatic snapshot launcher: T-90 READY markers, LATE captures kept apart, canonical runtime enforced."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import run_cutoff_snapshots as launcher  # noqa: E402

KICKOFF = datetime(2026, 12, 3, 20, 15, tzinfo=timezone.utc)
TARGET = KICKOFF - timedelta(minutes=90)


def snapshot(as_of):
    return {'as_of': as_of, 'snapshot_sha256': 'x', 'evaluation': {'verified': True}}


class Markers(unittest.TestCase):
    def test_a_capture_before_the_target_cutoff_is_ready(self):
        kind, record = launcher.marker_for('2026_13_KC_LA', 'p.json', snapshot('2026-12-03T18:44:00Z'), TARGET)
        self.assertEqual('READY', kind)
        self.assertTrue(record['available_by_target_cutoff'])
        self.assertFalse(record['exact_cutoff_verified'])

    def test_a_capture_after_the_target_cutoff_is_late_not_ready(self):
        kind, record = launcher.marker_for('2026_13_KC_LA', 'p.json', snapshot('2026-12-03T18:46:00Z'), TARGET)
        self.assertEqual('LATE', kind)
        self.assertFalse(record['available_by_target_cutoff'])

    def test_a_capture_at_the_exact_target_cutoff_is_ready(self):
        kind, record = launcher.marker_for('2026_13_KC_LA', 'p.json', snapshot('2026-12-03T18:45:00Z'), TARGET)
        self.assertEqual('READY', kind)
        self.assertTrue(record['exact_cutoff_verified'])

    def test_unverified_snapshot_never_ready(self):
        snap = snapshot('2026-12-03T18:45:00Z')
        snap['evaluation']['verified'] = False
        kind, record = launcher.marker_for('2026_13_KC_LA', 'p.json', snap, TARGET)
        self.assertEqual('UNVERIFIED', kind)
        self.assertFalse(record['exact_cutoff_verified'])


class Suppression(unittest.TestCase):
    def test_a_late_marker_does_not_suppress_a_later_valid_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'attempt-late').mkdir()
            (root / 'attempt-late' / 'LATE-2026_13_KC_LA.json').write_text('{}')
            self.assertFalse(launcher.has_ready(root, '2026_13_KC_LA'))
            (root / 'attempt-ok').mkdir()
            (root / 'attempt-ok' / 'READY-2026_13_KC_LA.json').write_text(json.dumps({'snapshot_verified': True, 'membership_source': 'official-current'}))
            self.assertTrue(launcher.has_ready(root, '2026_13_KC_LA'))

    def test_a_ready_marker_for_another_game_does_not_suppress_this_one(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'attempt-1').mkdir()
            (root / 'attempt-1' / 'READY-2026_13_NE_DET.json').write_text('{}')
            self.assertFalse(launcher.has_ready(root, '2026_13_KC_LA'))


class Runtime(unittest.TestCase):
    def test_the_builder_runs_on_the_canonical_runtime_and_enforcement_is_called(self):
        with patch('runtime_provenance.enforce') as enforce:
            launcher.enforce_runtime()
        enforce.assert_called_once_with()
        self.assertIn('cmd = [sys.executable,', Path(launcher.__file__).read_text())

    def test_the_legacy_environment_is_not_referenced(self):
        source = Path(launcher.__file__).read_text()
        self.assertNotIn('legendarypicks/backend/venv', source)


if __name__ == '__main__':
    unittest.main()
