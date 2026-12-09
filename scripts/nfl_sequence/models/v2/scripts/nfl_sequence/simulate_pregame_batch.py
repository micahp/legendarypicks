#!/usr/bin/env python3
"""Run reproducible full-game simulations and report their outcome distribution.

Example:
  python3 scripts/nfl_sequence/simulate_pregame_batch.py \
    --game-id 2026_07_KC_SEA --as-of 2026-10-25T22:44:00Z \
    --kickoff-utc 2026-10-26T00:20:00Z \
    --kickoff-source-url https://www.chiefs.com/news/how-to-watch-and-listen-week-7-chiefs-vs-seahawks \
    --games 10000 --seed-start 1 --out batch.json

Registered, availability-aware run (opt-in; needs the pinned full-depth roster):
  python3 scripts/nfl_sequence/simulate_pregame_batch.py ... \
    --roster-snapshot ROSTER.json --roster-provenance PROVENANCE.json \
    --availability-store /root/lp-snapshots/nfl --register-dir /root/lp-snapshots/nfl-sim-runs

All seeds are retained. Score forecasts and win rates use only valid, untied complete games, with that sample size and
coverage reported. A separate regulation-end distribution includes ties and guarded games that reached the clock end;
partial-game points are recorded per seed but never presented as final scores.
"""
from __future__ import annotations

import argparse
import copy
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import gzip
import json
import math
from pathlib import Path
import shlex
import sqlite3
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
# SLC v2 (--slc-v2): the pinned tables each v2 layer loads unless the run names another (amendments 6 and 7).
SLC_V2_TABLES = {
    'participation_field': ('docs/research/participation-model-2026-11-02/outputs/field_v4_decay075_2020_2025.json',
                            '9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41'),
    'playcall_fg_kicker': ('docs/research/fg-kicker-2026-11-04/kicker_table_through_2025_assign_2026_w09.json',
                           '4d21b4de6e0ccbced271cd2cd81ded42528a6ad928319fa6e2157f47bacd9caf'),
}
REPO = HERE.parents[1]
BACKEND = REPO / 'backend'
sys.path[:0] = [str(HERE), str(BACKEND)]

import e1_drive as e1  # noqa: E402
import e2_reference as er  # noqa: E402
import game_state as gs  # noqa: E402
import pregame_batch as aggregation  # noqa: E402
import pregame_snapshot  # noqa: E402
import pregame_context  # noqa: E402
import availability_adapter  # noqa: E402
import game_info_snapshot  # noqa: E402
import sim_run_registry  # noqa: E402
import try_policy as try_policy_module  # noqa: E402
import simulate_pregame_game as game_cli  # noqa: E402
import slc_engine  # noqa: E402
import slc_config  # noqa: E402
import rng_protocol  # noqa: E402
import slc_outputs  # noqa: E402
import historical_archive  # noqa: E402
import source_preflight  # noqa: E402
import football_assertions  # noqa: E402
import seed_selection  # noqa: E402
import run_input_inventory  # noqa: E402

SCHEMA = 'lp-statistical-game-batch-1'
PLAYER_CATEGORIES = {
    'passing': ('att', 'comp', 'yds', 'td', 'int', 'sacked', 'sack_yds'),
    'rushing': ('att', 'yds', 'td'),
    'receiving': ('tgt', 'rec', 'yds', 'td'),
    'miscellaneous': ('fumbles_lost',),
}
V1_FILES = ('backend/lock_nfl_week.py', 'backend/nfl_ratings.py', 'backend/nfl_ratings_data.py')
V1_CONFIG = {'half_life': 6.0, 'cap': 14.0, 'prior_games': 4.0, 'sigma': 13.295,
             'prior_shrink': 1.0 / 3.0}


def _canonical_sha(value):
    encoded = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def _reproduction_command(args, seed):
    """Return a shell-safe, single-seed command with the same model inputs and flags."""
    command = [sys.executable, 'scripts/nfl_sequence/simulate_pregame_batch.py']
    if args.snapshot_file:
        command.extend(['--snapshot-file', str(args.snapshot_file)])
    if args.game_id:
        command.extend(['--game-id', str(args.game_id)])
    if args.as_of:
        command.extend(['--as-of', str(args.as_of)])
    for option, value in (
        ('--kickoff-utc', args.kickoff_utc),
        ('--kickoff-source-url', args.kickoff_source_url),
        ('--db', args.db),
        ('--roster-snapshot', args.roster_snapshot),
        ('--roster-provenance', args.roster_provenance),
        ('--home-market-margin', args.home_market_margin),
        ('--market-total', args.market_total),
    ):
        if value is not None:
            command.extend([option, str(value)])
    if args.allow_unverified_current_schedule_exploratory:
        command.append('--allow-unverified-current-schedule-exploratory')

    command.extend([
        '--games', '1', '--seed-start', str(seed),
        '--context-mode', args.context_mode,
        '--context-bandwidth', str(args.context_bandwidth),
        '--context-min-source-games', str(args.context_min_source_games),
        '--try-policy', args.try_policy,
        '--progress-every', '0', '--out', 'REPLAY.json',
    ])
    if args.team_tendency:
        command.append('--team-tendency')
    if args.no_safety_table:
        command.append('--no-safety-table')
    if args.playcall_artifact:
        command.extend(['--playcall-artifact', str(args.playcall_artifact)])
    if not any(fix != 'restore_sack_mass' for fix in args.slc_blocker_fix):
        command.append('--no-slc-blocker-fixes')
    for fix in args.slc_blocker_fix:
        if fix == 'restore_sack_mass':
            command.append('--ablation-restore-sack-mass')
        else:
            command.extend(['--slc-blocker-fix', fix])
    if getattr(args, 'expected_stream_root_sha256', None):
        command.extend(['--expected-stream-root-sha256', args.expected_stream_root_sha256])
    if getattr(args, 'paired_layer_baseline_ledger', None):
        command.extend(['--paired-layer-baseline-ledger', args.paired_layer_baseline_ledger])
    for flag in ('experimental_workload_estimator', 'workload_adaptive_input', 'workload_adaptive_sha256',
                 'workload_concentrations', 'paired_workload_baseline_ledger', 'paired_lineup_baseline_ledger'):
        value = getattr(args, flag, None)
        if value is not None:
            command.extend(['--' + flag.replace('_', '-'), str(value)])
    if args.slc_blocker_fix:
        command.extend(['--slc-fg-ordinary-cutoff', str(args.slc_fg_ordinary_cutoff)])
    if args.slc_profile != 'custom':
        command.extend(['--slc-profile', args.slc_profile])
    for layer in args.slc_disable_layer:
        command.extend(['--slc-disable-layer', layer])
    if getattr(args, 'experimental_row_conditioning', 'legacy') != 'legacy':
        command.extend(['--experimental-row-conditioning', args.experimental_row_conditioning])
    if args.historical_archive_reconstruction:
        command.append('--historical-archive-reconstruction')
        command.extend(['--readiness-matrix', str(args.readiness_matrix), '--archive-manifest', str(args.archive_manifest),
                        '--archive-root', str(args.archive_root)])
        if args.historical_streak_file:
            command.extend(['--historical-streak-file', str(args.historical_streak_file)])
    if args.export_boxscores:
        command.append('--export-boxscores')
    else:
        command.append('--no-export-boxscores')
    command.append('--export-plays' if args.export_plays else '--no-export-plays')
    if getattr(args, 'slc_v2', False):
        command.append('--slc-v2')
    for flag, sha in (('participation_field', 'participation_field_sha256'),
                      ('participation_snap_counts', 'participation_snap_counts_sha256'),
                      ('playcall_fg_kicker', 'playcall_fg_kicker_sha256'),
                      ('season_score_file', 'season_score_file_sha256')):  # data inputs, so a replay runs the same model
        if getattr(args, flag, None):
            command.extend([f"--{flag.replace('_', '-')}", str(getattr(args, flag)),
                            f"--{sha.replace('_', '-')}", getattr(args, sha)])
    if getattr(args, 'participation_field', None):
        command.append('--participation-entry-current-season' if getattr(args, 'participation_entry_current_season', True)
                       else '--no-participation-entry-current-season')
    if getattr(args, 'paired_randomness', False):
        command.append('--paired-randomness')
    command.append(f"--rng-protocol={getattr(args, 'rng_protocol', rng_protocol.V1)}")

    if args.playcall_point_splits_cache:
        command.extend(['--playcall-point-splits-cache', str(args.playcall_point_splits_cache)])
    elif args.playcall_point_splits:
        command.append('--playcall-point-splits')
    if args.playcall_streak_cache:
        command.extend(['--playcall-streak-cache', str(args.playcall_streak_cache)])
    elif args.playcall_streak_splits:
        command.append('--playcall-streak-splits')
    if args.playcall_streak_file:
        command.extend(['--playcall-streak-file', str(args.playcall_streak_file)])

    for flag, enabled in (
        ('--playcall-team-outcomes', args.playcall_team_outcomes),
        ('--playcall-transition-strength', args.playcall_transition_strength),
        ('--playcall-formation', args.playcall_formation),
        ('--playcall-coverage', args.playcall_coverage),
        ('--playcall-player-shares', args.playcall_player_shares),
        ('--playcall-dirichlet-shares', args.playcall_dirichlet_shares),
        ('--playcall-exact-yardline', args.playcall_exact_yardline),
        ('--playcall-target-roles', args.playcall_target_roles),
        ('--playcall-decision', args.playcall_decision),
        ('--playcall-decision-unfiltered', args.playcall_decision_unfiltered),
        ('--playcall-playbook', args.playcall_playbook),
        ('--playcall-qb-decisions', args.playcall_qb_decisions),
        ('--playcall-qb-run-role-style', args.playcall_qb_run_role_style),
        ('--playcall-player-outcomes', args.playcall_player_outcomes),
        ('--playcall-player-outcomes-receiver-only', args.playcall_player_outcomes_receiver_only),
        ('--playcall-streak-league', args.playcall_streak_league),
    ):
        if enabled:
            command.append(flag)
    if getattr(args, 'playcall_pass_label_mode', 'legacy') != 'legacy':
        command.extend(['--playcall-pass-label-mode', args.playcall_pass_label_mode])
    return shlex.join(command)


def _utc_timestamp(value, label):
    if not value:
        raise ValueError(f'{label} is missing')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _baseline_v1(db, snapshot):
    """Use an immutable pregame v1 lock, or fit v1 on inputs available at the frozen cutoff."""
    schedule = snapshot['schedule']
    season, week = int(schedule['season']), int(schedule['week'])
    if season >= e1.HOLDOUT_SEASON:
        # the v1 lock and its fit both read this season's results, which the holdout forbids
        return {'status': 'unavailable', 'reason': f'{e1.HOLDOUT_SEASON} is the holdout; v1 comparison not computed'}
    cutoff = datetime.fromisoformat(snapshot['as_of'].replace('Z', '+00:00')).astimezone(timezone.utc)
    con = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=30)
    try:
        locked_rows = con.execute(
            "SELECT g.run_id, g.model_version, g.proj_home, g.proj_away, g.proj_margin, g.proj_total, "
            "g.p_home_win, g.locked_at, g.home, g.away, g.season, g.week, r.started_at, r.params_json "
            "FROM game_projections g JOIN model_runs r ON r.run_id=g.run_id "
            "WHERE g.league='nfl' AND g.game_id=? AND g.locked=1 AND r.status='ok' "
            "AND r.model='nfl-ratings-v1' AND g.model_version LIKE 'nfl-v1 %' "
            "ORDER BY g.locked_at", (schedule['game_id'],)
        ).fetchall()
        row = None
        schedule_source = None
        schedule_ingested_at = schedule.get('ingested_at')
        explicitly_unverified = (schedule.get('availability_classification')
                                 == 'current_row_unverified_exploratory')
        if (not explicitly_unverified and schedule_ingested_at
                and _utc_timestamp(schedule_ingested_at, 'snapshot schedule ingested_at') <= cutoff):
            row = schedule
            schedule_source = 'hash_pinned_snapshot_schedule_version'
        elif not explicitly_unverified:
            try:
                row = pregame_snapshot.schedule_at(con, schedule['game_id'], cutoff)
            except sqlite3.OperationalError as exc:
                if 'nfl_schedule_versions' not in str(exc):
                    raise
            if row is not None:
                schedule_source = 'nfl_schedule_versions'
        schedule_verified = row is not None
        if row is not None:
            db_season, db_week, db_type, home, away, gameday = (
                row[key] for key in ('season', 'week', 'game_type', 'home_team', 'away_team', 'gameday'))
            location = row.get('location', schedule.get('location'))
            if (int(db_season), int(db_week), db_type, home, away) != (
                    season, week, schedule['game_type'], schedule['home_team'], schedule['away_team']):
                raise ValueError('v1 baseline schedule identity disagrees with the frozen snapshot')
            for key in ('gameday', 'gametime', 'location', 'source'):
                if schedule.get(key) is not None and row.get(key) != schedule[key]:
                    raise ValueError(f'v1 baseline schedule {key} disagrees with the frozen snapshot')
        else:
            db_season, db_week = season, week
            home, away = schedule['home_team'], schedule['away_team']
            gameday, location = schedule.get('gameday'), schedule.get('location')
        if gameday and datetime.fromisoformat(gameday).date() > cutoff.date():
            raise ValueError('v1 baseline target game date is after the frozen cutoff')

        kickoff = schedule.get('scheduled_kickoff_utc')
        kickoff_time = _utc_timestamp(kickoff, 'snapshot scheduled kickoff') if kickoff else None
        if locked_rows:
            if kickoff_time is None:
                raise ValueError('stored v1 lock cannot be classified without a verified kickoff timestamp')
            candidates = []
            for row in locked_rows:
                lock_time = _utc_timestamp(row[7], 'stored v1 lock timestamp')
                if lock_time >= kickoff_time.astimezone(timezone.utc):
                    continue
                if (row[8], row[9], int(row[10]), int(row[11])) != (home, away, season, week):
                    continue
                candidates.append((lock_time, row))
            if not candidates:
                raise ValueError('no stored v1 lock matches the cutoff schedule identity before kickoff')
            eligible_locks = [item for item in candidates if item[0] <= cutoff]
            locked_time, locked = max(eligible_locks or candidates, key=lambda item: item[0])
            (run_id, model_version, home_points, away_points, margin, total, p_home, locked_at,
             locked_home, locked_away, locked_season, locked_week, run_started, params_json) = locked
            cutoff_delta = (locked_time - cutoff).total_seconds()
            try:
                params = json.loads(params_json)
                if not isinstance(params, dict):
                    raise ValueError('lock parameters must be an object')
            except (TypeError, ValueError):
                params = {}
            params_status = 'available' if params else 'unavailable_or_malformed'
            sigma = params.get('sigma')
            if not isinstance(sigma, (int, float)) or isinstance(sigma, bool) or not math.isfinite(sigma) or sigma <= 0:
                sigma = None
                params_status = 'sigma_unavailable_or_invalid'
            lock_is_comparable = cutoff_delta <= 0 and schedule_verified
            if cutoff_delta > 0:
                lock_status = 'exploratory_later_lock'
                cutoff_note = 'v1 lock is later than the frozen simulation cutoff'
            elif not schedule_verified:
                lock_status = 'exploratory_schedule_unverified'
                cutoff_note = 'v1 lock is within the cutoff, but schedule availability at the cutoff is unverified'
            else:
                lock_status = 'available'
                cutoff_note = 'v1 lock and schedule version were recorded by the frozen simulation cutoff'
            return {
                'status': lock_status,
                'comparable_at_snapshot_cutoff': lock_is_comparable,
                'source': 'immutable_locked_v1_projection',
                'model': 'Legendary Picks NFL points model v1', 'model_version': model_version,
                'run_id': run_id, 'locked_at': locked_at, 'run_started_at': run_started,
                'snapshot_cutoff_offset_seconds': cutoff_delta,
                'cutoff_note': cutoff_note,
                'schedule_provenance': {'verified': schedule_verified, 'source': schedule_source,
                                        'snapshot_schedule_ingested_at': schedule_ingested_at},
                'training': {'prior_season': season - 1, 'current_season': season,
                             'current_season_week_exclusive': week,
                             'fit_games': params.get('fit_games'), 'as_of': snapshot['as_of']},
                'projected_home_points': home_points, 'projected_away_points': away_points,
                'projected_home_minus_away': margin, 'projected_total': total,
                'home_win_probability': p_home,
                'win_probability_sigma_points': sigma,
                'stored_parameters_status': params_status,
            }

        if not schedule_verified:
            raise ValueError('cannot reconstruct v1 without a schedule version observed by the frozen cutoff')

        import nfl_ratings as nr
        import nfl_ratings_data as nrd

        unscored = [game_id for game_id, result in con.execute(
            "SELECT game_id, result FROM nfl_schedule WHERE season=? AND game_type='REG' AND week<? "
            "ORDER BY game_id", (season, week)) if result is None]
        if unscored:
            raise ValueError(f'v1 baseline has {len(unscored)} unscored earlier game(s): {", ".join(unscored[:5])}')
        prior_total, prior_scored, prior_latest = con.execute(
            "SELECT COUNT(*), SUM(home_score IS NOT NULL AND away_score IS NOT NULL), MAX(gameday) "
            "FROM nfl_schedule WHERE season=? AND game_type='REG'", (season - 1,)
        ).fetchone()
        if not prior_total or prior_scored != prior_total:
            raise ValueError(f'v1 baseline prior season {season - 1} is not fully scored')
        if prior_latest and datetime.fromisoformat(prior_latest).date() > cutoff.date():
            raise ValueError('v1 baseline prior season contains games after the frozen cutoff')
        current_latest = con.execute(
            "SELECT MAX(gameday) FROM nfl_schedule WHERE season=? AND game_type='REG' AND week<? "
            "AND home_score IS NOT NULL AND away_score IS NOT NULL", (season, week)
        ).fetchone()[0]
        if current_latest and datetime.fromisoformat(current_latest).date() > cutoff.date():
            raise ValueError('v1 baseline training game date is after the frozen cutoff')

        prior = nrd.prior_for_season(con, season, shrink=V1_CONFIG['prior_shrink'],
                                     half_life=V1_CONFIG['half_life'], cap=V1_CONFIG['cap'],
                                     prior_games=V1_CONFIG['prior_games'])
        fit, games_used = nrd.fit_for_week(con, season, week, prior=prior,
                                           half_life=V1_CONFIG['half_life'], cap=V1_CONFIG['cap'],
                                           prior_games=V1_CONFIG['prior_games'])
        model_version = ('nfl-v1 half_life=6 cap=14 prior_games=4 prior_shrink=%.4f sigma=13.295'
                         % V1_CONFIG['prior_shrink'])
        neutral = (location or '').strip().lower() == 'neutral'
        home_points, away_points = nr.expected_points(fit, home, away, neutral)
        fit_sha = _canonical_sha({'mu': fit.mu, 'h': fit.h, 'offense': fit.o, 'defense': fit.d,
                                  'games_used': games_used})
        baseline = {
            'status': 'exploratory_reconstructed_fit', 'comparable_at_snapshot_cutoff': False,
            'source': 'frozen_v1_fit_from_current_chronologically_filtered_rows',
            'model': 'Legendary Picks NFL points model v1',
            'model_version': model_version, 'fit_sha256': fit_sha,
            'training': {'prior_season': season - 1, 'current_season': season,
                         'current_season_week_exclusive': week, 'fit_games': games_used,
                         'as_of': snapshot['as_of']},
            'neutral_site': neutral,
            'projected_home_points': home_points, 'projected_away_points': away_points,
            'projected_home_minus_away': home_points - away_points,
            'projected_total': home_points + away_points,
            'home_win_probability': nr.win_probability(home_points - away_points, V1_CONFIG['sigma']),
            'win_probability_sigma_points': V1_CONFIG['sigma'], 'fit_configuration': V1_CONFIG,
        }
        return baseline
    finally:
        con.close()


def _player_template(snapshot):
    roles_by_player = defaultdict(list)
    for side in ('home', 'away'):
        roster = snapshot['rosters'][side]
        for player in roster['players']:
            player_id = str(player['gsis_id'])
            roles_by_player[(side, player_id)].append(player)
    players = {}
    position_priority = {'QB': 0, 'RB': 1, 'FB': 2, 'WR': 3, 'TE': 4}
    for (side, player_id), roles in roles_by_player.items():
        roster = snapshot['rosters'][side]
        primary = min(roles, key=lambda player: (
            position_priority.get(player['pos_abb'], 5), not player.get('starter', False),
            player['pos_rank'], player.get('group', 'unclassified'),
        ))
        players[player_id] = {
            'player_id': player_id, 'player_name': primary['player_name'],
            'position': primary['pos_abb'], 'team': roster['team'], 'side': side,
            'starter': any(player.get('starter', player['pos_rank'] == 1) for player in roles),
            'roster_roles': [
                {'group': player.get('group', 'unclassified'), 'position': player['pos_abb'],
                 'depth_rank': player['pos_rank'],
                 'starter': player.get('starter', player['pos_rank'] == 1)}
                for player in sorted(roles, key=lambda item: (item.get('group', 'unclassified'),
                                                               item['pos_abb'], item['pos_rank']))
            ],
        }
    return players


def _player_projections(snapshot, totals, games):
    if games < 1:
        return {'sample_games': 0, 'attribution': 'pregame_depth_chart_role_sample', 'players': []}
    rows = []
    metadata = _player_template(snapshot)
    for player_id, total in sorted(totals.items()):
        meta = metadata.get(player_id, {'player_id': player_id})
        row = dict(meta)
        for category, fields in PLAYER_CATEGORIES.items():
            row[category] = {field: round(total.get((category, field), 0) / games, 4) for field in fields}
        row['yards_from_scrimmage'] = round(
            (total.get(('rushing', 'yds'), 0) + total.get(('receiving', 'yds'), 0)) / games, 4)
        rows.append(row)
    return {
        'sample_games': games,
        'attribution': 'pregame_depth_chart_role_sample',
        'note': ('Means include zero production for nonparticipating games. Player results are role allocations from '
                 'sampled historical plays, not player-specific performance projections.'),
        'players': rows,
    }


def require_overtime_reference(ref):
    """Refuse before any seed runs when the observed overtime references are missing. Overtime is part of every full game,
    so a reference without it would only produce regulation-only predictions."""
    def probability(value):
        return type(value) in (int, float) and 0 <= value <= 1

    pool = getattr(ref, 'overtime_pool', None)
    tries = getattr(ref, 'overtime_try_p_two', None)
    choice = getattr(ref, 'overtime_p_kick', None)
    required_buckets = {label for _, _, label in gs.TRY_MARGIN_BUCKETS}
    missing = []
    if not pool:
        missing.append('overtime drive pool')
    if (not isinstance(tries, dict) or not required_buckets <= tries.keys()
            or not all(probability(tries[label]) for label in required_buckets)):
        missing.append('overtime try table')
    if not probability(choice):
        missing.append('overtime kick-or-receive model')
    if missing:
        raise OvertimeReferenceMissing('overtime is played in every full game; the reference has missing or invalid '
                                       + ', '.join(missing) + '. Refusing to run regulation-only predictions.')


class OvertimeReferenceMissing(RuntimeError):
    """The observed overtime references did not load. Raised at preflight, before any seed is simulated."""


def _record_outcome(seed, record=None, error=None, validation_error=False):
    if record is None:
        return {'seed': seed, 'status': 'simulation_error', 'blocker': None,
                'valid_full_game': False, 'complete_game': False, 'regulation_end_reached': False,
                'tied_at_regulation_end': False, 'home_points': None, 'away_points': None,
                'score_scope': 'none', 'error': str(error)}
    blocker = record.get('blocker')
    regulation_end = bool(record.get('regulation_end_reached') or (
        blocker == 'overtime_not_modelled' and record.get('final_quarter') == 4
        and record.get('final_clock_seconds') == 0))
    tied_at_regulation_end = bool(
        blocker == 'overtime_not_modelled' and record.get('final_quarter') == 4
        and record.get('final_clock_seconds') == 0 and record.get('tied'))
    valid = bool(record.get('valid_full_game') and record.get('complete_game') and not validation_error)
    status = 'validation_error' if validation_error else record.get('status', 'unknown')
    row = {
        'seed': seed, 'status': status, 'blocker': blocker,
        'valid_full_game': valid, 'complete_game': bool(record.get('complete_game') and not validation_error),
        'regulation_end_reached': regulation_end, 'tied_at_regulation_end': tied_at_regulation_end,
        'final_tie': bool(record.get('tied')) if record.get('complete_game') else None,
        'home_points': record.get('points', {}).get('A'), 'away_points': record.get('points', {}).get('B'),
        'score_scope': 'valid_final' if valid else 'regulation_end_only' if regulation_end else 'partial',
        'unsupported_rules': record.get('unsupported_rules', []),
        'error': str(error) if error else None,
    }
    if 'research_integration' in record:  # present only with a research flag on; flags-off rows are unchanged
        row['research_integration'] = record['research_integration']
    return row


def _replay_examples(outcomes):
    valid = [row for row in outcomes if row['valid_full_game']]
    if not valid:
        return {}
    mean_margin = sum(row['home_points'] - row['away_points'] for row in valid) / len(valid)
    highest = max(valid, key=lambda row: (row['home_points'] + row['away_points'], -row['seed']))
    lowest = min(valid, key=lambda row: (row['home_points'] + row['away_points'], row['seed']))
    closest = min(valid, key=lambda row: (abs(row['home_points'] - row['away_points'] - mean_margin), row['seed']))
    return {
        'high_total': {'seed': highest['seed'], 'total': highest['home_points'] + highest['away_points']},
        'low_total': {'seed': lowest['seed'], 'total': lowest['home_points'] + lowest['away_points']},
        'closest_to_mean_margin': {'seed': closest['seed'], 'home_minus_away': closest['home_points'] - closest['away_points']},
        'reproduction': ('Save the payload pregame_snapshot as JSON, then run simulate_pregame_batch.py with the same '
                         'database and model options, --snapshot-file PATH, --games 1, and the listed --seed-start.'),
    }


ERROR_STATUSES = ('simulation_error', 'validation_error')


def _artifact_hashes(value, path='profile'):
    hashes = {}
    if isinstance(value, dict):
        for key, item in value.items():
            item_path = f'{path}.{key}'
            if isinstance(item, str) and ('sha256' in key.lower() or 'hash' in key.lower()):
                hashes[item_path] = item
            else:
                hashes.update(_artifact_hashes(item, item_path))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            hashes.update(_artifact_hashes(item, f'{path}[{index}]'))
    return hashes


class FinishedSeeds(dict):
    """Latest row per seed plus an audit count of retry/duplicate rows in the append-only ledger."""
    def __init__(self):
        super().__init__()
        self.duplicate_rows = 0


def _preserve_failed_record(directory, seed, record, outcome, snapshot, rng_plan, identities):
    """Save each distinct failure immutably before its outcome is written to the ledger."""
    payload = {'schema': 'lp.nfl.failed-game-record.v1', 'seed': seed,
               'record': record, 'status': outcome.get('status'), 'blocker': outcome.get('blocker'),
               'error': outcome.get('error'), 'unresolved_transition': outcome.get('unresolved_transition'),
               'boxscore_error': outcome.get('boxscore_error'),
               'assertion_failure': outcome.get('assertion_failure'),
               'snapshot_sha256': snapshot.get('snapshot_sha256'),
               'rng_protocol': rng_plan.manifest() if rng_plan else None,
               'input_identities': identities}
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    compressed = gzip.compress(raw, mtime=0)
    digest = hashlib.sha256(compressed).hexdigest()
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'seed-{seed}-{digest}.json.gz'
    try:
        with path.open('xb') as handle:
            handle.write(compressed)
    except FileExistsError:
        if path.read_bytes() != compressed:
            raise ValueError(f'failure record already exists with different content: {path}')
    return {'schema': payload['schema'], 'path': str(path), 'sha256': digest}


def _write_play_trace(trace_dir, seed, snapshot, record, decisions, error):
    """One file per seed for step_trace.py: the game record and the decision record of every scrimmage and kick play,
    in order. A failed game keeps the decisions made before the failure and the error."""
    schedule = snapshot.get('schedule') or {}
    trace = {'schema': 'lp-nfl-slc-play-trace-1', 'seed': seed, 'game_id': schedule.get('game_id'),
             'home': schedule.get('home_team'), 'away': schedule.get('away_team'),
             'sides': {'A': schedule.get('home_team'), 'B': schedule.get('away_team')},  # the engine's offense labels
             'error': error, 'decisions': decisions or [], 'record': record}
    path = Path(trace_dir) / f'seed-{seed}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(trace, default=str) + '\n', encoding='utf-8')


def _simulate_seed(seed, ref, snapshot, profile_manifest=None, archive_validation=None, export_boxscores=False,
                   paired_randomness=False, rng_plan=None, export_plays=False, failure_dir=None,
                   failure_identities=None, trace_outcome_probabilities=False, trace_dir=None):
    record = None
    error = None
    caught_exception = None
    trace = None
    validation_error = False
    decisions = None
    try:
        if slc_engine.is_slc(ref):
            ref.contextual_sampler.trace_outcome_probabilities = bool(trace_outcome_probabilities)
            record, decisions = slc_engine.play(seed, ref, snapshot, paired_randomness=paired_randomness,
                                                rng_plan=rng_plan)
        else:
            record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
                                  paired_randomness=paired_randomness)
        gs.validate_game(record)
    except Exception as exc:  # every requested seed gets an outcome row, including generator/validator failures
        error = f'{type(exc).__name__}: {exc}'
        caught_exception = exc
        trace = traceback.format_exc()
        validation_error = record is not None
    if trace_dir is not None:  # debug: every play's decision record, kept even when the game fails partway
        if decisions is None and slc_engine.is_slc(ref):
            decisions = list(ref.contextual_sampler.decisions)
        _write_play_trace(trace_dir, seed, snapshot, record, decisions, error)
    outcome = _record_outcome(seed, record, error, validation_error)
    if trace is not None:
        outcome['traceback'] = trace
    if record and record.get('paired_random_streams'):
        outcome['paired_random_streams'] = record['paired_random_streams']
    if caught_exception is not None:
        hashes = _artifact_hashes(profile_manifest or {})
        hashes['snapshot.snapshot_sha256'] = snapshot.get('snapshot_sha256', 'unavailable')
        outcome['assertion_failure'] = football_assertions.failure_envelope(
            caught_exception, seed=seed,
            game_id=(snapshot.get('schedule') or {}).get('game_id', 'unknown'),
            record=record, decisions=decisions, source_artifact_hashes=hashes)
        if record is not None and failure_dir is not None:
            outcome['failed_record'] = _preserve_failed_record(
                failure_dir, seed, record, outcome, snapshot, rng_plan, failure_identities)
        elif record is None:
            outcome['failed_record_unavailable'] = 'simulation failed before a complete record was returned'
    if decisions is not None:
        outcome['playcall'] = slc_engine.summary(decisions, record)
        if trace_outcome_probabilities:
            outcome['outcome_probability_traces'] = [
                decision['outcome_probability_trace'] for decision in decisions
                if 'outcome_probability_trace' in decision]
    if record and record.get('blocked_attempt'):
        hashes = _artifact_hashes(profile_manifest or {})
        hashes['snapshot.snapshot_sha256'] = snapshot.get('snapshot_sha256', 'unavailable')
        outcome['unresolved_transition'] = football_assertions.unresolved_transition_envelope(
            record, seed=seed, game_id=(snapshot.get('schedule') or {}).get('game_id', 'unknown'),
            source_artifact_hashes=hashes)
    if (record is not None and not outcome.get('valid_full_game') and failure_dir is not None
            and 'failed_record' not in outcome):
        outcome['failed_record'] = _preserve_failed_record(
            failure_dir, seed, record, outcome, snapshot, rng_plan, failure_identities)
    require_slc_boxscore_check = (profile_manifest is not None
                                  and profile_manifest.get('profile') != 's0'
                                  and outcome['valid_full_game'])
    if export_boxscores or require_slc_boxscore_check:
        try:
            boxscore = slc_outputs.build_boxscore(seed, outcome, record, snapshot, profile_manifest, archive_validation)
            if profile_manifest['profile'] != 's0' and boxscore['reconciliation']['status'] != 'passed':
                game_id = (snapshot.get('schedule') or {}).get('game_id', 'unknown')
                raise ValueError(f"STAT_ACCOUNTING: game_id={game_id} seed={seed}: {boxscore['reconciliation']}")
            if export_boxscores:
                if export_plays:
                    boxscore['realism'] = slc_outputs.realism_export(outcome, record)
                outcome['boxscore'] = boxscore
        except Exception as exc:
            game_id = (snapshot.get('schedule') or {}).get('game_id', 'unknown')
            hashes = _artifact_hashes(profile_manifest or {})
            hashes['snapshot.snapshot_sha256'] = snapshot.get('snapshot_sha256', 'unavailable')
            failure_class = football_assertions.classify_failure(exc, default='STAT_ACCOUNTING')
            boxscore_error = (f'{failure_class}: game_id={game_id} seed={seed} play_index=game '
                              f'state_before=game_start decision=boxscore_reconciliation '
                              f'outcome={type(exc).__name__}: {exc} state_after=game_end '
                              f'source_artifact_hashes={hashes}')
            if outcome['status'] not in ERROR_STATUSES:
                outcome = _record_outcome(seed, record, boxscore_error, validation_error=True)
                outcome['traceback'] = traceback.format_exc()
                if decisions is not None:
                    outcome['playcall'] = slc_engine.summary(decisions, record)
            # Preserve an auditable error line even when strict roster identity or reconciliation fails.
            outcome['boxscore_error'] = boxscore_error
            accounting_failure = football_assertions.failure_envelope(
                exc, seed=seed, game_id=game_id, record=record,
                decisions=decisions, source_artifact_hashes=hashes, failure_class=failure_class)
            if not isinstance(getattr(exc, 'context', None), dict):
                accounting_failure.update({
                    'play_index': None,
                    'state_before': 'game_start',
                    'decision': 'boxscore_reconciliation',
                    'outcome': {'error_type': type(exc).__name__, 'message': str(exc)},
                    'state_after': 'game_end',
                })
            outcome['assertion_failure'] = accounting_failure
            if record is not None and failure_dir is not None and 'failed_record' not in outcome:
                outcome['failed_record'] = _preserve_failed_record(
                    failure_dir, seed, record, outcome, snapshot, rng_plan, failure_identities)
            if export_boxscores:
                # Preserve an auditable error line even when strict roster identity or reconciliation fails.
                minimal = slc_outputs.build_boxscore(seed, outcome, None, snapshot, profile_manifest, archive_validation)
                minimal['boxscore_error'] = boxscore_error
                if export_plays:
                    minimal['realism'] = slc_outputs.realism_export(outcome, record)
                outcome['boxscore'] = minimal
    if (record is not None and outcome['status'] in ERROR_STATUSES and failure_dir is not None
            and 'failed_record' not in outcome):
        outcome['failed_record'] = _preserve_failed_record(
            failure_dir, seed, record, outcome, snapshot, rng_plan, failure_identities)
    contribution = None
    if outcome['valid_full_game'] and record:
        contribution = {
            str(player['player_id']): {f'{category}.{field}': player.get(category, {}).get(field, 0)
                                       for category, fields in PLAYER_CATEGORIES.items() for field in fields}
            for player in record.get('stats', {}).get('player', [])}
    return outcome, contribution


def _open_seed_ledger(path, header, resume, *, seed_end=None, allowed_seeds=None):
    """Return (finished seeds by number, handle for appending). Line one pins the inputs a resume must match."""
    if not resume and path.exists():
        raise FileExistsError(f'{path} exists; pass --resume to continue it or remove it to start over')
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open('w')
        handle.write(json.dumps({'header': header}, sort_keys=True) + '\n')
        handle.flush()
        return FinishedSeeds(), handle
    lines = path.read_text().splitlines()
    if not lines or json.loads(lines[0]).get('header') != header:
        raise ValueError(f'{path} was written from different inputs; use a new --out or remove the ledger')
    finished = FinishedSeeds()
    for index, line in enumerate(lines[1:], start=2):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            if index != len(lines):
                raise
            print(f'{path}: dropping a partial last line left by an interrupted run', file=sys.stderr)
            lines = lines[:-1]
            break
        if not isinstance(row, dict):
            raise ValueError(f'{path}: invalid seed ledger row on line {index}: expected an object')
        seed = row.get('seed')
        minimum_seed = header.get('seed_start', 0)
        if type(seed) is not int or seed < minimum_seed:
            raise ValueError(f'{path}: invalid seed on ledger line {index}: expected an integer >= '
                             f'{minimum_seed}, got {seed!r}')
        if seed_end is not None and seed >= seed_end:
            raise ValueError(f'{path}: seed {seed} on ledger line {index} is outside requested range '
                             f'[{minimum_seed}, {seed_end})')
        if allowed_seeds is not None and seed not in allowed_seeds:
            raise ValueError(f'{path}: seed {seed} on ledger line {index} is not in the explicit seed selection')
        outcome = row.get('outcome')
        outcome_seed = outcome.get('seed') if isinstance(outcome, dict) else None
        if type(outcome_seed) is not int or outcome_seed != seed:
            raise ValueError(f'{path}: seed mismatch on ledger line {index}: row seed={seed!r}, '
                             f'outcome seed={outcome_seed!r}')
        if seed in finished:
            finished.duplicate_rows += 1
        finished[seed] = row
    path.write_text(''.join(line + '\n' for line in lines))
    return finished, path.open('a')


def _seed_outcome(seed, finished, ledger, ref, snapshot, *, profile_manifest=None, archive_validation=None,
                  export_boxscores=False, paired_randomness=False, rng_plan=None, export_plays=False,
                  failure_dir=None, failure_identities=None, trace_outcome_probabilities=False, trace_dir=None):
    """A finished seed is reused from the ledger unless it errored; anything else is simulated and appended."""
    cached = finished.get(seed)
    has_boxscore = bool(cached and cached.get('outcome', {}).get('boxscore'))
    has_plays = has_boxscore and 'realism' in cached['outcome']['boxscore']
    if cached is not None and cached['outcome']['status'] not in ERROR_STATUSES:
        if export_boxscores and not has_boxscore:
            raise ValueError(f'resume refused: completed seed {seed} has no saved box score; refusing to rerun it')
        if export_plays and not has_plays:
            raise ValueError(f'resume refused: completed seed {seed} has no saved play rows; refusing to rerun it')
        return cached['outcome'], cached['players']
    outcome, contribution = _simulate_seed(seed, ref, snapshot, profile_manifest, archive_validation,
                                           export_boxscores, paired_randomness, rng_plan=rng_plan,
                                           export_plays=export_plays, failure_dir=failure_dir,
                                           failure_identities=failure_identities,
                                           trace_outcome_probabilities=trace_outcome_probabilities,
                                           trace_dir=trace_dir)
    row = {'seed': seed, 'outcome': outcome, 'players': contribution}
    ledger.write(json.dumps(row, sort_keys=True) + '\n')
    ledger.flush()
    if seed in finished and hasattr(finished, 'duplicate_rows'):
        finished.duplicate_rows += 1
    finished[seed] = row
    return outcome, contribution


def _write_boxscore_header(handle, profile_manifest, snapshot):
    handle.write(json.dumps({'schema': 'lp-nfl-slc-boxscore-jsonl-1', 'type': 'manifest',
                             'game_id': snapshot['schedule']['game_id'],
                             'model_id': profile_manifest['model_id'],
                             'configuration_hash': profile_manifest['configuration_hash'],
                             'source_cutoff': snapshot['as_of'],
                             'evaluation_class': profile_manifest['evaluation_class']},
                            sort_keys=True) + '\n')


def _prepare_boxscore_sidecar(path, finished, profile_manifest, snapshot):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w') as handle:
        _write_boxscore_header(handle, profile_manifest, snapshot)
        for seed, row in sorted(finished.items()):
            box = row.get('outcome', {}).get('boxscore')
            if box:
                handle.write(json.dumps({'type': 'game', **box}, sort_keys=True, separators=(',', ':')) + '\n')
    return path.open('a'), {seed for seed, row in finished.items() if row.get('outcome', {}).get('boxscore')}


def _execution_verification(outcomes, profile_manifest):
    fields = {
        'score_clock_playcalling': 'score_clock_playcalling',
        'team_offense_defense_outcomes': 'team_offense_defense_outcomes',
        'team_offense_defense_transitions': 'team_offense_defense_transitions',
        'formation_personnel_outcomes': 'formation_personnel_outcomes',
        'defensive_coverage_outcomes': 'defensive_coverage_outcomes',
        'fixed_player_target_carry_shares': 'fixed_player_target_carry_shares',
        'dirichlet_player_target_carry_shares': 'dirichlet_player_target_carry_shares',
        'qb_decisions': 'qb_decisions', 'qb_run_role_style': 'qb_run_role_style',
        'player_conditioned_outcomes': 'player_conditioned_outcomes',
        'target_role_priors': 'target_role_priors', 'decision_labels': 'decision_labels',
        'decision_row_filter': 'decision_row_filter', 'playbook_priors': 'playbook_priors',
        'point_splits': 'point_splits_evaluated', 'team_streak_splits': 'team_streak_splits_evaluated',
        'league_streak_splits': 'league_streak_splits_evaluated',
        'exact_yardline_outcomes': 'exact_yardline_outcomes', 'current_streak_context': 'current_streak_context',
    }
    counts = {layer: 0 for layer in fields}
    enabled_layers = profile_manifest.get('enabled_layers') or {}
    missing_counters = sorted(layer for layer, enabled in enabled_layers.items()
                              if enabled and layer not in fields)
    if missing_counters:
        raise RuntimeError(f'SLC layers have no runtime counter: {missing_counters}')
    fallback_events = defaultdict(int)
    conditioning_method_counts = defaultdict(int)
    conditioning_metrics = defaultdict(float)
    conditioning_relaxations = defaultdict(int)
    conditioning_sources = set()
    conditioning_games = 0
    games_with_trace = 0
    for outcome in outcomes:
        playcall = outcome.get('playcall') or {}
        execution = playcall.get('layer_execution') or {}
        if playcall:
            games_with_trace += 1
        row_conditioning = playcall.get('row_conditioning') or {}
        if row_conditioning.get('method_counts'):
            conditioning_games += 1
        for method, count in (row_conditioning.get('method_counts') or {}).items():
            conditioning_method_counts[method] += int(count)
        for name in ('decisions', 'candidate_count_before_total', 'candidate_count_after_total',
                     'effective_sample_size_total', 'order_dependent_decisions', 'filter_order_jaccard_total',
                     'below_minimum_decisions', 'soft_condition_count', 'soft_unsupported_condition_count'):
            conditioning_metrics[name] += float(row_conditioning.get(name, 0) or 0)
        for name, count in (row_conditioning.get('relaxed_conditions') or {}).items():
            conditioning_relaxations[name] += int(count)
        conditioning_sources.update(row_conditioning.get('unique_source_row_ids') or [])
        for layer, field in fields.items():
            counts[layer] += int(execution.get(field, 0) or 0)
        for name, count in (playcall.get('fallback_events') or {}).items():
            fallback_events[name] += int(count)
        for lineup in (playcall.get('lineup') or {}).values():
            for name, count in (lineup.get('field_status') or {}).items():
                fallback_events[f'participation_field:{name}'] += int(count)
    disabled_applications = {layer: counts.get(layer, 0) for layer, enabled in enabled_layers.items()
                             if not enabled and counts.get(layer, 0)}
    if disabled_applications:
        raise RuntimeError(f'disabled SLC layers reported runtime applications: {disabled_applications}')
    missing_layer_inputs = []
    for layer, record in (profile_manifest.get('layers') or {}).items():
        if not record.get('enabled'):
            continue
        if not record.get('model_artifact_sha256'):
            missing_layer_inputs.append({'layer': layer, 'input': 'model_artifact_sha256'})
        for source, digest in (record.get('implementation_sha256') or {}).items():
            if not digest:
                missing_layer_inputs.append({'layer': layer, 'input': f'implementation:{source}'})
        if not (record.get('input_provenance') or {}).get('reference_sha256'):
            missing_layer_inputs.append({'layer': layer, 'input': 'reference_sha256'})
    layers = {}
    for layer, enabled in enabled_layers.items():
        hits = counts.get(layer, 0)
        layers[layer] = {'enabled': bool(enabled), 'runtime_applications': hits,
                         'status': ('not_enabled' if not enabled else 'executed' if hits else 'enabled_no_observed_application')}
    result = {
        'simulation_seeds_with_playcall_trace': games_with_trace,
        'layers': layers,
        'fallback_events': dict(sorted(fallback_events.items())),
        'missing_layer_inputs': missing_layer_inputs,
        'note': ('A layer is only reported executed when its instrumented decision path ran. State-conditional layers can have '
                 'zero applications in a small sample; that remains visible and does not count as a silent fallback.'),
    }
    method = profile_manifest.get('experimental_row_conditioning', {}).get('method', 'legacy')
    decisions = conditioning_metrics['decisions']
    result['row_conditioning'] = {
        'configured_method': method,
        'observed_method_counts': dict(sorted(conditioning_method_counts.items())),
        'games_with_instrumented_decisions': conditioning_games,
        'candidate_count_before_mean': (conditioning_metrics['candidate_count_before_total'] / decisions
                                        if decisions else None),
        'candidate_count_after_mean': (conditioning_metrics['candidate_count_after_total'] / decisions
                                       if decisions else None),
        'effective_sample_size_mean': (conditioning_metrics['effective_sample_size_total'] / decisions
                                       if decisions else None),
        'filter_order_dependence': {
            'decisions_with_order_effect': int(conditioning_metrics['order_dependent_decisions']),
            'mean_jaccard_similarity': (conditioning_metrics['filter_order_jaccard_total'] / decisions
                                        if decisions else None),
        },
        'below_minimum_support_decisions': int(conditioning_metrics['below_minimum_decisions']),
        'soft_condition_evaluations': int(conditioning_metrics['soft_condition_count']),
        'soft_unsupported_conditions': int(conditioning_metrics['soft_unsupported_condition_count']),
        'relaxed_conditions': dict(sorted(conditioning_relaxations.items())),
        'unique_historical_source_rows': len(conditioning_sources),
    }
    if method != 'legacy' and not any(conditioning_method_counts.get(key, 0)
                                      for key in (method,)):
        result['row_conditioning']['runtime_exercised'] = False
    else:
        result['row_conditioning']['runtime_exercised'] = bool(conditioning_method_counts.get(method, 0))
    if profile_manifest.get('blocker_resolution'):
        level_counts = defaultdict(int)
        metric_counts = defaultdict(int)
        usage = defaultdict(lambda: {'count': 0, 'support_weighted_sum': 0.0,
                                     'support_min': None, 'support_max': None})
        for outcome in outcomes:
            blocker = (outcome.get('playcall') or {}).get('blocker_resolution') or {}
            for name in ('outcome_fallback_level', 'scramble_outcome_fallback_level',
                         'scramble_decision_fallback_level',
                         'scramble_support_level', 'fg_fallback_level',
                         'fg_rejection_reason', 'blocked_kick_geometry_categories'):
                for level, count in (blocker.get(name) or {}).items():
                    level_counts[f'{name}:{level}'] += int(count)
            for name in ('scramble_rejected_bounds', 'scramble_eligible_candidates', 'fg_rejected_distance',
                         'fg_long_range_exception', 'blocked_kick_geometry_rejected',
                         'blocked_kick_source_audit_transitions', 'safety_free_kicks'):
                metric_counts[name] += int(blocker.get(name, 0) or 0)
            for item in blocker.get('fallback_usage') or []:
                key = (item.get('kind'), item.get('level'), item.get('team'), item.get('down'),
                       item.get('distance_bucket'), item.get('field_zone_bucket'))
                target = usage[key]
                count = int(item.get('count', 0))
                target['count'] += count
                support = item.get('support_n') or {}
                if support:
                    target['support_weighted_sum'] += float(support['mean']) * count
                    target['support_min'] = (support['min'] if target['support_min'] is None else
                                             min(target['support_min'], support['min']))
                    target['support_max'] = (support['max'] if target['support_max'] is None else
                                             max(target['support_max'], support['max']))
        usage_rows = []
        for key, value in sorted(usage.items(), key=lambda item: tuple('' if x is None else str(x) for x in item[0])):
            kind, level, team, down, distance, field = key
            count = value['count']
            usage_rows.append({'kind': kind, 'level': level, 'team': team, 'down': down,
                               'distance_bucket': distance, 'field_zone_bucket': field, 'count': count,
                               'support_n': ({'min': value['support_min'],
                                              'mean': round(value['support_weighted_sum'] / count, 2),
                                              'max': value['support_max']}
                                             if value['support_min'] is not None and count else None)})
        result['blocker_resolution'] = {'enabled_fixes': profile_manifest['blocker_resolution'].get('enabled_fixes', []),
                                        'runtime_metrics': dict(sorted(metric_counts.items())),
                                        'counts_by_level': dict(sorted(level_counts.items())),
                                        'fallback_usage_by_team_situation': usage_rows}
    return result


def run_batch(args):
    batch_started = time.monotonic()
    seed_ids = getattr(args, 'seed_ids', None)
    if seed_ids is None:
        seed_values = tuple(range(args.seed_start, args.seed_start + args.games))
        seed_selection_manifest = None
    else:
        selection = seed_selection.selection_from_seeds(seed_ids)
        seed_values = selection.seeds
        seed_selection_manifest = selection.manifest()
        args.seed_start = selection.seed_start
        args.games = len(seed_values)
    if len(seed_values) != args.games:
        raise ValueError(f'seed selection has {len(seed_values)} values but --games is {args.games}')
    seed_end_exclusive = seed_values[-1] + 1
    source_provenance = game_cli.producer_source()
    snapshot_started = batch_started
    if args.snapshot_file:
        if args.allow_unverified_current_schedule_exploratory:
            raise ValueError('--allow-unverified-current-schedule-exploratory cannot be used with --snapshot-file')
        snapshot = pregame_snapshot.load_frozen_snapshot(args.snapshot_file)
        if args.game_id and args.game_id != snapshot['schedule']['game_id']:
            raise ValueError('--game-id does not match the frozen snapshot')
        if args.as_of and pregame_snapshot.parse_as_of(args.as_of) != pregame_snapshot.parse_as_of(snapshot['as_of']):
            raise ValueError('--as-of does not match the frozen snapshot')
        if bool(args.kickoff_utc) != bool(args.kickoff_source_url):
            raise ValueError('--kickoff-utc and --kickoff-source-url must be supplied together')
        if args.kickoff_utc and pregame_snapshot.parse_as_of(args.kickoff_utc) != pregame_snapshot.parse_as_of(
                snapshot['schedule'].get('scheduled_kickoff_utc')):
            raise ValueError('--kickoff-utc does not match the frozen snapshot')
        args.game_id = snapshot['schedule']['game_id']
        args.as_of = snapshot['as_of']
    else:
        if not args.game_id or not args.as_of:
            raise ValueError('provide --snapshot-file or both --game-id and --as-of')
        snapshot = pregame_snapshot.build(
            args.db, args.game_id, args.as_of, args.kickoff_utc, args.kickoff_source_url,
            allow_unverified_current_schedule_exploratory=args.allow_unverified_current_schedule_exploratory)
    archive_validation = None
    archive_block = snapshot.get('archive_reconstruction')
    retrospective_marker = (snapshot.get('evaluation', {}).get('class') == historical_archive.MODE
                             or snapshot.get('schedule', {}).get('availability_classification') == historical_archive.MODE)
    if args.historical_archive_reconstruction:
        if not args.snapshot_file:
            raise ValueError('historical archive reconstruction requires a frozen --snapshot-file')
        if not (args.readiness_matrix and args.archive_manifest and args.archive_root):
            raise ValueError('historical archive reconstruction requires --readiness-matrix, --archive-manifest, and --archive-root')
        if args.roster_snapshot or args.availability_snapshot or args.availability_store:
            raise ValueError('archival reconstruction snapshots are already frozen; later roster/availability overrides are refused')
        streak_file = args.historical_streak_file
        if not streak_file:
            relative_streak = (archive_block or {}).get('streak_context', {}).get('file')
            if relative_streak:
                streak_file = str((Path(args.snapshot_file).resolve().parent / relative_streak).resolve())
        archive_validation = historical_archive.validate_snapshot(
            snapshot, readiness_matrix=args.readiness_matrix, archive_manifest=args.archive_manifest,
            archive_root=args.archive_root, streak_file=streak_file, expected_game_id=args.game_id)
        if args.slc_profile == 'v1_full_stack' and not args.playcall_streak_file:
            args.playcall_streak_file = Path(streak_file)
    elif archive_block:
        raise ValueError('archival reconstruction snapshot requires explicit --historical-archive-reconstruction mode')
    elif retrospective_marker:
        raise ValueError('retrospective snapshot classification requires explicit --historical-archive-reconstruction mode')
    if 'current_streak_context' in args.slc_disable_layer:
        args.playcall_streak_file = None
    resolved_profile = slc_config.apply_profile_to_args(args)
    if args.experimental_row_conditioning != 'legacy':
        if not args.slc_v2:
            raise ValueError('experimental row conditioning requires --slc-v2')
        resolved_profile['model_id'] += f'_row_conditioning_{args.experimental_row_conditioning}'
        import slc_row_conditioning
        resolved_profile['experimental_row_conditioning'] = {
            'method': args.experimental_row_conditioning,
            'minimum_candidates': slc_row_conditioning.MIN_CANDIDATES,
            'minimum_effective_sample_size': slc_row_conditioning.MIN_EFFECTIVE_SAMPLE_SIZE,
            'relax_priority': list(slc_row_conditioning.RELAX_PRIORITY),
            'soft_max_condition_weight': 4.0,
            'soft_shrinkage_prior_n': 25.0,
        }
    if (getattr(args, 'experimental_workload_estimator', None) or getattr(args, 'workload_adaptive_config', None)) and not args.playcall_dirichlet_shares:
        raise ValueError('experimental workload estimator requires the Dirichlet workload layer')
    source_preflight.validate_model_sources(args, snapshot)
    if args.slc_profile == 'v1_full_stack' and not args.historical_archive_reconstruction:
        # Prospective snapshots continue through the existing capture checks; archival inputs use the separate mode above.
        evaluation = snapshot.get('evaluation', {})
        if evaluation.get('class') == historical_archive.MODE:
            raise ValueError('retrospective archive snapshot cannot be run under prospective input mode')
    source_snapshot_sha256 = snapshot['snapshot_sha256']
    if bool(args.roster_snapshot) != bool(args.roster_provenance):
        raise ValueError('--roster-snapshot and --roster-provenance must be supplied together')
    if args.roster_snapshot:
        pregame_snapshot.apply_full_depth_roster_snapshot(snapshot, args.roster_snapshot, args.roster_provenance)
    # The news check runs here, after the pinned roster is applied, so it reads the roster the engine reads.
    news_evidence = source_preflight.validate_news_evidence(args, snapshot)
    if args.availability_snapshot or args.availability_store:
        availability_path = args.availability_snapshot or availability_adapter.select(
            args.availability_store, snapshot['schedule']['season'], snapshot['schedule']['week'], snapshot['as_of'])
        availability_adapter.apply(snapshot, availability_path)
    game_info = None
    if args.game_info_snapshot:
        game_info = game_info_snapshot.attach(args.game_info_snapshot, snapshot['schedule']['game_id'])
    snapshot_seconds = time.monotonic() - snapshot_started
    contextual = None
    if args.team_tendency and args.context_mode != 'cutoff_unconditioned':
        raise SystemExit('--team-tendency needs --context-mode cutoff_unconditioned (a cutoff-matched pool, no points kernel)')
    cutoff_pool_mode = args.context_mode != 'unconditioned'
    try_policy = try_policy_module.TryPolicy.from_fixture() if args.try_policy == 'k1' else None
    safety_kick_table = not args.no_safety_table
    # The pregame state before the reference attaches: rosters, availability and schedule, with no code hashes.
    pregame_state_sha256 = rng_protocol.pregame_state_sha256(snapshot)
    reference_started = time.monotonic()
    if args.playcall_artifact:
        if args.team_tendency or args.context_mode != 'unconditioned' or args.try_policy != 'unconditional' or args.no_safety_table:
            raise SystemExit('--playcall-artifact is the SLC v1 policy: it takes no team-tendency, contextual, try-policy or '
                             'safety option')
        ref, excluded_kickoffs = slc_engine.load_reference(args.db, snapshot, args.playcall_artifact,
                                                           team_outcomes=args.playcall_team_outcomes,
                                                           transition_strength=args.playcall_transition_strength,
                                                           formation=args.playcall_formation,
                                                           player_shares=args.playcall_player_shares or args.playcall_dirichlet_shares,
                                                           exact_yardline=args.playcall_exact_yardline,
                                                           coverage=args.playcall_coverage,
                                                           point_splits=(str(args.playcall_point_splits_cache) if args.playcall_point_splits_cache else args.playcall_point_splits),
                                                           streak=(str(args.playcall_streak_cache) if args.playcall_streak_cache else args.playcall_streak_splits),
                                                           streak_file=args.playcall_streak_file,
                                                           target_roles=args.playcall_target_roles,
                                                           decision=args.playcall_decision,
                                                           decision_filter=not args.playcall_decision_unfiltered,
                                                           dirichlet_shares=args.playcall_dirichlet_shares,
                                                           pbv1_table=args.playcall_pbv1_package,
                                                           participation_field=((args.participation_field,
                                                                                 args.participation_field_sha256)
                                                                                if args.participation_field else None),
                                                           participation_snap_counts=(
                                                               (args.participation_snap_counts,
                                                                args.participation_snap_counts_sha256)
                                                               if args.participation_snap_counts else None),
                                                           participation_entry_current=args.participation_entry_current_season,
                                                           fg_kicker=((args.playcall_fg_kicker, args.playcall_fg_kicker_sha256)
                                                                      if args.playcall_fg_kicker else None),
                                                           season_scores=((args.season_score_file,
                                                                           args.season_score_file_sha256)
                                                                          if args.season_score_file else None),
                                                           qb_decisions=args.playcall_qb_decisions,
                                                           player_outcomes=args.playcall_player_outcomes,
                                                           player_outcomes_receiver_only=args.playcall_player_outcomes_receiver_only,
                                                           playbook=args.playcall_playbook,
                                                           source_commit=source_provenance['base_commit'],
                                                           streak_league=(str(args.playcall_streak_cache) if (args.playcall_streak_cache and args.playcall_streak_league)
                                                                          else args.playcall_streak_league),
                                                           blocker_fixes=args.slc_blocker_fix,
                                                           fg_ordinary_cutoff=args.slc_fg_ordinary_cutoff,
                                                           qb_run_role_style=resolved_profile['enabled_layers'].get(
                                                               'qb_run_role_style', False),
                                                           score_clock_playcalling=resolved_profile['enabled_layers'].get(
                                                               'score_clock_playcalling', True),
                                                           personnel_first=not args.no_personnel_first,
                                                           season_adapt=args.playcall_season_adapt,
                                                           pass_label_mode=args.playcall_pass_label_mode,
                                                           season_adapt_n0=args.season_adapt_n0,
                                                           workload_adaptive=getattr(args, 'workload_adaptive_config', None),
                                                           experimental_workload_estimator=getattr(args, 'experimental_workload_estimator', None),
                                                           row_conditioning_method=args.experimental_row_conditioning)
    elif args.context_mode == 'unconditioned':
        ref, excluded_kickoffs = er.load(args.db, try_policy=try_policy,
                                         safety_kick_table=safety_kick_table)
    else:
        contextual = pregame_context.build(args.db, snapshot['schedule'], snapshot['as_of'], snapshot)
        eligible_before = (int(snapshot['schedule']['season']), int(snapshot['schedule']['week']))
        if args.context_mode == 'cutoff_unconditioned':
            ref, excluded_kickoffs = er.load(args.db, try_policy=try_policy,
                                             eligible_before=eligible_before,
                                             safety_kick_table=safety_kick_table,
                                             team_tendency=args.team_tendency,
                                             team_tendency_teams={'A': snapshot['schedule']['home_team'],
                                                                  'B': snapshot['schedule']['away_team']})
        else:
            ref, excluded_kickoffs = er.load(
                args.db, try_policy=try_policy, eligible_before=eligible_before,
                contextual_context=contextual, contextual_mode=args.context_mode,
                contextual_bandwidth=args.context_bandwidth,
                contextual_min_effective_games=args.context_min_source_games,
                safety_kick_table=safety_kick_table)
    require_overtime_reference(ref)
    reference_seconds = time.monotonic() - reference_started
    snapshot['model_reference']['observed_reference'] = ref.model_inputs
    snapshot['model_reference']['pool_scope'] = ref.pool_scope
    pregame_snapshot.reseal(snapshot)
    playcall_description = slc_engine.describe(ref)
    rng_plan = rng_protocol.plan(args.rng_protocol, pregame_state_sha256, ref, playcall_description)
    pairing_identity = None
    paired_layer_baseline = None
    if args.rng_protocol == rng_protocol.V2 and playcall_description:
        settings = {key: getattr(args, key, None) for key in (
            'context_mode', 'context_bandwidth', 'context_min_source_games', 'team_tendency', 'try_policy',
            'no_safety_table', 'slc_blocker_fix', 'slc_fg_ordinary_cutoff', 'slc_v2',
            'playcall_season_adapt', 'season_adapt_n0', 'participation_field', 'participation_field_sha256',
            'participation_snap_counts', 'participation_snap_counts_sha256', 'participation_entry_current_season', 'playcall_pbv1_package',
            'playcall_fg_kicker', 'playcall_fg_kicker_sha256', 'historical_archive_reconstruction')}
        settings = {key: str(value) if isinstance(value, Path) else value for key, value in settings.items()}
        settings.update(source_snapshot_sha256=source_snapshot_sha256,
                        source_commit=source_provenance['base_commit'],
                        producer_file_sha256=source_provenance['producer_file_sha256'],
                        additional_producer_sha256={name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                                                    for name in ('rng_protocol.py', 'slc_config.py', 'slc_playcall.py',
                                                                 'slc_outputs.py', 'game_legality.py')})
        pairing_identity = rng_protocol.layer_pairing_identity(pregame_state_sha256, ref, playcall_description, settings)
    if getattr(args, 'paired_layer_baseline_ledger', None):
        if not pairing_identity or len(args.slc_disable_layer) != 1:
            raise ValueError('paired layer ablation requires v2 and exactly one --slc-disable-layer')
        with Path(args.paired_layer_baseline_ledger).open(encoding='utf-8') as handle:
            baseline_header = json.loads(handle.readline()).get('header')
        if not isinstance(baseline_header, dict):
            raise ValueError('paired layer baseline must contain a ledger header')
        rng_plan, paired_layer_baseline = rng_protocol.pair_layer_plan(
            rng_plan, pairing_identity, baseline_header, args.slc_disable_layer[0])
    paired_lineup_baseline = None
    if getattr(args, 'paired_lineup_baseline_ledger', None):
        if not pairing_identity or not getattr(args, 'participation_snap_counts', None):
            raise ValueError('paired lineup intervention requires v2 and a snap-count input')
        with Path(args.paired_lineup_baseline_ledger).open(encoding='utf-8') as handle:
            baseline_header = json.loads(handle.readline()).get('header')
        if not isinstance(baseline_header, dict):
            raise ValueError('paired lineup control must contain a ledger header')
        rng_plan, paired_lineup_baseline = rng_protocol.pair_lineup_plan(rng_plan, pairing_identity, baseline_header)
    paired_workload_baseline = None
    if getattr(args, 'paired_workload_baseline_ledger', None):
        estimator = getattr(args, 'experimental_workload_estimator', None)
        if not pairing_identity or estimator not in ('C', 'D1'):
            raise ValueError('paired workload intervention requires a v2 control and C or D1 workload estimator')
        with Path(args.paired_workload_baseline_ledger).open(encoding='utf-8') as handle:
            baseline_header = json.loads(handle.readline()).get('header')
        if not isinstance(baseline_header, dict):
            raise ValueError('paired workload control must contain a ledger header')
        rng_plan, paired_workload_baseline = rng_protocol.pair_workload_plan(rng_plan, pairing_identity, baseline_header)
    if 'restore_sack_mass' in args.slc_blocker_fix and not getattr(args, 'expected_stream_root_sha256', None):
        raise ValueError('sack ablation requires the baseline --expected-stream-root-sha256')
    if getattr(args, 'expected_stream_root_sha256', None):
        rng_plan.require_root(args.expected_stream_root_sha256)
    if slc_engine.is_slc(ref):
        slc_config.validate_engine_layers(resolved_profile, playcall_description)
    elif resolved_profile['profile'] != 's0' and any(resolved_profile['enabled_layers'].values()):
        raise RuntimeError('resolved SLC layers were requested but the reference loaded without the SLC engine')
    input_provenance = {
        'mode': 'retrospective_archive_reconstruction' if archive_validation else 'prospective_snapshot',
        'snapshot_sha256': snapshot['snapshot_sha256'],
        'recorded_cutoff_utc': snapshot['as_of'],
        'snapshot_evaluation': snapshot.get('evaluation'),
        'archive_validation': archive_validation,
    }
    profile_manifest = slc_config.build_manifest(resolved_profile, playcall_description, snapshot, input_provenance)
    if args.slc_v2:
        profile_manifest['output_contract'] = {
            'require_play_metrics': True,
            'required_metrics': [
                'first_downs_run_pass_penalty_other', 'third_and_fourth_down_attempts_conversions',
                'down_success', 'drives_with_and_without_first_down', 'three_and_outs',
                'turnover_and_scoring_drives', 'possession_and_drive_clock',
            ],
        }

    baseline_files = {name: hashlib.sha256((REPO / name).read_bytes()).hexdigest() for name in V1_FILES}
    baseline_started = time.monotonic()
    try:
        baseline = _baseline_v1(args.db, snapshot)
    except Exception as exc:  # remain explicit while retaining the statistical batch if the comparison is unavailable
        baseline = {'status': 'unavailable', 'reason': f'{type(exc).__name__}: {str(exc)}'}
    baseline_seconds = time.monotonic() - baseline_started

    outcomes = []
    player_totals = defaultdict(lambda: defaultdict(float))
    games_with_player_stats = 0
    errors = 0
    ledger_header = {
        'schema': SCHEMA, 'game_id': args.game_id, 'as_of': snapshot['as_of'],
        'source_snapshot_sha256': source_snapshot_sha256, 'observed_reference_sha256': ref.model_inputs['sha256'],
        'source_commit': source_provenance['base_commit'],
        'producer_file_sha256': source_provenance['producer_file_sha256'],
        'player_share_model_manifest': (playcall_description or {}).get('player_share_distribution'),
        'qb_decision_model_manifest': (playcall_description or {}).get('qb_decision_model'),
        'player_outcome_model_manifest': (playcall_description or {}).get('player_outcome_model'),
        'context_mode': args.context_mode, 'try_policy': args.try_policy, 'safety_kick_table': safety_kick_table,
        'seed_start': args.seed_start, 'playcall_artifact_sha256': (playcall_description or {}).get('artifact_sha256'),
        'slc_profile': profile_manifest,
        'historical_archive_reconstruction': archive_validation,
        'boxscore_export': bool(args.export_boxscores),
        'paired_randomness': bool(args.paired_randomness),
        'rng_protocol': rng_plan.manifest(),
        'pairing_identity': pairing_identity,
        'paired_layer_baseline': paired_layer_baseline,
        'paired_workload_baseline': paired_workload_baseline,
        'paired_lineup_baseline': paired_lineup_baseline,
        'research_workload': getattr(args, 'workload_adaptive_config', None),
        'experimental_workload_estimator': getattr(args, 'experimental_workload_estimator', None),
        'playcall_team_outcomes': bool(args.playcall_team_outcomes),
        'playcall_transition_strength': bool(args.playcall_transition_strength),
        'playcall_formation': bool(args.playcall_formation),
        'playcall_coverage': bool(args.playcall_coverage),
        'playcall_player_shares': bool(args.playcall_player_shares or args.playcall_dirichlet_shares),
        'playcall_decision': bool(args.playcall_decision), 'playcall_dirichlet_shares': bool(args.playcall_dirichlet_shares),
        'playcall_qb_decisions': bool(args.playcall_qb_decisions),
        'playcall_qb_run_role_style': bool(args.playcall_qb_run_role_style),
        'playcall_player_outcomes': bool(args.playcall_player_outcomes),
        'playcall_player_outcomes_receiver_only': bool(args.playcall_player_outcomes_receiver_only),
        'playcall_playbook': bool(args.playcall_playbook),
        'playcall_exact_yardline': bool(args.playcall_exact_yardline),
        'playcall_enabled_layers': (playcall_description or {}).get('enabled_layers'),
        'playcall_source_cutoff': (playcall_description or {}).get('source_cutoff'),
        'playcall_optional_input_sha256': (playcall_description or {}).get('optional_input_sha256'),
        'playcall_point_splits': bool(args.playcall_point_splits or args.playcall_point_splits_cache),
        'playcall_streak_splits': bool(args.playcall_streak_splits or args.playcall_streak_cache),
        'playcall_streak_league': bool(args.playcall_streak_league),
        'playcall_target_roles': bool(args.playcall_target_roles),
        'playcall_decision_filter_enabled': (not args.playcall_decision_unfiltered if args.playcall_decision else None),
        'playcall_pass_label_mode': args.playcall_pass_label_mode,
    }
    if news_evidence is not None:
        ledger_header['news_evidence'] = {'evidence_sha256': news_evidence['evidence_sha256'],
                                          'workload_effect': news_evidence['workload_effect'],
                                          'captures_before_cutoff': len(news_evidence['captures_before_cutoff']),
                                          'items': len(news_evidence['items'])}
    if seed_selection_manifest is not None:
        ledger_header['seed_selection'] = seed_selection_manifest
    ledger_path = Path(args.out).with_suffix('.seeds.jsonl')
    if args.playcall_pbv1_package:  # research flag: its pinned inputs are part of the ledger, so a resume must match them
        import pbv1_package
        ledger_header['research_integration'] = {'pbv1_package': {
            'table': str(args.playcall_pbv1_package), 'table_sha256': pbv1_package.TABLE_SHA256,
            'model': pbv1_package.MODEL_VERSION, 'K': pbv1_package.K, 'target_column': 'package'}}
    if args.participation_field:  # research flag: the lineup table is pinned in the ledger like PBV1's
        ledger_header['research_integration'] = {'participation_field': {
            'table': str(args.participation_field), 'table_sha256': args.participation_field_sha256,
            'fit_seasons': ref.contextual_sampler.participation_field.seasons, 'personnel_label': 'lineup grouping',
            'entry_current': ref.contextual_sampler.participation_field.entry_current}}
    if args.participation_snap_counts:  # research flag: the current-season snap counts and what they set, in the ledger
        ledger_header['research_integration']['participation_snap_counts'] = {
            'file': str(args.participation_snap_counts), 'sha256': args.participation_snap_counts_sha256,
            'update': ref.contextual_sampler.participation_snap_update}
    if args.playcall_fg_kicker:  # research flag: the kicker table is pinned in the ledger too
        fg = ref.contextual_sampler.fg_kicker
        ledger_header.setdefault('research_integration', {})['fg_kicker'] = {
            'table': str(args.playcall_fg_kicker), 'table_sha256': args.playcall_fg_kicker_sha256,
            'fit_seasons': [min(fg['table'].fit_seasons), max(fg['table'].fit_seasons)], 'kickers': fg['kickers']}
    if args.slc_v2:  # the model is SLC v2: V1.5's season update plus the v2 layers above
        ledger_header.setdefault('research_integration', {})['slc_v2'] = {
            'season_adapt': args.playcall_season_adapt, 'season_adapt_n0': args.season_adapt_n0,
            'rng_protocol': args.rng_protocol, 'blocker_fixes': sorted(args.slc_blocker_fix)}
    finished, ledger = _open_seed_ledger(ledger_path, ledger_header, args.resume,
                                         seed_end=seed_end_exclusive,
                                         allowed_seeds=set(seed_values) if seed_selection_manifest else None)
    if args.resume:
        missing_exports = []
        for seed in seed_values:
            cached = finished.get(seed)
            if cached is None or cached.get('outcome', {}).get('status') in ERROR_STATUSES:
                continue
            saved_outcome = cached.get('outcome') or {}
            saved_boxscore = saved_outcome.get('boxscore') or {}
            if args.export_boxscores and not saved_outcome.get('boxscore'):
                missing_exports.append((seed, 'box score'))
            elif args.export_plays and 'realism' not in saved_boxscore:
                missing_exports.append((seed, 'play rows'))
        if missing_exports:
            examples = ', '.join(f'{seed} ({artifact})' for seed, artifact in missing_exports[:8])
            raise ValueError(
                f'resume refused: {len(missing_exports)} completed seeds lack requested exports: {examples}. '
                'Completed seeds will not be rerun. Use a new --out path for a new simulation, or disable '
                'the missing export flags to reuse the saved ledger.')
    boxscore_handle = None
    exported_seed_ids = set()
    boxscore_path = Path(args.out).with_suffix('.boxscores.jsonl')
    if args.export_boxscores:
        boxscore_handle, exported_seed_ids = _prepare_boxscore_sidecar(
            boxscore_path, finished, profile_manifest, snapshot)
    started = time.monotonic()
    for player_id in _player_template(snapshot):
        player_totals[player_id]
    try:
        for seed in seed_values:
            outcome, contribution = _seed_outcome(
                seed, finished, ledger, ref, snapshot, profile_manifest=profile_manifest,
                archive_validation=archive_validation, export_boxscores=args.export_boxscores,
                paired_randomness=args.paired_randomness, rng_plan=rng_plan, export_plays=args.export_plays,
                failure_dir=Path(args.out).with_suffix('.failures'),
                failure_identities={key: ledger_header.get(key) for key in (
                    'game_id', 'source_snapshot_sha256', 'observed_reference_sha256',
                    'source_commit', 'playcall_artifact_sha256')},
                trace_outcome_probabilities=args.trace_outcome_probabilities, trace_dir=args.trace_dir)
            outcomes.append(outcome)
            if boxscore_handle is not None and seed not in exported_seed_ids and outcome.get('boxscore'):
                boxscore_handle.write(json.dumps({'type': 'game', **outcome['boxscore']},
                                                 sort_keys=True, separators=(',', ':')) + '\n')
                boxscore_handle.flush()
                exported_seed_ids.add(seed)
            if outcome['status'] in ERROR_STATUSES:
                errors += 1
            if contribution is not None:
                games_with_player_stats += 1
                for player_id, values in contribution.items():
                    for key, value in values.items():
                        category, field = key.split('.')
                        player_totals[player_id][(category, field)] += value
            completed = len(outcomes)
            if args.progress_every and completed % args.progress_every == 0:
                elapsed = time.monotonic() - started
                rate = completed / elapsed if elapsed else 0
                remaining = (args.games - completed) / rate if rate else 0
                print(f'progress {completed}/{args.games}; errors {errors}; elapsed {elapsed:.0f}s; ETA {remaining:.0f}s',
                      file=sys.stderr, flush=True)
            if args.max_simulation_errors is not None and errors > args.max_simulation_errors:
                game_id = (snapshot.get('schedule') or {}).get('game_id', 'unknown')
                reason = outcome.get('error') or outcome.get('boxscore_error') or outcome['status']
                raise RuntimeError(f'game_id={game_id} seed={seed} {outcome["status"]}: {reason}; {errors} error seed(s) '
                                   f'after {completed} of {args.games}; stopped at the first failure beyond '
                                   f'--max-simulation-errors {args.max_simulation_errors}. Finished seeds are in '
                                   f'{ledger_path}; fix the cause and rerun with --resume')
    finally:
        if boxscore_handle is not None:
            boxscore_handle.close()
        ledger.close()

    simulation_seconds = time.monotonic() - started
    summary = aggregation.summarize_outcomes(outcomes, args.games,
                                             home_market_margin=args.home_market_margin,
                                             market_total=args.market_total)
    projected = summary['valid_full_game_distribution']
    comparison = {'sample_games': projected['sample_games'], 'baseline_status': baseline['status']}
    if projected['sample_games'] and baseline['status'] == 'available':
        comparison.update({
            'home_points_mean_minus_v1': round(projected['scores']['home']['mean'] - baseline['projected_home_points'], 4),
            'away_points_mean_minus_v1': round(projected['scores']['away']['mean'] - baseline['projected_away_points'], 4),
            'home_minus_away_mean_minus_v1': round(projected['home_minus_away']['mean'] - baseline['projected_home_minus_away'], 4),
            'total_mean_minus_v1': round(projected['total']['mean'] - baseline['projected_total'], 4),
        })
    replay_examples = _replay_examples(outcomes)
    if replay_examples:
        replay_examples['reproduction_command'] = _reproduction_command(args, replay_examples['closest_to_mean_margin']['seed'])
    boxscore_summary = (slc_outputs.aggregate_boxscores(
        [outcome['boxscore'] for outcome in outcomes if outcome.get('boxscore')], requested_games=args.games)
                        if args.export_boxscores else None)
    if boxscore_summary is not None:
        boxscore_summary['duplicate_ledger_rows'] = finished.duplicate_rows
    payload = {
        'contract': {'name': 'gridiron.lp-full-game-batch', 'version': '1.0.0'},
        'schema': SCHEMA,
        'forecast_frozen_at_utc': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
        'game_id': args.game_id,
        'teams': {'home': snapshot['schedule']['home_team'], 'away': snapshot['schedule']['away_team']},
        'simulation': {
            'model': 'seeded statistical full-game simulator', 'requested_games': args.games,
            'model_id': slc_engine.model_id(ref),
            'resolved_model_id': profile_manifest['model_id'],
            'slc_profile': profile_manifest['profile'],
            'configuration_hash': profile_manifest['configuration_hash'],
            'evaluation_class': profile_manifest['evaluation_class'],
            'prospective': profile_manifest['prospective'],
            'seed_start': args.seed_start, 'seed_end_inclusive': seed_values[-1],
            'seed_rule': ('one deterministic game per seed in the sorted explicit list'
                          if seed_selection_manifest else
                          'one deterministic game per consecutive non-negative integer seed'),
            'paired_randomness': bool(args.paired_randomness),
            'paired_random_stream_schema': ('lp.nfl.paired-random-streams.v1' if args.paired_randomness else None),
            'rng_protocol': rng_plan.manifest(),
            'regulation_score_policy': ('all runs whose simulation reached the regulation end, including ties and '
                                        'guarded regulation-end outcomes; descriptive, not validated finals'),
            'valid_score_policy': ('only valid_full_game=true, complete_game=true, untied outcomes; all other '
                                   'seeds remain in outcomes and coverage counts'),
            'context_mode': args.context_mode,
            'context_bandwidth_in_source_rating_sd': (args.context_bandwidth
                                                       if args.context_mode in ('offense', 'defense', 'both')
                                                       else None),
            'pool_control': ('legacy_unconditioned_2022_2025' if args.context_mode == 'unconditioned'
                             else 'cutoff_eligible_uniform_pool'),
            'safety_kick_table': ('observed_2022_2025' if safety_kick_table else 'disabled_control'),
            'try_policy': 'K=1 research policy' if args.try_policy == 'k1' else 'unconditional control',
            'qb_decisions': bool(args.playcall_qb_decisions),
            'qb_run_role_style': bool(args.playcall_qb_run_role_style),
            'player_conditioned_outcomes': bool(args.playcall_player_outcomes),
            'player_outcomes_receiver_only': bool(args.playcall_player_outcomes_receiver_only),
            'playcall_enabled_layers': (playcall_description or {}).get('enabled_layers'),
            'playcall_source_cutoff': (playcall_description or {}).get('source_cutoff'),
            'playcall_optional_input_sha256': (playcall_description or {}).get('optional_input_sha256'),
        },
        'runtime_seconds': {
            'snapshot_load': round(snapshot_seconds, 4),
            'context_and_reference_build': round(reference_seconds, 4),
            'v1_baseline_lookup_or_fit': round(baseline_seconds, 4),
            'game_generation': round(simulation_seconds, 4),
            'total_before_report_write': round(time.monotonic() - batch_started, 4),
        },
        'source': {**source_provenance, 'v1_model_file_sha256': baseline_files},
        'pregame_snapshot': snapshot,
        'eligibility_coverage': availability_adapter.coverage(snapshot),
        'pregame_context': contextual,
        'contextual_pool_manifest': ref.contextual_pool_manifest,
        'playcall_layer': playcall_description,
        'slc_profile_manifest': profile_manifest,
        'historical_archive_reconstruction': archive_validation,
        'execution_verification': _execution_verification(outcomes, profile_manifest),
        'data_sources': {
            'database': 'SQLite, opened read-only',
            'source_snapshot_sha256': source_snapshot_sha256,
            'input_availability': {
                'classification': ('retrospective_archive_reconstruction' if archive_validation
                                   else 'chronological_filter_only'),
                'historical_replay_fairness': ('retrospective_only_exact_source_release_hashes_and_publication_times_verified; '
                                               'local_capture_time_unknown' if archive_validation else
                                               'exploratory_until_row_level_source_availability_is_verified'),
                'limitations': (['official source release dates and hashes are verified; local historical acquisition time is unknown']
                                if archive_validation else
                                ['nfl_pbp has no row-level publication/ingestion timestamp',
                                 'historical schedule score revisions are not available in the current database']),
            },
            'play_window': ('nfl_pbp seasons 2022-2025, weeks 1-18' if not cutoff_pool_mode else
                            f"nfl_pbp seasons 2022 through weeks before {snapshot['schedule']['season']} week "
                            f"{snapshot['schedule']['week']}"),
            'observed_reference_sha256': ref.model_inputs['sha256'],
            'reference_pool_scope': ref.pool_scope,
            'kickoff_pool_excluded_rows': sum(excluded_kickoffs.values()),
        },
        'baseline_v1': baseline,
        'comparison_to_v1': comparison,
        'summary': summary,
        'boxscore_export': {'enabled': bool(args.export_boxscores),
                            'realism': {'enabled': bool(args.export_plays),
                                        'schema': slc_outputs.REALISM_SCHEMA if args.export_plays else None,
                                        'flag': '--export-plays' if args.export_plays else None},
                            'schema': slc_outputs.BOX_SCHEMA if args.export_boxscores else None,
                            'path': str(boxscore_path) if args.export_boxscores else None},
        'boxscore_distributions': boxscore_summary,
        'player_projections': _player_projections(snapshot, player_totals, games_with_player_stats),
        'replay_examples': replay_examples,
        'game_info': game_info,
    }
    if seed_selection_manifest is not None:
        payload['simulation']['seed_selection'] = seed_selection_manifest
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=1, sort_keys=True) + '\n')
        print(f'wrote {out}: {summary["valid_full_games"]}/{args.games} valid games, '
              f'{summary["tied_at_regulation_end"]} regulation ties, '
              f'{summary["blocked_before_regulation_end"]} blocked before regulation')
    if args.register_dir:
        entry = sim_run_registry.register(payload, args.register_dir)
        print(f"registered {entry['run_id']} at {entry['path']}; exploratory={entry['exploratory']}"
              + (f" ({'; '.join(entry['exploratory_reasons'])})" if entry['exploratory_reasons'] else ''))
    print(f"baseline_v1={baseline['status']} reference_sha256={ref.model_inputs['sha256']}")
    fallbacks = payload['execution_verification']['fallback_events']
    print(f"fallback_events={sum(fallbacks.values())} fallback_kinds={len(fallbacks)} "
          f"counts={json.dumps(fallbacks, sort_keys=True)}")
    return payload


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game-id', help='published nfl_schedule game_id; required unless --snapshot-file is used')
    ap.add_argument('--as-of', help='timezone-qualified ISO-8601 cutoff; required unless --snapshot-file is used')
    ap.add_argument('--kickoff-utc')
    ap.add_argument('--kickoff-source-url')
    ap.add_argument('--allow-unverified-current-schedule-exploratory', action='store_true',
                    help=('explicitly use the current schedule row when no as-of version exists; preserves its real '
                          'ingestion timestamp and classifies the v1 comparison as exploratory'))
    ap.add_argument('--snapshot-file', help='hash-pinned pregame snapshot JSON or game payload containing one')
    ap.add_argument('--slc-profile', choices=('custom', 's0', 'v1_full_stack'), default='custom',
                    help='named fail-closed layer configuration; custom preserves the legacy manual feature flags')
    ap.add_argument('--slc-disable-layer', action='append', default=[],
                    help='SLC ablation: disable one named optional layer; repeat for multiple layers')
    ap.add_argument('--experimental-row-conditioning', choices=('legacy', 'disabled', 'support_aware', 'soft'),
                    default='legacy', help='research-only method for optional historical outcome-row conditioning')
    ap.add_argument('--historical-archive-reconstruction', action='store_true',
                    help='explicitly admit pinned archival inputs as retrospective; this does not relax prospective capture checks')
    ap.add_argument('--readiness-matrix', type=Path,
                    help='per-game readiness matrix required by historical archive reconstruction')
    ap.add_argument('--archive-manifest', type=Path,
                    help='dated source release hashes and publication times required by historical archive reconstruction')
    ap.add_argument('--archive-root', type=Path,
                    help='local archived source files; every file is rehashed against both manifests')
    ap.add_argument('--historical-streak-file', type=Path,
                    help='optional explicit path for the pinned archive-reconstructed pregame streak file')
    ap.add_argument('--games', type=int, default=10000)
    ap.add_argument('--seed-start', type=int, default=1)
    ap.add_argument('--seed-list-file', type=Path,
                    help='JSON object with a "seeds" array; runs exactly these unique non-negative seed IDs')
    ap.add_argument('--db', default=e1.DEFAULT_DB, help='SQLite database opened read-only')
    ap.add_argument('--roster-snapshot', help='optional pinned full-depth roster JSON with starter flags and jersey numbers')
    ap.add_argument('--roster-provenance', help='source and checksum manifest for --roster-snapshot')
    ap.add_argument('--home-market-margin', type=float,
                    help='optional home-team expected-margin line; positive means the home team is favored')
    ap.add_argument('--market-total', type=float, help='optional over/under total line')
    ap.add_argument('--context-mode', choices=('unconditioned', 'cutoff_unconditioned', 'offense', 'defense', 'both'),
                    default='unconditioned',
                    help=('legacy S0, cutoff-matched uniform control, or research-only offense/defense kernel '
                          'ablation'))
    ap.add_argument('--context-bandwidth', type=float, default=1.0,
                    help='Gaussian kernel bandwidth in source team-rating standard deviations')
    ap.add_argument('--context-min-source-games', type=float, default=10.0,
                    help='minimum effective source games in a sampled contextual pool cell')
    ap.add_argument('--team-tendency', action='store_true',
                    help='research: drive policy from prior-season team tendencies; needs --context-mode cutoff_unconditioned')
    ap.add_argument('--try-policy', choices=('unconditional', 'k1'), default='unconditional',
                    help='research try-policy ablation; unconditional remains the control/default')
    ap.add_argument('--no-safety-table', action='store_true',
                    help='control arm: disable observed safety free kicks and retain the old safety blocker')
    ap.add_argument('--playcall-point-splits-cache', type=Path, default=None,
                    help='frame cache for the point splits; used instead of rebuilding the frame from the database')
    ap.add_argument('--playcall-streak-splits', action='store_true',
                    help='SLC v1 research: team win-loss streak splits from prior seasons (needs --playcall-streak-file)')
    ap.add_argument('--playcall-streak-cache', type=Path, default=None, help='frame cache for the streak splits')
    ap.add_argument('--playcall-target-roles', action='store_true',
                    help='SLC v1 research: decision model category A (target role) as a team-by-situation pre-event prior')
    ap.add_argument('--playcall-playbook', action='store_true',
                    help='SLC v1 research: the team playbook files (2025 for a 2026 game) as the pre-event prior for pass depth, pass '
                         'location and run gap; replaces the decision prior for those categories where the playbook has one; '
                         'needs --playcall-decision')
    ap.add_argument('--playcall-dirichlet-shares', action='store_true',
                    help='SLC v1 research: per-game Dirichlet target and carry shares, fitted on the prior season; the receiver and '
                         'rusher are drawn from each game\'s shares; implies --playcall-player-shares')
    ap.add_argument('--playcall-pbv1-package', type=Path, default=None,
                    help='SLC v1 research flag (off by default): the personnel label is drawn from the PBV1 RB-only package '
                         'sampler, refitted on the training table for seasons before each game (pbv1_package.TABLE_SHA256); '
                         'the table path is the frozen docs/research/pbv1-package-integration-2026-11-02 CSV')
    ap.add_argument('--no-personnel-first', action='store_true',
                    help='draw the run or dropback call before the personnel and formation (the order before personnel-first)')
    ap.add_argument('--participation-field', type=Path, default=None,
                    help='SLC v2 research flag (off by default): skill lineups carry from snap to snap and the runner and '
                         'receiver come only from players on the field (participation_field.py). Needs '
                         '--participation-field-sha256 and --rng-protocol v2. --playcall-pbv1-package requires it.')
    ap.add_argument('--participation-field-sha256', default=None,
                    help='the expected SHA-256 of the --participation-field table; a different file is refused')
    ap.add_argument('--participation-snap-counts', type=Path, default=None,
                    help='SLC v2 research flag (off by default): the current season\'s published snap counts '
                         '(snap_update.SCHEMA, built by docs/research/participation-model-2026-11-02/build_snap_counts.py) '
                         'update the lineup table before each game, from the weeks before it only (snap_update.py). Needs '
                         '--participation-field and --participation-snap-counts-sha256')
    ap.add_argument('--participation-snap-counts-sha256', default=None,
                    help='the expected SHA-256 of the --participation-snap-counts file; a different file is refused')
    ap.add_argument('--participation-entry-current-season', '--participation-entry-current', dest='participation_entry_current_season',
                    action='store_true', default=True,
                    help='default on (HE): the bench draw weights each player by his current-season share of team snaps '
                         'from --participation-snap-counts, and falls back to the table rate when he has no earlier active '
                         'game. A participation field with HE enabled requires the snap-count artifact. Leave hazards are unchanged.')
    ap.add_argument('--no-participation-entry-current-season', '--no-participation-entry-current', dest='participation_entry_current_season',
                    action='store_false',
                    help='the table-rate bench draw (HS/historical), instead of HE')
    ap.add_argument('--season-score-file', type=Path, default=None,
                    help='the nflverse play-by-play release that supplies current-season pre-play scores, with '
                         '--season-score-file-sha256. A data input, not code: without it the pinned default release is '
                         'used, and the run stops before loading anything if that file lacks a game available at the cutoff')
    ap.add_argument('--season-score-file-sha256', default=None)
    ap.add_argument('--playcall-fg-kicker', type=Path, default=None,
                    help='SLC v2 research flag (off by default): field goals by the team kicker: distance +18, 76-yard '
                         'record ceiling, kick share weighted by yard line, kicker make offset (kicker_field_goals.py). '
                         'Needs --playcall-fg-kicker-sha256 and --slc-blocker-fix long_field_goal_feasibility')
    ap.add_argument('--playcall-fg-kicker-sha256', default=None,
                    help='the expected SHA-256 of the --playcall-fg-kicker table; a different file is refused')
    ap.add_argument('--playcall-qb-decisions', action='store_true',
                    help='SLC research: QB-specific target-role and scramble decisions from prior seasons')
    ap.add_argument('--playcall-qb-run-role-style', action='store_true',
                    help='SLC research ablation: adjust QB run-role selection using the named QB\'s prior non-scramble run tendency; requires QB decisions')
    ap.add_argument('--playcall-player-outcomes', action='store_true',
                    help='SLC research: player-conditioned QB, receiver and rusher event/yards/touchdown outcome distributions')
    ap.add_argument('--trace-dir', type=Path, default=None,
                    help='debug: write seed-<n>.json per simulated seed (the game record and every play decision) for '
                         'step_trace.py, which steps through the game play by play. A resumed seed is not re-simulated, '
                         'so it gets no trace')
    ap.add_argument('--trace-outcome-probabilities', action='store_true',
                    help='SLC research diagnostic: export per-play event probabilities before and after each enabled conditioning layer')
    ap.add_argument('--playcall-player-outcomes-receiver-only', action='store_true',
                    help='research ablation: condition player outcome draws on the receiver only; requires --playcall-player-outcomes')
    ap.add_argument('--playcall-decision-unfiltered', action='store_true',
                    help='experiment: with --playcall-decision, the outcome lifts apply but the row is drawn from the whole cell')
    ap.add_argument('--playcall-decision', action='store_true',
                    help='SLC v1 research: decision model categories A to N as pre-event draws (team priors from the prior season) '
                         'and outcomes conditioned on them')
    ap.add_argument('--playcall-pass-label-mode', choices=('auto', 'legacy', 'off', 'two_stage', 'conditional'),
                    default='legacy', help='A/D/E pass-dependent labels: auto uses the conditional model when decision labels '
                         'are enabled and legacy otherwise; legacy preserves old runs; off removes event lifts but keeps '
                         'row filtering; two_stage uses marginal pass-only lifts; conditional uses a regularized pass-outcome '
                         'model with sacks excluded and calibrated label effects')
    ap.add_argument('--playcall-streak-league', action='store_true',
                    help='SLC v1 research: league-wide streak splits (dropback shift and outcome mix by streak state)')
    ap.add_argument('--playcall-streak-file', type=Path, default=None,
                    help='the verified W-L records (wl-streaks JSON) giving each team\'s current streak')
    ap.add_argument('--playcall-point-splits', action='store_true',
                    help='SLC v1 research: team score-state shifts of the dropback rate from prior seasons')
    ap.add_argument('--playcall-coverage', action='store_true',
                    help='SLC v1 research: defensive coverage on dropbacks from prior-season defense shares, conditioning the outcome')
    ap.add_argument('--playcall-player-shares', action='store_true',
                    help='SLC v1 research: pre-event receivers and carriers drawn by prior-season player shares')
    ap.add_argument('--playcall-exact-yardline', action='store_true',
                    help='SLC v1 research: inside the 20, draw the outcome from rows at the exact yard line')
    ap.add_argument('--playcall-formation', action='store_true',
                    help='SLC v1 research: pre-event formation and personnel from prior seasons, and outcomes conditioned '
                         'on the chosen formation. Needs --playcall-artifact')
    ap.add_argument('--playcall-team-outcomes', action='store_true',
                    help='SLC v1 research: reweight which historical outcome is drawn by prior-season team event splits '
                         '(offense and defense), within the play-call intent. Needs --playcall-artifact')
    ap.add_argument('--playcall-transition-strength', action='store_true',
                    help='research: replace event-only team splits with joint offense/defense event and yardage-bucket '
                         'strengths; opt-in only. With v1_full_stack also pass '
                         '--slc-disable-layer team_offense_defense_outcomes')
    ap.add_argument('--slc-v2', action='store_true',
                    help='SLC v2: the V1.5 stack (needs --slc-profile v1_full_stack) with every v2 layer on by default: '
                         'the season update (--playcall-season-adapt), lineup groupings and substitutions with the '
                         'refit table (--participation-field), the snap-count update (--participation-snap-counts, '
                         'required: build it with build_snap_counts.py for the game season), field goals by the '
                         'team kicker (--playcall-fg-kicker with --slc-blocker-fix long_field_goal_feasibility) and '
                         'RNG protocol v2. A table named explicitly replaces the pinned default.')
    ap.add_argument('--playcall-season-adapt', action='store_true',
                    help='SLC V1.5 research: blend the target season\'s results available at the cutoff into the team '
                         'splits. Needs --playcall-team-outcomes or --playcall-transition-strength')
    ap.add_argument('--season-adapt-n0', type=float, default=4.0,
                    help='prior weight N0 of the historical team splits in the season blend (predeclared 4)')
    ap.add_argument('--playcall-artifact',
                    help='SLC v1: the frozen score-clock play-call artifact, fitted before the game season; the pool is cut to '
                         'the weeks before the game. Omit for the S0 control')
    ap.add_argument('--slc-blocker-fix', action='append', choices=er.BLOCKER_FIXES, default=None,
                    help='SLC blocker fix; repeat to choose a subset. Default: all of them (see --no-slc-blocker-fixes)')
    ap.add_argument('--ablation-restore-sack-mass', action='store_true',
                    help='ablation A: substitute sacks for incomplete passes at the observed cell rate (requires --rng-protocol v2)')
    ap.add_argument('--no-slc-blocker-fixes', action='store_true',
                    help='run without the blocker fixes, to reproduce the runs made before they were the default')
    ap.add_argument('--slc-fg-ordinary-cutoff', type=float, default=60.0,
                    help='ordinary field-goal decision maximum in yards when long_field_goal_feasibility is enabled')
    ap.add_argument('--progress-every', type=int, default=1000,
                    help='print a progress line every N games; use 0 to disable')
    ap.add_argument('--resume', action='store_true',
                    help='continue the seed ledger next to --out (<out stem>.seeds.jsonl); refuses a ledger from other inputs')
    ap.add_argument('--export-boxscores', dest='export_boxscores', action='store_true', default=True,
                    help='write a versioned per-seed box-score JSONL sidecar and valid-game distributions (default on)')
    ap.add_argument('--no-export-boxscores', dest='export_boxscores', action='store_false',
                    help='do not write the box-score sidecar')
    ap.add_argument('--export-plays', dest='export_plays', action='store_true', default=True,
                    help='with --export-boxscores: add a realism block to each box-score line (schema lp-nfl-slc-realism-'
                         'export-1): every realized play with before/after state and model outcome, plus the V2 lineup '
                         'summary when --participation-field ran; default on')
    ap.add_argument('--no-export-plays', dest='export_plays', action='store_false',
                    help='omit ordered play rows from the box-score sidecar')
    ap.add_argument('--paired-randomness', action='store_true',
                    help='research evaluation mode: isolate random draws by game snapshot, drive, play and semantic event '
                         'so matched-seed ablations do not shift unrelated random streams')
    ap.add_argument('--max-simulation-errors', type=int, default=0,
                    help='stop once more than this many seeds have errored (default 0: stop at the first error); '
                         'finished seeds stay in the ledger')
    ap.add_argument('--out', required=True)
    ap.add_argument('--news-evidence-dir',
                    help='opt-in: directory of raw RotoWire news captures (news_evidence.py capture). Builds game-scoped '
                         'evidence bound to the frozen snapshot, using only captures acquired at or before the cutoff. '
                         'Evidence only: it never changes a roster, an availability value or a workload input. It checks the '
                         'announced starters against the pinned --roster-snapshot the engine reads, and is refused with '
                         '--availability-snapshot or --availability-store')
    ap.add_argument('--availability-store', help=('opt-in: directory of weekly availability snapshots; applies the newest '
                                                  'one frozen by --as-of (needs --roster-snapshot)'))
    ap.add_argument('--availability-snapshot', help=('opt-in: apply this availability snapshot file instead of '
                                                     'selecting from --availability-store'))
    ap.add_argument('--register-dir', help=('write the run read-only under this store and append its index line, '
                                            'so downstream code can find it'))
    ap.add_argument('--rng-protocol', choices=(rng_protocol.V1, rng_protocol.V2), default=None,
                    help=('per-seed random streams: v2 is the SLC default; '
                          'v1 explicitly replays legacy snapshot-keyed draws (default without SLC)'))
    ap.add_argument('--expected-stream-root-sha256',
                    help='require this baseline v2 stream root before running seeds; mandatory for sack ablation')
    ap.add_argument('--paired-layer-baseline-ledger',
                    help='verified v2 control ledger for exactly one disabled-layer paired ablation')
    ap.add_argument('--experimental-workload-estimator', choices=('C', 'D1'), default=None,
                    help='research setting: D1 is preferred; C selects the historical-share control')
    ap.add_argument('--workload-adaptive-input', help='experimental frozen workload inputs for D1')
    ap.add_argument('--workload-adaptive-sha256', help='SHA-256 of experimental workload inputs')
    ap.add_argument('--workload-concentrations', help='experimental fitted workload concentrations JSON')
    ap.add_argument('--paired-workload-baseline-ledger', help='control ledger for paired workload-only intervention')
    ap.add_argument('--paired-lineup-baseline-ledger', help='control ledger for the snap-count lineup intervention')
    ap.add_argument('--game-info-snapshot', help=('attach this frozen game-information snapshot to the run as '
                                                  'context: venue capacity, kickoff, forecast, referee status and '
                                                  'broadcast. The model does not read it.'))
    args = ap.parse_args(argv)
    if args.playcall_pass_label_mode == 'auto':
        args.playcall_pass_label_mode = 'conditional' if args.playcall_decision else 'legacy'
    args.workload_adaptive_config = None
    if bool(args.workload_adaptive_input) != bool(args.workload_adaptive_sha256):
        ap.error('adaptive workload input and SHA-256 are both required')
    if args.experimental_workload_estimator == 'D1' and not args.workload_adaptive_input:
        ap.error('D1 requires frozen workload inputs and their SHA-256')
    if args.experimental_workload_estimator == 'C' and args.workload_adaptive_input:
        ap.error('C control cannot use adaptive workload inputs')
    if args.workload_adaptive_input:
        config = {'input': args.workload_adaptive_input, 'sha256': args.workload_adaptive_sha256}
        if args.workload_concentrations:
            doc = json.loads(Path(args.workload_concentrations).read_text())
            if doc.get('input_sha256') != args.workload_adaptive_sha256:
                ap.error('workload concentrations must reference the frozen input SHA-256')
            config['concentrations'] = doc['concentrations']
            config['concentrations_sha256'] = hashlib.sha256(Path(args.workload_concentrations).read_bytes()).hexdigest()
        args.workload_adaptive_config = config
    elif args.workload_concentrations or (args.paired_workload_baseline_ledger
                                           and args.experimental_workload_estimator != 'C'):
        ap.error('workload pairing and concentrations require adaptive workload input')
    if args.rng_protocol is None:
        args.rng_protocol = rng_protocol.V2 if args.playcall_artifact else rng_protocol.V1
    if args.paired_randomness and args.playcall_artifact and args.rng_protocol != rng_protocol.V2:
        ap.error('paired SLC experiments require --rng-protocol v2')
    if args.no_slc_blocker_fixes and args.slc_blocker_fix:
        ap.error('--no-slc-blocker-fixes cannot be combined with --slc-blocker-fix')
    if args.no_slc_blocker_fixes:
        args.slc_blocker_fix = []
    elif args.slc_blocker_fix is None:
        # The fixes need the play-call artifact, so a run without one keeps the pre-fix behaviour (no fixes).
        args.slc_blocker_fix = list(er.BLOCKER_FIXES) if args.playcall_artifact else []
    if args.ablation_restore_sack_mass:
        if args.rng_protocol != rng_protocol.V2:
            # v1 keys each seed's stream on the resealed snapshot and the enabled fixes, so the two arms would not share draws
            ap.error('--ablation-restore-sack-mass (ablation A) requires --rng-protocol v2 for a paired comparison')
        if not args.expected_stream_root_sha256:
            ap.error('--ablation-restore-sack-mass requires --expected-stream-root-sha256 from the baseline arm')
        args.slc_blocker_fix = list(args.slc_blocker_fix or []) + ['restore_sack_mass']
    if args.seed_list_file:
        try:
            selection = seed_selection.load_seed_selection(args.seed_list_file)
        except ValueError as exc:
            ap.error(str(exc))
        args.seed_ids = selection.seeds
        args.seed_selection_manifest = selection.manifest()
        args.games = len(selection.seeds)
        args.seed_start = selection.seed_start
    if args.slc_v2:  # every v2 layer on, with the pinned tables (SLC_V2_TABLES)
        if args.slc_profile != 'v1_full_stack':
            ap.error('--slc-v2 runs on --slc-profile v1_full_stack')
        if not args.participation_snap_counts:
            ap.error('--slc-v2 requires --participation-snap-counts and --participation-snap-counts-sha256 '
                     '(docs/research/participation-model-2026-11-02/build_snap_counts.py for the game season)')
        args.playcall_season_adapt = True
        args.rng_protocol = rng_protocol.V2
        for flag, (path, sha) in SLC_V2_TABLES.items():
            if not getattr(args, flag):
                setattr(args, flag, REPO / path)
                setattr(args, f'{flag}_sha256', sha)
        if 'long_field_goal_feasibility' not in args.slc_blocker_fix:
            args.slc_blocker_fix = list(args.slc_blocker_fix) + ['long_field_goal_feasibility']
    if args.slc_blocker_fix and not args.playcall_artifact:
        ap.error('--slc-blocker-fix requires --playcall-artifact')
    if args.playcall_player_outcomes_receiver_only and not args.playcall_player_outcomes:
        ap.error('--playcall-player-outcomes-receiver-only requires --playcall-player-outcomes')
    if args.participation_field:
        if not args.participation_field_sha256:
            ap.error('--participation-field requires --participation-field-sha256')
        if args.rng_protocol != rng_protocol.V2:
            ap.error('--participation-field requires --rng-protocol v2')
        if not args.playcall_artifact:
            ap.error('--participation-field requires --playcall-artifact (the SLC engine)')
    if args.participation_field and args.participation_entry_current_season and not args.participation_snap_counts:
        ap.error('HE bench entry requires --participation-snap-counts; use --no-participation-entry-current-season for HS control')
    if args.participation_snap_counts:
        if not args.participation_field:
            ap.error('--participation-snap-counts requires --participation-field')
        if not args.participation_snap_counts_sha256:
            ap.error('--participation-snap-counts requires --participation-snap-counts-sha256')
    if args.playcall_pbv1_package:
        if not args.participation_field:
            ap.error('--playcall-pbv1-package requires --participation-field so package draws constrain player participation')
        if args.rng_protocol != rng_protocol.V2:
            ap.error('--playcall-pbv1-package requires --rng-protocol v2')
    if bool(args.season_score_file) != bool(args.season_score_file_sha256):
        ap.error('--season-score-file and --season-score-file-sha256 go together')
    if args.playcall_fg_kicker:
        if not args.playcall_fg_kicker_sha256:
            ap.error('--playcall-fg-kicker requires --playcall-fg-kicker-sha256')
        if not args.playcall_artifact:
            ap.error('--playcall-fg-kicker requires --playcall-artifact (the SLC engine)')
        if 'long_field_goal_feasibility' not in args.slc_blocker_fix:
            ap.error('--playcall-fg-kicker requires --slc-blocker-fix long_field_goal_feasibility')
    if args.availability_snapshot and not args.roster_snapshot:
        ap.error('--availability-snapshot needs the full-depth roster: pass --roster-snapshot and --roster-provenance')
    if args.availability_store and not args.roster_snapshot:
        ap.error('--availability-store needs the full-depth roster: pass --roster-snapshot and --roster-provenance')
    if args.games < 1:
        ap.error('--games must be positive')
    if args.export_plays and not args.export_boxscores:
        ap.error('--export-plays needs --export-boxscores: the plays are written into the box-score sidecar')
    if args.seed_start < 0:
        ap.error('--seed-start must be non-negative')
    if args.progress_every < 0:
        ap.error('--progress-every must be non-negative')
    if args.max_simulation_errors is not None and args.max_simulation_errors < 0:
        ap.error('--max-simulation-errors must be non-negative')
    # This is an observational sidecar, not a new hash-matching prerequisite.
    # Write it before expensive reference setup, and finalize even if preflight
    # or simulation raises. It has no influence on RNG or configuration identity.
    inventory_path, inventory_record = None, None
    try:
        inventory_path, inventory_record = run_input_inventory.begin(args)
    except (OSError, ValueError, TypeError) as exc:
        print(f'warning: SLC input inventory unavailable: {exc}', file=sys.stderr)
    completed = False
    run_payload = None
    try:
        try:
            source_preflight.validate_cli_paths(args)
            run_payload = run_batch(args)
            completed = True
        except source_preflight.PreflightError as exc:
            ap.error(str(exc))
    finally:
        if inventory_path is not None:
            try:
                run_input_inventory.finish(args, inventory_path, inventory_record,
                                           status='completed' if completed else 'failed_or_interrupted',
                                           run_payload=run_payload)
                print(f'input_inventory={inventory_path}', file=sys.stderr)
            except (OSError, ValueError, TypeError) as exc:
                print(f'warning: SLC input inventory finalization unavailable: {exc}',
                      file=sys.stderr)


if __name__ == '__main__':
    main()
