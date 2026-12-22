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

Full tables: [TABLES.md](TABLES.md). Compact per-player, per-snap rows: `data/`. Scripts: `passpro_extract.py`, `passpro_compare.py`,
and for the contact rule `dump_pairs.py` then `contact_threshold.py`. `gap_probe.py` is the nearest-rusher probe behind the
withdrawn arm's-length claim (finding 3); kept for the record.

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

### 3. Blocked pairs start the play already in contact

*Corrected 2026-12-20.* The first version said real blocks are at arm's length (about 1.1 to 1.3 yd).
That was wrong: it measured each blocker's nearest rusher, which includes rushers he never blocked.
Measured on labeled pairs only (who blocked whom, below), contact distance is the same on both sides:

| Labeled blocker-rusher pairs | Gap at snap, yd | Closest gap, yd |
|---|---|---|
| Split arms | 1.34 (0.68 to 1.68) | 0.76 |
| Unified arms | 0.68 to 1.00 (54% at 0.68 or less) | 0.68 to 0.71 |
| Real, all dropbacks | 2.45 (1.97 to 3.23), none within 1.0 | 0.72 (0.57 to 0.89) |

Real pairs close from about 2.5 yd over the first 1 to 1.5 s. Unified pairs start at the distance
real pairs reach only at their closest point, so there is no closing phase. The simulated gap also
never goes below 0.76 yd after the snap; real pairs go to 0.57 yd or less a quarter of the time.

### 4. Unified arms: rushers are across the line at once, and the left edge is never blocked

| | Rusher depth past line at 0.5 s | at 1.0 s | Unblocked rushers (label) |
|---|---|---|---|
| Split arms | -0.43 to -0.25 yd | 0.16 to 0.47 yd | 0.5% to 1.3% |
| Unified arms | +0.27 yd | 1.02 to 1.04 yd | 19% to 24% |
| Real, matched | -0.53 yd | 0.73 yd | 4% |

Unified rushers are already past the line at 0.5 s (real rushers are still behind it).
Their upper range runs away: the 75th percentile is 5.7 yd past the line at 1.5 s in the fixed-play arms (real 3.2).

Every unblocked rusher in every arm is the left edge (LEDGE), apart from 3 snaps. In the unified
fixed-play arms the LEDGE is unblocked on 94% to 95% of snaps, and on 74% to 75% with the varied
policies. So unified snaps have exactly one free rusher, almost always, and it is always the same
one. Real matched snaps: 84% have no free rusher, 15% have one. This is a protection assignment
problem, not a contact effect. The cause in the engine has not been traced yet.

### 5. Split arms: linemen barely give ground, and rushers stall

| | Linemen pushed back by 2.0 s | Rusher distance to QB at 1.0 s | at 2.0 s |
|---|---|---|---|
| Split arms | 1.36 to 1.71 yd | 7.5 to 7.6 yd | 6.5 to 6.7 yd |
| Unified arms | 2.35 to 2.48 yd | 6.5 yd | 5.4 to 5.6 yd |
| Real, matched | 3.11 yd | 5.9 yd | 5.0 yd |

In every arm the rushers move away from the QB between 0.5 and 1.0 s (the drop outruns the rush).
Real rushers close on the QB the whole time. "Pushed back" includes the blocker's own pass set, on both sides.

## Contact rule (changed 2026-12-20)

**Old rule:** a rusher was blocked if any blocker's center came within 1.0 yd before the throw.
Checked against the labels, it was wrong about half the time in the sim (pair precision 0.46 to
0.51: rushers passing near a second lineman), and it called 11% of real matched rushers unblocked
when the labels say 4%.

**New rule:**
- **Who blocked whom** comes from labels, over the whole play, on both sides: engine `block_engage`
  events (sim) and BDB `blockedPlayerNFLId1-3` (real; 23 of 19,380 real labels name a non-rusher).
- **When** is geometry, on labeled pairs only: contact starts at the first frame with centers within
  1.0 yd and ends after more than 0.2 s outside it.
- A "gap stops shrinking" rule was tried first (`calib` grid, not kept). It found only 36% to 43% of
  the unified engine's own blocks, because unified pairs have no closing phase (finding 3). Rejected.
- Old-rule unblocked is kept as `unblocked_geom` for comparison.

**Still limited, read as direction only:**
- Real snap to 1.0 yd is 1.3 s (1.4 s matched), but 1.1 s at 1.25 yd and 0.9 s at 1.5 yd, and 15%
  of real labeled pairs never reach 1.0 yd. First hand contact is earlier than 1.0 yd shows.
- Real engaged pairs sit around 0.89 yd, so the 1.0 yd line splits some real blocks and shortens
  real block length (real 1.2 s against unified 2.0 s).
- Simulated snap to contact is 0.0 s in unified because pairs line up within 1.0 yd. The engine's
  own engage event comes at about 0.24 s (split 0.54 to 0.61 s).
- About a fifth to a quarter of unified pairs start at exactly 1.00 yd, so any share "within 1.0 yd
  at the snap" depends on rounding. TABLES.md shows the gap itself instead.

Checked by independent code from the raw files (dev-unified, unified pass, current main split and
real week 1): every headline number matched to rounding.

## What this does not show

- Only one defensive call and one front are simulated. No blitz, stunt or 3-man rush.
- Real data is 2022 weeks 1 to 3. The simulated games are 2026 Week 14 rosters.
- BDB tracking has no contact times, only who blocked whom. Simulated engine times are kept in
  `data/sim-players.csv.gz` as `ev_first_engage`, `ev_shed_t` and `ev_block_dur` for cross-checks.
- Sim labels are engine events. Real labels are an annotator's call. They mean close to the same
  thing (98% of real labeled pairs come within 1.25 yd before the throw), but not exactly.
- Ten games per arm. The fast host has 15 per arm if more are needed.
