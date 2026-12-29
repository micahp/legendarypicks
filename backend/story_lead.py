"""The pregame story lead: one verified comparison beside one featured prop.

Spec: docs/STRATEGY-pregame-stories.md (the Corum example) and the roadmap item "Give the
pregame summary a lead". The existing game story is a single model-written paragraph; a
reader had to spot the interesting number, find the player and rebuild the comparison.
This module builds that comparison deterministically, from our own rows only:

  * the featured line is a prop captured BEFORE the game's start (the prop history audit's
    rule: a line seen after the start is not a pregame line), for a player on one of the two
    teams, from one named provider, at its newest pregame capture;
  * every past result is compared with that SAME threshold, in nested windows (last 5, 10
    and 20 eligible games), so a story can say how far back you look matters;
  * a team whose box scores for its latest final have not landed yet gets no featured
    player: the history would be missing that game, and a claim built on it is withheld;
  * each material claim carries its source and observation time;
  * the lead is stored. Its built_at moves only when the evidence changes, and once the
    game starts the last pregame version is what is served, so a shared link still shows
    the evidence that was sent.

No model is called. Nothing here makes a network request: the scoreboard, props, logs and
standings are read from the database (standings through the same cached prior the game
page already uses).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import sqlite3
from typing import Any, Callable

from prop_provider_health import (
    ProviderHealthUnavailable, load_provider_health, provider_family, unusable_providers,
)

try:  # Python 3.9+
    from zoneinfo import ZoneInfo
    _CT = ZoneInfo("America/Chicago")
except Exception:  # pragma: no cover - zoneinfo is in the runtime
    _CT = dt.timezone(dt.timedelta(hours=-6))

RECHECK_SECONDS = int(os.environ.get("LP_STORY_LEAD_RECHECK_SECONDS", "900"))
LOG = logging.getLogger(__name__)
WINDOWS = (5, 10, 20)
MIN_GAMES = 10

# Markets a casual reader recognises, with how a sentence says them and the smallest line
# that is a real featured number (a backup quarterback's 0.5 rushing yards is not a story).
#   key: (verb phrase, unit in the headline, label on the chart, minimum line)
FEATURE_MARKETS: dict[str, dict[str, tuple[str, str, str, float]]] = {
    "nfl": {
        "rushing_yards": ("ran for", "yards", "Rushing yards", 20.5),
        "receiving_yards": ("had", "receiving yards", "Receiving yards", 20.5),
        "passing_yards": ("threw for", "yards", "Passing yards", 150.5),
        "receptions": ("caught", "passes", "Receptions", 2.5),
    },
    "nba": {
        "points": ("scored", "points", "Points", 9.5),
        "rebounds": ("grabbed", "rebounds", "Rebounds", 4.5),
        "assists": ("handed out", "assists", "Assists", 3.5),
        "threes": ("made", "threes", "Threes made", 1.5),
    },
    "nhl": {
        "shots_on_goal": ("put", "shots on goal", "Shots on goal", 1.5),
        "shots": ("put", "shots on goal", "Shots on goal", 1.5),
        "points": ("had", "points", "Points", 0.5),
    },
}

# Extend only to chartable markets. Missing lines or log coverage still abstain.
FEATURE_MARKETS["ncaaf"] = dict(FEATURE_MARKETS["nfl"])
FEATURE_MARKETS["mlb"] = {
    "strikeouts": ("recorded", "strikeouts", "Strikeouts", 2.5),
    "hits": ("had", "hits", "Hits", 0.5),
    "total_bases": ("recorded", "total bases", "Total bases", 1.5),
}
for _league in ("wc", "mls", "ligamx", "lcup"):
    FEATURE_MARKETS[_league] = {
        "shots": ("took", "shots", "Shots", 1.5),
        "shots_on_target": ("recorded", "shots on target", "Shots on target", 0.5),
        "goals": ("scored", "goals", "Goals", 0.5),
    }

# One provider per lead, chosen in this order when several quoted the market. RotoWire
# relays a sportsbook's quote; the book is named after the colon.
PROVIDER_ORDER = ("prizepicks", "underdog", "bovada", "draftkings", "fanduel")


_NAMES = {"prizepicks": "PrizePicks", "underdog": "Underdog", "bovada": "Bovada",
          "draftkings": "DraftKings", "fanduel": "FanDuel", "rotowire": "RotoWire",
          "hardrock": "Hard Rock", "betmgm": "BetMGM", "caesars": "Caesars", "espnbet": "ESPN BET",
          "betrivers": "BetRivers", "fanatics": "Fanatics", "sleeper": "Sleeper"}


def _name(part: str) -> str:
    key = part.lower().replace("-sb", "").replace("_", "").replace("-", "")
    return _NAMES.get(key, part.replace("-sb", "").replace("-", " ").title())


def provider_label(source: str | None) -> str:
    s = (source or "").strip()
    if not s:
        return "Unknown provider"
    if ":" in s:
        relay, book = s.split(":", 1)
        return f"{_name(book)} (via {_name(relay)})"
    return _name(s)


def _provider_rank(source: str | None) -> tuple[int, str]:
    s = (source or "").lower()
    base = s.split(":", 1)[-1] if ":" in s else s
    for i, name in enumerate(PROVIDER_ORDER):
        if base.startswith(name) or s.startswith(name):
            return (i, s)
    return (len(PROVIDER_ORDER), s)


def _parse(value) -> dt.datetime | None:
    if not value:
        return None
    try:
        t = dt.datetime.fromisoformat(str(value).strip().replace(" ", "T").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _iso(t: dt.datetime | None) -> str | None:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}".rstrip("0").rstrip(".")


def _signed(v: float) -> str:
    return ("+" if v > 0 else "−" if v < 0 else "±") + _num(abs(v))


WORDS = {5: "five", 10: "ten", 20: "20"}


# --------------------------------------------------------------------------- data access
# Each loader is a plain function so tests (and the proof harness) can substitute the
# source without touching the selection and writing rules.

def load_game(con, lg: str, game_id: str) -> dict | None:
    """The newest captured scoreboard row for the game, as the board serves it."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                       "AND name='scoreboard_snapshots'").fetchone():
        return None
    row = con.execute("SELECT state, start_time, payload, fetched_at FROM scoreboard_snapshots "
                      "WHERE league=? AND game_id=? ORDER BY fetched_at DESC LIMIT 1",
                      (lg, str(game_id))).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else dict(row["payload"])
    except (TypeError, ValueError):
        return None
    payload["state"] = row["state"] or payload.get("state")
    payload["start_time"] = row["start_time"] or payload.get("date")
    payload["fetched_at"] = row["fetched_at"]
    return payload


def load_pregame_props(con, lg: str, game_id: str, start: dt.datetime) -> list[dict]:
    """Every prop row for this game captured before its start, with provider and capture time."""
    has_odds = "odds" in {r[1] for r in con.execute("PRAGMA table_info(props)")}
    rows = con.execute(
        f"""SELECT p.player_id, pl.name AS player_name, pl.team AS player_team, p.market,
                  p.line, p.side, p.source, p.captured_at, {'p.odds' if has_odds else 'NULL'} AS odds
             FROM props p
             JOIN prop_games pg ON pg.id = p.game_id
             JOIN players pl ON pl.id = p.player_id
            WHERE pg.espn_event_id = ? AND LOWER(COALESCE(pg.league, ?)) = ?""",
        (str(game_id), lg, lg)).fetchall()
    out = []
    for r in rows:
        captured = _parse(r["captured_at"])
        if captured is None or captured >= start:
            continue  # the audit's rule: only lines last seen before game start count
        out.append({**dict(r), "captured": captured})
    return out


def load_history(lg: str, player_id: int, market: str, line: float) -> dict:
    """The same per-game history the prop chart reads (routers.props.prop_history)."""
    from routers.props import prop_history
    return prop_history(player_id=player_id, market=market, line=line, side="over",
                        league=lg, season=None, without=None, with_=None)


def load_team_logs_through(con, lg: str, team: str) -> str | None:
    """The newest game date any player on the team has a stored box-score row for."""
    try:
        row = con.execute("SELECT MAX(game_date) FROM player_game_logs_all "
                          "WHERE league=? AND team=?", (lg, team)).fetchone()
    except sqlite3.OperationalError:
        row = con.execute("SELECT MAX(game_date) FROM player_game_logs "
                          "WHERE league=? AND team=?", (lg, team)).fetchone()
    return row[0] if row and row[0] else None


def load_last_final(con, lg: str, team: str, before: dt.datetime) -> str | None:
    """The date (ET, as the board buckets it) of the team's latest final before this game."""
    rows = con.execute(
        "SELECT game_date, start_time, payload FROM scoreboard_snapshots "
        "WHERE league=? AND state='post' AND start_time < ? ORDER BY start_time DESC LIMIT 400",
        (lg, _iso(before))).fetchall()
    for r in rows:
        try:
            p = json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
        except (TypeError, ValueError):
            continue
        teams = {((p.get("home") or {}).get("abbrev")), ((p.get("away") or {}).get("abbrev"))}
        if team in teams:
            return str(r["game_date"])[:10] if r["game_date"] else str(r["start_time"])[:10]
    return None


def load_strength(lg: str, team: str) -> dict | None:
    from _core import _strength_for
    try:
        return _strength_for(lg, team)
    except Exception:
        return None


def load_stakes(lg: str, a: str, b: str, season: int | None) -> list[str]:
    if lg not in ("nfl", "nba"):
        return []
    try:
        import stakes
        return stakes.for_matchup(lg, a, b, season)
    except Exception:
        return []


LOADERS: dict[str, Callable] = {
    "game": load_game, "props": load_pregame_props, "history": load_history,
    "team_logs_through": load_team_logs_through, "last_final": load_last_final,
    "strength": load_strength, "stakes": load_stakes, "provider_health": load_provider_health,
}

# --------------------------------------------------------------------------- selection

def _main_lines(props: list[dict], lg: str, teams: set[str],
                unusable: set[str] | frozenset = frozenset(),
                markets: dict | None = None) -> list[dict]:
    """One line per player and market, by the prop history audit's rule.

    Each provider is judged alone, in PROVIDER_ORDER. Its main line comes from its LAST
    pregame capture: the only line there, or the two-sided line priced closest to even
    money (audit_prop_history.choose_main_line). A provider with no single main line (a tie,
    or several lines without prices) is skipped for the next one. A provider family the
    audit rule leaves out for this league (unusable) is never used."""
    from audit_prop_history import choose_main_line
    markets = FEATURE_MARKETS.get(lg, {}) if markets is None else markets
    by_key: dict[tuple, list[dict]] = {}
    for r in props:
        market = (r["market"] or "").split("___")[0].lower()
        side = (r["side"] or "").lower()
        if market not in markets or side not in ("over", "under"):
            continue
        if (r.get("player_team") or "") not in teams:
            continue  # a player the roster does not put in this game is not featured
        if provider_family(r.get("source")) in unusable:
            continue
        by_key.setdefault((r["player_id"], market), []).append({**r, "market": market, "side": side})
    lines = []
    for (pid, market), rows in by_key.items():
        providers: dict[str, list[dict]] = {}
        for r in rows:
            providers.setdefault(r["source"] or "", []).append(r)
        for source in sorted(providers, key=_provider_rank):
            quotes = [{**r, "captured_at": _iso(r["captured"])} for r in providers[source]]
            line, _reason, _detail = choose_main_line(quotes)
            if line is None:
                continue
            overs = [r for r in providers[source] if float(r["line"]) == float(line) and r["side"] == "over"]
            if not overs:
                continue  # the main line has no over quote to compare results with
            newest = max(overs, key=lambda r: r["captured"])
            minimum = markets[market][3] if isinstance(markets[market], tuple) else 0.0
            if float(newest["line"]) >= minimum:
                lines.append(newest)
            break
    return lines


def _windows(values: list[float], line: float) -> dict:
    out = {}
    for n in WINDOWS:
        sample = values[:n]
        if len(sample) < n:
            break
        out[n] = {"cleared": sum(1 for v in sample if v > line), "games": n,
                  "pushes": sum(1 for v in sample if v == line)}
    return out


def display_windows(windows: dict, league: str) -> list[dict]:
    result = []
    for size, window in sorted(windows.items()):
        graded = size - window["pushes"] if league == "nfl" else size
        pct = 100 * window["cleared"] / graded if graded else None
        if pct is not None:
            pct = int(pct + .5) if league == "nfl" else round(pct)
        result.append({**window, "pct": pct})
    return result


def _history_games(history: dict, game_day: str) -> list[dict]:
    games = []
    for g in history.get("games") or []:
        if g.get("value") is None or (g.get("status") or "played") != "played":
            continue
        if not g.get("date") or str(g["date"])[:10] >= game_day:
            continue  # only games played before this one
        games.append(g)
    return games


def _legacy_score(win: dict, prominence: float = 0.0) -> float:
    r5 = win[5]["cleared"] / 5
    longest = win[max(win)]
    r_long = longest["cleared"] / longest["games"]
    extreme = 0.25 if r5 in (0.0, 1.0) else 0.0
    return abs(r5 - r_long) + extreme + (0.05 if max(win) == 20 else 0.0) + prominence


def _score(win: dict, prominence: float = 0.0) -> float:
    """Absolute standardized shift vs preceding games, not a betting probability.

    Half-credit ties, a one-per-side prior for the older sample and predictive
    variance for five games. An ordinary sweep no longer earns a fixed bonus.
    """
    n = max(win) - 5
    if n < 5:
        return 0.0
    def hits(w):
        return w["cleared"] + 0.5 * w.get("pushes", 0)
    k = hits(win[5])
    p = (hits(win[n + 5]) - k + 1) / (n + 2)
    variance = 5 * p * (1 - p) * (n + 7) / (n + 3)
    return abs(k - 5 * p) / variance ** 0.5 + min(prominence, 0.05)


def _game_day(start: dt.datetime) -> str:
    """The board's day for a game: New York's calendar day."""
    try:
        return start.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except Exception:
        return (start - dt.timedelta(hours=5)).date().isoformat()


def _when_word(start: dt.datetime, now: dt.datetime) -> str:
    local, today = start.astimezone(_CT), now.astimezone(_CT).date()
    if local.date() == today:
        return "Tonight’s" if local.hour >= 17 else "Today’s"
    if local.date() == today + dt.timedelta(days=1) and local.hour < 4:
        return "Tonight’s"
    return f"{local.strftime('%A')}’s"


def build(con, lg: str, game_id: str, now: dt.datetime | None = None,
          loaders: dict[str, Callable] | None = None) -> dict:
    """Build the lead for an upcoming game. Returns {"lead": ...} or {"lead": None, "status": ...}."""
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    lg = lg.lower()
    if lg not in FEATURE_MARKETS:
        return {"lead": None, "status": "league_not_supported"}
    game = L["game"](con, lg, game_id)
    if not game:
        return {"lead": None, "status": "game_not_found"}
    start = _parse(game.get("start_time"))
    if start is None:
        return {"lead": None, "status": "no_start_time"}
    home, away = game.get("home") or {}, game.get("away") or {}
    teams = {home.get("abbrev"), away.get("abbrev")} - {None}
    game_day = _game_day(start)

    # A team whose latest final has no box scores yet would be featured from a history that
    # is missing that game. Its players are not eligible until the logs land.
    stale_teams = {}
    for team in teams:
        last_final = L["last_final"](con, lg, team, start)
        through = L["team_logs_through"](con, lg, team)
        if last_final and (not through or str(through)[:10] < last_final):
            stale_teams[team] = {"last_final": last_final, "logs_through": through}

    try:
        unusable = unusable_providers(L["provider_health"](con, lg, now))
    except ProviderHealthUnavailable as exc:
        LOG.warning("Withholding pregame prop lead %s:%s: %s", lg, game_id, exc)
        return {"lead": None, "status": "provider_health_unavailable"}
    candidates = []
    for prop in _main_lines(L["props"](con, lg, game_id, start), lg, teams, unusable):
        if prop["player_team"] in stale_teams or prop["captured"] > now:
            continue
        line = float(prop["line"])
        history = L["history"](lg, prop["player_id"], prop["market"], line)
        games = _history_games(history, game_day)
        values = [float(g["value"]) for g in games]
        if len(values) < MIN_GAMES:
            continue
        win = _windows(values, line)
        if 10 not in win:
            continue
        # A bigger line within its market is usually a bigger name: a small, capped nudge
        # so a starter's comparison beats an equally striking one from a reserve.
        floor = FEATURE_MARKETS[lg][prop["market"]][3]
        prominence = min(line / (floor * 3), 1.0) * 0.15
        candidates.append({"prop": prop, "games": games, "values": values, "windows": win,
                           "score": _score(win, prominence), "legacy": _legacy_score(win, prominence)})
    if not candidates:
        return {"lead": None, "status": "no_verified_featured_prop",
                "stale_teams": stale_teams or None}
    # Highest score; ties to the bigger line (the more prominent player), then the name.
    candidates.sort(key=lambda c: (-c["score"], -float(c["prop"]["line"]), c["prop"]["player_name"]))
    pick = candidates[0]
    # Keep the first card at the root for existing readers, including game_angle.
    # Rank once. The four runners-up use the same verified histories and cutoff.
    lead = _write(lg, game_id, game, start, pick, now)
    lead["stakes"] = _matchup_stakes(lg, game, L)
    lead["alternatives"] = [
        {**_write(lg, game_id, game, start, candidate, now), "score": round(candidate["score"], 4)}
        for candidate in candidates[1:5]
    ]
    old = min(candidates, key=lambda c: (-c["legacy"], -float(c["prop"]["line"]), c["prop"]["player_name"]))
    lead["ranking"] = {"version": 2, "candidates": len(candidates),
                       "previous_selection": {k: old["prop"][k] for k in ("player_id","player_name","market","line")},
                       "previous_score": round(old["legacy"], 4)}
    lead["score"] = round(pick["score"], 4)
    lead["excluded_providers"] = sorted(unusable)
    return {"lead": lead}


# --------------------------------------------------------------------------- writing

def _matchup_stakes(lg, game, L):
    home, away = game.get("home") or {}, game.get("away") or {}
    stakes_lines = []
    for side, verb_word in ((home, "enter"), (away, "arrive")):
        ab = side.get("abbrev")
        record = side.get("record")
        strength = L["strength"](lg, ab) or {}
        streak = strength.get("streak") if isinstance(strength, dict) else None
        if not record:
            continue
        sentence = f"The {side.get('name') or ab} {verb_word} at {record}"
        streak_text = _streak_words(streak)
        if streak_text:
            sentence += f" {streak_text}"
        stakes_lines.append(sentence + ".")
    season = None
    try:
        season = int(game.get("season")) if game.get("season") else None
    except (TypeError, ValueError):
        season = None
    certain = L["stakes"](lg, away.get("abbrev"), home.get("abbrev"), season) or []

    return stakes_lines + list(certain)


def _write(lg, game_id, game, start, pick, now) -> dict:
    prop, games, values, win = pick["prop"], pick["games"], pick["values"], pick["windows"]
    verb, unit, label, _ = FEATURE_MARKETS[lg][prop["market"]]
    line = float(prop["line"])
    name = prop["player_name"]
    last = name.split()[-1] if len(name.split()) > 1 else name
    if last.lower() in ("jr.", "sr.", "ii", "iii", "iv") and len(name.split()) > 2:
        last = name.split()[-2]
    five = values[:5]
    recent = games[:5]
    total5 = sum(five)
    avg5 = total5 / 5
    when = _when_word(start, now)
    k5_ = win[5]["cleared"]
    if max(five) == min(five) == 0:
        headline = f"{name} went five games without recording any {label.lower()}. {when} line is {_num(line)}."
    elif k5_ == 0 and win[5]["pushes"] == 0:
        headline = (f"{name} has finished under {_num(line)} {label.lower()} in five straight games. "
                    f"{when} line is {_num(line)}.")
    elif k5_ == 5:
        headline = f"{name} {verb} {_num(total5)} {unit} in five games. {when} line is {_num(line)}."
    else:
        headline = (f"{name} cleared {_num(line)} {label.lower()} in {k5_} of the last five games. "
                    f"{when} line is {_num(line)}.")

    lowest = min(range(5), key=lambda i: five[i])
    highest = max(range(5), key=lambda i: five[i])
    body = [f"{last} averaged {avg5:.1f} {unit} over the last five games."]
    if max(five) == min(five) == 0:
        prior = max(win) - 5
        body = [f"{last} cleared {_num(line)} in {win[max(win)]['cleared']} of the preceding {prior} games."]
    elif five[lowest] > line:
        body.append(f"Even the lowest total, {_num(five[lowest])} against {recent[lowest]['opponent']}, "
                    f"cleared {_num(line)} by {_num(five[lowest] - line)}.")
    elif five[highest] < line:
        body.append(f"Even the highest total, {_num(five[highest])} against {recent[highest]['opponent']}, "
                    f"stayed under {_num(line)} by {_num(line - five[highest])}.")
    else:
        body.append(f"{win[5]['cleared']} of those five cleared {_num(line)}.")

    longest = max(win)
    k5, k_long = win[5]["cleared"], win[longest]["cleared"]
    r5, r_long = k5 / 5, k_long / longest
    matters = abs(r5 - r_long) >= 0.25
    parts = [f"{k}/{n}" for n, k in ((n, win[n]["cleared"]) for n in sorted(win))]
    if matters:
        window_title = "How far back you look matters."
    else:
        window_title = "The longer sample tells the same story."
    window_text = (f"{last} cleared {_num(line)} in {k5 if k5 else 'none'} of the last five games"
                   + (f", {win[10]['cleared']} of the last ten" if 10 in win and longest != 10 else "")
                   + f" and {k_long} of the last {WORDS.get(longest, longest)}.")
    if longest == 20 and matters:
        window_text += (f" That means {last} cleared it {k_long - k5} "
                        f"{'time' if k_long - k5 == 1 else 'times'} in the preceding "
                        f"{longest - 5} games.")

    table = [{"date": g["date"], "opponent": g["opponent"], "home": g.get("home"),
              "value": float(g["value"]), "diff": round(float(g["value"]) - line, 2)}
             for g in recent]
    chart = [{"date": g["date"], "opponent": g["opponent"], "value": float(g["value"]),
              "cleared": float(g["value"]) > line} for g in games[:longest]]

    home, away = game.get("home") or {}, game.get("away") or {}
    local = start.astimezone(_CT)
    header = (f"{away.get('name') or away.get('abbrev')} at {home.get('name') or home.get('abbrev')}"
              f" · {local.strftime('%a, %b')} {local.day} · {local.strftime('%-I:%M %p').lower()} CT")
    newest_log = games[0]["date"] if games else None
    evidence = [
        {"claim": f"{label} line {_num(line)}", "source": provider_label(prop["source"]),
         "observed_at": _iso(prop["captured"])},
        {"claim": f"{name}'s results in the last {longest} games",
         "source": "Legendary Picks game logs", "observed_at": None,
         "through": newest_log},
        {"claim": "Team records", "source": "Scoreboard", "observed_at": _iso(_parse(game.get("fetched_at")))},
    ]
    return {
        "league": lg, "game_id": str(game_id), "header": header, "headline": headline,
        "body": " ".join(body), "window_title": window_title, "window_text": window_text,
        "featured": {
            "player_id": prop["player_id"], "player": name, "team": prop["player_team"],
            "market": prop["market"], "market_label": label, "line": line, "side": "over",
            "provider": provider_label(prop["source"]), "provider_source": prop["source"],
            "captured_at": _iso(prop["captured"]),
            "windows": display_windows(win, lg),
            "last_five": table, "chart": chart,
        },
        "caveat": (f"Each result uses the same {_num(line)} threshold. These figures describe past "
                   f"performances. They do not show the lines offered in those games or the "
                   f"probability of clearing {when.lower() if when in ('Tonight’s', 'Today’s') else when} line."),
        "start_time": _iso(start),
        "links": {
            "history": f"/player/{prop['player_id']}?league={lg}&market={prop['market']}&line={_num(line)}",
            "props": f"/game/{lg}/{game_id}#props",
            "share": f"/game/{lg}/{game_id}?story=lead",
        },
        "evidence": evidence,
        "logs_through": newest_log,
    }


def _streak_words(streak) -> str:
    s = str(streak or "").strip().upper()
    if len(s) < 2 or s[0] not in "WL" or not s[1:].isdigit():
        return ""
    n = int(s[1:])
    if n < 2:
        return ""
    words = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
    count = words.get(n, str(n))
    return f"on a {count}-game {'winning' if s[0] == 'W' else 'losing'} streak"


# --------------------------------------------------------------------------- storage

def _ensure(con):
    con.execute("""CREATE TABLE IF NOT EXISTS game_story_lead(
        league TEXT, game_id TEXT, payload TEXT, evidence_hash TEXT, built_at TEXT,
        checked_at TEXT, PRIMARY KEY(league, game_id))""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(game_story_lead)")}
    if "withheld" not in cols:
        # 1 while the current evidence no longer supports the stored lead. It is kept for
        # the record but served nowhere until a rebuild replaces it.
        con.execute("ALTER TABLE game_story_lead ADD COLUMN withheld INTEGER DEFAULT 0")
    if "input_hash" not in cols:
        con.execute("ALTER TABLE game_story_lead ADD COLUMN input_hash TEXT")
    if "evaluation" not in cols:
        con.execute("ALTER TABLE game_story_lead ADD COLUMN evaluation TEXT")
    con.commit()


def _fingerprint(lead: dict) -> str:
    """Everything a reader can see, minus words that depend only on the clock."""
    stable = {k: v for k, v in lead.items() if k not in ("updated_at",)}
    stable = json.loads(json.dumps(stable))
    for card in [stable, *stable.get("alternatives", [])]:
        for word in ("Tonight’s", "Today’s"):
            card["headline"] = card["headline"].replace(word, "WHEN")
            card["caveat"] = card["caveat"].replace(word.lower(), "when")
    return hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()


def _stored(con, lg, game_id):
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='game_story_lead'").fetchone():
        return None
    row = con.execute("SELECT * FROM game_story_lead WHERE league=? AND game_id=?", (lg, str(game_id))).fetchone()
    return dict(row) if row else None


def _is_started(game, now):
    start = _parse((game or {}).get("start_time"))
    state = ((game or {}).get("state") or "").lower()
    return state in ("in", "post", "final", "completed", "live", "in_progress") or (start is not None and start <= now)


def _saved_lead(stored):
    if not stored or stored.get("withheld"):
        return None
    lead = json.loads(stored["payload"])
    return {**lead, "updated_at": stored["built_at"]}


def get_lead(con, lg: str, game_id: str, now: dt.datetime | None = None,
             loaders: dict[str, Callable] | None = None) -> dict:
    """Read the published lead, or the frozen pregame evidence for a started game."""
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    lg = lg.lower()
    stored = _stored(con, lg, game_id)
    game = L["game"](con, lg, game_id)
    state = ((game or {}).get("state") or "").lower()
    lead = _saved_lead(stored)
    if _is_started(game, now):
        import game_angle
        current = game_angle.current(con, lg, game_id, game or {}, lead)
        if lead:
            return {"lead": lead, "frozen": True, "state": state or "in", "current": current}
        return {"lead": None, "status": "no_pregame_lead", "state": state or "in", "current": current}

    if lg not in FEATURE_MARKETS:
        return {"lead": None, "status": "league_not_supported", "frozen": False}
    try:
        exclusions = sorted(unusable_providers(L["provider_health"](con, lg, now)))
    except ProviderHealthUnavailable as exc:
        LOG.warning("Withholding pregame prop lead %s:%s: %s", lg, game_id, exc)
        return {"lead": None, "status": "provider_health_unavailable", "frozen": False}
    if stored and stored.get("evaluation") and stored.get("withheld"):
        return {**json.loads(stored["evaluation"]), "frozen": False}
    checked = _parse(stored.get("checked_at")) if stored else None
    if (lead and "alternatives" in lead and checked and (now - checked).total_seconds() < RECHECK_SECONDS
            and lead.get("excluded_providers") == exclusions):
        return {"lead": lead, "frozen": False}
    return {"lead": None, "status": "withheld_stale" if stored else "lead_not_published", "frozen": False}


def refresh_lead(con, lg: str, game_id: str, now: dt.datetime | None = None,
                 loaders: dict[str, Callable] | None = None, evidence=None,
                 clock=None, *, schema_ready=False) -> dict:
    """Evaluate one game in the publisher and persist both positive and negative decisions."""
    L = {**LOADERS, **(loaders or {})}
    now = now or dt.datetime.now(dt.timezone.utc)
    lg = lg.lower()
    game = L["game"](con, lg, game_id)
    if _is_started(game, now) or lg not in FEATURE_MARKETS:
        return get_lead(con, lg, game_id, now=now, loaders=L)
    if not schema_ready:
        _ensure(con)
    stored = _stored(con, lg, game_id)
    stamp = _iso(now)
    try:
        policy = L["provider_health"](con, lg, now)
    except ProviderHealthUnavailable as exc:
        LOG.warning("Withholding pregame prop lead %s:%s: %s", lg, game_id, exc)
        return {"lead": None, "status": "provider_health_unavailable", "frozen": False}
    # Pin the same policy and game throughout this evaluation.
    L["provider_health"] = lambda *_: policy
    L["game"] = lambda *_: game
    input_hash = evidence(con, lg, game_id, game, now, L) if evidence else None
    if clock and _is_started(game, clock()):
        return get_lead(con, lg, game_id, now=clock(), loaders=L)
    if input_hash is not None and stored and stored.get("input_hash") == input_hash:
        con.execute("UPDATE game_story_lead SET checked_at=? WHERE league=? AND game_id=?",
                    (stamp, lg, str(game_id)))
        con.commit()
        return get_lead(con, lg, game_id, now=now, loaders=L)
    if evidence is None and stored:
        cached = get_lead(con, lg, game_id, now=now, loaders=L)
        checked = _parse(stored.get("checked_at"))
        if checked and (now - checked).total_seconds() < RECHECK_SECONDS and cached.get("lead"):
            return cached

    built = build(con, lg, game_id, now=now, loaders=L)
    if clock and _is_started(game, clock()):
        return get_lead(con, lg, game_id, now=clock(), loaders=L)
    lead = built.get("lead")
    if not lead:
        con.execute("""INSERT INTO game_story_lead(league, game_id, payload, checked_at, withheld, input_hash, evaluation)
                       VALUES (?, ?, '{}', ?, 1, ?, ?) ON CONFLICT(league, game_id) DO UPDATE SET
                       checked_at=excluded.checked_at, withheld=1, input_hash=excluded.input_hash,
                       evaluation=excluded.evaluation""", (lg, str(game_id), stamp, input_hash, json.dumps(built)))
        con.commit()
        return {**built, "frozen": False}
    digest = _fingerprint(lead)
    if stored and stored["evidence_hash"] == digest:
        con.execute("UPDATE game_story_lead SET checked_at=?, withheld=0, input_hash=?, evaluation=NULL "
                    "WHERE league=? AND game_id=?", (stamp, input_hash, lg, str(game_id)))
        con.commit()
        old = json.loads(stored["payload"])
        old["updated_at"] = stored["built_at"]
        return {"lead": old, "frozen": False}
    con.execute("INSERT OR REPLACE INTO game_story_lead(league, game_id, payload, evidence_hash, "
                "built_at, checked_at, withheld, input_hash) VALUES (?,?,?,?,?,?,0,?)",
                (lg, str(game_id), json.dumps(lead), digest, stamp, stamp, input_hash))
    con.commit()
    lead["updated_at"] = stamp
    return {"lead": lead, "frozen": False}


def stored_headlines(con, keys: list[tuple[str, str]], *,
                     preview_keys: set[tuple[str, str]] | None = None,
                     now: dt.datetime | None = None) -> dict[tuple[str, str], dict]:
    """Read stored summaries. Upcoming previews require today's provider exclusions.

    Started games retain their frozen pregame evidence for historical recaps.
    """
    try:
        exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                             "AND name='game_story_lead'").fetchone()
    except sqlite3.Error:
        return {}
    if not exists or not keys:
        return {}
    out = {}
    preview_exclusions = {}
    now = now or dt.datetime.now(dt.timezone.utc)
    for lg, gid in keys:
        row = con.execute("SELECT payload, built_at, checked_at FROM game_story_lead WHERE league=? AND game_id=? "
                          "AND COALESCE(withheld, 0)=0", (lg, str(gid))).fetchone()
        if not row:
            continue
        try:
            lead = json.loads(row["payload"] if isinstance(row, sqlite3.Row) else row[0])
        except (TypeError, ValueError):
            continue
        if preview_keys and (lg, gid) in preview_keys:
            if lg not in preview_exclusions:
                try:
                    preview_exclusions[lg] = sorted(unusable_providers(load_provider_health(con, lg, now)))
                except ProviderHealthUnavailable as exc:
                    LOG.warning("Withholding stored preview prop leads: %s", exc)
                    preview_exclusions[lg] = None
            exclusions = preview_exclusions[lg]
            checked = _parse(row[2])
            if (exclusions is None or lead.get("excluded_providers") != exclusions
                    or not checked or (now - checked).total_seconds() >= RECHECK_SECONDS):
                continue
        f = lead.get("featured") or {}
        out[(lg, str(gid))] = {
            "headline": lead.get("headline"), "body": lead.get("body"),
            "featured": {"market": f.get("market"), "player": f.get("player"), "player_id": f.get("player_id"), "team": f.get("team"),
                         "market_label": f.get("market_label"),
                         "line": f.get("line"), "provider": f.get("provider"),
                         "provider_source": f.get("provider_source"), "windows": f.get("windows")},
            "updated_at": row["built_at"] if isinstance(row, sqlite3.Row) else row[1],
        }
    return out
