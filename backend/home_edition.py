"""The homepage edition: pregame stories and prop research on one page.

Spec: Micah's homepage direction of 2026-12-25 (docs/specifications/HOME-EDITION.md). The
homepage is where the two pilot priorities meet: pregame storytelling for acquisition
(docs/STRATEGY-pregame-stories.md) and historical prop research for the Pro pilot
(docs/STRATEGY-monetization.md).

GET /api/home/edition returns every piece the page draws. Nothing here writes a sentence or
computes a comparison of its own:

  scoreboard     today's games for leagues with chartable prop histories, as
                 /api/{league}/games serves them;
  lead           the highest-scoring story lead (story_lead.get_lead) among today's games that
                 have not started. When every game has started, the best frozen pregame lead,
                 marked frozen;
  discoveries    the other games' leads, upcoming first;
  stories        the News game-story cards (game_story_feed.list_cards), titled by their leads;
  around         injury, trade and staff items from the news store, newest first;
  free_research  up to FREE_CARDS complete research cards: the featured props of the lead and
                 the discoveries, with every window and the chart;
  research       every pregame main line on today's board, picked by the prop history audit's
                 rule (story_lead._main_lines). The line is always shown; the windows only on
                 the free cards. Each row also carries `odds` (the best sportsbook over and
                 under price on that exact line) and, where its windows are shown, `ev`.
                 Search and sorting run through /api/home/research;
  trending       players and markets whose research was opened most today, from
                 research_opens (POST /api/home/research-open). Empty until people open it.

A piece that cannot be computed is empty and `absent` names it with a reason.
"""
from __future__ import annotations

import datetime as dt
import json
from contextlib import closing
import re
import sqlite3
from typing import Any, Callable, Dict, List, Optional

import story_lead

try:
    from zoneinfo import ZoneInfo
    _CT = ZoneInfo("America/Chicago")
except Exception:  # pragma: no cover
    _CT = dt.timezone(dt.timedelta(hours=-6))

SLATE_LEAGUES = tuple(story_lead.FEATURE_MARKETS)
LEAD_LEAGUES = SLATE_LEAGUES
FREE_CARDS = 5
DISCOVERIES = 4
STORIES = 6
AROUND = 6
RESEARCH_PREVIEW = 8
TRENDING = 5

# How the research table names a market. Unknown markets are spelled from their key.
MARKET_LABELS = {
    "rushing_yards": "Rush Yds", "receiving_yards": "Rec Yds", "passing_yards": "Pass Yds",
    "receptions": "Receptions", "passing_tds": "Pass TDs", "rushing_attempts": "Rush Att",
    "passing_completions": "Completions", "passing_attempts": "Pass Att",
    "interceptions": "INTs", "anytime_td": "Anytime TD",
    "points": "Points", "rebounds": "Rebounds", "assists": "Assists", "threes": "Threes",
    "points_rebounds_assists": "Pts+Reb+Ast", "points_rebounds": "Pts+Reb",
    "points_assists": "Pts+Ast", "rebounds_assists": "Reb+Ast", "steals": "Steals",
    "blocks": "Blocks", "turnovers": "Turnovers",
    "shots_on_goal": "Shots on goal", "shots": "Shots on goal", "goals": "Goals",
    "saves": "Saves", "blocked_shots": "Blocked shots", "power_play_points": "PP points",
}
LEAGUE_LABELS = {"nfl": "NFL", "nba": "NBA", "nhl": "NHL", "ncaaf": "NCAAF"}


def market_label(market: str) -> str:
    key = (market or "").split("___")[0].lower()
    return MARKET_LABELS.get(key) or key.replace("_", " ").title()


def ct_day(now: dt.datetime) -> str:
    return now.astimezone(_CT).date().isoformat()


def _parse(value) -> Optional[dt.datetime]:
    return story_lead._parse(value)


# --------------------------------------------------------------------------- data access
# Plain functions so tests and the proof harness can substitute the source.

def load_games(lg: str, day: str) -> list:
    if lg not in ("nfl", "nba", "nhl", "ncaaf"):
        from _core import _db
        with closing(_db()) as db:
            return [json.loads(r[0]) for r in db.execute(
                "SELECT payload FROM scoreboard_snapshots WHERE league=? AND game_date=?", (lg, day))]
    from routers.games.scoreboard import get_games
    # The route function returns the HTTP response, not the list inside it.
    return json.loads(get_games(lg, day).body)


def load_espn_game_id(con, lg: str, game_id: str) -> Optional[str]:
    """ESPN's event id for a scoreboard row that carries another id.

    /api/{league}/games serves a finished NFL day from team_game_results, whose ids are
    nflverse's (2026_16_LA_SEA). Story leads, game pages and game stories key on ESPN's event
    id, so the edition resolves the row through nfl_schedule.espn (AGENTS.md: resolve NFL
    scoreboard ids against nfl_schedule.espn). A day counts as finished by the server's UTC
    date, so this happens on the evening of a CT game day, while late games are still live."""
    if lg != "nfl" or str(game_id).isdigit():
        return None
    try:
        row = con.execute("SELECT espn FROM nfl_schedule WHERE game_id=? AND espn IS NOT NULL",
                          (str(game_id),)).fetchone()
    except sqlite3.Error:
        return None
    return str(int(row[0])) if row and str(row[0]).replace(".0", "").isdigit() else None


def load_lead(con, lg: str, game_id: str, now: dt.datetime) -> dict:
    return story_lead.get_lead(con, lg, game_id, now=now)


def load_stories(con, now: dt.datetime) -> list:
    from game_story_feed import list_cards
    return list_cards(con, limit=STORIES * 2, now=now).get("stories") or []


def load_around(con, now: dt.datetime) -> list:
    since = (now - dt.timedelta(hours=48)).isoformat()
    try:
        rows = con.execute(
            """SELECT league, headline, url, source, published, layer FROM news_items
                WHERE league IN ('nfl','nba','nhl','ncaaf')
                  AND layer IN ('injury','trade','staff')
                  AND source NOT IN ('bluesky','x-search')
                  AND published >= ?
                ORDER BY published DESC LIMIT 40""", (since,)).fetchall()
    except sqlite3.Error:
        return []
    return [dict(r) if isinstance(r, sqlite3.Row) else
            dict(zip(("league", "headline", "url", "source", "published", "layer"), r)) for r in rows]


def load_board_props(con, lg: str, game_id: str, start: dt.datetime) -> list:
    return story_lead.load_pregame_props(con, lg, game_id, start)


def load_provider_health(con, lg: str, now: dt.datetime) -> dict:
    return story_lead.load_provider_health(con, lg, now)


def load_image(con, request: dict, now: dt.datetime) -> dict:
    """The library image for one slot (editorial_images.py). Never generates; a miss queues."""
    import editorial_images
    return editorial_images.resolve(con, request, now=now)


def load_trending(con, day: str) -> list:
    _ensure_opens(con)
    names = ("pl.name", "pl.team", "LEFT JOIN players pl ON pl.id = o.player_id")
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='players'").fetchone():
        names = ("NULL", "NULL", "")
    rows = con.execute(
        f"""SELECT o.league, o.player_id, o.market, o.opens, {names[0]} AS player, {names[1]} AS team
              FROM research_opens o {names[2]}
             WHERE o.day = ? ORDER BY o.opens DESC, o.player_id LIMIT ?""", (day, TRENDING * 3)).fetchall()
    return [dict(r) if isinstance(r, sqlite3.Row) else
            dict(zip(("league", "player_id", "market", "opens", "player", "team"), r)) for r in rows]


LOADERS: Dict[str, Callable] = {
    "games": load_games, "lead": load_lead, "stories": load_stories, "around": load_around,
    "board_props": load_board_props, "provider_health": load_provider_health,
    "trending": load_trending, "image": load_image, "espn_game_id": load_espn_game_id,
    "history": story_lead.load_history,
}


# --------------------------------------------------------------------------- research opens

def _ensure_opens(con) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS research_opens(
        day TEXT NOT NULL, league TEXT NOT NULL, player_id INTEGER NOT NULL, market TEXT NOT NULL,
        opens INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(day, league, player_id, market))""")


_MARKET_RE = re.compile(r"^[a-z0-9_]{1,48}$")


def record_open(con, league: str, player_id: int, market: str, now: dt.datetime) -> bool:
    """Count one opened research chart. Returns False for an input that is not a prop key."""
    lg = (league or "").lower()
    mk = (market or "").split("___")[0].lower()
    if lg not in story_lead.FEATURE_MARKETS and lg not in SLATE_LEAGUES:
        return False
    if not _MARKET_RE.match(mk) or not isinstance(player_id, int) or player_id <= 0:
        return False
    _ensure_opens(con)
    con.execute("""INSERT INTO research_opens(day, league, player_id, market, opens) VALUES (?,?,?,?,1)
                   ON CONFLICT(day, league, player_id, market) DO UPDATE SET opens = opens + 1""",
                (ct_day(now), lg, player_id, mk))
    con.commit()
    return True


# --------------------------------------------------------------------------- pieces

def _team(side: dict) -> dict:
    side = side or {}
    score = side.get("score")
    return {"abbrev": side.get("abbrev"), "name": side.get("name"), "nickname": side.get("nickname"),
            "record": side.get("record"), "score": score if score is not None else None,
            "winner": side.get("winner")}


def scoreboard(games_by_league: Dict[str, list]) -> list:
    rank = {"in": 0, "pre": 1, "post": 2}
    out = []
    for lg, games in games_by_league.items():
        for g in games:
            if not g.get("game_id") or not (g.get("home") or {}).get("abbrev"):
                continue
            state = (g.get("state") or "").lower()
            out.append({
                "league": lg, "game_id": str(g["game_id"]), "state": state,
                "status": g.get("status"), "status_detail": g.get("status_detail"),
                "start_time": g.get("date"), "period": g.get("period"), "clock": g.get("clock"),
                "home": _team(g.get("home")), "away": _team(g.get("away")),
                "link": f"/game/{lg}/{g['game_id']}",
            })
    out.sort(key=lambda r: (rank.get(r["state"], 3), r["start_time"] or "", r["league"], r["game_id"]))
    return out


def _score_of(lead: dict) -> float:
    if isinstance(lead.get("score"), (int, float)):
        return float(lead["score"])
    win = {w["games"]: {"cleared": w["cleared"], "games": w["games"]}
           for w in (lead.get("featured") or {}).get("windows") or []}
    if 5 not in win:
        return 0.0
    return story_lead._legacy_score(win)  # pre-v2 rows without a score


def _opponent(game: dict, team: Optional[str]) -> Optional[str]:
    home, away = (game.get("home") or {}).get("abbrev"), (game.get("away") or {}).get("abbrev")
    return away if team == home else home if team == away else None


def _image(con, L, league: str, player_id, team: Optional[str], opponent: Optional[str], slot: str,
           now: dt.datetime, absent: dict, name: Optional[str] = None, team_name: Optional[str] = None,
           priority: int = 5) -> Optional[dict]:
    """Library first: a usable image for this player, team, opponent and slot, or None (the
    page keeps its team logo). A miss queues the athlete for the background pipeline, with
    the priority of the place on the page; nothing is generated here. The opponent comes from
    the game, never a file."""
    if not (player_id and team and opponent):
        return None
    try:
        out = L["image"](con, {"league": league, "player": str(player_id), "team": team,
                               "opponent": opponent, "slot": slot, "name": name,
                               "team_name": team_name, "priority": priority}, now)
    except Exception as exc:
        # Named in absent so the payload shows why the page fell back to logos, e.g.
        # "image library unavailable: media folder missing at /app/data/editorial-media".
        absent["images"] = f"image library unavailable: {exc or type(exc).__name__}"
        return None
    return out.get("image")


def _research_card(lead: dict, frozen: bool) -> dict:
    f = lead.get("featured") or {}
    return {
        "league": lead.get("league"), "game_id": lead.get("game_id"), "header": lead.get("header"),
        "player_id": f.get("player_id"), "player": f.get("player"), "team": f.get("team"),
        "market": f.get("market"), "market_label": f.get("market_label"), "line": f.get("line"),
        "provider": f.get("provider"), "captured_at": f.get("captured_at"),
        "windows": f.get("windows") or [], "chart": f.get("chart") or [],
        "last_five": f.get("last_five") or [], "history": (lead.get("links") or {}).get("history"),
        "frozen": frozen,
    }


# --------------------------------------------------------------------------- odds and EV

# Sportsbooks price each side. The DFS apps RotoWire relays (PrizePicks, Underdog, Pick6,
# Sleeper, Betr, ...) store fixed nominal prices (PrizePicks -137 both sides), never a price
# someone can bet a single prop at, so they are never odds here.
def is_sportsbook(source: Optional[str]) -> bool:
    s = (source or "").lower()
    return s == "bovada" or (s.startswith("rotowire:") and s.endswith("-sb"))


def decimal_odds(american) -> Optional[float]:
    try:
        o = float(american)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    return 1.0 + (o / 100.0 if o > 0 else 100.0 / -o)


def best_prices(quotes: list, line: float) -> Optional[dict]:
    """The best over and under price on exactly this line across sportsbooks.

    `quotes` are one player's and market's pregame rows. Each book counts only from its LAST
    pregame capture (prop_quotes' rule): a line it moved off earlier was not on offer at the
    cutoff. Returns None when no book prices either side of this line."""
    by_book: Dict[str, list] = {}
    for q in quotes:
        if is_sportsbook(q.get("source")) and decimal_odds(q.get("odds")) is not None:
            by_book.setdefault(q["source"], []).append(q)
    best: Dict[str, dict] = {}
    books = 0
    for source, rows in by_book.items():
        last = max(r["captured"] for r in rows)
        current = [r for r in rows if r["captured"] == last and float(r["line"]) == float(line)]
        if current:
            books += 1
        for r in current:
            side = (r.get("side") or "").lower()
            if side not in ("over", "under"):
                continue
            held = best.get(side)
            if held is None or decimal_odds(r["odds"]) > decimal_odds(held["price"]):
                best[side] = {"price": int(float(r["odds"])), "book": story_lead.provider_label(source).split(" (via ")[0]}
    if not best:
        return None
    return {"over": best.get("over"), "under": best.get("under"), "books": books}


def ev_of(windows: Optional[list], odds: Optional[dict]) -> Optional[dict]:
    """Expected return per $1 at the best price, for the better side.

    The probability is the row's own hit rate against today's line over the last 20 games (the
    last 10 when it has fewer than 20); a push returns the stake. EV = win x (decimal - 1) - loss.
    None without a price or without at least 10 games."""
    if not odds or not windows:
        return None
    w = {x["games"]: x for x in windows}
    n = 20 if 20 in w else 10 if 10 in w else None
    if n is None:
        return None
    over = w[n]["cleared"] / n
    push = (w[n].get("pushes") or 0) / n
    under = max(0.0, 1.0 - over - push)
    best = None
    for side, win, lose in (("over", over, under), ("under", under, over)):
        quote = odds.get(side)
        dec = decimal_odds(quote["price"]) if quote else None
        if dec is None:
            continue
        value = win * (dec - 1.0) - lose
        if best is None or value > best["value"]:
            best = {"side": side, "value": round(value, 4), "pct": round(100 * value, 1), "games": n,
                    "price": quote["price"], "book": quote["book"]}
    return best


def research_rows(con, now: dt.datetime, slate: list, L: Dict[str, Callable],
                  free: Dict[tuple, dict]) -> list:
    """Every pregame main line on today's board for the lead leagues, one per player and
    market, chosen by the audit's rule. Free cards carry their windows; the rest do not."""
    rows = []
    for g in slate:
        if g["league"] not in LEAD_LEAGUES or g["state"] != "pre":
            continue
        start = _parse(g["start_time"])
        if start is None or start <= now:
            continue
        lg = g["league"]
        teams = {g["home"]["abbrev"], g["away"]["abbrev"]} - {None}
        props = L["board_props"](con, lg, g["game_id"], start)
        unusable = story_lead.unusable_providers(L["provider_health"](con, lg, now))
        markets = {}
        for p in props:
            key = (p.get("market") or "").split("___")[0].lower()
            if key:
                markets[key] = ("", "", market_label(key), 0.0)
        matchup = f"{g['away']['abbrev']} at {g['home']['abbrev']}"
        quotes: Dict[tuple, list] = {}
        for p in props:
            if story_lead.provider_family(p.get("source")) in unusable:
                continue
            quotes.setdefault((p["player_id"], (p.get("market") or "").split("___")[0].lower()), []).append(p)
        for line in story_lead._main_lines(props, lg, teams, unusable, markets=markets):
            key = (lg, line["player_id"], line["market"])
            card = free.get(key)
            if card and float(card["line"]) != float(line["line"]):
                card = None  # the line moved since the card was built
            odds = best_prices(quotes.get((line["player_id"], line["market"]), []), float(line["line"]))
            windows = card["windows"] if card else None
            rows.append({
                "league": lg, "game_id": g["game_id"], "matchup": matchup, "start_time": g["start_time"],
                "player_id": line["player_id"], "player": line["player_name"], "team": line["player_team"],
                "market": line["market"], "market_label": market_label(line["market"]),
                "line": float(line["line"]), "provider": story_lead.provider_label(line["source"]),
                "captured_at": story_lead._iso(line["captured"]),
                "free": bool(card), "windows": windows,
                "odds": odds, "ev": ev_of(windows, odds),
                "history": (f"/player/{line['player_id']}?league={lg}&market={line['market']}"
                            f"&line={story_lead._num(float(line['line']))}"),
            })
    featured = story_lead.FEATURE_MARKETS
    rows.sort(key=lambda r: (not r["free"], r["market"] not in featured.get(r["league"], {}),
                             -r["line"] if r["market"] in featured.get(r["league"], {}) else 0,
                             r["player"] or "", r["market"]))
    return rows


def preview_rows(rows: list, n: int = RESEARCH_PREVIEW) -> list:
    """Free rows first, then one locked row per player across leagues, so the table is varied."""
    out = [r for r in rows if r["free"]]
    seen = {r["player_id"] for r in out}
    by_league: Dict[str, list] = {}
    for r in rows:
        if not r["free"] and r["player_id"] not in seen:
            by_league.setdefault(r["league"], []).append(r)
    while len(out) < n and any(by_league.values()):
        for lg in list(by_league):
            queue = by_league[lg]
            while queue and queue[0]["player_id"] in seen:
                queue.pop(0)
            if queue and len(out) < n:
                r = queue.pop(0)
                seen.add(r["player_id"])
                out.append(r)
    return out


SORTS = ("line", "odds", "ev", "l5", "l10", "l20")


def sort_value(row: dict, sort: str) -> Optional[float]:
    """The number a column sorts by; None is a blank, which always sorts last."""
    if sort == "line":
        return float(row["line"])
    if sort == "odds":
        over = (row.get("odds") or {}).get("over")
        return decimal_odds(over["price"]) if over else None  # longest over payout first
    if sort == "ev":
        return (row.get("ev") or {}).get("value")
    if sort in ("l5", "l10", "l20"):
        n = int(sort[1:])
        w = next((x for x in row.get("windows") or [] if x["games"] == n), None)
        return float(w["pct"]) if w else None
    return None


def sort_rows(rows: list, sort: str = "", direction: str = "desc") -> list:
    """Rows ordered by one column, high to low (desc) or low to high (asc). Blanks last in both
    directions; ties by player, then market. An unknown or empty sort keeps the board order."""
    if sort not in SORTS:
        return rows
    sign = 1.0 if direction == "asc" else -1.0

    def key(r):
        v = sort_value(r, sort)
        return (v is None, sign * v if v is not None else 0.0, r.get("player") or "", r.get("market") or "")
    return sorted(rows, key=key)


def filter_rows(rows: list, q: str = "", league: str = "") -> list:
    words = [w for w in re.split(r"\s+", (q or "").lower().strip()) if w]
    lg = (league or "").lower()
    hits = []
    for r in rows:
        if lg and lg != "all" and r["league"] != lg:
            continue
        hay = " ".join(str(x or "") for x in (r["player"], r["team"], r["matchup"], r["market_label"],
                                             LEAGUE_LABELS.get(r["league"], r["league"]))).lower()
        if all(w in hay for w in words):
            hits.append(r)
    return hits


def search_rows(rows: list, q: str = "", league: str = "", offset: int = 0, limit: int = 25,
                sort: str = "", direction: str = "desc") -> dict:
    hits = sort_rows(filter_rows(rows, q, league), sort, direction)
    return {"total": len(hits), "offset": offset, "rows": hits[offset:offset + limit]}


def trending(raw: list, rows: list, free: Dict[tuple, dict]) -> list:
    lines = {(r["league"], r["player_id"], r["market"]): r for r in rows}
    out, players = [], set()
    for t in raw:
        if t.get("player_id") in players:
            continue
        players.add(t.get("player_id"))
        key = (t["league"], t["player_id"], t["market"])
        on_board = lines.get(key)
        out.append({"league": t["league"], "player_id": t["player_id"],
                    "player": t.get("player") or (on_board or {}).get("player"),
                    "team": t.get("team") or (on_board or {}).get("team"), "market": t["market"], "market_label": market_label(t["market"]),
                    "line": on_board["line"] if on_board else None, "opens": t["opens"],
                    "free": key in free,
                    "history": on_board["history"] if on_board else
                    f"/player/{t['player_id']}?league={t['league']}&market={t['market']}"})
        if len(out) >= TRENDING:
            break
    return out


# --------------------------------------------------------------------------- the edition

def build(con, now: Optional[dt.datetime] = None, loaders: Optional[Dict[str, Callable]] = None) -> dict:
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    day = ct_day(now)
    absent: Dict[str, str] = {}

    games_by_league = {}
    for lg in SLATE_LEAGUES:
        try:
            games_by_league[lg] = L["games"](lg, day) or []
            for g in games_by_league[lg]:
                espn_id = g.get("detail_game_id") or L["espn_game_id"](con, lg, str(g.get("game_id")))
                if espn_id:
                    g["game_id"] = espn_id
        except Exception as exc:  # one league's outage never blanks the page
            games_by_league[lg] = []
            absent[f"scoreboard_{lg}"] = f"scoreboard read failed: {type(exc).__name__}"
    slate = scoreboard(games_by_league)

    leads = []
    for g in slate:
        if g["league"] not in LEAD_LEAGUES or g["state"] not in ("pre", "in", "post"):
            continue
        try:
            out = L["lead"](con, g["league"], g["game_id"], now)
        except Exception as exc:
            absent[f"lead_{g['league']}_{g['game_id']}"] = f"lead failed: {type(exc).__name__}"
            continue
        lead = out.get("lead")
        if not lead:
            continue
        frozen = bool(out.get("frozen"))
        current = out.get("current")
        if current and frozen:
            # Never overwrite the saved pregame version or imply its player drove the result.
            lead = {**lead, "headline": current["headline"], "current": current,
                    "body": (current.get("resolution") or {}).get("text") or "Pregame research · " + lead["headline"],
                    "links": {**lead["links"], "share": g["link"]}}
        leads.append({**lead, "frozen": frozen, "state": g["state"],
                      "rank_score": current["rank"] if current else _score_of(lead)})
    leads.sort(key=lambda l: (l["frozen"], -l["rank_score"], l.get("start_time") or ""))
    games = {(g["league"], g["game_id"]): g for g in slate}
    for i, l in enumerate(leads[:1 + DISCOVERIES]):
        if l.get("current"):
            continue  # a recap may feature a different player than the pregame chart
        f = l.get("featured") or {}
        opp = _opponent(games.get((l["league"], str(l["game_id"]))) or {}, f.get("team"))
        slots = ("hero", "mobile") if i == 0 else ("story",)
        game = games.get((l["league"], str(l["game_id"]))) or {}
        team_name = next(((game.get(side) or {}).get("name") for side in ("home", "away")
                          if (game.get(side) or {}).get("abbrev") == f.get("team")), None)
        # Queue order for the pipeline: today's lead, then discoveries, then the free cards.
        priority = 1 if i == 0 else 2 if i <= DISCOVERIES else 3
        l["images"] = {slot: _image(con, L, l["league"], f.get("player_id"), f.get("team"), opp, slot, now, absent,
                                    name=f.get("player"), team_name=team_name, priority=priority)
                       for slot in slots}
    lead = leads[0] if leads else None
    if lead is None:
        absent["lead"] = ("no game today has a verified featured prop" if slate
                          else "no games on today’s slate")
    discoveries = leads[1:1 + DISCOVERIES]

    free_cards = [_research_card(l, l["frozen"]) for l in leads[:FREE_CARDS]]
    free = {(c["league"], c["player_id"], c["market"]): c for c in free_cards}
    try:
        # The history API serves these cards to guests when the Pro gate is on (entitlements.py).
        import entitlements
        entitlements.record_free_cards(con, free_cards, now)
    except Exception as exc:
        absent["free_cards_record"] = f"free cards not recorded: {type(exc).__name__}"

    try:
        stories = (L["stories"](con, now) or [])[:STORIES]
    except Exception as exc:
        stories = []
        absent["stories"] = f"game stories unavailable: {type(exc).__name__}"
    for st in stories:
        f = ((st.get("lead") or {}).get("featured") or {})
        game = games.get((st.get("league"), str(st.get("game_id"))))
        if game and f.get("player_id"):
            st["image"] = _image(con, L, st["league"], f["player_id"], f.get("team"),
                                 _opponent(game, f.get("team")), "story", now, absent,
                                 name=f.get("player"), priority=4)

    try:
        around = (L["around"](con, now) or [])[:AROUND]
    except Exception as exc:
        around = []
        absent["around"] = f"news unavailable: {type(exc).__name__}"
    if not around and "around" not in absent:
        absent["around"] = "no injury, trade or staff news in the last 48 hours"

    rows = research_rows(con, now, slate, L, free)
    if not rows:
        absent["research"] = "no pregame lines on today's board"
    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["league"]] = counts.get(r["league"], 0) + 1

    try:
        trend = trending(L["trending"](con, day) or [], rows, free)
    except Exception as exc:
        trend = []
        absent["trending"] = f"research opens unavailable: {type(exc).__name__}"
    if not trend and "trending" not in absent:
        absent["trending"] = "no research opened yet today"

    def strip(l):
        return {k: v for k, v in l.items() if k not in ("rank_score",)}

    return {
        "contract": "home-edition-v1", "generated_at": story_lead._iso(now), "day": day,
        "scoreboard": slate,
        "lead": strip(lead) if lead else None,
        "discoveries": [strip(d) for d in discoveries],
        "free_research": free_cards,
        "stories": stories,
        "around": around,
        "research": {"leagues": [{"league": lg, "label": LEAGUE_LABELS.get(lg, lg.upper()), "count": n}
                                 for lg, n in sorted(counts.items())],
                     "total": len(rows), "free": len(free_cards), "rows": preview_rows(rows)},
        "trending": trend,
        "absent": absent,
    }


def research(con, q: str = "", league: str = "", offset: int = 0, limit: int = 25,
             now: Optional[dt.datetime] = None, loaders: Optional[Dict[str, Callable]] = None,
             edition: Optional[dict] = None, pro: bool = False, sort: str = "",
             direction: str = "desc") -> dict:
    """Search and sort today's board. The free cards come from the edition, so a search never
    unlocks a row the homepage keeps locked. A Pro reader sorting by EV or a window sorts every
    matching row, so each gets its windows first (cached for the day)."""
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    edition = edition or build(con, now=now, loaders=L)
    free = {(c["league"], c["player_id"], c["market"]): c for c in edition.get("free_research") or []}
    rows = research_rows(con, now, edition.get("scoreboard") or [], L, free)
    sort = sort if sort in SORTS else ""
    direction = "asc" if direction == "asc" else "desc"
    hits = filter_rows(rows, q=q, league=league)
    if pro and sort in ("l5", "l10", "l20"):
        hits = [with_windows(r, L) for r in hits]
    elif pro and sort == "ev":
        # a row without a price has no EV whatever its windows say, so only priced rows need them
        hits = [with_windows(r, L) if r.get("odds") else r for r in hits]
    hits = sort_rows(hits, sort, direction)
    page = hits[offset:offset + limit]
    if pro:
        page = [with_windows(r, L) for r in page]
    return {"total": len(hits), "offset": offset, "rows": page, "q": q, "league": league or "all",
            "sort": sort, "dir": direction}


# The windows of a row depend only on its player, market, line and game day, and the history
# behind them changes once a day, so a Pro sort over the whole board computes each once.
_windows_cache: Dict[tuple, list] = {}
_windows_day: Dict[str, str] = {"day": ""}


def with_windows(row: dict, L: Dict[str, Callable]) -> dict:
    """A Legendary Pro reader's row: the same last 5, 10 and 20 windows a free card carries,
    computed the way story_lead computes them (each past result against today's threshold, only
    games before this one), and the EV they give at the row's best price. A row without enough
    games keeps whichever windows it has."""
    if row.get("windows"):
        return row if row.get("ev") is not None or not row.get("odds") else {**row, "ev": ev_of(row["windows"], row.get("odds"))}
    start = _parse(row.get("start_time"))
    day = story_lead._game_day(start) if start else ""
    if _windows_day["day"] != ct_day(dt.datetime.now(dt.timezone.utc)):
        _windows_cache.clear()
        _windows_day["day"] = ct_day(dt.datetime.now(dt.timezone.utc))
    key = (row["league"], row["player_id"], row["market"], float(row["line"]), day)
    windows = _windows_cache.get(key)
    if windows is None:
        try:
            history = L["history"](row["league"], row["player_id"], row["market"], float(row["line"]))
        except Exception:
            return {**row, "windows": [], "ev": None}
        games = story_lead._history_games(history or {}, day) if start else []
        values = [float(g["value"]) for g in games]
        win = story_lead._windows(values, float(row["line"]))
        windows = [{"games": n, "cleared": win[n]["cleared"], "pushes": win[n]["pushes"],
                    "pct": round(100 * win[n]["cleared"] / n)} for n in sorted(win)]
        _windows_cache[key] = windows
    return {**row, "windows": windows, "ev": ev_of(windows, row.get("odds"))}
