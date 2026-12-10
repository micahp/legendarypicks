# Week 14 pregame snapshots: 10 seeds per game

## Question
Does the current engine run 10 seeds for every week 14 game, using snapshots from the ESPN-free builder?

## Result
- 15 games, 10 seeds each, 150 seeds requested.
- 12 games: 10 of 10 valid.
- 3 games: 9 of 10 valid. Each has one seed the engine blocked on purpose:
  - 2026_14_HOU_WAS: blocked_kick_kicking_recovery_outside_field
  - 2026_14_NYG_SEA: blocked_kick_outcome_unresolved:field_goal:guarded_penalty_fumble_or_review
  - 2026_14_TB_BAL: safety_free_kick_not_modelled
- No batch errors. All 15 exit codes are 0.

## Inputs
- Snapshots: built 2026-12-09 by `build_current_snapshots.py` on `dev` at 337f34c0 (builder commits da65cbc4 and 9d7b4e3f on the feature branch). Membership from the nflverse weekly roster. Kickoff from the nflverse schedule. No ESPN URLs in any snapshot file.
- Database: `backend/data/picks.dev.db`, opened read-only.

## Command
    python3 scripts/nfl_sequence/run_snapshot_seeds.py --snapshots <week-14 snapshot dir> --db backend/data/picks.dev.db --out <dir> --seeds 10

## Not shown
- Per-game result JSON files (about 0.4 MB each) are not in git. They stay in the run folder on this host.
- Model readiness is NOT_EVALUATED. This is a run check, not a forecast or a readiness gate.
- Cutoff timing: these snapshots were built for the current slate, not at each game's T-90 cutoff.
