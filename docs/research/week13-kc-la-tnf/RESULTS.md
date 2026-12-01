# Week 13 KC at LA (Thursday, 2026-12-03): model results so far

Status: partial. Two seeds per model. Not a comparison with statistical power.

## Snapshot and inputs

| Input | Value |
|---|---|
| Snapshot | `2026_13_KC_LA`, official-current roster route, verified, cutoff 2026-12-01 |
| Snapshot content hash | `6e014c236c11d09d678b3a68d8c623297a81365071609f16fc7229e38c32e8fe` |
| Streak file (frozen and simplified) | `891a3f06f7179dd3d60724e4d5ab682aad027a5423d8f2f61818664b9d0038b5` |
| Kicker table | `6bd6e7a0a581154f771ff66ea27dbc17ae74187f77718cd0d38c160cd5611948` (KC Butker, LA McManus) |
| Participation field | 2020-2025 fit, `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41` (unchanged) |
| Snap counts | 2026 through Week 12, `b7dedafbcea2100005928c828cc7714fa78b7b7a625ee76f10603dbe11157546` |
| CEG artifact | Week 12 frozen model, relabeled Week 13: `94dfe3803b57a63c4c31283e5785bb3d0bf072d3e90dab0b0abfb9168c43f2c2` |
| CEG opportunity model | built from nflverse play-by-play through Week 12: `9bb7f474d4572718582ddb543025c90cd26e26f7268015d61ace56689f1d6bf0` |

## v2 flavors

| Flavor | Streak file | Seeds | Status | Home mean | Away mean | Margin mean |
|---|---|---|---|---|---|---|
| frozen | on | 2 | complete | 17.0 | 32.0 | -15.0 |
| simplified | off | 2 | complete | 19.5 | 23.5 | -4.0 |
| support-aware | (to do) | 0 | not run | | | |
| soft-conditioning | (to do) | 0 | not run | | | |

Per-seed points (home / away): frozen 3 / 27 and 31 / 37; simplified 19 / 13 and 20 / 34.

## CEG

| Model | Seeds | Status | Per-seed home / away |
|---|---|---|---|
| ceg_frozen | 2 | complete | 9 / 33 and 14 / 15 |
| ceg_players_he | 2 | complete | 21 / 23 and 11 / 28 |

## Open items

- v2 support-aware and soft-conditioning: not run. Requested to run with the streak file on. The engine rejected streak-on runs for simplified (current_streak_context layer conflict). The same conflict is expected for these two.
- v2 flavors are not yet on a shared streak setting. Frozen is on, simplified is off.
- Week 12 opportunity model cannot be reproduced exactly from current nflverse files.

## Streak file on versus off (v2 flavors)

Test setup: the same snapshot and inputs. For streak on, the current-streak layer is enabled and the per-game streak file is passed. For streak off, the layer is disabled and no streak file is passed. Two seeds each. A direct test of whether the streak file helps or hurts needs far more seeds.

| Flavor | Streak | Home mean | Away mean | Margin mean | Status |
|---|---|---|---|---|---|
| frozen | on | 17.0 | 32.0 | -15.0 | complete |
| simplified | off | 19.5 | 23.5 | -4.0 | complete |
| simplified | on | 23.0 | 34.5 | -11.5 | complete |
| support-aware | on | 24.5 | 30.5 | -6.0 | complete |
| support-aware | off | | | | not run |
| soft-conditioning | on | 8.0 | 31.5 | -23.5 | complete |
| soft-conditioning | off | | | | not run |

Simplified with the streak on gives a larger away margin than with the streak off. Two seeds cannot show that the streak file makes results worse.
