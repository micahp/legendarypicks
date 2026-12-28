import copy
import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import bracket_challenge as bc
import bracket_editorial as ed
from routers.brackets import router

CUTOFF="2026-12-05T18:00:00Z"
REVIEW="2026-12-05T18:01:00Z"
PUBLISHED="2026-12-05T18:02:00Z"
NOW=dt.datetime.fromisoformat("2026-12-06T18:00:00+00:00")
PACK=Path(__file__).resolve().parent.parent/"docs/research/cfp-editorial-scouting-2026-12/initial-reviewed-candidate.json"

def field(projected=True):
    teams=[{"id":"61","code":"UGA","name":"Georgia Bulldogs","seed":1,"record":"11-1"}]+[
        {"id":str(i+1000),"code":"T"+str(i),"name":"Fixture "+str(i),"seed":i} for i in range(2,13)]
    m={"id":bc.PROJECTED_ID if projected else "cfp-2026","state":"projected" if projected else "official",
       "season":2026,"source":"https://example.com/test-field","publishedAt":PUBLISHED,"teams":teams}
    if not projected:m.update(lockAt="2026-12-18T23:00:00Z",results={})
    return m

def bundle_and_draft():
    item=json.loads(PACK.read_text())["reports"][0]
    bundle={"version":ed.VERSION,"teamId":"61","teamName":"Georgia Bulldogs","season":2026,
            "asOf":item["asOf"],"facts":item["facts"],"warnings":[]}
    return bundle,item["draft"]

class EditorialTests(unittest.TestCase):
    def test_actual_georgia_candidate_and_linked_evidence(self):
        b,d=bundle_and_draft()
        self.assertEqual(ed.validate_draft(b,d),213)
        self.assertEqual(len(b["facts"]),6)
        self.assertTrue(ed.angles(b))
        report=ed.approved(b,d,"fixture reviewer",REVIEW,"model-assisted")
        team=field()["teams"][0]|{"editorial":report}
        ed.validate_report(team,2026,PUBLISHED)

    def test_future_and_prior_season_rejected(self):
        b,d=bundle_and_draft()
        for mutation in ({"season":2025},{"asOf":"2026-12-06T00:00:00Z"}):
            bad=copy.deepcopy(b);bad["facts"]["reviewed_response"].update(mutation)
            with self.assertRaises(ValueError):ed.validate_draft(bad,d)

    def test_unlinked_rank_only_and_short_drafts_rejected(self):
        b,d=bundle_and_draft()
        b["facts"]["field_seed"]=ed.fact(1,"fixture",CUTOFF,2026)
        for ids in ([],["unknown"],["field_seed"],["reviewed_response","reviewed_response"]):
            bad=copy.deepcopy(d);bad["analysis"][0]["evidenceIds"]=ids
            with self.assertRaises(ValueError):ed.validate_draft(b,bad)
        bad=copy.deepcopy(d);bad["analysis"][0]["text"]="Too short."
        bad["analysis"][1]["text"]="Also too short."
        with self.assertRaises(ValueError):ed.validate_draft(b,bad)

    def test_approval_hash_identity_and_cutoff(self):
        b,d=bundle_and_draft()
        report=ed.approved(b,d,"fixture reviewer",REVIEW,"model-assisted")
        team=field()["teams"][0]|{"editorial":report}
        with self.assertRaises(ValueError):ed.validate_report(team|{"id":"other"},2026,PUBLISHED)
        with self.assertRaises(ValueError):ed.validate_report(team,2025,PUBLISHED)
        with self.assertRaises(ValueError):ed.validate_report(team,2026,CUTOFF)
        for mutation in ("draft","facts","status"):
            bad=copy.deepcopy(team)
            if mutation=="draft":bad["editorial"]["draft"]["headline"]["text"]="Tampered headline"
            elif mutation=="facts":bad["editorial"]["bundle"]["facts"]["reviewed_response"]["value"]["winsSinceAuburn"]=999
            else:bad["editorial"]["review"]["status"]="draft"
            with self.assertRaises(ValueError):ed.validate_report(bad,2026,PUBLISHED)

    def test_capture_current_team_season_and_player_log_cutoffs(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"sports.db"
            c=sqlite3.connect(path)
            c.executescript("""
              CREATE TABLE team_game_results(league,game_id,team,game_date,opponent,score_for,score_against,season);
              CREATE TABLE team_game_stats(league,game_id,team_abbrev,stats,captured_at);
              CREATE TABLE players(id,name);
              CREATE TABLE player_game_logs(id,player_id,league,season,team,game_id,game_date,stats,ingested_at);
            """)
            c.execute("INSERT INTO players VALUES (?,?)",("p1","Fixture Runner"))
            for i,season,date,seen in [(1,2026,"2026-10-01","2026-10-02T00:00:00Z"),(2,2026,"2026-10-08","2026-10-09T00:00:00Z"),(3,2026,"2026-10-15","2026-10-16T00:00:00Z"),(4,2025,"2025-10-15","2025-10-16T00:00:00Z"),(5,2026,"2026-11-15","2026-12-07T00:00:00Z")]:
                gid=str(i)
                for team,opp,for_,against in [("UGA","OPP",28,14),("OPP","UGA",14,28)]:
                    c.execute("INSERT INTO team_game_results VALUES (?,?,?,?,?,?,?,?)",("ncaaf",gid,team,date,opp,for_,against,season))
                    c.execute("INSERT INTO team_game_stats VALUES (?,?,?,?,?)",("ncaaf",gid,team,json.dumps({"rushing_yards":180,"net_passing_yards":220,"turnovers":1}),seen))
                c.execute("INSERT INTO player_game_logs VALUES (?,?,?,?,?,?,?,?,?)",(gid,"p1","ncaaf",season,"UGA",gid,date,'{"rush_yds":100}',seen))
            c.commit();c.close()
            m=field();m["publishedAt"]="2026-12-01T00:00:00Z"
            t=m["teams"][0];t["facts"]={"offPointsPerDrive":ed.fact(2,"fixture",CUTOFF,2025,gameIds=["1","2","3"])}
            b=ed.prepare(m,t,path,CUTOFF)
            self.assertEqual(b["facts"]["record"]["value"],"3-0")
            self.assertEqual(len(b["facts"]["gameResults"]["value"]),3)
            self.assertEqual(b["facts"]["player_rush_yds_1"]["value"]["totalInCapturedLogs"],300)
            self.assertNotIn("offPointsPerDrive",b["facts"])
            self.assertTrue(all(v["season"]==2026 for v in b["facts"].values()))

    def test_projected_to_official_api_and_publication_gate(self):
        b,d=bundle_and_draft()
        report=ed.approved(b,d,"fixture reviewer",REVIEW,"model-assisted")
        with tempfile.TemporaryDirectory() as td:
            path=str(Path(td)/"bracket.db");bc.init_db(path)
            m=field();m["teams"][0]["editorial"]=report
            bc.publish_projected(path,m,NOW)
            with patch.dict(os.environ,{"LP_BRACKETS_DB":path,"LP_BRACKETS_ANONYMOUS_WRITES":"0"}):
                app=FastAPI();app.include_router(router)
                with TestClient(app) as client:
                    url="/api/brackets/cfp-2026"
                    got=client.get(url)
                    self.assertEqual(got.status_code,200)
                    self.assertEqual(got.json()["state"],"projected")
                    self.assertEqual(got.json()["teams"][0]["editorial"]["draft"],d)
                    self.assertFalse(got.json()["writesEnabled"])
                    official=field(False);official["teams"][0]["editorial"]=report
                    bc.publish(path,official,NOW)
                    self.assertEqual(client.get(url).json()["state"],"official")
                    self.assertEqual(client.get(url).json()["teams"][0]["editorial"]["draft"],d)
                    self.assertEqual(client.get(url+"/projected").json()["state"],"projected")
            bad=copy.deepcopy(m);bad["teams"][0]["editorial"]["review"]["status"]="draft"
            with self.assertRaises(ValueError):bc.publish_projected(path,bad,NOW)

if __name__=="__main__":
    unittest.main()
