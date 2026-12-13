# Release evidence and promotion gates

## Contents

1. Evidence classes
2. Read-only discovery
3. Disposable-clone rehearsal
4. Acceptance matrix
5. Handoff format

## 1. Evidence classes

Keep these claims separate:

| Claim | Evidence |
|---|---|
| Source is suitable | Complete live-source measurement and explicit parameters |
| Code implements the contract | Focused unit and integration tests |
| Candidate data can be built | Disposable-clone publication and invariants |
| API is truthful | Direct handler/TestClient checks against the clone |
| UI is truthful | Render or browser checks using candidate-shaped responses |
| DEV is current | Read-only DEV inspection after an authorized DEV migration |
| Production is current | Read-only production inspection after an authorized production migration |

HTTP 200 proves reachability, not correctness.

## 2. Read-only discovery

Before any write:

1. Resolve the exact database path; require an absolute existing file.
2. Inspect schema, migrations, indexes, constraints, and row ownership.
3. Measure source and stored populations independently.
4. Identify protected tables and compute baseline fingerprints.
5. Record `PRAGMA quick_check`.
6. Confirm whether services are externally managed.
7. Create or select an isolated worktree when concurrent work exists.

Do not use relative SQLite paths for important data. They can silently create a
new empty database.

## 3. Disposable-clone rehearsal

Use SQLite's backup API or `.backup`; do not copy a live WAL database
carelessly.

Run in dependency order:

1. additive schema migration;
2. complete roster snapshot when it supplies identity evidence;
3. exact-count-gated season identity plan/apply;
4. season totals replacement;
5. durable history replacement;
6. standings-reconciled team publication;
7. API and UI checks.

For each destructive replacement:

- fetch and validate before `BEGIN`;
- create and verify a backup;
- use one short transaction;
- roll back on any mismatch;
- re-run `PRAGMA quick_check`;
- compare protected fingerprints.

Never use a successful clone as implicit permission to mutate DEV or
production.

## 4. Acceptance matrix

### Identity

- Source IDs are unique.
- Every published source participant resolves once.
- Split identities are merged or explicitly rejected.
- New season-only identities are inactive.
- Protected references are unchanged unless explicitly authorized.

### Membership

- Team count matches the authoritative directory.
- Every roster is non-empty.
- Source keys and canonical player IDs are unique within the snapshot.
- Exactly one snapshot is published.
- Payload checksum reproduces.

### Totals

- Published rows equal source rows.
- Canonical player IDs are unique.
- Source, season, phase, and stat type are correct.
- Denormalized names agree with `players`.
- Unavailable metrics remain null.

### Logs

- Every source participant is represented.
- Per-player row counts match games played.
- Distinct game count matches the league authority.
- All expected phase labels are explicit.
- Duplicate player/game keys are zero.

### Teams

- Expected and observed team counts match.
- Expected, observed, reciprocal, and paired-stat game counts match.
- Failure count is zero.
- The manifest identifies an independent reconciliation source.
- The fail-closed reader reports supported.

### API and UI

- Leaders have unique canonical links.
- A known leader's totals and history agree.
- Matchup, projection, and trend evidence use the same phase population.
- A position with inapplicable fields renders null honestly.
- Full-season counts are not truncated by recent display limits.

### Repository

- Focused tests pass.
- Relevant broader regressions pass.
- Python compilation or equivalent syntax checks pass.
- Frontend render/build checks pass where changed.
- `git diff --check` passes.
- Worktree scope and commit contents are explicit.

## 5. Handoff format

Lead with the outcome, then report:

1. candidate branch, worktree, and commit;
2. source and clone population counts;
3. identity, totals, logs, and team invariants;
4. API and UI examples;
5. test totals;
6. quick-check and protected fingerprints;
7. exact state of DEV and production;
8. remaining approval or operational steps.

Use “candidate complete, live unchanged” when that is the truth. Do not say
“ready” without naming the boundary.
