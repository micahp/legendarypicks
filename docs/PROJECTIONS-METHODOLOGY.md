# Projections Methodology — how season-long stats & fantasy points are projected

Reference doc. How the industry (ESPN, FantasyPros, PFF, EstablishTheRun; ZiPS /
Steamer / PECOTA / THE BAT in baseball) actually builds full-season stat and
fantasy projections — and how Legendary Picks' data maps onto it.

Key principle up front: Stat-line projections can be converted into fantasy points through the league scoring formula; some products instead derive projections from rankings or publish direct point estimates.

---

## Weekly NFL projection methodology — 2026-11-30

![Team opportunity, individual role, opportunity quality, efficiency and forecast output pipeline](architecture/diagrams/fantasy-projection-pipeline.svg)

### What providers actually disclose

| Provider | Publicly documented approach | Limits of evidence |
|---|---|---|
| ESPN / Mike Clay | Historical league, team, coaching and player tendencies; analyst judgment alongside calculations; estimated dropback, carry and target shares. [Clay's first-person explanation, 2020](https://abcnews.com/Sports/clay-50-things-learned-2020-fantasy-football-projections/story?id=69936376) | Describes annual process, not the current weekly production algorithm or every injury adjustment. |
| ESPN / Clay season guide | Full 17-game projections with separate advice to discount for injury risk. [2025 guide](https://g.espncdn.com/s/ffldraftkit/25/NFLDK2025_CS_ClayProjections2025.pdf) | Do not assume all weekly or season products include availability in the same way. |
| PFF | Forecast team volume and game context, allocate touches, estimate efficiency using grades and charting. Separate pre-contact and post-contact rushing production. [2019 methodology](https://www.pff.com/news/fantasy-the-logic-behind-pffs-fantasy-projections); [current support explanation](https://profootballfocussupport.zendesk.com/hc/en-us/articles/360023131813-How-does-PFF-develop-their-Fantasy-rankings-and-Fantasy-projections) | Current model weights and distributions proprietary; rankings incorporate strategic considerations beyond point projections. |
| PFF / Scott Spratt | Historical weekly method uses recency-weighted team play volume, context adjustment and regression; investigates carry distribution. [Weekly method](https://www.pff.com/news/fantasy-football-scott-spratts-6-steps-to-creating-weekly-fantasy-rankings); [carry distribution](https://www.pff.com/news/fantasy-football-various-approaches-to-projecting-carry-distribution-for-fantasy) | Historical analyst methods, not proof of current production implementation. |
| FantasyPros | Expert projection sets and separate rankings-to-projections estimates; exposes expert publication metadata in API. [API documentation](https://api.fantasypros.com/public/v2/docs/); [custom scoring method](https://support.fantasypros.com/hc/en-us/articles/360039535653-How-do-enhanced-rankings-and-tools-work-with-my-custom-scoring-i-e-non-default-settings-league) | Do not confuse rank accuracy, expert disagreement and predictive outcome variance. |
| CBS, Opta, Establish The Run | Additional external comparators to investigate. LP has a CBS capture script. | Exact current methods not verified here; do not infer from published numbers. |

The older eight-step overview below is a conceptual template, not a universal algorithm or evidence for a fixed percentage of fantasy signal. Providers can publish point estimates, distributions, rankings or conditional-on-playing projections; identify the estimand before comparing them.

### Forecasting is not replaying the observed game

A different Seattle run/pass decision is valid if it is legal and plausible. An individual 40-point fantasy outcome is not necessarily a bad 14-point forecast. Evaluate the distribution over possible games, not whether the simulator reconstructs the actual sequence. Known pregame injury/role evidence belongs in the forecast; a later injury, exact goal-line sequence or final score must not leak into inputs. Explicitly record omitted mechanisms and uncertainty. No assumption that every provider models in-game injuries or predicts exact touchdown allocation.

For example, a backup RB may be an uncertain committee member, a regular early-down runner or a designated goal-line option. Prior with/without splits, recent usage, eligible personnel and inside-five opportunities are testable evidence; three one-yard touchdowns are a possible realization, not the new expected touchdown rate. Stevenson, Taylor, Rodriguez and Tuten examples motivating this decision are user-reported, not independently verified game evidence.

### Attribute error before changing mechanisms

![Opportunity, opportunity quality, execution and accounting diagnostic ladder](architecture/diagrams/projection-error-attribution.svg)

Track team plays and drives, individual snaps/routes/carries/targets, their situational quality (goal-line, red-zone, target depth where available), conditional efficiency and legal statistical attribution. Separate personnel, ratings, coaching, Liquid AI, physics, clock and reducer. Compare frozen controls with one changed subsystem on identical inputs, paired RNG roots and eligible cohorts; use small factorial tests when interactions matter. Actual workload conditioning is an oracle diagnostic only, never a pregame forecast. Missing telemetry is unknown, not zero. Brier changes are not additive causal shares.

Report mean/RMSE, median/MAE, calibration and quantiles separately. Grade prop Brier only from probabilities (not point forecasts alone); common quotes, availability and settlement rules matter. Publish coverage and cutoff-valid snapshots. Keep ESPN and other provider outputs external benchmarks, not features or tuning targets. V1 gameplay acceptance remains coherent Madden '95/64-quality football, not exact NFL stat matching; Madden 2005/06 later. See [Gridiron roadmap](https://github.com/micahp/gridiron-physics/blob/research/football-headless-regression-2026-11-29/ROADMAP.md).

### Implemented independent baseline (2026-11-30)

[Opportunity fantasy V1 model card](https://github.com/micahp/legendarypicks/blob/research/fantasy-projection-baseline-2026-11-30/docs/model-cards/nfl/opportunity-fantasy-v1.md) — implemented on a research branch, pending execution and historical benchmark. Uses shared team budgets, availability mixtures, QB starter selection, mean offensive stat lines and position/FLEX ranks; does not use ESPN predictions as inputs. Distribution and ranking calibration remain open.

### Reuse the existing LP research

- [Spec B](SPEC-player-projections-availability-2026-10-09.md), [October backtest](RESULTS-player-projection-v2-2026-10-12.md), [ESPN capture](../backend/capture_espn_weekly_projections.py), [CBS capture](../backend/capture_cbs_weekly_projections.py).
- October retrospective matched 2,427 player-games: LP statistical V2 vs ESPN MAE targets 1.809/1.732, receptions 1.394/1.377, receiving yards 18.285/18.360, receiving TDs 0.275/0.289. ESPN historical timestamps unverified; availability estimands differ. Not prospective superiority.
- Tested next-man-up adjustment was not adopted; opportunity assigned to non-logging candidates explained much of receiving bias; mean-bias correction improved RMSE but worsened MAE. Read the existing evidence before repeating.
- Next: inventory cutoff-valid provider captures and existing 973 V1 Complete games; grade common cohorts and diagnose opportunity/quality/execution/accounting. Then select a bounded intervention if supported. No new simulator variant or large batch authorized.

## General projection pipeline (conceptual eight-step template)

### 1. Weighted multi-year baseline
Start from the player's last ~3 seasons, weighted toward recent. Baseball's
*Marcel* (Tom Tango's deliberately-minimal benchmark every other system must
beat) uses 5/4/3 weighting on the last three years. This is the prior.

### 2. Regress to the mean — per stat (the big one)
Not all stats are equally "real":
- **Efficiency stats** (TD rate, yards-per-target, BABIP, shooting %) are mostly
  noise → pull them *hard* toward league/positional average.
- **Volume stats** (targets, carries, snaps, plate appearances, minutes) are
  sticky → barely move them.

A player who scored 15 TDs on an unsustainable rate gets projected *down* even if
nothing else changed. Stats "stabilize" at different sample sizes (K% ~60 PA,
BABIP needs 800+ PA); trust the slow-stabilizing ones less.

### 3. Aging curve
Each position has an empirical curve — NFL RBs peak 25–27 then fall off a cliff,
WRs peak later, QBs plateau for years; MLB hitters peak ~26–28. Shift the baseline
by where the player sits on the curve.

### 4. Opportunity / volume model
Project the *role* before the production: snap share, target share, carry share,
depth-chart position, red-zone usage, batting-order spot, power-play time.
Usually top-down — project the team's total plays and pass/run split, then
distribute the pie to players. **Volume × efficiency = counting stats.**

### 5. Context & change
Coaching/scheme, O-line, QB up/downgrade, new teammates competing for touches,
pace, park factors. Offseason moves (free agency, draft) redraw the opportunity pie.

### 6. Games-played / availability
A full-season number is **per-game rate × projected games**. Project games played
from durability, age, injury history.

### 7. Apply the scoring formula
Run the projected stat line through the league's fantasy scoring (e.g. 0.1/yd,
6/TD, 1/rec PPR) and sum the components. Fantasy points fall out of the stat line.

### 8. Distribution, not a point
The best systems Monte-Carlo the inputs → a **floor / median / ceiling**
distribution, not a single number. That distribution is what feeds DFS optimizers,
best-ball, and prop edges (P(over the line)).

---

## Rookies (no pro history)
Swap steps 1–3 for a prospect model:
- **Draft capital** — where they were drafted predicts opportunity better than
  anything else.
- **College production**, translated through a prospect/production model.
- **Athletic testing** (combine).
- **Landing spot / depth chart** — team need + competition for touches.
- **Comparables** — outcomes of similar past prospects.

---

## The modern edge: process metrics (step 2 inputs)
Use *process* metrics that predict future results better than past *results* do:
- **Baseball:** Statcast — exit velo, barrel%, xwOBA, xBA. These "expected" stats
  stabilize faster than outcome stats.
- **Football:** EPA, CPOE, air yards, target share.
- **Basketball:** usage rate, true shooting, pace, shot quality.

This is where ZiPS/Steamer/THE BAT and PFF/ESTR earn their keep over a raw Marcel.

---

## Baseball's canonical systems (for reference)
- **Marcel** — the monkey; minimal baseline (3-yr weighted + regression + age).
  The benchmark.
- **ZiPS** (Szymborski/FanGraphs) — comparables + growth/decline via similarity.
- **Steamer** — regressed component skills, heavy on rate stabilization.
- **PECOTA** (Baseball Prospectus) — nearest-neighbor comparables + percentiles.
- **THE BAT / THE BAT X** (Derek Carty) — Statcast-driven, park & weather adjusted.

---

## How Legendary Picks' data maps onto this

| Pipeline step | Our data asset | Status |
|---|---|---|
| 1. Multi-year baseline | `player_game_logs` (per-game) + season history | NFL 2024 + MLB live ingested; NHL/NBA pending |
| 2. Regression / stabilization | Statcast (exit velo, xwOBA), NFL EPA already pulled | have inputs, model TODO |
| 3. Aging curve | `players` (age via DOB — needs backfill) | partial |
| 4. Opportunity / volume | `team_game_stats` (team context), snap/target shares | team-level have; player-share TODO |
| 5. Context / matchup | `espn_client.team_strength()` (quality prior) | have |
| 6. Games-played | game-log counts + injury status | derivable |
| 7. Fantasy scoring | scoring formula per league | trivial once stat line exists |
| 8. Distribution | per-game variance from `player_game_logs` | have the raw variance |

## Build path (Model tab)
1. **Marcel-grade baseline first** — weighted recent form + regression + age. Very
   achievable on the per-game logs we now have. This is the honest floor.
2. **Add opportunity share** — distribute team-level volume projections to players.
3. **Add process metrics** — Statcast/EPA into the regression step.
4. **Monte-Carlo for distribution** — floor/median/ceiling → P(over line) for props.

Note from the NFL proof: a naive *mean* projection is skewed by outlier games
(Ja'Marr Chase 2024: mean ~100 yds, but two 190+/264 games pull it up; median ~86).
Report the mean for expected value and the median for absolute-error objectives; retain the distribution for probabilities. Do not discard genuine tail outcomes merely to improve a point estimate.
