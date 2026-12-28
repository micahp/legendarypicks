"""Canonical identities and pinned source policies for the six SLC families.

Policy metadata is recorded for every family. The shared capture adapter is
enabled only for variants whose pinned inputs and policies are wired; a build
gate remains in place until each variant has completed its package smoke run.
"""
from __future__ import annotations

import json
from pathlib import Path


_V1_LAYERS = [
    "score_clock_playcalling", "team_offense_defense_outcomes",
    "formation_personnel_outcomes", "defensive_coverage_outcomes",
    "dirichlet_player_target_carry_shares",
    "qb_decisions", "player_conditioned_outcomes", "target_role_priors",
    "decision_labels", "decision_row_filter", "playbook_priors", "point_splits",
    "team_streak_splits", "league_streak_splits", "exact_yardline_outcomes",
    "current_streak_context",
]
_V16_LAYERS = [layer for layer in _V1_LAYERS if layer != "defensive_coverage_outcomes"]
_V16_LAYERS += ["season_adaptation", "exact_distance_yardage_outcomes", "conditional_pass_labels"]
_SHARED_BLOCKER_FIX_ARGS = [
    "--slc-blocker-fix", "run_scramble_backoff",
    "--slc-blocker-fix", "long_field_goal_feasibility",
    "--slc-blocker-fix", "blocked_kick_source_audit",
    "--slc-blocker-fix", "blocked_kick_geometry",
    "--slc-blocker-fix", "safety_free_kick_boundaries",
]


MODELS = {
    "v1": {
        "family": "v1", "code_commit": "58ef3861e5f3cc4006ab627102e55bd432ab399d",
        "source_root_env": "SLC_V1_SOURCE_ROOT", "profile": "v1_full_stack",
        "profile_model_id": "SLC_v1_full_stack",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_V1_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_V1_STREAK_FILE"},
        ],
        "build_args": [],
        "rules_policy": "nfl-2026-e2-successor", "enabled_layers": list(_V1_LAYERS),
        "experimental_flags": {}, "training_cutoff": "before_game_season_week_1",
        "training_cutoff_scope": "before_season_week_1",
        "required_components": ["play_pool", "kickoffs", "kick_outcomes", "overtime_drives",
                                "safety_kicks", "playcall_artifact", "streak_context"],
        "runtime_supported": True,
        "use_playcall_frame_cache": True,
        "build_supported": True,
    },
    "v1.5": {
        "family": "v1.5", "code_commit": "2eab8a89efffad23c00a1d451ac80e856579ac5a",
        "source_root_env": "SLC_V1_5_SOURCE_ROOT", "profile": "v1_full_stack",
        "profile_model_id": "SLC_v1_full_stack",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_V1_5_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_V1_5_STREAK_FILE"},
        ],
        "build_args": [],
        "rules_policy": "nfl-2026-e2-successor", "enabled_layers": list(_V1_LAYERS),
        "experimental_flags": {}, "training_cutoff": "before_game_season_week_1",
        "training_cutoff_scope": "before_season_week_1",
        "required_components": ["v1_full_stack", "season_cutoff_reference"],
        "runtime_supported": True, "build_supported": True,
        "use_playcall_frame_cache": True,
    },
    "v1.6": {
        "family": "v1.6", "code_commit": "1bb3bd50c4df5896e4d693245e48329c20c63254",
        "source_root_env": "SLC_V1_6_SOURCE_ROOT", "profile": "v1_6_candidate",
        "profile_model_id": "SLC_v1_6_candidate",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_V1_6_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_V1_6_STREAK_FILE"},
            {"flag": "--slc-materialized-history", "env": "SLC_V1_6_MATERIALIZED_HISTORY"},
        ],
        "build_args": ["--playcall-pass-label-mode", "conditional"],
        "rules_policy": "nfl-2026-e2-successor", "enabled_layers": list(_V16_LAYERS),
        "experimental_flags": {"coverage_outcomes": False, "season_adaptation": True,
                                "exact_distance_yardage": True, "pass_labels": "conditional"},
        "training_cutoff": "before_game_week",
        "training_cutoff_scope": "before_game_week",
        "required_components": ["v1_full_stack", "season_materialization", "exact_distance_yardage"],
        "runtime_supported": True, "use_playcall_frame_cache": True, "build_supported": True,
    },
    "v1.7": {
        "family": "v1.7", "code_commit": "1ca59e0d038b594b87c0dd5b4c78b0711b022043",
        "source_root_env": "SLC_V1_7_SOURCE_ROOT", "profile": "v1_7_candidate",
        "profile_model_id": "SLC_v1_7_candidate",
        "minimum_python": [3, 10],
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_V1_7_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_V1_7_STREAK_FILE"},
            {"flag": "--slc-materialized-history", "env": "SLC_V1_7_MATERIALIZED_HISTORY"},
            {"flag": "--slc-penalty-model", "env": "SLC_V1_7_PENALTY_MODEL"},
            {"flag": "--slc-penalty-manifest", "env": "SLC_V1_7_PENALTY_MANIFEST"},
            {"flag": "--slc-penalty-source-manifest", "env": "SLC_V1_7_PENALTY_SOURCE_MANIFEST"},
        ],
        "build_args": ["--playcall-pass-label-mode", "conditional",
                       "--slc-penalty-ruling-policy", "research"],
        "rules_policy": "nfl-2026-e2-successor-v1.7-penalty-transitions",
        "enabled_layers": list(_V16_LAYERS) + ["penalty_proposal_and_enforcement"],
        "experimental_flags": {"penalty_layer": "candidate", "penalty_ruling_policy": "research"},
        "training_cutoff": "before_game_week",
        "training_cutoff_scope": "before_game_week",
        "required_components": ["v1_6_candidate", "penalty_fit", "research_ruling_policy"],
        "runtime_supported": True, "use_playcall_frame_cache": True, "build_supported": True,
    },
    "v2": {
        "family": "v2", "code_commit": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
        "source_root_env": "SLC_V2_SOURCE_ROOT", "profile": "v1_full_stack",
        "profile_model_id": "SLC_v1_full_stack",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_V2_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_V2_STREAK_FILE"},
            {"flag": "--playcall-fg-kicker", "env": "SLC_V2_KICKER_TABLE"},
            {"flag": "--playcall-fg-kicker-sha256", "env": "SLC_V2_KICKER_SHA256", "kind": "value"},
            {"flag": "--participation-snap-counts", "env": "SLC_V2_SNAP_COUNTS"},
            {"flag": "--participation-snap-counts-sha256", "env": "SLC_V2_SNAP_COUNTS_SHA256", "kind": "value"},
        ],
        "build_args": ["--slc-v2", "--rng-protocol", "v2", "--playcall-pass-label-mode", "conditional",
                       "--playcall-decision", "--no-export-plays",
                       "--slc-blocker-fix", "run_scramble_backoff",
                       "--slc-blocker-fix", "long_field_goal_feasibility",
                       "--slc-blocker-fix", "blocked_kick_source_audit",
                       "--slc-blocker-fix", "blocked_kick_geometry",
                       "--slc-blocker-fix", "safety_free_kick_boundaries"],
        "rules_policy": "nfl-2026-e2-successor-v2",
        "enabled_layers": list(_V1_LAYERS) + ["season_adaptation", "participation_lineup",
                                              "snap_count_update", "team_kicker_field_goals",
                                              "blocker_fixes", "rng_protocol_v2"],
        "experimental_flags": {"slc_v2": True}, "training_cutoff": "before_game_week",
        "training_cutoff_scope": "before_game_week",
        "required_components": ["v1.5_stack", "v2_pinned_tables", "participation_snap_counts"],
        "runtime_supported": True, "use_playcall_frame_cache": True, "build_supported": True,
    },
    "pbv1": {
        "family": "pbv1", "code_commit": "8a1d984229cdc20f5ad076ebd81edc7f1be90c75",
        "source_root_env": "SLC_V2_SOURCE_ROOT", "profile": "v1_full_stack",
        "profile_model_id": "SLC_v1_full_stack",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_PBV1_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_PBV1_STREAK_FILE"},
            {"flag": "--playcall-pbv1-package", "env": "SLC_PBV1_PACKAGE"},
        ],
        "build_args": list(_SHARED_BLOCKER_FIX_ARGS),
        "rules_policy": "nfl-2026-e2-successor",
        "enabled_layers": list(_V1_LAYERS) + ["pbv1_personnel_package"],
        "experimental_flags": {"pbv1_package_sampler": True, "participation_field": False,
                                "slc_v2": False, "pbv1_integration": "label_only"},
        "training_cutoff": "before_game_season_week_1",
        "training_cutoff_scope": "before_season_week_1",
        "required_components": ["v1.5_stack", "pbv1_distribution"],
        "runtime_supported": True, "use_playcall_frame_cache": True, "build_supported": True,
    },
    "pbv1-off": {
        "family": "pbv1", "code_commit": "8a1d984229cdc20f5ad076ebd81edc7f1be90c75",
        "source_root_env": "SLC_V2_SOURCE_ROOT", "profile": "v1_full_stack",
        "profile_model_id": "SLC_v1_full_stack",
        "build_inputs": [
            {"flag": "--playcall-artifact", "env": "SLC_PBV1_OFF_PLAYCALL_ARTIFACT"},
            {"flag": "--playcall-streak-file", "env": "SLC_PBV1_OFF_STREAK_FILE"},
        ],
        "build_args": list(_SHARED_BLOCKER_FIX_ARGS),
        "rules_policy": "nfl-2026-e2-successor",
        "enabled_layers": list(_V1_LAYERS),
        "experimental_flags": {"pbv1_package_sampler": False, "participation_field": False,
                                "slc_v2": False, "pbv1_integration": "off"},
        "training_cutoff": "before_game_season_week_1",
        "training_cutoff_scope": "before_season_week_1",
        "required_components": ["v1.5_stack"],
        "runtime_supported": True, "use_playcall_frame_cache": True, "build_supported": True,
    },
}


# Distinct candidate identities: never change the frozen package definitions above.
# All V2 treatments share one reconciled engine; HE is explicit, not inherited
# from an undocumented runtime default. The candidate is matchup-bound.
from copy import deepcopy

_V2_CANDIDATE_SOURCE = "a0427d65c1fa8dc882d1bd2d2bb2ce51234cb116"
_V2_STREAK_LAYERS = ("current_streak_context", "league_streak_splits", "team_streak_splits")
for _name, _mode in (("v2-simplified", "disabled"),
                     ("v2-support-aware", "support_aware"),
                     ("v2-soft-conditioning", "soft")):
    _spec = deepcopy(MODELS["v2"])
    _spec["code_commit"] = _V2_CANDIDATE_SOURCE
    _spec["source_root_env"] = "SLC_V2_CONDITIONING_SOURCE_ROOT"
    _spec["build_inputs"] = [i for i in _spec["build_inputs"] if i["flag"] != "--playcall-streak-file"]
    _spec["build_inputs"] += [
        {"flag": "--participation-field", "env": "SLC_V2_PARTICIPATION_FIELD"},
        {"flag": "--participation-field-sha256", "env": "SLC_V2_PARTICIPATION_FIELD_SHA256", "kind": "value"},
        {"flag": "--season-score-file", "env": "SLC_V2_SEASON_SCORE_FILE"},
        {"flag": "--season-score-file-sha256", "env": "SLC_V2_SEASON_SCORE_SHA256", "kind": "value"},
    ]
    _spec["build_args"] += ["--participation-entry-current-season",
                            "--experimental-row-conditioning", _mode]
    for _layer in _V2_STREAK_LAYERS:
        _spec["build_args"] += ["--slc-disable-layer", _layer]
    _spec["disabled_layers"] = list(_V2_STREAK_LAYERS)
    _spec["enabled_layers"] = [l for l in _spec["enabled_layers"] if l not in _V2_STREAK_LAYERS]
    _spec["profile_model_id"] = "SLC_v1_ablation_" + "_".join(sorted(_V2_STREAK_LAYERS)) + "_row_conditioning_" + _mode
    _spec["experimental_flags"] = {"slc_v2": True, "row_conditioning_method": _mode,
                                   "participation_entry_current": True, "current_streak_context": False,
                                   "matchup_bound": True, "research_candidate": True}
    _spec["required_components"] += ["row_conditioning", "current_season_entry"]
    MODELS[_name] = _spec

# Source-pinned successor to the earlier frozen V2 package; not a repin of v2.
_frozen = deepcopy(MODELS["v2"])
_frozen["code_commit"] = "fa8c2ff9d531941616142ae6072119961500d381"
_frozen["source_root_env"] = "SLC_V2_TNF_SOURCE_ROOT"
_frozen["build_inputs"] += [
    {"flag": "--participation-field", "env": "SLC_V2_PARTICIPATION_FIELD"},
    {"flag": "--participation-field-sha256", "env": "SLC_V2_PARTICIPATION_FIELD_SHA256", "kind": "value"},
    {"flag": "--season-score-file", "env": "SLC_V2_SEASON_SCORE_FILE"},
    {"flag": "--season-score-file-sha256", "env": "SLC_V2_SEASON_SCORE_SHA256", "kind": "value"},
]
_frozen["build_args"] += ["--participation-entry-current-season"]
_frozen["experimental_flags"] = {"slc_v2": True, "participation_entry_current": True,
                                  "matchup_bound": True, "research_candidate": True}
MODELS["v2-frozen-tnf"] = _frozen

# Reconciled December 6 source candidates. Historical package names and pins stay immutable.
# Distinct IDs prevent accepting an older pack as today's source revision.
_RECONCILED_PINS = {
    "v1": "f62b361254b91644587a3fca7fadeedcac83daad",
    "v1.5": "f4f12df3e83c353a0abbd75e41b58908a61bb662",
    "v1.6": "42cc6e6017c1ac0fb3072c87d65ec89608f7e597",
    "v1.7": "60980da1224c035cc2f9d631db2de262c92f0451",  # explicit score-source input port; December 7
    # 7bbe522a plus the feasible-groups draw in participation_field.py and pre_event.py (2aa1eb97, December 9)
    "v2-simplified": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
    "v2-support-aware": "2aa1eb97839bb94171980bd6c388008b2f79d9d6",
    "v2-soft-conditioning": "2aa1eb97839bb94171980bd6c388008b2f79d9d6"
}
for _previous, _source in _RECONCILED_PINS.items():
    _candidate = deepcopy(MODELS[_previous])
    _candidate["code_commit"] = _source
    _candidate["source_root_env"] = _candidate["source_root_env"].replace("_SOURCE_ROOT", "_RECONCILED_SOURCE_ROOT")
    MODELS[_previous + "-reconciled"] = _candidate

# Current season-adapted V1.6/V1.7 must use the same explicit cutoff-checked
# data release as V2; do not modify historical package definitions.
for _name in ("v1.6-reconciled", "v1.7-reconciled"):
    MODELS[_name]["build_inputs"] += [
        {"flag": "--season-score-file", "env": "SLC_V2_SEASON_SCORE_FILE"},
        {"flag": "--season-score-file-sha256", "env": "SLC_V2_SEASON_SCORE_SHA256", "kind": "value"},
    ]

# A penalty-enabled V1.7 research model is not release-validated. The current
# strict build/launch gate must not certify it as an ordinary forecast.
MODELS["v1.7-reconciled"]["experimental_flags"]["research_only_penalties"] = True

# Canonical campaign selection; PBV1 and older package controls are deliberately
# excluded. This is a source/config selection, not an assertion of pack readiness.
CURRENT_MODELS = (
    "v1-reconciled", "v1.5-reconciled", "v1.6-reconciled", "v1.7-reconciled",
    "v2-frozen-tnf", "v2-simplified-reconciled",
    "v2-support-aware-reconciled", "v2-soft-conditioning-reconciled",
)


# Static model assets are source-owned and independent of the target week.
# The same committed fit is present in both current V2 source pins.
PARTICIPATION_FIELD_ASSET = {
    "id": "participation-field-v4-2022-2025",
    "path": "docs/research/participation-model-2026-11-02/outputs/field_v4_decay075_2020_2025.json",
    "sha256": "9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41",
    "git_blob": "028732d68ec4e198da6ecc298ccfe38550ebb9fa",
}
for _name in CURRENT_MODELS:
    if MODELS[_name]["family"] == "v2":
        MODELS[_name]["static_assets"] = {"--participation-field": dict(PARTICIPATION_FIELD_ASSET)}


# Autonomous source execution is part of the model catalog, but it does not
# use the statistical reference-pack serializer. Preserve the admitted
# ordinary engine and do not silently promote the Week 13 experimental pin.
AUTONOMOUS_MODELS = {
    "v1-complete": {
        "code_commit": "bd13a9acd4ab5868f2b99bc3161e20c44c4dea66",
        "gridiron_commit": "2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19",
        "entrypoint": "scripts/nfl_sequence/simulate_autonomous_gridiron.py",
        "execution": "autonomous_source",
        "participation_entry_current": True,
        "exact_legal_placement": False,
        "research_play_policy": False,
        "playbook_manifest_sha256": "220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac",
    },
}
# Opt-in same-checkout migration candidate. The admitted immutable model remains unchanged.
# The actual clean checkout commit is recorded by the candidate runner.
AUTONOMOUS_MODELS["v1-complete-integrated"] = {
    key: value for key, value in AUTONOMOUS_MODELS["v1-complete"].items()
    if key != "code_commit"
}
AUTONOMOUS_MODELS["v1-complete-integrated"].update({
    "origin_code_commit": "bd13a9acd4ab5868f2b99bc3161e20c44c4dea66",
    "source_subdir": "scripts/nfl_sequence/models/v1_complete",
    "execution": "integrated_autonomous_source",
    "research_candidate": True,
})
CURRENT_AUTONOMOUS_MODELS = ("v1-complete",)


# Each model folder holds its own setup.json. Its entries are the registry source for those models.
for _family in ("v1", "v2", "v2_frozen"):
    _setup = json.loads((Path(__file__).resolve().parent / "models" / _family / "setup.json").read_text())
    MODELS.update(_setup["models"])


# Explicit repair replay, separate from the immutable current benchmark cohort.
SOURCE_EXECUTION_MODELS = CURRENT_MODELS + ("v1.7-goal-line-repaired",)

ALIASES = {name: name for name in MODELS}
ALIASES.update({"v1.7-penalties-on": "v1.7", "pbv1-label-only": "pbv1"})


def get_model(model_id):
    try:
        return MODELS[ALIASES[model_id]]
    except KeyError as exc:
        raise ValueError(f"unknown SLC model {model_id!r}; choose one of {', '.join(MODELS)}") from exc
