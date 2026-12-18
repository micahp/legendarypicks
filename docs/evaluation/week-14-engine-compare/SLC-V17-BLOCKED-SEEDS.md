# Week 14 SLC v1.7: the 5 blocked seeds, with state and stack

These are all V1.7 blocked seeds from the 100-seed run so far (9 games). Each one was rerun alone with the same snapshot, inputs and seed. Every rerun stopped at the same place with the same message. The rerun used a hook that records the stack and the game state at the stop. The saved results do not hold these details.

## What they have in common

- Error: `SamplingUnavailable: no_supported_outcome_for_intent:run:(down, '1-3', '1-9')`.
- The ball is inside the 1 yard line (0.25 to 0.5 yards from the goal) and 0.25 to 0.5 yards to go.
- The play-call model picked a **dropback**. The outcome step then picked the **run** outcome intent. The cell for down 2 or 3, distance 1-3, field 1-9 has no usable run outcome, so the engine has nothing to draw. I have not checked whether the rows are missing in the pack or removed by a filter.
- The raise is in `slc_playcall.py` line 594, in `sample`. It is a handled stop, not a crash. The engine returns it as the blocker and the seed is counted as blocked.
- The five blocker fixes do not cover it. They cover V1 and V1.5 causes.
- Rate: 5 of 900 seeds in the 9 games counted (about 0.6%). All five are at the goal line.

## Per seed

| Game | Seed | Quarter | Clock left (s) | Down | To go (yd) | Ball on (yd to goal) | Offense | Score at stop (away-home) | Score diff for offense | Drive | Play in drive stream |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ATL at CLE | 300054 | 4 | 105 | 3 | 0.25 | 0.25 | ATL (away) | 11-16 | -5 | 20 | 150 |
| BUF at GB | 300059 | 3 | 704 | 3 | 0.5 | 0.5 | GB (home) | 0-13 | 13 | 11 | 82 |
| HOU at WAS | 300098 | 2 | 725 | 3 | 0.5 | 0.5 | HOU (away) | 0-10 | -10 | 4 | 42 |
| LA at SF | 300054 | 4 | 315 | 2 | 0.25 | 0.25 | SF (home) | 10-18 | 8 | 18 | 145 |
| LA at SF | 300089 | 3 | 257 | 2 | 0.5 | 0.5 | SF (home) | 14-14 | 0 | 9 | 89 |

The score at stop comes from the saved result of the original run. The game state comes from the rerun. In all five games the score diff matches the saved score.

## Call state in the play-call step

| Game | Seed | Team on offense | Called intent | Outcome intent | Policy source | Cell total (plays) | Feasible total | Rejected keys | Score bucket |
|---|---|---|---|---|---|---|---|---|---|
| ATL at CLE | 300054 | ATL | dropback | run | score_clock_logistic_artifact | 1060 | 1060 | [] | 4 |
| BUF at GB | 300059 | GB | dropback | run | score_clock_logistic_artifact | 1060 | 1060 | [] | 13 |
| HOU at WAS | 300098 | HOU | dropback | run | score_clock_logistic_artifact | 1060 | 1060 | [] | 2 |
| LA at SF | 300054 | SF | dropback | run | score_clock_logistic_artifact | 1276 | 1276 | [] | 12 |
| LA at SF | 300089 | SF | dropback | run | score_clock_logistic_artifact | 1276 | 1276 | [] | 7 |

The rejected keys list is empty in all five, so the field goal and geometry filters did not remove the outcomes. The run outcomes for this cell were absent before any filter.

## Stack

### ATL at CLE, seed 300054

```
    raise SystemExit(main())
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1319, in main
    return args.func(args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1102, in simulate
    return simulate_portable_pack.main(run_args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 1051, in main
    return _run(args, temporary)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 889, in _run
    for row, detail, seed_record, decision_record in _seed_results(
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 512, in _seed_results
    result = run_seed(seed)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 879, in run_one
    return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 416, in _seed_result
    record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 292, in _run_seed
    record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/slc_engine.py", line 395, in play
    record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/game_state.py", line 1865, in play_game
    return _Game(seed, ref, ledger, rng, pregame_snapshot, model_seed, streams).run(max_drives).record()
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/game_state.py", line 1644, in run
    self._drive()
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/game_state.py", line 954, in _drive
    self._drive_body()
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/game_state.py", line 1492, in _drive_body
    plays, terminal = e1.simulate(start, self.model_seed * 1000 + len(self.drives), self.ref.pool,
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/e1_drive.py", line 473, in simulate
    selected_event, row, runoff, spot = sampling_policy.sample(
  File "/tmp/slc-model-runtime-x4djfgk8/scripts/nfl_sequence/slc_playcall.py", line 594, in sample
    raise e1.SamplingUnavailable(f'no_supported_outcome_for_intent:{outcome_intent}:{entry["key"]}')
```
Message: `no_supported_outcome_for_intent:run:(3, '1-3', '1-9')`

### BUF at GB, seed 300059

```
    raise SystemExit(main())
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1319, in main
    return args.func(args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1102, in simulate
    return simulate_portable_pack.main(run_args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 1051, in main
    return _run(args, temporary)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 889, in _run
    for row, detail, seed_record, decision_record in _seed_results(
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 512, in _seed_results
    result = run_seed(seed)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 879, in run_one
    return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 416, in _seed_result
    record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 292, in _run_seed
    record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/slc_engine.py", line 395, in play
    record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/game_state.py", line 1865, in play_game
    return _Game(seed, ref, ledger, rng, pregame_snapshot, model_seed, streams).run(max_drives).record()
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/game_state.py", line 1644, in run
    self._drive()
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/game_state.py", line 954, in _drive
    self._drive_body()
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/game_state.py", line 1492, in _drive_body
    plays, terminal = e1.simulate(start, self.model_seed * 1000 + len(self.drives), self.ref.pool,
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/e1_drive.py", line 473, in simulate
    selected_event, row, runoff, spot = sampling_policy.sample(
  File "/tmp/slc-model-runtime-9887myyy/scripts/nfl_sequence/slc_playcall.py", line 594, in sample
    raise e1.SamplingUnavailable(f'no_supported_outcome_for_intent:{outcome_intent}:{entry["key"]}')
```
Message: `no_supported_outcome_for_intent:run:(3, '1-3', '1-9')`

### HOU at WAS, seed 300098

```
    raise SystemExit(main())
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1319, in main
    return args.func(args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1102, in simulate
    return simulate_portable_pack.main(run_args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 1051, in main
    return _run(args, temporary)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 889, in _run
    for row, detail, seed_record, decision_record in _seed_results(
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 512, in _seed_results
    result = run_seed(seed)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 879, in run_one
    return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 416, in _seed_result
    record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 292, in _run_seed
    record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/slc_engine.py", line 395, in play
    record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/game_state.py", line 1865, in play_game
    return _Game(seed, ref, ledger, rng, pregame_snapshot, model_seed, streams).run(max_drives).record()
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/game_state.py", line 1644, in run
    self._drive()
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/game_state.py", line 954, in _drive
    self._drive_body()
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/game_state.py", line 1492, in _drive_body
    plays, terminal = e1.simulate(start, self.model_seed * 1000 + len(self.drives), self.ref.pool,
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/e1_drive.py", line 473, in simulate
    selected_event, row, runoff, spot = sampling_policy.sample(
  File "/tmp/slc-model-runtime-iey_q4zl/scripts/nfl_sequence/slc_playcall.py", line 594, in sample
    raise e1.SamplingUnavailable(f'no_supported_outcome_for_intent:{outcome_intent}:{entry["key"]}')
```
Message: `no_supported_outcome_for_intent:run:(3, '1-3', '1-9')`

### LA at SF, seed 300054

```
    raise SystemExit(main())
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1319, in main
    return args.func(args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1102, in simulate
    return simulate_portable_pack.main(run_args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 1051, in main
    return _run(args, temporary)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 889, in _run
    for row, detail, seed_record, decision_record in _seed_results(
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 512, in _seed_results
    result = run_seed(seed)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 879, in run_one
    return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 416, in _seed_result
    record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 292, in _run_seed
    record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/slc_engine.py", line 395, in play
    record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/game_state.py", line 1865, in play_game
    return _Game(seed, ref, ledger, rng, pregame_snapshot, model_seed, streams).run(max_drives).record()
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/game_state.py", line 1644, in run
    self._drive()
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/game_state.py", line 954, in _drive
    self._drive_body()
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/game_state.py", line 1492, in _drive_body
    plays, terminal = e1.simulate(start, self.model_seed * 1000 + len(self.drives), self.ref.pool,
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/e1_drive.py", line 473, in simulate
    selected_event, row, runoff, spot = sampling_policy.sample(
  File "/tmp/slc-model-runtime-xfbkeaie/scripts/nfl_sequence/slc_playcall.py", line 594, in sample
    raise e1.SamplingUnavailable(f'no_supported_outcome_for_intent:{outcome_intent}:{entry["key"]}')
```
Message: `no_supported_outcome_for_intent:run:(2, '1-3', '1-9')`

### LA at SF, seed 300089

```
    raise SystemExit(main())
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1319, in main
    return args.func(args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/slc_cli.py", line 1102, in simulate
    return simulate_portable_pack.main(run_args)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 1051, in main
    return _run(args, temporary)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 889, in _run
    for row, detail, seed_record, decision_record in _seed_results(
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 512, in _seed_results
    result = run_seed(seed)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 879, in run_one
    return _seed_result(seed, args, reference, snapshot, gs, slc_engine, rng_plan)
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 416, in _seed_result
    record = _run_seed(seed, reference, snapshot, gs, slc_engine, rng_plan,
  File "/root/runs/week-14/slc-family-100-20261217/code/scripts/nfl_sequence/simulate_portable_pack.py", line 292, in _run_seed
    record, decisions = play(seed, reference, copy.deepcopy(snapshot), **kwargs)
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/slc_engine.py", line 395, in play
    record = gs.play_game(seed, ref, pregame_snapshot=copy.deepcopy(snapshot),
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/game_state.py", line 1865, in play_game
    return _Game(seed, ref, ledger, rng, pregame_snapshot, model_seed, streams).run(max_drives).record()
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/game_state.py", line 1644, in run
    self._drive()
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/game_state.py", line 954, in _drive
    self._drive_body()
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/game_state.py", line 1492, in _drive_body
    plays, terminal = e1.simulate(start, self.model_seed * 1000 + len(self.drives), self.ref.pool,
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/e1_drive.py", line 473, in simulate
    selected_event, row, runoff, spot = sampling_policy.sample(
  File "/tmp/slc-model-runtime-4mh7jvyy/scripts/nfl_sequence/slc_playcall.py", line 594, in sample
    raise e1.SamplingUnavailable(f'no_supported_outcome_for_intent:{outcome_intent}:{entry["key"]}')
```
Message: `no_supported_outcome_for_intent:run:(2, '1-3', '1-9')`

## How these were captured

- Same pack, same snapshot, same prepared inputs, one seed, one worker, one core. The packs forbid `PYTHONPATH`, so the hook loads inside a small wrapper script instead. It only reads state when the error is created. It does not change any draw.
- The engine now records the same details itself on a block (commit `bfbe81c4` on `feat/slc-replay-finalized-snapshots-2026-12-17`). That applies only to packs built from that commit. The packs in this run use the older engine copy.

## Open question

- Why a dropback at the goal line gets the `run` outcome intent with no run rows. This looks like the scramble path (a dropback that turns into a run). I have not traced the code that switches the intent. That is the next step.
