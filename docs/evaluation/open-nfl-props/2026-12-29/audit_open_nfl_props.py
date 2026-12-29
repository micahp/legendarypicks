"""Sort every open NFL prop on past games into one cause. Read only.

    LP_BACKEND=/path/to/backend python audit_open_nfl_props.py --db PROD.db --evidence-db DEV.db \
        --before 2026-12-29 --out DIR

"Open" means no prop_results row. --db holds the props. --evidence-db holds a complete
player_game_availability table, which --db lacks after week 4. Both open with mode=ro, and the
props are read in one transaction. "after_fix" is what the current grading rules would write if the
prop had the right player and game. It is worked out in memory and never stored.
"""
import argparse, collections, csv, datetime as dt, json, os, re, sqlite3, sys

sys.path.insert(0, os.environ.get("LP_BACKEND", "backend"))
from nfl_prop_actuals import actual_from_log, snap_zero_games  # noqa: E402
from settlement.market_mapping import normalize_market  # noqa: E402

ap = argparse.ArgumentParser()
for flag in ("--db", "--evidence-db", "--before", "--out"):
    ap.add_argument(flag, required=True)
args = ap.parse_args()
SEASON = 2026


def connect(path):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=60)
    con.row_factory = sqlite3.Row
    return con


db, evidence = connect(args.db), connect(args.evidence_db)
db.execute("BEGIN")

# Pairs a name search cannot settle. Each was checked by hand; REPORT.md gives the evidence.
REVIEWED = {23849: 23764,   # Cody Whitehair, a guard -> Cody White, who played in all four games
            8285: 8286,     # Frank Gore -> Frank Gore Jr. (August only)
            5731: 30072}    # one player split over two records

FULL = {"Baltimore Ravens": "BAL", "Atlanta Falcons": "ATL", "Minnesota Vikings": "MIN",
        "San Francisco 49ers": "SF", "Green Bay Packers": "GB", "Los Angeles Rams": "LAR",
        "Kansas City Chiefs": "KC", "Buffalo Bills": "BUF", "Chicago Bears": "CHI",
        "Denver Broncos": "DEN", "Seattle Seahawks": "SEA", "Cincinnati Bengals": "CIN",
        "Indianapolis Colts": "IND"}


def base(name):
    return re.sub(r"[^a-z]", "", re.sub(r"\s+(jr|sr|ii|iii|iv|v)\.?$", "", name.lower().strip()))


def sched(team):
    """One code per club. The tables mix LAR/LA and WSH/WAS."""
    return {"LAR": "LA", "WSH": "WAS"}.get(team, team)


players = {r["id"]: dict(r) for r in db.execute("SELECT * FROM players WHERE league='nfl'")}
names = collections.defaultdict(list)
for p in players.values():
    names[base(p["name"])].append(p["id"])
schedule = {r["espn"]: dict(r) for r in db.execute("SELECT * FROM nfl_schedule WHERE season=?", (SEASON,))}
snaps = {(r["player_id"], r["week"]): dict(r)
         for r in db.execute("SELECT * FROM nfl_snap_counts WHERE season=?", (SEASON,))}
logs = {(r["player_id"], r["game_id"]): json.loads(r["stats"]) for r in db.execute(
    "SELECT player_id,game_id,stats FROM player_game_logs WHERE league='nfl' AND season=?", (SEASON,))}


def availability(con):
    return {(r["player_id"], r["game_id"]): dict(r) for r in con.execute(
        "SELECT * FROM player_game_availability WHERE league='nfl' AND season=?", (SEASON,))}


own_av, full_av = availability(db), availability(evidence)


def find_game(row):
    if row["espn_event_id"]:
        return schedule.get(row["espn_event_id"])
    home, away = (sched(FULL.get(row[s], row[s])) for s in ("home", "away"))
    day = dt.date.fromisoformat(row["date"][:10])
    hits = [g for g in schedule.values() if (sched(g["home_team"]), sched(g["away_team"])) == (home, away)
            and abs((dt.date.fromisoformat(g["gameday"]) - day).days) <= 1]
    return hits[0] if len(hits) == 1 else None


def teams(game):
    return {sched(game["home_team"]), sched(game["away_team"])}


def played(pid, game):
    """Snaps in this week, for a club that is in this game."""
    s = snaps.get((pid, game["week"]))
    return bool(s and sched(s["team"]) in teams(game)
                and any(s[k] or 0 for k in ("off_snaps", "def_snaps", "st_snaps")))


def listed(pid, game):
    return any(sched(a[(pid, game["game_id"])]["team"]) in teams(game)
               for a in (own_av, full_av) if (pid, game["game_id"]) in a)


zero_cache = {}


def value(pid, game, market):
    stats = logs.get((pid, game["game_id"]))
    if stats is not None:
        return actual_from_log(stats, market)
    key = (pid, market, game["game_id"])
    if key not in zero_cache:
        zero_cache[key] = bool(snap_zero_games(db, pid, market, game_id=game["game_id"]))
    return 0.0 if zero_cache[key] else None


def inactive(pid, game):
    return (full_av.get((pid, game["game_id"])) or {}).get("played") == 0


rows = [dict(r) for r in db.execute(
    """SELECT p.id prop_id,p.game_id,p.player_id,p.market,p.source,p.captured_at,
              g.date,g.home,g.away,g.espn_event_id,g.start_time
         FROM props p JOIN prop_games g ON g.id=p.game_id
         LEFT JOIN prop_results r ON r.prop_id=p.id
        WHERE g.league='nfl' AND r.prop_id IS NULL AND g.date<? ORDER BY p.id""", (args.before,))]
linked = {r["espn_event_id"]: dict(r) for r in db.execute(
    "SELECT id,espn_event_id,start_time FROM prop_games WHERE league='nfl' AND espn_event_id<>''")}


def instant(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


# First pass: a namesake who was in the game when the stored player was not.
right = dict(REVIEWED)
for r in rows:
    r["game"], pid = find_game(r), r["player_id"]
    g = r["game"]
    if g and r["espn_event_id"] and not ((pid, g["game_id"]) in logs or played(pid, g) or listed(pid, g)):
        hits = [q for q in names[base(players[pid]["name"])] if q != pid
                and ((q, g["game_id"]) in logs or played(q, g) or listed(q, g))]
        if len(hits) == 1:
            right[pid] = hits[0]

for r in rows:
    pid, g, market = r["player_id"], r["game"], normalize_market(r["market"])
    q = r["right_id"] = right.get(pid)
    r.update(detail="", after_fix="still_open")
    if not g:
        r["cause"] = "preseason"
        continue
    who = q or pid
    actual = value(who, g, market)
    if actual is None and q and pid == 5731:
        actual = value(pid, g, market)      # the logs sit on the old half of the split record
    outcome = "grade" if actual is not None else "void" if inactive(who, g) else "still_open"
    s = snaps.get((who, g["week"]))
    if not r["espn_event_id"]:
        r["cause"], r["after_fix"] = "duplicate_game", outcome
        kick = instant(linked[g["espn"]]["start_time"])
        r["detail"] = "captured_after_kickoff" if instant(r["captured_at"]) >= kick else "captured_before_kickoff"
    elif pid == 5731:
        r["cause"], r["after_fix"] = "split_player", outcome
    elif q:
        r["cause"], r["after_fix"] = "wrong_player", outcome
    elif inactive(pid, g) and not played(pid, g) and (pid, g["game_id"]) not in logs:
        r["cause"], r["after_fix"] = "did_not_play", "void"
        r["detail"] = full_av[(pid, g["game_id"])]["reason"]
    elif played(pid, g):
        r["cause"] = "played_no_value"
        r["detail"] = ("special_teams_only" if not (s["off_snaps"] or s["def_snaps"])
                       else "longest_play_not_published" if market.startswith("longest") else "other")
    else:
        r["cause"] = "no_record"


def write(name, header, data):
    with open(os.path.join(args.out, name), "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(data)


os.makedirs(args.out, exist_ok=True)
gid = lambda r: r["game"]["game_id"] if r["game"] else ""
write("open-props.csv", "prop_id,prop_game_id,nfl_game_id,player_id,right_player_id,market,source,cause,detail,after_fix".split(","),
      [[r["prop_id"], r["game_id"], gid(r), r["player_id"], r["right_id"], r["market"], r["source"],
        r["cause"], r["detail"], r["after_fix"]] for r in rows])

groups = collections.OrderedDict()
for r in rows:
    groups.setdefault((r["cause"], r["detail"], r["player_id"], r["game_id"]), []).append(r)
out = []
for (cause, detail, pid, pg), rs in groups.items():
    p, r = players[pid], rs[0]
    weeks = sorted(w for (i, w) in snaps if i == (r["right_id"] or pid))
    n = collections.Counter(x["after_fix"] for x in rs)
    out.append([cause, detail, pid, p["name"], p["team"], p["position"], p["espn_id"], p["nfl_gsis_id"], r["right_id"],
                pg, gid(r), r["date"], r["espn_event_id"], len(rs), n["grade"], n["void"], n["still_open"],
                " ".join(map(str, weeks))])
out.sort(key=lambda x: (x[0], -x[13], x[2], x[9]))
write("player-games.csv", ("cause,detail,player_id,player,team_today,position,espn_id,gsis_id,right_player_id,prop_game_id,"
      "nfl_game_id,date,espn_event_id,open_props,would_grade,would_void,still_open,weeks_with_snaps").split(","), out)

out = []
for pid, q in sorted(right.items(), key=lambda kv: -sum(r["player_id"] == kv[0] for r in rows)):
    mine = [r for r in rows if r["player_id"] == pid]
    if not mine:
        continue
    a, b, n = players[pid], players[q], collections.Counter(r["after_fix"] for r in mine)
    keys = " ".join(k[0] for k in db.execute("SELECT source_player_key FROM player_source_ids WHERE source='rotowire' "
                                             "AND league='nfl' AND player_id=?", (pid,)))
    feeds = collections.Counter("rotowire" if r["source"].startswith("rotowire") else r["source"] for r in mine)
    later = db.execute("SELECT COUNT(*) FROM props p JOIN prop_games g ON g.id=p.game_id LEFT JOIN prop_results x "
                       "ON x.prop_id=p.id WHERE p.player_id=? AND x.prop_id IS NULL AND g.date>=?", (pid, args.before)).fetchone()[0]
    done = db.execute("SELECT COUNT(*) FROM props p JOIN prop_results x ON x.prop_id=p.id WHERE p.player_id=?", (pid,)).fetchone()[0]
    out.append([pid, a["name"], a["team"], a["position"], a["espn_id"], a["nfl_gsis_id"], q, b["name"], b["team"], b["position"],
                b["espn_id"], b["nfl_gsis_id"], keys, feeds["rotowire"], feeds["bovada"], len(mine), n["grade"], n["void"],
                n["still_open"], done, later])
write("player-ids.csv", ("stored_id,stored_name,stored_team,stored_position,stored_espn_id,stored_gsis_id,right_id,right_name,"
      "right_team,right_position,right_espn_id,right_gsis_id,rotowire_key,open_rotowire,open_bovada,open_props,would_grade,"
      "would_void,still_open,results_on_stored_id,open_props_on_later_games").split(","), out)

out = []
for pg in sorted({r["game_id"] for r in rows if r["cause"] == "duplicate_game"}):
    mine = [r for r in rows if r["game_id"] == pg]
    r, real = mine[0], linked[mine[0]["game"]["espn"]]
    twins = sum(db.execute("""SELECT 1 FROM props a JOIN props b ON b.player_id=a.player_id AND b.market=a.market
        AND b.line IS a.line AND b.side=a.side AND b.source=a.source WHERE a.id=? AND b.game_id=? LIMIT 1""",
        (x["prop_id"], real["id"])).fetchone() is not None for x in mine)
    n = collections.Counter(x["detail"] for x in mine)
    out.append([pg, real["id"], gid(r), real["espn_event_id"], r["start_time"], real["start_time"], len(mine),
                n["captured_after_kickoff"], n["captured_before_kickoff"], twins])
write("duplicate-games.csv", ("duplicate_prop_game_id,real_prop_game_id,nfl_game_id,espn_event_id,duplicate_start,real_start,"
      "open_props,captured_after_kickoff,captured_before_kickoff,same_line_on_real_game").split(","), out)

print("open props", len(rows), "after fix", dict(collections.Counter(r["after_fix"] for r in rows)))
for key in sorted({(r["cause"], r["detail"]) for r in rows}):
    x = [r for r in rows if (r["cause"], r["detail"]) == key]
    print(*key, len(x), "players", len({r["player_id"] for r in x}), "games", len({r["game_id"] for r in x}),
          dict(collections.Counter(r["after_fix"] for r in x)))
