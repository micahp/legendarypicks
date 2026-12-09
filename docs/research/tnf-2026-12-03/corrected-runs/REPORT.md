# Corrected Week 13 TNF simulation review

Kansas City at Los Angeles Rams, December 3, 2026. Actual score: KC 17, LA 10. Corrected snapshot includes official weekly injury evidence. This is a retrospective rerun; it is not a pregame forecast.

| Model | Valid seeds | Mean KC | Mean LA | Total points absolute error |
| --- | ---: | ---: | ---: | ---: |
| v1 | 100 | 29.02 | 27.57 | 29.59 |
| v1.5 | 100 | 28.76 | 26.28 | 28.04 |
| v1.6 | 100 | 28.98 | 27.67 | 29.65 |
| v2_frozen | 100 | 28.00 | 26.66 | 27.66 |
| v1.7 (corrected) | 100 | 29.24 | 28.40 | 31.14 |

V1.7 failed its smoke gate; zero full seeds were completed. The batch reported a valid game but the family runner rejected it; resolved below (2026-12-05). PBV1 standalone was not run; v2_frozen is a separate model. All completed chunk file hashes match their manifests. These one-game score grades do not establish model accuracy; player and prop grading for these corrected runs remains outstanding.

## Gate discrepancy resolved (2026-12-05)

The V1.7 engine emits `score_scope=release_validated_final` (with `forecast_release_validated=true`) where the legacy family gate accepted only `valid_final`. The smoke seed 300001 was a mechanically valid, complete release-validated final (KC 46, LA 27); nothing about the game was wrong — the gate simply did not know the newer scope. The durable fix is commit `a1819eab7` (branch `feat/tnf-v17-release-validated-gate-2026-12-05`, applied to the fast host): the launch gate now accepts `release_validated_final` only when the engine itself asserts `forecast_release_validated=true`; `research_mechanically_verified_final` and any release-validated row without the flag are still rejected. This is stricter than accepting the scope string alone.

The corrected 100-seed run (`v1.7-run2`, same snapshot, seeds 300001–300100, config `v1.7-run2.config.json`, engine ref `origin/fix/slc-v17-goal-line-endzone-2026-11-15`) completed: 4/4 chunks, 100/100 seeds accepted, exact seed census, no failures. Mean KC 29.24, mean LA 28.40; total-points absolute error 31.14 vs actual KC 17, LA 10 — the weakest of the five graded models on this game (v2_frozen best at 27.66; V1.7 is the most bullish of the five on scoring, ~57.6 mean total vs 27 actual). 96/100 simulated games ended in regulation, 4 in overtime. Raw chunk outputs, smoke evidence and logs are archived on the fast host at `/root/runs/archives/tnf-kc-la-injury-repaired-v1.7-run2-2026-12-05.tar.gz` (gzip integrity passed; all 21 files verified by SHA-256 and size against sources). Manifests, summary and grades are in this directory; small run files remain unarchived on the fast host. A pre-existing unrelated test failure in `test_slate_completeness` (official injury report parser, from commit 92bc26b2) was observed on both hosts and is out of scope here.

Raw run files are archived on the fast host. Archive file counts, sizes, and SHA-256 hashes were verified against sources; gzip integrity passed. Small run files remain unarchived on the fast host. Raw files were retained. See summary.json, game-grades.json, manifests, and archive-verification.json.
