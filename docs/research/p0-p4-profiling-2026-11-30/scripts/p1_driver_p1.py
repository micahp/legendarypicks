"""P1 prototype: one pack load per process, then a shallow overlay of the loaded reference per game."""
import copy, json, sys, time, tempfile
from pathlib import Path
RT = Path("/root/runs/week-12/inputs/v1-complete-portable-runtime")
sys.path.insert(0, str(RT))
import portable_model_pack as pmp  # noqa: E402
import simulate_portable_pack as sim  # noqa: E402
PACK = "/root/runs/week-11/inputs/models/portable-models-2026-11-21-pr51/v1.5-ind-hou-overtime.slcpack"
PACK_SHA = "727820b921ce79e4bcb3e168a3586cca16513715da87d3380e95a298cd7a17c8"
COMMIT = "2eab8a89efffad23c00a1d451ac80e856579ac5a"
LOADS, _pristine = [], {}
real_load = pmp.load_pack
def overlay_load_pack(path, *, expected_sha256, expected_code_commit, engine_dir=None):
    key = (path, expected_sha256, expected_code_commit)
    if key not in _pristine:
        t0 = time.time()
        _pristine[key] = real_load(path, expected_sha256=expected_sha256, expected_code_commit=expected_code_commit, engine_dir=engine_dir)
        LOADS.append(round(time.time() - t0, 1))
    reference, snapshot, manifest, config = _pristine[key]
    overlay = copy.copy(reference)
    if getattr(reference, "contextual_sampler", None) is not None:
        overlay.contextual_sampler = copy.copy(reference.contextual_sampler)
    return overlay, copy.deepcopy(snapshot), copy.deepcopy(manifest), copy.deepcopy(config)
sim.load_pack = overlay_load_pack
PERSIST = tempfile.mkdtemp(prefix="p1-engine-")
class _Persist:
    def __init__(self, *a, **k): pass
    def __enter__(self): return PERSIST
    def __exit__(self, *e): return False
sim.tempfile.TemporaryDirectory = _Persist
if __name__ == "__main__":
    out_dir, seed = Path(sys.argv[1]), sys.argv[2]
    out_dir.mkdir(parents=True, exist_ok=True)
    timings = []
    for index, pair in enumerate(sys.argv[3:]):
        game, snap = pair.split("=")
        t0 = time.time()
        out = out_dir / f"{index:02d}_{game}.json"
        sim.main(["--model", "v1.5", "--game", game, "--snapshot", snap, "--pack", PACK, "--pack-sha256", PACK_SHA,
                  "--games", "1", "--seed-start", seed, "--with-player-lines", "--out", str(out)])
        timings.append({"index": index, "game": game, "wall_s": round(time.time() - t0, 1)})
    (out_dir / "timings.json").write_text(json.dumps({"loads_s": LOADS, "games": timings}, indent=1) + "\n")
    print("LOADS", LOADS, "GAMES", timings, flush=True)
