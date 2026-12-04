"""One-seed V1 Complete smoke for every Week 13 matchup, sequential.

Per game: generate ratings only for eligible players that the Week 12 profiles do not cover (tool on the Week 12 raw
data), merge with the Week 12 profiles, then run the direct V1 Complete smoke. Week 12 profiles are never regenerated.
"""
import argparse, json, subprocess, time
from datetime import datetime
from pathlib import Path

W13 = Path('/root/runs/week-13')
SNAPS = W13 / 'official-current-20261202-r22'
PRIOR = Path('/root/lp-data/prior-week12-inputs')
RAW = '/root/runs/week-12/automated-slc-2026-11-29/final-batch-r3/v1-complete-inputs/raw'
RATINGS_TOOL = Path(__file__).resolve().with_name('ratings_from_frozen_roster.py')
RATINGS_ENGINE = Path('/root/runs/week-12/automated-slc-2026-11-29/final-batch-r3/v1-complete-inputs/ratings-tool/ratings.py')
PY = '/root/envs/lp-py312/bin/python'
BRANCH = Path(__file__).resolve().parents[2]
I = Path('/root/runs/week-12/v1-complete/inputs')
PB = Path('/root/runs/week-12/v1-complete-targeted-replay-2026-11-30/inputs')
OUT = W13 / 'v1-complete-smoke-a535995'
GAMES = ['2026_13_BUF_NE', '2026_13_CAR_MIN', '2026_13_CIN_CLE', '2026_13_DAL_SEA', '2026_13_DET_ATL', '2026_13_GB_NO',
         '2026_13_HOU_PIT', '2026_13_JAX_CHI', '2026_13_LAC_TB', '2026_13_MIA_DEN', '2026_13_PHI_ARI', '2026_13_SF_NYG',
         '2026_13_WAS_TEN']


def sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def eligible(snap):
    s = snap.get('pregame_snapshot', snap)
    return [p['gsis_id'] for side in ('away', 'home') for p in s['roster_resolution'][side]['players']
            if p.get('official_eligible') is True and p.get('gsis_id')]


def run_game(game, *, output_dir, snapshots=SNAPS, ratings_engine=RATINGS_ENGINE,
             prior_dir=PRIOR, raw_dir=Path(RAW), runtime_root=BRANCH,
             week12_inputs=I, playbook_inputs=PB, engine_root=Path('/root/gridiron-physics'),
             weekly_roster=None, db_path=None, preflight_only=False):
    snap_path = snapshots / f'{game}.json'
    snap = json.loads(snap_path.read_text())
    s = snap.get('pregame_snapshot', snap)
    cutoff = datetime.fromisoformat(s['as_of'].replace('Z', '+00:00'))
    week = int(s['schedule']['week'])
    season = int(s['schedule']['season'])
    gen_path = output_dir / 'ratings-gen' / f'{game}.json'
    gen_path.parent.mkdir(parents=True, exist_ok=True)
    prior, prior_evidence = {}, {}
    for f in sorted(prior_dir.glob('ratings-*.json')):
        payload = json.loads(f.read_text())
        meta = payload.get('meta') or {}
        if (meta.get('season') not in (None, season)
                or (meta.get('through_week') is not None and int(meta['through_week']) >= week)
                or (meta.get('cutoff_utc') and datetime.fromisoformat(meta['cutoff_utc'].replace('Z', '+00:00')) > cutoff)):
            raise ValueError('prior_rating_source_after_cutoff_or_wrong_season:' + str(f))
        source = {'path': str(f), 'sha256': sha(f), 'through_week': meta.get('through_week'),
                  'cutoff_utc': meta.get('cutoff_utc'), 'game_id': meta.get('game_id')}
        for v in payload['players'].values():
            if v.get('gsis') and v['gsis'] not in prior:
                prior[v['gsis']] = v
                prior_evidence[v['gsis']] = source
    need = [g for g in dict.fromkeys(eligible(snap)) if g not in prior]
    if need:
        cmd = [PY, str(RATINGS_TOOL), '--snapshot', str(snap_path), '--raw-dir', str(raw_dir),
               '--ratings-engine', str(ratings_engine), '--output', str(gen_path)]
        if weekly_roster is not None:
            cmd.extend(['--weekly-roster', str(weekly_roster)])
        for gsis in need:
            cmd.extend(['--only-gsis', gsis])
        gen_log = gen_path.with_suffix('.tool.log')
        with gen_log.open('x') as fh:
            rc = subprocess.run(cmd, timeout=1200, stdout=fh, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            return {'game': game, 'status': 'blocked_ratings_tool', 'log': str(gen_log)}
    gen = json.loads(gen_path.read_text()) if need else {'meta': {}, 'players': {}}
    gen_by = {v['gsis']: v for v in gen['players'].values()}
    if len(gen_by) != len(gen['players']) or set(gen_by) != set(need):
        raise ValueError('generated_rating_coverage_mismatch:' + game)
    players, missing, profile_sources = {}, [], {}
    for g in dict.fromkeys(eligible(snap)):
        if g in prior:
            players[g] = prior[g]
            profile_sources[g] = {'kind': 'reused_prior_profile', **prior_evidence[g]}
        elif g in gen_by:
            players[g] = gen_by[g]
            profile_sources[g] = {'kind': 'new_profile', 'path': str(gen_path),
                                  'sha256': sha(gen_path), 'source_hashes': gen['meta'].get('source_hashes')}
        else:
            missing.append(g)
    if missing:
        return {'game': game, 'status': 'blocked_ratings', 'missing_gsis': missing}
    meta = dict(gen['meta'])
    meta.update({'schema': 'gridiron-player-ratings-provenance-v1',
                 'rating_source_class': 'estimated', 'evidence_source_class': 'nfl_derived',
                 'game_id': game, 'season': season, 'cutoff_utc': s['as_of'],
                 'roster_snapshot_sha256': sha(snap_path), 'through_week': week - 1,
                 'through_week_semantics': 'maximum allowed production week; individual reused profiles retain original cutoff',
                 'built_from': 'prior profiles unchanged; generate only missing GSIS profiles',
                 'profile_sources': profile_sources})
    rating_path = output_dir / 'ratings' / f'{game}.json'
    rating_path.parent.mkdir(parents=True, exist_ok=True)
    with rating_path.open('x') as target:
        target.write(json.dumps({'meta': meta, 'players': players}, indent=1, sort_keys=True) + '\n')
    PF = sha(week12_inputs / 'participation-field-v4.json')
    SC = sha(week12_inputs / 'participation-snap-counts-2026-preweek12.json')
    out = output_dir / f'{game}.json'
    log = output_dir / f'{game}.log'
    cmd = [PY, 'scripts/nfl_sequence/simulate_autonomous_gridiron.py', '--snapshot', str(snap_path), '--game-id', game,
           '--participation-field', str(week12_inputs / 'participation-field-v4.json'), '--participation-sha256', PF,
           '--participation-snap-counts', str(week12_inputs / 'participation-snap-counts-2026-preweek12.json'),
           '--participation-snap-counts-sha256', SC, '--playbook-dir', str(playbook_inputs / 'playbooks'),
           '--playbook-manifest', str(playbook_inputs / 'playbook-manifest.json'),
           '--engine-root', str(engine_root),
           '--rating-profile', str(rating_path), '--seed', '300001', '--games', '1', '--output', str(out)]
    if db_path is not None:
        cmd.extend(['--db', str(db_path)])
    if preflight_only:
        cmd.append('--preflight-only')
    with log.open('x') as fh:
        rc = subprocess.run(cmd, cwd=runtime_root, stdout=fh, stderr=subprocess.STDOUT, timeout=1800).returncode
    result = json.loads(out.read_text()) if out.exists() else {}
    ok = rc == 0 and (result.get('status') == 'ready_for_smoke' if preflight_only
                      else result.get('accepted') is True)
    status = ('ready_for_smoke' if preflight_only else 'ok') if ok else f'failed_rc{rc}'
    return {'game': game, 'status': status, 'log': str(log), 'output': str(out)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', action='append', choices=GAMES, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--snapshot-dir', type=Path, default=SNAPS)
    parser.add_argument('--ratings-engine', type=Path, default=RATINGS_ENGINE)
    parser.add_argument('--prior-dir', type=Path, default=PRIOR)
    parser.add_argument('--raw-dir', type=Path, default=Path(RAW))
    parser.add_argument('--runtime-root', type=Path, default=BRANCH)
    parser.add_argument('--week12-inputs-dir', type=Path, default=I)
    parser.add_argument('--playbook-inputs-dir', type=Path, default=PB)
    parser.add_argument('--engine-root', type=Path, default=Path('/root/gridiron-physics'))
    parser.add_argument('--weekly-roster', type=Path)
    parser.add_argument('--db', type=Path)
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    results = []
    for game in dict.fromkeys(args.game):
        t0 = time.time()
        try:
            result = run_game(game, output_dir=args.output_dir, snapshots=args.snapshot_dir,
                              ratings_engine=args.ratings_engine, prior_dir=args.prior_dir,
                              raw_dir=args.raw_dir, runtime_root=args.runtime_root,
                              week12_inputs=args.week12_inputs_dir,
                              playbook_inputs=args.playbook_inputs_dir, engine_root=args.engine_root,
                              weekly_roster=args.weekly_roster, db_path=args.db, preflight_only=args.preflight_only)
        except Exception as exc:
            result = {'game': game, 'status': 'blocked', 'error': f'{type(exc).__name__}: {exc}'}
        result['seconds'] = round(time.time() - t0)
        results.append(result)
        print(json.dumps(result), flush=True)
    with (args.output_dir / 'summary.json').open('x') as target:
        target.write(json.dumps(results, indent=1) + '\n')
    return int(any(r['status'] not in ('ok', 'ready_for_smoke') for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
