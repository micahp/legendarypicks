"""Two-sided NFL recap for the service. The frozen research renderer is unchanged."""
import re

from postgame_story_audit import timestamp

VERSION = "postgame-nfl-v1"

# ESPN has used both long field keys and display labels in final summaries.
COLUMNS = {
    "passing": {
        "passing_yards": ("passingYards", "YDS"),
        "passing_touchdowns": ("passingTouchdowns", "TD"),
        "interceptions": ("interceptions", "interceptionsThrown", "INT"),
        "split": ("completions/passingAttempts", "completionAttempts", "C/ATT"),
    },
    "rushing": {
        "rushing_yards": ("rushingYards", "YDS"),
        "carries": ("rushingAttempts", "CAR"),
        "rushing_touchdowns": ("rushingTouchdowns", "TD"),
    },
    "receiving": {"receiving_yards": ("receivingYards", "YDS")},
}


def read_stats(group, entry):
    columns = {}
    for field in ("keys", "labels", "names"):
        labels = group.get(field) or []
        if len(labels) != len(entry["stats"]):
            continue
        for label, value in zip(labels, entry["stats"]):
            key = str(label).upper()
            if columns.setdefault(key, str(value)) != str(value):
                raise ValueError("conflicting stat columns")
    stats = {}
    for key, aliases in COLUMNS[group["name"]].items():
        values = {columns[a.upper()] for a in aliases if a.upper() in columns}
        if len(values) > 1:
            raise ValueError("conflicting stat aliases")
        value = next(iter(values), "")
        if key == "split":
            if re.fullmatch(r"\d+/\d+", value):
                made, attempts = map(int, value.split("/"))
                if made <= attempts:
                    stats.update(completions=made, attempts=attempts)
        elif re.fullmatch(r"-?\d+", value) and (key.endswith("_yards") or int(value) >= 0):
            stats[key] = int(value)
    if "attempts" in stats:
        if (stats.get("passing_touchdowns", 0) > stats["completions"]
                or stats.get("interceptions", 0) > stats["attempts"] - stats["completions"]):
            raise ValueError("impossible passing line")
    if "carries" in stats and stats.get("rushing_touchdowns", 0) > stats["carries"]:
        raise ValueError("impossible rushing line")
    return stats


def _count(n, noun):
    if n == 1:
        return "an interception" if noun == "interception" else "a touchdown"
    word = {2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))
    return f"{word} {noun}s"


def _yards(n):
    return f"{n} yard{'' if n == 1 else 's'}"


def _passing(p):
    s = p["stats"]
    phrase = (f"completed {s['completions']} of {s['attempts']} passes"
              if "attempts" in s else "threw")
    line = f"{p['name']} {phrase} for {_yards(s['passing_yards'])}"
    if s.get("passing_touchdowns"):
        line += " and " + _count(s["passing_touchdowns"], "touchdown")
    if s.get("interceptions"):
        line += (" but threw " if s.get("passing_touchdowns") else " with ")
        line += _count(s["interceptions"], "interception")
    return line


def _rushing(p):
    s = p["stats"]
    line = f"{p['name']} ran for {_yards(s['rushing_yards'])}"
    if s.get("rushing_touchdowns"):
        line += " and " + _count(s["rushing_touchdowns"], "touchdown")
    if s.get("carries"):
        n = s["carries"]
        line += f" on {n} " + ("carry" if n == 1 else "carries")
    return line


def _choose(players, stat, usage):
    eligible = [p for p in players if stat in p["stats"] and p["stats"].get(usage) != 0]
    # Most attempts identifies the main passer, even after an injury or a trick play.
    by_usage = stat == "passing_yards" and all(usage in p["stats"] for p in eligible)

    def rank(p):
        yards, volume = p["stats"][stat], p["stats"].get(usage, 0)
        first, second = (volume, yards) if by_usage else (yards, volume)
        return -first, -second, str(p["id"])

    return min(eligible, key=rank, default=None)


def _side(team, players, first, require_both):
    passers = [p for p in players if p.get("position") == "QB" and "passing_yards" in p["stats"]]
    qb = _choose(passers or players, "passing_yards", "attempts")
    rush = _choose(players, "rushing_yards", "carries")
    if require_both and (not qb or not rush):
        return None
    backs = [p for p in players if p.get("position") in ("RB", "HB", "FB")]
    if not backs and rush is qb:
        backs = [p for p in players if p is not qb and p.get("position") != "QB"]
    back = _choose(backs, "rushing_yards", "carries")
    receiver = _choose(players, "receiving_yards", "receptions")
    if receiver and receiver["stats"]["receiving_yards"] < 100:
        receiver = None
    clauses = []
    if qb:
        clauses.append(_passing(qb))
    if rush:
        if rush is qb:
            clauses[0] += " and also " + _rushing(qb).removeprefix(qb["name"] + " ")
        else:
            clauses.append(_rushing(rush))
    if back and back is not rush:
        clauses.append(_rushing(back))
    if not clauses:
        return None
    text = ("" if first else f"For the {team}, ") + ". ".join(clauses) + "."
    if receiver:
        text += f" {receiver['name']} had {receiver['stats']['receiving_yards']} receiving yards."
    return text


def _record(team, payload, outcome):
    value = str(payload[team["side"]].get("record") or "")
    if payload.get("season_type") != 2 or not re.fullmatch(r"\d{1,2}-\d{1,2}(-\d{1,2})?", value):
        return ""
    parts = list(map(int, value.split("-"))) + [0]
    return f" ({value})" if parts[outcome] and sum(parts) <= 17 else ""


def render(bundle, payload, base):
    """Only called after scoreboard audit and final box identity checks."""
    game = bundle["game"]
    source = bundle["sources"][-1]
    teams = sorted(bundle["teams"], key=lambda t: -t["score"])
    first, second = teams
    if (source["kind"] != "final_boxscore" or source["status"] != "final"
            or source["source_event_id"] != game["game_id"]
            or source["teams"] != {t["publisher_team_id"]: t["score"] for t in teams}
            or not timestamp(game["start_utc"]) <= timestamp(source["captured_at"]) <= timestamp(bundle["as_of_utc"])):
        return None
    paragraphs = []
    for team in teams:
        players = [p for p in bundle["players"] if p["team_id"] == team["id"]
                   and p["publisher_team_id"] == team["publisher_team_id"]
                   and p["source_id"] == source["id"] and p["game_id"] == game["game_id"]]
        if sum(p["stats"].get("rushing_touchdowns", 0) + p["stats"].get("passing_touchdowns", 0)
               for p in players) * 6 > team["score"]:
            return None
        short = team["name"].split()[-1]
        line = _side(short, players, team is first, payload.get("season_type") in (2, 3))
        if not line:
            return None
        paragraphs.append(line)
    tied = first["score"] == second["score"]
    a = first["name"] + _record(first, payload, 2 if tied else 0)
    b = second["name"] + _record(second, payload, 2 if tied else 1)
    score = f"{first['score']}-{second['score']}"
    verb = "tied" if tied else "shut out" if not second["score"] else "beat"
    ot = " in overtime" if re.fullmatch(r"Final/\d*OT", str(game["status_detail"]), re.I) else ""
    lede = f"The {a} {verb} the {b} {score}{ot}."
    totals = bundle.get("rush_totals", {})
    if (not tied and not ot and second["score"] and first["id"] in totals and second["id"] in totals
            and totals[first["id"]] > totals[second["id"]] >= 0):
        lede = (f"The {a} outrushed the {b} {totals[first['id']]} yards to {totals[second['id']]} "
                f"in a {score} win.")
    return dict(engine_version=VERSION, headline=base["headline"], selected=base["selected"],
                lede=lede, paragraphs=paragraphs, gate="eligible")
