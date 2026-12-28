"""Week 15 BAL_PIT: V1 Complete refused a research (unverified) snapshot before kickoff, so it had no
result. Verification is reported evidence, not a launch or acceptance gate (Micah 2026-12-22)."""
import inspect
import unittest

import autonomous_game
import simulate_autonomous_gridiron


class SnapshotVerificationIsNotAGate(unittest.TestCase):
    def test_launch_does_not_refuse_an_unverified_snapshot(self):
        snapshot = {'evaluation': {'verified': False}}
        with self.assertRaises(Exception) as ctx:  # the stub has no roster, so the roster check fails next
            autonomous_game.require_snapshot_for_launch(snapshot)
        self.assertNotIn('UNVERIFIED', str(ctx.exception))

    def test_acceptance_does_not_read_snapshot_verified(self):
        source = inspect.getsource(simulate_autonomous_gridiron.accepted_game)
        self.assertNotIn('snapshot_verified', source)


if __name__ == '__main__':
    unittest.main()
