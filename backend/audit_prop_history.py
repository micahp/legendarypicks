#!/usr/bin/env python3
"""audit_prop_history.py -- can we sell prop history? Accuracy, freshness and coverage.

Read-only. Writes nothing to any database.

WHY THIS EXISTS. The Pro pilot (docs/STRATEGY-monetization.md, "Test the reason to pay
first") sells one new view: how a player did against the line actually offered before
each game. That view is only worth money if the recorded line is the line a fan could
have bet before the game. This script checks that, game by game, before any example is
published or any sale is asked for.

WHAT THE DATA ACTUALLY IS (read from the ingest code, not assumed):

  * `props` holds one row per DISTINCT line (game, player, market, line, side, source).
  * Every scrape UPSERTs, and the upsert OVERWRITES `captured_at`. So `captured_at` is
    the LAST time that line was seen. No first-seen time is stored. `prop_odds_snapshots`
    keeps odds captures with their own times, which gives a first-seen bound in --db mode.
  * Bovada publishes alternate ladders (one player, one market, many lines), and the
    scrapers keep running after tip-off, so in-game lines land in `props` too and are
    settled like any other row.

THE RULES, FIXED BEFORE LOOKING AT RESULTS:

  unit       one (league, game, player, base market, provider). A provider is a `source`
             value: `bovada`, `rotowire:draftkings-sb`, ... Each is judged on its own and
             never blended with another.
  cutoff     the game's stored start time. A line is a pregame quote only if it was last
             seen at or before the cutoff. A line last seen after it may have been an
             in-game line; we cannot prove otherwise, so it never counts.
  overwrite  if the provider's board was scraped again after the start, every line still
             posted had its `captured_at` moved past the cutoff, so the lines left "before"
             it are only the ones pulled earlier. The pregame board cannot be rebuilt, and
             the unit does not count.
  main line  among the lines in that provider's LAST pregame capture, the two-sided line
             whose de-vigged over probability is closest to 50%. With no odds, the capture
             must hold exactly one line. Anything else is ambiguous and does not count.
  result     the settled result already stored for that exact line (graded, push, void,
             pending). Settlement is not re-derived here; it is cross-checked against the
             published game logs (`--logs`).
  usable     a unit with a main line and a graded or push result. Eligible = every unit
             whose game has started. Coverage is usable over eligible.
  today      the comparison view uses the main line from today's board for the SAME
             provider. A past game with no usable recorded quote is counted as missing.
             Today's line is never substituted for it.

Usage:
  # prod's read-only public API (what a cloud session can reach)
  python3 audit_prop_history.py --api https://legendarypicks.xyz \\
      --league nba --from 2026-12-17 --to 2026-12-24 --today 2026-12-25 \\
      --cache /tmp/lp-audit-cache --logs --out /tmp/lp-audit

  # the database itself, on the server (adds first-seen times and the RotoWire archive)
  LP_DB_PATH=data/picks.db python3 audit_prop_history.py --db data/picks.db \\
      --league nba --league nfl --from 2026-11-01 --to 2026-12-24 --today 2026-12-25 \\
      --rotowire-archive data/rotowire-archive --logs-api http://127.0.0.1:8096 \\
      --out /tmp/lp-audit
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import os
import sqlite3
import statistics
import sys
import time
import urllib.parse
import urllib.request
from typing import Dict, Iterable, List, Optional, Tuple

UTC = dt.timezone.utc

VERDICTS = (
    "usable",            # pregame main line + graded result
    "usable_push",       # pregame main line + push
    "after_cutoff_only", # every line this provider had was last seen after the start
    "ambiguous_line",    # pregame lines exist but no single main line can be chosen
    "overwritten_after_start",  # the board was scraped again after the start, erasing
                                # which lines were still on offer at the cutoff
    "void",              # main line found, result voided (player did not appear / no stat)
    "unsettled",         # main line found, game started, no result stored
    "no_start_time",     # the game has no stored start time, so no cutoff exists
)
USABLE = ("usable", "usable_push")
AGE_BUCKETS = ((30, "0-30 min"), (120, "30 min-2 h"), (360, "2-6 h"), (1440, "6-24 h"),
               (None, "over 24 h"))


# ── small helpers ────────────────────────────────────────────────────────────────

def parse_ts(value) -> Optional[dt.datetime]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        out = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return out if out.tzinfo else out.replace(tzinfo=UTC)


def base_market(market: str) -> str:
    """`total_bases___player_slug` -> `total_bases`, the key the board groups by."""
    return str(market or "").split("___", 1)[0]


def implied(odds) -> Optional[float]:
    if odds is None:
        return None
    try:
        o = float(odds)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    return -o / (-o + 100.0) if o < 0 else 100.0 / (o + 100.0)


def devig_over(over_odds, under_odds) -> Optional[float]:
    io, iu = implied(over_odds), implied(under_odds)
    if io is None or iu is None or io + iu <= 0:
        return None
    return io / (io + iu)


def result_status(actual_value, hit, settled_at) -> str:
    """Same four states /api/props returns, so --db and --api agree row for row."""
    if hit is not None:
        return "graded"
    if actual_value is not None:
        return "push"
    if settled_at is not None:
        return "void"
    return "pending"


def age_bucket(minutes: float) -> str:
    for limit, label in AGE_BUCKETS:
        if limit is None or minutes <= limit:
            return label
    return AGE_BUCKETS[-1][1]


# ── loaders: both return the same row dicts ──────────────────────────────────────

ROW_KEYS = ("prop_id", "league", "game_id", "game_date", "start_time", "home", "away",
            "player_id", "player_name", "player_team", "market", "line", "side",
            "source", "captured_at", "odds", "actual_value", "hit", "settled_at",
            "result_status", "first_seen")


def load_db(path: str, leagues: List[str], date_from: str, date_to: str) -> List[Dict]:
    con = sqlite3.connect("file:{}?mode=ro".format(os.path.abspath(path)), uri=True)
    con.row_factory = sqlite3.Row
    has_snapshots = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='prop_odds_snapshots'"
    ).fetchone() is not None
    first_seen = ("(SELECT MIN(s.captured_at) FROM prop_odds_snapshots s WHERE s.prop_id=p.id)"
                  if has_snapshots else "NULL")
    placeholders = ",".join("?" for _ in leagues)
    sql = f"""
        SELECT p.id AS prop_id, g.league, p.game_id, g.date AS game_date, g.start_time,
               g.home, g.away, p.player_id, pl.name AS player_name, pl.team AS player_team,
               p.market, p.line, p.side, p.source, p.captured_at, p.odds,
               r.actual_value, r.hit, r.settled_at, {first_seen} AS first_seen
          FROM props p
          JOIN prop_games g ON g.id = p.game_id
          JOIN players pl ON pl.id = p.player_id
          LEFT JOIN prop_results r ON r.prop_id = p.id
         WHERE g.league IN ({placeholders}) AND g.date BETWEEN ? AND ?"""
    rows = []
    for r in con.execute(sql, (*leagues, date_from, date_to)):
        row = dict(r)
        row["result_status"] = result_status(row["actual_value"], row["hit"], row["settled_at"])
        row["hit"] = None if row["hit"] is None else bool(row["hit"])
        rows.append(row)
    con.close()
    return rows


def _http_json(url: str, tries: int = 3):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "lp-prop-history-audit"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except Exception as exc:  # network blips are retried, then raised
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("GET {} failed: {}".format(url, last))


def fetch_api_day(base: str, league: str, date: str, cache: Optional[str]) -> Dict:
    """Every prop row for one league and slate day, plus the slate's start times."""
    path = os.path.join(cache, "{}-{}.json".format(league, date)) if cache else None
    if path and os.path.exists(path):
        with open(path) as fh:
            return json.load(fh)
    rows, offset = [], 0
    while True:
        page = _http_json("{}/api/props?league={}&date={}&limit=500&offset={}".format(
            base, league, date, offset))
        rows.extend(page)
        if len(page) < 500:
            break
        offset += 500
    slate = _http_json("{}/api/props/slate?league={}&date={}&summary=true".format(
        base, league, date))
    data = {"rows": rows, "slate": slate}
    if path:
        os.makedirs(cache, exist_ok=True)
        with open(path, "w") as fh:
            json.dump(data, fh)
    return data


def rows_from_api_day(data: Dict) -> List[Dict]:
    starts = {}
    for game in data.get("slate") or []:
        for gid in game.get("game_ids") or [game.get("game_id")]:
            starts[gid] = game.get("start_time")
    out = []
    for r in data.get("rows") or []:
        out.append({
            "prop_id": r["id"], "league": r.get("league"), "game_id": r["game_id"],
            "game_date": r.get("game_date"), "start_time": starts.get(r["game_id"]),
            "home": r.get("game_home"), "away": r.get("game_away"),
            "player_id": r["player_id"], "player_name": r.get("player_name"),
            "player_team": r.get("player_team"), "market": r["market"], "line": r["line"],
            "side": r["side"], "source": r.get("source"), "captured_at": r["captured_at"],
            "odds": r.get("odds"), "actual_value": r.get("actual_value"), "hit": r.get("hit"),
            "settled_at": r.get("settled_at"),
            "result_status": r.get("result_status") or result_status(
                r.get("actual_value"), r.get("hit"), r.get("settled_at")),
            "first_seen": None,
        })
    return out


def date_range(date_from: str, date_to: str) -> List[str]:
    a, b = dt.date.fromisoformat(date_from), dt.date.fromisoformat(date_to)
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def load_api(base: str, leagues: List[str], dates: Iterable[str],
             cache: Optional[str]) -> List[Dict]:
    rows = []
    for league in leagues:
        for date in dates:
            day = rows_from_api_day(fetch_api_day(base, league, date, cache))
            # /api/props filters on the GAME's league; label rows with it, not the
            # player's spine league, so a cross-border tournament stays in one bucket.
            for row in day:
                row["league"] = league
            rows.extend(day)
    return rows


# ── the audit itself ─────────────────────────────────────────────────────────────

def choose_main_line(pregame: List[Dict]) -> Tuple[Optional[float], str, Dict]:
    """(line, reason, detail) from one unit's pregame rows. Line None means no main line.

    Only the provider's LAST pregame capture is considered: earlier lines were pulled
    before tip, so they were not on offer at the cutoff.
    """
    by_line = collections.defaultdict(dict)  # line -> side -> row
    for row in pregame:
        prior = by_line[row["line"]].get(row["side"])
        if prior is None or parse_ts(row["captured_at"]) > parse_ts(prior["captured_at"]):
            by_line[row["line"]][row["side"]] = row
    last_seen = {line: max(parse_ts(r["captured_at"]) for r in sides.values())
                 for line, sides in by_line.items()}
    newest = max(last_seen.values())
    final = [line for line, seen in last_seen.items() if seen == newest]
    detail = {"lines_pregame": len(by_line), "lines_in_last_capture": len(final),
              "last_capture": newest.isoformat()}
    if len(final) == 1:
        sides = by_line[final[0]]
        reason = "single_line" if len(sides) == 2 else "single_line_one_sided"
        return final[0], reason, detail
    two_sided = [line for line in final if {"over", "under"} <= set(by_line[line])]
    scored = []
    for line in two_sided:
        p = devig_over(by_line[line]["over"].get("odds"), by_line[line]["under"].get("odds"))
        if p is not None:
            scored.append((abs(p - 0.5), line))
    if not scored:
        return None, "several_lines_no_odds", detail
    scored.sort()
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None, "tie_for_main_line", detail
    detail["main_line_over_prob"] = round(0.5 + scored[0][0], 3)
    return scored[0][1], "closest_to_even", detail


def audit_units(rows: List[Dict], now: dt.datetime) -> List[Dict]:
    """One verdict per (league, game, player, base market, provider)."""
    groups = collections.defaultdict(list)
    for row in rows:
        key = (row["league"], row["game_id"], row["player_id"], base_market(row["market"]),
               row["source"] or "unknown")
        groups[key].append(row)

    units = []
    for (league, game_id, player_id, market, source), unit_rows in groups.items():
        first = unit_rows[0]
        start = parse_ts(first.get("start_time"))
        dup = collections.Counter((r["market"], r["line"], r["side"]) for r in unit_rows)
        unit = {
            "league": league, "game_id": game_id, "game_date": first.get("game_date"),
            "start_time": first.get("start_time"), "home": first.get("home"),
            "away": first.get("away"), "player_id": player_id,
            "player_name": first.get("player_name"), "player_team": first.get("player_team"),
            "market": market, "source": source, "rows": len(unit_rows),
            "duplicate_rows": sum(n - 1 for n in dup.values() if n > 1),
        }
        if start is None:
            unit["verdict"] = "no_start_time"
            units.append(unit)
            continue
        unit["started"] = start <= now
        pregame = [r for r in unit_rows if parse_ts(r["captured_at"]) <= start]
        post = [r for r in unit_rows if parse_ts(r["captured_at"]) > start]
        pregame_lines = {r["line"] for r in pregame}
        unit["rows_after_cutoff"] = len(post)
        unit["rows_after_cutoff_settled"] = sum(
            1 for r in post if r["result_status"] in ("graded", "push"))
        # Bovada's first scrape after tip still carries much of the pregame board, so a
        # row last seen minutes after the start is not proof of an in-game line. Report
        # the split; neither half counts as a pregame quote.
        unit["rows_after_cutoff_over_30m"] = sum(
            1 for r in post if parse_ts(r["captured_at"]) > start + dt.timedelta(minutes=30))
        unit["lines_only_after_cutoff"] = len({r["line"] for r in post} - pregame_lines)
        if not pregame:
            unit["verdict"] = "after_cutoff_only"
            units.append(unit)
            continue
        if post:
            # The post-tip scrape overwrote captured_at on every line still posted, so the
            # rows left before the cutoff are a biased remnant (lines pulled earlier), and
            # the main line chosen from them would be wrong. Measured 2026-12-25: Tatum
            # points on 12-23 kept only 36.5 and 30.5 "before" tip while DraftKings had 26.5.
            unit["verdict"] = "overwritten_after_start"
            unit["lines_pregame"] = len(pregame_lines)
            units.append(unit)
            continue
        line, reason, detail = choose_main_line(pregame)
        unit.update(detail)
        unit["line_reason"] = reason
        if line is None:
            unit["verdict"] = "ambiguous_line"
            units.append(unit)
            continue
        chosen = [r for r in pregame if r["line"] == line]
        over = next((r for r in chosen if r["side"] == "over"), chosen[0])
        under = next((r for r in chosen if r["side"] == "under"), None)
        seen = max(parse_ts(r["captured_at"]) for r in chosen)
        firsts = [parse_ts(r["first_seen"]) for r in chosen if r.get("first_seen")]
        unit.update({
            "line": line, "over_odds": over.get("odds") if over["side"] == "over" else None,
            "under_odds": under.get("odds") if under else None,
            "last_seen": seen.isoformat(),
            "age_minutes": round((start - seen).total_seconds() / 60.0, 1),
            "first_seen": min(firsts).isoformat() if firsts else None,
            "actual_value": over.get("actual_value"),
        })
        statuses = {r["result_status"] for r in chosen}
        if "graded" in statuses:
            unit["verdict"] = "usable"
        elif "push" in statuses:
            unit["verdict"] = "usable_push"
        elif "void" in statuses:
            unit["verdict"] = "void"
        else:
            unit["verdict"] = "unsettled" if unit["started"] else "not_started"
        if unit["verdict"] in USABLE:
            graded = [r for r in chosen if r["result_status"] in ("graded", "push")]
            values = {r["actual_value"] for r in graded}
            unit["actual_value"] = graded[0]["actual_value"]
            unit["sides_disagree"] = len(values) > 1
            av = unit["actual_value"]
            unit["outcome"] = ("push" if av == line else "over" if av > line else "under")
        units.append(unit)
    return units


def conflicting_actuals(rows: List[Dict]) -> List[Dict]:
    """The same player, game and market graded to two different stat values.

    One real box score can only produce one value, so any disagreement is a grading
    error or a correction that reached some rows and not others.
    """
    seen = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in rows:
        if row["result_status"] in ("graded", "push") and row["actual_value"] is not None:
            key = (row["league"], row["game_id"], row["player_id"], base_market(row["market"]))
            seen[key][float(row["actual_value"])].append(row["source"])
    out = []
    for (league, game_id, player_id, market), values in seen.items():
        if len(values) > 1:
            name = next(r["player_name"] for r in rows if r["player_id"] == player_id)
            out.append({"league": league, "game_id": game_id, "player_id": player_id,
                        "player_name": name, "market": market,
                        "values": {str(v): sorted(set(s)) for v, s in values.items()}})
    return out


def coverage(units: List[Dict]) -> List[Dict]:
    """Usable over eligible, by league, provider and market."""
    table = collections.defaultdict(collections.Counter)
    ages = collections.defaultdict(list)
    for u in units:
        if u["verdict"] == "not_started" or (u.get("started") is False):
            continue
        key = (u["league"], u["source"], u["market"])
        table[key]["eligible"] += 1
        table[key][u["verdict"]] += 1
        if u["verdict"] in USABLE:
            ages[key].append(u["age_minutes"])
    out = []
    for (league, source, market), c in sorted(table.items()):
        usable = c["usable"] + c["usable_push"]
        out.append({
            "league": league, "provider": source, "market": market,
            "eligible": c["eligible"], "usable": usable,
            "usable_pct": round(100.0 * usable / c["eligible"], 1) if c["eligible"] else None,
            **{v: c[v] for v in VERDICTS if v not in USABLE},
            "pushes": c["usable_push"],
            "median_age_min": round(statistics.median(ages[(league, source, market)]), 1)
            if ages[(league, source, market)] else None,
        })
    return out


def contamination(units: List[Dict]) -> List[Dict]:
    """Rows last seen after the start that already carry a grade, by league and provider."""
    table = collections.defaultdict(collections.Counter)
    for u in units:
        if not u.get("started"):
            continue
        key = (u["league"], u["source"].split(":")[0] if u["source"].startswith("rotowire:")
               else u["source"])
        table[key]["units"] += 1
        table[key]["rows"] += u["rows"]
        table[key]["rows_after_cutoff"] += u.get("rows_after_cutoff", 0)
        table[key]["rows_after_cutoff_settled"] += u.get("rows_after_cutoff_settled", 0)
        table[key]["rows_after_cutoff_over_30m"] += u.get("rows_after_cutoff_over_30m", 0)
        table[key]["units_with_lines_only_after_cutoff"] += 1 if u.get("lines_only_after_cutoff") else 0
    return [{"league": k[0], "provider_family": k[1], **c} for k, c in sorted(table.items())]


def two_views(units: List[Dict], min_games: int = 1,
              provider: Optional[str] = None) -> List[Dict]:
    """For each prop on today's board, both views over the SAME eligible past games.

    View A: each past result against that game's recorded pregame line.
    View B: each past result against today's line.
    Past units without a usable quote are counted as missing and left out of BOTH views;
    today's line is never put in their place.
    """
    today = [u for u in units if u["verdict"] == "not_started" and u.get("line") is not None
             and (provider is None or u["source"] == provider)]
    past = collections.defaultdict(list)
    for u in units:
        if u.get("started"):
            past[(u["player_id"], u["market"], u["source"])].append(u)
    out = []
    for t in today:
        history = sorted(past.get((t["player_id"], t["market"], t["source"]), []),
                         key=lambda u: u["start_time"])
        usable = [u for u in history if u["verdict"] in USABLE]
        if len(usable) < min_games:
            continue
        line_now = t["line"]
        a = collections.Counter(u["outcome"] for u in usable)
        def vs_today(u):
            return ("push" if u["actual_value"] == line_now else
                    "over" if u["actual_value"] > line_now else "under")
        b = collections.Counter(vs_today(u) for u in usable)
        out.append({
            "league": t["league"], "player_id": t["player_id"], "player_name": t["player_name"],
            "market": t["market"], "provider": t["source"], "today_line": line_now,
            "today_game": "{} at {}".format(t.get("away"), t.get("home")),
            "today_start": t["start_time"], "eligible_past": len(history),
            "usable_past": len(usable),
            "missing_past": len(history) - len(usable),
            "missing_reasons": dict(collections.Counter(
                u["verdict"] for u in history if u["verdict"] not in USABLE)),
            "vs_recorded_line": {"over": a["over"], "under": a["under"], "push": a["push"]},
            "vs_today_line": {"over": b["over"], "under": b["under"], "push": b["push"]},
            "games_where_views_differ": sum(1 for u in usable if u["outcome"] != vs_today(u)),
            "games": [{"date": u["game_date"], "recorded_line": u["line"],
                       "age_min": u["age_minutes"], "actual": u["actual_value"],
                       "vs_recorded": u["outcome"],
                       "vs_today": vs_today(u)}
                      for u in usable],
        })
    out.sort(key=lambda r: (-r["usable_past"], -r["games_where_views_differ"], r["league"],
                            r["player_name"], r["market"]))
    return out


# ── independent checks ───────────────────────────────────────────────────────────

def interleave_leagues(comparisons: List[Dict]) -> List[Dict]:
    """Round-robin by league so a sampled check is not all one sport."""
    queues = collections.OrderedDict()
    for comp in comparisons:
        queues.setdefault(comp["league"], []).append(comp)
    out = []
    while any(queues.values()):
        for league in list(queues):
            if queues[league]:
                out.append(queues[league].pop(0))
    return out


def check_against_logs(base: str, comparisons: List[Dict], limit: int) -> List[Dict]:
    """Compare each settled value with the published game log the chart reads.

    The chart endpoint reads player_game_logs, which settlement does not write, so
    agreement is evidence from a second source rather than the grader agreeing with
    itself. Game dates are matched exactly; a date absent from the logs is reported,
    never assumed.
    """
    checks = []
    for comp in interleave_leagues(comparisons)[:limit]:
        q = urllib.parse.urlencode({"player_id": comp["player_id"], "market": comp["market"],
                                    "line": comp["today_line"], "league": comp["league"]})
        try:
            logs = _http_json("{}/api/props/history?{}".format(base, q))
        except RuntimeError as exc:
            checks.append({"player_id": comp["player_id"], "market": comp["market"],
                           "error": str(exc)})
            continue
        if logs.get("error"):
            checks.append({"player_id": comp["player_id"], "market": comp["market"],
                           "error": logs["error"]})
            continue
        by_date = {}
        for g in logs.get("games") or []:
            if g.get("status", "played") == "played" and g.get("value") is not None:
                by_date[g["date"]] = float(g["value"])
        rows = []
        for game in comp["games"]:
            logged = by_date.get(game["date"])
            agrees = None if logged is None else abs(float(game["actual"]) - logged) < 1e-9
            line = game["recorded_line"]
            flips = (agrees is False and
                     (float(game["actual"]) > line) != (logged > line))
            rows.append({"date": game["date"], "settled": game["actual"], "logged": logged,
                         "recorded_line": line, "agrees": agrees,
                         "outcome_would_change": flips})
        window = {g["date"] for g in comp["games"]}
        lo = min(window) if window else None
        hi = max(window) if window else None
        played_without_quote = sorted(
            d for d in by_date if lo and lo <= d <= hi and d not in window)
        checks.append({"player_id": comp["player_id"], "player_name": comp["player_name"],
                       "market": comp["market"], "provider": comp["provider"],
                       "games": rows, "played_in_window_without_usable_quote":
                       played_without_quote, "app_chart_hit_rate": logs.get("hit_rate")})
    return checks


def check_rotowire_archive(db_path: str, archive_dir: str, units: List[Dict]) -> Dict:
    """Recorded RotoWire quotes against the last archived relay payload before each start.

    --db mode only: maps the relay's own game and player ids through the stored
    crosswalks (prop_game_source_ids, player_source_ids), never through names.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ingest_rotowire_props as rw  # the production parser, so both read one shape

    files = []
    for path in glob.glob(os.path.join(archive_dir, "rotowire-*.json*")):
        files.append((dt.datetime.fromtimestamp(os.path.getmtime(path), UTC), path))
    files.sort()
    if not files:
        return {"error": "no archived payloads in {}".format(archive_dir)}

    con = sqlite3.connect("file:{}?mode=ro".format(os.path.abspath(db_path)), uri=True)
    games = {(r[0], r[1]): r[2] for r in con.execute(
        "SELECT league, source_game_key, game_id FROM prop_game_source_ids WHERE source='rotowire'")}
    players = {(r[0], r[1]): r[2] for r in con.execute(
        "SELECT league, source_player_key, player_id FROM player_source_ids WHERE source='rotowire'")}
    con.close()

    parsed_cache = {}

    def board(path, league):
        key = (path, league)
        if key not in parsed_cache:
            payload = rw.load_archive_file(path)
            index = collections.defaultdict(set)
            if league in rw.LEAGUES:
                rows, _ = rw.parse(payload, league)
                for r in rows:
                    gid = games.get((league, r["source_game_key"]))
                    pid = players.get((league, r["source_player_key"]))
                    if gid and pid:
                        index[(gid, pid, base_market(r["market"]), "rotowire:" + r["book"])].add(r["line"])
            parsed_cache[key] = index
        return parsed_cache[key]

    tally = collections.Counter()
    examples = []
    for u in units:
        if not u["source"].startswith("rotowire:") or u["verdict"] not in USABLE:
            continue
        start = parse_ts(u["start_time"])
        before = [p for t, p in files if t <= start]
        if not before:
            tally["no_snapshot_before_start"] += 1
            continue
        lines = board(before[-1], u["league"]).get(
            (u["game_id"], u["player_id"], u["market"], u["source"]))
        if not lines:
            tally["absent_from_last_snapshot"] += 1
        elif u["line"] in lines:
            tally["matches_last_snapshot"] += 1
        else:
            tally["differs_from_last_snapshot"] += 1
            if len(examples) < 25:
                examples.append({"player": u["player_name"], "game_id": u["game_id"],
                                 "market": u["market"], "provider": u["source"],
                                 "recorded": u["line"], "snapshot": sorted(lines)})
    return {"tally": dict(tally), "examples": examples, "snapshots": len(files)}


# ── report ───────────────────────────────────────────────────────────────────────

def provider_summary(units: List[Dict]) -> List[Dict]:
    table = collections.defaultdict(collections.Counter)
    for u in units:
        if not u.get("started"):
            continue
        family = u["source"].split(":")[0]
        table[(u["league"], family)]["eligible"] += 1
        table[(u["league"], family)]["usable"] += u["verdict"] in USABLE
    return [{"league": k[0], "provider_family": k[1], **c} for k, c in sorted(table.items())]


def verdict_totals(units: List[Dict]) -> Dict:
    started = [u for u in units if u.get("started") or u["verdict"] == "no_start_time"]
    c = collections.Counter(u["verdict"] for u in started)
    return {"eligible": len(started), "usable": c["usable"] + c["usable_push"],
            **{v: c[v] for v in VERDICTS}}


def featured_candidates(comparisons: List[Dict], log_checks: List[Dict],
                        min_games: int) -> List[Dict]:
    """Today's props whose every past game passed: quote usable, log agrees, none missing."""
    ok_logs = {}
    for chk in log_checks:
        if "games" not in chk:
            continue
        clean = all(g["agrees"] for g in chk["games"]) and not chk[
            "played_in_window_without_usable_quote"]
        ok_logs[(chk["player_id"], chk["market"], chk["provider"])] = clean
    passed = [comp for comp in comparisons
              if comp["usable_past"] >= min_games and comp["missing_past"] == 0
              and ok_logs.get((comp["player_id"], comp["market"], comp["provider"]))]
    # The examples worth posting are the ones where the recorded line tells a different
    # story from today's line, so those lead. One prop per player keeps the list varied.
    passed.sort(key=lambda c: (-c["games_where_views_differ"], -c["usable_past"]))
    out, players = [], set()
    for comp in passed:
        if comp["player_id"] in players:
            continue
        players.add(comp["player_id"])
        out.append(comp)
    return out


def _pct(n, d):
    return "{:.0f}%".format(100.0 * n / d) if d else "n/a"


def render_markdown(summary: Dict) -> str:
    s = summary
    t = s["totals"]
    lines = [
        "# Prop history audit · {}".format(s["generated"][:10]),
        "",
        "Source: {}. Leagues: {}. Finished slates {} to {}. Today's board: {}.".format(
            s["source"], ", ".join(s["leagues"]), s["from"], s["to"], s["today"] or "none"),
        "Rules: game start is the cutoff; a line counts only if last seen before it; each "
        "provider is judged alone; the main line is the two-sided line in the provider's "
        "last pregame capture closest to even odds. See `backend/audit_prop_history.py`.",
        "",
        "## Answer",
        "",
        "{} of {} eligible provider quotes ({}) are usable as recorded pregame lines.".format(
            t["usable"], t["eligible"], _pct(t["usable"], t["eligible"])),
        "",
        "| Verdict | Units |",
        "| --- | ---: |",
    ]
    for v in VERDICTS:
        lines.append("| {} | {} |".format(v, t[v]))
    lines += ["", "| League | Provider | Usable / eligible |", "| --- | --- | ---: |"]
    for r in s["provider_summary"]:
        lines.append("| {} | {} | {}/{} ({}) |".format(
            r["league"], r["provider_family"], r["usable"], r["eligible"],
            _pct(r["usable"], r["eligible"])))
    lines += ["", "`unsettled` means no provider has a result for that player in that game, "
              "usually a player who did not play but was never voided.", ""]
    lines += ["", "## Lines last seen after the start", "",
              "These rows were still on the board after the game began. The app settles them "
              "and counts them in history today.", "",
              "| League | Provider | Rows | Last seen after start | Of those, settled | "
              "Last seen 30+ min after start |",
              "| --- | --- | ---: | ---: | ---: | ---: |"]
    for c in s["contamination"]:
        lines.append("| {} | {} | {} | {} ({}) | {} | {} |".format(
            c["league"], c["provider_family"], c["rows"], c["rows_after_cutoff"],
            _pct(c["rows_after_cutoff"], c["rows"]), c["rows_after_cutoff_settled"],
            c["rows_after_cutoff_over_30m"]))
    lines += ["", "## Coverage by provider and market", "",
              "Usable over eligible games. Age is minutes between the last pregame sighting and "
              "the start, so it is an upper bound on staleness only for the last capture.", "",
              "| League | Provider | Market | Usable / eligible | After cutoff only | "
              "Overwritten after start | Ambiguous | Void | Unsettled | Pushes | "
              "Median age (min) |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for r in s["coverage"]:
        if r["eligible"] < s["min_cell"]:
            continue
        lines.append("| {league} | {provider} | {market} | {usable}/{eligible} ({pct}) | "
                     "{after_cutoff_only} | {overwritten_after_start} | {ambiguous_line} | "
                     "{void} | {unsettled} | {pushes} | "
                     "{age} |".format(pct=_pct(r["usable"], r["eligible"]),
                                      age=r["median_age_min"] if r["median_age_min"] is not None
                                      else "", **r))
    if s["min_cell"] > 1:
        lines.append("")
        lines.append("Cells with fewer than {} eligible games are in the JSON only.".format(
            s["min_cell"]))
    lines += ["", "## Freshness of usable quotes", "", "| Last seen before start | Units |",
              "| --- | ---: |"]
    for label, n in s["freshness"].items():
        lines.append("| {} | {} |".format(label, n))
    lines += ["", "## Same player, game and market graded two ways", "",
              "{} conflicts.".format(len(s["conflicting_actuals"]))]
    for c in s["conflicting_actuals"][:10]:
        lines.append("- {} {} game {}: {}".format(c["player_name"], c["market"], c["game_id"],
                                                  json.dumps(c["values"])))
    if s.get("log_checks"):
        agree = sum(1 for chk in s["log_checks"] for g in chk.get("games", []) if g["agrees"])
        disagree = sum(1 for chk in s["log_checks"] for g in chk.get("games", [])
                       if g["agrees"] is False)
        absent = sum(1 for chk in s["log_checks"] for g in chk.get("games", [])
                     if g["agrees"] is None)
        missing = sum(len(chk.get("played_in_window_without_usable_quote", []))
                      for chk in s["log_checks"])
        flips = sum(1 for chk in s["log_checks"] for g in chk.get("games", [])
                    if g.get("outcome_would_change"))
        unchartable = collections.Counter(chk["market"] for chk in s["log_checks"]
                                          if "error" in chk)
        checked = sum(1 for chk in s["log_checks"] if "games" in chk)
        lines += ["", "## Settled values against published game logs", "",
                  "Checked {} props from today's board, spread across leagues. {} games agree, "
                  "{} disagree ({} would change the over/under result), {} have no published "
                  "log. {} games the player played inside the window have no usable quote from "
                  "that provider.".format(checked, agree, disagree, flips, absent, missing)]
        for chk in s["log_checks"]:
            for g in chk.get("games", []):
                if g["agrees"] is False:
                    lines.append("- {} {} on {}: settled {}, log now says {} (line {}).".format(
                        chk["player_name"], chk["market"].replace("_", " "), g["date"],
                        g["settled"], g["logged"], g["recorded_line"]))
        if unchartable:
            lines.append("")
            lines.append("{} props could not be checked because the chart has no published log "
                         "for the market: {}.".format(
                             sum(unchartable.values()),
                             ", ".join("{} ({})".format(m, n) for m, n in
                                       unchartable.most_common())))
    if s.get("rotowire_archive"):
        lines += ["", "## RotoWire quotes against the archived relay payload", "",
                  "```", json.dumps(s["rotowire_archive"]["tally"], indent=1), "```"]
    lines += ["", "## Both views on today's board", "",
              "Provider fixed in advance: `{}`. Same past games in both views. A missing past "
              "quote is counted, never filled with today's line. {} props on today's board have "
              "at least {} usable past games.".format(
                  s["provider"], len(s["two_views"]), s["min_games"]), "",
              "| League | Player | Market | Today | Past usable / eligible | "
              "vs recorded line (O-U-P) | vs today's line (O-U-P) | Games where they differ |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for c in s["two_views"][:s["max_rows"]]:
        a, b = c["vs_recorded_line"], c["vs_today_line"]
        lines.append("| {} | {} | {} | {} | {}/{} | {}-{}-{} | {}-{}-{} | {} |".format(
            c["league"], c["player_name"], c["market"], c["today_line"], c["usable_past"],
            c["eligible_past"], a["over"], a["under"], a["push"], b["over"], b["under"],
            b["push"], c["games_where_views_differ"]))
    lines += ["", "## Clean enough to feature", "",
              "Every past game has a usable pregame quote and its settled value matches the "
              "published log.", ""]
    for c in s["featured"][:12]:
        a, b = c["vs_recorded_line"], c["vs_today_line"]
        games = ", ".join("{} vs {}".format(int(g["actual"]) if float(g["actual"]).is_integer()
                                            else g["actual"], g["recorded_line"])
                          for g in c["games"])
        lines.append("- **{} {} ({}), today {}:** over the recorded line {} of {}, over "
                     "today's line {} of {}. Games: {}.".format(
                         c["player_name"], c["market"].replace("_", " "), c["league"].upper(),
                         c["today_line"], a["over"], c["usable_past"], b["over"],
                         c["usable_past"], games))
    if not s["featured"]:
        lines.append("None passed every check.")
    lines += ["", "## What this audit could not check", ""]
    lines += ["- {}".format(g) for g in s["gaps"]]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--db", help="SQLite database (opened read-only)")
    src.add_argument("--api", help="Legendary Picks base URL, e.g. https://legendarypicks.xyz")
    ap.add_argument("--league", action="append", required=True)
    ap.add_argument("--from", dest="date_from", required=True)
    ap.add_argument("--to", dest="date_to", required=True)
    ap.add_argument("--today", help="slate day whose board is compared (both views)")
    ap.add_argument("--cache", help="--api only: directory for pulled slates")
    ap.add_argument("--logs", action="store_true", help="check settled values against logs")
    ap.add_argument("--logs-api", help="base URL for the log check (defaults to --api)")
    ap.add_argument("--logs-limit", type=int, default=60)
    ap.add_argument("--rotowire-archive", help="--db only: RotoWire archive directory")
    ap.add_argument("--provider", default="rotowire:draftkings-sb",
                    help="the one provider both views use, fixed in advance")
    ap.add_argument("--min-games", type=int, default=2)
    ap.add_argument("--min-cell", type=int, default=20)
    ap.add_argument("--max-rows", type=int, default=40)
    ap.add_argument("--now", help="audit clock (ISO); default is the current time")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    now = parse_ts(args.now) if args.now else dt.datetime.now(UTC)
    dates = date_range(args.date_from, args.date_to)
    if args.today and args.today not in dates:
        dates.append(args.today)
    if args.db:
        rows = load_db(args.db, args.league, min(dates), max(dates))
        if args.today:
            rows = [r for r in rows if r["game_date"] in dates]
    else:
        rows = load_api(args.api.rstrip("/"), args.league, dates, args.cache)
    units = audit_units(rows, now)

    freshness = collections.OrderedDict((label, 0) for _, label in AGE_BUCKETS)
    for u in units:
        if u["verdict"] in USABLE:
            freshness[age_bucket(u["age_minutes"])] += 1
    comparisons = two_views(units, args.min_games, args.provider)
    log_checks = []
    logs_base = args.logs_api or args.api
    if args.logs and logs_base:
        log_checks = check_against_logs(logs_base.rstrip("/"), comparisons, args.logs_limit)
    archive = None
    if args.rotowire_archive and args.db:
        archive = check_rotowire_archive(args.db, args.rotowire_archive, units)

    gaps = [
        "No first-seen time is stored: the ingest overwrites `captured_at` on every scrape, "
        "so a line last seen after the start may also have been offered before it, and we "
        "cannot prove it." + ("" if args.db else " (--db mode reads odds snapshots for a "
                              "first-seen bound.)"),
        "Bovada has no raw payload archive, so its recorded lines can only be checked for "
        "internal consistency, not against the provider's own capture.",
    ]
    if not archive:
        gaps.append("RotoWire quotes were not compared with the archived relay payload "
                    "(needs --db and --rotowire-archive on the server).")
    if args.logs and log_checks:
        gaps.append("The settled-value check against published logs covers the first {} props "
                    "on today's board, not every unit.".format(len(log_checks)))

    summary = {
        "generated": now.isoformat(), "source": args.db or args.api, "leagues": args.league,
        "from": args.date_from, "to": args.date_to, "today": args.today,
        "rows": len(rows), "units": len(units), "totals": verdict_totals(units),
        "provider_summary": provider_summary(units),
        "contamination": contamination(units), "coverage": coverage(units),
        "freshness": freshness, "conflicting_actuals": conflicting_actuals(rows),
        "two_views": comparisons, "log_checks": log_checks, "rotowire_archive": archive,
        "featured": featured_candidates(comparisons, log_checks, args.min_games),
        "gaps": gaps, "min_cell": args.min_cell, "max_rows": args.max_rows,
        "provider": args.provider, "min_games": args.min_games,
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1, default=str)
    with open(os.path.join(args.out, "units.jsonl"), "w") as fh:
        for u in units:
            fh.write(json.dumps(u, default=str) + "\n")
    with open(os.path.join(args.out, "REPORT.md"), "w") as fh:
        fh.write(render_markdown(summary))
    t = summary["totals"]
    print("{} rows, {} units. Usable {}/{} ({}).".format(
        len(rows), len(units), t["usable"], t["eligible"], _pct(t["usable"], t["eligible"])))
    print("Wrote {}".format(os.path.join(args.out, "REPORT.md")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
