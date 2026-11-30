# P0-P4 profiling, v1.5 pack, one seed (2026-11-30)

Pack: v1.5-ind-hou-overtime.slcpack (ABI 3.12, commit 2eab8a89). Game 2026_11_IND_HOU, seed 300001. Canonical Python 3.12.13 on the fast host.

## P3: stage times (unprofiled)
- import: 0.45 s
- load_pack: 126.2 s (86% of total)
- simulate one seed: 5.2 s (3.5%)
- serialize, validate, other: 15.0 s (10%)
- total: 146.4 s, peak RSS 1767 MB

## Profile (cProfile, inflated about 4x)
- load_pack: 530 of 563 s. The custom tagged-JSON reader (_peek 225M calls, _take 64M, _skip_ws 115M, _scalar 32M) is the cost.
- simulation: 7.5 s. Serialization (json encoder): 10.7 s.

## P2: fork sharing (after load, children idle)
- Parent after load: RSS 1531 MB, Private_Dirty 1497 MB.
- Each child: Shared_Dirty 1495 MB, Private_Dirty 1 MB, PSS 501 and 558 MB.
- Not measured: copy-on-write growth while a child runs a simulation.

## P0 and P1
- Load cost is paid once per process. Loading once per model instead of once per game saves about 126 s per extra game. The launcher change needs your approval.

## P4 candidate
- Replace the per-token Python reader for typed JSON with a faster decoder that gives identical decoded state. The reader is the cost. Plain json.loads was above 3.9 GB before. Prototype next, verify identical state hash.

## P1: overlay reuse across matchups (v1.5 pack, canonical 3.12.13, seed 300001)
- Games in order: 2026_11_IND_HOU, 2026_11_ARI_KC, 2026_11_IND_HOU (A, B, A).
- Overlay route: one pack load (105 s) in one process. Game walls 121.4, 11.8, 11.7 s. Total about 145 s.
- Cold route: one process per game, each loads the pack. Walls 125, 121, 125 s. Total about 371 s.
- Outputs: IDENTICAL to the cold route for all three games (compare.py, as_of_utc removed). The two IND_HOU results in the overlay run are identical.
- Per-game overhead with overlays is about 12 s for one seed, against about 5 s simulation. Not yet explained.
- Not tested: parallel workers, memory growth across overlays, more than three games.

## P4 prototype (negative)
- Regex whitespace skip and fewer peek calls: reference hash matches (22d9a584...), but load 132.6 s versus 108.8 s baseline. Slower.
- Next step needs bulk parsing of numeric arrays, not per-token changes.
