---
name: compact-research-outputs
description: MUST load before writing any simulation, batch or research run output, before committing result files to git, and before any run that could fill the fast host disk. Keeps compact, reproducible evidence by default; raw traces only on request. Triggers on batch, run outputs, traces, disk full, results commit, large JSON, --full-traces, resume.
---

# Compact research outputs

Decision (Micah, 2026-11-25): retain the evidence, not every intermediate computation.

## Rules

1. **Compact by default.** Save per-seed outcomes, team and player statistics, drive summaries, failure details,
   validation results and replay hashes. Do not save every physical state or player movement.
2. **Evaluate traces during the run.** Compute diagnostic metrics as the simulation runs. Do not write every state to disk.
3. **Full traces only on request.** Use a `--full-traces` switch for targeted debugging. Never on by default.
4. **Reuse shared inputs.** Do not duplicate roster, participation, rating or other reference inputs per experiment.
   Point to one hashed copy.
5. **Resume, do not regenerate.** Validate existing results (counts, hashes, schema) and continue from where a run
   stopped. Skip finished games or seeds.
6. **Git holds summaries, not raw data.** Do not commit multi-megabyte raw JSON. Commit the summary, the grader output
   and the manifest (command, code commit, input hashes, seed range, validation counts).
7. **Remove redundant extracts,** but keep unique research evidence. Archive before deleting; delete only with the
   user's OK.
8. **Check disk before a run.** Estimate output size per arm and per game. Refuse to start if the free space cannot
   hold the estimate plus a margin.

## Size reference

- Full per-arm output of the V2 ablation: about 2.2 GB per model arm (the 98% disk event).
- Compact target: per-game summary plus per-seed outcomes, a few MB per arm.

## Checks before a result is trusted

- Count of seeds per game equals the requested count.
- Each game file parses and carries its manifest hash.
- No game is missing between the arm list and the output folder.

## Where this applies here

- `docs/research/slc-v2-audit/results-full/grading.json` (18 MB) is raw per-prop output. Move it off git; keep
  `compare.json` as the committed summary.
- `/root/v2-ablation/out/batch` on the fast host holds per-seed game files (112 MB). Keep summaries; archive or
  delete the per-seed files only with the user's OK.
