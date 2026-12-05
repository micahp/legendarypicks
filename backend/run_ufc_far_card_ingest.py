#!/usr/bin/env python3
"""Far-window UFC card harvest: adds fighters booked up to 90 days out. Identity only.

The near job (run_ufc_current_card_ingest) covers 14 days back and 21 days ahead and also
fetches UFCStats history. This job covers today through 90 days ahead and only harvests
fighters we do not hold yet. It never fetches UFCStats, so a fight booked months out costs one
ESPN date-range request and no per-fighter history calls.

It takes the same lock file as the near job, so the two never write at the same moment. Each
apply makes one backup first, the same as the near job's harvest step.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import os
import sqlite3
import sys
from typing import Callable, Optional

import history_refresh_common as common
from ingest_ufc_fight_stats import roster
from run_ufc_current_card_ingest import lock_path_for

FAR_LOOKBACK_DAYS = 0
FAR_LOOKAHEAD_DAYS = 90


def run_far_harvest(
    db_path: str,
    now: Optional[dt.datetime] = None,
    emit: Callable[[str], None] = print,
    apply: bool = True,
    fetch=None,
    lookahead_days: int = FAR_LOOKAHEAD_DAYS,
) -> dict:
    with open(lock_path_for(db_path), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _run_far(db_path, now=now, emit=emit, apply=apply, fetch=fetch,
                        lookahead_days=lookahead_days)


def _run_far(db_path, now, emit, apply, fetch, lookahead_days) -> dict:
    now = now or dt.datetime.now()
    readonly = common.read_only_connection(db_path)
    try:
        plan = roster.build_harvest_plan(
            readonly,
            today=now.date(),
            lookback_days=FAR_LOOKBACK_DAYS,
            lookahead_days=lookahead_days,
            emit=emit,
            fetch=fetch,
        )
    finally:
        readonly.close()
    if not plan.mutations:
        emit("far harvest: no new UFC fighters in the next {} days".format(lookahead_days))
        return {"status": "current", "lookahead_days": lookahead_days}
    if not apply:
        emit("far dry run: {} new UFC fighters would be harvested".format(plan.mutations))
        return {"status": "dry_run", "would_harvest": plan.mutations,
                "lookahead_days": lookahead_days}
    backup = common.backup_database(db_path, "ufc-far-roster", now=now)
    con = sqlite3.connect(db_path)
    try:
        with con:
            inserted = roster.apply_harvest(con, plan)
    finally:
        con.close()
    common.discard_backup(backup)
    emit("far harvest: {} new UFC fighters from the next {} days".format(inserted, lookahead_days))
    return {"status": "applied", "harvested": inserted, "backup": backup,
            "lookahead_days": lookahead_days}


def main() -> int:
    db_path = os.environ.get("LP_DB_PATH")
    if not db_path or not os.path.isfile(db_path) or os.path.getsize(db_path) <= 0:
        print("ERROR: LP_DB_PATH must name an existing, non-empty database")
        return 2
    try:
        run_far_harvest(db_path)
    except Exception as exc:
        print("ERROR: {}: {}".format(type(exc).__name__, str(exc)))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
