#!/usr/bin/env python3
"""participation_report.py: the experiment's numbers, with their denominators.

Primary endpoint (spec): share of assigned devices that come back in the next weekly window.
Secondary: discovery-to-entry, submitted-to-result-view. Every rate prints its numerator and
denominator; an empty cohort prints "no data", never 0%.

Usage: LP_DB_PATH=.../picks.db venv/bin/python participation_report.py [--since YYYY-MM-DD]
"""
import argparse
import datetime as dt
import os
import sqlite3
import sys
from collections import defaultdict

DB = os.environ.get("LP_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")
WEEK_MS = 7 * 24 * 3600 * 1000


def rate(num, den):
    return "no data" if not den else f"{num}/{den} ({100 * num / den:.1f}%)"


def report(con, since_ms=0):
    rows = con.execute(
        "SELECT device_hash, event, COALESCE(cohort,'off'), created_at FROM participation_events"
        " WHERE created_at>=? ORDER BY created_at", (since_ms,)).fetchall()
    by = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))  # cohort -> device -> event -> times
    for device, event, cohort, at in rows:
        by[cohort][device][event].append(at)
    out = []
    for cohort in sorted(by):
        devices = by[cohort]
        seen = [d for d, ev in devices.items() if ev.get("home_seen")]
        discovered = [d for d, ev in devices.items() if ev.get("competition_seen")]
        entered = [d for d in discovered if devices[d].get("pick_made") or devices[d].get("entry_submitted")]
        submitted = [d for d, ev in devices.items() if ev.get("pick_made") or ev.get("entry_submitted")]
        viewed = [d for d in submitted if devices[d].get("result_seen")]
        returned = []
        for d in seen:
            first = min(devices[d]["home_seen"])
            if any(first + WEEK_MS <= t < first + 2 * WEEK_MS for ts in devices[d].values() for t in ts):
                returned.append(d)
        out.append({
            "cohort": cohort, "devices": len(devices),
            "next_week_return": rate(len(returned), len(seen)),
            "discovery_to_entry": rate(len(entered), len(discovered)),
            "submitted_to_result_view": rate(len(viewed), len(submitted)),
        })
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", help="only events on or after this UTC day")
    args = parser.parse_args(argv)
    since = 0
    if args.since:
        since = int(dt.datetime.fromisoformat(args.since).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    with sqlite3.connect(DB) as con:
        rows = report(con, since)
    if not rows:
        print("no participation events recorded")
    for row in rows:
        print(" | ".join(f"{k}: {v}" for k, v in row.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
