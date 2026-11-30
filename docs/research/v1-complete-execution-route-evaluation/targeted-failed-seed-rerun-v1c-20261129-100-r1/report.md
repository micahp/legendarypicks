# V1 Complete remaining failed seed replays — latest code

Run date: 2026-11-30. Source run: `slc-family-v1c-20261129-100-r1`.

## Outcome

Pulled and ran LP `v1-complete` at `a7972a3118f98eeb2ab340080733c84d3dadf9a7`. All 10 previously failed attempts were rerun independently with their original seed IDs. Result: 0 valid full games, 4 in-game blocked games, and 6 preflight failures. None of the 10 failures was cleared.

The five LV–CLE ordinary seeds and the exact-placement LV–CLE seed still stop at `gridiron_live_defense_role_unresolved:REDGE`. The latest branch adds candidate counts to the error, but the lineup resolver still cannot assign the role. The other four full-game seeds reproduce their prior blockers: two end-line transition failures and two fractional-penalty state failures.

## Runtime and inputs

- LP: `a7972a3118f98eeb2ab340080733c84d3dadf9a7`; ordinary Gridiron: `1cb375c6d95bdb24caea263f5d41801016ef173f`; exact-placement Gridiron: `0fb220068564f9397a96ea330df5d5eb43b6624f`.
- Python 3.12.13; Node 22.22.0. Runs were sequential on the 4-core host.
- Cutoff DB SHA-256: `b5213dcc7bfd8408306f7b6e309caf8eabed0262989606fc92a9f3299c902f2c`; participation `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41`; snap counts `9c99574d5605c2bf853e658767cfa5b6915a3e9b7febaa05d191ba731e790be6`; playbook manifest `220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac`.
- Reused the derived cutoff-valid snapshots and ratings from the preceding targeted replay. Their file hashes are listed per seed below. The cutoff DB, snapshots and ratings were not modified.
- The model source changed from LP `5015ac5c` to `a7972a31`; Gridiron pins and all frozen game inputs stayed the same.

## Per-seed results

| Game | Seed | Mode | Previous result | Latest result / blocker | Score H–A | Drives / plays | Box rows | Clock runoff s | Wall s | Snapshot / ratings SHA | Output or log |
|---|---:|---|---|---|---:|---:|---:|---:|---:|---|---|
| 2026_12_LV_CLE | 300025 | standard | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 13.643 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/standard-2026_12_LV_CLE-300025.stderr.log` |
| 2026_12_LV_CLE | 300038 | standard | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 11.651 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/standard-2026_12_LV_CLE-300038.stderr.log` |
| 2026_12_LV_CLE | 300063 | standard | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 11.516 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/standard-2026_12_LV_CLE-300063.stderr.log` |
| 2026_12_LV_CLE | 300084 | standard | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 13.265 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/standard-2026_12_LV_CLE-300084.stderr.log` |
| 2026_12_LV_CLE | 300090 | standard | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 11.821 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/standard-2026_12_LV_CLE-300090.stderr.log` |
| 2026_12_NE_LAC | 300066 | standard | blocked | blocked: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line` | 0–0 | 12 / 48 | 63 | 730.0 | 20.231 | `b5c5919632` / `1ec026f5fa` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/runs/standard-2026_12_NE_LAC-300066.json` |
| 2026_12_SEA_SF | 300003 | standard | blocked | blocked: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line` | 3–0 | 27 / 109 | 61 | 1757.0 | 32.939 | `a568ac0fc9` / `b8f70dcc51` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/runs/standard-2026_12_SEA_SF-300003.json` |
| 2026_12_TEN_JAX | 300086 | standard | blocked | blocked: `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state` | 18–19 | 69 / 299 | 62 | 3252.0 | 67.32 | `8d2cb64e5b` / `ca9970223f` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/runs/standard-2026_12_TEN_JAX-300086.json` |
| 2026_12_TEN_JAX | 300095 | standard | blocked | blocked: `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state` | 0–0 | 18 / 72 | 63 | 856.0 | 26.291 | `8d2cb64e5b` / `ca9970223f` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/runs/standard-2026_12_TEN_JAX-300095.json` |
| 2026_12_LV_CLE | 300090 | exact | preflight_failed | preflight_or_runtime_error: `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5` | — | — | — | — | 12.444 | `033608a8d7` / `679566ef66` | `/root/runs/week-12/v1-complete-targeted-replay-2026-11-30-r2/logs/exact-2026_12_LV_CLE-300090.stderr.log` |

## Failure details

- **LV–CLE 300025, 300038, 300063, 300084, 300090 (ordinary) and 300090 (exact):** No play executed. All report `gridiron_live_defense_role_unresolved:REDGE:eligible_candidate_counts:LEDGE=2,LDT=3,RDT=3,REDGE=2,MLB=5,WLB=8,NB=10,LCB=4,RCB=4,SS=5,FS=5`. The complete stack traces are in the per-seed `.stderr.log` files.
- **NE–LAC 300066 and SEA–SF 300003:** Both stop on `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`, same as their previous replay.
- **TEN–JAX 300086 and 300095:** Both stop on `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state`, same as their previous replay.

Full-game JSON outputs retain the player box-score records for the four in-game attempts. Preflight failures have no game record or box score. No seed was replaced, no validation was bypassed, no portable package was rebuilt, and no source/model code was modified during this rerun.
