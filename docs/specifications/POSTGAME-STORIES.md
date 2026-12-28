# NBA and NFL postgame stories

The historical [research demo](../research/postgame-content-demo-2026-11-10/README.md) stays frozen. The service calls its v0.3 renderer through `backend/postgame_runtime.py`. Only the written recap changes. The featured prop, NFL highlight hero, game angle and preview flag are independent.

On a final, `GET /api/game/{league}/{game_id}/story` and the background story writer use the local scoreboard. An unsupported or inconsistent final returns no new story. A verified score can stand alone. A completed local game summary must agree on event, teams, sides and score before it contributes player facts. NBA player points must add up to the published score. No live play sequence is treated as complete without the independent cross-check used in the demo, so runtime event claims are omitted. NFL playoff consequences are included only when the existing schedule check credits this result alone.

The current recap is written to game_story on generation, with the pregame version retained separately. Rereading checks for corrections and newly stored boxes. A matching story keeps its timestamp. No bulk rewrite runs on merge. The two leagues use this path independently of LP_DETERMINISTIC_STORY_ENGINE, which controls previews. Other leagues retain their previous behavior.

## Regression baseline

Run `python3 backend/evaluate_postgame_holdout.py --output /tmp/lp-postgame-check` with a new output directory. Keep the frozen files unchanged. Run `PYTHONPATH=backend python3 -m pytest -q backend/test_postgame*.py` to include the HTTP replay. The HTTP test reconstructs database inputs from archived facts because raw publisher responses were not retained.

On December 28 the frozen replay passed 214 claim checks across 50 NBA and 50 NFL games. The endpoint matched the archived headline and body on all 100 games without model or publisher requests. The renderer selected a player headline 17 times in the NBA and 20 times in the NFL. Neither league had a selected event headline. A halftime score alone counts as a result headline. These checks establish reproducibility, not reader preference.

Before expanding, compare a score-only baseline with the proposed league adapter on separate, frozen games. Track factual errors, player and event coverage, missing finals, and blind reader preference. Reject unsupported claims and test corrections and incomplete games through the endpoint. Keep a fresh holdout for confirmation after tuning.
