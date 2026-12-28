"""Focused tests. Set GRIDIRON_ROOT for real server and assignment tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[2])]
import coaching_week as c
import autonomous_game as ag
import gridiron_bridge as bridge

ROOT=os.getenv('GRIDIRON_ROOT')
S=dict(team='RSU',opponent='CTU',index=1,quarter=1,clock=890,down=1,togo=10,
       yl=70,margin=0,pending=None)
CAT=dict(version='staff-v1',run=['inside_zone','power_o','jet_sweep','pitch'],
         **{'pass':['slant_flat','stick','mesh','curls','four_verticals','dagger','play_action','smash','flood']},
         defense=['zone','man','zero','double','zone_blitz','man_blitz'],
         tags=['base','switch','flat_first','keep_back'])


class StaffTest(unittest.TestCase):
    def setUp(self):
        self.w=c.Week(c.fixture(),CAT)

    def test_script(self):
        for plan in self.w.plans.values():
            self.assertEqual([stage['day'] for stage in plan['days']],c.DAYS)
            self.assertCountEqual(plan['install'],CAT['run']+CAT['pass'])
            self.assertNotIn('reps',plan)
            self.assertNotIn('budget',plan['days'][2]['output'])
        script=self.w.plans['RSU']['script']
        self.assertEqual(len(script),24)
        self.assertEqual(sum(e['concept'] in CAT['run'] for e in script),12)
        self.assertIsNone(self.w.decide(dict(S,down=3,togo=14))['entry'])
        self.assertEqual(self.w.decide(S)['entry'],0)
        self.w.remove('RSU','starter')
        self.assertTrue(all(script[i]['tag']!='switch' for i in self.w.live['RSU']['pending']))

    def test_legacy_reps_cannot_gate_calls(self):
        for value in (0,14,999):
            source=c.fixture()
            for profile in source['teams'].values():
                profile['reps']=value
            week=c.Week(source,CAT)
            self.assertEqual(week.plans,self.w.plans)
            state=dict(S,box=8,play_clock=10,can_reset=True)
            decision=week.decide(state)
            self.assertEqual(decision,self.w.decide(state))
            self.assertEqual(decision['attack']['concept'],'slant_flat')
            self.assertEqual(set(decision['ranking'][1]),set(CAT['defense'])-{'double'})

    def test_unsupported_tags_stay_unavailable(self):
        week=c.Week(c.fixture(),dict(CAT,tags=['base']))
        for plan in week.plans.values():
            self.assertTrue(all(x['tag']=='base' for x in plan['script']))
        self.assertEqual(week.decide(dict(S,down=3,togo=8))['attack']['tag'],'base')

    def test_cutoff_and_independence(self):
        f=c.fixture()
        f['teams']['CTU']['film'].append(dict(cue='short_threat',id='future',event=1,available=2))
        self.assertEqual(c.Week(f,CAT).plans,self.w.plans)
        f['teams']['RSU']['script']=0
        self.assertEqual(c.Week(f,CAT).defense(S),self.w.defense(S))
        f['teams']['CTU']['film'][0]['event']=4
        with self.assertRaises(ValueError): c.Week(f,CAT)

    def test_commit_and_resume(self):
        d=self.w.decide(S)
        self.w.observe(S,d,dict(snapped=False))
        self.assertEqual(self.w.live['RSU']['pending'][0],0)
        s=dict(S,index=2)
        r=dict(snapped=True,action='run',target=None,pressure=False,yards=-2)
        self.w.observe(s,d,r)
        self.w.observe(s,d,r)
        self.assertEqual(self.w.live['RSU']['pending'][0],1)
        with self.assertRaises(ValueError):self.w.observe(s,d,dict(r,yards=3))
        restored=c.Week.resume(self.w.checkpoint())
        h=dict(S,quarter=3,index=3)
        self.assertEqual(restored.decide(h),self.w.decide(h))
        self.assertEqual(restored.checkpoint(),self.w.checkpoint())
        self.assertFalse(restored.live['RSU']['pending'])

    def test_cadence_and_reset(self):
        state=dict(S,box=8,play_clock=10,can_reset=True,visual_reset=False)
        silent=self.w.decide(state)
        self.assertEqual((silent['cadence'],silent['kind']),('silent','run'))
        self.assertEqual(self.w.decide(dict(state,visual_reset=True))['kind'],'pass')
        src=c.fixture()
        profile=src['teams']['RSU']
        profile['film']=[r for r in profile['film'] if r['cue']!='noise']
        verbal=c.Week(src,CAT).decide(state)
        self.assertEqual((verbal['cadence'],verbal['kind']),('verbal','pass'))
        self.assertEqual(silent['defense'],verbal['defense'])

    def test_try_paths(self):
        # Stop each NFL execution at the unit dispatch, before physics.
        class Dispatch(Exception): pass
        src=object.__new__(ag.AutonomousGameExecution)
        src.staff=self.w
        src.team_by_side={'A':'RSU','B':'CTU'}
        src.teams=['RSU','CTU']
        src.play_index=50
        src.current_score_diff=-99
        def kick(*args):
            raise Dispatch('xp')
        def scrimmage(state,*args):
            self.assertEqual(state['try_margin'],margin)
            raise Dispatch('two')
        src._execute_live_special_teams=kick
        src._prepare_scrimmage_call=scrimmage
        for quarter in (2,4,5):
            for margin in range(-15,16):
                state=dict(S,quarter=quarter,margin=margin,clock=30,pending='xp',scoring_team='A')
                expected='two' if quarter>=4 and margin in (-2,-5,-10,1,5) else 'xp'
                self.assertEqual(self.w.decide(state)['kind'],expected)
                with self.assertRaisesRegex(Dispatch,expected):
                    src.try_after_touchdown(state)

    def test_victory_constraint(self):
        src=object.__new__(ag.AutonomousGameExecution)
        src.staff=self.w
        src.current_score_diff=-6
        state=dict(S,quarter=4,clock=30,down=4,togo=8,yl=20)
        self.assertEqual(src._select_fourth_down(state,'A',120)[0],'go')
        src.current_score_diff=6
        self.assertEqual(src._select_fourth_down(state,'A',120)[0],'field_goal')

    def test_rebind(self):
        s=dict(S,receivers={'WR1':'A','WR2':'B','WR3':'C'})
        for i in range(3):
            state=dict(s,index=i)
            self.w.observe(state,self.w.decide(state),
                           dict(snapped=True,pressure=False,target='WR2',action='pass',yards=8))
        check=dict(s,receivers={'WR1':'B','WR2':'D','WR3':'C'})
        self.assertEqual(self.w.defense(check)[0]['help'],'WR1')
        self.assertIsNone(self.w.defense(dict(s,receivers={'WR1':'A','WR2':'D','WR3':'C'}))[0]['help'])

    @unittest.skipUnless(ROOT,'set GRIDIRON_ROOT')
    def test_real_server(self):
        # Exercise transport and validator without claiming a verified LP launch.
        session=object.__new__(bridge.GridironSession)
        session.proc=subprocess.Popen(['node',str(Path(ROOT)/'engine/autonomous/slc-server.js')],
                                      text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        session.next_id=0
        session.unified=True
        session.player_evaluation_mode='shared_snapshot'
        session.commit='fixture'
        try:
            snap=dict(schedule=dict(scheduled_kickoff_utc='2026-12-27T18:00:00Z',
                                     home_team='RSU',away_team='CTU'),
                      as_of='2026-12-27T16:00:00Z',snapshot_sha256='sample')
            src=c.fixture()
            src['snapshot_sha256']='sample'
            for prof in src['teams'].values():
                for x in prof['film']:
                    x.update(available_at='2026-12-21T16:00:00Z',event_at='2026-12-20T16:00:00Z')
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'staff.json'
                path.write_text(json.dumps(src))
                w=c.from_snapshot(path,snap,session)
            for state in [S,dict(S,team='CTU',opponent='RSU',down=3,togo=10,index=2)]:
                decision=w.decide(state)
                js="""import {buildViewerCall} from './web/autonomous-playbook.js';
                console.log(JSON.stringify(buildViewerCall({concept:process.argv[1]})));"""
                call=json.loads(subprocess.check_output(['node','--input-type=module','-e',js,
                    'inside_zone' if decision['kind']=='run' else 'slant_flat'],cwd=ROOT))
                c.bind(session,call,decision)
                result,_=session.play(call)
                events=result['events']
                signal=next(e for e in events if e['type']=='snap_signal')
                self.assertEqual(signal['channel'],'visual' if state['team']=='RSU' else 'voice')
                self.assertLess(events.index(signal),next(i for i,e in enumerate(events) if e['type']=='snap'))
                with self.assertRaisesRegex(ValueError,'staff snap signal'):
                    c.observe_result(w,call,dict(result,events=[e for e in events if e!=signal]),
                                     dict(staff_state=state,staff_decision=decision))
                c.observe_result(w,call,result,dict(staff_state=state,staff_decision=decision))
            self.assertEqual(len(w.ledger),2)
        finally:
            session.close()


if __name__=='__main__':
    unittest.main()
