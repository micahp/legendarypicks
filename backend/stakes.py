"""stakes.py — what each team is playing for in THIS game.

The context layer generate_game_story was starving without (the Brazil/Norway lesson: a
knockout match previewed by reciting group-stage point differentials, because group records
were the only facts the model had). Every line returned here is a mathematically certain,
data-derived fact — no speculation, so the story prompt's no-invention rule holds.

Fail-soft by contract: any error → [] and the story simply gets no stakes lines this pass.
"""
import datetime as dt
from collections import Counter
import warnings
from contextlib import closing

import espn_client as espn
import nba_standings_store
import team_codes

# Leagues with a stakes model. generate_game_story uses this to decide whether a cached
# pre-stakes story is final (league unsupported) or provisional (regenerate once, with stakes).
# NFL and NBA are listed. Their stakes are rarely certain, so most of their stories have no stakes lines. A cached
# NFL or NBA story with nothing new to say returns before any ESPN request: core_stories checks the
# database schedule and standings first.
SUPPORTED = {"wc", "mlb", "nfl", "nba"}

# `site.web.api`, NOT `site.api`: the latter is walled from this box and 403s every time.
# This pointed at the walled host and so `_mlb` raised on every call since it was written,
# which the fail-soft contract below turned into an empty list. Measured 2026-08-19 from the
# spend log: 2,607 requests in one day, 403 every one, and every MLB story generated with no
# stakes lines at all. The two hosts serve the identical path (261 KB, both leagues).
_MLB_STANDINGS = "https://site.web.api.espn.com/apis/v2/sports/baseball/mlb/standings?level=3"


def for_matchup(league, ab_a, ab_b, season=None):
    """-> list of stakes strings for the two teams (either order). Empty when the league has
    no stakes model yet or data is unavailable. `season` is the regular-season year; NFL needs
    it, and a postseason game passes None because the NFL model describes the regular season."""
    league = (league or "").lower()
    try:
        if league == "wc":
            return _wc(ab_a, ab_b)
        if league == "mlb":
            return _mlb(ab_a, ab_b)
        if league == "nfl":
            return _nfl(ab_a, ab_b, season)
        if league == "nba":
            return _nba(ab_a, ab_b, season)
    except Exception as e:
        # Still fail-soft: a story without stakes beats no story. But it is no longer
        # SILENT. The whole point of this module is that stories were starving without it,
        # so "returns nothing" and "is broken" must not look the same from outside.
        warnings.warn(f"stakes: {league} lookup failed, story gets no stakes lines: {e!r}",
                      stacklevel=2)
        return []
    return []


def _ord(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ── World Cup ────────────────────────────────────────────────────────────────────────────
# 2026 format: 12 groups, top 2 advance plus best third-placed teams — so "eliminated" is
# only certain in extreme cases; we assert only what the table makes certain (clinched
# top-2) and otherwise state position/points plainly.

def _wc(ab_a, ab_b):
    groups = espn.group_standings("wc")
    if not groups:
        return []
    lines = []
    complete = all(r["played"] >= 3 for g in groups for r in g["rows"]) if groups else False
    for ab in (ab_a, ab_b):
        for g in groups:
            for r in g["rows"]:
                if r["abbrev"] != ab:
                    continue
                if complete:
                    lines.append(
                        f"{r['name']} reached the knockouts finishing {_ord(r['rank'])} in "
                        f"{g['group']} ({r['wins']}-{r['draws']}-{r['losses']}, {r['points']} pts, "
                        f"{'+' if r['gd'] >= 0 else ''}{r['gd']} GD).")
                else:
                    lines.append(_wc_group_scenario(g, r))
    if complete and lines:
        lines.append("This is a knockout match: single elimination — the loser goes home.")
    return lines


def _wc_group_scenario(g, r):
    rows = g["rows"]
    remaining = lambda x: max(0, 3 - x["played"])
    others = [x for x in rows if x["abbrev"] != r["abbrev"]]
    # Clinched top-2: at most one other team can still reach a points total above ours.
    can_finish_above = sum(1 for x in others if x["points"] + 3 * remaining(x) > r["points"])
    if can_finish_above <= 1 and remaining(r) >= 0:
        return (f"{r['name']} have clinched a top-2 finish in {g['group']} "
                f"({r['points']} pts with {remaining(r)} to play).")
    return (f"{r['name']} sit {_ord(r['rank'])} in {g['group']} with {r['points']} pts and "
            f"{remaining(r)} group game(s) left — top 2 advance (plus best thirds).")


# ── MLB ──────────────────────────────────────────────────────────────────────────────────

def _mlb(ab_a, ab_b):
    d = espn._get(_MLB_STANDINGS, ttl=900)
    want = {ab_a, ab_b}
    lines = []
    for lg in d.get("children", []):
        for div in lg.get("children", []) or []:
            entries = div.get("standings", {}).get("entries", [])
            div_name = (div.get("name") or "").replace("American League", "AL").replace(
                "National League", "NL")
            for i, e in enumerate(entries):
                ab = (e.get("team") or {}).get("abbreviation")
                if ab not in want:
                    continue
                stats = {s.get("type"): s.get("displayValue") for s in e.get("stats", [])}
                gb = stats.get("gamesbehind", "-")
                seed = stats.get("playoffseed")
                seed_txt = ""
                if seed and seed.isdigit():
                    s_n = int(seed)
                    seed_txt = (f"; current playoff seed {s_n}" if s_n <= 6
                                else "; currently outside the playoff picture")
                if gb in ("-", "0"):
                    lines.append(f"{ab} lead the {div_name}{seed_txt}.")
                else:
                    lines.append(f"{ab} are {_ord(i + 1)} in the {div_name}, {gb} games back{seed_txt}.")
    return lines


# ── NFL ──────────────────────────────────────────────────────────────────────────────────
# Certain facts only, from the published schedule (nfl_schedule, nflverse) and the division
# map (nfl_teams). Seven seeds per conference: four division winners, then three wild cards,
# the best teams that did not win their division. Every claim is a strict inequality between
# what a team has already won and the most another team can still reach, so no tiebreaker can
# reverse it. A tie is half a win.

def _nfl(ab_a, ab_b, season):
    if season is None:
        return []
    games, teams = _nfl_season(season)
    today = str(espn._ny_date(dt.datetime.now(dt.timezone.utc)))
    if _nfl_behind(games, today, season):
        return []
    lo, hi = _nfl_bounds(games, teams)
    lines = (_nfl_stake(team_codes.normalize("nfl", ab), teams, lo, hi) for ab in (ab_a, ab_b))
    return [line for line in lines if line]


def _nfl_season(season):
    """-> (games, teams) for a regular season."""
    from _core import _db
    with closing(_db()) as con:
        games = [dict(r) for r in con.execute(
            "SELECT home_team, away_team, home_score, away_score, gameday, gametime FROM nfl_schedule "
            "WHERE season=? AND game_type='REG'", (season,)).fetchall()]
        teams = {r["team"]: dict(r) for r in con.execute(
            "SELECT team, conference, division, team_name FROM nfl_teams WHERE season=?",
            (season,)).fetchall()}
    return games, teams


def _nfl_behind(games, day, season):
    """True when a game before `day` has no score. A schedule that has not caught up with the
    calendar makes every "games left" count wrong, so nothing is stated from it."""
    behind = [g for g in games if not _nfl_scored(g) and g["gameday"] < day]
    if behind:
        warnings.warn(f"stakes: nfl {season} schedule has {len(behind)} past game(s) with no "
                      f"score, no NFL stakes this pass", stacklevel=2)
    return bool(behind)


# A game that kicked off this much earlier had ended before the later one did.
_NFL_GAME_MINUTES = 180
# Points move in halves, so this turns "certain to finish ahead" into "ahead or level".
_NFL_TIE_SLACK = 0.25
_NFL_ALREADY = "This was already true before this game ended, so this result did not cause it."


def _nfl_kickoff(game):
    """-> minutes after midnight, or None when the schedule has no time."""
    try:
        hours, minutes = game["gametime"].split(":")[:2]
        return int(hours) * 60 + int(minutes)
    except (AttributeError, ValueError):
        return None


def for_nfl_recap(home, away, gameday, season, scores=None):
    """-> the stakes lines for a finished NFL game, each saying whether this result caused it.

    A standings line alone is true after the game whether or not the game did anything:
    401873154 was written up as "clinching the AFC South", which Jacksonville had done a week
    earlier. So each line is checked against the table without this game, and no cause is given
    when the order of the results or a tiebreaker leaves it open. Later days are read as
    unplayed, so a recap written late describes the day of the game. `scores` is this game's
    final by team code: the schedule gets its score hours after the recap is written."""
    try:
        if season is None:
            return []
        games, teams = _nfl_season(season)
        if _nfl_behind(games, gameday, season):
            return []
        home, away = (team_codes.normalize("nfl", ab) for ab in (home, away))
        own = [g for g in games if (g["home_team"], g["away_team"], g["gameday"]) == (home, away, gameday)]
        final = {team_codes.normalize("nfl", ab): v for ab, v in (scores or {}).items()}
        if len(own) == 1 and final and any(
                own[0][side + "_score"] is not None and own[0][side + "_score"] != final.get(code)
                for side, code in (("home", home), ("away", away))):
            return []  # never describe a different result from the verified final
        if len(own) == 1 and not _nfl_scored(own[0]):
            own[0].update(home_score=final.get(home), away_score=final.get(away))
        if len(own) != 1 or not _nfl_scored(own[0]):
            warnings.warn(f"stakes: nfl {away} at {home} on {gameday} has no final in the schedule, "
                          f"recap gets no stakes lines", stacklevel=2)
            return []

        def line(team, counts, slack=0):
            played = [g if counts(g) else {**g, "home_score": None, "away_score": None} for g in games]
            lo, hi = _nfl_bounds(played, teams)
            champion = None if slack else _forced_division(team, played, teams, lo, hi, season)
            return _nfl_stake(team, teams, lo, hi, slack=slack, champion=champion,
                              recap=True)

        def ended_first(g):
            return g["gameday"] < gameday or (g["gameday"] == gameday and g is not own[0]
                                              and _nfl_kickoff(own[0]) - _nfl_kickoff(g) >= _NFL_GAME_MINUTES)
        same_day = [g for g in games if g["gameday"] == gameday]
        # `and` stops here when a time is missing: ended_first needs every kickoff.
        order_known = (all(_nfl_kickoff(g) is not None for g in same_day)
                       and all(_nfl_scored(g) for g in same_day if ended_first(g)))
        out = []
        for team in (home, away):
            now = line(team, lambda g: g["gameday"] <= gameday)
            if not now:
                continue
            why = "It is not known which result settled this, so do not say that this game did."
            if line(team, lambda g: g["gameday"] < gameday) == now:
                why = _NFL_ALREADY
            elif order_known:
                alone = line(team, lambda g: ended_first(g) or g is own[0]) == now
                without = line(team, lambda g: g["gameday"] <= gameday and g is not own[0]) == now
                # An unresolved tie may have settled the race earlier. Never infer causation
                # from the first strictly positive standings gap.
                maybe = line(team, ended_first, slack=_NFL_TIE_SLACK)
                if line(team, ended_first) == now:
                    why = _NFL_ALREADY
                elif maybe == now or (maybe or "").endswith("eliminated from the playoffs."):
                    pass
                elif alone and not without:
                    why = "This result settled it."
                elif without and not alone:
                    why = "Other results that day settled this, not this game."
                elif not without:
                    why = "This result settled it together with other results that day."
            out.append(f"{now} {why}")
        return out
    except Exception as e:
        warnings.warn(f"stakes: nfl recap lookup failed, story gets no stakes lines: {e!r}", stacklevel=2)
        return []


def _nfl_scored(game):
    return game["home_score"] is not None and game["away_score"] is not None


def _nfl_bounds(games, teams):
    """-> (lo, hi): per team, the points it already has and the most it can still reach.
    A win is one point, a tie half a point; an unplayed game is worth up to one point."""
    lo = {t: 0.0 for t in teams}
    hi = {t: 0.0 for t in teams}
    for g in games:
        if not _nfl_scored(g):
            for team in (g["home_team"], g["away_team"]):
                hi[team] += 1
            continue
        home, away = g["home_score"], g["away_score"]
        for team, mine, theirs in ((g["home_team"], home, away), (g["away_team"], away, home)):
            points = 1.0 if mine > theirs else 0.5 if mine == theirs else 0.0
            lo[team] += points
            hi[team] += points
    return lo, hi


def _forced_division(team, games, teams, lo, hi, season):
    """Can the only possible two-team tie still be won by the challenger?

    When a leader's floor equals the sole challenger's ceiling, a tie requires
    every remaining leader game to be a loss and every challenger game a win.
    Only those outcomes are forced. Never use made-up margins, other teams'
    future results, or the seeding simulation's coin toss to publish a clinch.
    """
    members = [t for t in teams if teams[t]["division"] == teams[team]["division"]]
    if len(members) != 4:
        return None
    leader = max(members, key=lambda t: (lo[t], -hi[t]))
    contenders = [t for t in members if t != leader and hi[t] >= lo[leader]]
    if len(contenders) != 1 or hi[contenders[0]] != lo[leader]:
        return None
    rival = contenders[0]
    if team not in (leader, rival):
        return None
    expected = 17 if int(season) >= 2021 else 16
    counts = Counter(t for g in games for t in (g["home_team"], g["away_team"]))
    if any(counts[t] != expected for t in members):
        return None

    import nfl_seeding
    import nfl_standings
    results = []
    for g in games:
        h, a = g["home_team"], g["away_team"]
        if not {leader, rival}.intersection((h, a)):
            continue
        if _nfl_scored(g):
            hs, away_score = g["home_score"], g["away_score"]
        else:
            home_wins = h == rival or a == leader
            hs, away_score = int(home_wins), int(not home_wins)
        results.append((0, h, a, hs, away_score))
    table = nfl_standings.build({t: (v["conference"], v["division"]) for t, v in teams.items()}, results)
    group = [table[leader], table[rival]]
    # The first four division rules depend solely on these clubs' W/L/T.
    # Strength of victory and subsequent criteria can still change elsewhere.
    for _, step in nfl_seeding.DIVISION_STEPS[:4]:
        values = step(group, table)
        if not values or None in values.values():
            return None
        if values[leader] != values[rival]:
            if values[leader] > values[rival]:
                return leader
            return rival if lo[rival] == hi[leader] else None
    return None


def _nfl_stake(team, teams, lo, hi, slack=0, *, champion=None, recap=False):
    """-> one certain stake line for `team`, or None while the standings leave it open. With `slack`
    the line is only possible: a tie on points counts as settled."""
    me = teams[team]
    name = me["team_name"] or team
    div = me["division"]
    rivals = [t for t in teams if t != team and teams[t]["division"] == div]
    if champion == team or all(lo[team] + slack > hi[r] for r in rivals):
        return f"{name} have clinched the {div} and a playoff spot."
    if not champion and not any(lo[r] + slack > hi[team] for r in rivals):
        return None
    # No division title is possible now. Out of the playoffs if three teams are certain to
    # finish ahead of this one and certain not to win their own division: those three take the
    # wild cards before it can.
    def sure_non_winner(o):
        return any(lo[p] + slack > hi[o] for p in teams
                   if p != o and teams[p]["division"] == teams[o]["division"])
    ahead = [o for o in teams
             if o != team and teams[o]["conference"] == me["conference"]
             and lo[o] + slack > hi[team] and sure_non_winner(o)]
    # Two clubs already ahead in a division guarantee at least one nonchampion
    # ahead, even when we cannot say which of them will win that division.
    guaranteed = len(ahead)
    if recap:
        higher = Counter(v["division"] for o, v in teams.items() if o != team
                         and v["conference"] == me["conference"] and lo[o] + slack > hi[team])
        guaranteed = max(guaranteed, sum(n - 1 for n in higher.values()))
    if guaranteed >= 3:
        return f"{name} are eliminated from the playoffs."
    return f"{name} can no longer win the {div}."


# ── NBA ──────────────────────────────────────────────────────────────────────────────────
# Certain facts only, from the regular-season schedule through nba_standings_store. Six clubs per conference go straight
# to the playoffs, seven to ten play in, and eleven and below are out. One fact is stated, and it needs no seeding rule,
# which the sources disagree on: a club that cannot win its division is not a division winner under any rule, so it is
# seeded by record, and a division winner only ever moves up. So a club with ten conference clubs certain to finish ahead
# of it, and no division title left, is out of both the playoffs and the play-in.

def _nba(ab_a, ab_b, season):
    if season is None:
        return []
    from _core import _db
    with closing(_db()) as con:
        table = nba_standings_store.read_standings(con, season=season)
        teams = nba_standings_store.load_teams(con, season)
        games = [dict(r) for r in con.execute(
            "SELECT home_team, away_team, home_score, away_score, game_date FROM nba_schedule "
            f"WHERE season=? AND season_type='REG' AND {nba_standings_store.NOT_KNOCKOUT_SQL}",
            (season,)).fetchall()]
    if table is None:
        return []
    # The same gate as NFL: a past game with no score means the schedule is behind, and every "games left" count is wrong.
    today = str(espn._ny_date(dt.datetime.now(dt.timezone.utc)))
    behind = [g for g in games if not _scored(g) and g["game_date"] < today]
    if behind:
        warnings.warn(f"stakes: nba {season} schedule has {len(behind)} past game(s) with no score, "
                      f"no NBA stakes this pass", stacklevel=2)
        return []
    lo, hi = _nba_bounds(games, teams)
    lines = (_nba_stake(team_codes.normalize("nba", ab), teams, lo, hi) for ab in (ab_a, ab_b))
    return [line for line in lines if line]


def _scored(game):
    return game["home_score"] is not None and game["away_score"] is not None


def _nba_bounds(games, teams):
    """-> (lo, hi): per club, the wins it already has and the most it can still reach. A win is one point; an
    unplayed game is worth up to one. NBA games cannot tie, and read_standings has already refused any that did."""
    lo = {t: 0 for t in teams}
    hi = {t: 0 for t in teams}
    for g in games:
        if not _scored(g):
            for team in (g["home_team"], g["away_team"]):
                hi[team] += 1
            continue
        winner = g["home_team"] if g["home_score"] > g["away_score"] else g["away_team"]
        lo[winner] += 1
        hi[winner] += 1
    return lo, hi


def _nba_stake(team, teams, lo, hi):
    """-> one certain stake line for `team`, or None while the standings leave it open."""
    me = teams[team]
    rivals = [t for t in teams if t != team and teams[t]["division"] == me["division"]]
    if not any(lo[r] > hi[team] for r in rivals):
        return None  # still able to win the division, so a division-seeding rule could still lift it
    ahead = [o for o in teams
             if o != team and teams[o]["conference"] == me["conference"] and lo[o] > hi[team]]
    if len(ahead) >= 10:
        return f"{me['name']} are eliminated from the playoffs and the play-in."
    return None
