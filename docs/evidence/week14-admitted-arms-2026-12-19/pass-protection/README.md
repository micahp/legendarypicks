# Pass protection audit: six Week 14 arms against real NFL tracking (2026-12-20)

## Question

Which pass-protection mechanics are unrealistic, before any more coefficients change?
No new simulations. Only the tracked games already saved.

## Inputs

| Arm | Engine commit | Executor and plays |
|---|---|---|
| Old main, split | 79af4837ca87d6108dc4268afc3ee55f20aa587f | split, ordinary placement |
| Current main, split | c7c20056363d4637bd8f594980a157253d558652 | split, ordinary placement |
| Current main, unified fixed | c7c20056363d4637bd8f594980a157253d558652 | unified, exact placement, fixed plays |
| Current main, unified pass | c7c20056363d4637bd8f594980a157253d558652 | unified, exact, `expanded_pass_policy` |
| Current main, unified pass and run | c7c20056363d4637bd8f594980a157253d558652 | unified, exact, pass and run policies |
| Dev, unified | 31635ea2216d9f61b6fd2982f5e9081eb83351fd | unified, exact placement, fixed plays |

LP code: 3ac0f638 plus `gridiron_bridge.py`, `autonomous_game.py` and `simulate_autonomous_gridiron.py`
from 1533a5ee. Launcher: `../launcher/runner_arms.py`.

- **Simulated:** the 60 tracked games of the local quick run, 10 Week 14 games x 6 arms, seed 300001
  (the same seed and the same results as the fast-host full run). 6,722 dropback snaps.
  Every simulated pass snap uses one call: shotgun, nickel over, cover 1, a 4-man rush
  (two edges, two tackles), 5 linemen plus a TE or RB.
- **Real:** Big Data Bowl 2025 tracking, 2022 weeks 1 to 3, every dropback. 3,537 snaps.
  "Matched" = shotgun with exactly 4 initial pass rushers (1,632 snaps).
- Both sides use the same geometry at 10 Hz (simulated frames are 30 Hz, downsampled). Time 0 is the snap.

Full tables: [TABLES.md](TABLES.md). Compact per-player, per-snap rows: `data/`. Scripts: `passpro_extract.py`, `passpro_compare.py`.

## Findings

### 1. The QB throws at 1.0 second on every snap

| | Time to throw or sack (median, middle half) |
|---|---|
| All six arms | 0.9 to 1.0 s (0.9 to 1.0) |
| Real, matched | 2.7 s (2.2 to 3.3) |

There is almost no spread. Protection is almost never tested before the ball is out, so pressure is
0% to 9% of snaps (real 30%). This must be read before any protection number below: most simulated
protection happens after the throw.

### 2. Rushers line up too close to the blockers

| | Blocker to nearest rusher at snap, yd |
|---|---|
| All six arms | 1.15 to 1.29 (middle half 0.68 to 1.29) |
| Real, matched | 2.18 (1.91 to 2.57) |

Simulated defensive linemen start about 0.9 yd closer. Some start 0.68 yd away, inside the engine's
own contact floor (below).

### 3. Contact is chest to chest, not arm's length

Over the first second, the simulated gap settles at a hard floor of 0.76 yd and stays there.
Real gaps close more slowly and stay wider: median 1.31 yd at 1.0 s, 10th percentile 0.80 yd
(`gap_probe.py`). Real blocks are at arm's length. Simulated blocks are a body collision.

### 4. Unified arms: rushers are across the line at once, and many are unblocked

| | Rusher depth past line at 0.5 s | at 1.0 s | Unblocked rushers |
|---|---|---|---|
| Split arms | -0.43 to -0.25 yd | 0.16 to 0.47 yd | 0% |
| Unified arms | +0.27 yd | 1.02 to 1.04 yd | 18% to 23% |
| Real, matched | -0.53 yd | 0.73 yd | 11% |

Unified rushers are already past the line at 0.5 s (real rushers are still behind it), and one in five is never engaged.
Their upper range runs away: the 75th percentile is 5.7 yd past the line at 1.5 s in the fixed-play arms (real 3.2).
Split arms have the opposite problem: no rusher is ever free.

### 5. Split arms: linemen barely give ground, and rushers stall

| | Linemen pushed back by 2.0 s | Rusher distance to QB at 1.0 s | at 2.0 s |
|---|---|---|---|
| Split arms | 1.36 to 1.71 yd | 7.5 to 7.6 yd | 6.5 to 6.7 yd |
| Unified arms | 2.35 to 2.48 yd | 6.5 yd | 5.4 to 5.6 yd |
| Real, matched | 3.11 yd | 5.9 yd | 5.0 yd |

In every arm the rushers move away from the QB between 0.5 and 1.0 s (the drop outruns the rush).
Real rushers close on the QB the whole time. "Pushed back" includes the blocker's own pass set, on both sides.

## Provisional (depends on the contact rule)

Snap to first contact, block length, time to disengage and the unblocked share use one rule: centers
within 1.0 yd. Because simulated contact is chest to chest (0.76 yd) and real contact is at arm's
length (about 1.1 to 1.3 yd), this rule marks many real blocks late or missing, and some simulated
pairs as engaged at the snap. Read these columns in TABLES.md as direction only. The next step is a
contact rule based on closing speed (the gap stops shrinking), applied to both sides.

## What this does not show

- Only one defensive call and one front are simulated. No blitz, stunt or 3-man rush.
- Real data is 2022 weeks 1 to 3. The simulated games are 2026 Week 14 rosters.
- BDB tracking has no contact events. Simulated contact events (`block_engage`, `shed`) are kept in
  `data/sim-players.csv.gz` as `ev_first_engage` and `ev_shed_t` for cross-checks.
- Ten games per arm. The fast host has 15 per arm if more are needed.
