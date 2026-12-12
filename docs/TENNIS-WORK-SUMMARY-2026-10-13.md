# Tennis player spine work summary — 2026-10-13

## Work completed

The tennis worktree is `/root/lp-tennis-spine`, branch `feat/tennis-spine`, at
commit `4e7d4b6` (`Fail tennis ingest on incomplete publisher rosters`). The
change replaces the earlier ESPN roster approach with ATP and WTA publisher
identities for the development database. It changes
`backend/ingest_tennis_players.py`, expands
`backend/test_ingest_tennis_players.py`, and updates `docs/BACKLOG-holes.md`:

- ATP players are read from TennisExplorer's paginated 2026 men's rankings. The
  player's TennisExplorer URL slug is retained as the publisher ID.
- WTA players are read from the WTA ranked singles API, using its numeric player
  ID and published full name.
- The ingest validates that each page is present, nonempty, ordered, and free of
  duplicate or incomplete identities. It stops before publication when a source
  roster is partial or inconsistent.
- Existing rows are reconciled by publisher ID and normalized names; sportsbook
  display names do not create identities. Existing Underdog source IDs are
  checked for conflicting or duplicate ownership. A reviewed WTA alias covers
  Camila Osorio's publisher-name variation.
- Publication defaults to a read-only dry run. Applying requires an explicit
  `--apply` and a new absolute backup path; the SQLite backup is verified before
  the development database is changed.

The tennis worktree still has unrelated local
changes in `backend/test_leagues_hub_assertions.py` and an untracked
`TASK-tennis-spine.md`; they were left untouched.

## Results and limits

The August production-copy proof in
[`RESULT-tennis-spine-prod-proof.md`](../RESULT-tennis-spine-prod-proof.md)
measured an older ESPN-based candidate: it loaded 150 ATP and 150 WTA rows on a
copy and resolved 213 of 247 rejected names. That result does **not** verify the
current TennisExplorer/WTA implementation. The current October commit is an
ingest-code change; do not use the older proof as evidence that the revised
sources have been ingested or that production tennis props now resolve.

The work remains scoped to development. No production database write, service
restart, deployment, or push is part of this summary.
