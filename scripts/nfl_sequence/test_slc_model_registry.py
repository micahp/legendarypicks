import json
import unittest
import tempfile
import subprocess
from unittest.mock import patch
from pathlib import Path

from slc_model_registry import MODELS, CURRENT_MODELS, SOURCE_EXECUTION_MODELS, AUTONOMOUS_MODELS, CURRENT_AUTONOMOUS_MODELS, get_model
import slc_cli


class ModelFolderSetup(unittest.TestCase):
    def test_each_family_folder_setup_is_the_registry_source(self):
        for family in ("v1", "v2", "v2_frozen"):
            data = json.loads((Path(__file__).resolve().parent / "models" / family / "setup.json").read_text())
            self.assertEqual(data["family"], family)
            self.assertTrue(data["models"])
            for name, spec in data["models"].items():
                self.assertEqual(MODELS[name], spec, name)

    def test_the_reconciled_v2_flavors_are_in_the_v2_folder(self):
        data = json.loads((Path(__file__).resolve().parent / "models" / "v2" / "setup.json").read_text())
        for name in ("v2-simplified-reconciled", "v2-support-aware-reconciled", "v2-soft-conditioning-reconciled"):
            self.assertIn(name, data["models"])


_BLOCKER_FIX_BUILD_ARGS = [
    "--slc-blocker-fix", "run_scramble_backoff",
    "--slc-blocker-fix", "long_field_goal_feasibility",
    "--slc-blocker-fix", "blocked_kick_source_audit",
    "--slc-blocker-fix", "blocked_kick_geometry",
    "--slc-blocker-fix", "safety_free_kick_boundaries",
]

class Registry(unittest.TestCase):
    def test_registry_pins_overtime_required_family_releases(self):
        expected = {
            "v1": "58ef3861e5f3cc4006ab627102e55bd432ab399d",
            "v1.5": "2eab8a89efffad23c00a1d451ac80e856579ac5a",
            "v1.6": "1bb3bd50c4df5896e4d693245e48329c20c63254",
            "v1.7": "1ca59e0d038b594b87c0dd5b4c78b0711b022043",
            "v2": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
            "pbv1": "8a1d984229cdc20f5ad076ebd81edc7f1be90c75",
            "pbv1-off": "8a1d984229cdc20f5ad076ebd81edc7f1be90c75",
        }
        self.assertEqual({model_id: entry["code_commit"]
                          for model_id, entry in MODELS.items() if model_id in expected}, expected)

    def test_model_variants_have_pinned_source_and_policy(self):
        self.assertEqual(set(MODELS), {"v1", "v1.5", "v1.6", "v1.7", "v2", "pbv1", "pbv1-off", "v2-frozen-tnf", "v2-simplified", "v2-support-aware", "v2-soft-conditioning", "v1.7-goal-line-repaired"} | set(CURRENT_MODELS))
        for model_id, entry in MODELS.items():
            with self.subTest(model=model_id):
                self.assertRegex(entry["code_commit"], r"^[0-9a-f]{40}$")
                self.assertTrue(entry["rules_policy"])
                self.assertTrue(entry["enabled_layers"])
                self.assertIn("training_cutoff", entry)
                self.assertIn("experimental_flags", entry)
                self.assertTrue(entry["runtime_supported"])

    def test_goal_line_repair_is_explicit_and_does_not_repin_campaign(self):
        name = "v1.7-goal-line-repaired"
        original = get_model("v1.7-reconciled")
        candidate = get_model(name)
        self.assertEqual(original["code_commit"], "60980da1224c035cc2f9d631db2de262c92f0451")
        self.assertEqual(candidate["code_commit"], "c112ef24da219b25d62a91f57d94ffc216066aad")
        self.assertNotIn(name, CURRENT_MODELS)
        self.assertIn(name, SOURCE_EXECUTION_MODELS)
        for key in ("build_args", "build_inputs", "family", "profile", "profile_model_id",
                    "rules_policy", "enabled_layers", "training_cutoff", "required_components"):
            self.assertEqual(candidate[key], original[key], key)
        self.assertTrue(candidate["experimental_flags"]["research_only_penalties"])
        self.assertNotEqual(candidate["source_root_env"], original["source_root_env"])
        self.assertNotEqual(slc_cli._source_identity(candidate), slc_cli._source_identity(original))

    def test_v15_and_v16_use_registered_batch_loader_inputs(self):
        for model_id in ("v1.5", "v1.6"):
            spec = get_model(model_id)
            self.assertTrue(spec["build_supported"])
            self.assertEqual(spec["profile_model_id"],
                             "SLC_v1_full_stack" if model_id == "v1.5" else "SLC_v1_6_candidate")
            self.assertEqual([item["flag"] for item in spec["build_inputs"]],
                             ["--playcall-artifact", "--playcall-streak-file"]
                             + (["--slc-materialized-history"] if model_id == "v1.6" else []))
        self.assertEqual(get_model("v1.6")["build_args"],
                         ["--playcall-pass-label-mode", "conditional"])

    def test_v17_uses_pinned_materialization_and_penalty_inputs(self):
        spec = get_model("v1.7")
        self.assertTrue(spec["build_supported"])
        self.assertEqual([item["flag"] for item in spec["build_inputs"]], [
            "--playcall-artifact", "--playcall-streak-file", "--slc-materialized-history",
            "--slc-penalty-model", "--slc-penalty-manifest", "--slc-penalty-source-manifest",
        ])
        self.assertTrue(all(MODELS[model]["build_supported"]
                            for model in ("v2", "pbv1", "pbv1-off")))
        with self.assertRaisesRegex(RuntimeError, "MODEL_PYTHON_VERSION_UNSUPPORTED.*requires Python 3.10+"):
            slc_cli._check_python("v1.7", MODELS["v1.7"], (3, 8))
        slc_cli._check_python("v1.7", MODELS["v1.7"], (3, 10))

    def test_v2_and_pbv1_keep_distinct_week10_configurations(self):
        self.assertIn("--slc-v2", MODELS["v2"]["build_args"])
        self.assertIn("--rng-protocol", MODELS["v2"]["build_args"])
        self.assertIn("--slc-blocker-fix", MODELS["v2"]["build_args"])
        self.assertIn("--playcall-pbv1-package", [item["flag"] for item in MODELS["pbv1"]["build_inputs"]])
        self.assertNotIn("--slc-v2", MODELS["pbv1"]["build_args"])
        self.assertNotIn("--playcall-pbv1-package", [item["flag"] for item in MODELS["pbv1-off"]["build_inputs"]])
        self.assertEqual(MODELS["pbv1"]["experimental_flags"]["pbv1_integration"], "label_only")

    def test_candidate_variants_share_source_and_do_not_repin_frozen(self):
        for name, method in (("v2-simplified", "disabled"), ("v2-support-aware", "support_aware"), ("v2-soft-conditioning", "soft")):
            spec = get_model(name)
            self.assertEqual(spec["experimental_flags"]["row_conditioning_method"], method)
            self.assertTrue(spec["experimental_flags"]["participation_entry_current"])
            self.assertTrue(spec["experimental_flags"]["matchup_bound"])
            self.assertNotIn("current_streak_context", spec["enabled_layers"])
            self.assertNotIn("--playcall-streak-file", [i["flag"] for i in spec["build_inputs"]])
            self.assertEqual(spec["code_commit"], get_model("v2-simplified")["code_commit"])
        self.assertNotEqual(get_model("v2")["code_commit"], get_model("v2-frozen-tnf")["code_commit"])

    def test_current_campaign_preserves_controls_and_pins_reconciled_sources(self):
        self.assertEqual(len(CURRENT_MODELS), 8)
        self.assertEqual(len(set(CURRENT_MODELS)), 8)
        self.assertIn("v2-frozen-tnf", CURRENT_MODELS)
        self.assertNotIn("pbv1", CURRENT_MODELS)
        expected = {
          "v1": "f62b361254b91644587a3fca7fadeedcac83daad",
          "v1.5": "f4f12df3e83c353a0abbd75e41b58908a61bb662",
          "v1.6": "42cc6e6017c1ac0fb3072c87d65ec89608f7e597",
          "v1.7": "60980da1224c035cc2f9d631db2de262c92f0451",
          "v2-simplified": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
          "v2-support-aware": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
          "v2-soft-conditioning": "2aa1eb97839bb94171980bd6c388008b2f79d9d6"
        }
        for old, pin in expected.items():
            name = old + "-reconciled"
            self.assertIn(name, CURRENT_MODELS)
            self.assertEqual(MODELS[name]["code_commit"], pin)
            self.assertNotEqual(MODELS[old]["code_commit"], pin)
            for key in ("build_args", "profile", "profile_model_id", "rules_policy", "enabled_layers"):
                if key == "build_args" and old in ("v1", "v1.5"):
                    # Rebuilt with the five blocker fixes on. With empty build arguments the fixes stay off and
                    # seeds block on source cells with no rows (week 11: v1 lost 56, v1.5 lost 41 of 1300).
                    self.assertEqual(MODELS[name][key], MODELS[old][key] + _BLOCKER_FIX_BUILD_ARGS)
                    continue
                self.assertEqual(MODELS[name][key], MODELS[old][key])
            expected_inputs = list(MODELS[old]["build_inputs"])
            if old in ("v1.6", "v1.7"):
                expected_inputs += [
                    {"flag": "--season-score-file", "env": "SLC_V2_SEASON_SCORE_FILE"},
                    {"flag": "--season-score-file-sha256", "env": "SLC_V2_SEASON_SCORE_SHA256", "kind": "value"},
                ]
            self.assertEqual(MODELS[name]["build_inputs"], expected_inputs)
        self.assertTrue(MODELS["v1.7-reconciled"]["experimental_flags"]["research_only_penalties"])

    def test_materializes_exact_local_source_pin_and_removes_own_worktree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            def git(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()
            git("init", "-q")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "user.name", "fixture")
            (repo / "engine.py").write_text("old\\n")
            git("add", "engine.py")
            git("commit", "-qm", "old")
            old = git("rev-parse", "HEAD")
            (repo / "engine.py").write_text("new\\n")
            git("commit", "-qam", "new")
            new = git("rev-parse", "HEAD")
            with slc_cli._build_source_root({"code_commit": old}, source_repo=repo, scratch=root) as checkout:
                self.assertEqual((checkout / "engine.py").read_text(), "old\\n")
                self.assertEqual(subprocess.check_output(
                    ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip(), old)
            self.assertFalse(checkout.exists())
            self.assertEqual(git("rev-parse", "HEAD"), new)
            self.assertEqual((repo / "engine.py").read_text(), "new\\n")

    def test_v1_complete_is_explicitly_source_based_not_a_statistical_pack(self):
        self.assertEqual(CURRENT_AUTONOMOUS_MODELS, ("v1-complete",))
        self.assertNotIn("v1-complete", MODELS)
        spec = AUTONOMOUS_MODELS["v1-complete"]
        self.assertEqual(spec["code_commit"], "bd13a9acd4ab5868f2b99bc3161e20c44c4dea66")
        self.assertEqual(spec["gridiron_commit"], "2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19")
        self.assertTrue(spec["participation_entry_current"])
        self.assertFalse(spec["exact_legal_placement"])

    def test_autonomous_delegates_to_pinned_sources_and_keeps_failure_status(self):
        from contextlib import contextmanager
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture = root / "input.json"
            fixture.write_text("{}")
            paths = dict(snapshot=fixture, db=fixture, participation_field=fixture,
                         participation_snap_counts=fixture, playbook_manifest=fixture,
                         rating_profile=fixture, playbook_dir=root)
            args = SimpleNamespace(model="v1-complete", source_repo=root / "lp-repo",
                                   gridiron_repo=root / "gridiron-repo", output=root / "out.json",
                                   participation_sha256="a"*64, participation_snap_counts_sha256="b"*64,
                                   game_id="g", seed=300001, games=1, preflight_only=True, **paths)
            spec = AUTONOMOUS_MODELS["v1-complete"]
            materialized = []
            @contextmanager
            def source(spec, *, source_repo, scratch):
                materialized.append((spec["code_commit"], source_repo))
                yield root / ("lp" if source_repo == args.source_repo else "gridiron")
            with patch.object(slc_cli, "_build_source_root", source), \
                    patch.object(slc_cli.subprocess, "run", return_value=SimpleNamespace(returncode=7)) as run:
                self.assertEqual(slc_cli.autonomous(args), 7)
            self.assertEqual(materialized, [(spec["code_commit"], args.source_repo),
                                             (spec["gridiron_commit"], args.gridiron_repo)])
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[1], str(root / "lp" / spec["entrypoint"]))
            self.assertIn("--preflight-only", cmd)
            self.assertIn("--participation-entry-current", cmd)
            self.assertIn("--no-exact-legal-placement", cmd)
            self.assertNotIn("--allow-unverified-snapshot", cmd)
            self.assertNotIn("--research-play-policy", cmd)

    def test_saved_family_config_resolves_inputs_and_checks_pins(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            artifact = root / "playcall.json"
            artifact.write_text("{}")
            db = root / "db"
            db.write_text("fixture")
            snap = root / "snapshot.json"
            snap.write_text(json.dumps({"schedule": {"game_id": "game"}}))
            config = root / "saved.json"
            config.write_text(json.dumps({"db": str(db), "models": [{"name": "v1",
                "extra_args": ["--playcall-artifact", str(artifact), "--games", "100"]}],
                "shared_args": [], "pinned_files": [{"path": str(artifact),
                    "sha256": slc_cli._file_sha256(artifact)}]}))
            models, source_db, pins, provenance = slc_cli._family_configs([config])
            spec = {"family": "v1", "build_inputs": [
                {"flag": "--playcall-artifact", "env": "TEST_ARTIFACT"},
                {"flag": "--missing", "env": "TEST_MISSING"}]}
            with patch.dict("os.environ", {}, clear=True):
                args, artifacts, errors = slc_cli._resolve_export_inputs(
                    "v1-reconciled", spec, snap, family_models=models, pins=pins)
                self.assertEqual(args, ["--playcall-artifact", str(artifact)])
                self.assertEqual(source_db, db)
                self.assertTrue(artifacts["--playcall-artifact"]["matched_saved_pin"])
                self.assertEqual(errors[0]["setting"], "TEST_MISSING")
                self.assertEqual(provenance[0]["sha256"], slc_cli._file_sha256(config))
                artifact.write_text("changed")
                _, _, errors = slc_cli._resolve_export_inputs(
                    "v1-reconciled", spec, snap, family_models=models, pins=pins)
                self.assertEqual(len(errors), 2)
                self.assertIn("HASH_MISMATCH", errors[0]["error"])

    def test_v2_relocated_artifact_uses_saved_hash_and_derives_hash_argument(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"schedule": {"game_id": "g"}}))
            old = root / "old-host" / "kicker-table.json"
            new = root / "new-host" / "kicker-table.json"
            new.parent.mkdir()
            new.write_text("verified kicker")
            digest = slc_cli._file_sha256(new)
            spec = {"family": "v2", "build_inputs": [
                {"flag": "--playcall-fg-kicker", "env": "TEST_KICKER"},
                {"flag": "--playcall-fg-kicker-sha256", "env": "TEST_KICKER_HASH", "kind": "value"},
            ]}
            cfg = {"v2_frozen": ["--playcall-fg-kicker", str(old)]}
            pins = {str(old): digest}
            with patch.dict("os.environ", {"TEST_KICKER": str(new)}, clear=True):
                args, artifacts, errors = slc_cli._resolve_export_inputs(
                    "v2-support-aware-reconciled", spec, snapshot, family_models=cfg, pins=pins)
                self.assertEqual(errors, [])
                self.assertEqual(args, ["--playcall-fg-kicker", str(new),
                                        "--playcall-fg-kicker-sha256", digest])
                self.assertTrue(artifacts["--playcall-fg-kicker"]["matched_saved_pin"])
                new.write_text("wrong bytes")
                _, _, errors = slc_cli._resolve_export_inputs(
                    "v2-frozen-tnf", spec, snapshot, family_models=cfg, pins=pins)
                self.assertIn("HASH_MISMATCH", errors[0]["error"])

    def test_v2_automatically_finds_relocated_pinned_file(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"schedule": {"game_id": "g"}}))
            old = root / "old-host" / "kicker-table.json"
            new = root / "inputs" / old.name
            new.parent.mkdir()
            new.write_text("verified kicker")
            digest = slc_cli._file_sha256(new)
            spec = {"family": "v2", "build_inputs": [
                {"flag": "--playcall-fg-kicker", "env": "TEST_KICKER"},
                {"flag": "--playcall-fg-kicker-sha256", "env": "TEST_KICKER_HASH", "kind": "value"},
            ]}
            with patch.dict("os.environ", {}, clear=True):
                args, _, errors = slc_cli._resolve_export_inputs(
                    "v2-frozen-tnf", spec, snapshot,
                    family_models={"v2_frozen": ["--playcall-fg-kicker", str(old)]},
                    pins={str(old): digest}, artifact_dirs=(new.parent,))
                self.assertEqual(errors, [])
                self.assertEqual(args[-3:], [str(new), "--playcall-fg-kicker-sha256", digest])

    def test_current_static_asset_never_searches_or_uses_weekly_override(self):
        import json
        from copy import deepcopy
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snap = root / "game.json"
            snap.write_text(json.dumps({"schedule": {"game_id": "g"}}))
            spec = deepcopy(MODELS["v2-frozen-tnf"])
            asset = spec["static_assets"]["--participation-field"]
            path = root / asset["path"]
            path.parent.mkdir(parents=True)
            path.write_text("registered fit")
            asset["sha256"] = slc_cli._file_sha256(path)
            spec["build_inputs"] = [x for x in spec["build_inputs"] if x["flag"].startswith("--participation-field")]
            with patch.dict("os.environ", {"SLC_V2_PARTICIPATION_FIELD": "/wrong/weekly.json"}, clear=True), \
                    patch.object(slc_cli, "_local_artifact", side_effect=AssertionError("no discovery")):
                args, artifacts, errors = slc_cli._resolve_export_inputs(
                    "v2-frozen-tnf", spec, snap, source_root=root, score_cache=root / "cache")
                self.assertEqual(errors, [])
                self.assertEqual(args, ["--participation-field", str(path),
                                       "--participation-field-sha256", asset["sha256"]])
                self.assertEqual(artifacts["--participation-field"]["asset_id"], asset["id"])
                path.write_text("changed")
                _, _, errors = slc_cli._resolve_export_inputs(
                    "v2-frozen-tnf", spec, snap, source_root=root, score_cache=root / "cache")
                self.assertIn("REGISTERED_STATIC_ASSET_HASH_MISMATCH", errors[0]["error"])

    def test_source_artifacts_use_exact_paths_and_field_content(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            base = root / "docs" / "research"
            fit = base / "slc-v17-penalty-fit-2026-11-13"
            fit.mkdir(parents=True)
            (fit / "model.json").write_text("fitted")
            wrong = base / "other-penalty"
            wrong.mkdir()
            (wrong / "model.json").write_text("wrong")
            self.assertEqual(slc_cli._source_artifact(root, "--slc-penalty-model"), fit / "model.json")
            fields = base / "participation-model-2026-11-02" / "outputs"
            fields.mkdir(parents=True)
            correct = fields / "field_v4_2022_2025.json"
            correct.write_text("expected field")
            (fields / "field_v4_decay075_2020_2025.json").write_text("wrong")
            digest = slc_cli._file_sha256(correct)
            self.assertEqual(slc_cli._source_artifact(root, "--participation-field", digest), correct)
            self.assertIsNone(slc_cli._source_artifact(root, "--participation-field", "0" * 64))

    def test_history_builder_runs_once_for_identical_database_and_classifier(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            directory = root / "scripts" / "nfl_sequence"
            directory.mkdir(parents=True)
            for name in ("slc_materialized_history.py", "e0_single_play.py",
                         "e1_drive.py", "reference_build_cache.py"):
                (directory / name).write_text(name)
            db = root / "frozen.db"
            db.write_text("source")
            cache = root / "cache"
            def fake_builder(cmd, **kwargs):
                Path(cmd[cmd.index("--out") + 1]).write_text("materialized")
            with patch.object(slc_cli.subprocess, "run", side_effect=fake_builder) as run:
                first = slc_cli._history_artifact(root, db, cache)
                self.assertEqual(slc_cli._history_artifact(root, db, cache), first)
                self.assertEqual(run.call_count, 1)
                db.write_text("changed")
                self.assertNotEqual(slc_cli._history_artifact(root, db, cache), first)
                self.assertEqual(run.call_count, 2)

    def test_latest_parquet_asset_uses_asset_time_not_tag_time(self):
        import slc_score_sources as sources
        digest = "a" * 64
        asset = {"name": "play_by_play_2026.parquet", "state": "uploaded", "id": 1,
                 "size": 100, "digest": "sha256:" + digest,
                 "created_at": "2026-12-07T10:01:08Z", "updated_at": "2026-12-07T10:01:09Z",
                 "browser_download_url": "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_2026.parquet"}
        release = {"published_at": "2022-01-28T02:12:09Z", "assets": [asset]}
        selected = sources.select_asset(release, 2026)
        self.assertEqual(selected["available_at_utc"], "2026-12-07T10:01:09+00:00")
        self.assertEqual(selected["sha256"], digest)
        with patch.object(sources, "_release", return_value=release):
            with self.assertRaisesRegex(ValueError, "AFTER_CUTOFF"):
                sources.acquire(2026, Path("unused"), cutoff=sources.stamp("2026-12-06T16:06:00Z"))

    def test_current_score_discovery_automatically_uses_revised_parquet(self):
        import json
        from types import SimpleNamespace
        import slc_score_sources as sources
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"as_of": "2026-12-06T16:06:00Z",
                                            "schedule": {"season": 2026}}))
            cache = root / "cache"
            cache.mkdir()
            parquet = cache / "play_by_play_2026.parquet"
            manifest = cache / "score-source-manifest.json"
            def acquire(season, folder, **kwargs):
                self.assertEqual((season, folder, kwargs["cutoff"]), (2026, cache, None))
                parquet.write_bytes(b"fixture")
                manifest.write_text(json.dumps({"path": parquet.name, "sha256": sources.sha256(parquet),
                                                "available_at_utc": "2026-12-07T10:01:09Z"}))
                return manifest
            def check(cmd, **kwargs):
                self.assertIn("--allow-revised-score-source", cmd)
                Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps({
                    "season_score_file_sha256": sources.sha256(parquet),
                    "score_source_scope": "retrospective_score_revision"}))
                return SimpleNamespace(returncode=0)
            with patch.object(sources, "acquire", side_effect=acquire) as download, \
                    patch.object(slc_cli.subprocess, "run", side_effect=check):
                first = slc_cli._score_release((), snapshot, root, root / "db", cache=cache, allow_revised=True)
                second = slc_cli._score_release((), snapshot, root, root / "db", cache=cache, allow_revised=True)
                self.assertEqual(first, second)
                self.assertEqual(first[0], parquet)
                self.assertEqual(first[1]["score_source_scope"], "retrospective_score_revision")
                self.assertEqual(download.call_count, 1)

    def test_score_discovery_never_uses_after_cutoff_manifest(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"as_of": "2026-12-06T17:00:00Z"}))
            parquet = root / "scores.parquet"
            parquet.write_text("fixture")
            manifest = root / "score-source-manifest.json"
            manifest.write_text(json.dumps({"path": str(parquet),
                "sha256": slc_cli._file_sha256(parquet), "available_at_utc": "2026-12-06T18:00:00Z"}))
            with patch.object(slc_cli.subprocess, "run") as run:
                self.assertIsNone(slc_cli._score_release((root,), snapshot, root, parquet))
                run.assert_not_called()

    def test_kicker_adapter_uses_sealed_role_not_weekly_table(self):
        import json
        import kicker_snapshot_input as adapter
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            def team(code, pid):
                return {"team": code, "roles": [{"role": "PK", "status": "ASSIGNED", "gsis_id": pid}],
                        "players": [{"gsis_id": pid, "pos": "PK", "official_eligible": True}]}
            snap = {"snapshot_sha256": "sealed", "schedule": {"game_id": "g", "season": 2026, "week": 13,
                     "home_team": "NO", "away_team": "GB"}, "roster_resolution": {
                     "home": team("NO", "new-kicker"), "away": team("GB", "other-kicker")}}
            with patch("pregame_snapshot.load_frozen_snapshot", return_value=snap):
                path = adapter.derive(snapshot, root)
                data = json.loads(path.read_text())
                self.assertEqual(data["assignments"], [[2026, 13, "GB", "other-kicker"], [2026, 13, "NO", "new-kicker"]])
                self.assertEqual(adapter.derive(snapshot, root), path)
                self.assertIn("new-kicker", data["assigned_without_history"])
                snap["roster_resolution"]["home"]["players"][0]["official_eligible"] = False
                with self.assertRaisesRegex(ValueError, "INELIGIBLE"):
                    adapter.derive(snapshot, root)

    def test_kicker_discovery_resolves_matchup_and_equivalent_weekly_copies(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snap = {"schedule": {"game_id": "g", "season": 2026, "week": 13,
                                 "home_team": "KC", "away_team": "LAR"}}
            base = {"schema": "kicker-fg-v1", "fit_seasons": [2025], "sigma": 0.3,
                    "recency": 0.5, "kickers": {},
                    "assignments": [[2026, 13, "KC", "k"], [2026, 13, "LA", "l"]]}
            a = root / "kicker-table-a.json"
            b = root / "kicker-table-b.json"
            c = root / "other.kicker-table.json"
            a.write_text(json.dumps(base))
            b.write_text(json.dumps(dict(base, assignments=base["assignments"] + [[2026, 13, "BUF", "b"]])))
            c.write_text(json.dumps(dict(base, built_for_snapshot={"game_ids": ["other"], "season": 2026, "week": 13})))
            self.assertEqual(slc_cli._local_artifact("--playcall-fg-kicker", None, (root,), None, snapshot=snap), a)
            c.write_text(json.dumps(dict(base, built_for_snapshot={"game_ids": ["g"], "season": 2026, "week": 13})))
            self.assertEqual(slc_cli._local_artifact("--playcall-fg-kicker", None, (root,), None, snapshot=snap), c)
            c.unlink()
            b.write_text(json.dumps(dict(base, assignments=[[2026, 13, "KC", "different"], [2026, 13, "LA", "l"]])))
            with self.assertRaisesRegex(ValueError, "CONFLICTING_MATCHUP_KICKER_TABLES"):
                slc_cli._local_artifact("--playcall-fg-kicker", None, (root,), None, snapshot=snap)

    def test_discovery_filters_snap_counts_by_target_before_ambiguity(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snap = {"schedule": {"game_id": "g", "season": 2026, "week": 13,
                                 "home_team": "KC", "away_team": "LA"}}
            for week in (11, 12, 13):
                (root / f"participation-snap-counts-{week}.json").write_text(json.dumps({
                    "season": 2026, "team_snaps": [["KC", week, 100], ["LA", week, 100]]}))
            valid = root / "participation-snap-counts-12.json"
            self.assertEqual(slc_cli._local_artifact("--participation-snap-counts", None, (root,), None,
                                                     snapshot=snap), valid)
            valid.unlink()
            with self.assertRaisesRegex(ValueError, "NO_MATCHUP_VALID_SNAP_COUNTS"):
                slc_cli._local_artifact("--participation-snap-counts", None, (root,), None, snapshot=snap)

    def test_registered_retry_checks_source_snapshot_database_and_artifact_bytes(self):
        import json
        import zipfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot = root / "snapshot.json"
            snap_pin = "a" * 64
            snapshot.write_text(json.dumps({"snapshot_sha256": snap_pin, "schedule": {"game_id": "g"}}))
            snapshot_hash = slc_cli._file_sha256(snapshot)
            db_hash = "b" * 64
            spec = MODELS["v2-frozen-tnf"]
            pack = root / "model.slcpkg"
            manifest = {"model_id": "v2-frozen-tnf", "model_code_commit": spec["code_commit"],
                        "game_id": "g", "snapshot_sha256": "c" * 64, "reference_sha256": "d" * 64,
                        "source_artifact_sha256": {"build_source_snapshot_sha256": snap_pin},
                        "full_game_capable": True}
            with zipfile.ZipFile(pack, "w") as archive:
                archive.writestr("manifest.json", json.dumps(manifest))
            digest = slc_cli._file_sha256(pack)
            Path(str(pack) + ".sha256").write_text(digest + "  " + pack.name + "\n")
            artifacts = {"--participation-field": {"sha256": "e" * 64, "path": "/old-host/field.json"}}
            entry = {"model_id": manifest["model_id"], "code_commit": spec["code_commit"],
                     "build_game_id": "g", "build_snapshot_file_sha256": snapshot_hash,
                     "build_source_db_sha256": db_hash, "package": pack.name, "sha256": digest,
                     "snapshot_sha256": manifest["snapshot_sha256"],
                     "reference_sha256": manifest["reference_sha256"], "build_input_artifacts": artifacts}
            relocated = {"--participation-field": {"sha256": "e" * 64, "path": "/new-host/field.json"}}
            slc_cli._registered_package_matches(entry, spec, snapshot, root, snapshot_hash, db_hash, relocated)
            with self.assertRaisesRegex(ValueError, "REGISTERED_PACKAGE_INPUT_MISMATCH"):
                slc_cli._registered_package_matches(entry, spec, snapshot, root, snapshot_hash, "f" * 64, relocated)
            relocated["--participation-field"]["sha256"] = "f" * 64
            with self.assertRaisesRegex(ValueError, "REGISTERED_PACKAGE_ARTIFACT_MISMATCH"):
                slc_cli._registered_package_matches(entry, spec, snapshot, root, snapshot_hash, db_hash, relocated)
            relocated["--participation-field"]["sha256"] = "e" * 64
            pack.write_text("corrupt")
            with self.assertRaisesRegex(ValueError, "REGISTERED_PACKAGE_HASH_MISMATCH"):
                slc_cli._registered_package_matches(entry, spec, snapshot, root, snapshot_hash, db_hash, relocated)

    def test_current_prepare_uses_pinned_source_and_history_without_compiler(self):
        import json
        from contextlib import contextmanager
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            snapshot, db = root / "snapshot.json", root / "db"
            snapshot.write_text(json.dumps({"schedule": {"game_id": "g", "season": 2026}}))
            db.write_text("fixture")
            out = root / "out"
            args = SimpleNamespace(all=False, current=True, snapshot=snapshot, out_dir=out,
                                   source_repo=root, prepare_inputs=True, check_inputs=False)
            visited = []
            @contextmanager
            def source(spec, **kwargs):
                visited.append(spec["code_commit"])
                yield root
            def resolve(model, spec, snap, **kwargs):
                self.assertEqual(kwargs["source_root"], root)
                self.assertEqual(kwargs["database"], db)
                self.assertEqual(kwargs["history_cache"], root / "prepared-history")
                return [], {}, []
            with patch.dict("os.environ", {"SLC_SOURCE_DB": str(db)}, clear=True), \
                    patch.object(slc_cli, "_build_source_root", source), \
                    patch.object(slc_cli, "_resolve_export_inputs", side_effect=resolve) as check, \
                    patch.object(slc_cli.subprocess, "run") as run:
                self.assertEqual(slc_cli.build(args), 0)
                self.assertEqual(check.call_count, len(CURRENT_MODELS))
                self.assertEqual(visited, [MODELS[m]["code_commit"] for m in CURRENT_MODELS])
                run.assert_not_called()
            self.assertFalse((out / "registry.json").exists())

    def test_current_input_check_never_creates_output_or_invokes_compiler(self):
        import json
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            db, snapshot = root / "db", root / "snapshot.json"
            db.write_text("fixture")
            snapshot.write_text(json.dumps({"schedule": {"game_id": "g", "season": 2026}}))
            out = root / "out"
            with patch.dict("os.environ", {"SLC_SOURCE_DB": str(db)}, clear=True), \
                    patch.object(slc_cli.subprocess, "run") as run:
                result = slc_cli.main(["pack", "build", "--current", "--check-inputs",
                                       "--snapshot", str(snapshot), "--out-dir", str(out)])
                self.assertEqual(result, 1)
                run.assert_not_called()
            self.assertFalse(out.exists())

    def test_build_all_reaches_data_host_preflight_when_all_models_are_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            out_dir = Path(temp)
            with patch.dict("os.environ", {}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "BUILD_CONFIGURATION_MISSING.*SLC_GAME_SNAPSHOT"):
                    slc_cli.main(["pack", "build", "--all", "--out-dir", str(out_dir)])
            self.assertEqual(list(out_dir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
