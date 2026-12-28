#!/usr/bin/env python3
"""Capture the box score and scoring timeline of every finished NBA/NHL game.

The NBA/NHL game page reads its Box Score tab from `team_game_stats` and its
Play-by-Play tab from `scoring_plays`, keyed by the ESPN event id. Until
2026-12-28 nothing scheduled wrote those rows: the game page wrote them itself,
and from 2026-08-27 it stopped doing even that (see core_snapshots,
`final_box_captures`). This job makes them a scheduled capture instead of a side
effect of somebody opening a page.

Each run picks the newest finished games (latest scoreboard snapshot state
'post') inside the lookback window that have no completed capture in
`final_box_captures`, newest first, up to --limit. The stored completed summary
(`game_summaries`) is used when we hold one, ESPN otherwise. Because a run only
takes the games still missing, the window back to the last capture fills over a
few runs on its own and then each run only sees the night's new finals.

A summary that says the game is over but not completed (postponed, suspended)
is recorded as not_completed and retried a day later.

Exit 1 only when a fetch failed and nothing at all was captured, so a walled
publisher shows as a failed run instead of a quiet one.

Usage:
  LP_DB_PATH=data/picks.dev.db python3 capture_final_boxscores.py [--dry-run]
"""
import argparse
import os
import sys
from contextlib import closing

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _core  # noqa: E402
import espn_client as espn  # noqa: E402
from core_snapshots import capture_box, ensure_final_box_ledger  # noqa: E402

LEAGUES = ("nba", "nhl")


def candidates(con, leagues=LEAGUES, lookback_days=150, limit=60):
    """Finished games, newest first, still missing a completed capture."""
    ensure_final_box_ledger(con)
    marks = ",".join("?" * len(leagues))
    rows = con.execute(f"""
        WITH latest AS (
          SELECT league, game_id, state, start_time, game_date,
                 ROW_NUMBER() OVER (PARTITION BY league, game_id
                                    ORDER BY fetched_at DESC) AS rn
          FROM scoreboard_snapshots
          WHERE league IN ({marks})
        )
        SELECT l.league, l.game_id, COALESCE(NULLIF(l.start_time, ''), l.game_date) AS start
        FROM latest l
        LEFT JOIN final_box_captures f
          ON f.league = l.league AND f.game_id = l.game_id
        WHERE l.rn = 1 AND l.state = 'post'
          AND date(COALESCE(NULLIF(l.start_time, ''), l.game_date))
              >= date('now', ?)
          AND (f.game_id IS NULL
               OR (f.status = 'not_completed'
                   AND datetime(f.captured_at) < datetime('now', '-1 day')))
        ORDER BY start DESC, l.game_id
        LIMIT ?
    """, (*leagues, f"-{int(lookback_days)} days", int(limit))).fetchall()
    return [(r[0], str(r[1])) for r in rows]


def run(leagues=LEAGUES, lookback_days=150, limit=60, dry_run=False, out=sys.stdout):
    with closing(_core._db()) as con:
        todo = candidates(con, leagues, lookback_days, limit)
        con.commit()
    counts = {"candidates": len(todo), "captured": 0, "not_completed": 0,
              "no_team_stats": 0, "failed": 0, "from_stored": 0, "from_espn": 0}
    print(f"final boxes: {len(todo)} finished game(s) missing a completed capture", file=out)
    # Paced like the other batch jobs: ESPN refuses on a per-minute burst, and the live
    # site shares the same allowance.
    with espn.batch_pacing():
        for league, game_id in todo:
            if dry_run:
                print(f"  would capture {league} {game_id}", file=out)
                continue
            try:
                result = capture_box(league, game_id)
            except Exception as exc:  # one game's publisher failure must not stop the rest
                counts["failed"] += 1
                print(f"  FAILED {league} {game_id}: {exc}", file=sys.stderr)
                continue
            if result.get("final"):
                counts["captured"] += 1
                counts["from_stored" if result["source"] == "stored_summary" else "from_espn"] += 1
                print(f"  {league} {game_id}: {result['team_rows']} team rows, "
                      f"{result['scoring_plays']} scoring plays ({result['source']})", file=out)
            elif result.get("state") == "post" and not result.get("completed"):
                counts["not_completed"] += 1
                print(f"  {league} {game_id}: over but not completed, retry tomorrow", file=out)
            else:
                counts["no_team_stats"] += 1
                print(f"  {league} {game_id}: summary had no team totals or no scoring plays "
                      f"(state={result.get('state')})", file=out)
    print("final boxes: " + ", ".join(f"{k}={v}" for k, v in counts.items()), file=out)
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--leagues", default=",".join(LEAGUES))
    parser.add_argument("--lookback-days", type=int, default=150)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    leagues = tuple(x.strip().lower() for x in args.leagues.split(",") if x.strip())
    bad = [lg for lg in leagues if lg not in LEAGUES]
    if bad:
        parser.error(f"unsupported league(s) {bad}; this job covers {list(LEAGUES)}")
    counts = run(leagues, args.lookback_days, args.limit, args.dry_run)
    return 1 if counts["failed"] and not counts["captured"] else 0


if __name__ == "__main__":
    sys.exit(main())
