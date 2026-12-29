"""Read-only feed projection of saved game previews and recaps."""
from datetime import datetime, timedelta, timezone
import card_image_capture as audit
import json
import logging
import re

LOG = logging.getLogger(__name__)
WINDOW = timedelta(hours=48)
BAD_STATUS = re.compile(r"postpon|cancel|suspend|abandon|delay|tbd|no contest", re.I)


def instant(value):
    if not isinstance(value, str) or len(value) <= 10:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)


def _columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _score(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value)
        return str(number) if float(value) == number and number >= 0 else None
    except (ValueError, TypeError, OverflowError):
        return None


def _headline(game, phase, league):
    away, home = game.get("away"), game.get("home")
    if not isinstance(away, dict) or not isinstance(home, dict):
        return None
    a, h = away.get("name"), home.get("name")
    if not all(isinstance(n, str) and n.strip() for n in (a, h)):
        return None
    if phase == "preview":
        return f"{a} vs. {h}: What to watch"
    if away.get("winner") is True and home.get("winner") is not True:
        winner, loser = away, home
    elif home.get("winner") is True and away.get("winner") is not True:
        winner, loser = home, away
    elif league in {"nba", "nfl", "ncaaf", "nhl", "mlb", "wnba", "ncaab"} and (
        away.get("winner") is not True and home.get("winner") is not True
    ):
        # The historic normalized team scoreboard omitted the publisher's winner
        # flag. For these sports, a completed unequal final score is decisive.
        a_score, h_score = _score(away.get("score")), _score(home.get("score"))
        if a_score is None or h_score is None or a_score == h_score:
            return f"{a} vs. {h}: Game recap"
        winner, loser = (away, home) if int(a_score) > int(h_score) else (home, away)
    else:
        return f"{a} vs. {h}: Game recap"
    ws, ls = _score(winner.get("score")), _score(loser.get("score"))
    suffix = f", {ws}-{ls}" if ws is not None and ls is not None and ws != ls else ""
    return f"{winner['name']} defeats {loser['name']}{suffix}"


def _card(row, now):
    try:
        game = json.loads(row["payload"])
    except (ValueError, TypeError):
        LOG.warning("Invalid scoreboard payload for %s:%s", row["league"], row["game_id"])
        return None
    if not isinstance(game, dict) or str(game.get("game_id")) != row["game_id"]:
        return None
    if row["state"] != game.get("state") or BAD_STATUS.search(
        " ".join(str(game.get(k) or "") for k in ("status", "status_detail"))
    ):
        return None
    start = instant(row["start_time"])
    if not start or not now - WINDOW <= start <= now + WINDOW:
        return None
    phase = None
    text, written = row["legacy_story"], instant(row["legacy_at"])
    if row["state"] == "pre" and start > now and game.get("completed") is not True:
        phase = "preview"
        # The deterministic table is populated only by the preview renderer.
        det_time = instant(row["preview_at"])
        if row["preview_story"] and det_time and start - WINDOW <= det_time < start and det_time <= now:
            text, written = row["preview_story"], det_time
        elif row["legacy_phase"] not in (None, "preview") or row["legacy_deterministic"]:
            return None
        if not written or not start - WINDOW <= written < start:
            return None
    elif row["state"] == "post" and game.get("completed") is True and start < now:
        phase = "recap"
        # Do not infer that a live-written legacy story is a recap merely because
        # kickoff passed. Old rows qualify only with positive final evidence.
        final_observed = instant(row["fetched_at"])
        known_final = row["legacy_phase"] == "recap" or (
            row["legacy_phase"] is None and (
                row["legacy_deterministic"] == 1 or
                (final_observed is not None and written is not None and written >= final_observed)
            )
        )
        if not known_final or not written or written <= start:
            return None
    if not phase or not written or written > now or not isinstance(text, str) or not text.strip():
        return None
    headline = _headline(game, phase, row['league'])
    if not headline:
        return None
    text = text.strip()
    excerpt = text if len(text) <= 260 else text[:257].rsplit(" ", 1)[0] + "…"
    return {
        "id": f"game:{row['league']}:{row['game_id']}:{phase}",
        "league": row["league"], "game_id": row["game_id"], "kind": phase,
        "title": headline, "excerpt": excerpt, "body": text,
        "story_time": written.isoformat(), "start_time": start.isoformat(),
        "source": "Legendary Picks",
    }


def game_story_feed(con, *, now=None, league=None, game_id=None):
    """Return eligible stories (full text internal only); no writes or network."""
    now = now or datetime.now(timezone.utc)
    if not _columns(con, "scoreboard_snapshots"):
        raise RuntimeError("Scoreboard snapshot store unavailable")
    legacy = _columns(con, "game_story")
    deterministic = _columns(con, "game_story_deterministic")
    fields = ["s.*"]
    joins = []
    for cols, table, alias, prefix in (
        (legacy, "game_story", "l", "legacy"),
        (deterministic, "game_story_deterministic", "d", "preview"),
    ):
        if cols:
            joins.append(f"LEFT JOIN {table} {alias} ON {alias}.league=s.league AND {alias}.game_id=s.game_id")
        for field, label in (("story", "story"), ("generated_at", "at")):
            fields.append(f"{alias}.{field} AS {prefix}_{label}" if cols else f"NULL AS {prefix}_{label}")
    fields.append("l.story_phase AS legacy_phase" if "story_phase" in legacy else "NULL AS legacy_phase")
    fields.append("l.deterministic AS legacy_deterministic" if "deterministic" in legacy else "NULL AS legacy_deterministic")
    # Restrict to a small date window (plus timezone day boundary); newest snapshot
    # wins even if its state has changed or it is no longer eligible.
    args = [(now - WINDOW - timedelta(days=1)).date().isoformat(),
            (now + WINDOW + timedelta(days=1)).date().isoformat()]
    where = ["s.game_date BETWEEN ? AND ?", "s.league NOT IN ('wc','esports')"]
    if league:
        where.append("s.league=?")
        args.append(league)
    if game_id:
        where.append("s.game_id=?")
        args.append(game_id)
    sql = f"SELECT {', '.join(fields)} FROM scoreboard_snapshots s {' '.join(joins)} WHERE {' AND '.join(where)} ORDER BY s.fetched_at DESC, s.game_date DESC"
    seen, cards = set(), []
    for row in con.execute(sql, args):
        key = (row["league"], row["game_id"])
        if key in seen:
            continue
        seen.add(key)
        card = _card(row, now)
        if card:
            cards.append(card)
    return sorted(cards, key=lambda row: (row["story_time"], row["id"]), reverse=True)


def _final(con, card, lead):
    """A recap titled by its current final angle (game_angle.py). The pregame lead is only read to
    resolve a streak; it is never attached to a recap."""
    import game_angle
    import story_lead
    game = story_lead.load_game(con, card["league"], card["game_id"])
    angle = game_angle.current(con, card["league"], card["game_id"], game or {}, lead)
    if angle and angle["phase"] == "final":
        excerpt = (angle.get("resolution") or {}).get("text") or card["title"]
        card = {**card, "title": angle["headline"], "excerpt": excerpt}
    return card, game, angle


def recap_story(con, card, game, angle):
    """The subject a recap card's photo must show: the athlete its headline names when the final's
    own box score puts him on that team, else the team. Shared by the readers and the free worker
    (recap_photo_worker.py) so both work on the same subjects. Returns (story, score graphic)."""
    import recap_photos as rp
    from nfl_highlights import stored_final
    summary = None
    try:
        summary = stored_final(con, card["game_id"])
    except Exception:
        LOG.exception("stored NFL final unreadable for %s", card["game_id"])
    colors = {}
    for side in (((summary or {}).get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []:
        team = side.get("team") or {}
        if re.fullmatch(r"[0-9a-fA-F]{6}", team.get("color") or ""):
            colors[team.get("abbreviation")] = "#" + team["color"]
    subject = (angle or {}).get("subject") or {}
    away, home = (game.get("away") or {}).get("abbrev"), (game.get("home") or {}).get("abbrev")
    team = subject.get("team") or (angle or {}).get("team")
    if team not in (away, home):
        team = None
    subject_id = None
    if subject.get("kind") == "player" and team and rp.affiliated(summary, rp.espn_id_for(con, subject.get("lp_id")), team):
        subject_id = subject["lp_id"]
    stat = f"{subject['name']} {subject['stat']}" if subject_id and subject.get("stat") else None
    story = {"league": "nfl", "game_id": card["game_id"], "event_date": rp.event_date(card.get("start_time")),
             "team": team, "opponent": away if team == home else home if team else None,
             "subject_id": subject_id, "role": subject.get("role"), "name": subject.get("name") if subject_id else None,
             "headline": card.get("title")}
    return story, rp.score_graphic("nfl", game, stat, colors)


def _photos(con, items):
    """NFL recap photos and the score graphic fallback (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md).
    Reads stored candidates in one query for all visible cards; no network, no writes, no queue."""
    import recap_photos as rp
    stories = []
    for i, (card, game, angle) in enumerate(items):
        if card["league"] != "nfl" or card["kind"] != "recap" or not game:
            continue
        story, graphic = recap_story(con, card, game, angle)
        stories.append((i, story, graphic))
    out = [c for c, _, _ in items]
    if not stories:
        return out
    keys = [k for _, st, _ in stories for k in ((rp.player_key(st["subject_id"]) if st["subject_id"] else None),
                                                 (rp.team_key(st["team"]) if st["team"] else None))]
    pool = rp.load_candidates(con, "nfl", keys)
    media = rp.media_folder()
    for i, st, graphic in stories:
        image = None
        if st["team"] and media is not None:
            image = rp.choose_for(st, ("story",), pool, media)["story"]["image"]
        out[i] = {**out[i], "image": image, "fallback": graphic}
    return out


def enrich(con, cards, *, now=None):
    """The one enrichment shared by the News list, the News detail and Home: final angle for
    recaps, NFL recap photo or score graphic, and the stored lead for previews. A failure to load
    preview leads never stops the recap enrichment."""
    preview_leads, recap_leads = {}, {}
    try:
        import story_lead
        preview_keys = {(c["league"], c["game_id"]) for c in cards if c["kind"] == "preview"}
        recap_keys = [(c["league"], c["game_id"]) for c in cards if c["kind"] == "recap"]
        preview_leads = story_lead.stored_headlines(con, list(preview_keys), preview_keys=preview_keys, now=now)
        recap_leads = story_lead.stored_headlines(con, recap_keys)
    except Exception:
        LOG.exception("story lead lookup failed")
    items = []
    for card in cards:
        game = angle = None
        if card["kind"] == "recap":
            try:
                card, game, angle = _final(con, card, recap_leads.get((card["league"], card["game_id"])))
            except Exception:
                LOG.exception("final angle failed for %s:%s", card["league"], card["game_id"])
        items.append((card, game, angle))
    try:
        import recap_photos
        cards = _photos(con, items) if recap_photos.serving() else [c for c, _, _ in items]
    except Exception:
        LOG.exception("recap photo selection failed")
        for item, _, _ in items:
            if item.get("kind") == "recap":
                audit.note(league=item.get("league"), game_id=item.get("game_id"), slot="story",
                           error="Recap photo selection failed")
        cards = [c for c, _, _ in items]
    out = []
    for card in cards:
        lead = preview_leads.get((card["league"], card["game_id"])) if card["kind"] == "preview" else None
        if lead and lead.get("headline"):
            card = {**card, "title": lead["headline"], "lead": lead,
                    "link": f"/game/{card['league']}/{card['game_id']}?story=lead"}
        else:
            card = {**card, "link": f"/game/{card['league']}/{card['game_id']}"}
        out.append(card)
    return out


def _with_leads(con, cards, *, now=None):
    return enrich(con, cards, now=now)


@audit.capture("news_detail")
def detail(con, league, game_id, kind):
    """One story with its body, enriched exactly as the list is."""
    for story in game_story_feed(con, league=league, game_id=game_id):
        if story["kind"] == kind:
            return enrich(con, [story])[0]
    return None


@audit.capture("news")
def list_cards(con, *, limit=20, league=None, now=None):
    cards = game_story_feed(con, now=now, league=league)
    shown = _with_leads(con, cards[:limit], now=now)
    return {"stories": [{k: v for k, v in c.items() if k != "body"} for c in shown],
            "leagues": sorted({c["league"] for c in cards})}
