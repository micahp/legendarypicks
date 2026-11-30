# Thanksgiving 2026 SLC run results

Status at 2026-11-27 11:38 CT. These are retrospective runs for the completed Nov 26 games. The six statistical SLC arms and frozen CEG results were already published for CHI–DET and PHI–DAL. V1 Complete has now finished 100 attempts for all three Thanksgiving games; failed seeds remain in the evidence and were not replaced.

## Actual results and forecast summary

Actual scores were read from the Legendary Picks scoreboard API. Player box scores were graded against `nflverse_weekly` game logs. Per-seed outcomes, player prop lines and grading rows are in [`grades.json`](grades.json).

### 2026_12_CHI_DET

Kickoff: 2026-11-26T18:00:00+00:00 UTC. Actual: CHI 39, DET 35 (total 74).

| Model | Valid | P(home wins) | Mean away | Mean home | Mean total | Prop lines graded | Prop Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | 100/100 | 0.660 | 21.9 | 26.9 | 48.8 | 87 | 0.280 |
| v1.6 | 100/100 | 0.580 | 24.2 | 25.7 | 49.9 | 87 | 0.252 |
| v2_frozen | 100/100 | 0.640 | 22.6 | 26.6 | 49.2 | 87 | 0.222 |
| v2_simplified | 100/100 | 0.540 | 23.5 | 25.2 | 48.7 | 87 | 0.244 |
| v2_support_aware | 100/100 | 0.590 | 20.0 | 22.2 | 42.2 | 87 | 0.267 |
| v2_soft_conditioning | 100/100 | 0.670 | 21.7 | 26.2 | 47.9 | 87 | 0.237 |
| v1_complete | 89/100 valid | 0.551 | 16.4 | 18.8 | 35.3 | 87 | 0.472 |

Actual total error is model mean total minus actual total (74); actual home-margin error is model mean margin minus actual home margin (-4). The detailed values are included per model in `grades.json`. Each run requested seeds 300001–300100. Latest pregame prop over lines were aggregated as the median across sources, using each source's latest quote captured before the scheduled kickoff; empirical P(over) comes from the simulated player box scores. Brier excludes pushes. Supported prop coverage is 87 graded player-market rows from 130 unique pregame quote lines for CHI–DET; this is a limited single-game retrospective grade, not evidence of model selection.

### 2026_12_PHI_DAL

Kickoff: 2026-11-26T21:30:00+00:00 UTC. Actual: PHI 39, DAL 38 (total 77).

| Model | Valid | P(home wins) | Mean away | Mean home | Mean total | Prop lines graded | Prop Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | 100/100 | 0.380 | 26.3 | 23.4 | 49.7 | 86 | 0.308 |
| v1.6 | 100/100 | 0.490 | 21.0 | 21.6 | 42.6 | 86 | 0.290 |
| v2_frozen | 100/100 | 0.560 | 21.4 | 22.1 | 43.5 | 86 | 0.335 |
| v2_simplified | 100/100 | 0.600 | 19.3 | 23.0 | 42.3 | 86 | 0.331 |
| v2_support_aware | 100/100 | 0.640 | 18.4 | 21.1 | 39.5 | 86 | 0.348 |
| v2_soft_conditioning | 100/100 | 0.600 | 20.7 | 22.6 | 43.3 | 86 | 0.333 |

Actual total error is model mean total minus actual total (77); actual home-margin error is model mean margin minus actual home margin (-1). The detailed values are included per model in `grades.json`. Each run requested seeds 300001–300100. Latest pregame prop over lines were aggregated as the median across sources, using each source's latest quote captured before the scheduled kickoff; empirical P(over) comes from the simulated player box scores. Brier excludes pushes. Supported prop coverage is 86 graded player-market rows from 132 unique pregame quote lines for PHI–DAL; this is a limited single-game retrospective grade, not evidence of model selection.

## Frozen CEG

Frozen CEG completed 100/100 valid full games for both matchups (seeds 300001–300100). It emitted no player lines, so CEG player props are unavailable.

| Game | P(home wins) | Mean away | Mean home | Mean total | Actual |
|---|---:|---:|---:|---:|---|
| CHI–DET | 0.500 | 22.8 | 22.1 | 44.9 | CHI 39, DET 35 |
| PHI–DAL | 0.450 | 22.1 | 22.0 | 44.1 | PHI 39, DAL 38 |

Per-seed scores and artifact/source hashes are in each `ceg_frozen/summary.json` and `manifest.json`. The umbrella runs also contain failures for other models; this section reports only the individually completed CEG arms.

## V1 Complete

Each Thanksgiving game used 100 attempts (seeds 300001–300100), four workers, pinned code `41680940cb61749dd91c4e04ba374a9df8952600` and package `1b5a4369aa69f7fb739463d17fbc19c6ed7c307265e1368639fc812d795593a1`. No failed seed was replaced. Completed legal game counts are CHI–DET 89/100, PHI–DAL 91/100, and KC–BUF 85/100. These are execution and grading results, not evidence of forecast readiness.

| Game | Valid games | P(home wins) | Mean away | Mean home | Mean total | Prop rows | Prop Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| CHI–DET | 89/100 | 0.551 | 16.44 | 18.83 | 35.27 | 87 | 0.472 |
| PHI–DAL | 91/100 | 0.692 | 13.62 | 20.55 | 34.16 | 86 | 0.455 |
| KC–BUF | 85/100 | 0.824 | 10.51 | 23.29 | 33.80 | 86 | 0.225 |

Failure seeds, named blockers and exception stack traces are in each game's `failures.json`. Full play diagnostics and all attempts remain in the raw archives listed in `raw-archive-checksums.json`. Player prop lines and per-seed scores are in `grades.json` and each V1 Complete `summary.json`. Prop Brier excludes pushes and uses valid games only.
## Coverage and storage

The latest completed six-model results cover CHI–DET and PHI–DAL only; no completed 100-seed six-model KC–BUF batch was found. V1 Complete is the only current 100-seed sequence covering all three Thanksgiving games. CEG results are identified above. Raw run archives are kept under `/root/runs/week-12/games/<game>/raw`; the two completed six-model archives passed `gzip -t` and each contains 20 files. Raw host outputs have not been deleted.

These retrospective runs use frozen Nov 26 game inputs and must not be presented as prospective forecasts. No model was tuned or promoted from these results.

## Black Friday: DEN–PIT

### V1 Complete updated-engine 100-seed replay

The November 28 replay attempted seeds 300001–300100 using LP `5564a0c0a03104c167c03d859a43858039b8f9bf` and Gridiron `1cb375c6d95bdb24caea263f5d41801016ef173f`. The package SHA-256 is `1ae5b6848b8973ddff7fe74dba7bc079607457fdae07ca5a3e8bdcbc5c61c33a`; the frozen snapshot file SHA-256 is `af7d7ad6b18bf2e2c528848655620b2eb9b817e5f1724cb03f054849db383293`. This is a retrospective research replay, not a verified prospective forecast. The package was executed with the explicitly enabled research replay option; that temporary runner option was subsequently removed from local development and is not part of the committed runtime.

| Measure | Result |
| --- | --- |
| Attempts | 100 |
| Valid completed games | 96 |
| Blocked games | 4 |
| Denver wins / Pittsburgh wins / ties, valid games | 28 / 67 / 1 |
| Mean Denver / Pittsburgh points, valid games | 10.50 / 19.53 |
| Bo Nix mean attempts / completions / passing yards | 87.24 / 0.94 / 15.30 |
| Mason Rudolph mean attempts / completions / passing yards | 82.73 / 0.29 / 7.29 |

The passing results remain substantially unrealistic, so game completion does not establish football realism or forecasting readiness. The prior partial run averaged 10.67 Denver points and 18.81 Pittsburgh points over 532 valid games; it used a different engine revision and a different sample size, so this is not a controlled estimate of the engine change.

The four blocked seeds were `300016` (`fractional_penalty_state_not_supported_by_integer_game_state`), `300074` and `300097` (`goal_line_gain_needs_offensive_touchdown_fact`), and `300091` (`play_yardage_crosses_end_line`). No failed seeds were replaced. The compact [results and player box scores](DEN-PIT-v1-complete-5564a0c0-100-results.json) include all attempts and have SHA-256 `7e802a5e463902774ec413e629832a18ed892657cdf71dbd5bfa1ad3f32ca136`. Full per-seed records remain on the fast host at `/root/runs/week-12/smoke-v1-complete-20261128/den-pit-5564-100-attempts.jsonl.gz`.

The DEN–PIT pregame snapshot is frozen at SHA-256 `af7d7ad6b18bf2e2c528848655620b2eb9b817e5f1724cb03f054849db383293`. The 500-seed lineup is V1, V1.6, Frozen V2, Simplified V2, Support-Aware V2, Soft Conditioning V2 and Frozen CEG (seeds 300001–300500); V1 Complete is intentionally excluded. V1 has completed 500/500 valid games. The per-seed V1 and partial V1 Complete player box scores are included as linked compressed JSONL files below. The remaining models run sequentially, two concurrent 125-seed shards at a time to stay within host memory. V1.6's initial package selection failed before executing seeds because its code pin disagreed with the portable registry. A four-shard retry was then OOM-killed: each V1.6 process reached about 2.6 GB RSS. The current retry uses the registry-matched V1.6 package at commit `1bb3bd50` (SHA-256 `6cf1e83677dc325632c49b2659de3ab04c856fc63d44b19fccc26a6f674f03a2`) and two concurrent shards. Frozen CEG player-line output is not yet verified for DEN–PIT. Live manifests, shard outputs and logs are on the fast host under `/root/runs/week-12/games/2026_12_DEN_PIT/family-500-no-v1complete-20261127/`.

Player box-score exports: [V1, 500 seeds](DEN-PIT-V1-player-boxscores-seeds-300001-300500.jsonl.gz), SHA-256 `8479ad1085d32fe8390fd815a9b07e53e5ddec6a1f01aa196abe2babe5d3b665`; and [V1 Complete, 541 recovered attempts](DEN-PIT-V1-COMPLETE-player-boxscores-partial-541.jsonl.gz), SHA-256 `a28d1246c2b6b0f08b13570777671852bcb260fb605bdffd9a290c38af35a616`. Each line contains one seed's player statistics; V1 Complete also retains team statistics and game-validity fields. Both extracted files contain the expected number of JSONL rows and pass gzip integrity validation. The original V1 Complete source stream itself remains truncated.

The separate 1,000-seed V1 Complete DEN–PIT run was paused after 541 emitted seed records. A direct audit recovered **532 valid completed games** (509 regulation and 23 overtime) and **9 blocked attempts**: 2 `fractional_penalty_state_not_supported_by_integer_game_state`, 4 `goal_line_gain_needs_offensive_touchdown_fact`, and 3 `play_yardage_crosses_end_line`. The compressed attempt stream lacks its final gzip trailer, but all 541 JSONL records were recovered before the truncation error. This remains a partial run, not a completed 1,000-game batch. Its manifest, stream and stack trace are preserved at `/root/runs/week-12/games/2026_12_DEN_PIT/family-1000-early-capture-20261127T172208Z/2026_12_DEN_PIT-20261127T191433Z-af7d7ad6b18b/`.


## Sunday November 29 slate: partial run evidence

The 100-seed family batch is still running. This section records the state captured at 2026-11-29 21:44 UTC; files in the attached archive are an immutable copy of the outputs available at that time. These are post-kickoff retrospective simulations and must not be presented as pregame forecasts.

At capture, V1, frozen CEG and frozen V2 each had completed 100 valid games for all 10 scheduled matchups. V2 Simplified had completed eight matchups, was running WAS–ARI, and had one failed ATL–MIN run: 53 attempts, 52 valid games. Seed `300051` failed with `ILLEGAL_STATE: two kickoffs follow drive 25`; the runtime stopped that seed wave and did not replace it. Support-Aware and Soft Conditioning had not started. V1 Complete remained queued. The earlier V1 1,000-seed ATL–MIN run completed 1,000/1,000 valid games. The frozen V2 1,000-seed ATL–MIN run was stopped after 609 valid attempts to free capacity for the 100-seed slate; its output is partial and must not be treated as a completed 1,000-game result.

The first 100 ATL–MIN V1 seeds and first 100 frozen V2 seeds were retained as separate 100-seed cohorts with all player box scores. Four V2 seeds (300001–300004) matched full normalized records between the previous serial runner and the shared-reference four-worker runner. The four-seed comparison is a plumbing check, not a broad parity certification. Runs used four workers; each statistical run loaded its reference once and forked workers. Experimental configurations were registered before execution and not tuned from results.

Evidence files:

- `runs/2026-11-29/week12-slc-partial-2026-11-29.tar.gz` contains the saved run outputs, per-seed attempt streams, manifests, logs and progress available at capture time.
- `runs/2026-11-29/slc-publish-v2/v2-frozen-atl-min-interrupted-609.jsonl.gz` contains the interrupted V2 frozen seed records, including each seed result and player box score.
- The adjacent V1 and V2 JSON files contain the first 100 ATL–MIN seed results and player box scores. The V2 four-seed record hashes and interrupted-run manifest are also included.

The interrupted V2 run's reference and four-worker runtime hashes are recorded in its manifest and experiment output. The V2 Simplified failure is preserved in the archived attempt stream and log. These are partial research results; no candidate is promoted.


### Run progress update, 2026-11-30 00:13 UTC

The latest immutable output snapshot is `runs/2026-11-29/week12-slc-progress-2026-11-30T0013Z.tar.gz` (SHA-256 `ea985b39b5c18a0b73dfaef7b44afae5920e668fe11ee8e5df3d8a9dc00a509b`). At capture, V1, CEG and frozen V2 remained complete for all 10 games (100 valid each). V2 Simplified had completed 9 games at 100 valid each; ATL–MIN remained the one failed arm at 52/100 after seed 300051's duplicate-kickoff assertion. V2 Support-Aware had completed seven games at 100 valid each and was on SEA–SF, with 93 attempts persisted at capture. V2 Soft Conditioning had not started. V1 Complete remained queued behind the family batch. The archive includes the latest attempt streams and logs, including the partial active run. This snapshot is postgame research evidence.


### Final family batch and V1 Complete continuation, 2026-11-30 05:28 UTC

The 100-seed family queue completed at 03:22 UTC. V1, CEG, frozen V2 and Support-Aware each completed 100 valid games for all 10 matchups. Simplified completed nine matchups at 100/100; ATL–MIN stopped at 52 valid of 100 after seed 300051 failed with `ILLEGAL_STATE: two kickoffs follow drive 25`. Soft Conditioning completed nine matchups at 100/100; NE–LAC stopped at 48 valid of 100. Both failed seed streams are retained, with no replacements. The family outputs are postgame research runs.

The V1 Complete queue originally stopped after ATL–MIN returned 99 valid of 100. Seed 300084 was blocked by `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`. The remaining nine games were then started sequentially with the same frozen package and inputs. BAL–HOU was running at capture with 24 attempt records persisted; its gzip attempt stream was still open, so that in-flight stream is not a completed artifact. The ATL–MIN 100-attempt output and BAL–HOU partial output are included in the archive. The remaining V1 Complete games had not yet run at capture.

Archive: `runs/2026-11-29/week12-slc-progress-2026-11-30T0528Z.tar.gz`, SHA-256 `900f35489f59087cf39e86e990e04fb55b58801bd70694ad33a265a9d6be0bd2`.
