# Week 13 KC at LA: streak file on versus off, 100 seeds

Status: partial. Five of six runs are complete. One run (soft-conditioning, streak off) has 75 of 100 seeds; its last chunk is still running.

## Setup

- Game: 2026_13_KC_LA, Thursday 2026-12-03, kickoff 20:15 ET.
- Snapshot: official-current roster route, verified, cutoff 2026-12-01.
- Seeds: 300001 to 300100, four chunks of 25 per model.
- Streak on: the current-streak layer is enabled and the game's streak file is passed.
- Streak off: the current-streak layer is disabled and no streak file is passed.
- Frozen model is not in this test. It always uses the streak file, so it has no streak-off version.
- Kicker table: `6bd6e7a0a581154f771ff66ea27dbc17ae74187f77718cd0d38c160cd5611948`.
- Snap counts: 2026 through Week 12, `b7dedafbcea2100005928c828cc7714fa78b7b7a625ee76f10603dbe11157546`.
- Participation field: 2020 to 2025 fit, `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41`.

## Results (mean points per game, 100 seeds)

| Flavor | Streak | Home | Away | Margin (home minus away) | Status |
|---|---|---|---|---|---|
| simplified | on | 24.89 | 26.79 | -1.90 | complete |
| simplified | off | 23.08 | 25.47 | -2.39 | complete |
| support-aware | on | 21.27 | 21.78 | -0.51 | complete |
| support-aware | off | 22.10 | 23.69 | -1.59 | complete |
| soft-conditioning | on | 24.63 | 26.24 | -1.61 | complete |
| soft-conditioning | off | 23.04 | 25.67 | -2.63 | partial: 75 of 100 seeds (last chunk running) |

## Reading the results

- Only means are reported here. No significance test has been run yet.
- The streak-on and streak-off margins are close for each flavor. The largest gap is support-aware: -0.51 on versus -1.59 off.
- The earlier two-seed results do not hold up at 100 seeds. The two-seed numbers were noisy.
- A 100-seed run is not enough to decide whether the streak file helps or hurts. A variance check is needed before any claim.

## Operational note

Six runs were started at the same time. One run (soft-conditioning, streak off) was killed during its smoke step, most likely by memory pressure. It was restarted alone. The other five completed without failures.
