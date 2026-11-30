---
name: run-reporting
description: MUST load before starting, reporting on, archiving, or deleting any simulation run (single game, slate, or sweep), and before deleting any run output folder or archive on the fast host or this machine. Saves the insights, manifest, summary, and grades first; archives raw outputs on the fast host; transfers results to this machine for grading; deletes only with the user's OK.
---

# Run reporting and storage

Raw run outputs take most of the space. Save what we need first. Then archive, then delete.

The full runbook is `docs/research/RUN-REPORTING-PROCESS.md`. Follow it.

## Before a run

1. Check free space on the fast host and this machine.
2. Estimate size. A 1,000-seed game with box scores is about 1 GB. A slate is many games.
3. Export only what the report needs. Skip play-level exports unless an audit needs them.
4. Name the run folder `<scope>-<model>-<date>`.
5. Record the command, input checksums, code commit, and seed range before starting.

## After a run (before any deletion)

1. Write `docs/research/<scope>/REPORT.md`: question, result, validation, and what it does not show.
2. Save `manifest.json`: command, code commit, input checksums, seed list, validation counts, missing outputs.
3. Save a summary JSON and one line per game (teams, final score, key stats), unarchived, in the run folder on the fast host.
4. Transfer the summaries and manifest to this machine. Grade against the actual result here, if it exists.
5. Commit the report, manifest, summary, and grades. Push only when the user asks.

## Raw outputs

1. Archive raw box scores, seed files, and logs as one `.tar.gz` per run, on the fast host, in `/root/runs/archives/`.
2. Verify the archive on the fast host: `gzip -t`, file count, and each file's size and sha256 against its source.
3. Archives stay on the fast host. Never move archives to this machine.
4. Summaries stay unarchived: summary JSON, manifests, reports, grades, `.md` files, small files (under 100 KB) and `.git` folders are never put in the archive.
5. Delete host copies only after the report is saved, the archive checks out, and the user says yes.

## Never

- Delete raw outputs without the user's OK.
- Delete an archive on the fast host without the user's OK.
- Move an archive to this machine.
- Delete the walk-forward or frozen databases without the user's OK.
- Run two jobs that write to the same folder.
