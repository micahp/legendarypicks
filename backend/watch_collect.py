#!/usr/bin/env python3
"""Bounded scheduled collector for the Watch source registry.

Reads the audited publisher registry (``routers/watch_registry.py``), discovers
concrete live/upcoming videos on each embeddable source's official channel, runs
the publication gates from ``docs/SPEC-watch-source-registry.md``, and atomically
writes one published snapshot that ``/api/watch/broadcasts`` serves.

    watch_collect.py              discover, verify, write the snapshot
    watch_collect.py --dry-run    discover and verify; write nothing
    watch_collect.py --report     print the current snapshot; no network

## The gates (any failure => no card for that event)

1. The source row is enabled, declares ``delivery: youtube_embed``, and its
   ``availability`` class is one this collector may publish.  An
   ``external_free`` row (FIFA+) is a link-out destination and never becomes a
   card; it is reported as skipped.  ``always_free`` publishes on the
   publisher's own representation.  ``event_specific`` (FIBA) is not free by
   default, so it is published only after the per-event check below confirms
   the event itself is publicly available -- never on the source's say-so.
2. The exact video is live or upcoming right now, not a VOD, draw, press
   conference, reaction show, or generic channel page.  The channel ``/streams``
   badge supplies live/upcoming/past; the title gate rejects show and press
   content.
3. The video belongs to the registry's official channel handle and permits
   embedding (oEmbed returns HTML).  Ownership and embeddability are the two
   checks that stop a wrong or dead video from ever reaching the player.

## Why it is bounded

One channel-page fetch per embeddable source, then per candidate that clears the
title gate: one watch page plus one oEmbed (ownership and embed check), and one
more watch page when the source is `event_specific` (the per-event free check)
and one more when the video is upcoming (its scheduled start).
The candidate loop is capped at ``MAX_CANDIDATES_PER_SOURCE``.  A quiet tick
costs one request per source.  Nothing here touches an ESPN host.  The count
actually spent is reported in the snapshot's ``requests`` field.

## Failure behaviour

A source whose discovery fails does not lose the board: its last verified
entries are carried forward with their ORIGINAL ``checkedAt`` (so the UI shows
the true age of the check) and the failure is recorded in ``errors``.  A failed
check never substitutes a different video, and a candidate that fails any gate
is dropped rather than published.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

from routers.esports.yt_live_resolver import (
    _channel_streams,
    _get,
    _is_embeddable,
    _watch_ownership_and_live,
)
from routers.watch_registry import WATCH_SOURCES

SCHEMA_VERSION = "watch-broadcast-v1"
REGISTRY_VERSION = "watch-source-v1"

PUBLICATION_RULE = (
    "Every listed broadcast is an official, free, concrete YouTube video that passed an "
    "embed check. Status is the last verified state, not a prediction."
)

# The two states the spec names as publishable.  An ended broadcast is a VOD, and
# the page already carries the registry seed to prove the player works.
PUBLISHABLE_STATUSES = ("live", "upcoming")

# One channel's /streams tab is small; this cap only exists so a pathological
# channel cannot turn one tick into an unbounded fan-out of watch-page fetches.
MAX_CANDIDATES_PER_SOURCE = 12


def snapshot_path():
    """Resolved per call, not at import, so a test can point it at a temp file."""
    return os.environ.get("LP_WATCH_SNAPSHOT") or os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "watch_broadcasts.json")
    )


# ---------------------------------------------------------------------------
# Gate 2: the title gate.
#
# Measured 2026-10-13 against the two live embeddable channels.  PWHL's channel
# carries 30 videos and every one is show content -- draft, expansion
# announcement, "GAME 4 REACTION", "PWHL REWIND".  A collector that matched on
# the channel alone would have published a draft show as a hockey game.  FIBA's
# board is the opposite shape: "LIVE - Flamengo v Defensor Sporting | Liga
# Sudamericana ...", a real fixture with a real opponent separator.
_SHOW_RE = re.compile(
    r"\b("
    r"reaction|draft|announcement|press|show|preview|recap|highlight|interview|"
    r"studio|breakdown|ceremony|trailer|podcast|rewind|analysis|roundtable|"
    r"countdown|postgame|post-game|pregame|pre-game|media day|watch party|"
    r"how to watch|behind the scenes|best of|top 10"
    r")\b",
    re.I,
)
# 'vs'/'v'/'@'/' - ' between two names.  A bare channel or a season retrospective
# has no such separator, which is the point.
_OPPONENT_RE = re.compile(r"(\svs?\.?\s|\s@\s|\s-\s)", re.I)


def event_title_ok(title):
    """(ok, reason).  A publishable title names two opponents and is not show content."""
    text = (title or "").strip()
    if not text:
        return False, "empty title"
    hit = _SHOW_RE.search(text)
    if hit:
        return False, "show/press content (%s)" % hit.group(1).lower()
    if not _OPPONENT_RE.search(text):
        return False, "no opponent separator"
    return True, "ok"


def _competition_from_title(title, publisher):
    """The competition segment of a broadcast title, else the publisher.

    Measured 2026-10-13: FIBA's titles are ``LIVE - A v B | Liga Sudamericana de
    Baloncesto FIBA 2026 | Group Phase`` and PWHL's are ``TEAM @ TEAM | COMP``.
    The competition is the segment AFTER the fixture, never the last segment --
    the last segment is a stage label ('Group Phase') when a third one exists.
    """
    parts = [p.strip() for p in (title or "").split("|") if p.strip()]
    if len(parts) >= 3:
        return parts[1]
    if len(parts) == 2:
        return parts[1]
    return publisher


# ---------------------------------------------------------------------------
# Gate 1: which registry rows may even be collected.


def _source_skip_reason(source):
    """Why this source publishes no cards automatically, or None if it may."""
    if source.get("delivery") != "youtube_embed":
        return (
            "delivery=%s is a link-out destination, never an iframe card"
            % source.get("delivery")
        )
    if not str(source.get("channel") or "").startswith("@"):
        return "youtube_embed source has no official channel handle"
    return None


# ---------------------------------------------------------------------------
# Gate 3: ownership + embeddability, reusing the resolver's verified checks.


def verify_video(video_id, handle):
    """(ok, reason).  Official channel ownership plus oEmbed embed permission."""
    if not video_id:
        return False, "no video id"
    owner, _channel_id, _is_live = _watch_ownership_and_live(video_id)
    want = (handle or "").lstrip("@").lower()
    got = (owner or "").lstrip("@").lower()
    if not got:
        return False, "channel owner not readable"
    if want and got != want:
        return False, "owner @%s is not the registered channel %s" % (got, handle)
    if not _is_embeddable(video_id):
        return False, "embedding not permitted (oEmbed refused)"
    return True, "ok"


# The phrase YouTube's page carries when a video is NOT behind a paywall,
# membership, or purchase gate.  Measured 2026-10-13 on an `always_free` PWHL
# game and on the `event_specific` FIBA Liga Sudamericana board; the collector
# publishes an `event_specific` event only when this check passes.
_PAYWALL_RE = re.compile(
    r'"paidContent":true|"isPaidContent":true|"requiresPurchase":true|"membersOnly":true',
    re.I,
)


# The page states that carry a readable answer.  Anything else (LOGIN_REQUIRED is
# YouTube's bot wall) has no paid marker to find, so it must not read as free.
_READABLE_RE = re.compile(r'"playabilityStatus":\{"status":"(?:OK|LIVE_STREAM_OFFLINE)"')


def per_event_free(video_id):
    """(ok, reason).  Per-event free-access check, the one `event_specific` needs.

    A source row is permission to CHECK, not a free claim.  This is the check:
    the video's own page must not be marked paid, members-only, or
    purchase-required.  A paywalled video fails here and is never published, so
    an `event_specific` source can contribute a card only for an event that is
    actually free right now.
    """
    if not video_id:
        return False, "no video id"
    try:
        html = _get("https://www.youtube.com/watch?v=" + video_id)
    except Exception as exc:                                           # noqa: BLE001
        return False, "free check failed (%s)" % type(exc).__name__
    if _PAYWALL_RE.search(html):
        return False, "video is paid or members-only, not free"
    if not _READABLE_RE.search(html):
        return False, "video page was not readable, free access unconfirmed"
    return True, "ok"


def channel_streams(handle):
    """The channel's videos.  Raises on an empty list, which is a failed fetch.

    The resolver swallows its own errors and returns [].  Both registered
    channels always list past videos, so [] never means "nothing is on".
    """
    items = _channel_streams(handle)
    if not items:
        raise RuntimeError("no videos readable on %s" % handle)
    return items


def scheduled_start(video_id):
    """The publisher's scheduled start as ISO UTC, or None when it is not published."""
    try:
        html = _get("https://www.youtube.com/watch?v=" + video_id)
    except Exception:                                                  # noqa: BLE001
        return None
    hit = re.search(r'"scheduledStartTime":"(\d+)"', html)
    if not hit:
        return None
    start = dt.datetime.fromtimestamp(int(hit.group(1)), dt.timezone.utc)
    return start.isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------


def _broadcast_row(source, video_id, title, status, checked_at, starts_at=None):
    return {
        "id": "%s-%s" % (source["id"], video_id),
        "sourceId": source["id"],
        "title": title,
        "competition": _competition_from_title(title, source.get("publisher") or ""),
        "videoId": video_id,
        "status": status,
        "checkedAt": checked_at,
        "startsAt": starts_at,
        "publisher": source.get("publisher"),
        "availability": source.get("availability"),
    }


def build_snapshot(previous=None, fetch=None, verify=None, now=None, starts=None):
    """One published snapshot.  Pure except for the injected fetch/verify/starts calls."""
    fetch = fetch or channel_streams
    verify = verify or verify_video
    now = now or dt.datetime.now(dt.timezone.utc)
    checked_at = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")

    prev_by_source = {}
    for row in (previous or {}).get("broadcasts", []):
        prev_by_source.setdefault(row.get("sourceId"), []).append(row)

    broadcasts, checks, errors = [], [], []
    # Per the repo's request-budget discipline: state the count spent, per host,
    # so a silent job is not one nobody can size later.  One channel fetch per
    # embeddable source, then one watch-page + one oEmbed fetch per candidate
    # that clears the title gate (plus one more watch page for the per-event free
    # check when the source is `event_specific`).
    requests = {"www.youtube.com": 0}

    for source in WATCH_SOURCES:
        if not source.get("enabled"):
            continue
        source_id = source["id"]

        reason = _source_skip_reason(source)
        if reason:
            checks.append({"sourceId": source_id, "published": 0, "note": reason})
            continue

        handle = source["channel"]
        try:
            items = fetch(handle)
            requests["www.youtube.com"] += 1
        except Exception as exc:                                       # noqa: BLE001
            errors.append(
                {"sourceId": source_id, "error": "%s: %s" % (type(exc).__name__, exc)}
            )
            # Carry forward the last verified entries, original checkedAt intact:
            # the age is the reader's warning, and no different video is invented.
            carried = prev_by_source.get(source_id, [])
            broadcasts.extend(carried)
            checks.append(
                {
                    "sourceId": source_id,
                    "published": len(carried),
                    "note": "discovery failed; carried forward %d last-verified entry(ies)"
                    % len(carried),
                }
            )
            continue

        candidates = [it for it in items if it.get("status") in PUBLISHABLE_STATUSES]
        published = rejected = failed = 0
        # `event_specific` is not free by default, so its events must clear the
        # per-event free check before they can be published.  `always_free` rows
        # publish on the publisher's own representation, no extra request.
        needs_free_check = source.get("availability") == "event_specific"
        for item in candidates[:MAX_CANDIDATES_PER_SOURCE]:
            title = item.get("title") or ""
            ok, why = event_title_ok(title)
            if not ok:
                rejected += 1
                continue
            ok, why = verify(item.get("videoId"), handle)
            requests["www.youtube.com"] += 2   # watch page (ownership) + oEmbed
            if not ok:
                failed += 1
                errors.append(
                    {"sourceId": source_id, "videoId": item.get("videoId"), "error": why}
                )
                continue
            if needs_free_check:
                ok, why = per_event_free(item.get("videoId"))
                requests["www.youtube.com"] += 1
                if not ok:
                    failed += 1
                    errors.append(
                        {"sourceId": source_id, "videoId": item.get("videoId"), "error": why}
                    )
                    continue
            starts_at = None
            if starts and item["status"] == "upcoming":
                starts_at = starts(item["videoId"])
                requests["www.youtube.com"] += 1
            broadcasts.append(
                _broadcast_row(source, item["videoId"], title, item["status"], checked_at, starts_at)
            )
            published += 1

        note = "ok"
        if not candidates:
            note = "no live or upcoming video on the channel right now"
        elif published == 0 and rejected:
            note = "every candidate was show/press content, not a game"
        checks.append(
            {
                "sourceId": source_id,
                "live_or_upcoming": len(candidates),
                "published": published,
                "rejected_title": rejected,
                "failed_verify": failed,
                "note": note,
            }
        )

    broadcasts.sort(key=lambda row: (row["status"] != "live", row.get("startsAt") or "9", row["id"]))
    return {
        "schemaVersion": SCHEMA_VERSION,
        "registryVersion": REGISTRY_VERSION,
        "generated_at": checked_at,
        "collector": "watch_collect.py",
        "broadcasts": broadcasts,
        "checks": checks,
        "errors": errors,
        "requests": requests,
        "publicationRule": PUBLICATION_RULE,
    }


def write_snapshot(payload, path=None):
    """Atomic replace: a reader never sees a half-written board.

    Always rewritten, even when the broadcast set is identical to the last run.
    ``generated_at`` is the collector's liveness proof, so skipping the write on
    unchanged content would make a healthy quiet board read as stale.
    """
    path = path or snapshot_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".partial"
    with open(tmp, "w") as fh:
        json.dump(payload, fh, indent=2, sort_keys=False)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def load_snapshot(path=None):
    path = path or snapshot_path()
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def report(path=None):
    path = path or snapshot_path()
    payload = load_snapshot(path)
    if payload is None:
        print("no snapshot at %s" % path)
        return 2
    print("%s  generated %s" % (path, payload.get("generated_at")))
    print("  %d broadcast(s), %d error(s)" % (len(payload.get("broadcasts", [])), len(payload.get("errors", []))))
    for row in payload.get("broadcasts", []):
        print("   [%s] %s  %s" % (row["status"], row["title"], row["videoId"]))
    for check in payload.get("checks", []):
        print("   check %s: %s" % (check["sourceId"], check.get("note")))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect verified Watch broadcasts.")
    parser.add_argument("--dry-run", action="store_true", help="discover and verify; write nothing")
    parser.add_argument("--report", action="store_true", help="print the current snapshot; no network")
    args = parser.parse_args(argv)

    if args.report:
        return report()

    payload = build_snapshot(previous=load_snapshot(), starts=scheduled_start)
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        print("dry run: wrote nothing", file=sys.stderr)
        return 0

    path = write_snapshot(payload)
    print(
        "%s  published %d broadcast(s) from %d source check(s), %d error(s)"
        % (payload["generated_at"], len(payload["broadcasts"]), len(payload["checks"]), len(payload["errors"]))
    )
    for check in payload["checks"]:
        print("   %s: %s" % (check["sourceId"], check.get("note")))
    for err in payload["errors"]:
        print("   ERROR %s: %s" % (err["sourceId"], err["error"]))
    print("wrote %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
