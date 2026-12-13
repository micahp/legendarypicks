# League data contract patterns

## Contents

1. Core model
2. Source authority
3. Identity and membership
4. Season totals
5. Durable game history
6. Team aggregates
7. Readers and UI
8. Common failure patterns

## 1. Core model

Keep these planes separate:

| Plane | Owns | Must not mean |
|---|---|---|
| Person identity | Durable person plus source-native IDs | Current team |
| Current membership | Versioned roster snapshot | Everyone who played this season |
| Published season display | Authoritative season totals | Sum of whatever logs happen to exist |
| Durable history | One player/game record with explicit phase | Current roster |
| Team evidence | Reciprocal results, paired stats, coverage manifest | Schedule self-certification |

The dependency flow is:

`source contract -> identity -> membership -> totals -> logs -> team parity -> readers -> UI`

Identity may precede membership when both use the same native vocabulary.
When roster and season sources use different IDs, publish the complete roster
first if its immutable payload provides cross-source identity evidence.

## 2. Source authority

Prefer a source that publishes the desired product directly:

- season totals from a named season/phase table;
- current membership from complete team rosters;
- player history from completed game logs or box scores;
- league completeness from standings or another independent record authority.

Verify source behavior live when it may drift. Record endpoint, parameters,
pagination, sorting, total fields, nullability, and phase vocabulary.

Reject these shortcuts:

- final-array-item selection;
- default or implicit season;
- current roster as the season population;
- event status without independent completion evidence;
- a source count inferred from locally stored rows;
- pages fetched without a deterministic unique sort.

Maintain a writer/reader ownership matrix during discovery. A correct new
publisher does not solve the problem while an older scheduled job can still
write the same population under a different source or stat type.

## 3. Identity and membership

Use the source-native player ID as the primary crosswalk key. A name is not an
identity.

For a missing crosswalk:

1. Require a unique normalized-name candidate.
2. Compare independent fields such as birth date, current or season team, and
   position family.
3. Record the evidence method in the plan.
4. Fail if evidence disagrees or the candidate is ambiguous.

For a split identity:

1. Choose the row already used by current membership or protected products as
   the canonical target.
2. Verify the source-native row has no protected references that would be
   silently rewritten.
3. Reparent allowed dependents transactionally.
4. Assign the native ID to the target and remove the duplicate.
5. Re-run canonical publishers so denormalized names match the target.

Insert season-only identities inactive. Membership changes only through a
complete roster publication.

A roster snapshot should include:

- capture and publication timestamps;
- league and conventional season;
- source;
- stable normalized source payload;
- checksum;
- team and player counts;
- canonical player ID, source key, team, position, and roster status;
- one published snapshot per league, with prior versions retained as
  superseded.

## 4. Season totals

One publisher owns each `(player_id, league, season, stat_type)` display row.
The canonical key is identity-based even if a legacy schema still has a
name-based unique index.

Before writing, validate:

- exact season and phase;
- source-reported total equals fetched rows;
- unique native IDs;
- required schema keys;
- honest nullable fields;
- complete canonical resolution;
- expected source ownership.

Delete competing rows and insert the whole validated population within one
transaction. Queue unresolved identities for diagnosis, but do not partially
replace the display population.

## 5. Durable game history

Every row should preserve:

- canonical player ID;
- native player key;
- native game ID;
- league and season;
- explicit game phase;
- date, team, opponent, and home/away when published;
- normalized stat payload;
- source and ingestion timestamp.

Reconcile at three levels:

1. No duplicate `(player, game, phase)` keys.
2. Each player's regular-season log count equals published games played.
3. Distinct regular-season games equal the independent league authority.

Readers should require the explicit regular-season phase for leagues whose
publisher supplies it. Legacy null phases fail closed unless a documented,
tested compatibility rule exists.

## 6. Team aggregates

The coverage manifest is part of the product, not bookkeeping. It should state:

- run ID, league, season, and bounds;
- source authorities;
- expected and fetched teams;
- expected and fetched games;
- reciprocal result and stat-game counts;
- failure count;
- completion status and timestamp.

Normalize source team codes at ingestion boundaries. Require team-directory and
standings vocabularies to converge after normalization.

A supported aggregate requires:

- every game has exactly two opposing result rows;
- scores and sides are reciprocal;
- every game has exactly two complete stat rows;
- team appearances reproduce standings games;
- wins reproduce standings wins when applicable;
- inventory and manifest counts agree.

## 7. Readers and UI

Reader invariants:

- Join through canonical player ID.
- Reject duplicate canonical season ownership.
- Reject player-name disagreement between denormalized stats and identity.
- Apply the same phase filter to profile, matchup, projection, and trend
  evidence.
- Count all regular-season games independently of recent-row limits.
- Return explicit unsupported reasons for incomplete team coverage.

UI invariants:

- Label the phase being shown.
- Show the full-season count.
- Preserve source nulls as dashes or unavailable states.
- Show source attribution when useful.
- Do not make a stats-only identity look like a current roster member.
- Do not imply a projection or trend exists without qualifying history.

## 8. Common failure patterns

| Symptom | Likely design error |
|---|---|
| Playoff teams have tiny “season” totals | Final-array selection mixed postseason rows |
| Current stars open empty profiles | Split source identities |
| Complete game count but missing players | Logs started from current roster or existing spine |
| Team Stats looks complete but is unsupported | No external standings reconciliation |
| Same-name people collide | Legacy name-keyed storage |
| Goalies show zero shooting metrics | Source nulls were coerced to zero |
| Profile says 25 regular-season games | Display limit was reused as season count |
| Rebuild destroys good data on one HTTP failure | Writes began before full fetch and validation |
