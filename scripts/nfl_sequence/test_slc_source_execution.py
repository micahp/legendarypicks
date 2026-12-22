"""Source-first CLI contracts; no expensive fit or simulation."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import slc_cli
from slc_model_registry import get_model


class SourceExecution(unittest.TestCase):
    def test_required_inputs_are_exact_and_hash_checked(self):
        spec = {"build_inputs": [{"flag": "--data"}, {"flag": "--data-sha256", "kind": "value"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            path.write_text("{}")
            pin = slc_cli._pin_file(path)
            self.assertEqual(slc_cli._source_arguments(spec, {"--data": pin}),
                             ["--data", str(path), "--data-sha256", pin["sha256"]])
            with self.assertRaisesRegex(ValueError, "MODEL_INPUT_SET_MISMATCH"):
                slc_cli._source_arguments(spec, {})
            with self.assertRaisesRegex(ValueError, "MODEL_INPUT_SET_MISMATCH"):
                slc_cli._source_arguments(spec, {"--data": pin, "--db": pin})
            path.write_text("changed")
            with self.assertRaisesRegex(ValueError, "MODEL_INPUT_CHANGED"):
                slc_cli._source_arguments(spec, {"--data": pin})
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                slc_cli._source_arguments(spec, {"--data": pin})

    def test_model_identity_changes_with_policy_not_game(self):
        spec = get_model("v1-reconciled")
        self.assertEqual(slc_cli._source_identity(spec), slc_cli._source_identity(dict(spec)))
        self.assertNotEqual(slc_cli._source_identity(spec),
                            slc_cli._source_identity(dict(spec, profile="wrong")))

    def test_repaired_candidate_manifest_admits_only_its_exact_source_identity(self):
        name = "v1.7-goal-line-repaired"
        spec = get_model(name)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            data = {"schema": "lp-slc-source-inputs-1", "model": name,
                    "code_commit": spec["code_commit"],
                    "model_identity_sha256": slc_cli._source_identity(spec)}
            path.write_text(json.dumps(data))
            # Source checkout is the next gate; stop at it in this contract test.
            with patch.object(slc_cli, "_installed_source", side_effect=RuntimeError("checkout reached")):
                with self.assertRaisesRegex(RuntimeError, "checkout reached"):
                    slc_cli._read_source_inputs(path, Path(tmp))
            data["code_commit"] = get_model("v1.7-reconciled")["code_commit"]
            path.write_text(json.dumps(data))
            with patch.object(slc_cli, "_installed_source") as checkout:
                with self.assertRaisesRegex(ValueError, "SOURCE_INPUT_MODEL_IDENTITY_MISMATCH"):
                    slc_cli._read_source_inputs(path, Path(tmp))
                checkout.assert_not_called()

    def test_prepared_manifest_cannot_select_another_model_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inputs.json"
            path.write_text(json.dumps({"schema": "lp-slc-source-inputs-1",
                                        "model": "v1-reconciled", "code_commit": "wrong"}))
            with patch.object(slc_cli, "_installed_source") as source:
                with self.assertRaisesRegex(ValueError, "SOURCE_INPUT_MODEL_IDENTITY_MISMATCH"):
                    slc_cli._read_source_inputs(path, Path(tmp))
                source.assert_not_called()


if __name__ == "__main__":
    unittest.main()
