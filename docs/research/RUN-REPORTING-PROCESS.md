# Run reporting process

Use this for every simulation run: a single game, a slate, or a sweep. Raw outputs take the most space. Save the insights and the key data first. Then archive or delete the raw files.

## Before the run

1. Check free space on the fast host and on this machine.
2. Estimate output size. A 1,000-seed game with box scores is about 1 GB. A slate is many games.
3. Export only what the report needs. Use box scores only when a report needs player or game detail. Skip play-level exports unless a specific audit needs them.
4. Write the run folder name as `<scope>-<model>-<date>`, for example `week11-he-2026-11-22`.
5. Record the command, input file checksums, code commit, and seed range before starting.

## During the run

- Log progress and errors to a file in the run folder.
- Do not start a second run that writes to the same folder.

## After the run (required before any deletion)

1. Write the report: `docs/research/<scope>/REPORT.md`. Include the question, the result, the validation status, and what it does not show.
2. Save the manifest: `manifest.json`. Include the command, code commit, input checksums, seed list, validation counts, and missing outputs.
3. Save the small key data as plain files, unarchived: a summary JSON and one line per game (teams, final score, key stats). Keep them in the run folder on the fast host, next to the archive.
4. Transfer the summaries, manifest and grading inputs to this machine. Grade the run here against the actual results, if they exist. Save the grades in the repo.
5. Commit the report, manifest, summary, and grades. Push when the user asks.

## Raw outputs

1. Archive raw box scores, seed files, and logs as one `.tar.gz` per run, on the fast host, in `/root/runs/archives/`.
2. Check the archive on the fast host: test it with `gzip -t`, count the files, and compare each file's size and sha256 with its source.
3. Archives stay on the fast host. Do not move archives to this machine.
4. Keep summaries unarchived. Summary JSON, manifests, reports, grades and `.md` files stay in place and are never put in the archive. Small files (under 100 KB) and `.git` folders also stay in place.
5. Delete the raw files on the fast host only after the report is saved, the archive checks out, and the user says yes.

## Deletion rule

Never delete raw outputs without the user's OK. Never delete an archive on the fast host without the user's OK. Never delete the walk-forward or frozen databases without the user's OK.

## Canonical SLC evaluation (candidate implementation)

Use `scripts/nfl_sequence/evaluate_runs.py`, not a new per-week extraction script.
The maintained family runner invokes it at terminal closeout, including blocked batches.
The simulation manifest remains authoritative for execution status; evaluation-status.json
records reporting success/failure separately. New manifests retain planned jobs so
unattempted seeds can be identified rather than counted as simulation failures.

For existing batches, run on the host that already holds the artifacts:

```sh
lp-python scripts/nfl_sequence/evaluate_runs.py \
  --manifest /path/to/manifest.json \
  --archive /root/runs/archives/the-run.tar.gz \
  --out /path/to/new-evaluation
```

Repeat --manifest, --archive or --root to evaluate multiple families or relocated
chunks together. Only report bytes matching manifest hashes are accepted.
Archives are read without extracting or moving them. No simulation is started.
The output is a new directory; old forecasts and evaluations are not overwritten.

- `seed-facts.jsonl.gz`: compact seed-aligned scores, player/team facts, eligibility,
  supported boxscore schema, errors and reconciliation.
- `summary.json`: provenance, per-model/game coverage, score distributions, player
  and team means, descriptive common-seed comparisons and available grades.
- `REPORT.md`: concise human-readable table and manifest status.

After a game ends, grade the same extracted facts without accessing the raw runs:

```sh
lp-python scripts/nfl_sequence/evaluate_runs.py \
  --facts-from /path/to/new-evaluation \
  --actuals /path/to/verified-actuals.json \
  --markets /path/to/frozen-markets.json \
  --out /path/to/new-grade
```

Actuals are keyed by game_id, with source provenance, integer home_points/away_points,
and a players map keyed by GSIS ID. Each player carries canonical team, played
(true/false/null) and stats using the canonical field names exported in seed facts.
Only put explicit zeroes where the final box score or official participation evidence
establishes zero. Missing or unresolved rows stay missing. This candidate does not
yet automatically assemble official actuals from LP's database/gamebook sources.
Markets are keyed by game_id, each a list of quotes with gsis_id, stat, line, source
and offset-aware captured_at. Quotes later than the forecast cutoff are refused;
pushes are reported separately and Brier excludes actual pushes and unknown/DNP
settlements. Win Brier uses half a tie for both forecast and actual; labels distinguish
strict win probability. Fantasy uses Opportunity V1's scoring basis (no returns or
two-point scores). Individual missing fields never become manufactured zeroes.

### Weekly runs without a family manifest (V1.5, V2 Simplified, V1 Complete)

One command grades every finished game of a week. Run it on the fast host, where the outputs are:

```sh
python3 scripts/nfl_sequence/evaluate_runs.py \
  --report-dir /root/runs/week-NN/slc-family-100-<date>/out \
  --v1c-rows "V1 Complete main (<sha>)=/root/runs/week-NN/v1c/out/<sha>/rows.jsonl" \
  --v1c-rows "V1 Complete dev (<sha>)=/root/runs/week-NN/v1c/out/<sha>/rows.jsonl" \
  --games-csv games.csv --season 2026 --week NN --out /root/runs/week-NN/report/eval-<date>
```

- `games.csv` is the nflverse games file (github.com/nflverse/nfldata, data/games.csv). It gives final scores and closing lines. Games with no final score are left out.
- `--report-dir` reads `<game>/<model>.json.gz` and skips smoke files.
- `--v1c-rows` counts a V1 Complete seed when the game completed. The score-quality check is not applied. The number of seeds that passed it is kept.
- REPORT.md gets a "Game grades" table: Brier, margin and total error, win, cover and over, and the market row.
- Do not write a new per-week grader. Rerun this command when more games finish.

Current support: the manifest-driven SLC family runner and embedded boxscore-3/6
formats of the five Week 13 statistical models. Existing V1 Complete, CEG, other
portable runs and historical summary-only artifacts require explicit verified adapters.
A common seed ID is not proof of an identical random stream. The implementation
must be verified on the actual archived TNF run before adoption as the production
reporting gate. Large-slate memory and throughput are not yet established.
