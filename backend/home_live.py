"""The homepage's live refresh: today's scoreboard and the clip metadata LP already stores.

Spec: docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md (Implementation map). The homepage
reads GET /api/home/edition once, then GET /api/home/live once a minute while the tab is
visible. This response is small and cached: it rebuilds no research, story or lead.

  scoreboard  the same rows the edition serves (home_edition.load_slate), including games
              carried across Central midnight;
  clips       one row per stored clip for live games and finals on the slate, read in bulk
              from what the collectors already saved: the NFL.com game-center catalog
              (nfl_highlights.py), ESPN clip pages named by stored game summaries, and NHL goal
              clips (nhl_highlights.py). No publisher request happens here;
  failed      leagues whose scoreboard could not be read. The page keeps its previous rows
              for those leagues and marks them stale rather than dropping them.

Except for separately verified official reels, every clip here is a publisher page link (`playback.kind == "link"`): LP has no permission
to embed or rehost NFL.com or ESPN video, so the page shows a labeled link and no Play
control for them. Inline playback comes only from sources the page can actually play
(verified game reels and enabled NHL embeds). X posts are shown separately.
"""
from __future__ import annotations

import card_image_capture as audit
import datetime as dt
import json
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

import home_edition
import home_reels
import story_lead

LOG = logging.getLogger(__name__)

COMPILATION = re.compile(r"\b(highlights|recap|top plays|every|all of|best of|condensed)\b", re.I)
# A finished game's stored summary does not change, so its ESPN clip list is read once and
# kept briefly; the expiry filter is applied again on every read.
_FINAL_MEMO: Dict[tuple, tuple] = {}
FINAL_MEMO_SECONDS = 600


def _num(value) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _clip(league: str, game_id: str, provider: str, raw: dict, kind: str) -> Optional[dict]:
    url = raw.get("url") or ""
    if not raw.get("id") or not raw.get("title") or not url.startswith("https://"):
        return None
    return {
        "league": league, "game_id": str(game_id), "clip_id": str(raw["id"]), "provider": provider,
        "play_id": str(raw["playId"]) if raw.get("playId") else None,
        "headline": raw["title"], "poster": raw.get("thumbnail") or None,
        "duration": _num(raw.get("duration")),
        "occurred_at": raw.get("occurredAt"),
        "published_at": raw.get("published") or None,
        "first_seen": raw.get("firstSeen") or None,
        "kind": kind, "playback": {"kind": "link"}, "source_url": url, "play_score": raw.get("playScore"),
    }


def load_nfl_catalog(event: str) -> dict:
    import nfl_highlights
    return nfl_highlights.read(event)


def load_nfl_final_clips(con, event: str) -> list:
    from nfl_highlights import stored_final
    from espn_clips import espn_clips
    key = ("nfl", event)
    hit = _FINAL_MEMO.get(key)
    if hit and time.monotonic() - hit[0] < FINAL_MEMO_SECONDS:
        summary_clips = hit[1]
    else:
        summary = stored_final(con, event)
        summary_clips = espn_clips(summary) if summary else []
        _FINAL_MEMO[key] = (time.monotonic(), summary_clips)
    now = dt.datetime.now(dt.timezone.utc)
    return [c for c in summary_clips if not c.get("expires") or story_lead._parse(c["expires"]) is None
            or now < story_lead._parse(c["expires"])]


def load_nhl_clips(con, game_id: str, final: bool) -> list:
    import nhl_highlights
    return nhl_highlights.read(con, game_id, final)


LOADERS: Dict[str, Callable] = {
    "nfl_catalog": load_nfl_catalog, "nfl_final_clips": load_nfl_final_clips, "nhl_clips": load_nhl_clips,
}


def clips_for(con, slate: list, L: Dict[str, Callable], absent: dict) -> list:
    """Stored clip metadata for the slate's live games and finals, one row per distinct clip."""
    out: List[dict] = []
    seen = set()

    def add(row: Optional[dict]) -> None:
        if not row:
            return
        key = (row["league"], row["game_id"], row["provider"], row["clip_id"])
        if key not in seen:
            seen.add(key)
            out.append(row)

    # Read only the video arrays for canonical ESPN events in the current slate.
    # Publisher pages have no verified inline player. Respect their embargo and expiry.
    from espn_clips import espn_clips
    for league in ("nba", "ncaaf"):
        ids = [str(g["game_id"]) for g in slate if g["league"] == league and
               g["state"] in ("in", "post") and str(g["game_id"]).isdigit()]
        if not ids:
            continue
        try:
            rows = con.execute(
                f"""SELECT espn_event_id, json_extract(payload, '$.videos') FROM game_summaries
                    WHERE league=? AND espn_event_id IN ({','.join('?' for _ in ids)})
                    AND json_valid(payload)""", (league, *ids))
            for event, videos in rows:
                for raw in espn_clips({"videos": json.loads(videos or "[]")}):
                    kind = "compilation" if COMPILATION.search(raw["title"]) else "play"
                    add(_clip(league, event, "espn", raw, kind))
        except Exception as exc:
            absent[f"clips_{league}"] = f"clip read failed: {type(exc).__name__}"

    for g in slate:
        if g["state"] not in ("in", "post"):
            continue
        lg, gid = g["league"], g["game_id"]
        try:
            if lg == "nfl" and str(gid).isdigit():
                from home_play_context import attach_nfl
                rows = [dict(c) for c in (L["nfl_catalog"](gid) or {}).get("clips") or []]
                try:
                    attach_nfl(con, str(gid), rows, g["state"] == "post")
                except Exception as exc:
                    absent[f"play_context_nfl_{gid}"] = type(exc).__name__
                for raw in rows:
                    kind = "play" if raw.get("type", "In Game Highlight") == "In Game Highlight" else "compilation"
                    add(_clip(lg, gid, "nfl.com", raw, kind))
                if g["state"] == "post":
                    for raw in L["nfl_final_clips"](con, gid) or []:
                        add(_clip(lg, gid, "espn", raw, "compilation" if COMPILATION.search(raw.get("title") or "") else "play"))
            elif lg == "nhl":
                for raw in L["nhl_clips"](con, gid, g["state"] == "post") or []:
                    add(_clip(lg, gid, "espn", raw, "play"))
        except Exception as exc:  # one game's catalog never blanks the others
            absent[f"clips_{lg}_{gid}"] = f"clip read failed: {type(exc).__name__}"
    return out


@audit.capture("live")
def live(con, now: Optional[dt.datetime] = None, loaders: Optional[Dict[str, Callable]] = None) -> Dict[str, Any]:
    L = {**home_edition.LOADERS, **LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    absent: Dict[str, str] = {}
    slate, _earlier = home_edition.load_slate(con, now, L, absent)
    failed = sorted(k.split("_", 1)[1] for k in absent if k.startswith("scoreboard_") and k.count("_") == 1)
    return {
        "contract": "home-live-v1", "generated_at": story_lead._iso(now), "day": home_edition.ct_day(now),
        "scoreboard": slate, "clips": clips_for(con, slate, L, absent) + home_reels.read(slate, now), "failed": failed, "absent": absent,
    }
