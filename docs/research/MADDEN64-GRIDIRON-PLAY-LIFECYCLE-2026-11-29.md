# Madden 64 / Gridiron play lifecycle: measured baseline
2026-11-29 (Central). Research only. No gameplay or production pin changes.

## Objective and controls
Build a Madden-style game, using NFL statistics to guide intentional design differences, not as compulsory athletic-time targets. First distinguish compute speed, live-world time, displayed game-clock consumption, and per-opportunity efficiency. Do not independently accelerate QB, receivers, defenders or ball flight before a coupled play comparison. No outcome quotas.

Madden control: USA Rev 0, BizHawk/Mupen, archived Seattle–Green Bay CPU exhibition; [existing 25-game audit](MADDEN64-25-GAME-VALIDATION-AND-AI-INVESTIGATION-2026-11-26.md), data/code revision 9c9ee1ff656f065d035067e3252d92420fe0f6a4. NFL guide: 1997 aggregate reference from that audit, not the same play cohort. Gridiron: experimental unified physical QB action engine 0fb220068564f9397a96ea330df5d5eb43b6624f, actual CI run [46334397834](https://github.com/micahp/gridiron-physics/actions/runs/46334397834), artifact 15339327035, 640 attempt rows (384 explicit unified research and 256 ordinary split); do not confuse this pin with the production engine, latest branch, or full game. Read [binding evaluation methodology](https://github.com/micahp/gridiron-physics/blob/f66cd1c8/docs/research/FOOTBALL-EVALUATION-METHODOLOGY-2026-11-29.md).

## Newly measured archive cadence pilot
Six games (first two seed-index filenames in each 3/5/10-min setting, q3-s9, q3-s10, q5-s9, q5-s10, q10-s9, q10-s10) from additional-25-data/*.candidate-plays.json: 604 candidate records. Compare consecutive original records only when period and candidate drive team match, both have exactly one trigger and are unambiguous, next down equals prior down + 1, game clock nonincreasing, frame strictly increasing. Keep raw event labels. Classify prior type 3 with same-team type 4 as completion, with type 7 as interception, otherwise no recorded completion; type 8 sack, type 9 rush. 351 included pairs; 247 other adjacent pairs excluded. This intentionally excludes first-down resets, possession/period transitions and ambiguous events; not a representative census of all snaps.

| Prior candidate | N | Clock delta mean / median / p10–p90 (s) | Frame delta mean / median / p10–p90 |
|---|---:|---|---|
| All | 351 | 13.40 / 8 / 3–26 | 1283.18 / 1228 / 989–1576 |
| Pass, no completion recorded | 151 | 4.62 / 4 / 3–6 | 1275.17 / 1234 / 1062–1445 |
| Completion | 67 | 19.63 / 21 / 5–27 | 1245.46 / 1163 / 897–1562 |
| Rush | 115 | 20.09 / 22 / 4–27 | 1284.13 / 1222 / 857–1677 |
| Sack | 18 | 21.17 / 21 / 4–27 | 1484.67 / 1382 / 1014–2125 |

Quantiles use sorted floor((n-1)*q). These are event-preparation callback-to-callback frame and displayed clock intervals, not snap-to-snap, physical duration or measured wall time. Outcome-sensitive game-clock consumption is visible; cause of pace remains unproven. Earlier archive pooled opportunities/60 elapsed clock min 234.63 vs 127.58 per scheduled NFL game, points 46.26 vs 41.49, yards/opportunity 3.03 vs 4.94. Different overtime denominator and single matchup; no general Madden tuning claim.

## Newly measured Gridiron lifecycle
Read actual attempts.jsonl and all 16 seed-zero slant-flat full fixtures from the CI artifact. Times are simulation seconds relative to snap; medians (p10–p90) from observed events, missing events not imputed.

| Measure | Slant-flat | Inside zone | RPO |
|---|---:|---:|---:|
| Attempts | 128 | 128 | 128 |
| Snap receipt | .158 | .117 | .158 |
| Handoff | — | .442 (128) | 1.008 (96) |
| Throw | .817 (128) | — | 1.933 (32) |
| Catch | 1.733 (116) | — | 2.787 (30) |
| Whistle | 4.533 (2.317–6.617) | 4.042 (1.692–6.808) | 3.783 (1.742–6.725) |
| Mean gain, all attempts | 18.265 | 13.493 | 5.981 |
| Median throw-to-catch (caught only) | .917 | — | .854 |
| Median catch-to-whistle (caught only) | 2.996 | — | 2.325 |

All 128 slant-flat release times identical (.8166667); all 128 inside-zone exchange times identical (.4416667); RPO reads all 1.0083, all 32 releases 1.9333. Fixed fixture profiles may explain this; not proof of a hard-coded release or a timing defect. Slant-flat terminals: 109 tackle, 12 incomplete, 5 OOB, 2 TD; inside zone 123 tackle, 5 TD; RPO 123 tackle, 2 incomplete, 2 OOB, 1 TD.

The 16 seed-zero slant-flat traces (4 shells x 2 field directions x 2 play sides) all select WR2 at .500, first WR2 break .750, release .817; 14 catches by WR3, two WR2. Logged pressure cue 4.5 yd in every trace, not necessarily geometric nearest defender. This is a target/actual possessor distinction, not inherently a wrong catch. In the full 128 panel, 64 direction pairs matched on shell/side/seed differ in gain by mean absolute 12.77 yd; 62 differ by >.01 yd, 14 terminal types differ, field +1 mean 19.88 vs -1 16.65. Different absolute LOS and random branching can affect outcomes; check exact mirrored initial state and RNG before labeling an orientation bug. Do not tune completion rate to hide it.

Source inspection at 0fb22006: [passing.js:810–859](https://github.com/micahp/gridiron-physics/blob/0fb22006/engine/autonomous/passing.js#L810-L859) estimates aim from delivered receiver position and velocity; local readiness checks observed forward movement and release geometry. [963–1058](https://github.com/micahp/gridiron-physics/blob/0fb22006/engine/autonomous/passing.js#L963-L1058) chooses a usable option and starts action; [1118–1166](https://github.com/micahp/gridiron-physics/blob/0fb22006/engine/autonomous/passing.js#L1118-L1166) freezes selected target/aim until physical release and enumerates eligible catch contacts; [1969–1996](https://github.com/micahp/gridiron-physics/blob/0fb22006/engine/autonomous/passing.js#L1969-L1996) allows receivers to adjust to perceived airborne ball. These are candidate mechanisms for the observed timing and cross-target catches, not proven causal attribution. No need for an anatomical throwing redesign to investigate them.

## Comparison coverage / next gate
Madden archive does not record actual snap, QB release, route geometry, player trajectories, pressure or catch contacts. Existing source-derived hook candidates and controlled replay plan are in the 25-game report; use them before inventing another emulator harness. The authorized ROM, BizHawk executable and pre-snap save states are not present in the analysis environment, so no new emulator session was executed. NFL play-level tracking is also unavailable here. Gridiron attempt/trace artifact was analyzed, not rerun. A same-concept three-system timing or geometry equivalence claim is unsupported. Do not equate 25-game aggregate compensation with physical acceleration.

Minimum next runtime experiment on the existing emulator host: verify overlay loaded and PC hit, capture one passing and one rushing play from a known pre-snap state, record call IDs, snap, ball/actor positions and frame timing, role/command, release or exchange, first possession/contact, whistle, displayed game-clock debit and next snap; verify field units, frame-to-game-tick mapping and replays before expanding. Use the existing driver.lua/hook_probe.lua, pinned source and the previously proposed three controlled pass traces. Reuse Gridiron trace exporter, match actual diagram/coverage when identifiable; if no equivalent slant-flat, choose a mutually executable simple concept and label mismatch. For Gridiron isolate the same fixed release and cross-target behavior by controlled changes in coverage and protection and compare mirrored coordinate traces. NFL tracking guides feasibility and tradeoffs, not pass/fail targets. Compare game-clock policy and computational execution separately before changing live-world mechanics. Stop if simpler shared timing and existing mechanics produce the intended gameplay; no new speed multiplier selected.
