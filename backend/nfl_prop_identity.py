"""NFL prop identities shared by feed ingestion and historical replay."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import team_codes


def team(value):
    from link_prop_games import _NFL_TEAM_MAP
    value = (value or "").strip()
    code = _NFL_TEAM_MAP.get(value.lower(), value.upper())
    try:
        return team_codes.normalize("nfl", code)
    except team_codes.UnknownTeamCode:
        return None


def fixture(con, day, home, away):
    """Match only the ordered pair on the New York slate day."""
    pair = team(home), team(away)
    if None in pair or pair[0] == pair[1]:
        return None
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='nfl_schedule'").fetchone():
        return None
    games = [dict(r) for r in con.execute("SELECT * FROM nfl_schedule WHERE gameday=?", (day,))
             if (team(r["home_team"]), team(r["away_team"])) == pair]
    if len(games) != 1:
        return None
    game = games[0]
    if not game.get("gametime") or not game.get("espn"):
        return None
    try:
        local = datetime.fromisoformat(day + "T" + game["gametime"])
    except ValueError:
        return None
    start = local.replace(tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc).isoformat()
    return dict(home=pair[0], away=pair[1], date=day, start_time=start,
                event=str(game["espn"]), game_id=game["game_id"])


def game_row(con, f):
    """Prefer the event owner. Never choose between two unlinked rows."""
    rows = con.execute(
        "SELECT * FROM prop_games WHERE league='nfl' AND (date=? OR espn_event_id=?)",
        (f["date"], f["event"])).fetchall()
    matches = [r for r in rows if r["date"] == f["date"] and
               (team(r["home"]), team(r["away"])) == (f["home"], f["away"])]
    for r in rows:
        if f["event"] and r["espn_event_id"] == f["event"]:
            if r not in matches:
                raise ValueError("NFL event conflicts with stored matchup")
            return r
    if len(matches) > 1 or (matches and matches[0]["espn_event_id"] and f["event"]):
        raise ValueError("ambiguous NFL fixture")
    return matches[0] if matches else None


def candidates(con, name, club, clubs):
    """Compare complete names. Only an omitted suffix permits multiple generations."""
    from ingest_rotowire_props import normalize_name, strip_suffix
    clubs = {team(c) for c in clubs}
    if None in clubs:
        return []
    if club:
        code = team(club)
        if not code or (clubs and code not in clubs):
            return []
        clubs = {code}
    if not clubs:
        return []
    published = normalize_name(name)
    fold = strip_suffix if strip_suffix(name) == published else normalize_name
    candidates = [r for r in con.execute(
        "SELECT id,name,team FROM players WHERE league='nfl' AND active=1 AND team IN (%s)"
        % ",".join("?" for _ in clubs), tuple(clubs))
        if fold(r["name"]) == published]
    return [r["id"] for r in candidates]


def ensure_game(con, f, existing):
    if existing:
        con.execute("""UPDATE prop_games SET start_time=coalesce(?,start_time),
                       espn_event_id=coalesce(nullif(?,''),espn_event_id) WHERE id=?""",
                    (f["start_time"], f["event"], existing["id"]))
        return existing["id"]
    return con.execute("""INSERT INTO prop_games(league,date,home,away,espn_event_id,start_time)
                          VALUES('nfl',:date,:home,:away,:event,:start_time)""", f).lastrowid
