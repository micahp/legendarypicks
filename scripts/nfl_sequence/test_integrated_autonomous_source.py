"""Structural checks for the opt-in same-checkout autonomous migration."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import slc_cli
from slc_model_registry import AUTONOMOUS_MODELS, CURRENT_AUTONOMOUS_MODELS


class IntegratedAutonomousSourceTest(unittest.TestCase):
    def test_frozen_default_and_engine_unchanged(self):
        frozen = AUTONOMOUS_MODELS["v1-complete"]
        integrated = AUTONOMOUS_MODELS["v1-complete-integrated"]
        self.assertEqual(CURRENT_AUTONOMOUS_MODELS, ("v1-complete",))
        self.assertEqual(frozen["code_commit"], "bd13a9acd4ab5868f2b99bc3161e20c44c4dea66")
        self.assertEqual(integrated["origin_code_commit"], frozen["code_commit"])
        self.assertEqual(integrated["gridiron_commit"], frozen["gridiron_commit"])
        self.assertNotIn("code_commit", integrated)
        self.assertTrue(integrated["research_candidate"])

    def test_clean_checkout_selection_and_no_lp_worktree(self):
        spec = AUTONOMOUS_MODELS["v1-complete-integrated"]
        repo = slc_cli.HERE.parents[1].resolve()
        with patch.object(slc_cli.subprocess, "check_output", side_effect=[str(repo) + "\n", ""]), \
             patch.object(slc_cli, "_build_source_root") as historical:
            with slc_cli._autonomous_lp_source(spec, source_repo=repo, scratch=repo) as root:
                self.assertTrue((root / spec["entrypoint"]).is_file())
                self.assertEqual(root, repo / spec["source_subdir"])
            historical.assert_not_called()

    def test_dirty_checkout_refused(self):
        spec = AUTONOMOUS_MODELS["v1-complete-integrated"]
        repo = slc_cli.HERE.parents[1].resolve()
        with patch.object(slc_cli.subprocess, "check_output", side_effect=[str(repo) + "\n", " M source.py\n"]):
            with self.assertRaisesRegex(ValueError, "DIRTY_MODEL_CODE"):
                with slc_cli._autonomous_lp_source(spec, source_repo=repo, scratch=repo):
                    self.fail("dirty source was accepted")

    def test_candidate_source_syntax_and_isolated_import(self):
        spec = AUTONOMOUS_MODELS["v1-complete-integrated"]
        root = slc_cli.HERE.parents[1] / spec["source_subdir"]
        entry = root / spec["entrypoint"]
        for path in entry.parent.glob("*.py"):
            ast.parse(path.read_text(), filename=str(path))
        # Import the actual entrypoint in a fresh interpreter without invoking a game.
        subprocess.run([sys.executable, "-c",
                        "import runpy, sys; runpy.run_path(sys.argv[1], run_name='integration_import')",
                        str(entry)], cwd=root, check=True)

if __name__ == "__main__":
    unittest.main()
