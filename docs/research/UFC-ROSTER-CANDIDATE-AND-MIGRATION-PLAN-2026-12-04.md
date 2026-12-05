# UFC roster: candidate population and implementation plan

Date: 2026-12-04
Status: local preparation only. No external requests, no production writes, no timers.
Inputs: cached datasets only (UFCalendar roster page, roster.watch index and log, the 1,928 ESPN athlete records, the LP production UFC players, cached UFCStats event pages, Wikipedia capture).

## 1. Single-list discrepancy resolved (53 vs 68)

The 593-player population is frozen in
`scratchpad/impl/lp_population_frozen.csv`. Its ESPN-linked subset (541 rows) is in
`scratchpad/impl/lp_linked_membership.csv`.

The three reported figures used different definitions. They are not comparable.

| Definition | Roster.watch side | UFCalendar side | Both | Exactly one list |
|---|---|---|---|---|
| Name only | 452 | 430 | 419 | 44 |
| Roster.watch DOB-corroborated, UFCalendar name | 439 | 430 | 408 | 53 |
| Reported "68" | 452 (name) | 432 (includes 2 rows outside the ESPN list) | 408 (DOB) | 68 (mixed) |

The 68 mixes name-only roster.watch matches with DOB-corroborated "both" counts. Its 15 extra rows are:

- 13 roster.watch name matches that fail the DOB check (452 minus 439).
- 2 LP rows whose stored ESPN ID is not in the ESPN list (432 minus 430).

Use the DOB-corroborated definition for identity-sensitive counts. It gives **53** single-list
fighters, 408 on both lists and 80 on neither list.

## 2. The 213 consensus-active ESPN athletes not linked to LP

- Consensus: ESPN Active, roster.watch DOB-corroborated, UFCalendar name match = **621**.
- Linked to LP by stored ESPN ID = **408**.
- Not linked = **213**. File: `scratchpad/impl/step2_consensus_unlinked.csv`.

Duplicate checks on the 213:

- Exact name match in LP: 0.
- Alias match in `name_alias`: 0.
- UFCStats fighter ID already in `player_source_ids`: 0 of 170.
- Underdog unresolved queue name match: 0.
- UFCStats fighter IDs found in cached event pages: **170**. The other **43** have none in the cached events. They need a UFCStats name lookup before a canonical row is created.

Result: all 213 are new to LP by name, alias and source key. They are the onboarding candidates.

## 3. The 152 names on exactly one list

- roster.watch only: 49. UFCalendar only: 103.
- Disposition file: `scratchpad/impl/step3_exclusive_disposition.csv`.

| Tier | Count | Basis |
|---|---|---|
| candidate, one list, DOB corroborated, ESPN Active | 34 | roster.watch DOB equals ESPN DOB. Latest transaction is not "removed". |
| exception, name only (UFCalendar has no DOB) | 70 | Only a name match to ESPN. Not a bindable identity. |
| exception, no ESPN record | 43 | No ESPN name or near variant. |
| exception, DOB conflict | 2 | Name matches, dates of birth differ. |
| exception, near name variant | 3 | Fuzzy match only. Needs a human check. |

No UFCalendar-only name was treated as resolved. UFCalendar does not publish DOB. Name agreement alone is not identity.

## 4. The 649 overlap candidates

Kept as roster membership candidates whatever their ESPN status.

| Identity status | Count |
|---|---|
| ESPN corroborated by DOB | 621 |
| ESPN ambiguous or DOB conflict | 12 |
| No ESPN record | 16 |

LP link status:

| LP link | Count |
|---|---|
| Linked by stored ESPN ID | 408 |
| Name match, not linked | 17 |
| No LP row | 224 |

## 5. Reusing the existing roster architecture

Existing tables, from `backend/roster_membership.py` and the v0.6.13 contract:

- `players`: canonical identity. Required for every membership row (`player_id NOT NULL`, foreign key).
- `roster_snapshots`: one published snapshot per league. Immutable headers with checksum.
- `roster_memberships`: one row per canonical member. Unique per snapshot on `player_id` and on `source_player_key`.
- Both tables already exist in production and in dev.

Constraints that matter for UFC:

1. **Team requirement.** `roster_memberships.team` is `NOT NULL`. `publish_roster_snapshot` requires the number of distinct teams to equal `team_count`.
   Proposed rule for individual sports, with no invented teams:
   - `team` = `UFC`. This is the organization, not a fighter's team.
   - `position` = weight class. This column already exists and is nullable.
   - No schema change is needed for this.
   - Opponents are never stored here. They belong in fight history.
2. **Canonical IDs before membership.** Membership rows need a `players.id`. The 213 onboarding candidates need canonical rows first, through the identity path, before they can appear in a snapshot.
3. **Authority.** Publishing supersedes the current snapshot. Do not publish the candidate as authoritative until the exception queue is resolved or explicitly accepted.
4. **Completeness.** The publisher expects a complete source population. No single source is complete for UFC membership. Membership is therefore a candidate until the exceptions are resolved.

## 6. Candidate snapshot (local, not published)

Files in `scratchpad/impl/candidate/`:

- `ufc_roster_candidate.json`: members, exceptions, counts and a SHA-256 checksum of the body.
- `ufc_roster_candidate_members.csv`: 683 members.
- `ufc_roster_exceptions.csv`: 146 exceptions.

| Member group | Count |
|---|---|
| Two lists, ESPN corroborated, LP linked | 408 |
| Two lists, ESPN corroborated, no LP link (onboarding candidates) | 213 |
| One list, DOB corroborated, ESPN Active | 34 |
| Two lists, no ESPN record (kept, identity open) | 16 |
| Two lists, ESPN ambiguous or DOB conflict (kept, identity open) | 12 |
| **Total members** | **683** |

Exception queue: 146 total, 28 for kept members with open identity, and 118 for one-list names that are not corroborated.

Each member row carries provenance: the source lists, the UFCalendar slug, the roster.watch DOB, the ESPN ID and the identity status. Membership confidence is `two_lists` or `one_list_corroborated`.

## 7. Regression-safe migration for the UFC writers

Writers that set `players.team` or `players.active` for UFC:

| # | File | What it writes | Problem |
|---|---|---|---|
| 1 | `backend/ingest_ufc_fight_stats/roster.py:294` | `team = opponent`, `active = 1` | Opponent stored as team. Hardcoded active. Main writer. |
| 2 | `backend/apply_ufc_history_merge.py:94` | `team = NULL`, `active = 1` | Hardcoded active on new rows. |
| 3 | `backend/apply_ufcstats_history_merge.py:94` | `team = NULL`, `active = 1` | Same as 2. |
| 4 | `backend/apply_reviewed_ufc_identity.py:158` | `active = 1` when the column exists | Hardcoded active. |
| 5 | `backend/bovada_scraper/direct.py:212` | `team = NULL`, default active | Creates identities by name. Counted, but not a membership write. |

The `players.active` column defaults to `1`. Every new row is therefore active unless a writer says otherwise.

Plan, in order:

1. **Tests first.** Add regression tests for the writers above. They must show that a fighter with no ESPN ID is not treated as a roster member. They must also show that a new row is not active by default. Run the existing UFC suite before and after.
2. **Stop the misuse in code.** Writers 1 to 4 stop writing `team` for UFC and stop hardcoding `active`. Membership moves to `roster_memberships`. This is a code change only. Deploy it before any data change.
3. **Consumer audit.** Before any column is cleared, list every reader of `players.team` and `players.active` for league `ufc`. This audit is not finished. Check the props board, the settlement path, the news classifier, the API routes and the frontend. Do not clear existing values until this is done.
4. **Data change, separate approval.** After the code is deployed and the readers are audited:
   - Clear the existing UFC `team` values. About 503 rows hold an opponent name.
   - Re-derive `active` from published snapshots, not from the old flag.
   - Run a backup first. Keep the old values in a backup table for rollback.
5. **Schema default.** Changing the `active` default is a schema change. It must not outrun production code. Do it last.

## 8. Decisions needed before any production change

1. Approve `team = UFC` and `position = weight class` as the rule for UFC membership rows.
2. Approve creating canonical rows for the 213 onboarding candidates, after review of the 43 with no UFCStats ID.
3. Approve the exception queue as the working list. Set who reviews it.
4. Approve the writer migration order in section 7. No production data change before the consumer audit.
5. Decide whether the candidate snapshot stays unpublished until the exception queue is resolved. Recommended: yes.

## Open items and limits

- The consumer audit (section 7, step 3) is not complete.
- The 43 consensus names with no UFCStats ID have not been checked against UFCStats by name.
- The 34 one-list candidates still need a human check against roster evidence before they count as members.
- Counts are from cached files as they stood on 2026-12-04. The LP population grew from 592 to 593 during the audit. The 593-row snapshot is frozen.
