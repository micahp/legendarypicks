"""Offline, reviewed team capsules. The API never calls a language model.

Evidence belongs to one team, one season and one cutoff. A mechanically valid
draft is not a fact-checked article: only an explicit editorial review publishes it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
from contextlib import closing
from pathlib import Path

VERSION = "team-capsule-v1"
METRICS = {"pass_yds": "passing yards", "pass_td": "passing touchdowns",
           "rush_yds": "rushing yards", "rush_td": "rushing touchdowns",
           "rec_yds": "receiving yards", "rec": "receptions", "rec_td": "receiving touchdowns"}
SECTIONS = ("headline", "analysis", "championshipCase", "vulnerability")
SYSTEM = """Write an original college football team scouting capsule for Legendary Picks.
Use ONLY supplied evidence, not background knowledge or other teams' reports.
Choose the most distinctive football story, not a checklist of numbers. Explain
how the team has won, what could translate to playoff success, and a concrete
vulnerability. Distinguish team scoring from offensive scoring; never infer
scheme or play frequency from yardage, national rank from a partial sample,
current roster/availability from historical participation, or causal effects
from correlations. Explicitly qualify captured samples and any interpretation.
Use named players and coaches only with supporting evidence. No copied publisher
prose. Return JSON only: headline, analysis (2 or 3 paragraph objects),
championshipCase, vulnerability. Each text object is {text,evidenceIds:[...]}.
150-250 words across analysis, championshipCase and vulnerability. Every claim
must be supported by the listed evidence; do not pad or invent. If evidence is
insufficient, return {"status":"insufficient_evidence"}. No markdown."""

def sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()

def instant(s):
    from bracket_challenge import instant as parse
    return parse(s)

def fact(value, source, cutoff, season, **extra):
    return {"value":value, "source":source, "asOf":cutoff, "season":season, **extra}

def player_evidence(db, team, season, cutoff, game_ids):
    """Adapt story_engine's cutoff-safe log query to one team. No roster inference."""
    if not game_ids:
        return {}
    with closing(sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro", uri=True)) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("""SELECT l.id,l.player_id,p.name,l.game_id,l.game_date,l.stats,l.ingested_at
            FROM player_game_logs l JOIN players p ON p.id=l.player_id
            WHERE l.league='ncaaf' AND l.season=? AND l.team=? AND l.game_date<?
            AND julianday(l.ingested_at)<=julianday(?) ORDER BY l.game_date DESC,l.id DESC""",
            (season, team["code"], instant(cutoff).date().isoformat(), cutoff)).fetchall()
    grouped = {}
    for row in rows:
        if str(row["game_id"]) not in game_ids or not row["name"] or row["player_id"] is None:
            continue
        try:
            stats = json.loads(row["stats"])
        except (ValueError, TypeError):
            continue
        if not isinstance(stats, dict):
            continue
        pid = str(row["player_id"])
        group = grouped.setdefault(pid, {})
        gid = str(row["game_id"])
        # Duplicate logs are ambiguous; do not silently double-count.
        if gid in group:
            group[gid] = None
        else:
            group[gid] = (dict(row), stats)
    out = {}
    for key, label in METRICS.items():
        ranked = []
        for pid, logs in grouped.items():
            values = [(r,s[key]) for item in logs.values() if item is not None
                      for r,s in [item] if type(s.get(key)) in (int,float) and math.isfinite(s[key])]
            if len(values)<3 or len(values)!=len(logs):
                continue
            total=sum(v for _,v in values)
            if total<=0:
                continue
            ranked.append((total,pid,values))
        for rank,(total,pid,values) in enumerate(sorted(ranked,key=lambda x:(-x[0],x[1]))[:2],1):
            out[f"player_{key}_{rank}"] = fact(
                {"playerId":pid,"name":values[0][0]["name"],"metric":label,
                 "totalInCapturedLogs":total,"gamesWithStat":len(values),
                 "lastGameDate":values[0][0]["game_date"]},
                "LP player_game_logs (historical participation, not availability)",cutoff,season,
                gameIds=[str(r["game_id"]) for r,_ in values],logIds=[str(r["id"]) for r,_ in values])
    return out

def prepare(manifest, team, db, cutoff, extra=None):
    from bracket_scouting import capture
    season=manifest["season"]
    facts={k:{**v,"season":season} for k,v in capture(db,team,season,cutoff).items()}
    game_ids=set(map(str,facts.get("games",{}).get("gameIds",[])))
    warnings=[]
    try:
        facts.update(player_evidence(db,team,season,cutoff,game_ids))
    except sqlite3.OperationalError:
        warnings.append("Player logs unavailable; do not infer personnel.")
    # Reuse source-stamped current-season drive facts only for the same captured cohort.
    for k,v in team.get("facts",{}).items():
        if k not in facts and k.startswith(("off","def")) and v.get("season")==season and v.get("gameIds") and set(map(str,v["gameIds"]))==game_ids and instant(v["asOf"])<=instant(cutoff):
            facts[k]=v
    for k,v in (extra or {}).items():
        if k in facts:
            raise ValueError("external evidence cannot replace LP fact: "+k)
        facts[k]=v
    # Official field/ranking facts have their own release timestamp; no previous
    # season box-score facts enter the narrative from the tournament manifest.
    release=manifest.get("rankingRelease") or {}
    source=release.get("source") or manifest["source"]
    released=release.get("date") or manifest["publishedAt"]
    for k in ("record","committeeRank","seed"):
        if team.get(k) is not None:
            facts["field_"+k]=fact(team[k],source,released,season)
    bundle={"version":VERSION,"teamId":team["id"],"teamName":team["name"],
            "season":season,"asOf":cutoff,"facts":facts,"warnings":warnings}
    validate_bundle(bundle)
    return bundle

def validate_bundle(bundle):
    if bundle["version"]!=VERSION or not bundle["teamId"] or not bundle["teamName"]:
        raise ValueError("invalid evidence identity")
    cutoff=instant(bundle["asOf"])
    for key,f in bundle["facts"].items():
        if not isinstance(key,str) or not f.get("source") or f.get("value") is None or f.get("season")!=bundle["season"] or instant(f["asOf"])>cutoff:
            raise ValueError("invalid, stale-season or future evidence: "+key)
    sha(bundle)

def angles(bundle):
    """Candidate selection, not prose. Only observable comparisons; no rank claims."""
    f=bundle["facts"]
    v=lambda k:f.get(k,{}).get("value")
    out=[]
    def add(kind,keys):
        if all(k in f for k in keys):out.append({"angle":kind,"evidenceIds":keys})
    if isinstance(v("games"),int) and v("games")>=3:
        add("scoring profile and margin",["games","pointsFor","pointsAgainst"])
        add("specific wins and setbacks",["gameResults"])
        add("ball security",["turnovers","takeaways"])
        add("recent trajectory",["recentRecord","recentMargin","pointsFor","pointsAgainst"])
        add("offensive production versus yards conceded",["rushYards","passYards","oppRushYards","oppPassYards"])
        add("drive finishing",["offPointsPerDrive","offRedZoneRate","defPointsPerDrive","defRedZoneRate"])
        add("drive sustainability",["offThirdDownRate","defThirdDownRate"])
    for k in f:
        if k.startswith("player_"):add("documented player contribution",[k])
    for k in f:
        if k.startswith("reviewed_"):add("reviewed team-specific evidence",[k])
    return out

def validate_draft(bundle,draft):
    validate_bundle(bundle)
    if not isinstance(draft,dict) or set(draft)!=set(SECTIONS):
        raise ValueError("expected complete capsule")
    analysis=draft["analysis"]
    if not isinstance(analysis,list) or not 2<=len(analysis)<=3:
        raise ValueError("expected two or three paragraphs")
    items=[draft["headline"],*analysis,draft["championshipCase"],draft["vulnerability"]]
    for item in items:
        if not isinstance(item,dict) or set(item)!={"text","evidenceIds"}:
            raise ValueError("invalid text object")
        t=item["text"]; ids=item["evidenceIds"]
        if not isinstance(t,str) or not t.strip() or len(t)>3000 or not isinstance(ids,list) or not ids or any(not isinstance(i,str) or i not in bundle["facts"] for i in ids) or len(ids)!=len(set(ids)):
            raise ValueError("unlinked or invalid paragraph")
        if all(i.startswith("field_") for i in ids):
            raise ValueError("rank/seed alone is not scouting evidence")
    if len(items[0]["text"].split())>18:
        raise ValueError("headline too long")
    words=sum(len(i["text"].split()) for i in items[1:])
    if not 150<=words<=250:
        raise ValueError("capsule must contain 150-250 words")
    if len({i["text"].strip().casefold() for i in items})!=len(items):
        raise ValueError("repeated sections")
    return words

def approved(bundle,draft,reviewer,reviewed_at,method):
    validate_draft(bundle,draft)
    if not reviewer.strip() or instant(reviewed_at)<instant(bundle["asOf"]):
        raise ValueError("reviewer and review time required")
    return {"version":VERSION,"bundle":bundle,"evidenceHash":sha(bundle),
            "draft":draft,"review":{"reviewer":reviewer,"at":reviewed_at,
            "method":method,"status":"approved","draftHash":sha(draft)}}

def validate_report(team,season,published_at):
    report=team.get("editorial")
    if report is None:return
    bundle=report["bundle"];draft=report["draft"];review=report["review"]
    if report["version"]!=VERSION or bundle["teamId"]!=team["id"] or bundle["teamName"]!=team["name"] or bundle["season"]!=season:
        raise ValueError("editorial team/season mismatch")
    if instant(bundle["asOf"])>instant(review["at"]) or instant(review["at"])>instant(published_at):
        raise ValueError("editorial review cutoff mismatch")
    if review["status"]!="approved" or not review["reviewer"].strip() or report["evidenceHash"]!=sha(bundle) or review["draftHash"]!=sha(draft):
        raise ValueError("editorial approval or hash mismatch")
    validate_draft(bundle,draft)

def write(path,obj):
    with open(path,"x",encoding="utf8") as h:json.dump(obj,h,indent=2,ensure_ascii=False,allow_nan=False)

def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("prepare");a.add_argument("--manifest",required=True);a.add_argument("--team",required=True);a.add_argument("--sports-db",required=True);a.add_argument("--as-of",required=True);a.add_argument("--extra");a.add_argument("--output",required=True)
    a=sub.add_parser("prepare-field");a.add_argument("--manifest",required=True);a.add_argument("--sports-db",required=True);a.add_argument("--as-of",required=True);a.add_argument("--directory",required=True)
    a=sub.add_parser("attach-reviewed");a.add_argument("--manifest",required=True);a.add_argument("--pack",required=True);a.add_argument("--reviewer",required=True);a.add_argument("--method",choices=["human-authored","model-assisted"],required=True);a.add_argument("--output",required=True)
    a=sub.add_parser("generate");a.add_argument("--bundle",required=True);a.add_argument("--output",required=True)
    a=sub.add_parser("approve");a.add_argument("--bundle",required=True);a.add_argument("--draft",required=True);a.add_argument("--manifest",required=True);a.add_argument("--reviewer",required=True);a.add_argument("--method",choices=["human-authored","model-assisted"],required=True);a.add_argument("--output",required=True)
    a=p.parse_args()
    from bracket_challenge import utcnow
    if a.command=="prepare":
        m=read(a.manifest);t=next(t for t in m["teams"] if t["id"]==a.team)
        if instant(a.as_of)>utcnow():raise ValueError("future evidence cutoff")
        write(a.output,prepare(m,t,a.sports_db,a.as_of,read(a.extra) if a.extra else None))
    elif a.command=="prepare-field":
        m=read(a.manifest)
        if instant(a.as_of)>utcnow():raise ValueError("future evidence cutoff")
        dest=Path(a.directory);dest.mkdir(parents=True,exist_ok=False)
        for t in m["teams"]:
            if not re.fullmatch(r"[A-Za-z0-9_-]+",t["id"]):raise ValueError("invalid filename identity")
            write(dest/(t["id"]+".json"),prepare(m,t,a.sports_db,a.as_of))
    elif a.command=="attach-reviewed":
        m=read(a.manifest);pack=read(a.pack);now=utcnow().isoformat()
        if pack["season"]!=m["season"]:raise ValueError("pack season mismatch")
        for item in pack["reports"]:
            matches=[t for t in m["teams"] if t["id"]==item["teamId"] and t["code"]==item["teamCode"]]
            if len(matches)!=1:raise ValueError("pack team not in field or identity mismatch")
            t=matches[0]
            b={"version":VERSION,"teamId":t["id"],"teamName":t["name"],"season":m["season"],
               "asOf":item["asOf"],"facts":item["facts"],"warnings":[]}
            t["editorial"]=approved(b,item["draft"],a.reviewer,now,a.method)
            validate_report(t,m["season"],now)
        m["publishedAt"]=now
        write(a.output,m)
    elif a.command=="generate":
        b=read(a.bundle);validate_bundle(b)
        candidates=angles(b)
        if not candidates:raise ValueError("no eligible scouting angles")
        # Explicit offline command only. Reuse the existing provider configuration.
        from _core import _llm_chat
        raw=_llm_chat(SYSTEM,json.dumps({"bundle":b,"candidates":candidates},ensure_ascii=False))
        if not raw:raise ValueError("no model response")
        d=json.loads(raw.strip());validate_draft(b,d);write(a.output,d)
    else:
        b=read(a.bundle);d=read(a.draft);m=read(a.manifest)
        now=utcnow().isoformat()
        t=next(t for t in m["teams"] if t["id"]==b["teamId"])
        t["editorial"]=approved(b,d,a.reviewer,now,a.method)
        # Ranking release remains unchanged; this is a new manifest publication.
        m["publishedAt"]=now
        validate_report(t,m["season"],now)
        write(a.output,m)

if __name__=="__main__":
    main()
