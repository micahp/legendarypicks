"""Fixed-context conditioning harness.

Runs the batch simulator from a pinned runtime tree, and wraps the row-conditioning functions so each
call logs its candidate pool (outcome yards, base weights, per-condition match sets) plus what the
method returned. No change to selection: the wrapped functions return exactly what the originals return.
Usage: launch.py RUNTIME_SCRIPTS_DIR LOG_JSONL -- <simulate_pregame_batch args>
"""
import json
import sys

scripts_dir, log_path = sys.argv[1], sys.argv[2]
args = sys.argv[sys.argv.index('--') + 1:]
sys.path.insert(0, scripts_dir)

import slc_row_conditioning as rc  # noqa: E402

log = open(log_path, 'w')
state = {'call': 0}


def write(record):
    log.write(json.dumps(record, separators=(',', ':')) + '\n')


def row_yards(sample):
    value = sample[1].get('yards_gained')
    return None if value is None else float(value)


def describe_pool(rows, conditions):
    match = {}
    for name, predicate in conditions:
        match[name] = [i for i, row in enumerate(rows) if predicate(row)]
    return match


_orig_sa = rc.support_aware
_orig_soft = rc.soft_weights


def logged_support_aware(rows, conditions, base_weights, **kwargs):
    selected, audit = _orig_sa(rows, conditions, base_weights, **kwargs)
    state['call'] += 1
    chosen = {id(r) for r in selected}
    write({'method': 'support_aware', 'call': state['call'],
           'yards': [row_yards(r) for r in rows], 'base_weights': [float(w) for w in base_weights],
           'match': describe_pool(rows, conditions),
           'chosen': [i for i, r in enumerate(rows) if id(r) in chosen],
           'retained': audit['optional_conditions_retained'], 'requested': audit['optional_conditions_requested']})
    return selected, audit


def logged_soft(rows, conditions, base_weights, **kwargs):
    final, audit = _orig_soft(rows, conditions, base_weights, **kwargs)
    state['call'] += 1
    write({'method': 'soft', 'call': state['call'],
           'yards': [row_yards(r) for r in rows], 'base_weights': [float(w) for w in base_weights],
           'match': describe_pool(rows, conditions), 'final_weights': [float(w) for w in final],
           'weighted': [c['condition'] for c in audit['optional_conditions_weighted']]})
    return final, audit


rc.support_aware = logged_support_aware
rc.soft_weights = logged_soft

import simulate_pregame_batch as batch  # noqa: E402

sys.argv = ['simulate_pregame_batch.py'] + args
try:
    batch.main(args)
finally:
    log.close()
