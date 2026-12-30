"""The homepage's live refresh: today's scoreboard and the clip metadata LP already stores.

Spec: docs/specifications/HOMEPAGE-LIVE-UPCOMING-PAST.md (Implementation map). The homepage
reads GET /api/home/edition once, then GET /api/home/live once a minute while the tab is
visible. This response is small and cached: it rebuilds no research, story or lead.

  scoreboard  the same rows the edition serves (home_edition.load_slate), including games
              carried across Central midnight;
  clips       one row per stored clip for live games and finals on the slate, read in bulk
              from what the collectors already saved: the NFL.com game-center catalog
              (nfl_highlights.py), ESPN clip pages named by a stored NFL final, and NHL goal
              clips (nhl_highlights.py). No publisher request happens here;
  failed      leagues whose scoreboard could not be read. The page keeps its previous rows
              for those leagues and marks them stale rather than dropping them.
  leads       for each featured game in the published edition that has started, the game's
              last pregame lead: the same stored game_story_lead row the game page serves
              frozen (story_lead.get_lead). The daily edition is built in the morning; the
              game-leads timer keeps this row current until the start. The page shows this
              line on the started game's card, so Home and the game page agree. A row whose
              line was not captured before the start is never served.

Every clip here is a publisher page link (`playback.kind == "link"`): LP has no permission
to embed or rehost NFL.com or ESPN video, so the page shows a labeled link and no Play
control for them. Inline playback comes only from sources the page can actually play
(the hand-selected X posts and, on development, the NHL goal player).
"""
from __future__ import annotations

import card_image_capture as audit
import datetime as dt
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional

import home_edition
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
        # No source publishes the wall-clock time of the play itself, so it stays unknown.
        "occurred_at": None,
        "published_at": raw.get("published") or None,
        "first_seen": raw.get("firstSeen") or None,
        "kind": kind, "playback": {"kind": "link"}, "source_url": url, "play_score": None,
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


def load_edition_leads(con) -> set:
    """(league, game_id) of every lead in the published edition (home_edition_store)."""
    import home_edition_store
    row = con.execute("PRAGMA database_list").fetchone()
    path = row[2] if row else None
    snapshot = home_edition_store.read(path) if path else None
    if not snapshot:
        return set()
    edition = snapshot[1]
    return {(l["league"], str(l["game_id"])) for l in [edition.get("lead"), *edition.get("discoveries", [])] if l}


LOADERS: Dict[str, Callable] = {
    "nfl_catalog": load_nfl_catalog, "nfl_final_clips": load_nfl_final_clips, "nhl_clips": load_nhl_clips,
    "edition_leads": load_edition_leads,
}

# What the Home card and its chart draw from a lead. Same-game alternatives stay on the game page.
_LEAD_KEYS = ("league", "game_id", "header", "headline", "body", "window_title", "window_text", "caveat",
              "stakes", "start_time", "updated_at")
_FEATURED_KEYS = ("player_id", "player", "team", "market", "market_label", "line", "provider", "captured_at",
                  "windows", "chart", "last_five")


def pregame_leads(con, slate: list, L: Dict[str, Callable], absent: dict) -> list:
    """The last pregame lead of each started featured game, as the game page serves it frozen."""
    started = [g for g in slate if g["state"] in ("in", "post")]
    if not started:
        return []
    try:
        featured = L["edition_leads"](con)
        has_table = con.execute("SELECT 1 FROM sqlite_master WHERE name='game_story_lead'").fetchone()
    except Exception as exc:
        absent["leads"] = f"lead read failed: {type(exc).__name__}"
        return []
    if not has_table:
        return []
    out = []
    for g in started:
        lg, gid = g["league"], str(g["game_id"])
        if (lg, gid) not in featured:
            continue
        try:
            row = con.execute("SELECT payload, built_at, withheld FROM game_story_lead WHERE league=? AND game_id=?",
                              (lg, gid)).fetchone()
            lead = story_lead._saved_lead({"payload": row[0], "built_at": row[1], "withheld": row[2]}) if row else None
        except Exception as exc:  # one game's row never blanks the others
            absent[f"lead_{lg}_{gid}"] = f"lead read failed: {type(exc).__name__}"
            continue
        f = (lead or {}).get("featured") or {}
        start = story_lead._parse(lead.get("start_time") if lead else None) or story_lead._parse(g.get("start_time"))
        captured = story_lead._parse(f.get("captured_at"))
        if not lead or not f or start is None or captured is None or captured >= start:
            continue  # the game page's rule: only a line captured before the start is a pregame line
        card = {k: lead.get(k) for k in _LEAD_KEYS}
        card.update(league=lg, game_id=gid, featured={k: f.get(k) for k in _FEATURED_KEYS},
                    links={k: (lead.get("links") or {}).get(k) for k in ("history", "props", "share")})
        out.append(card)
    return out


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

    for g in slate:
        if g["state"] not in ("in", "post"):
            continue
        lg, gid = g["league"], g["game_id"]
        try:
            if lg == "nfl" and str(gid).isdigit():
                for raw in (L["nfl_catalog"](gid) or {}).get("clips") or []:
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
        "scoreboard": slate, "clips": clips_for(con, slate, L, absent),
        "leads": pregame_leads(con, slate, L, absent), "failed": failed, "absent": absent,
    }
