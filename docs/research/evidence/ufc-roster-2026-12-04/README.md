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
