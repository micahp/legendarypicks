# Watch source registry

## Purpose

The Watch page is source-first: it can surface any official free broadcast,
regardless of sport. A source row is **not** a promise that every video on a
channel is a game, free, live, or embeddable.

`backend/routers/watch_registry.py` is the single source of truth for audited
publishers. `GET /api/watch/sources` exposes that read-only contract without
performing upstream network work.

## Publication contract

The collector is `backend/watch_collect.py` (bounded scheduled job).  It reads
this registry, runs the publication checks, and atomically writes one published
snapshot to `backend/data/watch_broadcasts.json`, which `/api/watch/broadcasts`
serves.  The registry module only reads that file; it never performs network
work.

## What the collector publishes

Only `youtube_embed` rows are collected.  An `external_free` row (FIFA+) is a
link-out destination and is skipped, never rendered as an iframe.  An
`event_specific` row (FIBA) is not free by default, so each of its events must
additionally clear the per-event free check before it can be published.

A card is published only when all of these are true:

1. The registry names the official publisher and evidence for that source.
2. The exact video/event is live or upcoming, rather than a VOD, draw, press
   conference, reaction show, or generic channel page.
3. The event is free in the applicable territory. `event_specific` does not
   mean free by default.
4. For `youtube_embed`, the concrete video passes the existing YouTube
   ownership/live/oEmbed checks. For `external_free`, LP links out unless that
   provider's iframe policy has been independently verified.

Failure of any check means no card is published. The collector should retain
its last successful snapshot separately and report the failed source/check;
it must not substitute a random or stale channel video.

## Registry states

| Field | Meaning |
| --- | --- |
| `youtube_embed` | Eligible only for a resolved, official, embeddable YouTube video. |
| `external_free` | Free official destination; outbound only until iframe behavior is verified. |
| `always_free` | The publisher currently represents its covered events as free, subject to stated territory notes. |
| `event_specific` | A per-event official availability check is mandatory. |

## First sources

- PWHL YouTube is eligible for title-filtered discovery, with the explicit
  country exceptions stored in the registry.
- FIBA YouTube is discovery metadata only until a particular competition's
  official watch notice verifies free availability; memberships and blackouts
  vary.
- FIFA+ is a free-link research source, not an iframe source.

The next implementation slice is a bounded scheduled collector that reads this
registry, writes an atomic published snapshot, and exposes only validated
concrete events to `/api/watch`.

**Status 2026-10-13: implemented.**  `backend/watch_collect.py` discovers
live/upcoming videos on each embeddable source's official channel, runs the
title, ownership, embed, and per-event-free gates, and atomically writes
`backend/data/watch_broadcasts.json`.  `/api/watch/broadcasts` serves the
snapshot when present and falls back to the hand-verified seed otherwise, so the
page proves the player works before the first tick.  A discovery failure carries
the source's last verified entries forward with their original `checkedAt` and
records the failure in `errors`; it never substitutes a different video.
`backend/test_watch_collect.py` covers every gate without network.

The timer (`ops/systemd/legendarypicks-watch-collect.*`) runs every 10 minutes on
the dev box since 2026-12-24.  Remaining work: decide whether `event_specific` sources should be promoted to auto-publish
once their watch-notice check is automated.
