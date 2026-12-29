"""Publish the pregame provider audit used by editorial leads and research."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path


HEALTH_DAYS = 14
LATE_SHARE_LIMIT = 0.20
MAX_AGE_HOURS = 2


class ProviderHealthUnavailable(RuntimeError):
    pass


def provider_family(source: str | None) -> str:
    return (source or "").split(":")[0].lower()


def unusable_providers(health: dict[str, dict]) -> set[str]:
    return {family for family, counts in health.items()
            if counts["rows"] >= 50 and counts["share"] > LATE_SHARE_LIMIT}


def _stamp(when: dt.datetime) -> str:
    return when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def calculate(con, league: str, now: dt.datetime) -> dict[str, dict]:
    """The existing audit window, capture comparison, provider grouping and rounding."""
    since = _stamp(now - dt.timedelta(days=HEALTH_DAYS))
    rows = con.execute(
        """SELECT p.source, COUNT(*) AS n,
                  SUM(CASE WHEN SUBSTR(REPLACE(p.captured_at, ' ', 'T'), 1, 19)
                                > SUBSTR(REPLACE(pg.start_time, ' ', 'T'), 1, 19)
                           THEN 1 ELSE 0 END) AS late
             FROM props p JOIN prop_games pg ON pg.id = p.game_id
            WHERE LOWER(pg.league) = ? AND pg.start_time IS NOT NULL
              AND SUBSTR(pg.start_time, 1, 19) >= SUBSTR(?, 1, 19)
              AND SUBSTR(pg.start_time, 1, 19) < SUBSTR(?, 1, 19)
            GROUP BY p.source""", (league, since, _stamp(now))).fetchall()
    by_family: dict[str, dict] = {}
    for source, count, late in rows:
        cell = by_family.setdefault(provider_family(source), {"rows": 0, "late": 0})
        cell["rows"] += int(count or 0)
        cell["late"] += int(late or 0)
    for cell in by_family.values():
        cell["share"] = round(cell["late"] / cell["rows"], 3) if cell["rows"] else 0.0
    return by_family


def publish(con, leagues, now: dt.datetime, *, dry_run: bool = False) -> dict[str, dict]:
    # Compute all leagues against one database snapshot without holding a writer lock.
    with con:
        con.execute("BEGIN")
        by_league = {league: calculate(con, league, now) for league in leagues}
    if not dry_run:
        with con:
            con.execute("""CREATE TABLE IF NOT EXISTS prop_provider_health (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                calculated_at TEXT NOT NULL,
                payload TEXT NOT NULL
            )""")
            con.execute("""INSERT INTO prop_provider_health(id, calculated_at, payload) VALUES(1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET calculated_at=excluded.calculated_at, payload=excluded.payload
                WHERE excluded.calculated_at > prop_provider_health.calculated_at""",
                (_stamp(now), json.dumps(by_league, sort_keys=True)))
    return by_league


def _fresh(stamp: str, now: dt.datetime) -> bool:
    try:
        age = now - dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return False
    return dt.timedelta() <= age < dt.timedelta(hours=MAX_AGE_HOURS)


def revision(con, now: dt.datetime) -> str | None:
    """Version for consumers caching derived content, including expiry without a new run."""
    try:
        row = con.execute("SELECT calculated_at FROM prop_provider_health WHERE id=1").fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row and _fresh(row[0], now) else None


def load_provider_health(con, league: str, now: dt.datetime) -> dict[str, dict]:
    """Read a published result. An empty successful audit differs from missing evidence."""
    try:
        row = con.execute("SELECT calculated_at, payload FROM prop_provider_health WHERE id=1").fetchone()
    except sqlite3.Error as exc:
        raise ProviderHealthUnavailable(f"{league} provider health could not be read") from exc
    if row is None or not _fresh(row[0], now):
        raise ProviderHealthUnavailable(f"{league} provider health is missing or expired")
    try:
        health = json.loads(row[1])[league]
        if not isinstance(health, dict):
            raise ValueError("expected a provider map")
        for counts in health.values():
            n, late, share = counts["rows"], counts["late"], counts["share"]
            if (type(n) is not int or type(late) is not int or n < late or late < 0
                    or share != (round(late / n, 3) if n else 0.0)):
                raise ValueError("invalid provider counts")
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderHealthUnavailable(f"{league} provider health is incomplete or invalid") from exc
    return health


def main() -> None:
    from home_edition_store import publish_exclusions
    from story_lead import FEATURE_MARKETS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    path = os.environ.get("LP_DB_PATH")
    if not path:
        parser.error("LP_DB_PATH is required")
    db_path = Path(path).resolve()
    uri = db_path.as_uri() + ("?mode=ro" if args.dry_run else "?mode=rw")
    now = dt.datetime.now(dt.timezone.utc)
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as con:
        snapshots = publish(con, FEATURE_MARKETS, now, dry_run=args.dry_run)
        if not args.dry_run:
            exclusions = {league: unusable_providers(load_provider_health(con, league, now)) for league in snapshots}
            publish_exclusions(str(db_path), exclusions)
    print(f"{_stamp(now)} provider health {'calculated (dry run)' if args.dry_run else 'published'}")
    for league, health in snapshots.items():
        excluded = ", ".join(sorted(unusable_providers(health))) or "none"
        print(f"  {league}: {sum(row['rows'] for row in health.values())} prop rows, excluded: {excluded}")


if __name__ == "__main__":
    main()
