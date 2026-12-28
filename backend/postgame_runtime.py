"""Serve audited NBA and NFL finals from the same local captures used for settlement."""
import datetime as dt
import hashlib
import json
import logging
import sqlite3

import postgame_nfl
from postgame_story_audit import timestamp
from postgame_story_engine import generate_recap
from postgame_story_facts import scoreboard_bundle

LOG = logging.getLogger(__name__)
LEAGUES = {"nba", "nfl"}
BAD_DATA = (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError)


def _integer(value):
    return int(value) if str(value).lstrip("-").isdigit() else None


def _box(bundle, row):
    """Keep the frozen evaluation independent. Require the same game, sides and score."""
    raw, captured = row
    summary = json.loads(raw)
    game = bundle["game"]
    gid = game["game_id"]
    comp, = summary["header"]["competitions"]
    status = comp["status"]["type"]
    if (str(comp["id"]) != gid or status["state"] != "post" or status["completed"] is not True
            or status["name"] != "STATUS_FINAL"):
        raise ValueError("wrong event or incomplete box")
    when = timestamp(captured)
    if not timestamp(game["start_utc"]) <= when <= dt.datetime.now(dt.timezone.utc):
        raise ValueError("invalid capture time")
    teams = [dict(t) for t in bundle["teams"]]
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    if len(comp["competitors"]) != 2:
        raise ValueError("ambiguous competitors")
    for team in teams:
        ref = sides[team["side"]]
        if ref["team"]["abbreviation"] != team["id"] or _integer(ref["score"]) != team["score"]:
            raise ValueError("scoreboard disagreement")
        team["publisher_team_id"] = ref["team"]["id"]
    by_id = {t["publisher_team_id"]: t for t in teams}
    if len(by_id) != 2 or not all(by_id):
        raise ValueError("ambiguous team IDs")
    box_id = "boxscore:" + gid
    players = {}
    nba = game["league"] == "nba"
    for block in summary["boxscore"]["players"]:
        team = by_id[block["team"]["id"]]
        if block["team"].get("abbreviation", team["id"]) != team["id"]:
            raise ValueError("inconsistent team identity")
        for group in block["statistics"]:
            if not nba and group.get("name") not in postgame_nfl.COLUMNS:
                continue
            if nba and not {"points", "rebounds"}.issubset(group["keys"]):
                continue
            for entry in group["athletes"]:
                if entry.get("didNotPlay") or (nba and len(entry["stats"]) != len(group["keys"])):
                    continue
                athlete = entry["athlete"]
                pid, name = athlete["id"], athlete["displayName"]
                if not pid or not name:
                    continue
                player = players.setdefault(pid, dict(id=pid, name=name, game_id=gid, team_id=team["id"],
                    publisher_team_id=team["publisher_team_id"], source_id=box_id, stats={}))
                if not nba and isinstance(athlete.get("position"), dict):
                    position = athlete["position"].get("abbreviation")
                    if position and player.setdefault("position", position) != position:
                        raise ValueError("ambiguous player position")
                if player["name"] != name or player["team_id"] != team["id"]:
                    raise ValueError("ambiguous player")
                if nba:
                    values = dict(zip(group["keys"], entry["stats"]))
                    stats = {key: _integer(values[key]) for key in ("points", "rebounds")}
                else:
                    stats = postgame_nfl.read_stats(group, entry)
                for key, n in stats.items():
                    if n is not None and player["stats"].setdefault(key, n) != n:
                        raise ValueError("inconsistent player stat")
    if not nba:
        totals = {}
        for block in summary["boxscore"].get("teams") or []:
            ref = by_id.get(block.get("team", {}).get("id"))
            if not ref:
                continue
            for stat in block.get("statistics") or []:
                if stat.get("name") == "rushingYards":
                    yards = _integer(stat.get("displayValue"))
                    if yards is not None and totals.setdefault(ref["id"], yards) != yards:
                        raise ValueError("conflicting rushing totals")
        bundle["rush_totals"] = totals
    if nba:
        for t in teams:
            if sum(p["stats"].get("points", 0) for p in players.values() if p["team_id"] == t["id"]) != t["score"]:
                raise ValueError("player points disagree with final")
        periods = {c["team"]["id"]: [_integer(q.get("displayValue")) for q in c.get("linescores", [])]
                   for c in sides.values()}
        bundle["segments"] = dict(source_id=box_id, period_scores=periods)
    bundle.update(teams=teams, players=list(players.values()),
                  as_of_utc=max(timestamp(bundle["as_of_utc"]), when).isoformat())
    bundle["sources"].append(dict(id=box_id, kind="final_boxscore", status="final", source="espn",
        source_event_id=gid, captured_at=captured, teams={k: t["score"] for k, t in by_id.items()},
        raw_response_sha256=hashlib.sha256(raw.encode()).hexdigest()))


def render(con, league, gid):
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "scoreboard_snapshots" not in tables:
        return None
    row = con.execute("SELECT * FROM scoreboard_snapshots WHERE league=? AND game_id=? "
                      "ORDER BY fetched_at DESC LIMIT 1", (league, gid)).fetchone()
    if not row:
        return None
    try:
        bundle = scoreboard_bundle(row, league, gid)
        captured = timestamp(bundle["as_of_utc"])
        if not captured or captured > dt.datetime.now(dt.timezone.utc):
            return None
        base = generate_recap(bundle)
        if base["gate"] == "blocked":
            return None
    except BAD_DATA:
        LOG.warning("Unusable final for %s/%s", league, gid, exc_info=True)
        return None
    if "game_summaries" in tables:
        box = con.execute("SELECT payload, fetched_at FROM game_summaries WHERE league=? "
                          "AND espn_event_id=? AND state='post' AND completed=1", (league, gid)).fetchone()
        if box:
            try:
                _box(bundle, box)
                richer = generate_recap(bundle)
                if league == "nfl":
                    if richer["gate"] == "blocked":
                        return None
                    story = postgame_nfl.render(bundle, json.loads(row["payload"]), richer)
                    return (story, {t["id"]: t["score"] for t in bundle["teams"]}) if story else None
                if richer["gate"] != "blocked":
                    base = richer
            except BAD_DATA:
                LOG.warning("Discarded inconsistent box for %s/%s", league, gid, exc_info=True)
    if league == "nfl":
        return None
    return base, {t["id"]: t["score"] for t in bundle["teams"]}


def serve(con, league, gid, stakes, now):
    """Re-evaluate local facts so a late box or correction can replace a score-only recap."""
    result = render(con, league, gid)
    if not result:
        if league == "nfl":
            # The feed must not continue showing a superseded deterministic recap.
            con.execute("UPDATE game_story SET evidence_stale=1 WHERE league='nfl' AND game_id=? "
                        "AND story_phase='recap' AND deterministic=1 AND COALESCE(evidence_stale,0)=0", (gid,))
            con.commit()
        return None
    recap, scores = result
    consequences = []
    if league == "nfl" and con.execute("SELECT 1 FROM sqlite_master WHERE name='nfl_schedule'").fetchone():
        try:
            # Distinguish a prior title from a consequence of this game.
            suffix = " This result settled it."
            from stakes import _NFL_ALREADY
            for line in stakes(gid, scores):
                if line.endswith(suffix):
                    consequences.append(line[:-len(suffix)])
                elif line.endswith(" " + _NFL_ALREADY):
                    fact = line[:-(len(_NFL_ALREADY) + 1)]
                    prior = (fact.replace(" have clinched the ", " had already clinched the ")
                             .replace(" are eliminated from the playoffs.", " had already been eliminated from playoff contention.")
                             .replace(" can no longer win the ", " were already out of the race for the "))
                    if prior != fact:
                        consequences.append(prior if prior.startswith("The ") else "The " + prior)
        except (sqlite3.Error, ValueError, KeyError):
            LOG.warning("Stakes unavailable for %s", gid, exc_info=True)
    text = " ".join([recap["lede"], *recap["paragraphs"], *consequences])
    signature = hashlib.sha256((recap["engine_version"] + text).encode()).hexdigest()
    old = con.execute("SELECT generated_at,story,evidence_hash FROM game_story WHERE COALESCE(evidence_stale,0)=0 AND league=? "
                      "AND game_id=? AND story_phase='recap' AND deterministic=1", (league, gid)).fetchone()
    cached = bool(old and old["story"] == text and old["evidence_hash"] == signature)
    if not cached:
        con.execute("""INSERT OR REPLACE INTO game_story
            (league,game_id,story,generated_at,has_form,has_stakes,deterministic,story_phase,
             evidence_hash,evidence_checked_at,evidence_stale)
            VALUES (?,?,?,?,0,?,1,'recap',?,?,0)""",
            (league, gid, text, now, int(bool(consequences)), signature, now))
        con.commit()
    return dict(story=text, cached=cached, generated_at=old["generated_at"] if cached else now,
                headline=recap["headline"], selected=recap["selected"], generator=recap["engine_version"])
