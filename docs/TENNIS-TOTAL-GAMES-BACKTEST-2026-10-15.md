# Tennis total-games distribution backtest, 2026-10-15

## Decision

The exact serve/return match simulator loses to a direct historical total-games distribution for both tours. The simulator's average negative log score and discrete CRPS are worse, and paired match-level bootstrap intervals for simulator-minus-baseline loss are wholly above zero. The simulator also overpredicts total games and undercovers its central intervals. The live total-games forecast now uses the historical format-and-surface distribution. The simulator remains available for research and is not the live incumbent.

## Frozen comparison

This is a walk-forward comparison by match date. The test window begins 2023-01-01 and ends at the latest match date in the local source data, 2026-05-25. Same-day matches do not enter either forecast's history.

- The simulator uses pre-match serve/return probabilities from the chronological point model. Its exact match-score PMF averages both possible first servers and uses the match format and recorded match-tiebreak notation.
- The baseline is an expanding empirical distribution of completed match total games by best-of and surface. It uses tour-format counts when the matching surface group has fewer than 100 prior observations. A Dirichlet pseudocount of 0.1 is applied to each integer outcome from 0 to 120.
- Bracketed match-tiebreak point scores are excluded from the total-games outcome. Retirements, walkovers, defaults, abandoned matches, unparseable scores, and totals above 120 are excluded.
- Primary measures are mean negative log score and discrete CRPS, both proper scores where lower is better. Paired intervals use 1,000 resamples of scored matches. Central interval coverage and mean count bias are calibration diagnostics.

## Overall results

| Tour | Scored | Model | Mean log score | Mean CRPS | Mean predicted | Mean observed | Bias | 50% / 80% / 90% interval coverage |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| ATP | 13,551 | Point simulator | 3.2130 | 3.8477 | 27.40 | 25.18 | +2.22 | 50.8% / 78.3% / 88.2% |
| ATP | 13,551 | Historical counts | 3.1321 | 3.6423 | 24.68 | 25.18 | -0.50 | 58.0% / 85.1% / 92.7% |
| WTA | 13,066 | Point simulator | 3.1451 | 3.5576 | 24.20 | 21.78 | +2.42 | 48.6% / 76.8% / 86.9% |
| WTA | 13,066 | Historical counts | 3.0328 | 3.2503 | 21.44 | 21.78 | -0.34 | 56.7% / 85.5% / 93.6% |

| Tour | Score | Simulator minus historical | Paired 95% interval |
|---|---|---:|---:|
| ATP | Negative log score | +0.0808 | [+0.0651, +0.0993] |
| ATP | Discrete CRPS | +0.2055 | [+0.1723, +0.2396] |
| WTA | Negative log score | +0.1123 | [+0.1018, +0.1232] |
| WTA | Discrete CRPS | +0.3073 | [+0.2758, +0.3385] |

## Stability across format, year, and surface

The simulator has higher (worse) log score and CRPS than the empirical baseline in every reported test year from 2023 to 2026 for both tours. The same ordering holds on Clay, Grass, and Hard. It also holds for ATP best-of-three (n=11,777) and best-of-five (n=1,774); the WTA scored sample is best-of-three (n=13,066). The 2026 test sample is partial: 1,804 ATP and 1,758 WTA matches through May 25.

On ATP best-of-three, simulator versus historical log score is 3.1274 versus 3.0629, and CRPS is 3.5408 versus 3.3825. On ATP best-of-five, log score is 3.7812 versus 3.5919, and CRPS is 5.8853 versus 5.3670. The totals therefore do not depend on combining match formats.

## Limits

The baseline is intentionally simple and uses tour, surface, and match format only; it is a meaningful incumbent, not a claim that player-specific total models cannot improve it. The score comparisons cover historical data through 2026-05-25, not a prospective season. The paired intervals resample matches independently and do not model season-level clustering. The conclusion is limited to these exact score distributions and this test protocol.

The source is Sackmann-derived ATP/WTA match history in the development database. Its licensing status remains unresolved for commercial or public product use; these results support internal research only.

## Reproduction

The read-only runner and unit-tested scoring helpers are in `backend/tennis_total_games_backtest.py`. The run used the local dev database in read-only mode, one tour per process. JSON summaries were written to `/tmp/tennis-total-games-atp.json` and `/tmp/tennis-total-games-wta.json`.
