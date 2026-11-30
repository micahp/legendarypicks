import json, sys
def core(path):
    d = json.load(open(path)); d.pop("as_of_utc", None); return d
def diff(x, y, path=""):
    if type(x) != type(y): return [f"{path}: type"]
    if isinstance(x, dict):
        out = []
        for k in sorted(set(x) | set(y)):
            out += [f"{path}.{k}: missing"] if (k not in x or k not in y) else diff(x[k], y[k], f"{path}.{k}")
        return out
    if isinstance(x, list):
        if len(x) != len(y): return [f"{path}: length"]
        out = []
        for i, (p, q) in enumerate(zip(x, y)): out += diff(p, q, f"{path}[{i}]")
        return out
    return [] if x == y else [f"{path}: {x!r} vs {y!r}"]
d = diff(core(sys.argv[1]), core(sys.argv[2]))
print(sys.argv[1].split('/')[-1], "vs", sys.argv[2].split('/')[-1], "IDENTICAL" if not d else f"{len(d)} differences")
for line in d[:5]: print("  ", line[:160])
