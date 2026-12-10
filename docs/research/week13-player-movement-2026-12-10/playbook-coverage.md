# Gridiron playbook movement evaluation

## Scope and coverage

This is a team neutral evaluation of executable assignment examples in Gridiron's native autonomous play executor. It covers all three passing diagrams, the V1 `flat_first` progression variant, and the one bundled rushing diagram.

| Family | Executable calls discovered | Executed | Blocked | Retained runs |
|---|---:|---:|---:|---:|
| Passing | 4 | 4 | 0 | 4 |
| Rushing | 1 | 10 | 0 | 10 |

Every execution completed, recorded all 22 assignments, reconciled its result, and contains 30 Hz player/ball frames plus native player samples. The 14 replays contain 1,266 frames, 27,852 player samples, and 2,383 timestamped events. The engine emitted no physical warnings. Inspection of the retained native measurements still exposed a recurring engagement collision defect below.

The [interactive viewer](index.html#playbook-evaluation) is part of the existing Week 13 movement viewer. It shows the assignment diagram beside the executed movement, offers individual player and football focus, trails, slow playback, pause, frame stepping, and synchronized side-by-side selection of the ten run seeds. The complete result records are in `replays/pass-*.json` and `replays/run-inside-zone-seed-*.json`.

## Calls and runtime

The pass calls are `slant_flat`, `flat_first`, `curls`, and `four_verticals`. Gridiron's assignment library directly defines the first, third, and fourth. The LP V1 bridge supports `flat_first` by cloning the slant-flat diagram and changing the QB order to WR3, WR2, WR1, RB. It is counted as a distinct progression call, with that implementation detail recorded here.

The run call is `inside_zone`, with the library's right-side assignments. Ten seeds, 6000 through 6009, vary only the seed. Formation, lineups, assignments, defense, field position, and default player/physics parameters are held fixed. Passing seeds 7100 through 7103 use the same settings, with the play's diagram and seed as the variables.

The roster has generic `OFFENSE` and `DEFENSE` labels and role IDs. Player profiles provide empty rating overrides and no physical overrides, so the engine defaults apply. No ratings, outcome probabilities, acceleration settings, or calibration parameters were changed. The run uses `simulateAutonomousPlay` from Gridiron checkout commit `a535995d141dbe6334543b505d402971be24f491`. LP source branch commit at generation was `c6ec0d6bf87ad69bd75c89f33e83bce10827219e`. The LP bridge still pins Gridiron commit `2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19`. These direct native executor results therefore document the available checkout, not a claim that the newer checkout is integrated into the pinned LP bridge. The full call payloads, seeds, hashes, and paths are in `playbook-evaluation-manifest.json`.

## Passing evidence

All four calls snap, enter a dropback, run their routes, release a throw, and resolve to a whistle. Across the four single-seed demonstrations:

| Call | QB target | Throw time | Catch | Result |
|---|---|---:|---|---|
| slant_flat | WR2 | 1.292 s | No | Incomplete, 0 yd |
| flat_first | WR3 | 1.042 s | Yes, 1.908 s | Tackle after fumble recovery, 28.329 yd credited |
| curls | RB | 2.042 s | No | Incomplete, 0 yd |
| four_verticals | TE | 1.792 s | Yes, 2.958 s | Tackle, 40.193 yd |

The target changes with the declared progression. `slant_flat` chooses the first read, WR2. `flat_first` changes the read order and chooses WR3. `curls` advances to the check-release RB. `four_verticals` progresses to the TE. These show that the authored progression reaches different eligible targets in these seeds. One run per call does not establish decision quality across coverage or seed variation.

The per-play analysis lists every offensive assignment at throw time. Blocking assignments are receiver-ineligible. The RB check route remains ineligible until its protection release. A route player engaged at throw time is excluded. Other route assignments are marked eligible, with the selected target identified. For eligible but unselected receivers, the native event stream does not expose the QB's per-candidate utility score, so the reason is bounded to the declared progression/read-utility policy rather than a fabricated per-player explanation.

The two catches show ball acquisition and post-catch movement. In the flat-first result, WR3 catches, fumbles on contact, and WR2 recovers. The terminal carrier and credited yards reflect the recovery play. The event trace records the throw, catch, fumble, recovery, return, and tackle. The incomplete slant-flat and curls results end without a receiver catch. The records preserve throw flight time, target separation, route breaks, and post-release events for visual inspection.

## Rushing evidence

All ten inside-zone attempts end in a tackle. Nine finish behind the line, one gains 3.015 yards, the median is -0.475 yards, and the mean is -0.362 yards for this fixed generic setup. These are descriptive outcomes for the ten declared seeds, not a target distribution.

All ten receive the handoff at 0.442 s. The positive attempt, seed 6005, lasts 3.100 s and records 13 block engagements before the tackle. The -2 yard seed 6001 is tackled at 0.983 s after D.LDT sheds O.LG at 0.517 s. Across the other negative runs, the first recorded shed ranges from 0.858 s to 1.892 s, and one negative run has no shed event before its tackle. Defensive shedding therefore explains at least one early loss, but it does not explain every negative result. Event and frame records show lane reads, engagement and release, shedding, pursuit, and tackle timing for each seed.

This sample points to a recurring short-run outcome under the selected generic default setup. It does not isolate a single cause across all negative attempts. The same output includes distinct lane reads and contact timing, while several yards-gained results cluster tightly near -0.47 yards. That clustering deserves investigation as a possible interaction between terminal contact resolution and progress measurement. The present ten seeds do not establish whether the cluster comes from tackle positioning, runner state, or yardage credit.

## Recurring physics defect

All ten run seeds show the same O.WR1 and D.LCB centers only 0.070 yards apart at 0.933 s. The native sample says the two are engaged with each other. Their authored default body radii are 0.302 m and 0.303 m, so their centers should remain at least 0.662 yards apart before any extra contact spacing. The measured centers penetrate that distance by about 0.592 yards. Across the 14 executions, the role-radius comparison flags 2,661 player-pair frame samples below the modeled body radii.

This aligns with the engine implementation. `engine/world.js` applies a spring force toward an engagement rest distance, while `World.collide()` skips collision correction for a player pair when they are engaged. That permits a blocking engagement to compress the two player centers deeply through one another. The minimum persists across all ten fixed-input run seeds and is visible in their movement trails and native `engaged_with` samples. This is a recurring contact-resolution defect in the tested executor configuration.

The run seed 6008 also records a sharp post-contact velocity change for O.WR3. Between 2.533 s and 2.567 s, native velocity changes from (-2.449, 7.235) to (-3.718, -1.597) yards/s while heading changes only from 1.716 to 1.673 radians. The prior 2.533 s event records a hit by D.SS at 7.899 m/s closing speed and impulse 402.522. The sampled acceleration is 267.707 yd/s², or 244.8 m/s². This is a severe contact impulse signature and should be inspected alongside the overlapping engagement. The sample alone does not establish whether the reported impulse, the position correction, or their interaction causes it.

## Movement and contact checks

Each raw replay retains every native timestamped event and every 30 Hz player/football frame. Native player samples carry position, heading, velocity components, speed, possession, assignment, decision, target, and engagement state. `playbook-analysis.json` records per-player peak speed, peak acceleration and its velocity transition, largest turn, closest player pair, modeled body-overlap samples, assignment coverage, reconciliation, and engine physical warnings. Compact ball frames retain position, height, and orientation angles. The full traces support checking abrupt direction changes, contact sequences, ball acquisition, and overlap directly in the viewer and JSON.

These records are generated simulations, not observed NFL tracking data. The engine warning list is empty for all 14 executions, even though native measurements show deep overlap during blocking engagement and a large post-hit acceleration. The warning list therefore did not flag these observed conditions. The body-overlap comparison uses the executor's authored archetype radii and compact frame positions. It is a geometry check, not a full body simulation. The unusually large acceleration is one sampled contact and needs further diagnosis before attributing it to one mechanism.

## Playbook inventory limits

The selected CIN and TB `gridiron.playbook.v1` files are team-season statistical profiles. The engine documentation says their candidate combinations do not establish literal calls, routes, blocks, or complete alignments. The previous [named-profile inventory](playbook-inventory.json) enumerates 18 Cincinnati pass combinations and 21 Tampa run combinations and gives the exact missing assignments for those specific entries. This team-neutral run did not map those statistical combinations onto example diagrams.

The executable coverage here is exhaustive for the bundled passing diagrams plus the V1 flat-first progression variant and the bundled inside-zone diagram. It does not cover every possible custom assignment allowed by the schema, defensive coverage variants, fronts, or formation variants. No full-game simulation, extra model variant, new PR, or calibration change was made.
