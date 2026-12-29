# 2026-12-27 — Game timelines and the boundary between pregame and live

[December index](README.md)

## Final scores and stories

The NBA and NHL capture work restored scoring timelines and box scores ([e9acd0fc](https://github.com/micahp/legendarypicks/commit/e9acd0fc)). Follow-ups kept captured plays in scoring order and preserved the publisher’s final score when play data disagreed ([4bcd9376](https://github.com/micahp/legendarypicks/commit/4bcd9376), [12fe92f6](https://github.com/micahp/legendarypicks/commit/12fe92f6)). The final-boxscore job remained dev-only pending production approval ([378d0ce4](https://github.com/micahp/legendarypicks/commit/378d0ce4)).

Pregame story leads stopped appearing after the final. [23f148ba](https://github.com/micahp/legendarypicks/commit/23f148ba) separated preview, live and final leads and replayed the December 26 slate.

## NFL and provider timing

The NFL daily job added production play-by-play loading for V2 locks ([811e28c3](https://github.com/micahp/legendarypicks/commit/811e28c3)). [e931416c](https://github.com/micahp/legendarypicks/commit/e931416c) addressed placeholder start times that could incorrectly reject a valid batch. A later book timestamp can still disagree with the league schedule. The December 29 investigation addresses that separate NFL case.
