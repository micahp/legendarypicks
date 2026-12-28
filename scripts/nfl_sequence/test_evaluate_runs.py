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

    def test_unverified_snapshot_full_game_counts(self):
        # Week 15 BAL_PIT V1.5: played in full on a research snapshot, labelled regulation_end_only.
        a=outcome(1,10,17,60)
        a.update(valid_full_game=False,score_scope="regulation_end_only",blocker=None)
        self.assertTrue(seed_fact(a,GAME,"v1.5")["valid"])
        a["complete_game"]=False  # stopped at the end of regulation: still not a final score
        self.assertFalse(seed_fact(a,GAME,"v1.5")["valid"])

    def test_v1c_unverified_snapshot_full_game_counts(self):
        # Week 15 BAL_PIT V1 Complete: full game on the pregame research snapshot.
        from evaluate_runs import v1c_valid
        s={"legal_game_complete":True,"autonomous_player_execution_complete":True,"blocker":None,
           "unsupported_rules":[],"status":"complete_regulation","valid_full_game":True,
           "snapshot_verified":False,"home_points":21,"away_points":17}
        self.assertTrue(v1c_valid(s,{"validation_error":None}))
        self.assertFalse(v1c_valid(dict(s,blocker="x"),{"validation_error":None}))

    def test_report_dir_v1c_rows_and_games_csv(self):
        import gzip
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); out=root/"out"/"13_KC_LA"; out.mkdir(parents=True)
            rep={"game_id":GAME,"pack":{"model_id":"m1"},"summary":{"outcomes":[outcome(1,24,17,50,6),outcome(2,17,24,40,6)]}}
            with gzip.open(out/"m1.json.gz","wt") as fh: json.dump(rep,fh)
            with gzip.open(out/"m1.smoke.json.gz","wt") as fh: json.dump(rep,fh)
            ok={"legal_game_complete":True,"autonomous_player_execution_complete":True,"blocker":None,
                "status":"complete_regulation","home_points":60,"away_points":50}
            rows=[{"game":GAME,"seed":1,"accepted":True,"summary":ok},
                  {"game":GAME,"seed":2,"accepted":False,"summary":dict(ok,home_points=40,away_points=70)},
                  {"game":GAME,"seed":3,"accepted":False,"error":"boom","summary":{}},
                  {"game":"2026_13_X_Y","seed":None,"error":"no verified snapshot"}]
            (root/"rows.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
            (root/"games.csv").write_text("game_id,season,week,away_score,home_score,spread_line,total_line\n"
                                          f"{GAME},2026,13,20,27,3.0,44.5\n2026_13_A_B,2026,13,,,1.0,40.0\n")
            main(["--report-dir",str(root/"out"),"--v1c-rows",f"V1C={root/'rows.jsonl'}",
                  "--games-csv",str(root/"games.csv"),"--season","2026","--week","13","--out",str(root/"eval")])
            s=json.loads((root/"eval"/"summary.json").read_text())
            by={r["model"]:r for r in s["reports"]}
            self.assertEqual(by["m1"]["valid_seeds"],2)           # smoke file skipped
            self.assertEqual(by["V1C"]["observed_seeds"],3)       # seedless failure row is not a seed
            self.assertEqual(by["V1C"]["valid_seeds"],2)          # crash excluded, score check not applied
            self.assertEqual(by["V1C"]["score_check_passed"],1)
            self.assertEqual(s["manifests"][1]["failures"][0]["game_id"],"2026_13_X_Y")
            sb={r["model"]:r for r in s["game_scoreboard"]}
            self.assertAlmostEqual(sb["m1"]["brier"],0.25)        # home share 0.5, home won
            self.assertEqual(sb["m1"]["cover_right"],[0,1])       # mean margin 0 < spread 3, actual 7 > 3: wrong
            self.assertEqual(sb["V1C"]["games"],1)
            self.assertAlmostEqual(sb["market (closing line)"]["margin_mae"],4.0)
            self.assertNotIn("2026_13_A_B",sb["market (closing line)"]["game_ids"])  # not final

if __name__=="__main__":
    unittest.main()
