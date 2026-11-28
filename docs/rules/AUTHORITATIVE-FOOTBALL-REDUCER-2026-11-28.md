# Authoritative football state and reducer contract (research) — 2026-11-28

This is the migration design for the existing LP reducer, not a new independent simulation engine. Read the 2026 rule reference and Gridiron spatial-facts counterpart. The previous engine pin and CEG v2 integer wire remain frozen.

## State and ownership

- Gridiron physical state is absolute metres and within-step time. Physical sensors produce contact, crossings, control and other facts, not legal awards. A within-play adjudicator uses football rules and emits a typed ruling with exact legal placement in a named frame, possession, terminal reason, clock facts and attribution. An AI cannot consume referee-only facts.
- LP possession state: offense and defense, down, exact distance to the attacked goal (strictly between 0 and 100), exact distance to gain, derived line to gain = yardline minus to_go. Change possession transforms yardline once, new series min(10, yards to goal). A quarter change changes physical orientation via the existing team/period ledger, not this offense-relative coordinate.
- Full game lifecycle state also owns phase (pre-snap, live, dead, try pending, free-kick pending, intermission, final), period/clock, legal clock status, score, timeouts, current possession/series, team-direction ledger and pending enforcement/restart. A score/period terminal has no ordinary next snap; pending restart is explicit. Existing `game_state._Game` and event-expansion adapter are not yet consolidated into one typed lifecycle reducer.
- Rulings are inputs to a pure reducer; no RNG, data reads, AI, UI, or statistics projection. A failed guard rejects contradictory evidence, not a legal fractional spot. One authoritative state change per accepted ruling. Statistical whole-yard endpoints and sampling buckets must be derived separately, with independent reconciliation.

## Implemented first slice

`reducer.PossessionState`, `ScrimmageRuling`, `reduce_scrimmage_ruling`, `new_series`, `enforced_possession` formalize the existing down/series core. Ordinary legacy integer down outcomes now delegate to the same pure core after existing validation, and the game possession/kick restart paths use the same series constructor. Penalty enforcement converts to the exact legal state before the old explicit compatibility gate. Exact fractional half-distance can continue through subsequent legal rulings in this core. It is NOT yet accepted by the running whole-game pipeline. No rounding, no weakening the legacy v2 check. CEG play-2/3 records, bridge LOS int conversion, statistical callers and checker must migrate together before enabling exact state end-to-end.

## Gates for next slice

1. Version exact legal-placement and ruling transport (frame, before/after, ordered physical evidence; keep old statistical yards separate); audit every integer cast, sampling key, kick geometry, down/distance, serializer and checker. Preserve frozen contract bytes and legacy tests.
2. Migrate actual full-game autonomous play adapter, call builder and checker to consume precise legal spots, not integer gain. Include penalty replay/no-play, half-distance repeated near goal, exact line-to-gain, turnover, and score/no score on a sub-yard spot.
3. Consolidate legal phase and lifecycle transitions across kickoff, try, overtime, clock/timeout and penalty. Distinguish facts and rulings, not a flat event-type switch that guesses context. Use real engine-to-reducer fixture and full games on the candidate version. The reported DEN–PIT seed 300016 remains unverified and blocked in the frozen runtime until this integration.
4. Require independent game/state/stat reconciliation and no regression in the frozen controls. No between-play learning or exact historical player trajectories; no new simulation complexity without evidence.


## Phase 3/4 continuation — exact candidate, not frozen runtime

The opt-in `--exact-legal-placement` launch selects the isolated Gridiron candidate. CEG 4 exact scrimmage and extended envelopes retain exact before/dead/restart placement plus the frozen V2/V3 statistical and role shell. The existing penalty adapter handles exact DPI, and the same possession reducer controls retained-ball downs. Kick returns, misses, touchbacks, OOB awards, interceptions, and recovered fumbles have explicit exact placement transport; rounded fields remain statistical. Independent drive checks inspect the exact record; full-game lifecycle and complete independent reconciliation remain phases 5–6. The frozen production pin and CEG 2/3 are unchanged.

Do not claim all NFL fouls or full physical contact semantics: pylon and grounded body parts, fumbles leaving the field without recovery, ambiguous impetus/momentum, and combined foul/turnover sequences are not fully represented. Complete-game acceptance and calibration remain unverified; no candidate seed batch has been run.

### Follow-up integration (November 28)
The exact research CLI selects a separate engine revision, and exact runs are labeled research even with verified snapshots. The underlying run/pass scenario validators now accept strict interior sub-yard spots only when the exact wire explicitly opts in. The box-score red-zone boundary compares the actual numeric spot, not a truncated integer. Frozen production engine pin remains unchanged. The exact candidate also distinguishes retreat across the offense's own goal from a dead ball there; interception momentum and unresolved loose-ball impetus are not inferred from coordinates alone.

### Phase 4 follow-up — scoped officiating

- Engine `aa3e9db263c3d80e76ece056ef1450a2c5dc8c91` adjudicates a snap-offense loose fumble crossing the field boundary before a recovery attempt. The physical exit and legal award are distinct; no player recovery is fabricated. CEG `ceg-play-4-loose-fumble` transports this ruling to the existing possession reducer and independent drive checker. Team statistics do not infer a recovery from that award. Both directions, retained and lost possession cases are covered by focused fixtures.
- LP `d2a0cf9f92e09f1c502ba00fe5ef029d600d8c64` applies single pre-acquisition defensive pass interference to exact turnover outcomes, with explicit accepted/declined disposition and removal of voided scoring/possession/statistical flags. This is not a general multi-foul adjudicator.
- Phase 4 is not complete. Physical support contacts and pylon geometry cannot be inferred from the planar-disc player model; original momentum and new impetus after possession changes require additional physical evidence. Fourth-down, after-warning and try teammate fumble-recovery restrictions, defensive loose-fumble exits and other combined fouls still need implementation. See NFL 2026 Rule 8-7 and Rule 11-5. Do not substitute invented support contacts or a fixed five-yard momentum cutoff.
- No full-game batch, calibration, or production pin change. CI success is component/regression evidence, not complete-game certification.

### Phase 5 — live lifecycle candidate

`game_lifecycle.py` defines immutable game lifecycle and restart obligations, score/try transitions, measured live/down clock, timeouts, period advancement and overtime opportunity ledger. Existing E1 exact calls consume the clock ruling before the next snap; `_Game` consumes accepted possession/clock outcomes without reapplying yardage, charges score before its try, stamps each drive before the next kickoff, and dispatches only the pending restart. Frozen historical and legacy autonomous paths remain unchanged. Normal half starts remain governed by the coin toss ledger. Rule basis: NFL 2026 Rules 4-8, 11, 16. Accepted live DPI at expiry is an authored always-extend choice; other extension choices and penalty timing remain unsupported, as do play-clock/wall-clock timing and rare Rule 16 multi-possession-in-a-down cases. Do not mark phase 5 accepted until exact integration fixtures and independent game reconciliation pass.
