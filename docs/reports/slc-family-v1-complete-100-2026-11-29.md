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
