"""Explosive-pass rate (yards >= 20) for the soft_weights method, from a harness log.

Per call: base rate on the full pool (base weights), weighted rate under final_weights, and the
change. Per condition: the base-weight rate on the matching rows minus the full-pool base rate.
Usage: analyze_soft.py LOG.jsonl
"""
import json
import sys
from collections import defaultdict

EXPLOSIVE = 20


def weighted_rate(weights, yards):
    total = sum(weights)
    if total <= 0:
        return None
    hit = sum(w for w, y in zip(weights, yards) if y is not None and y >= EXPLOSIVE)
    return hit / total


def mean(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


base_rates, final_rates, diffs = [], [], []
effects = defaultdict(list)
calls = 0
for line in open(sys.argv[1]):
    rec = json.loads(line)
    if rec.get('method') != 'soft':
        continue
    calls += 1
    yards, base, final = rec['yards'], rec['base_weights'], rec['final_weights']
    b = weighted_rate(base, yards)
    f = weighted_rate(final, yards)
    if b is None or f is None:
        continue
    base_rates.append(b)
    final_rates.append(f)
    diffs.append(f - b)
    for name, idx in rec['match'].items():
        if not idx or len(idx) == len(yards):
            continue
        r = weighted_rate([base[i] for i in idx], [yards[i] for i in idx])
        if r is not None:
            effects[name].append(r - b)

out = {'calls': calls,
       'base_explosive_rate_mean': mean(base_rates),
       'weighted_explosive_rate_mean': mean(final_rates),
       'weighted_minus_base_mean': mean(diffs),
       'single_condition_minus_base': {k: {'n': len(v), 'mean': mean(v)} for k, v in sorted(effects.items(), key=lambda kv: -len(kv[1]))}}
print(json.dumps(out, indent=1))
