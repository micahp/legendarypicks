# Run the onboarding coverage audit on production data

Use the [examples and baseline](../research/onboarding/README.md) to decide what can be generated from existing evidence. This is an offline supply audit. The separate discovery_report.py measures engagement.

## Server handoff

Run once from a detached worktree on the managed production host. Do not deploy this branch, restart anything, migrate, fetch outside feeds, post articles or change dev. Return the results privately in the requesting conversation. Never send the SQLite database, environment, user data or credentials.

1. From the repo, read AGENTS.md, CLAUDE.md and the resource-check guidance. Check uptime, free -h, df -h and current jobs. Defer while the host is busy or short of memory or disk. Expect one process, a scan of players, college roster history and every retained news headline, with RAM proportional to players and distinct headlines. No API or LLM costs. No database copy is created. Use an existing consistent production backup if available. Record backup time. Never copy a live SQLite main file alone or use immutable mode on an active DB.
2. Resolve the production service's actual SQLite path from the deployed backend mount and configuration. Confirm the environment and freshness. Set PROD_DB to its absolute host path or to that existing production backup. Do not use the worktree's default DB. If uncertain, report the blocker.
3. Run these commands in Bash. Keep the printed SHA and output path. The managed Python wrapper must resolve in the worktree.

```bash
set -euo pipefail
umask 077
: "${PROD_DB:?Set PROD_DB to the verified production DB or consistent backup}"
test -r "$PROD_DB" && test -s "$PROD_DB" || exit 1
db=$(realpath "$PROD_DB")
uptime
free -h
df -h "$db" /tmp
git fetch origin refs/heads/audit/onboarding-discovery-coverage
sha=$(git rev-parse FETCH_HEAD)
out=$(mktemp -d /tmp/lp-discovery.XXXXXXXX)
echo "$sha $out"
git worktree add --detach "$out/src" "$sha"
cd "$out/src"
lp-python scripts/prior_art.py "discovery" > "$out/prior-art.txt"
(cd backend && lp-python -m unittest -v test_discovery_coverage) 2>&1 | tee "$out/tests.txt"
git rev-parse HEAD > "$out/commit.txt"
cutoff=$(date -u +%FT%TZ)
nice -n 15 lp-python backend/discovery_coverage.py --db "$db" \
  --as-of "$cutoff" --days 7 --out "$out/coverage.json" | tee "$out/summary.json"
uptime
free -h
df -h "$out"
cd "$out"
gzip -c coverage.json > coverage.json.gz
sha256sum coverage.json.gz > SHA256SUMS
gzip -t coverage.json.gz
echo "$out"
```

The tool uses mode=ro and query_only, never imports application initialization, reads up to 1,000 news rows per statement and pauses between batches. Stop on lock contention, rising production latency, resource pressure, schema failure or empty input. Do not retry by relaxing read-only mode. Each run needs a new output path. For an exact comparison window substitute `--as-of 2026-12-31T02:21:00Z --since 2026-12-29T06:00:00Z` for the rolling time flags. That freezes article eligibility only. Current rosters and subsequently edited rows cannot recreate past knowledge.

## Return packet

Attach **summary.json, coverage.json.gz, SHA256SUMS, tests.txt and commit.txt** privately to the requesting thread. Review the samples for sensitive URLs before sending. If attachments fail, paste summary.json, the named examples below and the private output location. Keep the files until receipt. Do not commit production exports. After confirmation remove only the detached worktree with git worktree remove from the original checkout.

Report live vs backup, cutoff and snapshot age, elapsed time, errors, whether data_version changed, and what could not be verified. A changed version means writes overlapped the audit. Treat it as a moving sample and repeat on an existing consistent backup before claiming a point-in-time measurement. Even an unchanged version does not establish historical availability. Check these before drawing conclusions.

- Reconcile news.rows against recent + archive + duplicates + after_cutoff + invalid_date_or_link + invalid_title_or_url. Missing counter keys mean zero recorded events. Report current and older coverage by league. Compare recent_full with recent_either and inspect the incremental team+surname matches.
- Report directory_school_rows, directory_id_context_schools, school_count and recent_schools separately. The last two include review candidates. Keep id_and_context separate from candidate_only. IDs drift across deployments. Even a matching local ID requires publisher identity verification before a public follow. Do not merge identities or write results back.
- Read player_fields and possible_other_sources. Null means column absent. Zero means no usable values measured. The table inventory lists candidate columns, not validated sources. Check actual supported bio tables or published roster payloads separately if present. Send column names, coverage counts and join semantics, never raw payloads. Distinguish birthplace, hometown, high school, college and pro market. Do not infer origins from teams.
- Inspect school_groups (school ID, league, directory or season), same_school_team, bio_probes and ut_2013_17. Specifically check Alief, Elsik, Houston, Texas 228778, Dallas + Duke, Chicago + Rutgers and Las Vegas + hockey. Empty roster history means unknown overlap. A roster season only establishes a possible playing connection, never attendance or graduation. Report absent leagues and all unsupported fields.
- Return at least one strong example, a miss and a rejected false positive when available. For each give selections, proposed fact, player ID and team evidence, why it fits, headline, source, date, news ID, URL and follow destination if verified. Check Durant vs Rockets, Tyler Austin vs Austin FC, old box scores, speculative availability and trade-driven team changes. Manually check at least ten full-name and ten incremental candidates or all if fewer. Give inspected and rejected counts by method. Do not claim overall precision from this sample.

## Reading the output

The audit scans stored headline text across all layers. It does not read article bodies, infer facts with an LLM or vet publishers, rights or social posts. It uses published and first_seen at or before the cutoff, assumes UTC for naive SQLite times, and keeps the lowest eligible ID per league and normalized headline. Similar titles can describe one event. Recent includes the window start. Archive covers older retained items. URLs and article timestamps are evidence for review only. Lists contain up to three latest samples per window per matched entity and five example players per group. Counts precede sample limits. news_leads lists every matched player. Team aliases and local word mentions are separate lead lists. A headline may match several groups. Never sum group counts as distinct articles.

Only the checked-in directory and NCAAF roster memberships supply structured school links. Directory matching uses unique league and full name plus exact normalized team, checked against local ID. Published roster names must agree with the player. Other teams come from players.team, including historical rows. All player rows are counted, regardless of activity. Ambiguous names and one-word names are excluded from player matching. Missing columns, nonmatching names, aliases, stale teams and unlinked school IDs all reduce observed supply. Treat the result as candidate coverage, never as the number of publishable facts.
