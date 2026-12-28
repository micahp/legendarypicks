---
name: build-league-data-pipelines
description: Design, audit, implement, optimize, and verify published-first sports league data systems across canonical identity, roster membership, season totals, game logs, team aggregates, database-backed APIs, honest UI states, and clone-based release gates. Use when adding a league, repairing mixed or incomplete league data, diagnosing a slow database-backed endpoint, designing query, index, materialization, pagination, or cache contracts, reviewing whether a sports backend is production-ready, or porting a proven league implementation to another league.
---

# Build League Data Pipelines

Treat this as a backend system-design skill whose database contract is central.
Do not reduce the task to schema design: correctness also depends on source
authority, publisher behavior, reader filters, UI claims, and promotion gates.

## Load the relevant guidance

Read repository instructions and the user-named handoff or design document
first.

When working in LegendaryPicks, read these repository skills completely before
changing an ingest, identity join, coverage claim, or numeric UI:

- `/root/legendarypicks/.claude/skills/published-first/SKILL.md` before deriving
  a value or trusting an ingest;
- `/root/legendarypicks/.claude/skills/measurement-is-a-claim/SKILL.md` before
  asserting counts, gaps, or source coverage;
- `/root/legendarypicks/.claude/skills/fail-loudly/SKILL.md` before an ingest or
  join;
- `/root/legendarypicks/.claude/skills/honest-data-ui/SKILL.md` before a user
  surface showing data;
- `/root/legendarypicks/.claude/skills/resource-check/SKILL.md` before a bulk
  fetch or backfill;
- `/root/legendarypicks/.claude/skills/falsify-before-merge/SKILL.md` before a
  completion or release claim.

Apply the published-first ladder: read a published value already held; ingest a
published field from a source already used; ingest an authoritative publisher;
join to a published value; obtain published definitions such as schedules and
rosters; derive only as the last resort, then reconcile to a published oracle.
Name the exact endpoint, parameters, time window, and denominator behind every
source or coverage claim.

Read [references/contract-patterns.md](references/contract-patterns.md) before
designing, auditing, or implementing a league pipeline.

Read [references/read-path-performance.md](references/read-path-performance.md)
before optimizing a database-backed API, list endpoint, query, index,
materialized view, or cache.

Read [references/release-evidence.md](references/release-evidence.md) before a
database rehearsal, migration proposal, release-readiness decision, or claim
that a league is complete.

## Respect the requested scope

- For an audit, diagnose and report with evidence; do not implement or migrate.
- For a build, implement the complete requested slice and verify it.
- Treat source changes, code completion, candidate data readiness, DEV
  migration, and production promotion as separate states.
- Never infer authorization to mutate a live database, restart a managed
  service, deploy, or push.
- Preserve unrelated worktree changes. Prefer an isolated worktree for a large
  league slice.

## Establish the contract before coding

Write down these decisions:

1. Which source publishes the authoritative season totals?
2. Which native ID identifies a person, team, game, and source row?
3. How does current roster membership differ from the season participant
   population?
4. Which game phases exist, and which phases may each reader consume?
5. Which authority independently proves the complete team/game population?
6. What exact counts, checksums, and invariants gate publication?
7. What remains unavailable, and how will the API and UI say so?
8. What are the read-path latency, payload, freshness, and invalidation bounds?

Prefer a published table over reconstructing totals from partial event history.
Reject convenience sources that cannot identify season, competition, or phase
explicitly.

## Build in dependency order

### 1. Measure before mutation

Inspect the current schema and database read-only. Measure the complete source,
not a few famous players or games. Record:

- reported and fetched counts;
- unique source IDs and duplicates;
- nullability and schema variation;
- season, competition, and phase values;
- source pagination behavior;
- identity coverage and ambiguity;
- current stored owners, null identities, competing rows, and game coverage.

Use deterministic unique sorting for paginated sources. Validate every page and
the final combined population.

### 2. Publish canonical identity

Keep one durable person row and store each source-native ID on that row. Resolve
by stable ID first. Use names only as candidate discovery, then require
independent evidence such as date of birth, team membership, or position.

Handle these populations explicitly:

- already canonical;
- safe ID backfills;
- split identities requiring a merge;
- season-only people inserted inactive;
- ambiguous or protected identities that must fail closed.

A one-time identity repair is not a forward fix. Trace the producer and every
write path that can assign the field, including scheduled ingests, shared
upserts, migrations, and promotion scripts. Correct the producer or enforce the
identity contract at its write boundary; add a regression test showing that the
same malformed or ambiguous source key is rejected or stored only in its typed
source-ID namespace. A recurring audit can detect regressions, but it is not a
substitute for preventing them, and a daily repair job is not an acceptable
steady state. If no active writer is found, report that as an unresolved origin
question rather than claiming forward protection; distinguish readers that can
misjoin from writers that can recreate the bad value.

Run identity publication separately from stats, logs, and membership. Require a
verified backup and operator-confirmed plan counts for any apply.

### 3. Publish current membership

Fetch every team and every non-empty roster before writing. Publish one
immutable, checksummed snapshot with canonical player IDs. Supersede the prior
snapshot only after the whole population resolves.

An identical duplicate source entry may collapse to one membership. A
conflicting reuse of an ID is an error. Current membership must never define
the complete season participant population.

### 4. Publish season totals

Select season, competition, and phase explicitly. Publish one authoritative row
per canonical player and stat type. Fetch and validate the whole source before
one short atomic replacement.

Do not:

- select the last item in an unordered totals array;
- mix regular season and postseason;
- retain a competing legacy writer;
- convert source nulls into invented zeroes;
- silently omit unresolved source participants.

### 5. Publish durable history

Start from the complete season identity population, not the current roster.
Require explicit phase labels. Reconcile each player's log count to the
published games-played total and reconcile distinct games to an independent
league-level authority.

Fetch all required data before the transaction. Replace atomically only after
duplicate player/game keys, phase, identity, and count checks pass.

### 6. Publish team evidence

Do not let schedules certify themselves. Reconcile:

- the complete team directory;
- published standings or another independent record authority;
- completed regular-season schedules;
- reciprocal two-team results;
- two complete team-stat rows per game;
- per-team games and wins;
- normalized team vocabulary.

Publish results, team stats, inventory, and the coverage manifest in one
transaction. Readers must remain unsupported if external reconciliation is
absent or incomplete.

### 7. Align readers and UI

Make profiles, matchups, projections, trends, and leaderboards consume the same
canonical identity and phase-correct population. Count the full season
separately from any display limit such as “recent 25.”

Fail closed on duplicate ownership, denormalized identity disagreement, missing
phase columns, or malformed coverage. Render unavailable fields as unavailable;
do not display fabricated zeros or imply unsupported coverage.

### 8. Prove and bound database-backed read paths

Inventory every table, column, derived input, and writer that can change an
endpoint. Measure database time, transformation time, serialization/network
time, response bytes, rows scanned/returned, and process memory separately.
Exercise cold, repeated same-key, alternating-key, concurrent-miss, and
post-publication requests.

Optimize in this order:

1. Correct query and phase/identity filters.
2. Proven indexes and bounded joins.
3. Field selection, SQL pagination, and payload shaping.
4. Publisher-owned precomputation or materialization.
5. A bounded cache for residual repeated work.

Frontend virtualization is not API pagination. Do not cache a multi-megabyte
full population merely because the browser mounts only visible rows.

Cache only after defining the complete dependency/writer matrix and acceptable
staleness. Prefer a publisher-updated data version in the cache key or explicit
cross-process invalidation; use a monotonic TTL only as a bounded fallback.
Normalize every semantic query parameter, bound per-key storage, account for
all workers, and test stampede behavior. A single payload slot that is replaced
by each new query key is not a per-key cache.

### 9. Retire competing writers

Inventory every job that can write the league's identities, totals, logs, or
team data. Disable or remove an obsolete writer only after the canonical
publisher and readers are proven. Add a regression check that the retired job
cannot silently repopulate competing rows.

## Verify failure behavior

Add tests proving that each partial or ambiguous input preserves the last good
population. Cover:

- incomplete pagination or changed totals;
- duplicate and unresolved source IDs;
- split identity and protected-reference conflicts;
- missing or partial rosters;
- wrong season, competition, or phase;
- player games-played mismatch;
- league game-count mismatch;
- standings/team vocabulary mismatch;
- incomplete reciprocal team stats;
- reader rejection of legacy null phases;
- honest UI rendering of null and unavailable values.
- cached and uncached semantic equality;
- alternating cache-key isolation and bounded storage;
- publisher-write invalidation and maximum staleness;
- concurrent cold misses without unbounded duplicate work;
- response-row, byte, latency, and memory budgets.

Run tests from the directory required by the repository's import conventions.

## Rehearse and hand off

Use a disposable database clone. Apply additive schema first, then run the
publishers in dependency order. Compare protected-table fingerprints before
and after with:

```bash
python3 scripts/sqlite_fingerprint.py /absolute/clone.db \
  props prop_results prop_games
```

Finish with database invariants, API checks, UI/render verification, read-path
latency/payload/invalidation evidence, syntax or build checks, and
`PRAGMA quick_check`.

Report measured counts and failures plainly. State separately:

- source correctness;
- code/test completion;
- disposable-clone result;
- current DEV state;
- current production state;
- remaining authorization or migration work.

Do not call a candidate “live” or “production-ready” solely because its clone
passes.
