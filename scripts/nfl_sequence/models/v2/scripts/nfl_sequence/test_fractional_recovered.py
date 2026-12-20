"""Source recovery witnesses for exact V2 game geometry and scramble support."""
import random
import unittest

import e0_single_play as e0
import e1_drive as e1
import field_goal_feasibility as fg
import playcall_model as pm
import reducer
import slc_playcall as slc

STATE = {'offense':'A','defense':'B','dir':1,'quarter':1,'clock':500,'down':2,'togo':0.5,'yl':0.5,'score_diff':0}

def layer():
    sizes = dict(down_dist=24, field=5, score=15, clock=8, score_clock=120, down_field=20, team_down=8)
    a={'artifact_id':slc.ARTIFACT_ID,'teams':['AAA','BBB'],'intercept':100.0,
       'blocks':{k:[0.0]*n for k,n in sizes.items()}}
    a['sha256']=slc._sha(a)
    return slc.PlayCallLayer(a)

def sample(event,index,yards,togo=1):
    return (event, {'game_id':'G','play_id':index,'season':2025,'week':1,'game_date':'2025-01-01',
       'posteam':'AAA','defteam':'BBB','qtr':1,'game_seconds_remaining':890,'down':2,'ydstogo':togo,
       'yardline_100':1,'play_type':'run' if event=='run' else 'pass','yards_gained':yards,
       'qb_scramble':int(event=='run'),'penalty':0,'two_point_attempt':0,'touchdown':0,
       'interception':0,'fumble_lost':0,'sack':0,'complete_pass':int(event=='pass_complete')},6,None)

class Recovered(unittest.TestCase):
    def test_exact_spots(self):
        for yl in (.25,.5,99.5):
            st=dict(STATE,yl=yl,togo=min(1,yl))
            reducer._validate_state(st)
        for invalid in (0,100,float('nan'),True):
            with self.assertRaises(ValueError): reducer._validate_state(dict(STATE,yl=invalid))
        self.assertEqual(reducer.apply_play(dict(STATE,yl=20.5,togo=1.5),'run',.75)[0]['yl'],19.75)
        self.assertEqual(reducer.apply_play(STATE,'run',.5)[1],'touchdown')
        self.assertEqual(reducer.apply_play(dict(STATE,yl=99.5,togo=2),'sack',-.5)[1],'safety')
        self.assertEqual(reducer.apply_play(STATE,'interception',None,spot=99.5)[0]['yl'],99.5)
        self.assertEqual(fg.evaluate(53.25)['kick_distance_yards'],70.25)
        self.assertFalse(fg.evaluate(53.25)['eligible'])
        self.assertEqual(pm.distance_bucket(.25),pm.distance_bucket(1))
        self.assertEqual(pm.distance_bucket(2.5),pm.distance_bucket(3))
    def test_scramble_support_and_real_drive(self):
        for spot in (.25,.5):
            start=dict(STATE,yl=spot,togo=spot)
            for exact in (True,False):
                with self.subTest(spot=spot,exact=exact):
                    rows=[sample('run',i,1,togo=1 if exact else 4) for i in range(25)]
                    current=[sample('pass_complete',900,0)]
                    pool={e0.pool_key(2,spot,spot):current+rows if exact else current}
                    if not exact: pool[e0.pool_key(2,4,1)]=rows
                    s=slc.PlayCallSampler(layer(),side_teams={'A':'AAA','B':'BBB'})
                    s.source_pool=pool
                    s.outcome_backoff_enabled=True
                    s.allow_sparse_cells=True
                    s.scramble_backoff_enabled=True
                    s.scramble_bounds={'max_gain_yards':30,'max_loss_yards':15}
                    s.participant_chooser=lambda *_:{'qb_decision':{'action':'scramble','scramble_probability':1.0}}
                    eligible,rejected=s._legal_scramble_rows([rows[0],sample('run',100,31)],start)
                    self.assertEqual(eligible,[rows[0]])
                    self.assertEqual(rejected,1)
                    plays,terminal=e1.simulate(start,5,pool,'fractional-witness',sampling_policy=s,score_diff=0)
                    self.assertEqual(terminal,'touchdown')
                    self.assertEqual(plays[0]['outcome']['yards_gained'],spot)
                    self.assertEqual(plays[0]['outcome']['sampled_yards_gained'],1)
    def test_rejected_exact_row_not_drawn(self):
        rows=[sample('run',i,1) for i in range(25)]+[sample('run',100,31)]
        s=slc.PlayCallSampler(layer(),side_teams={'A':'AAA','B':'BBB'})
        s.source_pool={e0.pool_key(2,.5,.5):rows}
        s.outcome_backoff_enabled=True
        s.scramble_bounds={'max_gain_yards':30,'max_loss_yards':15}
        s.participant_chooser=lambda *_:{'qb_decision':{'action':'scramble','scramble_probability':1.0}}
        for seed in range(100):
            event,row,_,_=s.sample(random.Random(seed),rows,'A','B',state=STATE)
            self.assertEqual((event,row['yards_gained']),('run',1))

if __name__=='__main__': unittest.main()
