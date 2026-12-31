"""NFL prop identities shared by feed ingestion and historical replay."""
from datetime import datetime, timezone
from zone_info import ZoneInfo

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


def audit_batch(con, written):
    """Check the actual writes before commit. Never overwrite an earlier identity."""
    if not written:
        return
    con.execute("""CREATE TABLE IF NOT EXISTS nfl_prop_evidence(
        prop_id INTEGER PRIMARY KEY, game_id INTEGER NOT NULL, event TEXT NOT NULL,
        player_id INTEGER NOT NULL, club TEXT NOT NULL, source TEXT NOT NULL,
        source_key TEXT, raw_name TEXT NOT NULL, espn TEXT, gsis TEXT)""")
    checked = {}
    for prop_id, game_id, pid, source, key, name, club in written:
        identity = (game_id, pid, source, key, name, club)
        if identity not in checked:
            game = con.execute("SELECT * FROM prop_games WHERE id=? AND league='nfl'",
                               (game_id,)).fetchone()
            person = dict(con.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone())
            clubs = {game["home"], game["away"]}
            if not game["espn_event_id"] or candidates(con, name, club, clubs) != [pid]:
                raise ValueError(f"NFL roster conflict on prop {prop_id}")
            if key and binding(con, key) != pid:
                raise ValueError(f"NFL source conflict on prop {prop_id}")
            checked[identity] = (game_id, str(game["espn_event_id"]), pid, team(person["team"]),
                                 source, key, name, person.get("espn_id"), person.get("nfl_gsis_id"))
        proof = checked[identity]
        actual = con.execute("SELECT game_id,player_id,source FROM props WHERE id=?", (prop_id,)).fetchone()
        if not actual or tuple(actual) != (game_id, pid, source):
            raise ValueError(f"NFL write mismatch on prop {prop_id}")
        prior = con.execute("SELECT * FROM nfl_prop_evidence WHERE prop_id=?", (prop_id,)).fetchone()
        if prior:
            # Spelling can change. An existing publisher identifier may not.
            fields = ("game_id", "event", "player_id", "club", "source",
                      "source_key", "raw_name", "espn", "gsis")
            if any(str(prior[field]) != str(value) for field, value in zip(fields, proof)
                   if field != "raw_name" and prior[field] is not None):
                raise ValueError(f"NFL prior identity conflict on prop {prop_id}")
            con.execute("""UPDATE nfl_prop_evidence SET source_key=coalesce(source_key,?),
                         espn=coalesce(espn,?),gsis=coalesce(gsis,?) WHERE prop_id=?""",
                        (key, proof[7], proof[8], prop_id))
        else:
            con.execute("INSERT INTO nfl_prop_evidence VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (prop_id, *proof))


def binding(con, key):
    rows = con.execute("""SELECT player_id FROM player_source_ids WHERE source='rotowire'
                        AND league='nfl' AND source_player_key=?""", (key,)).fetchall()
    return rows[0][0] if len(rows) == 1 else None


def game_teams(con, nfl_game_id):
    """Independent club evidence indexed by player for one completed game."""
    import collections
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    evidence = collections.defaultdict(set)
    if nfl_game_id:
        for table in ("player_game_availability", "player_game_logs"):
            if "team" in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
                for pid, club in con.execute(
                        f"SELECT player_id,team FROM {table} WHERE league='nfl' AND game_id=?",
                        (nfl_game_id,)):
                    evidence[pid].add(team(club))
        if "nfl_snap_counts" in tables:
            for pid, club in con.execute("""SELECT s.player_id,s.team FROM nfl_snap_counts s
                    JOIN nfl_schedule g ON g.season=s.season AND g.week=s.week
                    WHERE g.game_id=? AND (s.off_snaps>0 OR s.def_snaps>0 OR s.st_snaps>0)""",
                    (nfl_game_id,)):
                evidence[pid].add(team(club))
    return evidence


def identity_holds(con, game, nfl_game_id, props, box):
    """Use historical teams, never today's roster, when grading a past game."""
    import collections
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    clubs = {team(game["home"]), team(game["away"])}
    evidence = game_teams(con, nfl_game_id)
    by_espn = collections.defaultdict(set)
    for group in (box or {}).get("players") or []:
        club = team((group.get("team") or {}).get("abbreviation"))
        for category in group.get("statistics") or []:
            for entry in category.get("athletes") or []:
                athlete = (entry.get("athlete") or {}).get("id")
                if athlete and club:
                    by_espn[str(athlete)].add(club)
    receipts = {}
    if "nfl_prop_evidence" in tables:
        receipts = {r["prop_id"]: r for r in con.execute("""SELECT e.* FROM props p
            JOIN nfl_prop_evidence e ON e.prop_id=p.id WHERE p.game_id=?""", (game["id"],))}
    holds, keys = {}, {}
    sources = {r[0]: r[1] for r in con.execute("SELECT id,source FROM props WHERE game_id=?",
                                               (game["id"],))} if receipts else {}
    people = {r["id"]: dict(r) for r in con.execute(
        "SELECT * FROM players WHERE id IN (SELECT player_id FROM props WHERE game_id=?)",
        (game["id"],))}
    for p in props:
        pid, prop_id = p["player_id"], p["id"]
        person, receipt = people[pid], receipts.get(prop_id)
        seen = evidence[pid] | by_espn[str(p["espn_id"])]
        if None in clubs or len(clubs) != 2 or person.get("league", "nfl") != "nfl" or (seen and (
                len(seen) != 1 or None in seen or not seen <= clubs)):
            holds[prop_id] = "game_team_conflict"
        elif receipt:
            key = receipt["source_key"]
            if key and key not in keys:
                keys[key] = binding(con, key)
            if (receipt["game_id"] != game["id"] or receipt["player_id"] != pid
                    or receipt["source"] != sources[prop_id]
                    or receipt["event"] != str(game["espn_event_id"])
                    or receipt["club"] not in clubs or (seen and receipt["club"] not in seen)
                    or (key and keys[key] != pid)
                    or (receipt["espn"] and receipt["espn"] != str(p["espn_id"]))
                    or (receipt["gsis"] and receipt["gsis"] != person.get("nfl_gsis_id"))):
                holds[prop_id] = "capture_identity_changed"
        if not seen and prop_id not in holds:
            holds[prop_id] = "no_game_evidence"
    return holds
