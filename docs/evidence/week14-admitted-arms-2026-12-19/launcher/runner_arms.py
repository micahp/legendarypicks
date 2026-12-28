"""Week 14 games on one named arm: one engine revision, one executor, one policy set. Fixed seeds.

Replaces the Week 14 runner's engine pin and gate overrides. Every arm goes through LP's own
admission: ordinary split arms name their commit in research_commits (admitted only on that path),
unified arms pass unified_engine_commit (LP's unified check, unchanged).
"""
import argparse, gzip, hashlib, json, sys, time, traceback
from pathlib import Path
from types import SimpleNamespace

R = Path(__file__).resolve().parent
LP = R / 'lp'
V1 = LP / 'scripts/nfl_sequence/models/v1_complete'
sys.path[:0] = [str(V1 / 'scripts/nfl_sequence'), str(V1), str(V1 / 'backend'), str(LP), str(LP / 'backend')]
import simulate_autonomous_gridiron as sim
import gridiron_bridge, e2_reference

OLD_MAIN = '79af4837ca87d6108dc4268afc3ee55f20aa587f'
CURRENT_MAIN = 'c7c20056363d4637bd8f594980a157253d558652'
CURRENT_DEV = '31635ea'  # full SHA resolved below from the dev checkout

ARMS = {
    # name: engine commit, split admission list, unified commit, exact placement, pass policy, run policy
    'old-main-split':             dict(engine=OLD_MAIN,     research=(OLD_MAIN,),     unified=None,    exact=False, pass_=False, run=False),
    'current-main-split':         dict(engine=CURRENT_MAIN, research=(CURRENT_MAIN,), unified=None,    exact=False, pass_=False, run=False),
    'current-main-unified-fixed': dict(engine=CURRENT_MAIN, research=(),              unified=CURRENT_MAIN, exact=True, pass_=False, run=False),
    'current-main-unified-pass':  dict(engine=CURRENT_MAIN, research=(),              unified=CURRENT_MAIN, exact=True, pass_=True,  run=False),
    'current-main-unified-both':  dict(engine=CURRENT_MAIN, research=(),              unified=CURRENT_MAIN, exact=True, pass_=True,  run=True),
    'dev-unified':                dict(engine=CURRENT_DEV,  research=(),              unified=CURRENT_DEV, exact=True, pass_=False, run=False),
}

ap = argparse.ArgumentParser()
ap.add_argument('--arm', required=True, choices=sorted(ARMS))
ap.add_argument('--games', nargs='*')
ap.add_argument('--seeds', type=int, default=10)
ap.add_argument('--seed-start', type=int, default=300001)
ap.add_argument('--out', default=str(R / 'out'))
a = ap.parse_args()
arm = ARMS[a.arm]

engine_root = next(p for p in (R / 'engines').iterdir() if p.name.startswith(arm['engine'][:7]))
if arm['unified']:
    unified_commit = next(p.name for p in (R / 'engines').iterdir() if p.name.startswith(arm['unified'][:7]))
else:
    unified_commit = None

I = R / 'inputs'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FIELD = I / 'participation-field-v4.json'
SNAPS = I / 'participation-snap-counts-2026-through-week13.json'
PB = I
DB = str(I / 'slim.db')
_load, _cache = e2_reference.load, {}
def load_once(*args, **kwargs):
    key = (args, tuple(sorted(kwargs.items())))
    if key not in _cache:
        _cache[key] = _load(*args, **kwargs)
    return _cache[key]
e2_reference.load = load_once
sim.runtime_provenance_block = lambda args, reference, execution_args, commit: {
    'engine_commit': commit, 'model_code_commit': (LP / 'COMMIT').read_text().strip(),
    'python': sys.version.split()[0]}

sim.write_output = lambda path, payload: None  # the game record is written once, below
out = Path(a.out) / a.arm
out.mkdir(parents=True, exist_ok=True)
rows = out / 'rows.jsonl'
games = a.games or sorted(p.stem for p in (I / 'snapshots').glob('*.json'))
for game in games:
    todo = [s for s in range(a.seed_start, a.seed_start + a.seeds) if not (out / f'{game}-{s}.json.gz').exists()]
    if not todo:
        continue
    args = SimpleNamespace(
        snapshot=I / 'snapshots' / f'{game}.json', game_id=game, participation_field=FIELD,
        participation_sha256=sha(FIELD), participation_snap_counts=str(SNAPS),
        participation_snap_counts_sha256=sha(SNAPS), participation_entry_current=True,
        playbook_dir=PB / 'playbooks', playbook_manifest=PB / 'playbook-manifest.json',
        engine_root=engine_root, rating_profile=I / 'ratings' / f'{game}.json', db=DB,
        paired_randomness=False, allow_unverified_snapshot=False,
        exact_legal_placement=arm['exact'], research_play_policy=False,
        expanded_pass_policy=arm['pass_'], expanded_run_policy=arm['run'],
        unified_engine_commit=unified_commit, research_commits=arm['research'], ordinary_exact_placement=False)
    try:
        snapshot, reference, excluded, execution_args = sim.prepare(args)
    except Exception as exc:
        with rows.open('a') as f:
            f.write(json.dumps({'game': game, 'seed': None, 'error': f'prepare: {type(exc).__name__}: {exc}'[:2000]}) + '\n')
        print(game, 'PREPARE FAILED', type(exc).__name__, str(exc)[:300], flush=True)
        continue
    for seed in todo:
        path = out / f'{game}-{seed}.json'
        path.unlink(missing_ok=True)
        t = time.monotonic()
        row = {'arm': a.arm, 'game': game, 'seed': seed, 'engine': engine_root.name, 'reference': reference.model_inputs}
        try:
            p = sim.simulate_one(args, snapshot, reference, excluded, execution_args, seed, path)
            row.update(accepted=p['accepted'], summary=p['summary'], validation_error=p['validation_error'])
            record = p['record']
            if seed == a.seed_start:  # full record for one seed per cell; every seed is reproducible
                with gzip.open(out / f'{game}-{seed}.full.json.gz', 'wt', compresslevel=4) as dst:
                    json.dump(p, dst, separators=(',', ':'))
            record.pop('pregame_snapshot', None)
            for play in [x for d in record['drives'] for x in d['plays']]:
                play.pop('autonomous_execution', None)
                play.pop('participants', None)
            with gzip.open(str(path) + '.gz', 'wt', compresslevel=6) as dst:
                json.dump(p, dst, separators=(',', ':'))
        except Exception as exc:
            row.update(accepted=False, error=f'{type(exc).__name__}: {exc}'[:2000], trace=traceback.format_exc()[-1500:])
        row['seconds'] = round(time.monotonic() - t, 1)
        with rows.open('a') as f:
            f.write(json.dumps(row, sort_keys=True, default=str) + '\n')
        s = row.get('summary') or {}
        print(a.arm, game, seed, 'ok' if row['accepted'] else 'NOT-ACCEPTED', s.get('away_points'), s.get('home_points'),
              row['seconds'], row.get('error', '')[:200], flush=True)
print('DONE', a.arm, flush=True)
