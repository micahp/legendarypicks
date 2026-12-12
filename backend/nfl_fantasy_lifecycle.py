"""Schedule and immutable game-forecast lifecycle for weekly fantasy rankings."""
import datetime as dt
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
MAX_INPUT_AGE = dt.timedelta(hours=24)


def utcnow():
    return dt.datetime.now(UTC)


def instant(value):
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("offset-aware timestamp required")
    return stamp.astimezone(UTC)


def kickoff(day, time):
    if not day or not time:
        raise ValueError("missing scheduled kickoff")
    return dt.datetime.strptime(f"{day} {time}", "%Y-%m-%d %H:%M").replace(
        tzinfo=ZoneInfo("America/New_York")).astimezone(UTC)


def week_games(con, season, week):
    games = {}
    for gid, day, time, home, away in con.execute(
            "SELECT game_id,gameday,gametime,home_score,away_score FROM nfl_schedule "
            "WHERE season=? AND week=? AND game_type='REG'", (season, week)):
        if gid in games:
            raise ValueError(f"duplicate scheduled game: {gid}")
        games[gid] = (kickoff(day, time), home is not None or away is not None)
    return games


def upcoming_scope(con, season=None, week=None, *, now=None):
    if season is not None and week is not None:
        return season, week
    now = now or utcnow()
    filters = ["game_type='REG'", "home_score IS NULL", "away_score IS NULL",
               "gameday>=?"]
    args = [now.astimezone(ZoneInfo("America/New_York")).date().isoformat()]
    if season is not None:
        filters.append("season=?")
        args.append(season)
    if week is not None:
        filters.append("week=?")
        args.append(week)
    candidates = []
    for s, w, day, time in con.execute(
            "SELECT season,week,gameday,gametime FROM nfl_schedule WHERE " +
            " AND ".join(filters), args):
        if not day or not time:
            continue
        start = kickoff(day, time)
        if start > now:
            candidates.append((start, s, w))
    return min(candidates)[1:] if candidates else (season, None)


def open_games(games, now):
    return {gid for gid, (start, scored) in games.items() if start > now and not scored}


def assert_publishable(con, slate, now):
    """No backdating, partial unstarted slate, future sources or expired input."""
    captured = instant(slate["as_of"])
    if not dt.timedelta(0) <= now - captured <= MAX_INPUT_AGE:
        raise ValueError("forecast input is future-dated or stale")
    games = week_games(con, slate["season"], slate["week"])
    expected = open_games(games, now)
    actual = {game["game_id"] for game in slate["games"]}
    if not expected or actual != expected:
        raise ValueError(f"slate does not match unstarted schedule: missing={sorted(expected-actual)}, "
                         f"unexpected={sorted(actual-expected)}")
    for game in slate["games"]:
        start = games[game["game_id"]][0]
        if instant(game["kickoff"]) != start or not captured <= now < start:
            raise ValueError(f"invalid pregame generation time: {game['game_id']}")


def rank_rows(players):
    """Same order/eligibility/tier rules as Opportunity V1, over the composed slate."""
    players.sort(key=lambda p: (p["projected_fantasy_points"] is None,
                                -(p["projected_fantasy_points"] or 0), p["player_id"], p["game_id"]))
    counts, flex = {}, 0
    for p in players:
        p["position_rank"] = p["flex_rank"] = p["fantasy_tier"] = None
        if p["projected_fantasy_points"] is None or p["p_available"] <= 0:
            continue
        pos = p["position"]
        counts[pos] = counts.get(pos, 0) + 1
        p["position_rank"] = counts[pos]
        p["fantasy_tier"] = f"{pos}{(counts[pos]-1)//12+1}"
        if pos in ("RB", "WR", "TE"):
            flex += 1
            p["flex_rank"] = flex
    return players
