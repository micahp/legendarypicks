# V1 Complete 100-seed slate batch - status

Status recorded at 2026-11-30 06:25 UTC. The batch was still running.

## Run identity

- Run ID: `slc-family-v1c-20261129-100-r1`
- Model: `v1-complete` only
- Requested slate: 10 matchups, seeds 300001 through 300100 per matchup
- Execution: 4 workers; one matchup at a time
- Package: `/root/runs/week-12/inputs/v1-complete-1cb375c-edge-roster-0c4809ca.slcpack`
- Package SHA-256: `0c4809ca3fa4728336fcc8d65288ce1663030051d9b293d1aaa39bffd0ebd3cf`
- Player box-score output was enabled with `--with-player-lines`.
- Input snapshots and raw output ledgers were under `/dev/shm`; this report preserves the measured summary and failures, not the larger temporary artifacts.

## Results at the status check

| Matchup | Attempts | Valid full games | Regulation | Overtime | Blocked |
|---|---:|---:|---:|---:|---:|
| ATL-MIN | 100 | 99 | 94 | 5 | 1 |
| BAL-HOU | 100 | 99 | 97 | 2 | 1 |
| LV-CLE | 100 | 95 | 92 | 3 | 5 |
| NE-LAC | 24 recorded, running | Not final | - | - | Not final |
| Finalized total | 300 | 293 | 283 | 10 | 7 |

Six additional matchups had not started at this check: NO-CIN, NYG-IND, NYJ-MIA, SEA-SF, TEN-JAX, and WAS-ARI. The batch remained active.

## Exact blocked seeds

- ATL-MIN: seed 300084 - `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- BAL-HOU: seed 300027 - `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- LV-CLE:
  - 300025 - `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
  - 300038 - `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
  - 300063 - `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
  - 300084 - `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
  - 300090 - `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state`

## Input provenance caveat

The live runner command passed the KC-BUF participation field and snap-count files to every matchup, including LV-CLE and NE-LAC. Those paths are under `v1-complete-game-inputs/2026_12_KC_BUF/`. Verify that this shared use is intentional before treating these matchup results as fully input-parity verified. The batch was not interrupted.

Completed per-game JSON summaries and compressed attempt ledgers were in `/dev/shm/slc-family-v1c-20261129-100-r1/output/` at the status check. They included per-seed results and player box scores but were not included in this report commit.
