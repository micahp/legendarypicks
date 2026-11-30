import json, sys, tempfile, time
RT_DIR = sys.argv[1]; MODE = sys.argv[2]; OUT = sys.argv[3]; SCR = sys.argv[4]
sys.path.insert(0, SCR)  # scratch copy of portable_model_pack.py (identical to runtime) and fast_reader.py
import portable_model_pack as pmp
if MODE == "fast":
    import fast_reader
    fast_reader.ModelPackError = pmp.ModelPackError
    fast_reader.install(pmp)
PACK = "/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack"
eng = tempfile.mkdtemp(prefix="p4-engine-")
t = time.perf_counter()
ref, snap, manifest, config = pmp.load_pack(PACK, expected_sha256="727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8",
                                            expected_code_commit="2eab8a89efffad23c00a1d451ac80e856579ac5a", engine_dir=eng)
secs = time.perf_counter() - t
ref_sha = pmp._reference_sha(ref)
json.dump({"mode": MODE, "load_seconds": round(secs, 2), "reference_sha": ref_sha,
           "manifest_reference_sha": manifest.get("reference_sha256")}, open(OUT, "w"), indent=1)
print(MODE, round(secs, 2), ref_sha == manifest.get("reference_sha256"))
