# UFC roster evidence, 2026-12-04

Compact outputs of the local reconciliation. Not authoritative. Not published.

Files:
- `ufc_roster_candidate.json`, `ufc_roster_candidate_members.csv`: 683 candidate members and 146 exceptions.
- `ufc_roster_exceptions.csv`: the exception queue, with reasons.
- `step2_consensus_unlinked.csv`: 213 consensus-active ESPN athletes not linked to LP.
- `step3_exclusive_disposition.csv`: the 152 names on exactly one roster list, with tiers.
- `step4_overlap_649.csv`: the 649 two-list candidates, with identity and LP link status.
- `activity_test.csv`: activity test (fought in 12 months, or booked) per candidate.
- `lp_population_frozen.csv`: the 593 LP UFC players at audit time.
- `lp_linked_definitions.csv`: 541 ESPN-linked LP players with name and DOB-corroborated flags.
- `ufcal_slugs.json`: UFCalendar roster names and slugs (page checked 2026-12-04).
- `compare_result.json`: the earlier comparison summary.

Not included: the raw roster.watch and UFCalendar HTML, the ESPN athlete JSON (1,928 records),
and the cached UFCStats event pages. The scripts in `scripts/ufc_roster/` read those from a
local scratch folder, so they are not yet self-contained.

## Name-match review, 2026-12-05

`name-match-review-2026-12-05.csv`: the 18 active roster fighters (no LP link by ESPN id) whose
name matches an existing UFC row in LP. Result: none are new fighters.

- 13 are the same fighter already in LP (date match, or ESPN id already on the LP row).
- 4 are the same fighter by public record, but the LP row has no ESPN id.
- 1 likely match (Anthony Romero, LP row 71577). LP row 71578 is a different fighter.
- 1 duplicate: LP row 72190 repeats Mateusz Rebecki (row 72168).

No LP data was changed. Proposed actions are in the CSV and need approval. The 44 fighters from
the far-window dry run are not yet checked against LP names.
