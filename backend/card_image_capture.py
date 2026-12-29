"""Capture selection evidence within a single builder call without changing public JSON."""
import logging
from contextvars import ContextVar
from functools import wraps
from urllib.parse import urlsplit

from card_image_audit import destination, encode, events, record, timestamp

_trace = ContextVar("image_trace", default=None)
log = logging.getLogger(__name__)


def note(**event):
    trace = _trace.get()
    if trace is not None:
        trace.append(event)


def cards(surface, payload, args):
    if surface == "recap":
        header = args[0]["header"]
        yield "recap_hero", payload, dict(league="nfl", game_id=header.get("id"), team=payload["winner"]["team"],
                                           start_time=header["competitions"][0].get("date"),
                                           images={"hero": payload.get("image"),
                                                   "mobile": payload.get("image_mobile", payload.get("image"))})
    elif surface in ("collectibles", "news_detail"):
        yield payload["kind"], payload, {}
    else:
        games = {(g["league"], str(g["game_id"])): g for g in payload.get("scoreboard", [])}
        groups = {"home": ("lead", "discoveries", "stories", "free_research", "around", "scoreboard", "recent_finals"),
                  "news": ("stories",), "publisher": ("featured", "latest"), "live": ("clips",)}
        for group in groups[surface]:
            items = payload.get(group) or []
            for card in [items] if isinstance(items, dict) else items:
                game = games.get((card.get("league"), str(card.get("game_id"))), {})
                yield group, card, {"start_time": card.get("start_time") or game.get("start_time")}


def describe(kind, card, extra, trace):
    data = {**card, **extra}
    images = data.get("images") or {}
    if images:
        slots = {}
        extra = {**extra, "_card_json": encode(card)}
        for slot, image in images.items():
            selection = describe(kind, card, {**extra, "images": None, "image": image, "_slot": slot}, trace)
            slots[slot] = {k: v for k, v in selection.items()
                           if k.startswith("image_") or k in ("source_url", "fallback_level", "failure_reason")}
            if slot == "hero" or len(slots) == 1:
                primary = selection
        return {**primary, "slots": slots}
    lead = data.get("lead") or data
    current = lead.get("current") or {}
    subject = (current.get("subject") or {}) if current else (lead.get("featured") or {})
    league = data.get("league")
    game = data.get("game_id") or data.get("gameId")
    player = subject.get("lp_id") or subject.get("player_id") or data.get("player_id")
    team = subject.get("team") or current.get("team") or data.get("team")
    image = data.get("image") or data.get("photo") or {}
    if isinstance(image, str):
        image = {"url": image}
    url = image.get("url") or data.get("image_url") or data.get("poster")
    slot = data.get("_slot") or {"stories": "story", "recap": "story"}.get(kind, kind)
    evidence = []
    for event in trace:
        if event.get("league") != league:
            continue
        if event.get("game_id") is not None:
            if str(event["game_id"]) != str(game) or event.get("slot") != slot:
                continue
            player = event.get("player") or player
            team = event.get("team") or team
        elif not player and event.get("selected") and event["selected"] == image.get("id") and kind in ("stories", "lead", "discoveries"):
            if event.get("slot") != slot:
                continue
        elif kind == "recap_hero" and event.get("selected") and event["selected"] == image.get("id"):
            player = event.get("player")
        elif data.get("athleteId"):
            player = event.get("player") or player
        elif (not player or str(event.get("player")) != str(player) or event.get("slot") != slot
              or (team and event.get("team") and event["team"] != team)):
            continue
        evidence.append(event)
    chosen = next((e for e in evidence if e.get("selected") and e["selected"] == image.get("id")), {})
    image_player = image.get("player_id") or chosen.get("image_player")
    tier = image.get("tier")
    scene = image.get("scene") or chosen.get("scene") or image.get("kind")
    refused = [r for e in evidence for r in e.get("refused", [])]
    error = next((e["error"] for e in evidence if e.get("error")), None)
    graphic = bool(data.get("fallback"))
    level = 3 if graphic else 4
    reason = None
    if url:
        if tier == 5 or (not player and not data.get("image_url") and not data.get("poster")):
            outcome, level = "team_photo", 2
        elif tier == 3:
            outcome, level = "college_or_old_team", 1
        elif data.get("image_url") or data.get("poster"):
            outcome, level = ("clip_poster" if data.get("poster") else "publisher"), 0
        else:
            outcome = "headshot" if scene == "headshot" else "portrait" if scene in ("portrait", "card_art") or tier == 4 else "action"
            level = int(tier == 4)
    elif extra.get("historical") and not graphic:
        outcome, reason = "unknown", "Saved payload has no URL or lookup history"
    elif error:
        outcome, reason = "pipeline_error", error
    elif refused:
        outcome, reason = "none_eligible", encode(refused)
    elif any(e.get("pending") for e in evidence):
        outcome, reason = "pending", "Player photo search requested"
    elif kind in ("lead", "discoveries") and not (player and team) and not current:
        outcome, reason = "missing_identity", "Missing player or team for image lookup"
    elif kind == "clips":
        outcome, reason = "logo", "Clip provider supplied no poster"
    elif kind in ("featured", "latest"):
        outcome, reason = "logo", "No eligible publisher image"
    elif graphic:
        outcome, reason = "score_graphic", "No photo selected"
    elif not (player or team or data.get("home") or data.get("away") or data.get("opponent")):
        outcome, reason = "missing_identity", "No player, team or opponent"
    else:
        outcome, reason = "logo", "No photo supplied"
    source = image.get("source") or data.get("source_url") or data.get("link") or data.get("url")
    provider = (image.get("provider") or chosen.get("provider") or data.get("image_source")
                or data.get("publisher") or (data.get("provider") if data.get("poster") else None))
    if url and not provider:
        try:
            provider = urlsplit(source or url).hostname or "editorial"
        except ValueError:
            provider = None

    def side(key):
        value = data.get(key)
        return value.get("abbrev") if isinstance(value, dict) else value
    matchup = data.get("matchup") or data.get("header")
    if not matchup and side("away") and side("home"):
        matchup = f"{side('away')} @ {side('home')}"
    return dict(card_type=kind, league=league, game_id=game, matchup=matchup,
                game_start_at=data.get("start_time") or data.get("gameDate") or data.get("game_start_at"),
                player_id=player, player_name=subject.get("name") or subject.get("player") or data.get("player_name")
                or data.get("player") or data.get("name") or chosen.get("name"), team=team,
                headline=data.get("headline") or data.get("title") or data.get("ribbon") or matchup,
                body=data.get("body") or data.get("summary") or data.get("excerpt") or data.get("description") or data.get("statLine"),
                image_query=encode(evidence) if evidence else None, image_url=url, source_url=source,
                image_provider=provider, image_player_id=image_player, image_type=outcome, fallback_level=level,
                failure_reason=reason, card_json=extra.get("_card_json") or encode(card), slots={})


def capture(surface):
    def decorate(builder):
        @wraps(builder)
        def run(con, *args, **kwargs):
            if _trace.get() is not None:
                return builder(con, *args, **kwargs)
            try:
                folder = destination(con)
            except Exception:
                log.exception("Image audit database path unavailable")
                folder = None
            if not folder:
                return builder(con, *args, **kwargs)
            trace = []
            token = _trace.set(trace)
            at = timestamp()
            try:
                payload = builder(con, *args, **kwargs)
            finally:
                _trace.reset(token)
            if payload:
                try:
                    inputs = args or (kwargs.get("summary"),)
                    rows = [describe(kind, card, extra, trace) for kind, card, extra in cards(surface, payload, inputs)]
                    record(folder, surface, rows, at)
                except Exception:
                    log.exception("Could not capture %s image audit", surface)
            return payload
        return run
    return decorate


def reconstruct_home(folder, edition):
    """Import a saved Home JSON snapshot without attributing later search evidence to it."""
    from datetime import datetime, timezone

    if edition.get("contract") != "home-edition-v1":
        raise ValueError("Expected a Home edition snapshot")
    stamp = datetime.fromisoformat(edition["generated_at"])
    if stamp.tzinfo is None:
        raise ValueError("Missing edition timezone")
    at = stamp.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    if any(row.get("origin") == "reconstructed" and row.get("surface") == "home" and row["built_at"] == at
           for row in events(folder, at[:10], at[:10])):
        return
    rows = [describe(kind, card, {**extra, "historical": True}, []) for kind, card, extra in cards("home", edition, ())]
    record(folder, "home", rows, at, origin="reconstructed")
