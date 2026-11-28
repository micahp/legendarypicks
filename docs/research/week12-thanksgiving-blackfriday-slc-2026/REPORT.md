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

The DEN–PIT 500-seed family run is complete for V1.6, Frozen V2, Simplified V2, Support-Aware V2, Soft Conditioning V2 and Frozen CEG (seeds 300001–300500); V1's separate 500/500 run is also included. V1 Complete was intentionally excluded. The LP schedule API reports actual DEN 5, PIT 27 (total 32), kickoff `2026-11-27T20:00:00Z`. The frozen snapshot file SHA-256 is `af7d7ad6b18bf2e2c528848655620b2eb9b817e5f1724cb03f054849db383293`; its evaluation class is `exploratory_replay` and `snapshot_verified=false`, so these are not verified prospective forecasts. The run manifest SHA-256 is `60483f4682accd97c089b4088e847b23650f9644ce4845da37bae55bb9b6a640`, run ID `2026_12_DEN_PIT-20261127T235354Z-af7d7ad6b18b-4core-continuation`, completed at `2026-11-28T05:38:22Z`.

| Model | Valid games | P(PIT wins) | Mean DEN | Mean PIT | Mean total | Prop rows graded | Prop Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| V1 | 500/500 | — | — | — | — | 76/85 | 0.394 |
| V1.6 | 499/500 | 0.315 | 22.41 | 16.42 | 38.83 | 76/85 | 0.300 |
| Frozen V2 | 500/500 | 0.336 | 22.57 | 17.10 | 39.67 | 76/85 | 0.377 |
| V2 Simplified | 500/500 | 0.416 | 19.79 | 17.27 | 37.06 | 76/85 | 0.385 |
| V2 Support-Aware | 500/500 | 0.388 | 17.79 | 15.19 | 32.97 | 76/85 | 0.368 |
| V2 Soft Conditioning | 500/500 | 0.420 | 19.93 | 17.29 | 37.22 | 76/85 | 0.380 |
| Frozen CEG | 500/500 | 0.436 | 21.98 | 20.56 | 42.53 | unavailable | unavailable |
| V1 Complete (partial) | 532/541 recovered | 0.709 | 10.67 | 18.81 | 29.48 | 76/85 | 0.379 |

V1.6 seed `300048` is a `simulation_error`: `FootballAssertionError: ILLEGAL_STATE: sack_fumble_lost loss -5 carries the ball past its own goal line` (Q2, play 66, state yardline 96). The complete recorded exception/context is in the results JSON; the shard did not preserve a traceback. The seed remains failed and was not replaced. All other listed models completed every requested seed. Frozen V2 used RNG-v2 root `6521b7fe95ac4dd7ca59a81e4fbedd810f027c9cdcf754953de4f9f502413d3c`; all three conditioning arms used the shared root `10c69c41e9720e732c9139be30e72536961d12b0e577555c74678c79dc533eaf`. The variants share the V2 base package and differ by their registered configuration hashes; identities and per-shard output hashes are in the results artifact.

The LP props API provided 4,574 DEN–PIT quote records. We retained the 4,328 pre-kickoff records for the same 14 canonical markets used by the existing prop comparison; the latest selected quote was at `2026-11-27T19:35:43Z`, before kickoff. For each player-market-source, the grader takes the latest over-side line before kickoff and uses the median across sources. It joins the model projections to the LP settled actuals by player, team and market. Of 104 resulting player-market consensus lines, 85 matched a simulated player distribution; 76 had settled actuals and were graded, with 9 left ungraded because the LP game-props API had no actual value. Pushes are excluded from Brier. These are retrospective single-game measurements, not model-selection evidence. V1's score distribution was not retained in its existing box-score-only export, hence its dashes above. Frozen CEG has no player-level box scores and cannot produce player props.

The combined per-seed box-score export has 2,999 rows: 500 V1, 499 V1.6 and 500 for each V2 arm. The player-prop distribution artifact retains value histograms, means and standard deviations; the separate grades artifact includes consensus market lines, empirical P(over), actual outcome and Brier for each matched player-market row.

Results and prop artifacts: [per-seed scores, failures, run identities and hashes](DEN-PIT-family-500-results.json), [player-prop distributions](DEN-PIT-family-500-player-prop-distributions.json.gz), [graded player props](DEN-PIT-family-500-player-prop-grades.json), [pregame market quote capture](DEN-PIT-pregame-prop-market-capture.json.gz), and [per-seed player box scores](DEN-PIT-family-500-player-boxscores.jsonl.gz). SHA-256: results `96abe3ee85e2f84fe227cf219738b84c35a5d90813b057b61c3f1b789eccdd7f`; prop distributions `02af9db4ba4ea8a0a986a8ac9abf1e66380ec054e13110b2f37da874e1f20504`; prop grades `f8908bc6ffe97bf5b7b6b45b055cd19b54f26880d619170c551b83d90248b6cc`; market capture `c7e585934a600752e6882292d628f240417183ac2450701b2d01513cf973d70c`; combined box scores `48c916d8696335a5ca5764251745c4a52b1b11484cc949168ce2535d7158ba63`. The full manifest, run shards and logs remain on the fast host under `/root/runs/week-12/games/2026_12_DEN_PIT/family-500-no-v1complete-20261127/`; the large 559 MB Soft Conditioning full-record ledger was not copied into the repository.

Player box-score exports: [V1, 500 seeds](DEN-PIT-V1-player-boxscores-seeds-300001-300500.jsonl.gz), SHA-256 `8479ad1085d32fe8390fd815a9b07e53e5ddec6a1f01aa196abe2babe5d3b665`; and [V1 Complete, 541 recovered attempts](DEN-PIT-V1-COMPLETE-player-boxscores-partial-541.jsonl.gz), SHA-256 `a28d1246c2b6b0f08b13570777671852bcb260fb605bdffd9a290c38af35a616`. Each line contains one seed's player statistics; V1 Complete also retains team statistics and game-validity fields. Both extracted files contain the expected number of JSONL rows and pass gzip integrity validation. The original V1 Complete source stream itself remains truncated.

The separate 1,000-seed V1 Complete DEN–PIT run was paused after 541 emitted seed records. A direct audit recovered **532 valid completed games** (509 regulation and 23 overtime) and **9 blocked attempts**: 2 `fractional_penalty_state_not_supported_by_integer_game_state`, 4 `goal_line_gain_needs_offensive_touchdown_fact`, and 3 `play_yardage_crosses_end_line`. The compressed attempt stream lacks its final gzip trailer, but all 541 JSONL records were recovered before the truncation error. This remains a partial run, not a completed 1,000-game batch. Its manifest, stream and stack trace are preserved at `/root/runs/week-12/games/2026_12_DEN_PIT/family-1000-early-capture-20261127T172208Z/2026_12_DEN_PIT-20261127T191433Z-af7d7ad6b18b/`.

### V1 Complete cross-family comparison (2026-11-28)

Independent recomputation from the committed V1 Complete gzip export (CRC32 and uncompressed-length checks passed): all 541 unique seeds 300001–300541 recovered, 532 complete records, 9 failed; 377 PIT wins, 146 DEN wins, 9 ties. Mean DEN/PIT points 10.6673/18.8083; total 29.4756. Binary outright-PIT-win Brier against the actual PIT win is 0.084887. Restricting to the same 500 attempted seed IDs as the statistical arms gives 491 completed games, 349 PIT wins, 8 ties, P(PIT win) 0.710794, mean DEN/PIT 10.8391/18.8676 and Brier 0.083640. These are different engine streams, not paired causal draws; the 1000-attempt V1 Complete run is unfinished.

For the same 85 player/team/market consensus lines in the committed grades artifact, all players matched a unique normalized name/team to a GSIS ID appearing in the 532 valid records. Used the existing 14 market definitions in `scripts/props_sim_comparison.py` (including its existing total_touchdowns definition), zero for missing stat fields or a previously identified player absent in an individual game, and strict P(stat > line) over 532 games. No missing actuals imputed: 76 settled nonpush lines, nine ungraded. V1 Complete prop Brier 0.378598 versus V1 0.393991, V1.6 0.299535, Frozen V2 0.377220, Simplified 0.384611, Support-Aware 0.367941, Soft 0.379994. This reproduces the comparison's existing market semantics, not independent validation of settlement or roster evidence.

Despite the best outright-win Brier and lowest absolute score-margin error of the arms with retained scores, V1 Complete's player distributions are severely unrealistic: Bo Nix averaged 87.32 attempts, 1.20 completions and 19.53 passing yards (actual 40/22/169); Mason Rudolph 83.00 attempts, 0.30 completions and 8.33 yards (actual 15/9/142). The zero probability of exceeding either QB's high passing-yard line happens to be correct in this game; that is not a meaningful football realism success. The single matchup and unverified snapshot do not justify promoting a model. V1 score totals remain unavailable in the committed box-score-only artifact; no score estimate invented. No reruns or model changes were made for this comparison.
