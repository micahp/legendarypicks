# V1 Complete: direct execution or portable packs (2026-11-30)

Scope: a decision about the execution route. It does not build a pack compiler and does not change simulation mechanics.

## Two separate workstreams

- **Runtime consolidation** (this branch and `docs/PYTHON-RUNTIME.md`): one interpreter (CPython 3.12.13), one hashed lock, a preflight that refuses incompatible environments, and provenance in every run output. It applies to every route.
- **Portable-pack compatibility** (not started): a frozen, hash-pinned package that embeds the engine source and the reference, so a run can load it without the source tree. It is a packaging route for one model family. It is not required by runtime consolidation.

## What each route does

| Concern | Direct execution (`simulate_autonomous_gridiron.py`) | Portable pack (`simulate_portable_pack.py`) |
|---|---|---|
| Inputs | Snapshot, participation files, playbook manifest, Gridiron checkout, ratings file. Shared and immutable. | The same, but folded into one archive per model. |
| Disk | Inputs stored once and shared by every model and every run. | Each pack embeds the engine source and a reference payload of about 560 MB uncompressed. 13 V1 Complete packs exist. |
| Memory | Loads the snapshot and the engine for one run. | Loads the reference (measured earlier at about 2.7 GB RSS). Each pack load took 395 to 414 s on the box. |
| Speed | Not yet measured for V1 Complete (see Blocked). | Load cost is paid once per process. Per-seed simulation is about 5 s for the earlier model. |
| Reproducibility | Pins code commit, Gridiron commit, input hashes and Python in the output provenance. | Pins a pack hash and the source embedded in it. Immutable, but a new engine change needs a new pack. |
| Operations | One command, one checkout, the Gridiron and Node dependency. | Build gates, registry, ABI per pack, and a rebuild for every engine change. Three ABI generations exist already. |

## Assessment

- For V1 Complete, the portable pack adds a build step, a registry entry, a rebuild on every engine change, and an ABI tied to each pack. The pack has not yet produced a validated run for V1 Complete: the two 3.12 V1 Complete packs cannot load, and the 11 V1 Complete packs are 3.8.
- Direct execution pins the same inputs and commits, with fewer moving parts. Its open question is speed, which needs one measured run.
- Recommendation: keep direct execution as the V1 Complete route. One measured game takes 89 s on the direct route, with no pack load step. Keep portable packs as an optional route for model families that need a frozen artifact. Do not build a V1 Complete pack compiler until a measured reason exists.

## Measured run (2026-11-30)

Direct route, `simulate_autonomous_gridiron.py`, canonical Python 3.12.13, game `2026_12_KC_BUF`, seed 300001, one game.

- Result: `complete_regulation`, valid full game, accepted. KC 6, BUF 3, 80 drives, 303 scrimmage plays. Wall time 89 s.
- Inputs: snapshot `oracle-resolved-retrospective-2026-11-26.json` (file sha `15271af9…`, has a frozen roster resolution); participation field and snap counts (hashes `9aaf7e57…`, `9c99574d…`); playbook manifest `220af2a5…` (matches the bridge pin); ratings rebuilt for this snapshot with the batch's `ratings_from_frozen_roster.py` (sha `1c61cd1a…`).
- Engine: Gridiron `1cb375c6`, clean worktree. LP: `v1-complete` branch with the canonical preflight and provenance, commit `c7da950c`.
- Provenance block in the output: Python 3.12.13 at `/root/envs/lp-py312`, lock sha `81355592…`, NumPy 2.4.4, pandas 3.1.1, SciPy 1.17.1, PyArrow 26.0.1, scikit-learn 1.8.0, engine commit, model commit and input hashes.

Earlier attempt, for the record: the first snapshot had no roster resolution; the ratings file was bound to a different snapshot; and the bridge pinned an older contract. The contract pin is now the latest `ceg_contract_v3.py` (`6788bff4`), as a deliberate change.

## Historical execution route for the frozen 3.8 artifacts

Frozen V1 Complete packs `41680940` and `7f628333` (ABI 3.8, NumPy 1.24.4, SciPy 1.10.1) run only on the rollback environment `/root/envs/lp-standard` (Python 3.8.20), with the same runner and the same pack hash. The pack loader refuses them on 3.12. Keep the runner command, pack hash and environment path in the run manifest. Do not repack, and do not edit the pack.

## Targeted rerun of the remaining failed seeds (2026-11-30)

After pulling LP `v1-complete` at `a7972a3118f98eeb2ab340080733c84d3dadf9a7`, I reran each of the nine remaining ordinary failures from `slc-family-v1c-20261129-100-r1` as an independent one-game invocation, plus the exact-placement retry for LV–CLE seed `300090`. All original seed IDs and frozen inputs were retained. The Gridiron pins remained ordinary `1cb375c6d95bdb24caea263f5d41801016ef173f` and exact-placement `0fb220068564f9397a96ea330df5d5eb43b6624f`.

None of the ten attempts became a valid full game: four reached play and blocked, and six failed preflight. Five ordinary LV–CLE seeds and its exact-placement retry still fail to resolve `REDGE`; the new diagnostic lists two eligible candidates for both `LEDGE` and `REDGE`, but the assignment remains unresolved. NE–LAC `300066` and SEA–SF `300003` still fail on `play_yardage_crosses_end_line`. TEN–JAX `300086` and `300095` still fail on `fractional_penalty_state_not_supported_by_integer_game_state` in the ordinary integer-placement runtime. No validation was bypassed and no model behavior was tuned.

The four in-game attempts preserve player box-score records in their full local outputs. They are not accepted games. The six preflight failures have no play or box score. Per-seed scores, box-score row counts, clock runoff, wall time, snapshot/rating hashes and full preflight stack tails are in the linked evidence bundle. These targeted results do not establish statistical realism or forecast readiness.

- [Rerun report](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/report.md)
- [Per-seed machine-readable results](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/results.jsonl)
- [Run manifest and pinned inputs](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/manifest.json)


## Rules repair after the failed targeted rerun (2026-11-30)

Candidate implementation, not a validated game result. The maintained direct CLI now defaults to the already-existing exact-placement research engine (0fb22006) with ordinary pass, fourth-down and try decision policies. The previously coupled experimental policy is independently opt-in via `--research-play-policy`. Supply the exact engine checkout to `--engine-root`. The original 1cb375c6 engine and integer comparison remain available via `--no-exact-legal-placement`; neither frozen pin nor portable artifacts are changed. Exact runs retain research classification and independent game reconciliation; no production promotion or gameplay equivalence claim.

The ordinary adapter also adjudicates a confirmed held-ball whistle in established snap-offense possession in its own end zone as a safety, without mutating raw Gridiron facts. Unresolved turnover/loose-ball impetus and contradictory facts remain blocked. The lineup matcher expands to outside/generic linebacker labels only if the original role graph has no complete matching. Actual eligible IDs, unique assignment and rating validation still apply. Focused authored tests cover both field directions, exact and integer paths, roster fallback and rejection controls. At that commit, the original saved events and actual LV–CLE snapshot were not in Git; see the latest targeted replay below.

## Targeted verification at `f2ea3d07` (2026-11-30)

The latest direct-run repair was pulled and tested against the exact Gridiron commit it requires. No portable package was rebuilt. The nine failed full-game seeds were each launched as an independent one-game invocation with the same derived frozen snapshots, participation field, snap-count input, playbook manifest and ratings. Exact legal placement was enabled with the maintained default; `--research-play-policy` was not enabled. The three fractional-penalty cases were run with the exact-placement engine. All reported runs used CPython 3.12.13 and Node 22.22.0.

**Full-game result: 10/10 valid regulation completions.** This includes the nine-seed queue plus the separate exact-placement replay of TEN–JAX seed `300081`. Every result reports `snapshot_verified=true`, `valid_full_game=true`, and independent reconciliation `pass`. No current blocker remains in these targeted runs. The previous REDGE preflight blocker is cleared for all five LV–CLE seeds; end-line and fractional-penalty whole-game blockers also did not recur.

The archived-play gate is separate from full-game completion. All 27 frozen play calls and states were replayed through current LP mapping and reduction: **27/27 accepted**. The 24 non-fractional cases ran against Gridiron `1cb375c6` and matched their archived normalized engine results. The three fractional cases ran against exact-placement Gridiron `0fb22006`; those event results may differ from the old integer-placement archive, and all three were accepted without rounding. Thus the saved failing transitions are accepted by the current adapter/reducer. The new game trajectories are not claimed to reproduce the archived game trajectories.

| Game | Seed | Archived blocker | Prior `a7972a31` blocker | Current | Score H–A | Drives / scrimmage plays | Player box-score rows | Clock runoff (s) | Wall (s) |
|---|---:|---|---|---|---:|---:|---:|---:|---:|
| LV–CLE | 300025 | `play_yardage_crosses_end_line` | REDGE unresolved | valid | 28–7 | 76 / 322 | 64 | 3,536 | 69.9 |
| LV–CLE | 300038 | `play_yardage_crosses_end_line` | REDGE unresolved | valid | 36–3 | 72 / 310 | 64 | 3,511 | 68.2 |
| LV–CLE | 300063 | `goal_line_gain_needs_offensive_touchdown_fact` | REDGE unresolved | valid | 42–13 | 66 / 275 | 64 | 3,505 | 70.9 |
| LV–CLE | 300084 | `play_yardage_crosses_end_line` | REDGE unresolved | valid | 38–27 | 75 / 320 | 64 | 3,495 | 73.7 |
| LV–CLE | 300090 | `fractional_penalty_state_not_supported_by_integer_game_state` | REDGE unresolved | valid | 20–10 | 69 / 291 | 64 | 3,560 | 64.3 |
| NE–LAC | 300066 | `play_yardage_crosses_end_line` | end-line transition | valid | 43–60 | 53 / 212 | 65 | 3,482 | 57.3 |
| SEA–SF | 300003 | `play_yardage_crosses_end_line` | end-line transition | valid | 34–27 | 72 / 278 | 62 | 3,502 | 73.6 |
| TEN–JAX | 300081 | `fractional_penalty_state_not_supported_by_integer_game_state` | Not in prior full-game queue; saved event had fractional blocker | valid | 365–83 | 117 / 361 | 64 | 3,203 | ~102 |
| TEN–JAX | 300086 | `goal_line_gain_needs_offensive_touchdown_fact` | fractional-penalty transition | valid | 355–85 | 125 / 375 | 64 | 3,179 | 100.4 |
| TEN–JAX | 300095 | `fractional_penalty_state_not_supported_by_integer_game_state` | fractional-penalty transition | valid | 338–53 | 106 / 346 | 63 | 3,260 | 93.5 |

The TEN–JAX scores are grossly implausible (338–365 points by one team). These results establish that the listed transition and legality blockers no longer prevent completion; they do **not** establish realistic football distributions, forecast readiness or production acceptance. Exact-placement remains research-classified.

The full-game JSON outputs, including per-play records and all player box-score rows, remain on the run host under `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r3/`. The compact pushed evidence includes per-seed hashes and results, team box scores and 638 player box-score rows. Node 26.7.0 attempts were excluded: LV–CLE `300025` was interrupted before producing an output, and a TEN–JAX `300081` duplicate completed. Both are preserved; the reported seeds use Node 22.22.0.

Focused CI gates were rerun with the pinned exact-placement Gridiron checkout: 10 tests plus 5 subtests passed for personnel/participation/two-point execution; 3 boundary/goal-line tests passed; 2 linebacker-role tests passed; 1 exact penalty-spot test passed; 20 transport/reconciliation tests passed; runtime provenance passed. No gameplay coefficients, frozen models or production configuration changed.

- [Latest per-seed results](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/f2ea3d07/results.jsonl)
- [Saved-play adapter and reducer replays](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/f2ea3d07/saved-play-replay.jsonl)
- [Player box scores](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/f2ea3d07/player-box-scores.jsonl)
- [Team box scores](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/f2ea3d07/team-box-scores.jsonl)
- [Run manifest and archived-play replay summary](v1-complete-execution-route-evaluation/targeted-failed-seed-rerun-v1c-20261129-100-r1/f2ea3d07/manifest.json)


## Next focused game-facing mechanics replay

Keep the legal checkpoint and both pinned engine identities. Gridiron research [contact candidate 3ca4b769](https://github.com/micahp/gridiron-physics/commit/3ca4b769bd636bc52bd5f83ea3b74b09730b53fc) repaired an assigned-run contact gate; its synthetic LP-shaped matched call changed a 55-yard touchdown to 4.969 yards. [Recovery CI](https://github.com/micahp/gridiron-physics/actions/runs/46541755941) verified three actual missed-tackle recoveries after .24 s rather than 1 s. [Passing experiment ae6c8d40](https://github.com/micahp/gridiron-physics/commit/ae6c8d401b5d7939f093b667bd773a35a8775023) removed the ordinal release embargo; [native comparison](https://github.com/micahp/gridiron-physics/actions/runs/46542019082) had 24/24 structurally clean plays, but both experimental passes were incomplete versus one catch followed by a fumble and one incomplete in the contact-only arm. Do not interpret this as a passing improvement, promote the candidate, or tune catch probability. Both experimental throws chose WR3 rather than WR2, with insufficient geometric receiver access at arrival. Real named call comparison still blocked by host-only games and frozen rating inputs.

`export_gridiron_regression_calls.py` exports at most four actual integer-position calls from the accepted original game, restoring omitted profiles through the same bridge filter and checking the original profile and ratings-file hashes. It also writes an event-grouped clock debit diagnostic (no new clock mechanism). It refuses a missing witness, different ratings or altered calls rather than synthesizing a replacement. Host command: `lp-python scripts/nfl_sequence/export_gridiron_regression_calls.py --game <original-game.json> --ratings <original-frozen-rating.json> --target-team JAX --output <new-directory>`. Feed the resulting calls.json to Gridiron's existing `FOOTBALL_REGRESSION_PANEL=lp_game_route FOOTBALL_LP_CALLS=<calls.json>` harness on clean pinned checkouts. This exporter is authored but not executed against the host artifacts in this review. No LP repin, no full game or batch launch.

### Independent rushing checkpoint (owner direction)

The contact-only checkpoint `80f0f54551ff4ad3bd57c27bcdf0af038b868049` is admitted by the direct exact-placement V1 Complete bridge on clean Git checkouts. Both earlier frozen controls remain available; all portable manifest identities remain unchanged. Select the checkpoint via the existing `--engine-root` argument (exact placement, ordinary policy, no new model family). The moving Gridiron research branch and the QB experiments `ae6c8d40` and `86a4b220` are not admitted. The existing personnel-first CI now checks this exact engine independently, including actual calls and reducer checks. This checkpoint includes preceding shared World/runner changes since 0fb22006, not solely one contact diff; the two synthetic passes matched the preceding research control. Actual named full-game regression remains an acceptance gate and the historical ball-spot gate remains unresolved. No production or package repin. Next bounded smoke can proceed on this checkpoint without tracking passing research.
