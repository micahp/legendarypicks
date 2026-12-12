"""Independent ESPN-style point baseline; no provider predictions or market inputs.
Uses Spec B historical estimators, a frozen explicit slate/roster and shared team
opportunity allocations. This is a research export, not a published forecast.
"""
import argparse
import datetime as dt
import hashlib
import itertools
import json
import math
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

import nfl_player_projection_v2 as eng

VERSION = "opportunity-fantasy-v1"
P_PLAY = {"available": 1.0, "questionable": 0.682, "doubtful": 0.0, "out": 0.0}
POSITIONS = ("QB", "RB", "WR", "TE")
CORE = ("targets", "rec", "rec_yds", "rec_td", "carries", "rush_yds",
        "rush_td", "att", "cmp", "pass_yds", "pass_td")
SCORE_FIELDS = ("rec", "rec_yds", "rec_td", "rush_yds", "rush_td",
                "pass_yds", "pass_td", "intc", "fum_lost")
MAX_QUESTIONABLE = 10


def timestamp(value):
    result = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamps must have UTC offset")
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class Row(eng.Row):
    __slots__ = ("intc", "fum_lost", "opps")

    def __init__(self, pid, season, week, team, opp, gid, pos, stats):
        # ingest_nfl_weekly_stats intentionally omits inactive phase blocks.
        # Targets/carries are always emitted when published; a partially
        # populated active block is unknown, not a measured zero.
        stats = dict(stats)
        for opportunity, fields in (
                ("att", ("att", "cmp", "pass_yds", "pass_td", "intc")),
                ("carries", ("rush_yds", "rush_td")),
                ("targets", ("rec", "rec_yds", "rec_td"))):
            if opportunity != "att" and not numeric(stats.get(opportunity)):
                raise ValueError(f"missing opportunity count: {gid}/{pid}/{opportunity}")
            if opportunity == "att" and not any(k in stats for k in fields):
                if stats.get("sacks_taken", 0) or stats.get("dropbacks", 0):
                    raise ValueError(f"missing active passing block: {gid}/{pid}")
                stats.update(dict.fromkeys(fields, 0))
            elif opportunity != "att" and stats[opportunity] == 0 and not any(k in stats for k in fields):
                stats.update(dict.fromkeys(fields, 0))
        if any(not numeric(stats.get(k)) for k in CORE):
            raise ValueError(f"incomplete active core stats: {gid}/{pid}")
        for k in ("targets", "rec", "rec_td", "carries", "rush_td", "att", "cmp", "pass_td"):
            if stats[k] < 0 or stats[k] != int(stats[k]):
                raise ValueError(f"invalid historical count: {gid}/{pid}/{k}")
        if not (stats["rec"] <= stats["targets"]
                and stats["rush_td"] <= stats["carries"]
                and stats["pass_td"] <= stats["cmp"] <= stats["att"]):
            raise ValueError(f"inconsistent historical counts: {gid}/{pid}")
        super().__init__(pid, season, week, team, opp, gid, pos, stats)
        self.intc = stats.get("intc")
        self.fum_lost = stats.get("fum_lost")
        self.opps = self.att + self.car + self.tgt


def load_history(con, season, week):
    """Read only earlier weeks and previous REG season. No target-week actuals.
    Current DB positions are an identity limitation; retrospective only until
    historical source provenance and position snapshots are independently verified.
    """
    schedules = {gid: (s, w, a, h) for gid, s, w, a, h in con.execute(
        "SELECT game_id, season, week, away_team, home_team FROM nfl_schedule "
        "WHERE game_type='REG' AND (season=? OR (season=? AND week<?))",
        (season - 1, season, week))}
    rows, seen, evidence = [], set(), []
    query = """SELECT l.player_id,l.team,l.game_id,p.position,l.stats
               FROM player_game_logs l JOIN players p ON p.id=l.player_id
               WHERE l.league='nfl' AND p.league='nfl' AND l.source='nflverse_weekly'
               AND l.season IN (?,?) ORDER BY l.game_id,l.player_id"""
    for pid, team, gid, pos, raw in con.execute(query, (season - 1, season)):
        if gid not in schedules or pos not in (*POSITIONS, "FB"):
            continue
        s, w, away, home = schedules[gid]
        if team not in (away, home) or (gid, pid) in seen:
            raise ValueError(f"unresolved/duplicate historical player: {gid}/{pid}")
        seen.add((gid, pid))
        stats = json.loads(raw)
        rows.append(Row(pid, s, w, team, home if team == away else away, gid,
                        "RB" if pos == "FB" else pos, stats))
        evidence.append([pid, team, gid, pos, stats])
    if not rows:
        raise ValueError("no eligible historical rows")
    return eng.History(rows, {}), digest(evidence)


def validate_slate(slate):
    season, week = slate["season"], slate["week"]
    if type(season) is not int or type(week) is not int or not 1 <= week <= 18:
        raise ValueError("expected regular-season week 1–18")
    as_of = timestamp(slate["as_of"])
    if not slate["games"]:
        raise ValueError("empty slate")
    seen_games, seen_players, seen_teams = set(), set(), set()
    for g in slate["games"]:
        gid, away, home = g["game_id"], g["away"], g["home"]
        if gid in seen_games or away == home or {away, home} & seen_teams:
            raise ValueError("duplicate game/team")
        seen_games.add(gid)
        seen_teams.update((away, home))
        if as_of >= timestamp(g["kickoff"]):
            raise ValueError(f"snapshot at/after kickoff: {gid}")
        if set(g["rosters"]) != {away, home}:
            raise ValueError(f"missing team roster: {gid}")
        for team, roster in g["rosters"].items():
            if not roster:
                raise ValueError(f"empty roster: {team}")
            for p in roster:
                pid = p["player_id"]
                if type(pid) is not int or pid in seen_players:
                    raise ValueError("duplicate or invalid player identity")
                seen_players.add(pid)
                if p["position"] not in POSITIONS or p["availability"] not in P_PLAY:
                    raise ValueError(f"unknown position/availability: {pid}")
            qb_ranks = [p.get("depth_rank") for p in roster if p["position"] == "QB"]
            if not qb_ranks or any(type(n) is not int or n < 1 for n in qb_ranks) or len(set(qb_ranks)) != len(qb_ranks):
                raise ValueError(f"missing/ambiguous QB depth order: {team}")
            if sum(p["availability"] == "questionable" for p in roster) > MAX_QUESTIONABLE:
                raise ValueError(f"too many uncertain players for exact baseline: {team}")


def allocate(roster, weights, volume, reserve):
    """Exact independent pregame availability mixture, with conserved opportunity.
    The residual is explicit; if nobody can take opportunities, all are residual.
    Returns unconditional player means and unattributed team mean.
    """
    if not numeric(volume) or volume < 0 or not 0 <= reserve <= 1:
        raise ValueError("invalid team opportunity")
    ids = [p["player_id"] for p in roster]
    means = dict.fromkeys(ids, 0.0)
    definite = [p["player_id"] for p in roster if P_PLAY[p["availability"]] == 1]
    uncertain = [p["player_id"] for p in roster if p["availability"] == "questionable"]
    qb_ranks = {p["player_id"]: p["depth_rank"] for p in roster if p.get("position") == "QB"}
    residual = 0.0
    for bits in itertools.product((0, 1), repeat=len(uncertain)):
        prob = math.prod(P_PLAY["questionable"] if b else 1-P_PLAY["questionable"] for b in bits)
        active = definite + [pid for pid, bit in zip(uncertain, bits) if bit]
        # Only the highest depth-ranked available QB is the expected passer.
        # Do not allocate every healthy reserve QB a starter-like workload.
        qbs = [pid for pid in active if pid in qb_ranks]
        if qbs:
            starter = min(qbs, key=lambda pid: qb_ranks[pid])
            active = [pid for pid in active if pid not in qb_ranks or pid == starter]
        total = sum(weights.get(pid, 0.0) for pid in active)
        if total <= 0:
            residual += prob * volume
            continue
        residual += prob * volume * reserve
        for pid in active:
            means[pid] += prob * volume * (1-reserve) * weights.get(pid, 0.0) / total
    if not math.isclose(sum(means.values()) + residual, volume, abs_tol=1e-8):
        raise RuntimeError("opportunity budget failed")
    return means, residual


def turnover_rate(hist, season, pid, pos, stat, opp, strength):
    # Explicitly missing turnover fields do not become zero. Regress observed
    # rates to position rates; no observed positional support => unknown.
    pool = [r for r in hist.rows if r.pos == pos and numeric(getattr(r, stat))
            and 0 <= getattr(r, stat) <= getattr(r, opp)]
    den = sum(getattr(r, opp) for r in pool)
    if den <= 0:
        return None
    prior = sum(getattr(r, stat) for r in pool) / den
    own = [r for r in pool if r.pid == pid]
    return (sum(getattr(r, stat) for r in own) + strength * prior) / (
        sum(getattr(r, opp) for r in own) + strength)


def fantasy(stats, reception_points=1.0):
    if any(stats.get(k) is None for k in SCORE_FIELDS):
        return None
    return (stats["rec"] * reception_points + (stats["rec_yds"] + stats["rush_yds"]) / 10
            + 6 * (stats["rec_td"] + stats["rush_td"]) + stats["pass_yds"] / 25
            + 4 * stats["pass_td"] - 2 * (stats["intc"] + stats["fum_lost"]))


def project_team(hist, season, week, team, opp, roster):
    roster = sorted(roster, key=lambda p: p["player_id"])
    budgets, residuals, allocations = {}, {}, {}
    for col in ("tgt", "car", "att"):
        k = eng.QB_DEFAULTS["K_T_ATT"] if col == "att" else eng.DEFAULTS["K_T"]
        volume = hist.team_volume(season, team, opp, week, col, k)
        if volume is None:
            raise ValueError(f"no earlier team volume support: {team}/{col}")
        weights = {}
        for p in roster:
            pid, pos = p["player_id"], p["position"]
            weights[pid] = ((1.0 if pos == "QB" else 0.0) if col == "att" else
                            max(0.0, hist.raw_share(season, pid, pos, week, col, eng.DEFAULTS, None)[0]))
        alloc, residual = allocate(roster, weights, volume, 0.0 if col == "att" else eng.DEFAULTS["OTHER"])
        budgets[col], residuals[col], allocations[col] = volume, residual, alloc
    players = []
    for p in roster:
        pid, pos = p["player_id"], p["position"]
        stats = {col: allocations[col][pid] for col in allocations}
        for opp_col, pairs in (eng.RECEIVING, eng.RUSHING):
            for stat, name in pairs:
                stats[name] = stats[opp_col] * hist.eff(season, week, pid, pos, opp_col, stat,
                                                        eng.DEFAULTS[eng._EFF_K[name]], None)
        for stat, k in eng.PASSING[1]:
            stats[stat] = stats["att"] * hist.eff(season, week, pid, pos, "att", stat,
                                                  eng.QB_DEFAULTS[k], None)
        # Touchdowns cannot exceed catches/completions/carries in the point line.
        for td, opportunity in (("rec_td", "rec"), ("rush_td", "car"), ("pass_td", "cmp")):
            stats[td] = min(stats[td], stats[opportunity])
        for stat, opp_col, volume, strength in (
                ("intc", "att", stats["att"], 320.0),
                ("fum_lost", "opps", stats["att"] + stats["car"] + stats["tgt"], 160.0)):
            rate = turnover_rate(hist, season, pid, pos, stat, opp_col, strength)
            stats[stat] = 0.0 if volume == 0 else (None if rate is None else volume * rate)
        players.append({"player_id": pid, "name": p.get("name"), "team": team, "position": pos,
                        "availability": p["availability"], "p_available": P_PLAY[p["availability"]],
                        "prior_games": sum(r.week < week for r in hist.by_player.get((season, pid), [])),
                        "stats": stats})
    return players, {"team": team, "volume": budgets, "unallocated": residuals}


def rank(players, league_size, reception_points):
    for p in players:
        p["fantasy_points"] = fantasy(p["stats"], reception_points)
        p["position_rank"] = p["position_tier"] = p["flex_rank"] = None
    eligible = [p for p in players if p["fantasy_points"] is not None and p["p_available"] > 0]
    ordered = sorted(eligible, key=lambda p: (-p["fantasy_points"], p["player_id"]))
    for pos in POSITIONS:
        for i, p in enumerate((p for p in ordered if p["position"] == pos), 1):
            p["position_rank"] = i
            p["position_tier"] = f"{pos}{(i-1)//league_size+1}"
    for i, p in enumerate((p for p in ordered if p["position"] in ("RB", "WR", "TE")), 1):
        p["flex_rank"] = i


def forecast(con, slate, league_size=12, reception_points=1.0, *, loaded_history=None):
    validate_slate(slate)
    if type(league_size) is not int or league_size < 1 or reception_points not in (0, 0.5, 1):
        raise ValueError("unsupported fantasy format")
    season, week = slate["season"], slate["week"]
    hist, history_hash = loaded_history if loaded_history is not None else load_history(con, season, week)
    players, budgets = [], []
    for g in sorted(slate["games"], key=lambda g: g["game_id"]):
        found = con.execute("SELECT away_team,home_team,season,week,gameday,gametime FROM nfl_schedule WHERE game_id=? "
                            "AND game_type='REG'", (g["game_id"],)).fetchone()
        if found is None or tuple(found[:4]) != (g["away"], g["home"], season, week):
            raise ValueError(f"schedule mismatch: {g['game_id']}")
        if not found[4] or not found[5]:
            raise ValueError(f"missing scheduled kickoff: {g['game_id']}")
        kickoff = dt.datetime.strptime(f"{found[4]} {found[5]}", "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo("America/New_York"))
        if timestamp(g["kickoff"]) != kickoff:
            raise ValueError(f"snapshot kickoff differs from schedule: {g['game_id']}")
        for team, opp in ((g["away"], g["home"]), (g["home"], g["away"])):
            rows, budget = project_team(hist, season, week, team, opp, g["rosters"][team])
            for p in rows:
                p["game_id"] = g["game_id"]
            players.extend(rows)
            budgets.append(budget)
    rank(players, league_size, reception_points)
    return {"model_version": VERSION, "season": season, "week": week, "as_of": slate["as_of"],
            "source_status": slate.get("source_status", "retrospective_or_unverified"),
            "snapshot_sha256": digest(slate), "input_sources": slate.get("sources", {}),
            "history_extract_sha256": history_hash, "conditional_on_playing": False,
            "league_size": league_size, "reception_points": reception_points,
            "limitations": ["explicit roster coverage not certified", "independent injury availability; available is not guaranteed to play",
                            "historical position mapping not as-of certified", "no in-game injury model",
                            "no goal-line/route role model yet", "no calibrated distributions or prop probabilities",
                            "no special teams or two-point scoring", "non-QB passing omitted",
                            "independent passing/receiving efficiency; no joint game score"],
            "rank_scope": "supplied eligible slate only",
            "coverage": {"roster_players": len(players),
                         "ranked_players": sum(p["position_rank"] is not None for p in players),
                         "unscored_players": sum(p["fantasy_points"] is None for p in players)},
            "players": players, "team_opportunity": budgets}


def slate_from_lp_snapshots(con, paths):
    """Adapt existing sealed LP runner snapshots, without fetching roster/news.
    Use the existing validator, not a second checksum or roster resolution.
    All games must be from one common pregame capture.
    """
    scripts = Path(__file__).resolve().parents[1] / "scripts" / "nfl_sequence"
    sys.path.insert(0, str(scripts))
    from pregame_snapshot import load_frozen_snapshot
    ids = {}
    for pid, gsis in con.execute("SELECT id,nfl_gsis_id FROM players WHERE league='nfl' AND nfl_gsis_id IS NOT NULL"):
        if gsis in ids:
            raise ValueError(f"ambiguous LP GSIS identity: {gsis}")
        ids[gsis] = pid
    slate = None
    for path in paths:
        snap = load_frozen_snapshot(str(path))
        sched, as_of = snap["schedule"], snap["as_of"]
        key = (sched["season"], sched["week"], as_of)
        if sched["game_type"] != "REG":
            raise ValueError("non-regular-season snapshot")
        if slate is None:
            slate = {"season": key[0], "week": key[1], "as_of": key[2], "games": []}
        elif (slate["season"], slate["week"], slate["as_of"]) != key:
            raise ValueError("snapshots must share season, week and capture cutoff")
        resolved = snap.get("roster_resolution")
        if not resolved or resolved.get("matchup_blocks"):
            raise ValueError("missing or blocked sealed roster resolution")
        game = {"game_id": sched["game_id"], "away": sched["away_team"], "home": sched["home_team"],
                "kickoff": sched["scheduled_kickoff_utc"], "source_snapshot_sha256": snap["snapshot_sha256"],
                "rosters": {}}
        for side in ("away", "home"):
            team, rows = game[side], {}
            team_resolution = resolved[side]
            if team_resolution["team"] != team:
                raise ValueError("resolved roster team mismatch")
            for p in team_resolution["players"]:
                pos = "RB" if p["pos"] == "FB" else p["pos"]
                if pos not in POSITIONS or not p["official_eligible"]:
                    continue
                gsis = p["gsis_id"]
                if gsis not in ids:
                    raise ValueError(f"missing LP player identity: {gsis}")
                flags = set(p["flags"])
                avail = ("doubtful" if "game_status_doubtful" in flags else
                         "questionable" if "game_status_questionable" in flags else "available")
                record = {"player_id": ids[gsis], "position": pos, "availability": avail,
                          "depth_rank": p["depth_rank"], "source_flags": sorted(flags)}
                if gsis in rows and rows[gsis] != record:
                    raise ValueError(f"ambiguous skill-player roster role: {gsis}")
                rows[gsis] = record
            qbs = [p for p in rows.values() if p["position"] == "QB"]
            if len(qbs) == 1 and qbs[0]["depth_rank"] is None:
                qbs[0]["depth_rank"] = 1
            game["rosters"][team] = list(rows.values())
        slate["games"].append(game)
    if slate is None:
        raise ValueError("no LP snapshots")
    validate_slate(slate)
    return slate


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", required=True)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", help="explicit frozen slate manifest")
    source.add_argument("--lp-snapshot", nargs="+", help="existing sealed LP matchup snapshots")
    ap.add_argument("--output", required=True)
    ap.add_argument("--league-size", type=int, default=12)
    ap.add_argument("--reception-points", type=float, choices=(0, .5, 1), default=1)
    args = ap.parse_args()
    with sqlite3.connect(Path(args.db).resolve().as_uri() + "?mode=ro", uri=True) as con:
        slate = (json.loads(Path(args.snapshot).read_text()) if args.snapshot else
                 slate_from_lp_snapshots(con, args.lp_snapshot))
        result = forecast(con, slate, args.league_size, args.reception_points)
    with Path(args.output).open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
