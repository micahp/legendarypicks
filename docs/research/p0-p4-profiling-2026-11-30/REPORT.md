# P0–P4 profiling of the V1.5 pack (2026-11-30)

## Question

Where does the time and memory go when a portable pack runs one game, and which of the P0–P4 changes would pay off?

## Setup

- Pack: `v1.5-ind-hou-overtime.slcpack`, ABI 3.12, model commit `2eab8a89`, sha256 `727820b9…`.
- Interpreter: CPython 3.12.13 in `/root/envs/lp-py312` on the fast host. Lock sha256 `81355592…`. NumPy 2.4.4, pandas 3.1.1, SciPy 1.17.1, PyArrow 26.0.1, scikit-learn 1.8.0.
- Runtime: `v1-complete-portable-runtime/simulate_portable_pack.py`, sha256 `b0b612b1…`.
- Seed 300001, one game per run. Games: 2026_11_IND_HOU and 2026_11_ARI_KC (snapshots with the streak wrapper).

## Results

**P3, stage times (unprofiled, `results/p3_stdout.json`)**

| Stage | Seconds | Share |
|---|---|---|
| Import | 0.45 | 0.3% |
| Pack load (`load_pack`) | 126.2 | 86% |
| Simulate one seed | 5.2 | 3.5% |
| Serialize, validate, other | 15.0 | 10% |
| Total | 146.4 | |

Peak RSS 1,767 MB.

**Profile (cProfile, inflated about 4×, `scripts/run-profile.sh`).** The pack load is 530 of 563 s. Inside the load, the tagged-JSON reader makes about 225 million `_peek` calls and 32 million `raw_decode` calls. Simulation is 7.5 s. Serialization is 10.7 s.

**P2, fork sharing (`results/p2_fork.json`).** After the load, two forked children share 1,495 MB with the parent. Each child has about 1 MB of private memory. Measured while the children were idle. Copy-on-write growth during a simulation was not measured.

**P0 and P1, reuse across games (`results/p1_*`).** Three games (A, B, A) through one process with overlays: one load of 105 s, game walls 121.4, 11.8 and 11.7 s, total about 145 s. The same three games with one process per game: 125, 121 and 125 s, total about 371 s. All three outputs are identical to the cold route, with `as_of_utc` removed.

**P4, faster decoder (prototype, `scripts/p4_scratch_*`).** A regex whitespace skip and fewer peek calls keep the reference hash identical (`22d9a584…`). The load takes 132.6 s, against 108.8 s for the current reader. The prototype is slower and is not adopted.

## Validation

- The P1 outputs match the cold route for all three games.
- The P4 prototype reproduces the reference hash that the manifest pins.
- The P2 and P3 numbers come from one run each.

## What this does not show

- Parallel workers, memory growth across overlays, and runs longer than three games.
- Copy-on-write growth during a simulation (P2).
- Why each overlay game costs about 12 s, where one seed simulates in about 5 s. Not explained yet.
- A faster decoder. The per-token change was slower. A bulk parser for numeric arrays is the next candidate and is not built.
- Live launcher behaviour. The P0 change was not made. It needs approval.

## Next steps

1. Explain the about 12 s overlay overhead per game.
2. Measure copy-on-write growth with a child that simulates.
3. Prototype bulk parsing of numeric arrays in scratch, with the same reference-hash check.
4. P0 launcher change, only with approval.
