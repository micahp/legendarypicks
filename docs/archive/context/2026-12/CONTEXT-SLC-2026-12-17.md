# 2026-12-17 — Week 14 statistics, SLC baseline and unified legality repair

Historical Central-time handoff. Repository/PR source inspected; report measurements not independently rerun. LP dev gameplay/model checkpoint for documented reports [024f2dac](https://github.com/micahp/legendarypicks/commit/024f2dac). No new LP runtime/production pin.

## Published Week 14 evaluation
[Engine comparison](../../../evaluation/week-14-engine-compare/ENGINE-COMPARISON.md), [pace stats](../../../evaluation/week-14-engine-compare/PACE-STATS.md), [statistical family comparison](../../../evaluation/week-14-engine-compare/VS-SLC-FAMILY.md).

| Metric (per team unless noted) | V1 Complete main c7c2005 | Actual Week 14 |
|---|---:|---:|
| Points | 61.0 | 24.7 |
| Drives | 19.6 | 10.5 |
| Points/drive | 3.10 | 2.35 |
| Plays/drive | 4.1 | 5.9 |
| Scrimmage plays | 81.2 | 62.1 |
| Yards/carry | 8.4 | 4.3 |
| Stuffed runs | 36% | 17% |
| Plays 20+ yd | 22% | 6% |
| Completions | 50% | 65% |
| Fourth-down conversions | 28% | 49% |
| TD drives | 40% | 26% |
| Sacks | 0 | 2.4 |
| Field goals made | 76% | 88% |

150 games per engine; actual 15 matches. Median release 1.03 s, from three live replay games per engine only. Earlier fourth-down 8% estimate invalid: raw first_down flag absent, use next legal state and cross-check yards, penalties and turnovers. 469ff1d and c7c2005 match; 79af483 and 523823a match; bc8b58a and 9eb885f nearly match. Legacy split with fixed calls cannot stand in for unified execution.

Statistical V2 six variants (600 valid Week 13 KC–LA games, not matched Week 14): 24.1 points, 10.2 drives, 68.9 plays, 4.4 YPC, 67% completions, 5% plays 20+, 53% fourth-down conversions, 0.6 sacks/team. Useful aggregate baseline, not same-game forecast comparison. V1/V1.5/V1.6 only two seeds each; failed 100-seed runtime-lock run produced no games. Do not infer full-family offline parity or forecast superiority.

## Already existing integration
9dba9bd9 (pass), 0c6f07b2 (run), 6547425a (defensive shell) confirmed ancestors of LP dev. Nested full-game runner permits expanded pass/run on exact unified path; top-level slc_cli launcher did not forward flags. Team-specific playbook selection not connected to these research uniform selections; defense and formation remain fixed. Use existing interfaces rather than reimplementing.
 
Gridiron research [b8115fd](https://github.com/micahp/gridiron-physics/commit/b8115fd) contains saved stats and manifest. Original Week 12 panel: split fixed 58.6 points/team, unified/exact fixed 49.8; expanded pass 38.8 (6/10 complete), expanded pass/run 45.0 (9/10). Unified/exact fixed reduces 20+ yard runs 19.4%→2.9%; pass breadth restores sacks and cuts median YAC from 12 to 3. No causal isolation of exact placement from unified executor; incomplete arms subject to selection bias.

## PR #47 legality fix — no production change
Gridiron [PR #47](https://github.com/micahp/gridiron-physics/pull/47) merged into dev 9147691; main remains c7c2005. Four fixes: invalid DPI spot, strip sack sacker attribution, route targets, defender man/zone targets. On final head 9db0882, LP 3ac0f638 own gate, matched 5 Week 12 games ×2 seeds per arm:
- Expanded pass: 6/10→10/10 complete, 3 high-score failures, 4.3% sacks/dropback.
- Expanded pass + run: 9/10→10/10 complete, 5 high-score failures, 5.5% sacks/dropback.
- 20/20 complete with 0 legality errors; 8/20 still failed scoring check. No claim of 20/20 accepted or forecast improvement. No LP repin. Raw rerun outputs remain on remote host. [Gridiron detail and visual](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-17.md).

## Next
Audit clock consumption/drive terminations and 4th-down selection before new tuning; saved legacy games report 651/813 go choices below best estimated alternative, 97 FG attempts 60+ yards in 100 games. Explicitly distinguish intended softmax exploration from malformed EV. Restore team-specific play calling using existing playbook inputs and admitted combinations; retain exact legal gate, original witnesses, stable inputs, and full-game balance criteria. Reassess release timing by concept and pressure only after integration. No new batch, branch merge or repin authorized by these notes.
