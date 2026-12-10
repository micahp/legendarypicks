# Exhaustive playbook movement evaluation: coverage audit

## Status

The requested movement evaluation did not execute. The selected CIN and TB team files are statistical profiles of observed attribute combinations, not authored playbooks with assignments. Every selectable candidate is therefore recorded as blocked. No run attempt, trajectory, outcome, or engine defect has been inferred from an example assignment.

The full candidate inventory and hashes are in [playbook-inventory.json](playbook-inventory.json).

## Coverage

| Selected offense | Inventory instrument | Discovered candidates | Executed as authored | Blocked | Retained movement attempts |
|---|---|---:|---:|---:|---:|
| Cincinnati passing | `data/playbooks/CIN-2025.json`, `offense.play_candidates.pass.candidates` | 18 | 0 | 18 | 0 |
| Tampa Bay rushing | `data/playbooks/TB-2025.json`, `offense.play_candidates.run.candidates` | 21 | 0 | 21 | 0 of 210 requested |

The candidate counts describe those exact profile arrays. Each profile marks its entries `observed_attribute_combination` and says each combination is not evidence of a literal call, route, blocking scheme, or full alignment. The entries contain attributes and source IDs, but no assignments.

## Playbook library and runtime inventory

The team profile library contains team-season JSON files for 32 NFL teams. The selected CIN and TB files share the `gridiron.playbook.v1` schema described in `gridiron-physics/docs/PLAYBOOKS.md`. These are data-only profiles. Their `offense.play_candidates` arrays cannot specify player movement tasks.

The engine's executable assignment API provides these bundled demonstrations:

- Passing route sets `slant_flat`, `curls`, and `four_verticals`. The LP V1 bridge also accepts `flat_first`, but implements it by requesting `slant_flat` and changing the QB read order.
- Rushing set `inside_zone`.

These assignment sets are runnable examples. They are not mapped to the 39 observed CIN/TB candidate records because doing so would substitute assignments and collapse distinct profile entries onto generic plays.

The LP bridge pins Gridiron commit `2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19`. The available `/root/gridiron-physics` checkout is at `a535995d141dbe6334543b505d402971be24f491`. The Week 13 replay manifest records engine `2fdf146ce73d30118eaf00110f789c19142c4e51`. The newer checkout is not the engine pinned by the V1 runtime. No newer assignment or physics component was integrated as part of this audit.

## Existing replay scope

The existing Week 13 passing artifact demonstrates a CLE offensive pass against CIN. It does not represent the requested CIN offensive passing evaluation. Existing Week 13 run replays use inside-zone examples. Those artifacts do not establish execution coverage for the selected TB profile's 21 run candidates.

## Exact missing mechanisms

For CIN pass candidates, the profile has no authored formation-level player alignment, route per eligible receiver, protection rule, QB progression, coverage assignment, or play-specific call mapping. For TB run candidates, it has no authored full alignment, blocking track per lineman, tight-end or receiver block, runner aiming point/read, or defensive gap and force responsibility. The 2025 profile provenance also states that observed participation does not recover these call details.

The runtime can record native trajectories and events after it receives executable assignments. It cannot infer the missing assignments from the candidate's formation, direction, depth, or gap labels while preserving the user's requirement to evaluate each intended play.

## Movement evidence and defect conclusions

There are no completed executions for these 39 candidates in this evaluation. Thus this run supplies no movement measurements for acceleration, orientation, collision, route execution, pursuit, contact, ball acquisition, or credited statistics. It supports no playbook-wide conclusion about movement realism or recurring engine defects. Those conclusions require authored executable calls and the requested seeded runs.

## Reproducibility

The machine-readable inventory records the LP source commit, pinned runtime commit, available Gridiron checkout commit, Week 13 manifest engine commit, candidate IDs, profile SHA-256 hashes, attributes, and blocked reasons. No seeds were run because no selected candidate had an authored assignment to seed. No full games, calibration changes, rating changes, model variants, or PRs were made.
