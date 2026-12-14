import hashlib
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from evaluate_runs import main, seed_fact, summarize

GAME="2026_13_KC_LA"
GSIS="00-0038134"
COMMIT="a"*40
SNAP="b"*64

def outcome(seed, home, away, rush, schema=3):
    return {"seed":seed,"valid_full_game":True,"complete_game":True,
            "score_scope":"valid_final","status":"complete_regulation",
            "home_points":home,"away_points":away,
            "boxscore":{"schema":f"lp-nfl-slc-boxscore-{schema}","seed":seed,
                        "game_id":GAME,"home_team":"LA","away_team":"KC","source_cutoff":"2026-12-03T05:43:41Z",
                        "teams":[{"home_away":"home","team":"LA","stats":{"points":home,"drives":10}},
                                 {"home_away":"away","team":"KC","stats":{"points":away,"drives":11}}],
                        "players":[{"stable_player_id":GSIS,"identity_namespace":"nfl_gsis_id",
                                    "name":"Kenneth Walker III","team":"KC","lp_player_id":23131,
                                    "passing":{"att":0,"comp":0,"yds":0,"td":0,"int":0,"sacked":0,"sack_yds":0},
                                    "rushing":{"att":10,"yds":rush,"td":0},
                                    "receiving":{"tgt":0,"rec":0,"yds":0,"td":0},
                                    "miscellaneous":{"fumbles_lost":0}}]}}

class EvaluationTests(unittest.TestCase):
    def test_archive_manifest_to_report_and_grades(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            rows=[outcome(1,10,17,20),outcome(2,20,10,100,6)]
            report={"game_id":GAME,"source":{"base_commit":COMMIT,"producer_worktree_dirty":False},
                    "data_sources":{"source_snapshot_sha256":SNAP},
                    "simulation":{"requested_games":2,"seed_start":1,"seed_end_inclusive":2},
                    "summary":{"outcomes":rows}}
            chunk=root/"chunk.json"
            chunk.write_text(json.dumps(report))
            m={"models":[{"name":"v1","commit":COMMIT}],"snapshot_pins":{"snapshot":{"snapshot_sha256":SNAP}},
               "status":"complete","job_count":1,"planned_jobs":[["v1",GAME,"snapshot",1,2]],"failures":[],
               "results":[{"out":"/no/such/host/chunk.json","report_sha256":hashlib.sha256(chunk.read_bytes()).hexdigest(),
                           "game_id":GAME,"model":"v1","status":"completed","seed_start":1,"games":2,"valid_games":2}]}
            manifest=root/"manifest.json";manifest.write_text(json.dumps(m))
            archive=root/"runs.tar.gz"
            with tarfile.open(archive,"w:gz") as f:
                f.add(chunk,arcname="runs/v1/chunk.json")
            chunk.unlink()
            actual_stats={"passing_yards":0,"passing_tds":0,"interceptions":0,"rushing_yards":60,"rushing_tds":0,
                          "receiving_yards":0,"receiving_tds":0,"receptions":0,"fumbles_lost":0}
            actual=root/"actual.json";actual.write_text(json.dumps({GAME:{"source":"fixture official gamebook",
                "home_points":10,"away_points":17,"players":{GSIS:{"team":"KC","played":True,"stats":actual_stats}}}}))
            quotes=root/"quotes.json";quotes.write_text(json.dumps({GAME:[{"source":"fixture","captured_at":"2026-12-03T00:00:00Z",
                "gsis_id":GSIS,"stat":"rushing_yards","line":50}]}))
            out=root/"evaluation"
            main(["--manifest",str(manifest),"--archive",str(archive),"--actuals",str(actual),"--markets",str(quotes),"--out",str(out)])
            s=json.loads((out/"summary.json").read_text())["reports"][0]
            self.assertEqual(s["valid_seeds"],2)
            self.assertEqual(s["players"][GSIS]["stats"]["rushing_yards"]["mean"],60)
            self.assertEqual(s["fantasy_grades"]["ppr"]["metrics"]["mae"],0)
            self.assertEqual(s["game_grade"]["home_win_half_tie_brier"],0.25)
            self.assertEqual(s["props"][0]["brier"],0.25)
            self.assertTrue((out/"seed-facts.jsonl.gz").exists())
            self.assertEqual(s["planned_seeds"],2)
            self.assertEqual(s["missing_planned_seeds"],[])
            regraded=root/"regraded"
            archive.unlink()
            main(["--facts-from",str(out),"--actuals",str(actual),"--markets",str(quotes),"--out",str(regraded)])
            self.assertEqual(json.loads((regraded/"summary.json").read_text())["reports"][0],s)
            # Recreate archive for integrity refusal test.
            chunk.write_text(json.dumps(report))
            with tarfile.open(archive,"w:gz") as fh:
                fh.add(chunk,arcname="runs/v1/chunk.json")
            chunk.unlink()
            # Tampered hash must not produce an evaluation.
            m["results"][0]["report_sha256"]="0"*64
            manifest.write_text(json.dumps(m))
            with self.assertRaisesRegex(ValueError,"hash-mismatched"):
                main(["--manifest",str(manifest),"--archive",str(archive),"--out",str(root/"bad")])
            self.assertFalse((root/"bad").exists())

    def test_missing_is_not_zero(self):
        a=outcome(1,10,17,60);b=outcome(2,20,10,100)
        b["boxscore"]["players"]=[]
        s=summarize([seed_fact(a,GAME,"v1"),seed_fact(b,GAME,"v1")])
        self.assertEqual(s["players"][GSIS]["stats"]["rushing_yards"]["n"],1)
        self.assertEqual(s["players"][GSIS]["stats"]["rushing_yards"]["mean"],60)

    def test_scope_and_score_checks(self):
        a=outcome(1,10,17,60)
        a["score_scope"]="release_validated_final"
        self.assertFalse(seed_fact(a,GAME,"v1.7")["valid"])
        a["forecast_release_validated"]=True
        self.assertTrue(seed_fact(a,GAME,"v1.7")["valid"])
        a["boxscore"]["teams"][0]["stats"]["points"]=11
        with self.assertRaisesRegex(ValueError,"score/side"):
            seed_fact(a,GAME,"v1.7")

if __name__=="__main__":
    unittest.main()
