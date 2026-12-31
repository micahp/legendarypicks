"""The homepage edition: pregame stories and prop research on one page.

Spec: Micah's homepage direction of 2026-12-25 (docs/specifications/HOME-EDITION.md). The
homepage is where the two pilot priorities meet: pregame storytelling for acquisition
(docs/STRATEGY-pregame-stories.md) and historical prop research for the Pro pilot
(docs/STRATEGY-monetization.md).

GET /api/home/edition returns every piece the page draws. Nothing here writes a sentence or
computes a comparison of its own:

  scoreboard     today's games for leagues with chartable prop histories, as
                 /api/{league}/games serves them, plus yesterday's games that have not
                 ended (`carried`). Each row names an explicit schedule exception in `flag`;
  recent_finals  yesterday's finals that a recap story on the page still names;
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
                 the free cards. Search runs through /api/home/research;
  trending       players and markets whose research was opened most today, from
                 research_opens (POST /api/home/research-open). Empty until people open it.

A piece that cannot be computed is empty and `absent` names it with a reason.
"""
from __future__ import annotations

import card_image_capture as audit
import datetime as dt
import json
from contextlib import closing
import logging
import re
import sqlite3
from typing import Any, Callable, Dict, List, Optional

import story_lead
from prop_provider_health import ProviderHealthUnavailable

LOG = logging.getLogger(__name__)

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
    """The library's real photo for this slot. The edition publisher records misses."""
    import editorial_images
    result = editorial_images.lookup(con, request, now=now, kinds=editorial_images.REAL_PHOTOS)
    return {"image": editorial_images.image_for(result, request["slot"])}


def load_team_image(con, league: str, teams: list, slot: str, now: dt.datetime) -> Optional[dict]:
    """The photo for a story about a game rather than one player (editorial_images.team_photo)."""
    import editorial_images
    return editorial_images.team_photo(con, league, teams, slot, now=now)


def load_trending(con, day: str) -> list:
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='research_opens'").fetchone():
        return []
    names = ("pl.name", "pl.team", "LEFT JOIN players pl ON pl.id = o.player_id")
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='players'").fetchone():
        names = ("NULL", "NULL", "")
    rows = con.execute(
        f"""SELECT o.league, o.player_id, o.market, o.opens, {names[0]} AS player, {names[1]} AS team
              FROM research_opens o {names[2]}
             WHERE o.day = ? ORDER BY o.opens DESC, o.player_id LIMIT ?""", (day, TRENDING * 3)).fetchall()
    return [dict(r) if isinstance(r, sqlite3.Row) else
            dict(zip(("league", "player_id", "market", "opens", "player", "team"), r)) for r in rows]


def load_summary(con, lg: str, event_id: str) -> Optional[dict]:
    from settlement import stored_summary
    return stored_summary.load(con, lg, event_id)


def summary_meta(summary: Optional[dict]) -> Optional[dict]:
    """Team names and the exact start from a stored ESPN summary header, or None."""
    try:
        comp = ((summary or {}).get("header") or {}).get("competitions")[0]
    except (TypeError, IndexError, AttributeError):
        return None
    sides = {}
    for c in comp.get("competitors") or []:
        team = c.get("team") or {}
        if c.get("homeAway") in ("home", "away") and team.get("abbreviation"):
            sides[c["homeAway"]] = {"abbrev": team["abbreviation"], "name": team.get("displayName"),
                                    "nickname": team.get("name") or team.get("shortDisplayName")}
    date = comp.get("date")
    if len(sides) != 2 or not (isinstance(date, str) and "T" in date):
        return None
    return {"date": date, **sides}


LOADERS: Dict[str, Callable] = {
    "summary": load_summary,
    "games": load_games, "lead": load_lead, "stories": load_stories, "around": load_around,
    "board_props": load_board_props, "provider_health": load_provider_health,
    "trending": load_trending, "image": load_image, "team_image": load_team_image,
    "game": story_lead.load_game, "espn_game_id": load_espn_game_id,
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


# Explicit schedule exceptions, checked before the normal state (HOMEPAGE-LIVE-UPCOMING-PAST.md,
# Ordering and state 2). A canceled game is never Final and a postponed one is never live.
STATUS_FLAGS = (("canceled", re.compile(r"cancel|abandon|forfeit|no contest", re.I)),
                ("postponed", re.compile(r"postpon", re.I)),
                ("suspended", re.compile(r"suspend", re.I)),
                ("delayed", re.compile(r"delay", re.I)))


def status_flag(g: dict) -> Optional[str]:
    text = " ".join(str(g.get(k) or "") for k in ("status", "status_detail"))
    return next((flag for flag, pattern in STATUS_FLAGS if pattern.search(text)), None)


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
                "flag": status_flag(g), "carried": bool(g.get("_carried")),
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
        audit.note(league=league, player=player_id, team=team, slot=slot, error=str(exc) or type(exc).__name__)
        # Named in absent so the payload shows why the page fell back to logos, e.g.
        # "image library unavailable: media folder missing at /app/data/editorial-media".
        absent["images"] = f"image library unavailable: {exc or type(exc).__name__}"
        return None
    return out.get("image")


def _team_image(con, L, league: str, game: Optional[dict], first: Optional[str], slot: str,
                now: dt.datetime, absent: dict) -> Optional[dict]:
    """A captioned photo of a player on one of the two teams, the story's own team first."""
    teams = [((game or {}).get(side) or {}).get("abbrev") for side in ("home", "away")]
    teams.sort(key=lambda t: t != first)
    try:
        return L["team_image"](con, league, teams, slot, now)
    except Exception as exc:
        absent["images"] = f"image library unavailable: {exc or type(exc).__name__}"
        return None


def _research_card(lead: dict, frozen: bool) -> dict:
    f = lead.get("featured") or {}
    return {
        "league": lead.get("league"), "game_id": lead.get("game_id"), "header": lead.get("header"),
        "player_id": f.get("player_id"), "player": f.get("player"), "team": f.get("team"),
        "market": f.get("market"), "market_label": f.get("market_label"), "line": f.get("line"),
        "provider": f.get("provider"), "provider_source": f.get("provider_source"),
        "captured_at": f.get("captured_at"),
        "windows": f.get("windows") or [], "chart": f.get("chart") or [],
        "last_five": f.get("last_five") or [], "history": (lead.get("links") or {}).get("history"),
        "frozen": frozen,
    }


def research_rows(con, now: dt.datetime, slate: list, L: Dict[str, Callable],
                  free: Dict[tuple, dict], absent: Dict[str, str]) -> list:
    """Every pregame main line on today's board for the lead leagues, one per player and
    market, chosen by the audit's rule. Free cards carry their windows; the rest do not."""
    rows = []
    exclusions: dict[str, set[str] | None] = {}
    for g in slate:
        if g["league"] not in LEAD_LEAGUES or g["state"] != "pre":
            continue
        start = _parse(g["start_time"])
        if start is None or start <= now:
            continue
        lg = g["league"]
        if lg not in exclusions:
            try:
                exclusions[lg] = story_lead.unusable_providers(L["provider_health"](con, lg, now))
            except ProviderHealthUnavailable as exc:
                LOG.warning("Withholding pregame research: %s", exc)
                absent[f"research_{lg}"] = str(exc)
                exclusions[lg] = None
        unusable = exclusions[lg]
        if unusable is None:
            continue
        teams = {g["home"]["abbrev"], g["away"]["abbrev"]} - {None}
        props = L["board_props"](con, lg, g["game_id"], start)
        markets = {}
        for p in props:
            key = (p.get("market") or "").split("___")[0].lower()
            if key:
                markets[key] = ("", "", market_label(key), 0.0)
        matchup = f"{g['away']['abbrev']} at {g['home']['abbrev']}"
        for line in story_lead._main_lines(props, lg, teams, unusable, markets=markets):
            key = (lg, line["player_id"], line["market"])
            card = free.get(key)
            if card and float(card["line"]) != float(line["line"]):
                card = None  # the line moved since the card was built
            rows.append({
                "league": lg, "game_id": g["game_id"], "matchup": matchup, "start_time": g["start_time"],
                "player_id": line["player_id"], "player": line["player_name"], "team": line["player_team"],
                "market": line["market"], "market_label": market_label(line["market"]),
                "line": float(line["line"]), "provider": story_lead.provider_label(line["source"]),
                "provider_source": line["source"],
                "captured_at": story_lead._iso(line["captured"]),
                "free": bool(card), "windows": card["windows"] if card else None,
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


def search_rows(rows: list, q: str = "", league: str = "", offset: int = 0, limit: int = 25) -> dict:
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
                    "game_id": on_board["game_id"] if on_board else None,
                    "line": on_board["line"] if on_board else None, "opens": t["opens"],
                    "free": key in free,
                    "history": on_board["history"] if on_board else
                    f"/player/{t['player_id']}?league={t['league']}&market={t['market']}"})
        if len(out) >= TRENDING:
            break
    return out


# --------------------------------------------------------------------------- the slate

def _detail_ids(con, L, lg: str, games: list) -> list:
    for g in games:
        espn_id = g.get("detail_game_id") or L["espn_game_id"](con, lg, str(g.get("game_id")))
        if espn_id:
            g["game_id"] = espn_id
        _fill_teams(con, L, lg, g)
    return games


# The same club under ESPN's and the league's abbreviations.
_ALIASES = {"TBL": "TB", "NJD": "NJ", "SJS": "SJ", "LAK": "LA", "UTA": "UTAH", "WAS": "WSH", "NO": "NO", "GSW": "GS", "NYK": "NY", "SAS": "SA", "PHO": "PHX"}
_code = lambda abbrev: _ALIASES.get(str(abbrev or "").upper(), str(abbrev or "").upper())


def _fill_teams(con, L, lg: str, g: dict) -> None:
    """A finished game read back from storage can carry only abbreviations and a calendar day
    (the NHL source does). Fill the missing team names and exact start from the stored ESPN
    summary of the same event, only where the abbreviations agree; never overwrite a value."""
    home, away = g.get("home") or {}, g.get("away") or {}
    date = g.get("date")
    if home.get("name") and away.get("name") and isinstance(date, str) and "T" in date:
        return
    try:
        meta = summary_meta(L["summary"](con, lg, str(g.get("game_id"))))
    except Exception:
        return
    if not meta or _code(meta["home"]["abbrev"]) != _code(home.get("abbrev")) or _code(meta["away"]["abbrev"]) != _code(away.get("abbrev")):
        return
    for side, row in (("home", home), ("away", away)):
        for key in ("name", "nickname"):
            if not row.get(key) and meta[side].get(key):
                row[key] = meta[side][key]
        g[side] = row
    if not (isinstance(date, str) and "T" in date):
        g["date"] = meta["date"]


def load_slate(con, now: dt.datetime, L: Dict[str, Callable], absent: dict) -> tuple:
    """Today's scoreboard, plus yesterday's games that are not resolved yet.

    A game that started before Central midnight stays on the page until it ends
    (HOMEPAGE-LIVE-UPCOMING-PAST.md, Ordering and state 2): yesterday's games still in
    progress, delayed or suspended join today's slate marked `carried`. Yesterday's finals
    come back separately so the edition can keep the ones a recap story still names."""
    day = ct_day(now)
    yesterday = (now.astimezone(_CT).date() - dt.timedelta(days=1)).isoformat()
    games_by_league: Dict[str, list] = {}
    earlier: Dict[str, list] = {}
    for lg in SLATE_LEAGUES:
        try:
            games_by_league[lg] = _detail_ids(con, L, lg, list(L["games"](lg, day) or []))
        except Exception as exc:  # one league's outage never blanks the page
            games_by_league[lg] = []
            absent[f"scoreboard_{lg}"] = f"scoreboard read failed: {type(exc).__name__}"
            continue
        try:
            prev = _detail_ids(con, L, lg, list(L["games"](lg, yesterday) or []))
        except Exception as exc:
            absent[f"scoreboard_{lg}_yesterday"] = f"scoreboard read failed: {type(exc).__name__}"
            prev = []
        today = {str(g.get("game_id")) for g in games_by_league[lg]}
        for g in prev:
            if str(g.get("game_id")) in today:
                continue
            state = (g.get("state") or "").lower()
            if state == "in" or (state == "pre" and status_flag(g) in ("delayed", "suspended")):
                games_by_league[lg].append({**g, "_carried": True})
            elif state == "post":
                earlier.setdefault(lg, []).append(g)
    return scoreboard(games_by_league), scoreboard(earlier)


# --------------------------------------------------------------------------- the edition

@audit.capture("home")
def build(con, now: Optional[dt.datetime] = None, loaders: Optional[Dict[str, Callable]] = None,
          research_board: Optional[list] = None) -> dict:
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    day = ct_day(now)
    absent: Dict[str, str] = {}

    slate, earlier = load_slate(con, now, L, absent)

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
            if out.get("status") == "provider_health_unavailable":
                absent[f"lead_{g['league']}"] = "provider health unavailable"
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
        f = l.get("featured") or {}
        if l.get("current"):
            # The result's own subject, never the pregame player: his prop did not drive the result.
            who = l["current"].get("subject") or {}
            f = {"player_id": who.get("lp_id"), "player": who.get("name"),
                 "team": who.get("team") or l["current"].get("team")}
        opp = _opponent(games.get((l["league"], str(l["game_id"]))) or {}, f.get("team"))
        slots = ("hero", "mobile") if i == 0 else ("story", "hero", "mobile")
        game = games.get((l["league"], str(l["game_id"]))) or {}
        team_name = next(((game.get(side) or {}).get("name") for side in ("home", "away")
                          if (game.get(side) or {}).get("abbrev") == f.get("team")), None)
        # Queue order for the pipeline: today's lead, then discoveries, then the free cards.
        priority = 1 if i == 0 else 2 if i <= DISCOVERIES else 3
        l["images"] = {slot: _image(con, L, l["league"], f.get("player_id"), f.get("team"), opp, slot, now, absent,
                                    name=f.get("player"), team_name=team_name, priority=priority)
                       for slot in slots}
        if l.get("current") and not f["player_id"]:
            l["images"] = {slot: _team_image(con, L, l["league"], game, f["team"], slot, now, absent) for slot in slots}
    lead = leads[0] if leads else None
    if lead is None:
        absent["lead"] = (
            "provider health unavailable" if "provider health unavailable" in absent.values()
            else "no game today has a verified featured prop" if slate else "no games on today’s slate"
        )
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
        if st.get("kind") == "recap":
            continue  # a recap carries its own photo or score graphic, chosen for its headline (game_story_feed.enrich)
        f = ((st.get("lead") or {}).get("featured") or {})
        game = games.get((st.get("league"), str(st.get("game_id"))))
        if not game:  # a preview can be for tomorrow, off today's slate
            try:
                game = L["game"](con, st.get("league"), str(st.get("game_id")))
            except Exception as exc:
                absent[f"game_{st.get('league')}_{st.get('game_id')}"] = f"game read failed: {type(exc).__name__}"
        if game and not f.get("player_id"):
            st["image"] = _team_image(con, L, st["league"], game, None, "story", now, absent)
        elif game:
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

    rows = research_rows(con, now, slate, L, free, absent)
    if research_board is not None:
        research_board.extend(rows)
    if not rows and not any(key.startswith("research_") for key in absent):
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

    # Yesterday's finals that a recap story on the page still names, so Past keeps them.
    recapped = {(st.get("league"), str(st.get("game_id"))) for st in stories if st.get("kind") == "recap"}
    recent_finals = [g for g in earlier if (g["league"], g["game_id"]) in recapped]

    def strip(l):
        return {k: v for k, v in l.items() if k not in ("rank_score", "alternatives")}

    return {
        "contract": "home-edition-v1", "generated_at": story_lead._iso(now), "day": day,
        "scoreboard": slate,
        "recent_finals": recent_finals,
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
             edition: Optional[dict] = None, pro: bool = False, published_rows: Optional[list] = None) -> dict:
    """Search today's board. The free cards come from the edition, so a search never unlocks
    a row the homepage keeps locked."""
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    edition = edition or build(con, now=now, loaders=L)
    free = {(c["league"], c["player_id"], c["market"]): c for c in edition.get("free_research") or []}
    absent: Dict[str, str] = {}
    if published_rows is None:
        rows = research_rows(con, now, edition.get("scoreboard") or [], L, free, absent)
    else:
        rows = [row for row in published_rows if (start := _parse(row.get("start_time"))) and start > now]
        absent = {key: reason for key, reason in edition.get("absent", {}).items() if key.startswith("research_")}
    out = search_rows(rows, q=q, league=league, offset=offset, limit=limit)
    if pro:
        out["rows"] = [with_windows(r, L) for r in out["rows"]]
    if absent:
        out["absent"] = absent
    return {**out, "q": q, "league": league or "all"}


def with_windows(row: dict, L: Dict[str, Callable]) -> dict:
    """A Legendary Pro reader's row: the same last 5, 10 and 20 windows a free card carries,
    computed the way story_lead computes them (each past result against today's threshold, only
    games before this one). A row without enough games keeps whichever windows it has."""
    if row.get("windows"):
        return row
    start = _parse(row.get("start_time"))
    try:
        history = L["history"](row["league"], row["player_id"], row["market"], float(row["line"]))
    except Exception:
        return {**row, "windows": []}
    games = story_lead._history_games(history or {}, story_lead._game_day(start)) if start else []
    values = [float(g["value"]) for g in games]
    win = story_lead._windows(values, float(row["line"]))
    return {**row, "windows": story_lead.display_windows(win, row["league"])}
