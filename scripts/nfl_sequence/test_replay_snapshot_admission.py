"""A clean post-kickoff finalized snapshot may drive a labeled replay; anything else unverified is refused.

The evaluation blocks below are copied from real Week 14 snapshots (2026_14_ATL_CLE finalized,
2026_14_BUF_GB prospective), not invented.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

import pregame_snapshot
import simulate_portable_pack
import slc_cli
from portable_model_pack import ModelPackError

FINALIZED = {"class": "post_kickoff_finalized",
             "official_current_evidence": {
                 "accepted_identity_bases": ["identity_spine:high", "nflverse_register",
                                             "owner_confirmed_override", "spine_confirmed_by_register"],
                 "captures": {"away": "d3a0a03a1af6f91d005cf6109ca91a464a86343270959eda3f1f6f116db963a4",
                              "home": "d88b7c3b2df38713455037283925ccc0c17bec16b8caeb96b22551f7cad76ba5"},
                 "unaccepted_identities": 0},
             "unverified_inputs": [], "verified": False}
PROSPECTIVE = {"class": "prospective_forecast",
               "official_current_evidence": copy.deepcopy(FINALIZED["official_current_evidence"]),
               "unverified_inputs": [], "verified": True}


def snap(evaluation):
    return {"evaluation": copy.deepcopy(evaluation)}


class ReplayAdmission(unittest.TestCase):
    def test_clean_finalized_is_admissible(self):
        self.assertEqual(pregame_snapshot.replay_admission_errors(snap(FINALIZED)), [])

    def test_prospective_is_not_a_replay_input(self):
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(PROSPECTIVE)))

    def test_finalized_that_claims_verified_is_refused(self):
        bad = dict(FINALIZED, verified=True)
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(bad)))

    def test_unverified_inputs_are_refused(self):
        bad = dict(FINALIZED, unverified_inputs=["depth_chart"])
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(bad)))

    def test_unaccepted_identity_is_refused(self):
        bad = copy.deepcopy(FINALIZED)
        bad["official_current_evidence"]["unaccepted_identities"] = 1
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(bad)))

    def test_research_class_is_refused(self):
        # official_current_roster.attach sets this class when an identity is unaccepted
        bad = dict(FINALIZED, **{"class": "official_current_roster_research"})
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(bad)))

    def test_missing_capture_for_a_side_is_refused(self):
        bad = copy.deepcopy(FINALIZED)
        del bad["official_current_evidence"]["captures"]["home"]
        self.assertTrue(pregame_snapshot.replay_admission_errors(snap(bad)))

    def test_missing_evaluation_is_refused(self):
        self.assertTrue(pregame_snapshot.replay_admission_errors({}))


class TwoCopiesAgree(unittest.TestCase):
    def test_same_answer_for_every_case(self):
        cases = [FINALIZED, PROSPECTIVE, dict(FINALIZED, verified=True), dict(FINALIZED, unverified_inputs=["x"]),
                 dict(FINALIZED, **{"class": "official_current_roster_research"}), {}, None]
        bad_id = copy.deepcopy(FINALIZED)
        bad_id["official_current_evidence"]["unaccepted_identities"] = 2
        no_cap = copy.deepcopy(FINALIZED)
        no_cap["official_current_evidence"]["captures"] = {}
        for ev in cases + [bad_id, no_cap]:
            s = {} if ev is None else snap(ev)
            self.assertEqual(pregame_snapshot.replay_admission_errors(s),
                             simulate_portable_pack.replay_admission_errors(s))


class RuntimeGate(unittest.TestCase):
    def test_finalized_runs_but_is_not_verified(self):
        self.assertIs(simulate_portable_pack.require_verified_snapshot(snap(FINALIZED)), False)

    def test_prospective_verified_is_unchanged(self):
        self.assertIs(simulate_portable_pack.require_verified_snapshot(snap(PROSPECTIVE)), True)

    def test_dirty_finalized_runs_and_is_reported_unverified(self):
        # Micah 2026-12-22: verification is reported, not a gate.
        bad = dict(FINALIZED, unverified_inputs=["depth_chart"])
        self.assertIs(simulate_portable_pack.require_verified_snapshot(snap(bad)), False)

    def test_research_flag_still_overrides(self):
        bad = dict(FINALIZED, unverified_inputs=["depth_chart"])
        self.assertIs(simulate_portable_pack.require_verified_snapshot(snap(bad), True), False)


class _Bundled:
    """Stands in for a pack's old loader: refuses any snapshot cut off at or after kickoff."""
    def __init__(self, message="frozen pregame snapshot cutoff is not before scheduled kickoff"):
        self.message = message

    def load_frozen_snapshot(self, path):
        raise ValueError(self.message)


class _Runner:
    def load_frozen_snapshot(self, path):
        return {"loaded_by": "runner"}


class LoaderFallback(unittest.TestCase):
    def _file(self, evaluation):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"pregame_snapshot": {"evaluation": evaluation}}, handle)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_clean_finalized_falls_back_to_the_runner_loader(self):
        got = simulate_portable_pack.load_snapshot_for_run(_Bundled(), self._file(FINALIZED), _Runner)
        self.assertEqual(got, {"loaded_by": "runner"})

    def test_prospective_past_kickoff_is_still_refused(self):
        with self.assertRaisesRegex(ValueError, "not before scheduled kickoff"):
            simulate_portable_pack.load_snapshot_for_run(_Bundled(), self._file(PROSPECTIVE), _Runner)

    def test_dirty_finalized_is_still_refused(self):
        bad = dict(FINALIZED, unverified_inputs=["depth_chart"])
        with self.assertRaisesRegex(ValueError, "not before scheduled kickoff"):
            simulate_portable_pack.load_snapshot_for_run(_Bundled(), self._file(bad), _Runner)

    def test_other_errors_are_not_retried(self):
        with self.assertRaisesRegex(ValueError, "hash does not match"):
            simulate_portable_pack.load_snapshot_for_run(
                _Bundled("frozen pregame snapshot hash does not match its content"), self._file(FINALIZED), _Runner)


class ReplayFlag(unittest.TestCase):
    def _file(self, evaluation):
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"pregame_snapshot": {"evaluation": evaluation}}, handle)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_no_flag_adds_nothing(self):
        self.assertEqual(slc_cli._replay_run_args(self._file(FINALIZED), False), [])

    def test_flag_with_clean_finalized_forwards_research_mode(self):
        self.assertEqual(slc_cli._replay_run_args(self._file(FINALIZED), True), ["--allow-invalid-research"])

    def test_checking_a_snapshot_does_not_leave_pregame_snapshot_loaded(self):
        # a pack's bundled engine must keep its own pregame_snapshot, not this checkout's
        import subprocess
        import sys
        code = ("import json,sys,tempfile\n"
                "import slc_cli\n"
                "f=tempfile.NamedTemporaryFile('w',suffix='.json',delete=False)\n"
                "json.dump({'pregame_snapshot':{'evaluation':%r}},f);f.close()\n"
                "slc_cli._replay_run_args(f.name, True)\n"
                "print('pregame_snapshot' in sys.modules)\n") % (FINALIZED,)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             cwd=str(Path(__file__).resolve().parent))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "False")

    def test_flag_with_prospective_is_refused(self):
        with self.assertRaisesRegex(ValueError, "REPLAY_SNAPSHOT_NOT_ADMISSIBLE"):
            slc_cli._replay_run_args(self._file(PROSPECTIVE), True)

    def test_flag_with_dirty_finalized_is_refused(self):
        bad = dict(FINALIZED, unverified_inputs=["depth_chart"])
        with self.assertRaisesRegex(ValueError, "REPLAY_SNAPSHOT_NOT_ADMISSIBLE"):
            slc_cli._replay_run_args(self._file(bad), True)


if __name__ == "__main__":
    unittest.main()
