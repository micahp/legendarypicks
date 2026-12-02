"""Fixed-context explosive-probability analysis of one harness log.

For each logged conditioning call, the pool is the same for every comparison. Explosive = yards gained >= 20.
Weights are the base row weights. Per condition: the explosive rate on the matching subset of the pool,
minus the rate on the full pool. Support-aware: the rate on the rows that method kept. Intersection:
the rate on rows matching every requested condition.
Usage: analyze.py LOG.jsonl
"""
import json
import sys
from collections import defaultdict

EXPLOSIVE = 20


def rate(indices, yards, weights):
    total = sum(weights[i] for i in indices)
    if total <= 0:
        return None
    return sum(weights[i] for i in indices if yards[i] is not None and yards[i] >= EXPLOSIVE) / total


effects = defaultdict(list)
base_rates = []
kept_minus_base = []
intersect_minus_base = []
calls = 0
for line in open(sys.argv[1]):
    rec = json.loads(line)
    if rec['method'] != 'support_aware':
        continue
    calls += 1
    yards, weights = rec['yards'], rec['base_weights']
    everything = list(range(len(yards)))
    base = rate(everything, yards, weights)
    if base is None:
        continue
    base_rates.append(base)
    for name, idx in rec['match'].items():
        if not idx or len(idx) == len(yards):
            continue
        r = rate(idx, yards, weights)
        if r is not None:
            effects[name].append(r - base)
    kept = rate(rec['chosen'], yards, weights) if rec['chosen'] else None
    if kept is not None:
        kept_minus_base.append(kept - base)
    common = set(everything)
    for name, idx in rec['match'].items():
        common &= set(idx)
    if common:
        r = rate(sorted(common), yards, weights)
        if r is not None:
            intersect_minus_base.append(r - base)

def mean(xs):
    return sum(xs) / len(xs) if xs else None

out = {'calls': calls, 'base_explosive_rate_mean': round(mean(base_rates), 4) if base_rates else None,
       'support_aware_kept_minus_base': {'n': len(kept_minus_base), 'mean': round(mean(kept_minus_base), 4) if kept_minus_base else None},
       'all_conditions_intersection_minus_base': {'n': len(intersect_minus_base), 'mean': round(mean(intersect_minus_base), 4) if intersect_minus_base else None},
       'single_condition_minus_base': {k: {'n': len(v), 'mean': round(mean(v), 4)} for k, v in sorted(effects.items(), key=lambda kv: -len(kv[1]))}}
print(json.dumps(out, indent=1))
