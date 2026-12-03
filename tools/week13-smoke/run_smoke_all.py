"""One-seed V1 Complete smoke for every Week 13 matchup, sequential.

Per game: generate ratings only for eligible players that the Week 12 profiles do not cover (tool on the Week 12 raw
data), merge with the Week 12 profiles, then run the direct V1 Complete smoke. Week 12 profiles are never regenerated.
"""
import glob, json, subprocess, sys, time
from pathlib import Path

W13 = Path('/root/runs/week-13')
SNAPS = W13 / 'official-current-20261202-r22'
PRIOR = Path('/root/lp-data/prior-week12-inputs')
RAW = '/root/runs/week-12/automated-slc-2026-11-29/final-batch-r3/v1-complete-inputs/raw'
RATINGS_TOOL = '/root/runs/week-12/automated-slc-2026-11-29/final-batch-r3/v1-complete-inputs/ratings-tool/ratings_from_frozen_roster.py'
PY = '/root/envs/lp-py312/bin/python'
BRANCH = Path('/root/lp-v1-complete-runtime')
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


def run_game(game):
    snap_path = SNAPS / f'{game}.json'
    snap = json.loads(snap_path.read_text())
    gen_path = W13 / 'ratings-gen' / f'{game}.json'
    gen_path.parent.mkdir(parents=True, exist_ok=True)
    prior = {}
    for f in sorted(PRIOR.glob('ratings-*.json')):
        for v in json.loads(f.read_text())['players'].values():
            if v.get('gsis'):
                prior.setdefault(v['gsis'], v)
    need = [g for g in dict.fromkeys(eligible(snap)) if g not in prior]
    if need and not gen_path.exists():
        cmd = [PY, RATINGS_TOOL, '--snapshot', str(snap_path), '--raw-dir', RAW, '--output', str(gen_path)]
        gen_log = W13 / 'ratings-gen' / f'{game}.tool.log'
        with gen_log.open('w') as fh:
            rc = subprocess.run(cmd, timeout=1200, stdout=fh, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            return {'game': game, 'status': 'blocked_ratings_tool', 'log': str(gen_log)}
    gen = json.loads(gen_path.read_text()) if gen_path.exists() else {'meta': {}, 'players': {}}
    gen_by = {v['gsis']: v for v in gen['players'].values()}
    players, missing = {}, []
    for g in dict.fromkeys(eligible(snap)):
        if g in prior:
            players[str(prior[g]['id'])] = prior[g]
        elif g in gen_by:
            players[str(gen_by[g]['id'])] = gen_by[g]
        else:
            missing.append(g)
    meta = dict(gen['meta'])
    meta['built_from'] = 'week12 profiles for covered eligible players; generated from week12 raw data for the rest'
    rating_path = W13 / 'ratings' / f'{game}.json'
    rating_path.parent.mkdir(parents=True, exist_ok=True)
    rating_path.write_text(json.dumps({'meta': meta, 'players': players}, indent=1, sort_keys=True) + '\n')
    if missing:
        return {'game': game, 'status': 'blocked_ratings', 'missing_gsis': missing}
    PF, SC = sha(I / 'participation-field-v4.json'), sha(I / 'participation-snap-counts-2026-preweek12.json')
    out = OUT / f'{game}.json'
    log = OUT / f'{game}.log'
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = [PY, 'scripts/nfl_sequence/simulate_autonomous_gridiron.py', '--snapshot', str(snap_path), '--game-id', game,
           '--participation-field', str(I / 'participation-field-v4.json'), '--participation-sha256', PF,
           '--participation-snap-counts', str(I / 'participation-snap-counts-2026-preweek12.json'),
           '--participation-snap-counts-sha256', SC, '--playbook-dir', str(PB / 'playbooks'),
           '--playbook-manifest', str(PB / 'playbook-manifest.json'), '--engine-root', '/root/gridiron-physics',
           '--rating-profile', str(rating_path), '--seed', '300001', '--games', '1', '--output', str(out)]
    with log.open('w') as fh:
        rc = subprocess.run(cmd, cwd=BRANCH, stdout=fh, stderr=subprocess.STDOUT, timeout=1800).returncode
    return {'game': game, 'status': 'ok' if rc == 0 else f'failed_rc{rc}', 'log': str(log)}


if __name__ == '__main__':
    results = []
    for game in GAMES:
        if (OUT / f'{game}.json').exists():
            print(json.dumps({'game': game, 'status': 'ok_previous'}), flush=True)
            continue
        t0 = time.time()
        r = run_game(game)
        r['seconds'] = round(time.time() - t0)
        results.append(r)
        print(json.dumps(r), flush=True)
    (OUT / 'summary.json').write_text(json.dumps(results, indent=1) + '\n')
    print('DONE', flush=True)
