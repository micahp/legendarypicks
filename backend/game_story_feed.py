"""Read-only feed projection of saved game previews and recaps."""
from datetime import datetime, timedelta, timezone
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
        if row["league"] == "nfl" and row["legacy_stale"]:
            return None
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
    fields.append("l.evidence_stale AS legacy_stale" if "evidence_stale" in legacy else "0 AS legacy_stale")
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


def _with_leads(con, cards):
    """A preview with a stored story lead (story_lead.py) is titled by the lead's headline and
    carries its featured prop, so News opens on the same finding as the game page."""
    try:
        import story_lead
        leads = story_lead.stored_headlines(
            con, [(c["league"], c["game_id"]) for c in cards])
    except Exception:
        LOG.exception("story lead lookup failed")
        return cards
    out = []
    for card in cards:
        if card["kind"] == "recap":
            import game_angle
            game = story_lead.load_game(con, card["league"], card["game_id"])
            angle = game_angle.current(con, card["league"], card["game_id"], game or {},
                                       leads.get((card["league"], card["game_id"])))
            if angle and angle["phase"] == "final":
                excerpt = (angle.get("resolution") or {}).get("text") or card["title"]
                card = {**card, "title": angle["headline"], "excerpt": excerpt}
        lead = leads.get((card["league"], card["game_id"])) if card["kind"] == "preview" else None
        if lead and lead.get("headline"):
            card = {**card, "title": lead["headline"], "lead": lead,
                    "link": f"/game/{card['league']}/{card['game_id']}?story=lead"}
        else:
            card = {**card, "link": f"/game/{card['league']}/{card['game_id']}"}
        out.append(card)
    return out


def list_cards(con, *, limit=20, league=None, now=None):
    cards = game_story_feed(con, now=now, league=league)
    shown = _with_leads(con, cards[:limit])
    return {"stories": [{k: v for k, v in c.items() if k != "body"} for c in shown],
            "leagues": sorted({c["league"] for c in cards})}
