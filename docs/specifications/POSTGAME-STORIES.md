# NBA and NFL postgame stories

The historical [research demo](../research/postgame-content-demo-2026-11-10/README.md) stays frozen. The service uses its v0.3 score audit and headline selection through `backend/postgame_runtime.py`. Only the written recap changes. The featured prop, NFL highlight hero, game angle and preview flag are independent.

On a final, `GET /api/game/{league}/{game_id}/story` and the background story writer use the local scoreboard. An unsupported or inconsistent final returns no new story. A verified NBA score can stand alone. A completed local game summary must agree on event, teams, sides and score before it contributes player facts. NBA player points must add up to the published score. No live play sequence is treated as complete without the independent cross-check used in the demo, so runtime event claims are omitted. NFL playoff consequences require the schedule check to credit this result alone. Recaps distinguish prior division titles, prior playoff eliminations and prior exits from the division race.

The current recap is written to game_story on generation, with the pregame version retained separately. Rereading checks for corrections and newly stored boxes. A matching story keeps its timestamp. No bulk rewrite runs on merge. The two leagues use this path independently of LP_DETERMINISTIC_STORY_ENGINE, which controls previews. Other leagues retain their previous behavior.

## NFL body and coverage

The service uses `backend/postgame_nfl.py` for the body after the final score and box agree. The archived renderer still controls the headline. For each side the body selects the passer with the most attempts (passing yards if attempts are missing), the top rusher by yards, and a separate leading back when position data permits. It uses completions, touchdowns, interceptions, carries, 100-yard receiving games, team rushing totals and final regular-season records when available. It never infers a position from a name. Regular-season and postseason games require both passing and rushing lines on each side. Other phases require player data from both teams. No score-only NFL recap is written. A later valid box restores a withheld story. A conflicting box marks the cached deterministic recap stale for News when checked.

The nine December 27 cases in `backend/testdata/nfl_recap_2026_12_27.psv` reconstruct the fields used by the HTTP test from the public Legendary Picks game pages. Each pair is away then home. Columns are event suffix, club, score, record, total rushing yards, passer, completions/attempts, passing yards, touchdowns, interceptions, rusher, carries, rushing yards, rushing touchdowns, optional receiver and receiving yards. The weekly schedule and the season results confirm Pittsburgh finished the day 8-6-1. All 18 passers and 18 rushers appeared through the test endpoint. This checks selection and wording on reconstructed inputs. Publisher completeness, schedule coverage and editorial preference still require separate checks. The earlier audit does not independently grade the new NFL sentences. The HTTP tests check their facts against the fixtures.

## NFL playoff verification

For a two-team division tie where the leader’s floor matches the only challenger’s ceiling, every remaining result for those clubs is forced in the tie scenario. The recap checks the seeding engine’s head-to-head, division, common-game and conference rules in order. It stops before criteria that depend on other games, scores or a coin toss. Multi-club ties stay unresolved. Each division supplies at most one champion, so a division with three teams strictly ahead guarantees at least two nonchampions ahead. This can prove playoff elimination even while the division winner is unknown.

The schedule fixture contains the 272 regular-season matchups from the LP week API, with Eastern dates and kickoffs, 239 finals and 33 unplayed games as of December 27. The replay compares the nine story responses against the 15 independently checked outcomes and verifies the players and records. The host version reads the stored scoreboard, summary, teams and schedule in a single read-only transaction. It does not fetch upstream data or write to the service database.

From the branch worktree's backend directory on the managed development host, run

```sh
LP_RECAP_VERIFY_DB=/root/legendarypicks/backend/data/picks.db lp-python -m pytest -q -s test_postgame_runtime.py::test_nine_playoff_recaps
```

Confirm the path points to the active dev database. Require nine “Stored inputs” lines and a passing result. Without the environment variable this is only a fixture replay.

## Regression baseline

Run `python3 backend/evaluate_postgame_holdout.py --output /tmp/lp-postgame-check` with a new output directory. Keep the frozen files unchanged. Run `PYTHONPATH=backend python3 -m pytest -q backend/test_postgame*.py` to include the HTTP replay. The HTTP test reconstructs database inputs from archived facts because raw publisher responses were not retained.

On December 28 the frozen replay passed 214 claim checks across 50 NBA and 50 NFL games. The endpoint matched the archived headline and body on all 100 games without model or publisher requests. The renderer selected a player headline 17 times in the NBA and 20 times in the NFL. Neither league had a selected event headline. A halftime score alone counts as a result headline. These checks establish reproducibility, not reader preference.

Before expanding, compare a score-only baseline with the proposed league adapter on separate, frozen games. Track factual errors, player and event coverage, missing finals, and blind reader preference. Reject unsupported claims and test corrections and incomplete games through the endpoint. Keep a fresh holdout for confirmation after tuning.
