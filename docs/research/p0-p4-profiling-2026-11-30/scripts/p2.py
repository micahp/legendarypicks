import json, os, sys, time, tempfile
RT = "/root/runs/week-12/inputs/v1-complete-portable-runtime"
sys.path.insert(0, RT)
import portable_model_pack as pmp
OUT = sys.argv[1]
PACK = "/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack"
def smaps(pid="self"):
    fields = {}
    with open(f"/proc/{pid}/smaps_rollup") as f:
        for line in f:
            k, _, v = line.partition(":")
            if k in ("Rss", "Pss", "Shared_Clean", "Shared_Dirty", "Private_Clean", "Private_Dirty"):
                fields[k] = int(v.split()[0]) // 1024
    return fields
eng = tempfile.mkdtemp(prefix="p2-engine-")
t = time.perf_counter()
ref, snap, manifest, config = pmp.load_pack(PACK, expected_sha256="727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8",
                                            expected_code_commit="2eab8a89efffad23c00a1d451ac80e856579ac5a", engine_dir=eng)
load_s = time.perf_counter() - t
result = {"load_seconds": round(load_s, 1), "parent_after_load": smaps()}
children = []
for i in range(2):
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        time.sleep(3)
        data = json.dumps(smaps()).encode()
        os.write(w, data); os.close(w); os._exit(0)
    os.close(w)
    children.append((pid, r))
for pid, r in children:
    data = b""
    while True:
        chunk = os.read(r, 65536)
        if not chunk: break
        data += chunk
    os.close(r); os.waitpid(pid, 0)
    children_stats = json.loads(data)
    result.setdefault("children", []).append(children_stats)
result["parent_after_children"] = smaps()
json.dump(result, open(OUT, "w"), indent=1)
print(json.dumps(result, indent=1))
