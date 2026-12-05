# Corrected Week 13 TNF simulation review

Kansas City at Los Angeles Rams, December 3, 2026. Actual score: KC 17, LA 10. Corrected snapshot includes official weekly injury evidence. This is a retrospective rerun; it is not a pregame forecast.

| Model | Valid seeds | Mean KC | Mean LA | Total points absolute error |
| --- | ---: | ---: | ---: | ---: |
| v1 | 100 | 29.02 | 27.57 | 29.59 |
| v1.5 | 100 | 28.76 | 26.28 | 28.04 |
| v1.6 | 100 | 28.98 | 27.67 | 29.65 |
| v2_frozen | 100 | 28.00 | 26.66 | 27.66 |

V1.7 failed its smoke gate; zero full seeds were completed. The batch reported a valid game but the family runner rejected it; this discrepancy remains unresolved. PBV1 standalone was not run; v2_frozen is a separate model. All completed chunk file hashes match their manifests. These one-game score grades do not establish model accuracy; player and prop grading for these corrected runs remains outstanding.

Raw run files are archived on the fast host. Archive file counts, sizes, and SHA-256 hashes were verified against sources; gzip integrity passed. Small run files remain unarchived on the fast host. Raw files were retained. See summary.json, game-grades.json, manifests, and archive-verification.json.
