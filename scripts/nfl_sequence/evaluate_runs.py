#!/usr/bin/env python3
"""Read-only SLC manifest -> compact seed facts -> repeatable evaluation.

Supports pinned SLC report outcomes with embedded boxscore schemas 3 and 6.
No simulation, database writes, network requests or archive extraction.
Run on the host holding artifacts; pass --root or --archive for relocated files.
Optional --actuals is gamebook/box-score evidence, --markets frozen prop lines.
See docs/research/RUN-REPORTING-PROCESS.md for the lifecycle.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import tarfile
import sys
from datetime import datetime
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.nfl_team_codes import to_db

SCHEMAS = {"lp-nfl-slc-boxscore-3", "lp-nfl-slc-boxscore-6"}
PLAYER_FIELDS = {
    "passing": {"att":"pass_attempts","comp":"completions","yds":"passing_yards",
                "td":"passing_tds","int":"interceptions","sacked":"sacks_taken","sack_yds":"sack_yards"},
    "rushing": {"att":"rush_attempts","yds":"rushing_yards","td":"rushing_tds"},
    "receiving": {"tgt":"targets","rec":"receptions","yds":"receiving_yards","td":"receiving_tds"},
    "miscellaneous": {"fumbles_lost":"fumbles_lost"},
}
FANTASY = {"standard":0, "half_ppr":0.5, "ppr":1}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def number(x):
    return type(x) in (float,int) and math.isfinite(x)

def stats(values):
    vals = [v for v in values if number(v)]
    if not vals:
        return {"n":0,"mean":None}
    return {"n":len(vals),"mean":statistics.fmean(vals),"min":min(vals),"max":max(vals),
            "stdev":statistics.pstdev(vals)}

def fantasy(row, weight):
    keys = ("passing_yards","passing_tds","interceptions","rushing_yards","rushing_tds",
            "receiving_yards","receiving_tds","receptions","fumbles_lost")
    if not all(number(row.get(k)) for k in keys):
        return None
    p,pt,i,r,rt,c,ct,rec,f = (row[k] for k in keys)
    return p/25+4*pt-2*i+(r+c)/10+6*(rt+ct)+rec*weight-2*f

class Artifacts:
    def __init__(self, stack, roots, archives):
        self.paths = defaultdict(list)
        for root in roots:
            for p in Path(root).rglob("*.json"):
                if p.is_file():
                    self.paths[p.name].append(p)
        self.members = defaultdict(list)
        for path in archives:
            tar = stack.enter_context(tarfile.open(path, "r:*"))
            for m in tar.getmembers():
                if m.isfile() and m.name.endswith(".json"):
                    self.members[Path(m.name).name].append((tar,m))

    def report(self, entry):
        path = Path(entry["out"])
        expected = entry["report_sha256"]
        candidates = list(self.paths[path.name])
        if path.is_file():
            candidates.insert(0,path)
        for p in candidates:
            raw = p.read_bytes()
            if sha(raw) == expected:
                return json.loads(raw)
        for tar,m in self.members[path.name]:
            with tar.extractfile(m) as f:
                raw = f.read()
            if sha(raw) == expected:
                return json.loads(raw)
        raise ValueError(f"missing or hash-mismatched chunk: {path} ({expected})")

def seed_fact(row, game, model):
    seed = row["seed"]
    # A game played to its end counts even when the engine withheld valid_full_game only because the
    # snapshot was unverified (it then labels the full-game score "regulation_end_only"; complete_game is
    # True only when regulation and any overtime finished with no blocker). Micah 2026-12-22.
    unverified_full = (row.get("complete_game") is True and row.get("valid_full_game") is False
                       and row.get("score_scope") == "regulation_end_only" and row.get("blocker") is None)
    accepted = ((unverified_full or (row.get("valid_full_game") is True and row.get("complete_game") is True
                and (row.get("score_scope") == "valid_final" or
                     (row.get("score_scope") == "release_validated_final"
                      and row.get("forecast_release_validated") is True))))
                and all(type(row.get(k)) is int and row[k]>=0 for k in ("home_points","away_points")))
    fact = {"game_id":game,"model":model,"seed":seed,"valid":accepted,
            "status":row.get("status"),"score_scope":row.get("score_scope"),
            "blocker":row.get("blocker"),"error":row.get("error"),
            "home_points":row.get("home_points"),"away_points":row.get("away_points"),
            "teams":None,"players":None}
    if not accepted:
        return fact
    box = row.get("boxscore")
    if box is None:
        return fact
    if box.get("schema") not in SCHEMAS:
        raise ValueError(f"unsupported boxscore schema: {box.get('schema')}")
    if box["seed"]!=seed or box["game_id"]!=game:
        raise ValueError("boxscore identity mismatch")
    teams = {}
    for t in box["teams"]:
        side=t["home_away"]
        if side not in ("home","away") or side in teams or t["stats"]["points"]!=row[side+"_points"]:
            raise ValueError("boxscore score/side mismatch")
        if t["team"]!=box[side+"_team"]:
            raise ValueError("boxscore team mismatch")
        teams[side]={"team":t["team"],"stats":t["stats"]}
    if set(teams)!={"home","away"}:
        raise ValueError("incomplete team boxscore")
    players={}
    for p in box["players"]:
        pid=p["stable_player_id"]
        if p.get("identity_namespace")!="nfl_gsis_id" or not pid or pid in players:
            raise ValueError("invalid or duplicate player identity")
        if to_db(p["team"]) not in {to_db(t["team"]) for t in teams.values()}:
            raise ValueError("player team mismatch")
        line={dst:p.get(cat,{}).get(src) for cat,fields in PLAYER_FIELDS.items() for src,dst in fields.items()}
        line.update({k:p.get(k) for k in ("name","team","position","lp_player_id","roster_eligible","attribution")})
        line["team"]=to_db(line["team"])
        for fmt,w in FANTASY.items():
            line[fmt]=fantasy(line,w)
        players[pid]=line
    fact.update(teams=teams,players=players,box_schema=box["schema"],
                source_cutoff=box.get("source_cutoff"),
                configuration_hash=box.get("configuration_hash"),
                player_attribution_mode=box.get("player_attribution_mode"),
                reconciliation=box.get("reconciliation"))
    return fact

def load_manifest(path, artifacts):
    raw=Path(path).read_bytes()
    m=json.loads(raw)
    models={x["name"]:x["commit"] for x in m["models"]}
    snapshots={v["snapshot_sha256"] for v in m["snapshots"].values()} if "snapshots" in m else {
        v["snapshot_sha256"] for v in m.get("snapshot_pins",{}).values()}
    if m["status"]=="complete" and (m.get("failures") or len(m["results"])!=m["job_count"]):
        raise ValueError("complete manifest has missing or failed chunks")
    if not snapshots:
        raise ValueError("manifest lacks snapshot pins")
    facts=[];seen=set();provenance=[]
    for e in m["results"]:
        if e["status"]!="completed":
            raise ValueError("unexpected result status")
        report=artifacts.report(e)
        game,model,start,count=(e[k] for k in ("game_id","model","seed_start","games"))
        data=report["data_sources"]
        if (report["game_id"]!=game or report["source"]["base_commit"]!=models[model]
                or report["source"].get("producer_worktree_dirty") is not False
                or data["source_snapshot_sha256"] not in snapshots):
            raise ValueError("manifest/report identity mismatch")
        sim=report["simulation"]
        rows=report["summary"]["outcomes"]
        expected=set(range(start,start+count))
        if (sim["requested_games"]!=count or sim["seed_start"]!=start
                or sim["seed_end_inclusive"]!=start+count-1 or len(rows)!=count
                or any(type(r["seed"]) is not int for r in rows)
                or {r["seed"] for r in rows}!=expected):
            raise ValueError("seed census mismatch")
        accepted=0
        for row in rows:
            key=(model,game,row["seed"])
            if key in seen:
                raise ValueError("duplicate seed across chunks")
            seen.add(key)
            f=seed_fact(row,game,model)
            accepted+=f["valid"]
            facts.append(f)
        if accepted!=e["valid_games"]:
            raise ValueError("valid seed count mismatch")
        provenance.append({"model":model,"game_id":game,"seed_start":start,"count":count,
                           "report_sha256":e["report_sha256"],"snapshot_sha256":data["source_snapshot_sha256"]})
    plan=m.get("planned_jobs")
    if plan is not None:
        planned=set()
        for model,game,_,start,count in plan:
            if model not in models or type(start) is not int or type(count) is not int or count<1:
                raise ValueError("invalid planned job")
            keys={(model,game,seed) for seed in range(start,start+count)}
            if planned & keys:
                raise ValueError("overlapping planned jobs")
            planned |= keys
        if len(plan)!=m["job_count"] or not seen<=planned or (m["status"]=="complete" and seen!=planned):
            raise ValueError("plan/result seed mismatch")
    return facts,{"planned_jobs":plan,"manifest":str(path),"sha256":sha(raw),"status":m["status"],"models":models,
                  "failures":m.get("failures",[]),"job_count":m.get("job_count"),
                  "completed_chunks":len(provenance),"chunks":provenance,
                  "runtime_provenance":m.get("runtime_provenance"),"driver_pins":m.get("driver_pins")}

def error_metrics(errors):
    return {"n":len(errors),"mae":statistics.fmean(map(abs,errors)) if errors else None,
            "bias":statistics.fmean(errors) if errors else None,
            "rmse":math.sqrt(statistics.fmean(x*x for x in errors)) if errors else None}

def load_report_dir(root):
    """Adapter: slc_cli simulate reports laid out as <root>/<game dir>/<model>.json.gz (no family manifest).
    Smoke files are skipped. Identity is checked against each report; there are no manifest hashes."""
    facts=[];chunks=[]
    for f in sorted(Path(root).glob("*/*.json.gz")):
        if f.name.endswith(".smoke.json.gz"):
            continue
        raw=gzip.open(f).read(); r=json.loads(raw)
        model=f.name[:-len(".json.gz")]
        game=r["game_id"]
        if r.get("pack",{}).get("model_id") not in (None,model):
            raise ValueError(f"report/model mismatch: {f}")
        rows=r["summary"]["outcomes"]
        if len({x["seed"] for x in rows})!=len(rows):
            raise ValueError(f"duplicate seed: {f}")
        for row in rows:
            facts.append(seed_fact(row,game,model))
        chunks.append({"model":model,"game_id":game,"seeds":len(rows),"report":str(f),"report_sha256":sha(raw),
                       "snapshot_class":r.get("snapshot_class"),"run_class":r.get("run_class"),
                       "snapshot_sha256":r.get("snapshot_sha256")})
    return facts,{"manifest":f"report-dir:{root}","adapter":"slc-report-dir","sha256":None,"status":"adapter",
                  "models":{},"failures":[],"job_count":len(chunks),"completed_chunks":len(chunks),"chunks":chunks,
                  "planned_jobs":None}

def v1c_valid(s, row):
    return (row.get("validation_error") is None and not row.get("error") and s.get("legal_game_complete") is True
            and s.get("autonomous_player_execution_complete") is True and s.get("blocker") is None
            and not s.get("unsupported_rules") and s.get("status") in ("complete_regulation","complete_overtime")
            and s.get("valid_full_game",True) is True and s.get("snapshot_verified",True) is True
            and all(type(s.get(k)) is int and s[k]>=0 for k in ("home_points","away_points")))

def load_v1c_rows(spec):
    """Adapter: V1 Complete rows.jsonl, given as LABEL=PATH. A seed is valid when the game completed;
    the score-quality check is not applied (its pass flag is kept as score_check_passed). No player facts."""
    label,path=spec.split("=",1)
    facts=[];seen=set();failures=[]
    raw=Path(path).read_bytes()
    for line in raw.decode().splitlines():
        r=json.loads(line); s=r.get("summary") or {}
        if r.get("seed") is None:  # a game-level failure before any seed ran (e.g. no verified snapshot)
            failures.append({"game_id":r["game"],"error":str(r.get("error") or r.get("validation_error"))[:300]})
            continue
        key=(r["game"],r["seed"])
        if key in seen:
            raise ValueError(f"duplicate V1 Complete seed {key}")
        seen.add(key)
        facts.append({"game_id":r["game"],"model":label,"seed":r["seed"],"valid":v1c_valid(s,r),
                      "status":s.get("status"),"score_scope":"v1c_complete_no_score_check",
                      "blocker":s.get("blocker"),"error":r.get("error") or r.get("validation_error"),
                      "home_points":s.get("home_points"),"away_points":s.get("away_points"),
                      "score_check_passed":bool(r.get("accepted")),"teams":None,"players":None})
    return facts,{"manifest":f"v1c-rows:{path}","adapter":"v1c-rows","sha256":sha(raw),"status":"adapter",
                  "models":{label:None},"failures":failures,"job_count":None,"completed_chunks":None,"chunks":[],
                  "planned_jobs":None}

def actuals_from_games_csv(path, season, week):
    """Final scores and closing lines from the nflverse games file. Games without a final score are left out."""
    import csv
    raw=Path(path).read_bytes(); out={}; lines={}
    for r in csv.DictReader(raw.decode().splitlines()):
        if r["season"]!=str(season) or r["week"]!=str(week):
            continue
        lines[r["game_id"]]={"spread":float(r["spread_line"]),"total":float(r["total_line"])}
        if r["away_score"]!="":
            out[r["game_id"]]={"source":f"nflverse games.csv sha256 {sha(raw)}","home_points":int(r["home_score"]),
                               "away_points":int(r["away_score"]),"players":{}}
    return out,lines

def game_scoreboard(reports, actual, lines):
    """Model-level game grades over final games: Brier (half tie), margin/total MAE, win/cover/over hit rates."""
    by=defaultdict(list)
    for r in reports:
        g=r.get("game_grade")
        if g:
            by[r["model"]].append(r)
    rows=[]
    for model,rs in by.items():
        k=len(rs); win=[0,0]; cov=[0,0]; ovr=[0,0]
        for r in rs:
            a=actual[r["game_id"]]; am=a["home_points"]-a["away_points"]; at=a["home_points"]+a["away_points"]
            p=r["home_win_or_half_tie_probability"]; m=r["margin"]["mean"]; t=r["total"]["mean"]
            if am!=0 and p!=0.5:
                win[1]+=1; win[0]+=(p>0.5)==(am>0)
            ln=lines.get(r["game_id"])
            if ln:
                if am!=ln["spread"] and m!=ln["spread"]:
                    cov[1]+=1; cov[0]+=(m>ln["spread"])==(am>ln["spread"])
                if at!=ln["total"] and t!=ln["total"]:
                    ovr[1]+=1; ovr[0]+=(t>ln["total"])==(at>ln["total"])
        rows.append({"model":model,"games":k,"game_ids":sorted(r["game_id"] for r in rs),
                     "brier":statistics.fmean(r["game_grade"]["home_win_half_tie_brier"] for r in rs),
                     "margin_mae":statistics.fmean(abs(r["game_grade"]["margin_error"]) for r in rs),
                     "total_mae":statistics.fmean(abs(r["game_grade"]["total_error"]) for r in rs),
                     "points_per_team":statistics.fmean((r["home_points"]["mean"]+r["away_points"]["mean"])/2 for r in rs),
                     "win_right":win,"cover_right":cov,"over_right":ovr,
                     "valid_seeds":sum(r["valid_seeds"] for r in rs),"observed_seeds":sum(r["observed_seeds"] for r in rs)})
    if lines:
        rs=[g for g in actual if g in lines]
        if rs:
            def err(g,f): a=actual[g]; return abs(f(lines[g])-f({"spread":a["home_points"]-a["away_points"],"total":a["home_points"]+a["away_points"]}))
            rows.append({"model":"market (closing line)","games":len(rs),"game_ids":sorted(rs),"brier":None,
                         "margin_mae":statistics.fmean(err(g,lambda x:x["spread"]) for g in rs),
                         "total_mae":statistics.fmean(err(g,lambda x:x["total"]) for g in rs),
                         "points_per_team":statistics.fmean(lines[g]["total"]/2 for g in rs),
                         "win_right":None,"cover_right":None,"over_right":None,"valid_seeds":None,"observed_seeds":None})
    return rows

def summarize(facts, actual=None, markets=()):
    valid=[f for f in facts if f["valid"]]
    n=len(valid)
    out={"observed_seeds":len(facts),"valid_seeds":n,"statuses":dict(Counter(str(f["status"]) for f in facts)),
         "boxscore_seeds":sum(f["players"] is not None for f in valid)}
    if not n:
        return out
    margins=[f["home_points"]-f["away_points"] for f in valid]
    totals=[f["home_points"]+f["away_points"] for f in valid]
    out.update(home_points=stats([f["home_points"] for f in valid]),away_points=stats([f["away_points"] for f in valid]),
               total=stats(totals),margin=stats(margins),
               home_wins=sum(x>0 for x in margins),away_wins=sum(x<0 for x in margins),ties=sum(x==0 for x in margins))
    out["home_win_probability"]=out["home_wins"]/n
    out["home_win_or_half_tie_probability"]=(out["home_wins"]+out["ties"]/2)/n
    if actual:
        h,a=actual["home_points"],actual["away_points"]
        if any(type(x) is not int or x<0 for x in (h,a)):
            raise ValueError("invalid actual final")
        p=out["home_win_or_half_tie_probability"]
        y=1 if h>a else 0 if h<a else 0.5
        out["game_grade"]={"home_win_half_tie_brier":(p-y)**2,"margin_error":statistics.fmean(margins)-(h-a),
                           "total_error":statistics.fmean(totals)-(h+a),"home_error":out["home_points"]["mean"]-h,
                           "away_error":out["away_points"]["mean"]-a}
    team_values=defaultdict(list); player_values=defaultdict(list); meta={}
    for f in valid:
        for side,t in (f["teams"] or {}).items():
            for k,v in t["stats"].items():
                if number(v):
                    team_values[(side,k)].append(v)
        for pid,p in (f["players"] or {}).items():
            identity=(p["team"],p["lp_player_id"])
            if pid in meta and meta[pid]["identity"]!=identity:
                raise ValueError("player identity changed across seeds")
            meta[pid]={"identity":identity,"name":p["name"],"position":p["position"]}
            for k,v in p.items():
                if number(v) and k!="lp_player_id":
                    player_values[(pid,k)].append(v)
    out["team_stats"]={}
    for (side,k),values in sorted(team_values.items()):
        out["team_stats"].setdefault(side,{})[k]=stats(values)
    out["players"]={}
    for (pid,k),values in sorted(player_values.items()):
        out["players"].setdefault(pid,{"name":meta[pid]["name"],"team":meta[pid]["identity"][0],
                                     "lp_player_id":meta[pid]["identity"][1],"stats":{}})["stats"][k]=stats(values)
    if actual:
        grades={};actual_players=actual.get("players",{})
        for fmt,w in FANTASY.items():
            errors=[];missing=[];rows=[]
            for pid,ap in sorted(actual_players.items()):
                av=fantasy(ap.get("stats",{}),w)
                pred=out["players"].get(pid,{}).get("stats",{}).get(fmt,{})
                if av is None or pred.get("n")!=n:
                    missing.append(pid);continue
                if to_db(ap["team"])!=out["players"][pid]["team"]:
                    raise ValueError("actual team mismatch")
                error=pred["mean"]-av
                errors.append(error);rows.append({"gsis_id":pid,"actual":av,"predicted":pred["mean"],"error":error})
            grades[fmt]={"metrics":error_metrics(errors),"missing_ids":missing,"players":rows}
        out["fantasy_grades"]=grades
        stat_grades={}
        for k in sorted({k for fields in PLAYER_FIELDS.values() for k in fields.values()}):
            errors=[]; missing=[]
            for pid,ap in sorted(actual_players.items()):
                av=ap.get("stats",{}).get(k)
                pred=out["players"].get(pid,{}).get("stats",{}).get(k,{})
                if not number(av) or pred.get("n")!=n:
                    missing.append(pid);continue
                if to_db(ap["team"])!=out["players"][pid]["team"]:
                    raise ValueError("actual team mismatch")
                errors.append({"gsis_id":pid,"actual":av,"predicted":pred["mean"],"error":pred["mean"]-av})
            stat_grades[k]={"metrics":error_metrics([r["error"] for r in errors]),"missing_ids":missing,"players":errors}
        out["player_stat_grades"]=stat_grades
    prop=[]
    for q in markets:
        cuts={f.get("source_cutoff") for f in valid}
        if None in cuts or len(cuts)!=1:
            raise ValueError("prop evaluation requires one verified boxscore cutoff")
        def stamp(s):
            value=datetime.fromisoformat(s.replace("Z","+00:00"))
            if value.tzinfo is None:
                raise ValueError("naive market timestamp")
            return value
        if stamp(q["captured_at"])>stamp(next(iter(cuts))):
            raise ValueError("market quote after forecast cutoff")
        pid,k,line=q["gsis_id"],q["stat"],q["line"]
        if not number(line):
            raise ValueError("invalid prop line")
        values=player_values.get((pid,k),[])
        av=(actual or {}).get("players",{}).get(pid,{}).get("stats",{}).get(k)
        result={"quote":q,"n":len(values),"actual":av}
        if len(values)==n:
            over=sum(v>line for v in values);under=sum(v<line for v in values)
            result.update(over=over,under=under,push=n-over-under,
                          p_over_no_push=over/(over+under) if over+under else None)
            if (number(av) and av!=line and result["p_over_no_push"] is not None
                    and (actual or {}).get("players",{}).get(pid,{}).get("played") is True):
                result["brier"]=(result["p_over_no_push"]-int(av>line))**2
        prop.append(result)
    out["props"]=prop
    out["prop_brier"]=stats([p.get("brier") for p in prop])
    return out

def compare_runs(groups):
    """Descriptive common-seed comparisons, not proof of common RNG streams."""
    from itertools import combinations
    output=[]
    for (left,lf),(right,rf) in combinations(sorted(groups.items()),2):
        if left[2]!=right[2]:
            continue
        a={f["seed"]:f for f in lf if f["valid"]}
        b={f["seed"]:f for f in rf if f["valid"]}
        keys=sorted(a.keys() & b.keys())
        if not keys:
            continue
        def total(f): return f["home_points"]+f["away_points"]
        def margin(f): return f["home_points"]-f["away_points"]
        output.append({"left":list(left),"right":list(right),"matched_seed_count":len(keys),
                       "common_rng_stream_verified":False,
                       "total_delta_left_minus_right":stats([total(a[k])-total(b[k]) for k in keys]),
                       "margin_delta_left_minus_right":stats([margin(a[k])-margin(b[k]) for k in keys])})
    return output

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",action="append",default=[])
    p.add_argument("--facts-from",help="prior evaluation directory; regrade compact facts without raw reports")
    p.add_argument("--report-dir",action="append",default=[],help="slc_cli reports as <dir>/<game>/<model>.json.gz (adapter, no manifest)")
    p.add_argument("--v1c-rows",action="append",default=[],help="LABEL=PATH to a V1 Complete rows.jsonl (adapter)")
    p.add_argument("--games-csv",help="nflverse games.csv: final scores and closing lines; needs --season and --week")
    p.add_argument("--season",type=int);p.add_argument("--week",type=int)
    p.add_argument("--root",action="append",default=[])
    p.add_argument("--archive",action="append",default=[])
    p.add_argument("--actuals");p.add_argument("--markets")
    p.add_argument("--out",required=True)
    args=p.parse_args(argv)
    if bool(args.facts_from)==bool(args.manifest or args.report_dir or args.v1c_rows):
        p.error("give --facts-from, or one or more of --manifest/--report-dir/--v1c-rows")
    actual=json.loads(Path(args.actuals).read_bytes()) if args.actuals else {}
    lines={}
    if args.games_csv:
        if args.season is None or args.week is None:
            p.error("--games-csv needs --season and --week")
        csv_actual,lines=actuals_from_games_csv(args.games_csv,args.season,args.week)
        for g,a in csv_actual.items():
            actual.setdefault(g,a)
    market=json.loads(Path(args.markets).read_bytes()) if args.markets else {}
    out=Path(args.out)
    if out.exists():
        raise ValueError("output already exists")
    all_facts=[];manifests=[];groups=defaultdict(list)
    if args.facts_from:
        root=Path(args.facts_from)
        prior=json.loads((root/"summary.json").read_bytes())
        source=root/"seed-facts.jsonl.gz"
        if prior.get("schema")!="lp-nfl-run-evaluation-1" or sha(source.read_bytes())!=prior["seed_facts_sha256"]:
            raise ValueError("compact facts schema/hash mismatch")
        manifests=prior["manifests"]
        with gzip.open(source,"rt",encoding="utf-8") as fh:
            all_facts=[json.loads(line) for line in fh]
    else:
        with ExitStack() as stack:
            artifacts=Artifacts(stack,args.root,args.archive)
            for i,path in enumerate(args.manifest):
                facts,provenance=load_manifest(path,artifacts)
                manifests.append(provenance)
                for f in facts:
                    f["manifest_index"]=i
                    all_facts.append(f)
        for loader,specs in ((load_report_dir,args.report_dir),(load_v1c_rows,args.v1c_rows)):
            for spec in specs:
                facts,provenance=loader(spec)
                i=len(manifests); manifests.append(provenance)
                for f in facts:
                    f["manifest_index"]=i
                    all_facts.append(f)
    planned_by_group=defaultdict(set)
    for i,provenance in enumerate(manifests):
        for model,game,_,start,count in provenance.get("planned_jobs") or []:
            groups[(i,model,game)]
            planned_by_group[(i,model,game)].update(range(start,start+count))
        for failure in provenance["failures"]:
            job=failure.get("job")
            if isinstance(job,list) and len(job)==5:
                groups[(i,job[0],job[1])]
    for f in all_facts:
        groups[(f["manifest_index"],f["model"],f["game_id"])].append(f)
    reports=[]
    for (i,model,game),facts in sorted(groups.items()):
        a=actual.get(game)
        quotes=market.get(game,[])
        if a and not a.get("source"):
            raise ValueError("actuals require source provenance")
        if any(not q.get("source") or not q.get("captured_at") for q in quotes):
            raise ValueError("market quotes require source and capture timestamp")
        plan=planned_by_group.get((i,model,game))
        missing=sorted(plan-{f["seed"] for f in facts}) if plan is not None else None
        reports.append({"manifest_index":i,"model":model,"game_id":game,
                        "planned_seeds":len(plan) if plan is not None else None,
                        "missing_planned_seeds":missing,
                        "score_check_passed":sum(1 for f in facts if f.get("score_check_passed")) if any("score_check_passed" in f for f in facts) else None,
                        **summarize(facts,a,quotes)})
    scoreboard=game_scoreboard(reports,actual,lines)
    out.mkdir(parents=True,exist_ok=False)
    with gzip.open(out/"seed-facts.jsonl.gz","wt",encoding="utf-8") as f:
        for row in all_facts:
            f.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n")
    result={"schema":"lp-nfl-run-evaluation-1","manifests":manifests,"reports":reports,
            "common_seed_comparisons":compare_runs(groups),"game_scoreboard":scoreboard,"closing_lines":lines,
            "games_csv_sha256":sha(Path(args.games_csv).read_bytes()) if args.games_csv else None,
            "actuals_sha256":sha(Path(args.actuals).read_bytes()) if args.actuals else None,
            "markets_sha256":sha(Path(args.markets).read_bytes()) if args.markets else None,
            "seed_facts_sha256":sha((out/"seed-facts.jsonl.gz").read_bytes())}
    (out/"summary.json").write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n")
    md=["# SLC run evaluation","","| Model | Game | Valid / observed | Boxscores | Mean home | Mean away | PPR MAE | Prop Brier |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    def display(x):
        return f"{x:.3f}" if number(x) else "unavailable"
    for r in reports:
        md.append("| "+" | ".join([r["model"],r["game_id"],f'{r["valid_seeds"]}/{r["observed_seeds"]}',
                     str(r["boxscore_seeds"]),display(r.get("home_points",{}).get("mean")),
                     display(r.get("away_points",{}).get("mean")),
                     display(r.get("fantasy_grades",{}).get("ppr",{}).get("metrics",{}).get("mae")),
                     display(r.get("prop_brier",{}).get("mean"))])+" |")
    if scoreboard:
        md+=["","## Game grades (final games only)","",
             "| Model | Games | Brier | Margin MAE | Total MAE | Win right | Cover right | Over right | Points per team | Valid / observed seeds |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        def frac(x): return f"{x[0]}/{x[1]}" if x else "n/a"
        for r in scoreboard:
            md.append("| "+" | ".join([r["model"],str(r["games"]),display(r["brier"]),f'{r["margin_mae"]:.1f}',f'{r["total_mae"]:.1f}',
                      frac(r["win_right"]),frac(r["cover_right"]),frac(r["over_right"]),f'{r["points_per_team"]:.1f}',
                      f'{r["valid_seeds"]}/{r["observed_seeds"]}' if r["valid_seeds"] is not None else "n/a"])+" |")
    for m in manifests:
        md.append(f'\nInput {m["manifest"]}: {m["status"]}; {m["completed_chunks"]}/{m["job_count"]} completed chunks; {len(m["failures"])} failures.')
    md.append("\nMissing facts are not zero. Observed seeds exclude unavailable failed chunks; manifest failure records are preserved. Retrospective runs are not prospective forecasts.")
    (out/"REPORT.md").write_text("\n".join(md)+"\n")
    print(out/"REPORT.md")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
