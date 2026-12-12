import datetime as dt,json,sqlite3,unittest,tempfile,os
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import bracket_challenge as bc
from routers.brackets import router
from bracket_scouting import capture,drive_evidence
from publish_brackets import refresh_results
from fbs_bracket_forecast import candidates

PRE=dt.datetime(2026,12,10,tzinfo=dt.timezone.utc); POST=dt.datetime(2026,12,19,tzinfo=dt.timezone.utc)

def field():
    return {'id':'cfp-2026','season':2026,'state':'official','source':'https://example.com/test-fixture','publishedAt':'2026-12-06T12:00:00Z','lockAt':'2026-12-18T23:00:00Z','teams':[{'id':str(i),'name':f'Fixture {i}','code':f'T{i}','seed':i} for i in range(1,13)],'results':{},'fixtures':{'r1-0':'fixture-game'},'slotKickoffs':{g:'2026-12-20T00:00:00Z' for g,_,_ in bc.draw([{'seed':i,'id':str(i)} for i in range(1,13)])}}

def projected():
    teams=[{'id':f'p{i}','name':f'Proj {i}','code':f'P{i}','seed':i,'committeeRank':i if i<=11 else None,'record':'10-2' if i>1 else '11-1','logo':'https://a.espncdn.com/i/teamlogos/ncaa/500/61.png','facts':{'committeeRank':{'value':i if i<=11 else None,'asOf':'2026-12-01T19:12:00-06:00','source':'fixture'}}} for i in range(1,13)]
    return {'id':bc.PROJECTED_ID,'season':2026,'factsSeason':2025,'state':'projected','source':'https://example.com/test-projection','publishedAt':'2026-12-01T19:12:00-06:00','teams':teams,'rankingRelease':{'date':'2026-12-01T19:12:00-06:00','source':'https://example.com/test-rankings','note':'fixture'}}

class ProjectedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=str(Path(self.tmp.name)/'brackets.db');bc.init_db(self.path);self.p=projected();self.d=bc.draw(self.p['teams'])
        self.env=patch.dict(os.environ,{'LP_BRACKETS_DB':self.path,'LP_BRACKETS_ANONYMOUS_WRITES':'1'});self.env.start();self.addCleanup(self.env.stop)
        self.clock=patch('bracket_challenge.utcnow',return_value=PRE);self.clock.start();self.addCleanup(self.clock.stop)
        app=FastAPI();app.include_router(router);self.client=TestClient(app);self.url='/api/brackets/cfp-2026'
    def test_default_to_projected_before_official(self):
        bc.publish_projected(self.path,self.p,PRE)
        r=self.client.get(self.url);self.assertEqual(r.json()['state'],'projected');self.assertFalse(r.json()['writesEnabled']);self.assertEqual(len(r.json()['teams']),12)
        self.assertEqual(self.client.get(self.url+'/projected').status_code,200)
    def test_projected_rejects_competition_fields_and_future(self):
        bad=self.p|{'lockAt':'2026-12-18T23:00:00Z'};self.assertRaises(ValueError,bc.validate_projected_manifest,bad)
        self.assertRaises(ValueError,bc.validate_projected_manifest,self.p|{'results':{}})
        self.assertRaises(ValueError,bc.validate_projected_manifest,self.p|{'fixtures':{'r1-0':'x'}})
        self.assertRaises(ValueError,bc.validate_projected_manifest,self.p|{'model':{'id':'m','source':'s','artifact':'a','asOf':'2026-11-01T00:00:00Z','probabilities':{}}})
        self.assertRaises(ValueError,bc.publish_projected,self.path,self.p|{'publishedAt':'2027-01-01T00:00:00Z'},PRE)
    def test_projected_teams_and_facts_may_refresh(self):
        bc.publish_projected(self.path,self.p,PRE);later=dict(self.p);later['teams']=[{**t,'seed':s} for t,s in zip(self.p['teams'],range(12,0,-1))];later['publishedAt']='2026-12-05T17:00:00Z'
        bc.publish_projected(self.path,later,PRE)
        with closing(sqlite3.connect(self.path)) as c:self.assertEqual(bc.load_projected(c)['teams'][0]['seed'],12)
    def test_no_entries_or_leaderboard_for_projected(self):
        bc.publish_projected(self.path,self.p,PRE)
        self.assertEqual(self.client.post(self.url+'/entries',json={'name':'Fan','picks':{'r1-0':'p8'},'requestId':'a'*36}).status_code,400)
        self.assertEqual(self.client.post(self.url+'/groups',json={'name':'Pool'}).status_code,400)
        self.assertEqual(self.client.get(self.url+'/leaderboard').status_code,404)
    def test_official_supersedes_projected(self):
        bc.publish_projected(self.path,self.p,PRE);m=field();bc.publish(self.path,m,PRE)
        r=self.client.get(self.url).json();self.assertEqual(r['state'],'official');self.assertTrue(r['projectedAvailable']);self.assertTrue(r['entriesOpen'])
        self.assertEqual(self.client.get(self.url+'/projected').json()['state'],'projected')

class BracketTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=str(Path(self.tmp.name)/'brackets.db');bc.init_db(self.path)
        self.m=field();self.d=bc.draw(self.m['teams']);self.chalk=bc.model_picks(self.d,{k:1. for k in candidates(self.m)});self.other=bc.model_picks(self.d,{k:0. for k in candidates(self.m)});self.env=patch.dict(os.environ,{'LP_BRACKETS_DB':self.path,'LP_BRACKETS_ANONYMOUS_WRITES':'1'});self.env.start();self.addCleanup(self.env.stop)
        self.clock=patch('bracket_challenge.utcnow',return_value=PRE);self.clock.start();self.addCleanup(self.clock.stop);app=FastAPI();app.include_router(router);self.client=TestClient(app);self.url='/api/brackets/cfp-2026'
    def publish(self):bc.publish(self.path,self.m,PRE)
    def entry(self,picks=None,group=None,req='a'*36,name='Fan'):
        return self.client.post(self.url+'/entries',json={'name':name,'picks':picks or self.chalk,'group':group,'requestId':req})
    def test_pending_and_disabled(self):
        self.assertEqual(self.client.get(self.url).json()['state'],'awaiting_field');self.assertEqual(self.entry().status_code,400);self.publish()
        with patch.dict(os.environ,{'LP_BRACKETS_ANONYMOUS_WRITES':'0'}):self.assertEqual(self.entry().status_code,503)
    def test_group_isolation_and_immutable_entries(self):
        self.publish();g=self.client.post(self.url+'/groups',json={'name':'Friends','private':True}).json()['id'];self.assertEqual(self.client.get(self.url+'/groups').json(),[])
        a=self.entry(group=g);self.assertEqual(a.status_code,201);self.assertEqual(self.entry(group=g).json(),a.json());self.assertEqual(self.entry(self.other,g).status_code,400)
        self.assertEqual(self.client.get(self.url+'/leaderboard').json()['entryCount'],0);self.assertIsNone(self.client.get(self.url+'/leaderboard',params={'group':g}).json()['standings'][0]['picks'])
        self.assertEqual(self.entry(group='bad',req='b'*36).status_code,400)
    def test_lock_results_and_paths(self):
        self.publish();a=self.entry().json()['id'];b=self.entry(self.other,req='b'*36,name='Other').json()['id'];self.clock.stop();self.clock=patch('bracket_challenge.utcnow',return_value=POST);self.clock.start()
        self.assertEqual(self.entry(req='c'*36).status_code,400);self.assertEqual(self.entry().json()['id'],a)
        self.m['results']=self.chalk;bc.publish(self.path,self.m,POST);board=self.client.get(self.url+'/leaderboard',params={'entry':a}).json();self.assertEqual(board['standings'][0]['score'],280);self.assertEqual(board['perfectCount'],1);self.assertEqual(board['path']['soleWins'],1);self.assertEqual(board['path']['maxPossible'],280)
        self.m['results']=self.other;bc.publish(self.path,self.m,POST);board=self.client.get(self.url+'/leaderboard',params={'entry':a}).json();self.assertEqual(board['standings'][0]['id'],b);self.assertEqual(board['path']['soleWins'],0)
    def test_illegal_picks_and_frozen_field(self):
        self.publish();self.assertEqual(self.entry({'r4-0':'1'}).status_code,400);self.entry();self.m['teams'][0]['id']='99';self.assertRaises(ValueError,bc.publish,self.path,self.m,PRE)
    def test_model_frozen_and_all_pairs(self):
        probs={k:.7 for k in candidates(self.m)};self.assertEqual(len(probs),66);self.m['model']={'id':'fixture-model','source':'synthetic test','artifact':'fixture','asOf':'2026-12-06T00:00:00Z','probabilities':probs};self.publish();self.entry();self.assertEqual(len(self.client.get(self.url+'/leaderboard').json()['standings']),2);self.m['model']['probabilities'][next(iter(probs))]=.6;self.assertRaises(ValueError,bc.publish,self.path,self.m,PRE)
    def test_missing_model_matchup_rejected(self):
        self.m['model']={'id':'fixture','source':'synthetic','artifact':'fixture','asOf':'2026-12-06T00:00:00Z','probabilities':{}};self.assertRaises(ValueError,bc.publish,self.path,self.m,PRE)
    def test_all_scenarios(self):
        p=list(bc.possibilities(self.d,{}));self.assertEqual(len(p),2048);self.assertEqual(sum(w for _,w in p),1);self.assertEqual(len({bc.dump(x) for x,_ in p}),2048)
    def test_scoreboard_adapter_actual_shape(self):
        db=Path(self.tmp.name)/'sports.db';c=sqlite3.connect(db);c.execute('CREATE TABLE scoreboard_snapshots(league,game_id,payload,fetched_at)');raw={'state':'post','status':'Final','completed':True,'season_type':3,'home':{'abbrev':'T8','score':28},'away':{'abbrev':'T9','score':14}};c.execute('INSERT INTO scoreboard_snapshots VALUES (?,?,?,?)',('ncaaf','fixture-game',json.dumps(raw),'2026-12-19'));c.commit();self.assertEqual(refresh_results(self.m,db)['results'],{'r1-0':'8'});self.assertEqual(self.m['finalScores'],{'r1-0':{'8':28,'9':14}});bc.validate_manifest(self.m);raw['home']['abbrev']='T1';c.execute('UPDATE scoreboard_snapshots SET payload=?',(json.dumps(raw),));c.commit();self.assertRaises(ValueError,refresh_results,self.m,db);c.close()
    def test_final_scores_require_valid_participants_and_winner(self):
        self.m['results']={'r1-0':'8'}
        for scores in ({'8':14,'9':28},{'8':28,'1':14},{'8':-1,'9':0},{'8':28,'9':28},{'8':True,'9':0}):
            self.m['finalScores']={'r1-0':scores}
            self.assertRaises(ValueError,bc.validate_manifest,self.m)
        self.m['finalScores']={'r1-0':{'8':28,'9':14}}
        bc.validate_manifest(self.m)
    def test_drive_evidence_requires_matching_complete_cohort(self):
        rows=[{'game_id':'g1','pos_team':'1','off_points_per_drive':2.5,'off_third_down_rate':.4},{'game_id':'g2','pos_team':'1','off_points_per_drive':3.5,'off_third_down_rate':.6}]
        self.assertEqual(drive_evidence(rows,'1',['g1','g2','g3'],self.m['publishedAt'],'fixture'),{})
        facts=drive_evidence(rows,'1',['g1','g2'],self.m['publishedAt'],'fixture');self.assertEqual(facts['offPointsPerDrive']['value'],3.0);self.assertEqual(facts['offThirdDownRate']['value'],.5)
    def test_scout_capture_cutoff_and_reciprocity(self):
        db=Path(self.tmp.name)/'sports.db';c=sqlite3.connect(db);c.executescript('CREATE TABLE team_game_results(league,game_id,team,game_date,opponent,score_for,score_against,season); CREATE TABLE team_game_stats(league,game_id,team_abbrev,stats,captured_at);');
        for gid,day,cap in [('g1','2026-11-20','2026-11-21T00:00:00Z'),('g2','2026-11-27','2026-12-20T00:00:00Z')]:
            for team,opp,sf,sa in [('T1','T2',28,14),('T2','T1',14,28)]:
                c.execute('INSERT INTO team_game_results VALUES (?,?,?,?,?,?,?,?)',('ncaaf',gid,team,day,opp,sf,sa,2026));c.execute('INSERT INTO team_game_stats VALUES (?,?,?,?,?)',('ncaaf',gid,team,json.dumps({'rushing_yards':150,'net_passing_yards':220}),cap))
        c.commit();c.close();facts=capture(db,self.m['teams'][0],2026,self.m['publishedAt']);self.assertEqual(facts['record']['value'],'1-0');self.assertEqual(facts['rushYards']['gameIds'],['g1']);self.assertNotIn('turnovers',facts)
if __name__=='__main__':unittest.main()
