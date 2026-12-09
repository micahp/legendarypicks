"""The fixed settings of the reconciled V2 model. They are part of the model, not run-time options.

Only the row-conditioning mode differs between flavors (see v2_flavors). The inputs that
identify the data (database, snapshot, artifacts, participation files) are passed by the caller.
"""
BLOCKER_FIXES = ('run_scramble_backoff', 'long_field_goal_feasibility', 'blocked_kick_source_audit',
                 'blocked_kick_geometry', 'safety_free_kick_boundaries')


def fixed_settings(row_conditioning_method):
    """Keyword settings for slc_engine.load_reference, identical for every game and every run."""
    return {
        'team_outcomes': True,
        'transition_strength': False,
        'formation': True,
        'player_shares': True,
        'dirichlet_shares': True,
        'exact_yardline': True,
        'coverage': True,
        'point_splits': True,
        'streak': False,
        'streak_league': False,
        'target_roles': True,
        'decision': True,
        'decision_filter': True,
        'pass_label_mode': 'conditional',
        'qb_decisions': True,
        'qb_run_role_style': False,
        'player_outcomes': True,
        'player_outcomes_receiver_only': False,
        'playbook': True,
        'score_clock_playcalling': True,
        'personnel_first': True,
        'season_adapt': True,
        'season_adapt_n0': 4.0,
        'participation_entry_current': True,
        'workload_adaptive': None,
        'experimental_workload_estimator': None,
        'pbv1_table': None,
        'fg_ordinary_cutoff': 60.0,
        'blocker_fixes': list(BLOCKER_FIXES),
        'row_conditioning_method': row_conditioning_method,
    }
