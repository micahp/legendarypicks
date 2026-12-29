"""Build and atomically publish Home's editorial edition outside the API process.

One edition a Central day. The timer keeps calling through the day, so a failed build is tried
again; once the day's edition is up, later runs do nothing (--force rebuilds it)."""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import os
import sqlite3
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path

import editorial_images
import home_edition
import home_edition_store
import prop_provider_health
import story_lead
from home_lead_inputs import LeadInputs


def _photo(con, request, now):
    return editorial_images.resolve(con, request, now=now, kinds=editorial_images.REAL_PHOTOS, queue="free",
                                    schema_ready=True)


def _stored_games(league, day):
    from routers.games.scoreboard import _completed_day_slate, _is_completed_day
    import scoreboard_store

    # A scheduled editorial refresh reuses the scoreboard collector's last observation.
    # Live score freshness and upstream fallback belong to the separate live endpoint.
    snapshot = scoreboard_store.read(league, day)
    if league not in {"nfl", "nba", "nhl", "ncaaf"}:
        return snapshot["games"] if snapshot is not None else []
    if _is_completed_day(league, day):
        games, source, _, _ = _completed_day_slate(league, day, allow_upstream=False)
        if source != "unavailable" or snapshot is not None:
            return games
    elif snapshot is not None:
        return snapshot["games"]
    raise RuntimeError(f"No published scoreboard for {league} on {day}")


def _health(con, now):
    return {league: prop_provider_health.load_provider_health(con, league, now) for league in home_edition.LEAD_LEAGUES}


def _exclusions(health):
    return {league: prop_provider_health.unusable_providers(providers) for league, providers in health.items()}


def refresh(con, db_path: str, *, now: dt.datetime | None = None, loaders=None) -> dict:
    clock = None if now is not None else lambda: dt.datetime.now(dt.timezone.utc)
    now = now if now is not None else clock()
    health = _health(con, now)
    load_health = lambda con, league, now: health[league]
    sources = {"games": _stored_games, "image": _photo, "provider_health": load_health, **(loaders or {})}
    if sources["image"] is _photo:
        editorial_images.init(con)
    if "lead" not in sources:
        inputs = LeadInputs(con, now)
        inputs.loaders["provider_health"] = load_health

        @lru_cache(maxsize=None)
        def lead(con, league, game_id, now):
            return story_lead.refresh_lead(con, league, game_id, now=now, loaders=inputs.loaders,
                                           evidence=inputs.signature, clock=clock, schema_ready=True)

        def stories(con, now):
            # The same lead backs game detail and News for previews just beyond today's slate.
            until = story_lead._iso(now + dt.timedelta(hours=48))
            future = con.execute("""SELECT DISTINCT league,game_id FROM scoreboard_snapshots
                WHERE state='pre' AND start_time>? AND start_time<=?
                AND game_date>? ORDER BY league,game_id""", (story_lead._iso(now), until, home_edition.ct_day(now)))
            for league, game_id in future.fetchall():
                if league in home_edition.LEAD_LEAGUES:
                    lead(con, league, game_id, now)
            return home_edition.load_stories(con, now)

        sources.setdefault("stories", stories)
        sources.update(lead=lead, board_props=inputs.loaders["props"])
    rows: list = []
    edition = home_edition.build(con, now=now, loaders=sources, research_board=rows)
    errors = {key: reason for key, reason in edition["absent"].items()
              if key.startswith(("scoreboard_", "lead_", "research_")) or key in {"stories", "free_cards_record"}}
    if errors:
        raise RuntimeError(f"Edition sources unavailable: {errors}")
    if _exclusions(_health(con, clock() if clock else now)) != _exclusions(health):
        raise RuntimeError("Provider exclusions changed while building the edition")
    if "lead" not in (loaders or {}):
        inputs.save_histories()
    home_edition_store.publish(db_path, edition, rows, exclusions=_exclusions(health))
    return edition


def recheck_leads(con):
    """Keep game detail and News previews fresh without touching the daily edition."""
    now = dt.datetime.now(dt.timezone.utc)
    health = _health(con, now)
    inputs = LeadInputs(con, now)
    inputs.loaders["provider_health"] = lambda con, league, now: health[league]
    games = con.execute("""SELECT DISTINCT league,game_id FROM scoreboard_snapshots
        WHERE state='pre' AND start_time>? AND start_time<=? ORDER BY league,game_id""",
        (story_lead._iso(now), story_lead._iso(now + dt.timedelta(hours=48)))).fetchall()
    for league, game_id in games:
        if league in home_edition.LEAD_LEAGUES:
            story_lead.refresh_lead(con, league, game_id, now=now, loaders=inputs.loaders,
                                    evidence=inputs.signature, clock=lambda: dt.datetime.now(dt.timezone.utc),
                                    schema_ready=True)
    inputs.save_histories()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=("dev", "prod"))
    parser.add_argument("--leads-only", action="store_true")
    parser.add_argument("--force", action="store_true", help="rebuild an edition already published today")
    options = parser.parse_args()
    path = os.environ.get("LP_DB_PATH")
    if not path and options.environment:
        filename = "picks.dev.db" if options.environment == "dev" else "picks.db"
        path = str(Path(__file__).resolve().parent / "data" / filename)
    if not path:
        parser.error("LP_DB_PATH or --environment is required")
    db_path = Path(path).resolve()
    os.environ["LP_DB_PATH"] = str(db_path)
    if options.environment and not os.environ.get("LP_EDITORIAL_MEDIA"):
        folder = "editorial-media-dev" if options.environment == "dev" else "editorial-media"
        editorial_images.MEDIA = db_path.parent / folder
    start = time.monotonic()
    with db_path.with_suffix(".home-edition.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if options.leads_only else 0))
        except BlockingIOError:
            print("Home edition publisher is already running")
            return
        if not options.leads_only:
            day = home_edition.ct_day(dt.datetime.now(dt.timezone.utc))
            if home_edition_store.read(str(db_path), day) is not None:
                print(f"Home edition already published for {day}")
                return
        today = home_edition.ct_day(dt.datetime.now(dt.timezone.utc))
        if not options.force and home_edition_store.published_day(str(db_path)) == today:
            print(f"Home edition for {today} is already published")
            return
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=rw", uri=True, timeout=30)) as con:
            con.row_factory = sqlite3.Row
            if options.leads_only:
                recheck_leads(con)
                return
            edition = refresh(con, str(db_path))
    print(f"Published Home edition {edition['generated_at']}: {len(edition['scoreboard'])} games, "
          f"{edition['research']['total']} research lines, {time.monotonic() - start:.2f}s")


if __name__ == "__main__":
    main()
