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
- Expanded pass: 6/10→10/10 complete, 3 historical score-threshold flags, 4.3% sacks/dropback.
- Expanded pass + run: 9/10→10/10 complete, 5 historical score-threshold flags, 5.5% sacks/dropback.
- 20/20 complete with 0 legality errors; 8/20 were flagged by the then-used score check, which the owner subsequently clarified was never authorized. No claim of all-player movement completeness or forecast improvement. No LP repin. Raw rerun outputs remain on remote host. [Gridiron detail and visual](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-17.md).

## Next
Prioritize all-position movement and interactions across offense, defense and special teams. Clock consumption, drive terminations and fourth-down selection are descriptive investigation leads; saved legacy games report 651/813 go choices below best estimated alternative, 97 FG attempts 60+ yards in 100 games. Explicitly distinguish intended softmax exploration from malformed EV. Restore team-specific play calling using existing playbook inputs and admitted combinations; retain exact legal gate, original witnesses, stable inputs, and physical/legal/causal criteria; numerical scoring targets are deferred. Reassess release timing by concept and pressure only after integration. No new batch, branch merge or repin authorized by these notes.

## Late-afternoon statistical family checkpoint (16:54 CT)

Source: [SLC-FAMILY-100-SEEDS.md at 564c5e73](https://github.com/micahp/legendarypicks/blob/564c5e73/docs/evaluation/week-14-engine-compare/SLC-FAMILY-100-SEEDS.md), branch `docs/week14-gridiron-engine-compare`; [bye-week fix eb1a24e6](https://github.com/micahp/legendarypicks/commit/eb1a24e6), branch `feat/slc-replay-finalized-snapshots-2026-12-17`. Both branches remain separate from dev at this checkpoint. [Visual](../diagrams/dec17-week14-two-tracks.svg).

- 32/120 model-matchup jobs passed, 5/15 matchups have any results, only 3/15 have all eight models. 100 seeds/job, 300001–300100. Most snapshots are finalized post-kickoff replays; BUF–GB has a verified pre-kickoff snapshot, but the report classifies no result as a forecast. No model ranking from 3–5 matchups.
- Original common-game panel (ATL–CLE, BUF–GB, CHI–MIA):

| Model | Brier | Margin error | Total error | Points/team | Blocked/300 |
|---|---:|---:|---:|---:|---:|
| V1 reconciled | .268 | 7.3 | 9.5 | 23.4 | 10 |
| V1.5 reconciled | .178 | 6.3 | 9.2 | 23.6 | 7 |
| V1.6 reconciled | .190 | 9.5 | 16.8 | 19.8 | 0 |
| V1.7 reconciled | .131 | 7.9 | 19.0 | 18.7 | 2 |
| V2 frozen TNF | .130 | 6.3 | 16.3 | 20.0 | 0 |
| V2 simplified | .182 | 7.1 | 14.5 | 20.9 | 0 |
| V2 soft conditioning | .160 | 6.1 | 15.7 | 20.3 | 0 |
| V2 support aware | .163 | 6.1 | 19.7 | 18.3 | 0 |
| V1 Complete c7c2005 (10 seeds/game) | .720 | 29.6 | 77.4 | 66.9 | n/a |
| Market | .109 | 7.2 | 13.5 | 28.2 implied | n/a |

- Six non-held variants share four games; V2 frozen .157 Brier, market .170, legacy V1 Complete .542. Sample too small for a selection decision.
- All 17 blocked V1/V1.5 seeds now complete on rebuilt packs (screenshot was 3/17). Five blocker repairs alter already-valid seed outcomes, so the 17 replays stay separate; V1 and V1.5 held pending full rerun decision. V1.7 still has 3/500 blocked (`no_supported_outcome_for_intent`).
- Week 13 byes BAL/IND/LV/NYJ caused snap-count gate to reject legitimate last-played-week data. IND–PHI preparation passed after fix; LAC–LV also covered by intended logic. DEN–NYJ still fails weak player identity; TB–BAL lacks official roster evidence. Do not weaken either snapshot gate.
- Player box scores reported saved per seed; prop grading absent. Remote grader `grade_slc.py` and raw seed outputs not independently inspected.
- **Source-review blocker:** [slc_cli.py at eb1a24e6](https://github.com/micahp/legendarypicks/blob/eb1a24e6/scripts/nfl_sequence/slc_cli.py#L886-L945) enables the schedule DB only in `prepare_source_inputs` (940–941). A separate fresh-process `run_source` calls `_read_source_inputs` (984), which revalidates counts (916–919) but does not initialize the schedule context despite verifying the pinned DB (895). [matchup_inputs.py](https://github.com/micahp/legendarypicks/blob/eb1a24e6/scripts/nfl_sequence/matchup_inputs.py#L28-L58) falls back to week-1 without that context. Therefore prepare passing does not establish fresh-process run passing. Also a missing schedule row can appear as a bye when earlier rows exist; require a complete authoritative schedule or explicit bye evidence. Reproduce prepare → independent CLI run on bye and non-bye games, verify true stale and incomplete schedule rejection, and ensure immutable pack/cutoff evidence before resuming at scale. Source inspection only; no runtime test, code fix or branch merge performed.
- Preserve the two distinct efforts: legacy physics calibration and statistical predictive evaluation on matched games. PR #47's 20/20 Week 12 legality panel is not a Week 14 predictive result. Grade the statistical family and eventually the corrected unified physics configuration on common admitted snapshots and seeds; use actual and market baselines with prospective cutoff integrity.

## Owner correction — movement first, scoring is descriptive (December 17)

The owner explicitly stated that they never authorized a score-magnitude acceptance check. The current objective is coherent player movement and interactions across offense, defense and special teams: behavior need not be perfectly lifelike, but must not be extremely unrealistic. Only after that foundation is demonstrated should the team investigate what average score is appropriate for a football video game; NFL scoring is a reference, not a mandatory video-game target.

Retain the 20/20 completed / zero legality errors and historical eight score-threshold flags as separate facts. Do not call those eight games gameplay failures merely because of points, margins or totals; do not filter or reroll legal completed games to improve the distribution. Neither the panel nor passing tests establish all-player motion quality. Keep legal score accounting, game-state, causal/physical invariants, identity, provenance and deterministic replay checks distinct and intact.

Source audit: LP [score_quality.py](https://github.com/micahp/legendarypicks/blob/31e0292/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/score_quality.py#L16-L121) hard-codes team points >=80, margin >=70, combined total >=120 and team-history tails; [simulate_autonomous_gridiron.py](https://github.com/micahp/legendarypicks/blob/31e0292/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/simulate_autonomous_gridiron.py#L91-L103) conditions acceptance on this report; [batch loop](https://github.com/micahp/legendarypicks/blob/31e0292/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/simulate_autonomous_gridiron.py#L266-L282) aborts on a score-quality error. This is an actual conflicting runtime mechanism, not just reporting terminology. Older scoring-quarantine instructions in Gridiron AGENTS.md and the December 1 protocol conflict with this correction; do not interpret them as proof of owner approval. Runtime and active rules remain unchanged by this documentation correction. A follow-up should explicitly reconcile the rules and make magnitude diagnostics advisory while retaining score-integrity validation, verifying all callers and full-game paths. No gameplay tuning, production repin or forecast qualification authorized.

Prioritize native all-position witnesses across offense (including non-ball-carriers), defense and special teams, and integrated legal plays. Review locomotion, role actions, collision/contact, possession and transitions, and extreme movement defects using synchronized traces and observable replay. Existing tests and witnesses should be reused; count unexercised roles and scenarios as unknown, not passed. Defer numerical scoring targets until the owner approves that next phase. Statistical SLC prediction/prop evaluation remains a separate research objective.
