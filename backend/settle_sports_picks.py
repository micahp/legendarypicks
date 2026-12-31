#!/usr/bin/env python3
"""settle_sports_picks.py: grade open game-winner picks from stored finals.

Game-winner picks (POST /api/sports/picks: NBA, NHL, NFL, NCAAF, MLB, soccer, tennis) were
only ever graded by POST /api/sports/picks/settle, and nothing called it, so a pick stayed
"pending" forever. GET /api/sports/picks/me stays read-only on purpose (concurrent readers
must not become concurrent SQLite writers); this script is the scheduled owner instead. It
reads `scoreboard_snapshots` only and never calls a publisher.

Usage: LP_DB_PATH=.../picks.dev.db venv/bin/python settle_sports_picks.py
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from routers.games import predictions  # noqa: E402


def _issue_winner_cards():
    """Earned collectibles: a called-it card for each correct pick just graded (or missed), then
    revoke or reinstate cards and packs whose picks a corrected final re-graded."""
    import sqlite3
    from contextlib import closing

    import collectibles
    from _core import DB
    with closing(sqlite3.connect(DB, timeout=30)) as con:
        con.row_factory = sqlite3.Row
        if not collectibles.tables_ready(con):
            return None  # Not migrated yet: grading still runs, cards wait for the migration.
        issued = collectibles.issue_winner_cards(con)
        return issued, collectibles.reconcile_corrections(con)


def main() -> int:
    report = predictions.settle_sports_picks()
    rewards = _issue_winner_cards()
    report["winner_cards"], report["reward_corrections"] = rewards if rewards else (None, None)
    print(json.dumps(report, sort_keys=True))
    # A pending game (no stored final yet) is normal. An unsettleable one is reported in the
    # output so it is visible, but it is a data problem for that game, not a failed run.
    return 0


if __name__ == "__main__":
    sys.exit(main())
