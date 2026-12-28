# Worktree cleanup, 2026-12-28

218 Git worktrees were removed. Free disk space went from 9 GB to 57 GB. No commit was lost.

The full list is in [worktrees-removed-2026-12-28.csv](worktrees-removed-2026-12-28.csv). It has each folder, repo, branch, commit, size and backup branch.

## What was removed

| Round | Worktrees | State |
|---|---|---|
| 1 | 24 | No unsaved changes |
| 2 | 133 | No unsaved changes |
| 3 | 61 | Unsaved changes. 40 were saved first. 21 had nothing to save |

In round 3, 20 of the 21 held only files already in Git, links, or deleted files. The other one, `lp-mobile`, held only a changed `mobile/package-lock.json`.

Round 1 used a weaker check for ignored files. A later size check found only one folder with much extra data, `lp-onboarding`. Session records show that it was installed npm packages.

## Where the unsaved files are

333 files are on 40 local branches named `backup/worktree-2026-12-28/<folder name>`. Each branch is one commit on top of the commit the folder was on. Every file was compared with the original before the folder was removed.

These branches are not pushed. They exist only on the server, and so do some older branches that were never pushed. Do not delete the main repo folders or prune these branches.

## Get a folder back

Run this in the repo named in the CSV.

```bash
git branch --list 'backup/worktree-2026-12-28/*'                          # list the backups
git show --stat backup/worktree-2026-12-28/<name>                         # see the saved files
git worktree add /root/<name> <branch>                                    # open the branch again
git -C /root/<name> checkout backup/worktree-2026-12-28/<name> -- <file>  # bring back one saved file
```

If the CSV says `DETACHED`, use the commit in place of the branch and add `--detach`.

## Folders with unsaved changes that were kept

| Folder | Size | Why |
|---|---|---|
| `/root/lp-fbs-archive` | 4.2 GB | College football data. `/root/fbs-data` links to it |
| `/root/lp-slc-v1` | 2.1 GB | About 2 GB of run outputs that are not in Git, and 2 unsaved files |
| `/root/gridiron-playbooks-research` | 1.8 GB | Raw play data that is not in Git. Playcall code names this path |
| `/root/lp-slc-v2` | 0.6 GB | The cutoff capture runner uses this path. 119 unsaved files |
| `/root/lp-slc-v2-histcheck-off` | 0.6 GB | A week 15 run script uses this path |
| `/tmp/gridiron-expanded-panel` | 0.5 GB | December movement audit outputs name this path |
| `/root/gridiron-witness-infra` | 0.5 GB | A benchmark script uses this path. About 51 MB of unsaved files |
| `/root/lp-fbs-audit` | 0.4 GB | College football data. `/root/fbs-data` links to it |
| `/tmp/gridiron-panel-integration` | 0.4 GB | December movement audit outputs name this path |
| `/root/lp-v1-complete-runtime` | 0.2 GB | A week 13 run script uses this path |
| `/root/lp-nfl-allday` | 0.1 GB | Named in working notes |

Two small folders from other projects were also kept.

## Open items

- `lp-slc-v1` is the best next one to clear. Its run outputs need a checked archive first. The owner chose not to do this on 2026-12-28.
- The two folders in `/tmp` can be lost in a system cleanup.
- `docs/BACKUPS-KEPT.md` lists three pinned backups from 2026-10-25 and 2026-10-27. Their database files were not in `backend/data` on 2026-12-28. Only small `-shm` and `-wal` files were there. This cleanup did not delete them.

## Before the next cleanup

1. Skip folders that are in use, changed in the last 3 days, or named by a service, script, link or run.
2. Walk the disk and compare it with `git ls-files`. The Git version on the server misses some ignored folders when it lists them.
3. Save unsaved files to a local backup branch and compare every file.
4. Remove with `git worktree remove`. Do not delete the folder by hand.
