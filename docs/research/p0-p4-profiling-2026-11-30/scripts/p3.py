import json, sys, time, resource
RT = "/root/runs/week-12/inputs/v1-complete-portable-runtime"
sys.path.insert(0, RT)
t_import = time.perf_counter()
import simulate_portable_pack as sp
t_import = time.perf_counter() - t_import
timers = {"import": t_import}
orig_load = sp.load_pack
def timed_load(*a, **k):
    t = time.perf_counter(); r = orig_load(*a, **k); timers["load_pack"] = time.perf_counter() - t; return r
sp.load_pack = timed_load
orig_seed = sp._run_seed
def timed_seed(*a, **k):
    t = time.perf_counter(); r = orig_seed(*a, **k); timers["simulate_one_seed"] = timers.get("simulate_one_seed", 0) + time.perf_counter() - t; return r
sp._run_seed = timed_seed
argv = ["--model", "v1.5", "--game", "2026_11_IND_HOU", "--snapshot", "/root/runs/week-11/snapshots/rerun-2026-11-22/2026_11_IND_HOU.json",
        "--pack", "/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack",
        "--pack-sha256", "727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8", "--games", "1", "--seed-start", "300001",
        "--out", sys.argv[1] + "/results.json", "--records-out", sys.argv[1] + "/records.jsonl"]
t0 = time.perf_counter()
rc = sp.main(argv)
timers["total_main"] = time.perf_counter() - t0
timers["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
timers["serialize_validate_other"] = timers["total_main"] - timers["load_pack"] - timers["simulate_one_seed"]
print(json.dumps({k: round(v, 2) for k, v in timers.items()}, indent=1))
