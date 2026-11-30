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
