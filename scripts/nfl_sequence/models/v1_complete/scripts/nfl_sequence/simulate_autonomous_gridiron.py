#!/usr/bin/env python3
"""Run a preflight, a single headless game, or a fail-closed autonomous game batch."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE), str(REPO), str(REPO / 'backend')]

import runtime_provenance  # noqa: E402
import autonomous_game  # noqa: E402
import e1_drive  # noqa: E402
import e2_reference  # noqa: E402
import game_state  # noqa: E402
import gridiron_bridge  # noqa: E402
import pregame_snapshot  # noqa: E402
import score_quality  # noqa: E402


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_output(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as handle:
        handle.write(json.dumps(payload, sort_keys=True, separators=(',', ':')) + '\n')


def prepare(args):
    snapshot = pregame_snapshot.load_frozen_snapshot(str(args.snapshot))
    autonomous_game.require_snapshot_for_launch(snapshot, allow_unverified_snapshot=getattr(args, 'allow_unverified_snapshot', False))
    if args.game_id and args.game_id != snapshot['schedule']['game_id']:
        raise ValueError('autonomous_game_id_does_not_match_frozen_snapshot')
    if args.rating_profile is None:
        rating_profile = Path(args.engine_root) / 'data' / f"ratings-{snapshot['schedule']['game_id']}.json"
    else:
        rating_profile = args.rating_profile
    if not rating_profile.is_file():
        raise FileNotFoundError(f'autonomous_player_ratings_missing:{rating_profile}')

    reference, excluded_kickoffs = e2_reference.load(
        str(args.db), regulation_only=True, safety_kick_table=True, overtime_table=True)
    snap_path = getattr(args, 'participation_snap_counts', None)
    snap_hash = getattr(args, 'participation_snap_counts_sha256', None)
    entry_current = getattr(args, 'participation_entry_current', True)
    if bool(snap_path) != bool(snap_hash) or (entry_current and not snap_path):
        raise ValueError('participation snap-count path/hash required together for HE')
    execution_args = dict(
        snapshot_path=str(args.snapshot),
        participation_path=str(args.participation_field),
        participation_sha256=args.participation_sha256,
        playbook_dir=str(args.playbook_dir),
        playbook_manifest=str(args.playbook_manifest),
        engine_root=str(args.engine_root),
        ratings_path=str(rating_profile),
        participation_snap_counts=(snap_path, snap_hash) if snap_path else None,
        participation_entry_current=entry_current,
        allow_unverified_snapshot=getattr(args, 'allow_unverified_snapshot', False),
        exact_legal_placement=bool(getattr(args,'exact_legal_placement',False) or getattr(args,'ordinary_exact_placement',False)),
        ordinary_exact_placement=getattr(args,'ordinary_exact_placement',False),
        research_play_policy=getattr(args,'research_play_policy',False),
        expanded_pass_policy=getattr(args,'expanded_pass_policy',False),
        expanded_run_policy=getattr(args,'expanded_run_policy',False),
        unified_engine_commit=getattr(args,'unified_engine_commit',None),
        research_commits=tuple(getattr(args,'research_commits',())),
    )
    if getattr(args,'coaching_week',None):
        execution_args['coaching_week_path'] = args.coaching_week
    args.score_reference = score_quality.load_context(args.db, snapshot)
    return snapshot, reference, excluded_kickoffs, execution_args


def preflight(args, snapshot, reference, execution_args):
    source = autonomous_game.AutonomousGameExecution(seed=args.seed, **execution_args)
    try:
        return {'schema': 'lp-autonomous-gridiron-preflight-1', 'status': 'ready_for_smoke',
                'game_id': snapshot['schedule']['game_id'], 'snapshot_file_sha256': _sha(args.snapshot),
                'e2_reference_model_inputs': reference.model_inputs,
                'preflight': source.preflight_report,
                'score_reference': args.score_reference,
                'runtime_provenance': runtime_provenance_block(args, reference, execution_args,
                    source.preflight_report['gridiron_engine_commit'])}
    finally:
        source.close()


def accepted_game(payload, *, allow_unverified_snapshot=False):
    summary = payload['summary']
    # A saved status alone cannot certify a score; recompute from the record.
    quality = score_quality.evaluate(payload.get('record') or {}, payload.get('score_reference'))
    return (quality == payload.get('score_quality')
            and not payload.get('validation_error')
            and (payload.get('score_quality') or {}).get('status') == 'passed'
            and not payload.get('score_quality_error')
            and summary.get('valid_full_game') is True
            and summary.get('legal_game_complete') is True
            and summary.get('autonomous_player_execution_complete') is True
            and summary.get('blocker') is None and not summary.get('unsupported_rules'))


def runtime_provenance_block(args, reference, execution_args, verified_engine_commit):
    """Use the engine identity already validated by the bridge, including manifest exports."""
    lp_root = Path(__file__).resolve().parents[2]
    inputs = {'snapshot_file_sha256': _sha(args.snapshot),
              'participation_field_sha256': args.participation_sha256,
              'participation_snap_counts_sha256': (execution_args['participation_snap_counts'] or (None, None))[1],
              'playbook_manifest_sha256': _sha(args.playbook_manifest),
              'ratings_profile_sha256': _sha(execution_args['ratings_path']),
              'e2_reference_model_inputs': reference.model_inputs,
              'score_quality_reference_sha256': args.score_reference['sha256'],
              'score_quality_version': score_quality.VERSION}
    if execution_args.get('coaching_week_path'):
        inputs['staff_sha256'] = _sha(execution_args['coaching_week_path'])
    return runtime_provenance.provenance(runtime_provenance.preflight(),
                                         verified_engine_commit=verified_engine_commit,
                                         model_commits={'v1-complete-integrated': runtime_provenance.engine_commit(lp_root)},
                                         inputs=inputs)


def _play_counts(record):
    """Separate credited offensive plays from every recorded drive event."""
    return {
        'scrimmage_plays': sum(line.get('plays', 0) for line in record['stats']['team'].values()),
        'drive_event_count': sum(len(d['plays']) for d in record['drives']),
    }


def simulate_one(args, snapshot, reference, excluded_kickoffs, execution_args, seed, output):
    if output.exists():
        raise FileExistsError(f'refusing to overwrite autonomous output: {output}')
    record = autonomous_game.play_autonomous_game(
        seed, reference, paired_randomness=args.paired_randomness, **execution_args)
    validation_error = None
    try:
        validation = game_state.validate_game(record)
    except Exception as exc:
        # Keep the exact rejected record. Do not certify it or continue.
        validation = []
        validation_error = f'{type(exc).__name__}: {exc}'
    quality = score_quality.evaluate(record, args.score_reference)
    quality_error = None
    try:
        score_quality.assert_accepted(quality)
    except AssertionError as exc:
        quality_error = str(exc)
    payload = {
        'schema': 'lp-autonomous-gridiron-game-1',
        'game_id': snapshot['schedule']['game_id'],
        'as_of_utc': snapshot['as_of'],
        'seed': seed,
        'run_class': 'research',  # integrated candidate; never certify as admitted frozen model
        'inputs': {
            'snapshot_sha256': snapshot['snapshot_sha256'],
            'snapshot_file_sha256': _sha(args.snapshot),
            'participation_field_sha256': args.participation_sha256,
            'participation_snap_counts_sha256': (execution_args['participation_snap_counts'] or (None, None))[1],
            'participation_entry_current': execution_args['participation_entry_current'],
            'playbook_manifest_sha256': _sha(args.playbook_manifest),
            'playbook_manifest_expected_sha256': gridiron_bridge.PLAYBOOK_MANIFEST_SHA256,
            'ratings_profile_sha256': _sha(execution_args['ratings_path']),
            'legal_placement_mode': 'exact' if execution_args.get('exact_legal_placement') else 'legacy_integer',
            'research_play_policy': execution_args.get('research_play_policy', False),
            'expanded_pass_policy': execution_args.get('expanded_pass_policy', False),
            'expanded_run_policy': execution_args.get('expanded_run_policy', False),
            'ordinary_exact_placement': execution_args.get('ordinary_exact_placement', False),
            'gridiron_engine_commit': (
                gridiron_bridge._check_unified_engine(str(args.engine_root),execution_args['unified_engine_commit'])
                if execution_args.get('unified_engine_commit') else
                gridiron_bridge._check_engine(str(args.engine_root),
                    exact_legal_placement=execution_args.get('exact_legal_placement',False),
                    ordinary_exact_placement=execution_args.get('ordinary_exact_placement',False),
                    research_commits=execution_args.get('research_commits',()))),
            'e2_reference_model_inputs': reference.model_inputs,
        },
        'excluded_kickoffs': excluded_kickoffs,
        'validation_checks': validation,
        'validation_error': validation_error,
        'score_quality': quality,
        'score_quality_error': quality_error,
        'score_reference': args.score_reference,
        'summary': {
            'status': record['status'],
            'score_quality_status': quality['status'],
            'score_quality_violations': quality['violations'],
            'blocker': record['blocker'],
            'valid_full_game': record['valid_full_game'],
            'snapshot_verified': record['snapshot_verified'],
            'legal_game_complete': record['legal_game_complete'],
            'autonomous_player_execution_complete': record['autonomous_player_execution_complete'],
            'home_team': snapshot['schedule']['home_team'],
            'away_team': snapshot['schedule']['away_team'],
            'home_points': record['points']['A'],
            'away_points': record['points']['B'],
            'drives': len(record['drives']),
            **_play_counts(record),
            'kickoff_events': len(record['kickoffs']),
            'unsupported_rules': record['unsupported_rules'],
        },
        'record': record,
    }
    if execution_args.get('coaching_week_path'):
        payload['inputs']['staff_sha256'] = _sha(execution_args['coaching_week_path'])
    payload['accepted'] = accepted_game(payload, allow_unverified_snapshot=execution_args['allow_unverified_snapshot'])
    payload['runtime_provenance'] = runtime_provenance_block(args, reference, execution_args,
        payload['inputs']['gridiron_engine_commit'])
    write_output(output, payload)
    return payload


def run_batch(args, snapshot, reference, excluded_kickoffs, execution_args):
    """Reuse the initialized reference. The first requested seed is the smoke.

    Each seed gets its own immutable output; the manifest is updated after
    every seed. There is no queue of unvalidated games and no replacement
    seed. A failed preflight, runtime exception or invalid game stops here.
    """
    output = args.output
    folder = output.parent / (output.stem + '.games')
    output.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir(exist_ok=False)
    manifest = {'schema': 'lp-autonomous-gridiron-batch-1',
                'game_id': snapshot['schedule']['game_id'], 'snapshot_sha256': snapshot['snapshot_sha256'],
                'snapshot_file_sha256': _sha(args.snapshot),
                'run_class': 'research',  # integrated candidate; never certify as admitted frozen model
                'requested_games': args.games, 'seed_start': args.seed,
                'seed_end_inclusive': args.seed + args.games - 1,
                'attempted_games': 0, 'valid_full_games': 0, 'status': 'preflight',
                'results': [], 'failure': None, 'runtime_provenance': None}
    write_output(output, manifest)

    def save():
        temporary = output.with_name(output.name + '.tmp')
        temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
        os.replace(temporary, output)

    try:
        ready = preflight(args, snapshot, reference, execution_args)
        if ready['snapshot_file_sha256'] != manifest['snapshot_file_sha256']:
            raise ValueError('SNAPSHOT_CHANGED_DURING_PREFLIGHT')
        manifest['preflight'] = ready
        manifest['runtime_provenance'] = ready['runtime_provenance']
        manifest['status'] = 'smoke'
        save()
    except Exception as exc:
        manifest['status'] = 'blocked_by_preflight'
        manifest['failure'] = {'stage': 'preflight', 'error': f'{type(exc).__name__}: {exc}'}
        save()
        return manifest

    for seed in range(args.seed, args.seed + args.games):
        stage = 'smoke' if seed == args.seed else 'batch'
        path = folder / f'seed-{seed:06d}.json'
        try:
            if _sha(args.snapshot) != manifest['snapshot_file_sha256']:
                raise ValueError('SNAPSHOT_CHANGED_AFTER_PREFLIGHT')
            manifest['attempted_games'] += 1
            payload = simulate_one(args, snapshot, reference, excluded_kickoffs, execution_args, seed, path)
            record = payload['record']
            if (payload['seed'] != seed or payload['game_id'] != manifest['game_id']
                    or record.get('seed') != seed or record.get('game_id') != manifest['game_id']
                    or record.get('snapshot_hash') != manifest['snapshot_sha256']
                    or payload['inputs']['snapshot_file_sha256'] != manifest['snapshot_file_sha256']
                    or record.get('autonomous_input_preflight') != ready['preflight']
                    or payload.get('runtime_provenance') != manifest['runtime_provenance']):
                raise ValueError('GAME_INPUT_IDENTITY_CHANGED_AFTER_PREFLIGHT')
            manifest['results'].append({'seed': seed, 'path': str(path), 'sha256': _sha(path),
                                        'accepted': payload['accepted'], 'summary': payload['summary']})
            if payload.get('score_quality_error'):
                raise ValueError(payload['score_quality_error'])
            if not accepted_game(payload, allow_unverified_snapshot=execution_args['allow_unverified_snapshot']):
                raise ValueError(f"INVALID_FULL_GAME: {payload['summary']['status']} "
                                 f"{payload['summary']['blocker']} {payload.get('validation_error')}")
            manifest['valid_full_games'] += 1
            manifest['status'] = 'running'
            save()
            print(f"V1_COMPLETE_ACCEPTED seed={seed} {manifest['valid_full_games']}/{args.games}", flush=True)
        except Exception as exc:
            manifest['status'] = 'blocked_by_smoke' if stage == 'smoke' else 'aborted_invalid_seed'
            manifest['failure'] = {'stage': stage, 'seed': seed, 'path': str(path),
                                   'error': f'{type(exc).__name__}: {exc}'}
            save()
            return manifest
    manifest['status'] = 'complete'
    save()
    return manifest


def run(args):
    runtime_provenance.enforce()
    if args.output.exists():
        raise FileExistsError(f'refusing to overwrite autonomous output: {args.output}')
    snapshot, reference, excluded_kickoffs, execution_args = prepare(args)
    if getattr(args, 'preflight_only', False):
        payload = preflight(args, snapshot, reference, execution_args)
        write_output(args.output, payload)
        return payload
    if getattr(args, 'games', 1) > 1:
        return run_batch(args, snapshot, reference, excluded_kickoffs, execution_args)
    return simulate_one(args, snapshot, reference, excluded_kickoffs, execution_args, args.seed, args.output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--coaching-week', type=Path, help='Snapshot-bound deterministic staff policy, unified research only')
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--game-id')
    parser.add_argument('--participation-field', type=Path, required=True)
    parser.add_argument('--participation-sha256', required=True)
    parser.add_argument('--participation-snap-counts', type=Path)
    parser.add_argument('--participation-snap-counts-sha256')
    parser.add_argument('--participation-entry-current', action=argparse.BooleanOptionalAction, default=True,
                        help='HE enabled by default; --no-participation-entry-current for control')
    parser.add_argument('--playbook-dir', type=Path, required=True)
    parser.add_argument('--playbook-manifest', type=Path, required=True)
    parser.add_argument('--engine-root', type=Path, required=True)
    parser.add_argument('--rating-profile', type=Path)
    parser.add_argument('--db', type=Path, default=Path(e1_drive.DEFAULT_DB))
    parser.add_argument('--seed', type=int, default=300001, help='first requested seed')
    parser.add_argument('--games', type=int, default=1, help='strict sequential batch; first seed is smoke')
    parser.add_argument('--paired-randomness', action='store_true')
    parser.add_argument('--preflight-only', action='store_true',
                        help='validate actual model inputs and live engine startup without simulating a game')
    parser.add_argument('--allow-unverified-snapshot', action='store_true',
                        help='explicit research replay, not verified forecast evidence')
    parser.add_argument('--exact-legal-placement', action=argparse.BooleanOptionalAction, default=False,
                        help='explicit opt-in to quarantined exact-placement research only; '
                             'ordinary frozen engine is the default')
    parser.add_argument('--unified-engine-commit', help='exact clean Gridiron commit for unified-only restricted integration')
    parser.add_argument('--ordinary-exact-placement', action='store_true',
                        help='isolated ordinary-engine legal-state repair candidate; research only, no new play policy')
    parser.add_argument('--research-play-policy', action='store_true',
                        help='opt into experimental pass breadth, fourth-down and try-selection policies; '
                             'otherwise preserve ordinary coaching decisions with exact legal placement')
    parser.add_argument('--expanded-pass-policy', action='store_true',
                        help='select among the existing authored pass concepts; requires exact unified execution')
    parser.add_argument('--expanded-run-policy', action='store_true',
                        help='select among implemented assigned run concepts; requires exact unified execution')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.ordinary_exact_placement and (args.exact_legal_placement or args.research_play_policy):
        parser.error('--ordinary-exact-placement cannot be combined with experimental engine or play policy')
    if args.research_play_policy and not args.exact_legal_placement:
        parser.error('--research-play-policy requires exact legal placement')
    if args.unified_engine_commit and (not args.exact_legal_placement or args.research_play_policy):
        parser.error('--unified-engine-commit requires exact placement and restricted play policy')
    if args.expanded_pass_policy and (not args.exact_legal_placement or
            not args.unified_engine_commit or args.research_play_policy):
        parser.error('--expanded-pass-policy requires exact unified execution and excludes the broader research policy')
    if args.expanded_run_policy and (not args.exact_legal_placement or
            not args.unified_engine_commit or args.research_play_policy):
        parser.error('--expanded-run-policy requires exact unified execution and excludes the broader research policy')
    if args.games < 1 or args.seed < 0 or (args.preflight_only and args.games != 1):
        parser.error('positive games, nonnegative seed; --preflight-only is not a batch')
    result = run(args)
    if args.preflight_only:
        print(json.dumps(result, sort_keys=True))
        return 0
    if args.games > 1:
        print(json.dumps({key: result[key] for key in ('status', 'requested_games', 'attempted_games',
                                                        'valid_full_games', 'failure')}, sort_keys=True))
        return 0 if result['status'] == 'complete' and result['valid_full_games'] == args.games else 1
    print(json.dumps(result['summary'], sort_keys=True))
    print(f"wrote {args.output}")
    return 0 if result['accepted'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
