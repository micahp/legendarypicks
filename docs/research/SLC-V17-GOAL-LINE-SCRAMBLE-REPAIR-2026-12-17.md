# V1.7 goal-line scramble support repair

Candidate source base: `60980da1224c035cc2f9d631db2de262c92f0451` (v1.7-reconciled).
The Week 14 blocked-seed report on LP dev describes five repeatable stops on second
or third down, 0.25 or 0.5 yards from the opponent goal line:
`no_supported_outcome_for_intent:run:(down, '1-3', '1-9')`.

## Mechanism and scope

The pre-event QB decision intentionally turns a called dropback into a QB scramble.
The old scramble-specific support filter rejected a historical 1-yard clean run
when the live spot was 0.25 or 0.5 yards from goal. The drive's existing boundary
credit function already translates that source gain to the exact distance to goal;
the reducer then awards a touchdown. Use that same credit calculation at the
scramble support filter for a normal run crossing the opponent goal line. Keep the
original source row and raw gain and retain raw support limits, the own goal-line
restriction, and turnover/recovery geometry checks. On the exact-cell path, select
only from the scramble rows that passed the support filter when choosing the final
row; do not reopen the unfiltered cell after choosing the event.

No changes to model inputs, penalty proposal/enforcement, RNG stream definitions,
support minimums, frozen registry identities, or prior benchmark outputs. The
change can alter outcomes of previously completed seeds near the goal line.

## Verification

- Before the repair: eight synthetic drive cases (second/third down x quarter/half
  yard x exact-cell/backoff) all returned the reported blocker.
- After: all eight complete as clean rushing touchdowns; raw gain 1, exact
  credited gain 0.25 or 0.5, source rows unchanged. The filter rejects cross-goal
  turnovers and gains beyond the existing raw bound.
- A 100-draw synthetic exact-cell regression verifies a rejected row sharing the
  selected event type cannot reenter the final draw.
- Synthetic SQLite materialized-support lookup and the runtime index return the
  same scoring scramble support at the fractional spot.
- 135 tests pass across test_slc_blocker_resolution, test_penalty_fractional_state,
  test_slc_materialized_history, test_penalty_goal_line_fumble,
  test_penalty_v17_failure_repairs, test_e1_transitions, and test_slc_playcall.

## Admission remains pending

The original exported packs and matchup data were not available locally. Build a
new candidate pack from this source using the identical cutoff-safe inputs,
configuration and penalty artifacts; retain provenance. Replay ATL-CLE 300054,
BUF-GB 300059, HOU-WAS 300098, LA-SF 300054 and 300089. Verify the actual support
counts before/after filters, game validity, scoring/participant attribution,
and compare the repaired pack across the full original matched seed set before
any promotion. Do not mix repaired seeds into the original grading table.
This candidate is not an approved repin or prediction performance result.

## Dev integration

The candidate source is `c112ef24da219b25d62a91f57d94ffc216066aad`. The separated
source lineage diverged from the current coordinator; the integration merge
retains that commit as a parent but does not restore its obsolete root layout.
The dev model folder registers the explicit ID `v1.7-goal-line-repaired` for pack
build/simulate and source install/prepare/run. It is not in the default eight-model
campaign. Prepare and compile it with the original cutoff-safe inputs, then
select the explicit candidate ID for the replay. Do not relabel an old pack or
prepared input manifest; the model and source hashes must match.

Coordinator contract checks: 33 registry and source-execution tests passed
with only the runtime environment admission function mocked in the test harness
because this scratch interpreter and installed packages do not match the
repository's exact lock. Production/runtime admission code is unchanged. No
actual package compilation, full-game replay or parity is claimed.
