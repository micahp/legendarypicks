# Database-backed read-path performance

## Contents

1. Establish the read contract
2. Measure by layer
3. Optimize before caching
4. Define cache correctness
5. Verify failure and concurrency behavior
6. Interpret the draft-pool case

## 1. Establish the read contract

Treat endpoint performance as part of the database contract. Record:

- endpoint and normalized parameter space;
- database path and schema/data version;
- direct tables, derived inputs, and denormalized fields;
- every writer that can change those dependencies;
- expected result rows and fields;
- maximum response bytes and rows;
- cold and warm latency budgets;
- acceptable staleness after each writer commits;
- process/worker count and memory budget.

Build a dependency matrix before choosing a TTL:

| Dependency | Columns consumed | Writer | Write frequency | Required freshness | Invalidation |
|---|---|---|---|---|---|
| table or materialization | exact fields | publisher/job/operator | measured cadence | product bound | version/event/TTL |

Include identity, membership, injury/status, schedules, historical logs,
projections, rankings, and coverage manifests when the response reads them.
Comments naming only the obvious draft tables do not prove the dependency set.

## 2. Measure by layer

Measure representative real data, not a fixture-sized query. Separate:

1. SQLite/query time, including connection and row materialization.
2. Python/application aggregation and sorting.
3. JSON serialization.
4. Network transfer through the real proxy path.
5. Browser parsing/rendering.

Record at least:

- cold request after process start or deliberate cache reset;
- repeated same-key request;
- alternating keys such as `rank -> projection -> rank`;
- common searches, offsets, positions, empty results, and maximum pages;
- concurrent cold misses;
- request immediately after a publisher commit;
- response bytes and returned rows;
- process RSS before and after populating the cache.

Use `EXPLAIN QUERY PLAN` and measured row counts to identify scans and
correlated work. Do not call an index useful because it exists; compare the
plan and latency on the complete population.

Warm latency alone can hide serialization and transfer cost. A cached Python
dictionary still must be serialized and sent unless encoded bytes or a proxy
cache are intentionally part of the design.

## 3. Optimize before caching

Use this order:

1. Preserve correctness: canonical IDs, phase filters, nulls, and coverage.
2. Remove repeated queries and accidental N+1 work.
3. Add indexes only when the plan and population prove the access pattern.
4. Select only rendered fields and filter in SQL.
5. Paginate or cursor the API to the product's bounded working set.
6. Move stable expensive aggregates into a publisher-owned materialization.
7. Cache only the residual repeated work.

Frontend virtualization bounds DOM nodes, not response rows, JSON bytes,
server aggregation, or browser parsing. A virtualized list backed by an
unbounded full-population API still violates the read contract.

Prefer publication-time materialization when the same deterministic aggregate
is rebuilt on every request. Publish it atomically with a checksum/data version
after its complete dependency population validates.

## 4. Define cache correctness

A cache is correct only when its hit is semantically interchangeable with a
fresh read within a stated freshness bound.

### Invalidation

Prefer, in order:

1. A publisher-updated data version or generation included in the key.
2. An explicit invalidation event visible to every serving process.
3. A bounded monotonic TTL as a fallback.

An ingest running in another process cannot reliably call a module-local reset.
A process-local cache is also one cache per worker and disappears on restart.
State those semantics rather than assuming a single development worker.

Use `time.monotonic()` for elapsed TTL checks. Wall-clock adjustments must not
extend or prematurely expire cache entries.

### Keys and storage

- Normalize search text, case, whitespace, defaults, enums, limits, and offsets.
- Include auth scope, locale, scoring mode, season, phase, and data version when
  they affect the response.
- Use bounded per-key storage such as an explicit-size LRU when multiple keys
  should remain warm.
- Do not describe a single `(key, payload)` slot as a per-key cache; alternating
  requests replace one another and thrash.
- Measure encoded and in-memory size. Multiply by the maximum entries and
  worker count.
- Treat cached values as immutable or copy before any consumer mutation.
- Do not cache partial failures or unsupported states beyond a deliberately
  shorter negative-cache policy.

### Concurrency

Keep locks out of database and network I/O, but prevent an unbounded cold-miss
stampede with single-flight coordination or another explicit strategy. Verify
that one failed builder does not strand waiters or replace the last good entry.

## 5. Verify failure and concurrency behavior

Add tests that prove:

- hit and miss responses are deeply equal;
- every semantic parameter changes the key, while normalized equivalents do
  not create duplicates;
- `A -> B -> A` remains warm when the design claims per-key caching;
- a successful publisher commit changes the generation or invalidates entries;
- a failed publication preserves the last good data and cache generation;
- TTL expiry uses monotonic elapsed time;
- concurrent misses produce bounded duplicate work;
- errors and incomplete responses do not poison the cache;
- memory and entry counts stay bounded;
- multi-worker/restart behavior matches the deployment contract.

Verify through the managed API and UI after unit tests. Measure non-empty
content and payload shape, not only HTTP status.

## 6. Interpret the draft-pool case

One measured NFL draft read path showed why a cache win is not enough:

- the full pool aggregated 4,507 players and returned 2,880,077 bytes;
- repeated cached pool requests still took about 100-145 ms to serialize and
  transfer the full payload;
- a draft-board request took 3.87 s cold and 19 ms on the same-key hit;
- `rank -> projection -> rank` made the last rank request miss again at 310 ms
  because only one key/payload slot existed;
- the browser virtualized the list to roughly 34 mounted rows, which did not
  reduce API work or bytes;
- the response also depended on player identity/status, prior logs, snaps,
  schedule, D/ST, ADP, projections, ranks, and depth data, so a comment naming
  only daily draft ingests was not an invalidation proof.

The durable conclusion is:

1. Shape and paginate the list contract before retaining the full payload.
2. Inventory all dependencies and writers.
3. Tie cache generations to successful publication when freshness matters.
4. Use bounded per-key storage only if alternating keys must remain warm.
5. Accept the optimization only after correctness, schema-current tests,
   payload, latency, invalidation, concurrency, and memory gates pass.
