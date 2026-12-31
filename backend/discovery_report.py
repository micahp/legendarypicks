#!/usr/bin/env python3
"""discovery_report.py: does an introduction turn into recurring engagement?

docs/specifications/MOBILE-ONBOARDING.md, "Server agent verification" and "Houston pilot and
decision criteria". Reads discovery_events (backend/routers/discovery.py) and prints, per ranking
arm (baseline-v1 against activity-v1, assigned per device):

* Onboarding across ALL starts, abandonment included: completion, median time to Home, reach the
  reveal, hides, follow at least one and at least three, and seven-day return.
* The introduction funnel per fan-entity pair, each pair counted once per window: first exposure,
  then a profile or story open, then an explicit follow, then a voluntary engagement with that
  entity on a different day within 7 and 30 days. Broken down by entity type and reason.
* Recommendation diversity: distinct sports among the introductions each fan saw.

Every rate prints its numerator and denominator. A window that has not had time to close is left
out of its denominator and counted as "not yet observable", never as a miss. An empty group prints
"no data", never 0%. This report counts; it does not decide. Sample size and the lift that counts
are set before a trial (spec), and a small sample is reported as inconclusive.

Usage: LP_DB_PATH=.../picks.db lp-python discovery_report.py [--since YYYY-MM-DD] [--json]
"""
import argparse
import datetime as dt
import json
import os
import sqlite3
import statistics
import sys
from collections import defaultdict

DB = os.environ.get("LP_DB_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")
DAY_MS = 24 * 3600 * 1000
ENGAGE = ("open", "read", "watch", "research", "pick")


def rate(num, den):
    return "no data" if not den else f"{num}/{den} ({100 * num / den:.1f}%)"


def day(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date()


def load(con, since_ms=0):
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(
        "SELECT owner_hash, event, entity, sport, surface, intro, reason, version, arm, detail, occurred_at"
        " FROM discovery_events WHERE occurred_at>=? ORDER BY occurred_at, id", (since_ms,))]


def arm_of(rows):
    """The ranking a fan was assigned: the version on their impressions, else on their app opens."""
    for r in rows:
        if r["version"] in ("baseline-v1", "activity-v1"):
            return r["version"]
    return "unassigned"


def onboarding(by_owner, now_ms):
    starts = [o for o, rows in by_owner.items() if any(r["event"] == "onboarding_start" for r in rows)]
    completed, reveal, hid, one, three, returned, observable, times = [], [], [], [], [], [], [], []
    for o in starts:
        rows = by_owner[o]
        start = min(r["occurred_at"] for r in rows if r["event"] == "onboarding_start")
        done = [r for r in rows if r["event"] == "onboarding_complete"]
        if done:
            completed.append(o)
            detail = json.loads(done[0]["detail"] or "{}")
            if "ms" in detail:
                times.append(detail["ms"])
        if any(r["event"] == "onboarding_screen" and json.loads(r["detail"] or "{}").get("screen") == "Discover" for r in rows):
            reveal.append(o)
        if any(r["event"] in ("hide", "less", "mute") for r in rows):
            hid.append(o)
        follows = {r["entity"] for r in rows if r["event"] == "follow" and r["entity"]}
        unfollows = {r["entity"] for r in rows if r["event"] == "unfollow" and r["entity"]}
        kept = follows - unfollows
        if kept:
            one.append(o)
        if len(kept) >= 3:
            three.append(o)
        if now_ms - start >= 7 * DAY_MS:
            observable.append(o)
            if any(r["event"] == "app_open" and day(r["occurred_at"]) != day(start) and r["occurred_at"] - start <= 7 * DAY_MS for r in rows):
                returned.append(o)
    return {
        "starts": len(starts),
        "completed": rate(len(completed), len(starts)),
        "median_seconds_to_home": round(statistics.median(times) / 1000, 1) if times else "no data",
        "reached_reveal": rate(len(reveal), len(starts)),
        "hid_or_muted": rate(len(hid), len(starts)),
        "followed_at_least_one": rate(len(one), len(starts)),
        "followed_at_least_three": rate(len(three), len(starts)),
        "returned_another_day_within_7": rate(len(returned), len(observable)),
        "starts_not_yet_7_days_old": len(starts) - len(observable),
    }


def funnel(by_owner, now_ms):
    """Each fan-entity pair once: exposure -> open -> follow -> engagement on a different day."""
    groups = defaultdict(lambda: defaultdict(int))
    for o, rows in by_owner.items():
        pairs = {}
        for r in rows:
            if r["event"] == "intro_impression" and r["entity"] and r["entity"] not in pairs:
                pairs[r["entity"]] = {"seen": r["occurred_at"], "reason": r["reason"] or "unknown"}
        for entity, pair in pairs.items():
            kind = entity.split(":")[0]
            opened = any(r["event"] == "intro_open" and r["entity"] == entity for r in rows)
            follow = next((r["occurred_at"] for r in rows if r["event"] == "follow" and r["entity"] == entity), None)
            for key in ("all", "type:" + kind, "reason:" + pair["reason"]):
                g = groups[key]
                g["exposed"] += 1
                g["opened"] += opened
                if follow is None:
                    continue
                g["followed"] += 1
                for window in (7, 30):
                    if now_ms - follow < window * DAY_MS:
                        g[f"open_{window}"] += 1
                        continue
                    g[f"observable_{window}"] += 1
                    if any(r["event"] in ENGAGE and r["entity"] == entity and r["surface"] != "notification"
                           and day(r["occurred_at"]) != day(follow) and 0 < r["occurred_at"] - follow <= window * DAY_MS
                           for r in rows):
                        g[f"returned_{window}"] += 1
    out = {}
    for key, g in sorted(groups.items()):
        out[key] = {
            "exposed": g["exposed"],
            "opened": rate(g["opened"], g["exposed"]),
            "followed": rate(g["followed"], g["exposed"]),
            "voluntary_return_7d": rate(g["returned_7"], g["observable_7"]),
            "voluntary_return_30d": rate(g["returned_30"], g["observable_30"]),
            "follows_not_yet_observable_7d": g["open_7"],
            "follows_not_yet_observable_30d": g["open_30"],
        }
    return out


def diversity(by_owner):
    counts = [len({r["sport"] for r in rows if r["event"] == "intro_impression" and r["sport"]}) for rows in by_owner.values()
              if any(r["event"] == "intro_impression" for r in rows)]
    return {"fans_shown_introductions": len(counts), "median_sports_per_fan": statistics.median(counts) if counts else "no data"}


def report(rows, now_ms):
    owners = defaultdict(list)
    for r in rows:
        owners[r["owner_hash"]].append(r)
    by_arm = defaultdict(dict)
    for o, rs in owners.items():
        by_arm[arm_of(rs)][o] = rs
    return {arm: {"onboarding": onboarding(group, now_ms), "funnel": funnel(group, now_ms), "diversity": diversity(group)}
            for arm, group in sorted(by_arm.items())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", help="only events on or after this UTC day")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    since = 0
    if args.since:
        since = int(dt.datetime.fromisoformat(args.since).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    with sqlite3.connect(DB) as con:
        try:
            rows = load(con, since)
        except sqlite3.OperationalError:
            print("discovery_events is not migrated on this database (backend/migrate_schema.py)")
            return 1
    out = report(rows, int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000))
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0
    if not out:
        print("no discovery events recorded")
    for arm, sections in out.items():
        print(f"== {arm} ==")
        for name, value in sections.items():
            print(f"  {name}:")
            if name == "funnel":
                for group, metrics in value.items():
                    print(f"    {group}: " + " | ".join(f"{k}: {v}" for k, v in metrics.items()))
            else:
                print("    " + " | ".join(f"{k}: {v}" for k, v in value.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
