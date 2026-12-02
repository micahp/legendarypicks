# Week 13 KC at LA: conditioning harness and V1 Complete, 20 seeds

Run folder (fast host): `/root/runs/week-13/official-kc-la-2026-12-02/`
Seeds: 300001 to 300020 for every run. Both harness runs used the streak-on runtime trees.
Scripts and analysis outputs are in `harness-20-seeds/`. Raw logs are not committed (about 300 MB each).

## Run notes

- The first attempt of the support-aware harness and the V1 batch stopped when the fast host disk filled.
  Their partial output was removed and both were rerun from the start.
- The soft-conditioning harness ran after support-aware in one queue. Its analysis finished with exit code 0.

## Conditioning harness (fixed context)

`launch.py` wraps `slc_row_conditioning.support_aware` and `soft_weights`. Each conditioning call logs its
candidate pool (outcome yards, base weights, the rows each condition matches) and what the method returned.
The wrapper does not change selection.

Measure: an explosive play is a row with yards gained of 20 or more. Each number is the rate over one
conditioning call's candidate pool, averaged over calls. These are pool-level rates, not game outcomes.

| Method | Calls | Full-pool rate (base weights) | Method's rate | Change vs full pool |
|---|---|---|---|---|
| Support-aware, kept rows | 2,939 | 5.63% | kept rows | -1.74 points |
| Support-aware, all requested conditions together | 577 | | | -0.52 points |
| Soft weights | 2,999 | 5.37% | 5.03% (weighted) | -0.34 points |

Single-condition change vs full pool (base weights, mean over calls where the condition matches):

| Condition | Support-aware (calls, change) | Soft (calls, change) |
|---|---|---|
| decision_label:D | 1,559, +3.16 points | not in the printed table |
| decision_label:F | 2,599, +0.61 points | 2,651, +0.62 points |
| decision_label:J | 2,633, +0.51 points | 2,683, +0.63 points |
| decision_label:M | 2,663, +0.23 points | 2,717, +0.21 points |
| formation | 2,723, -0.10 points | 2,761, -0.07 points |

Reading: support-aware keeps fewer explosive rows than the full pool on average. Soft weighting moves the
same way, about a fifth as far. This analysis does not show which step causes the drop.
Decision label D is the largest single-condition effect in the support-aware table. The per-call counts differ
between methods, most likely because the runs diverge after the first different choice.

## V1 Complete, 20 games (autonomous route)

Route: `simulate_autonomous_gridiron.py`, game 2026_13_KC_LA, 20 games from seed 300001.
Inputs: unwrapped snapshot body, ratings bound to body sha `a4f59efd`, participation field `9aaf7e57`,
snap counts `b7dedafb` (through week 12), playbook manifest, engine-root export v2.

| Measure | Value |
|---|---|
| Games accepted | 20 of 20 |
| Valid full games | 20 of 20 |
| Status | complete_regulation or complete_overtime |
| Home points (mean) | 18.90 |
| Away points (mean) | 12.85 |
| Total points (mean) | 31.75 |
| Drives (mean) | 82.75 |
| Scrimmage plays (mean) | 306.6 |

Per-game rows are in `harness-20-seeds/v1-complete-20.aggregate.json`.

Not in this file:
- Play-level explosive rates for V1 Complete. The batch wrote per-game outputs; the extraction has not run.
- Frozen 20-seed play export. The run finished with exit code 0; its extraction has not run.
- CEG. Its cohort script does not export plays, so it is held.

## Known defects in run outputs (recorded earlier, not rechecked here)

- Sacks metric: `sack_rate` reads 1.0. Do not use it.
- `yards_per_attempt` is null in some outputs. Do not use it.

## Files

- `harness-20-seeds/support-aware-20.analysis.json`: support-aware pool rates and single-condition effects.
- `harness-20-seeds/soft-conditioning-20.analysis.json`: soft-weight pool rates and single-condition effects.
- `harness-20-seeds/v1-complete-20.aggregate.json`: V1 Complete per-game summary and means.
- `harness-20-seeds/launch.py`: the logging wrapper.
- `harness-20-seeds/analyze.py`: support-aware analysis.
- `harness-20-seeds/analyze_soft.py`: soft-weight analysis.
- `harness-20-seeds/v1_aggregate.py`: V1 per-game aggregate.
