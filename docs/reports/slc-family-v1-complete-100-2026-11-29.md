# V1 Complete 100-seed slate batch and grades

Updated 2026-11-30 14:18 UTC. Ten matchups have 100 attempted seeds each. This is a retrospective diagnostic, not a pregame forecast. 

Run `slc-family-v1c-20261129-100-r1` used V1 Complete, seeds 300001–300100, four workers and player box scores. Package SHA-256: `0c4809ca3fa4728336fcc8d65288ce1663030051d9b293d1aaa39bffd0ebd3cf`. Completed simulations alone enter the probabilities below.

| Matchup | Valid / attempts | OT | Actual away–home | Simulated mean away–home | Home win probability |
|---|---:|---:|---:|---:|---:|
| ATL–MIN | 99/100 | 5 | 14–28 | 13.7–12.1 | 41.4% |
| BAL–HOU | 99/100 | 2 | 23–26 | 17.8–12.4 | 33.3% |
| LV–CLE | 95/100 | 3 | 16–13 | 15.0–18.0 | 58.9% |
| NE–LAC | 95/100 | 1 | 35–10 | 16.1–8.4 | 23.2% |
| NO–CIN | 97/100 | 2 | 9–19 | 10.9–27.5 | 82.5% |
| NYG–IND | 98/100 | 1 | 34–30 | 26.1–16.1 | 20.4% |
| NYJ–MIA | 100/100 | 4 | 23–12 | 13.1–9.9 | 33.0% |
| SEA–SF | 97/100 | 0 | 17–20 | 8.8–23.2 | 84.5% |
| TEN–JAX | 93/100 | 4 | 20–37 | 12.6–12.1 | 45.2% |
| WAS–ARI | 100/100 | 9 | 27–17 | 14.0–10.4 | 36.0% |

973 of 1,000 attempted games were valid. The source scoreboard is the Legendary Picks NFL games API. The detailed [game grades and seed failures](slc-family-v1-complete-100-2026-11-29-grades.json) include snapshot hashes and local raw-archive checksums.

## Player props

The [prop evidence](slc-family-v1-complete-100-2026-11-29-props.json) contains 4,178 graded, pre-kickoff paired sportsbook quotes across 258 game/player/market combinations, including individual lines, actuals, model probabilities and market probabilities. Model Brier score: 0.461; no-vig market Brier: 0.243. Lower is better. Multiple quotes for a player are correlated and are not independent observations.

Only supported markets, settled outcomes and matched player identities are graded. A player with no simulated box-score entry in any valid seed is excluded; an absent entry in an individual seed is treated as zero when that player appears in another seed. Pushes and unsupported markets are excluded. Each probability uses the valid-seed count for its game.

## Failed seeds

- 2026_12_ATL_MIN seed 300084: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_BAL_HOU seed 300027: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_LV_CLE seed 300025: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_LV_CLE seed 300038: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_LV_CLE seed 300063: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_LV_CLE seed 300084: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_LV_CLE seed 300090: `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state`
- 2026_12_NE_LAC seed 300014: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_NE_LAC seed 300043: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NE_LAC seed 300066: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_NE_LAC seed 300072: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NE_LAC seed 300091: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NO_CIN seed 300018: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NO_CIN seed 300028: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NO_CIN seed 300081: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_NYG_IND seed 300019: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_NYG_IND seed 300048: `autonomous_two_point_execution:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_SEA_SF seed 300003: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_SEA_SF seed 300015: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_SEA_SF seed 300049: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_TEN_JAX seed 300028: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_TEN_JAX seed 300054: `autonomous_event_transition_unsupported:play_yardage_crosses_end_line`
- 2026_12_TEN_JAX seed 300060: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_TEN_JAX seed 300081: `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state`
- 2026_12_TEN_JAX seed 300086: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`
- 2026_12_TEN_JAX seed 300095: `autonomous_event_transition_unsupported:fractional_penalty_state_not_supported_by_integer_game_state`
- 2026_12_TEN_JAX seed 300099: `autonomous_event_transition_unsupported:goal_line_gain_needs_offensive_touchdown_fact`

## Reproducibility and limitations

The runner reused the KC–BUF participation field and snap-count inputs for each matchup. Whether that reuse is valid has not been established. Treat these grades as exploratory until the game-specific input provenance is verified. These runs were started after kickoff and are not prospective forecasts. Raw archives, including player box scores and attempt ledgers, are stored on the local host at the paths in the game-grade JSON; their hashes are recorded there. No failed seeds were replaced.

## Other model results

The completed SLC family batch is graded below. The ATL–MIN V1 and frozen V2 entries are the explicitly derived first-100-seed cohorts of larger runs. CEG does not export player box scores, so player props cannot be graded for that model. V1.6 produced no completed results in this batch. Results are descriptive; the timing and snapshot provenance of each run must be assessed before calling it prospective.

| Model | Matchup | Valid / attempted | Actual away–home | Simulated mean away–home | Home win probability |
|---|---|---:|---:|---:|---:|
| ceg_frozen | ATL–MIN | 100/100 | 14–28 | 20.1–21.9 | 49.0% |
| ceg_frozen | BAL–HOU | 100/100 | 23–26 | 19.1–23.4 | 58.0% |
| ceg_frozen | LV–CLE | 100/100 | 16–13 | 20.1–21.8 | 56.0% |
| ceg_frozen | NE–LAC | 100/100 | 35–10 | 20.0–20.1 | 51.0% |
| ceg_frozen | NO–CIN | 100/100 | 9–19 | 19.9–22.6 | 55.0% |
| ceg_frozen | NYG–IND | 100/100 | 34–30 | 21.4–22.0 | 48.0% |
| ceg_frozen | NYJ–MIA | 100/100 | 23–12 | 22.5–21.0 | 46.0% |
| ceg_frozen | SEA–SF | 100/100 | 17–20 | 22.0–22.5 | 47.0% |
| ceg_frozen | TEN–JAX | 100/100 | 20–37 | 19.4–22.8 | 56.0% |
| ceg_frozen | WAS–ARI | 100/100 | 27–17 | 22.4–20.6 | 44.0% |
| v1 | ATL–MIN | 100/100 | 14–28 | 21.8–24.6 | 61.0% |
| v1 | BAL–HOU | 100/100 | 23–26 | 21.9–22.6 | 48.0% |
| v1 | LV–CLE | 100/100 | 16–13 | 18.0–20.2 | 59.0% |
| v1 | NE–LAC | 100/100 | 35–10 | 20.9–23.6 | 63.0% |
| v1 | NO–CIN | 100/100 | 9–19 | 21.6–26.0 | 61.0% |
| v1 | NYG–IND | 100/100 | 34–30 | 22.2–20.8 | 46.0% |
| v1 | NYJ–MIA | 100/100 | 23–12 | 19.6–19.7 | 48.0% |
| v1 | SEA–SF | 100/100 | 17–20 | 26.5–22.1 | 37.0% |
| v1 | TEN–JAX | 100/100 | 20–37 | 15.9–24.4 | 79.0% |
| v1 | WAS–ARI | 100/100 | 27–17 | 24.1–20.2 | 36.0% |
| v2_frozen | ATL–MIN | 100/100 | 14–28 | 19.1–23.3 | 62.0% |
| v2_frozen | BAL–HOU | 100/100 | 23–26 | 17.0–20.9 | 63.0% |
| v2_frozen | LV–CLE | 100/100 | 16–13 | 17.3–19.7 | 60.0% |
| v2_frozen | NE–LAC | 100/100 | 35–10 | 16.5–19.2 | 58.0% |
| v2_frozen | NO–CIN | 100/100 | 9–19 | 19.9–26.8 | 71.0% |
| v2_frozen | NYG–IND | 100/100 | 34–30 | 21.6–17.3 | 36.0% |
| v2_frozen | NYJ–MIA | 100/100 | 23–12 | 18.8–16.3 | 40.0% |
| v2_frozen | SEA–SF | 100/100 | 17–20 | 22.5–24.7 | 54.0% |
| v2_frozen | TEN–JAX | 100/100 | 20–37 | 16.7–24.8 | 77.0% |
| v2_frozen | WAS–ARI | 100/100 | 27–17 | 20.8–21.6 | 51.0% |
| v2_simplified | ATL–MIN | 52/53 | 14–28 | 21.9–25.5 | 57.7% |
| v2_simplified | BAL–HOU | 100/100 | 23–26 | 20.3–20.3 | 51.0% |
| v2_simplified | LV–CLE | 100/100 | 16–13 | 19.0–18.6 | 50.0% |
| v2_simplified | NE–LAC | 100/100 | 35–10 | 17.9–19.1 | 53.0% |
| v2_simplified | NO–CIN | 100/100 | 9–19 | 20.8–27.5 | 67.0% |
| v2_simplified | NYG–IND | 100/100 | 34–30 | 19.8–17.0 | 36.0% |
| v2_simplified | NYJ–MIA | 100/100 | 23–12 | 16.4–16.9 | 52.0% |
| v2_simplified | SEA–SF | 100/100 | 17–20 | 20.8–24.4 | 63.0% |
| v2_simplified | TEN–JAX | 100/100 | 20–37 | 17.8–24.1 | 69.0% |
| v2_simplified | WAS–ARI | 100/100 | 27–17 | 19.9–19.6 | 49.0% |
| v2_soft_conditioning | ATL–MIN | 100/100 | 14–28 | 21.4–22.4 | 55.0% |
| v2_soft_conditioning | BAL–HOU | 100/100 | 23–26 | 19.8–21.0 | 56.0% |
| v2_soft_conditioning | LV–CLE | 100/100 | 16–13 | 16.6–18.0 | 55.0% |
| v2_soft_conditioning | NE–LAC | 48/49 | 35–10 | 17.1–18.8 | 66.7% |
| v2_soft_conditioning | NO–CIN | 100/100 | 9–19 | 18.2–28.0 | 76.0% |
| v2_soft_conditioning | NYG–IND | 100/100 | 34–30 | 19.8–16.3 | 35.0% |
| v2_soft_conditioning | NYJ–MIA | 100/100 | 23–12 | 18.7–16.2 | 46.0% |
| v2_soft_conditioning | SEA–SF | 100/100 | 17–20 | 22.6–22.3 | 45.0% |
| v2_soft_conditioning | TEN–JAX | 100/100 | 20–37 | 17.8–26.2 | 73.0% |
| v2_soft_conditioning | WAS–ARI | 100/100 | 27–17 | 18.7–19.8 | 52.0% |
| v2_support_aware | ATL–MIN | 100/100 | 14–28 | 17.6–19.2 | 53.0% |
| v2_support_aware | BAL–HOU | 100/100 | 23–26 | 17.7–17.3 | 43.0% |
| v2_support_aware | LV–CLE | 100/100 | 16–13 | 15.3–16.3 | 53.0% |
| v2_support_aware | NE–LAC | 100/100 | 35–10 | 17.2–17.6 | 56.0% |
| v2_support_aware | NO–CIN | 100/100 | 9–19 | 17.0–24.1 | 76.0% |
| v2_support_aware | NYG–IND | 100/100 | 34–30 | 18.1–15.6 | 40.0% |
| v2_support_aware | NYJ–MIA | 100/100 | 23–12 | 16.5–13.7 | 40.0% |
| v2_support_aware | SEA–SF | 100/100 | 17–20 | 20.3–19.9 | 51.0% |
| v2_support_aware | TEN–JAX | 100/100 | 20–37 | 16.3–22.2 | 69.0% |
| v2_support_aware | WAS–ARI | 100/100 | 27–17 | 16.8–17.2 | 52.0% |

Player props use valid-seed box scores and paired pregame sportsbook quotes, using the same criteria described above, plus rushing yards and attempts when available. Multiple quotes per player are correlated.

| Model | Graded quotes | Player/game/markets | Model Brier | Market Brier |
|---|---:|---:|---:|---:|
| v1 | 6,390 | 396 | 0.302 | 0.244 |
| v2_frozen | 6,390 | 396 | 0.301 | 0.244 |
| v2_simplified | 6,390 | 396 | 0.283 | 0.244 |
| v2_support_aware | 6,390 | 396 | 0.283 | 0.244 |
| v2_soft_conditioning | 6,390 | 396 | 0.285 | 0.244 |

[Game grades, exact failures, model identities and prop summaries](slc-family-v1-complete-100-2026-11-29-other-model-grades.json). [Individual graded prop quotes (compressed JSON)](slc-family-v1-complete-100-2026-11-29-other-model-props.json.gz). The transferred raw batch archive is `/root/runs/week-12/summary/sunday-20261129/slc-other-20261129.tar.gz`; its SHA-256 is `65bf03fb4105e10ff72305deff9d1e8a795427460ca37bcac962d495241a3ab3`.
