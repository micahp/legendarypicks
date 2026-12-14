"""Independent exact-game record reconciliation (read-only).

No game_state, game_lifecycle, game_stats, reducer, contract validators, or
executor imports. The existing independent exact down checker is reused.
Reconstruct the chronological ledger from drive order and free-kick gaps.
This is consistency of recorded evidence, not proof of unseen physics.
"""
from collections import Counter, defaultdict
import math
import exact_scrimmage_check as downs

VERSION='exact-game-reconciliation-v1'
LIFECYCLE='nfl-2026-lifecycle-v1'
TEAMS=('A','B')
POSSESSION=('turnover','turnover_on_downs','punt')
LATE=(2,4,5)
PERIOD_END={2:'halftime',4:'end_of_regulation',5:'end_of_overtime'}
CORE=('run','pass_complete','pass_incomplete','interception','sack','fumble_lost')


def other(t):
    if t not in TEAMS:raise ValueError('invalid team')
    return 'B' if t=='A' else 'A'


def equal(a,b):
    if type(a) in (int,float) and type(b) in (int,float):
        return math.isfinite(a) and math.isfinite(b) and abs(a-b)<1e-8
    if isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
        return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
    if isinstance(a,dict) and isinstance(b,dict):
        return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
    return type(a)==type(b) and a==b


def series(s):
    return (s['offense_team'],s['defense_team'],s['down'],s['yardline_100'],s['yards_to_go'])


def new_series(t,y):
    if type(y) not in (int,float) or not 0<y<100:raise ValueError('illegal restart spot')
    return (t,other(t),1,y,min(10,y))


def points(s):
    return (s['home_score'],s['away_score'])


def timeouts(s):
    return (s['home_timeouts'],s['away_timeouts'])


def project(y):
    return int(y) if y in (0,100) else min(99,max(1,math.floor(y+.5)))


def role_id(v):
    return v.get('player_id') if isinstance(v,dict) and v.get('status')=='named' else None


def award_spot(ev,raw,kicker,receiver):
    """Independent free-kick award using the typed facts and raw terminal geometry."""
    k=ev['kick']; res=k['result']; start=ev['legal_before']
    if (start['offense'],start['defense'])!=(kicker,receiver) or k['kicking_team']!=kicker or k['receiving_team']!=receiver:
        raise ValueError('kick teams disagree with legal before')
    if ev.get('scoring') or res=='period_expired':return None
    side=k['possession_after']
    if side not in ('kicking_team','receiving_team'):raise ValueError('unknown kick possession')
    team=kicker if side=='kicking_team' else receiver
    dead=ev['legal_dead_ball_yardline_100']; restart=ev['legal_restart_yardline_100']
    if res=='touchback' or (res=='muff' and k.get('receiving_restart_spot')):
        # 2026 rule distinguishes landing-zone contact and midfield kicks.
        landing=k.get('landing_zone_touched')
        expected=80 if (landing is True or start['yardline_100']==50 or
                        landing is None and k['kind']=='safety_kick') else 65
        if restart!=expected or dead!=0 or team!=receiver:raise ValueError('touchback award')
        return new_series(team,expected)
    x=raw['dead_ball_at']['x']
    if not equal(dead,min(100,max(0,100-x))):raise ValueError('kick raw dead-ball spot')
    oob=k.get('kickoff_oob')
    if oob:
        if team!=receiver:raise ValueError('out-of-bounds possession')
        if oob['choice']=='at_distance_from_kick':
            expected=100-start['yardline_100']+oob['distance_yards']
        elif oob['choice'] in ('at_out_of_bounds_spot','at_short_landing_spot','at_inbounds_spot'):
            expected=100-dead
        else:
            # Do not silently treat an unknown choice as the exit spot.
            raise ValueError('unsupported kickoff award choice:'+str(oob['choice']))
        if not equal(expected,restart):raise ValueError('kick out-of-bounds award')
        return new_series(team,expected)
    if restart is not None:raise ValueError('unexpected restart override')
    return new_series(team,dead if team==kicker else 100-dead)


class Audit:
    def __init__(self,record):
        self.r=record
        self.findings=[]
        self.at='game'
        self.q,self.clock=1,900
        self.score=[0,0];self.to=[3,3];self.ball=None
        self.warned=set();self.untimed=False;self.seq=0
        self.pending=None
        self.ot_receiver=None;self.ot_opportunities=set();self.ot_possessions=[]
        self.ot_first_scored=False;self.final=False
        self.team={t:Counter() for t in TEAMS}
        self.actors=defaultdict(Counter);self.actor_side={}
        self.checked=Counter()
        self.expected_awards=[]
        self.expected_kicks=[]
        self.expected_series=[]
        self.period_edges=[]
        ledger=record['ledger']
        winner=ledger['winner'];loser=ledger['loser'];choice=ledger['winner_choice']
        self.need(winner in TEAMS and loser==other(winner) and choice in ('receive','defer'),'coin_toss')
        receiver=winner if choice=='receive' else loser
        self.open_receiver=receiver
        self.pending=('half_start',other(receiver),receiver)
        # The existing authored end choices: opposite in Q1/Q2 and Q3/Q4.
        self.a_dir=[1 if other(receiver)=='A' else -1,1 if receiver=='A' else -1,
                    1 if other(receiver)=='A' else -1,1 if receiver=='A' else -1]

    def need(self,condition,code,detail=None):
        if not condition:
            self.findings.append({'location':self.at,'code':code,**({'detail':str(detail)} if detail is not None else {})})

    def same(self,actual,expected,code):
        self.need(equal(actual,expected),code,f'actual={actual!r}; expected={expected!r}')

    def step_period(self):
        if self.clock!=0 or self.untimed or self.final:return
        if self.q in (1,3):
            self.period_edges.append((self.q,self.q+1))
            self.q+=1;self.clock=900
        elif self.q==2:
            self.period_edges.append((2,3))
            self.q,self.clock=3,900
            self.to=[3,3];self.ball=None
            self.pending=('half_start',self.open_receiver,other(self.open_receiver))
        elif self.q==4:
            self.ball=None;self.pending=None
            if self.score[0]!=self.score[1]:self.final=True
            else:
                ot=self.r.get('overtime')
                if not ot:
                    self.need(bool(self.r.get('blocker')),'missing_overtime')
                    return
                winner,choice=ot['toss_winner'],ot['first_possession_choice']
                self.need(winner in TEAMS and choice in ('kick','receive'),'ot_coin_toss')
                receiver=winner if choice=='receive' else other(winner)
                self.same((ot['receiving_team'],ot['kicking_team']),(receiver,other(receiver)),'ot_teams')
                self.same(ot['regulation_points'],dict(zip(TEAMS,self.score)),'ot_regulation_points')
                self.ot_receiver=receiver
                self.pending=('overtime_start',other(receiver),receiver)
                self.period_edges.append((4,5))
                self.q,self.clock=5,600;self.to=[2,2]
                self.a_dir.append(1 if other(receiver)=='A' else -1)
        else:
            self.ball=None;self.pending=None;self.final=True

    def possession(self,ball):
        if ball is not None:self.expected_series.append((self.q,self.clock,ball))
        if self.q==5 and ball and self.clock>0:
            # Second possession must actually finish, not merely start.
            if len(set(self.ot_possessions))==2 and self.score[0]!=self.score[1]:
                self.final=True;self.ball=None;return
            self.ot_possessions.append(ball[0])
            self.ot_opportunities.add(ball[0])
        self.ball=ball

    def warning(self,before,after,marked,transition):
        expected=self.q in LATE and self.q not in self.warned and before>120>=after>0
        self.same(bool(marked),expected,'two_minute_warning')
        self.same(any(x.get('kind')=='automatic_two_minute_warning' for x in transition.get('stoppages',[])),expected,'warning_stop')
        if expected:self.warned.add(self.q)

    def score_event(self,kind,team,credit,source):
        self.need(team in TEAMS,'score_team')
        if team not in TEAMS:return
        credit=credit or {}
        i=TEAMS.index(team);j=1-i
        base={'touchdown':6,'field_goal':3,'safety':2}[kind]
        self.score[i]+=base
        self.team[team][{'touchdown':'touchdowns','field_goal':'_field_goal_score','safety':'safeties'}[kind]]+=1
        self.expected_awards.append((kind,team,tuple(self.score)))
        tr=credit.get('try');opp=credit.get('opponent_points',0)
        total=base
        if kind=='touchdown':
            if tr is not None:
                self.need(tr.get('kind') in ('extra_point','two_point') and type(tr.get('made')) is bool,'try_shape')
                add=(1 if tr.get('kind')=='extra_point' else 2) if tr.get('made') else 0
                self.need(type(opp) is int and opp in (0,2) and not (add and opp),'try_points')
                self.same(tr.get('opponent_points',0),opp,'try_opponent_credit')
                field='extra_point_result' if tr.get('kind')=='extra_point' else 'two_point_conv_result'
                # Actual publisher fields are checked by the existing game validator.
                self.score[i]+=add;self.score[j]+=opp;total+=add
                self.expected_awards.append(('try',team,tuple(self.score)))
                prefix=tr['kind']
                self.team[team][prefix+'_att']+=1;self.team[team][prefix+'_made']+=int(tr['made'])
                if prefix=='extra_point':
                    self.actor(tr.get('kicker_id'),team,'kicking','extra_point_att',1)
                    self.actor(tr.get('kicker_id'),team,'kicking','extra_point_made',int(tr['made']))
                else:
                    for pid in set(tr.get('try_actor_ids',[])):
                        self.actor(pid,team,'miscellaneous','two_point_att',1)
                        self.actor(pid,team,'miscellaneous','two_point_made',int(tr['made']))
            else:
                margin=self.score[i]-self.score[j]
                omitted=source.get('try_source')=='not_attempted_game_ends'
                blocked=source.get('try_blocker') and source.get('try_blocker')==self.r.get('blocker')
                permitted=(self.q in (4,5) and self.clock==0 and abs(margin)>2 or
                           self.q==5 and len(self.ot_opportunities)==2 and (margin>0 or margin<-2) or
                           self.q==5 and self.ot_receiver==other(team) and len(self.ot_possessions)<=1)
                self.need(bool(blocked or (omitted and permitted)),'missing_required_try')
            if self.q==5 and len(self.ot_possessions)==1 and self.ot_possessions[0]==team:self.ot_first_scored=True
        else:
            self.need(tr is None and opp==0,'try_after_non_td')
            if kind=='field_goal' and self.q==5 and len(self.ot_possessions)==1:self.ot_first_scored=True
        self.same(credit.get('team',team),team,'scoring_credit_team')
        self.same(credit.get('points'),total,'scoring_credit_points')
        self.ball=None;self.untimed=False
        if source.get('try_blocker'):self.pending=None;return
        if self.q==5 and self.score[0]!=self.score[1] and (
                len(self.ot_opportunities)==2 or
                kind in ('safety','touchdown') and self.ot_receiver==other(team) and len(self.ot_possessions)<=1):
            self.final=True;self.pending=None
        elif self.q==4 and self.clock==0 and self.score[0]!=self.score[1]:
            self.final=True;self.pending=None
        elif kind=='safety':self.pending=('safety_free_kick',other(team),team)
        else:self.pending=('post_score' if kind=='touchdown' else 'post_field_goal',team,other(team))

    def actor(self,pid,team,category,key,value):
        if not pid:
            if value:self.need(False,'missing_stat_actor',f'{team} {category}.{key}')
            return
        self.need(team in TEAMS,'stat_actor_side',pid)
        if pid in self.actor_side:self.same(team,self.actor_side[pid],'actor_team_conflict')
        self.actor_side[pid]=team
        self.actors[pid][(category,key)]+=value

    def stat_play(self,p):
        o,part,b=p['outcome'],p['participants'],p['state_before']
        team=b['offense_team'];defense=other(team);ev=p['event_type']
        t=self.team[team]
        enforcement=o.get('penalty_enforcement')
        if enforcement and enforcement.get('accepted'):
            offender=team if enforcement['offender_team']=='offense' else defense
            self.team[offender]['penalties']+=1
            self.team[offender]['penalty_yards']+=round(enforcement['yards'])
            pid=enforcement.get('offender_id')
            if pid:
                self.actor(pid,offender,'miscellaneous','penalties',1)
                self.actor(pid,offender,'miscellaneous','penalty_yards',round(enforcement['yards']))
        if enforcement is not None and not enforcement.get('play_counts'):return
        if ev in CORE:t['plays']+=1
        typed=p['autonomous_execution']['ceg_event']
        roles=typed.get('players') or {}
        def actor(role):
            pid=part.get(role+'_id')
            named=role_id(roles.get(role))
            if named is not None:self.same(pid,named,'typed_actor_'+role)
            return pid
        def yards(role):
            raw=part.get(role+'_yards',o['yards_gained'] or 0)
            self.need(type(raw) is int,'noninteger_stat_yards',role)
            raw=raw if type(raw) is int else 0
            start=project(b['yardline_100'])
            if o.get('touchdown') and not o.get('return_touchdown'):return min(raw,start)
            if o.get('safety'):return max(raw,start-100)
            return raw
        td=int(bool(o.get('touchdown') and not o.get('return_touchdown')))
        if ev=='run' or ev=='fumble_lost' and part.get('rusher_id'):
            v=yards('rushing');t['rush_att']+=1;t['rush_yds']+=v
            pid=actor('rusher')
            for k,n in [('att',1),('yds',v),('td',td if ev=='run' else 0)]:self.actor(pid,team,'rushing',k,n)
        if ev in ('pass_complete','pass_incomplete','interception','sack'):
            pid=actor('passer')
            if ev=='sack':
                v=o['yards_gained'] or 0;t['sacks_taken']+=1;t['sack_yds']+=v
                self.actor(pid,team,'passing','sacked',1);self.actor(pid,team,'passing','sack_yds',v)
            else:
                t['pass_att']+=1;self.actor(pid,team,'passing','att',1)
                target=actor('receiver')
                if target:
                    t['pass_tgt']+=1;self.actor(target,team,'receiving','tgt',1)
                if ev=='interception':
                    t['interceptions']+=1;t['turnovers']+=1
                    self.actor(pid,team,'passing','int',1)
                if ev=='pass_complete':
                    pv,rv=yards('passing'),yards('receiving')
                    t['pass_comp']+=1;t['pass_yds']+=pv;t['receiving_yds']+=rv
                    for k,n in [('comp',1),('yds',pv),('td',td)]:self.actor(pid,team,'passing',k,n)
                    for k,n in [('rec',1),('yds',rv),('td',td)]:self.actor(target,team,'receiving',k,n)
        if o.get('fumble'):
            side=part.get('fumbler_side') or team
            self.team[side]['fumbles']+=1
            pid=part.get('fumbler_id')
            self.actor(pid,side,'miscellaneous','fumbles',1)
            lost=o.get('fumble_lost_team')
            if lost is None and o.get('fumble_recovery_team') and o['fumble_recovery_team']!=side:lost=side
            if lost:
                self.team[lost]['fumbles_lost']+=1
                if ev!='interception' or lost!=team:self.team[lost]['turnovers']+=1
                self.actor(pid,side,'miscellaneous','fumbles_lost',1)
            recovery=o.get('fumble_recovery_team')
            recoverer=part.get('recoverer_id') or o.get('recoverer_id')
            if typed['contract']=='ceg-play-4-loose-fumble':
                self.need(not recoverer and recovery is None,'phantom_fumble_recovery')
            elif recovery:
                self.team[recovery]['fumble_recoveries']+=1
                self.actor(recoverer,recovery,'miscellaneous','fumble_recoveries',1)
                if o.get('fumble_return_yards') is not None:
                    v=o['fumble_return_yards']
                    self.team[recovery]['fumble_return_yards']+=v
                    self.actor(recoverer,recovery,'miscellaneous','fumble_return_yards',v)
        if o.get('punt_attempt') or o.get('punt'):
            t['punts']+=1;pid=actor('punter')
            self.actor(pid,team,'kicking','punt_att',1)
            facts=o.get('special_teams_execution') or {}
            v=facts.get('distance_yards',facts.get('generated_punt_distance_yards'))
            if v is not None:
                t['punt_yds']+=int(v);self.actor(pid,team,'kicking','punt_yds',int(v))
        if o.get('punt_return'):
            v=o.get('return_yards') or 0;self.team[defense]['punt_returns']+=1;self.team[defense]['punt_return_yards']+=v
            pid=part.get('returner_id')
            self.actor(pid,defense,'returning','punt_returns',1);self.actor(pid,defense,'returning','punt_return_yds',v)
        if o.get('field_goal_attempt'):
            made=int(o.get('field_goal_result')=='made');t['fg_att']+=1;t['fg_made']+=made
            pid=actor('kicker')
            self.actor(pid,team,'kicking','fg_att',1);self.actor(pid,team,'kicking','fg_made',made)
        blocked=o.get('blocked_kick')
        if blocked:
            t['blocked_field_goals' if blocked['kick_type']=='field_goal' else 'blocked_punts']+=1
            if blocked.get('return_yards') is not None:
                side=team if blocked['recovery_role']=='kicking_team' else defense
                v=blocked['return_yards'];self.team[side]['blocked_kick_returns']+=1
                self.team[side]['blocked_kick_return_yards']+=v
                pid=blocked.get('returner_id')
                self.actor(pid,side,'returning','blocked_kick_returns',1)
                self.actor(pid,side,'returning','blocked_kick_return_yds',v)

    def play(self,p,last,drive):
        self.at=f"drive:{drive['index']}/play:{p['sequence']}"
        self.checked['plays']+=1
        b,a,o=p['state_before'],p['state_after'],p['outcome']
        self.seq+=1;self.same(p['sequence'],self.seq,'play_sequence')
        self.same(p['id'],f"{self.r['simulation_id']}:{self.seq}",'play_id')
        self.need(not self.final and self.pending is None and self.ball is not None,'unauthorized_snap')
        self.same((b['quarter'],b['clock_seconds']),(self.q,self.clock),'snap_clock')
        self.same(series(b),self.ball,'snap_series')
        self.same(points(b),tuple(self.score),'snap_score')
        self.same(timeouts(b),tuple(self.to),'snap_timeouts')
        self.same(bool(b.get('untimed_down')),self.untimed,'untimed_before')
        self.need(downs.is_exact(p),'missing_exact_contract')
        try:downs.check(p)
        except (AssertionError,KeyError,ValueError,TypeError) as e:self.need(False,'down_reconciliation',e)
        direction=self.a_dir[self.q-1]*(1 if b['offense_team']=='A' else -1)
        self.same(p['field']['before'],{'dir':direction,'los':100-b['yardline_100'] if direction==1 else b['yardline_100']},'snap_geometry')
        clock=o['lifecycle_clock'];inp=clock['inputs']
        self.same(clock.get('version'),LIFECYCLE,'clock_version')
        self.same(inp['untimed_before'],self.untimed,'clock_input_untimed')
        ev=p['autonomous_execution']['ceg_event']
        live=inp['measured_live_seconds']
        raw=p['autonomous_execution']['result']['result']
        measured=raw.get('live_elapsed_seconds',raw.get('elapsed_seconds'))
        if measured is not None and not inp['no_play']:
            # Special teams producer rounds live duration up before E1.
            self.need(equal(measured,live) or math.ceil(measured)==live,'measured_live_disagreement')
        elif not inp['no_play']:
            self.need(False,'missing_raw_live_duration')
        proposal_evidence=inp.get('dead_ball_proposal')
        if inp.get('timing_source')=='snap_clock_with_measured_live_time':
            self.need(isinstance(proposal_evidence,dict),'missing_snap_clock_evidence')
            if isinstance(proposal_evidence,dict):
                self.same(proposal_evidence.get('live_seconds'),live,'snap_clock_measured_live')
                self.same(proposal_evidence.get('game_clock_runoff_seconds'),inp['proposed_runoff_seconds'],'snap_clock_proposal')
                dead=proposal_evidence.get('game_clock_dead_seconds')
                self.need(type(dead) in (int,float) and 0<=dead<=40,'snap_clock_dead_interval')
                if type(dead) in (int,float):self.same(round(live+dead),inp['proposed_runoff_seconds'],'snap_clock_interval_sum')
                if proposal_evidence.get('stop') in ('incomplete_pass','timeout','out_of_bounds_late','clock_starts_on_next_snap'):
                    self.same(dead,0,'stopped_clock_dead_interval')
        if inp['no_play'] or self.untimed:charge=0
        else:
            duration=max(1,math.ceil(live))
            proposal=inp['proposed_runoff_seconds']
            charge=duration if inp['clock_stopped_at_whistle'] else max(duration,round(proposal))
            if self.q in LATE and self.q not in self.warned and self.clock>120 and self.clock-charge<=120:
                charge=max(self.clock-120,min(charge,duration))
        charge=min(self.clock,charge)
        end=self.clock-charge
        self.same(o['clock_runoff_seconds'],charge,'clock_charge')
        self.same(clock['runoff'],charge,'ruling_clock_charge')
        self.warning(self.clock,end,o.get('two_minute_warning'),o.get('clock_transition') or {})
        self.same(clock['warning'],bool(o.get('two_minute_warning')),'ruling_warning')
        enforcement=o.get('penalty_enforcement') or {}
        dpi=bool(enforcement.get('accepted') and enforcement.get('penalty_type')=='defensive_pass_interference' and not enforcement.get('play_counts'))
        self.same(inp.get('extension_choice'),'extend' if dpi else None,'extension_choice')
        extension=end==0 and (dpi or self.untimed and inp['no_play'])
        self.untimed=extension
        self.same(bool(a.get('untimed_down')),extension,'untimed_after')
        self.same(clock['untimed'],extension,'ruling_untimed')
        expired=end==0 and not extension
        self.same(clock['expired'],expired,'ruling_expiry')
        terminal=o['live_play_terminal']
        q=self.q
        change=expired and q in (1,3) and terminal in (None,)+POSSESSION
        expected_terminal=PERIOD_END[q] if expired and q in PERIOD_END and terminal in (None,)+POSSESSION else terminal
        self.same(a.get('end_of_drive'),expected_terminal,'drive_terminal')
        self.same(clock['terminal'],expected_terminal,'ruling_terminal')
        self.same(clock['changed_ends'],change,'ruling_change_ends')
        self.same(bool(o['quarter_change']),change,'quarter_change')
        self.clock=end
        if change:
            self.period_edges.append((q,q+1));self.q=q+1;self.clock=900
        self.same((a['quarter'],a['clock_seconds']),(self.q,self.clock),'post_down_clock')
        self.same((clock['quarter'],clock['clock']),(self.q,self.clock),'ruling_post_clock')
        part=p['participants']
        if part.get('timeout'):
            team=part.get('timeout_charged_to')
            self.need(team in TEAMS and part.get('timeout_applied') is True and end>0,'illegal_timeout')
            if team in TEAMS:self.to[TEAMS.index(team)]-=1
        else:self.need(not part.get('timeout_applied'),'phantom_timeout')
        self.need(all(0<=v<=(2 if self.q==5 else 3) for v in self.to),'timeout_limit')
        self.same(timeouts(a),tuple(self.to),'post_down_timeouts')
        self.stat_play(p)
        if a.get('yardline_100') is not None:
            ndir=self.a_dir[self.q-1]*(1 if a['offense_team']=='A' else -1)
            self.same(p['field']['after'],{'dir':ndir,'los':100-a['yardline_100'] if ndir==1 else a['yardline_100']},'post_down_geometry')
        else:self.same(p['field']['after'],{'dir':None,'los':None},'terminal_geometry')
        self.ball=series(a) if a.get('down') is not None else None
        if not last:
            self.need(expected_terminal is None,'play_after_terminal')
            self.same(points(a),tuple(self.score),'intermediate_score')
            return
        self.same(drive['terminal'],expected_terminal,'drive_end')
        credit=drive.get('points_scored_on_drive')
        if terminal in ('touchdown','safety'):
            scorer=o.get('scoring_team');scoring=ev.get('scoring')
            if scoring:
                role=scoring['team'];want=b['offense_team'] if role in ('offense','kicking_team') else b['defense_team'] if role in ('defense','receiving_team') else None
                self.same(scorer,want,'typed_scoring_team');self.same(terminal,scoring['kind'],'typed_scoring_kind')
            elif ev['contract']!='ceg-play-4-loose-fumble':self.need(False,'missing_typed_score')
            self.score_event(terminal,scorer,credit,drive)
            if terminal=='touchdown':
                self.same(drive.get('touchdown_scored_by'),scorer,'drive_scorer')
                if o.get('return_touchdown'):self.team[scorer]['return_touchdowns']+=1
                elif scorer==b['offense_team'] and p['event_type'] in ('run','pass_complete'):
                    self.team[scorer]['offensive_touchdowns']+=1
        elif terminal=='field_goal_attempt':
            if o['field_goal_result']=='made':
                self.same(drive.get('field_goal_made'),True,'made_fg')
                self.score_event('field_goal',b['offense_team'],credit,drive)
            elif o['field_goal_result']=='missed':
                self.same(drive.get('field_goal_made'),False,'missed_fg')
                self.same(credit,None,'points_on_missed_fg')
                spot=min(80,100-min(99,b['yardline_100']+7))
                self.same(o.get('field_goal_restart_yardline_100'),spot,'missed_fg_spot')
                self.same((o.get('field_goal_return') or {}).get('receiving_start_yardline_100'),spot,'missed_fg_award')
                self.possession(new_series(b['defense_team'],spot))
            else:self.need(False,'unknown_fg_result')
        elif terminal in POSSESSION:
            self.same(credit,None,'points_on_nonscore')
            if expected_terminal=='turnover_on_downs':self.team[b['offense_team']]['turnovers_on_downs']+=1
            self.possession(self.ball)
        else:self.same(credit,None,'points_on_nonscore')
        self.same(points(a),tuple(self.score),'drive_final_score')
        self.same((drive['end_quarter'],drive['end_clock']),(self.q,self.clock),'drive_end_clock')

    def kick(self,k):
        self.at=f"kick:{self.checked['kicks']+1}";self.checked['kicks']+=1
        self.step_period()
        self.same((k['kind'],k['kicking_team'],k['receiving_team']),self.pending,'kick_obligation')
        self.need(not self.final and self.clock>0,'kick_after_final_or_expiry')
        self.same((k['quarter'],k['clock_before']),(self.q,self.clock),'kick_start_clock')
        kicker,receiver=k['kicking_team'],k['receiving_team']
        ev=k['ceg_event'];raw=k['execution']['result']['result']
        self.same(k['execution']['ceg_event'],ev,'kick_duplicate_wire')
        self.same(ev['contract'],'ceg-play-4-exact-extended','kick_exact_contract')
        self.same(ev['legal_before']['yardline_100'],80 if k['kind']=='safety_free_kick' else 65,'free_kick_spot')
        self.same(k['result'],ev['kick']['result'],'kick_result')
        runoff=ev['clock']['runoff_seconds'];self.same(k['runoff_seconds'],runoff,'kick_runoff_wire')
        if raw.get('clock_runoff_seconds') is not None:self.same(runoff,raw['clock_runoff_seconds'],'kick_raw_runoff')
        end=0 if ev['kick']['result']=='period_expired' else max(0,self.clock-math.ceil(runoff))
        self.same(k['clock_after'],end,'kick_end_clock')
        self.same(k['clock_expired_during_kickoff'],end==0,'kick_expiry')
        self.warning(self.clock,end,k.get('two_minute_warning'),k.get('clock_transition') or {})
        self.same(k['lifecycle_clock']['runoff'],self.clock-end,'kick_charged_time')
        self.same(k['lifecycle_clock']['clock'],end,'kick_ruling_clock')
        self.expected_kicks.append((self.q,self.clock,k['kind'],kicker,receiver))
        self.clock=end;self.pending=None
        if self.q==5:self.ot_opportunities.add(receiver)
        self.team[kicker]['kickoffs']+=1
        part=k.get('participants') or {}
        self.same(part.get('kicker_id'),role_id((ev.get('players') or {}).get('kicker')),'kick_actor')
        self.actor(part.get('kicker_id'),kicker,'kicking','kickoffs',1)
        if k['result']=='return' and k.get('returner_id') and not k.get('fair_catch'):
            v=k.get('return_yards') or 0;self.team[receiver]['kickoff_returns']+=1
            self.team[receiver]['kickoff_return_yards']+=v
            self.actor(k['returner_id'],receiver,'returning','kickoff_returns',1)
            self.actor(k['returner_id'],receiver,'returning','kickoff_return_yds',v)
        flags=k.get('flags') or {}
        if flags.get('fumble'):
            side=part.get('fumbler_side') or receiver
            self.team[side]['fumbles']+=1;self.actor(part.get('fumbler_id'),side,'miscellaneous','fumbles',1)
            lost=flags.get('fumble_lost_team');recovery=flags.get('fumble_recovery_team')
            if lost:
                self.team[lost]['turnovers']+=1;self.team[lost]['fumbles_lost']+=1
                self.actor(part.get('fumbler_id'),side,'miscellaneous','fumbles_lost',1)
            if recovery:
                self.team[recovery]['fumble_recoveries']+=1
                self.actor(part.get('recoverer_id'),recovery,'miscellaneous','fumble_recoveries',1)
                if flags.get('fumble_return_yards') is not None:
                    v=flags['fumble_return_yards'];self.team[recovery]['fumble_return_yards']+=v
                    self.actor(part.get('recoverer_id'),recovery,'miscellaneous','fumble_return_yards',v)
        scoring=ev.get('scoring')
        if scoring:
            team=kicker if scoring['team']=='kicking_team' else receiver
            self.same(k['scoring_team'],team,'kick_scorer')
            self.same(k['terminal'],scoring['kind'],'kick_score_kind')
            self.same(k.get('spot_yardline_100'),None,'kick_score_no_series')
            self.score_event(scoring['kind'],team,{'points':k.get('points_scored'),'try':k.get('try'),
                            'opponent_points':k.get('opponent_points',0)},k)
            if scoring['kind']=='touchdown':self.team[team]['return_touchdowns']+=1
        else:
            self.need(k['terminal'] not in ('touchdown','safety') and not k.get('points_scored'),'phantom_kick_score')
            try:ball=award_spot(ev,raw,kicker,receiver)
            except (KeyError,ValueError,TypeError) as e:
                self.need(False,'kick_award',e);ball=None
            self.same(k.get('spot_yardline_100'),ball[3] if ball else None,'kick_restart_spot')
            self.same(k.get('possession_after'),ball[0] if ball else None,'kick_possession')
            if ball:self.possession(ball)
            else:self.ball=None

    def stats(self):
        self.at='stats'
        fields=('points','drives','possession_seconds','plays','rush_att','rush_yds','pass_att','pass_comp','pass_yds',
                'receiving_yds','pass_tgt','sacks_taken','sack_yds','interceptions','turnovers','turnovers_on_downs',
                'fumbles','fumbles_lost','fumble_recoveries','fumble_return_yards','punts','punt_yds','punt_returns',
                'punt_return_yards','fg_att','fg_made','blocked_field_goals','blocked_punts','blocked_kick_returns',
                'blocked_kick_return_yards','touchdowns','offensive_touchdowns','return_touchdowns','safeties','kickoffs',
                'kickoff_returns','kickoff_return_yards','extra_point_att','extra_point_made','two_point_att',
                'two_point_made','penalties','penalty_yards')
        for t in TEAMS:
            self.team[t]['points']=self.score[TEAMS.index(t)]
            actual=self.r['stats']['team'].get(t,{})
            for key in fields:
                self.same(actual.get(key,0),self.team[t][key],f'team_stat:{t}:{key}')
                self.need(type(actual.get(key,0)) is int,'noninteger_team_stat',f'{t}:{key}')
        rows=self.r['stats']['player']
        ids=[p['player_id'] for p in rows]
        self.need(len(ids)==len(set(ids)),'duplicate_player_rows')
        byid={p['player_id']:p for p in rows}
        for pid in set(byid)|set(self.actors):
            row=byid.get(pid,{})
            if pid in self.actor_side:self.same(row.get('player_side'),self.actor_side[pid],f'player_side:{pid}')
            for cat,keys in {'rushing':('att','yds','td'),'passing':('att','comp','yds','td','int','sacked','sack_yds'),
                    'receiving':('tgt','rec','yds','td'),'kicking':('fg_att','fg_made','punt_att','punt_yds','kickoffs','extra_point_att','extra_point_made'),
                    'returning':('punt_returns','punt_return_yds','kickoff_returns','kickoff_return_yds','blocked_kick_returns','blocked_kick_return_yds'),
                    'miscellaneous':('fumbles','fumbles_lost','fumble_recoveries','fumble_return_yards','penalties','penalty_yards','two_point_att','two_point_made')}.items():
                for key in keys:
                    v=(row.get(cat) or {}).get(key,0)
                    self.same(v,self.actors[pid][(cat,key)],f'player_stat:{pid}:{cat}.{key}')
                    self.need(type(v) is int,'noninteger_player_stat',f'{pid}:{cat}.{key}')
        self.checked['team_stat_fields']=2*len(fields)
        self.checked['player_rows']=len(rows)

    def transition_evidence(self):
        self.at='lifecycle_transitions'
        # Phase 5 currently records macro actions, not a contiguous per-down
        # reducer chain. Verify observable deltas against reconstructed scores
        # and kicks; never assert it is a complete replay log.
        scores=[];kicks=[];series_awards=[]
        for i,t in enumerate(self.r['lifecycle_transitions']):
            self.at=f'lifecycle_transition:{i}'
            b,a=t['before'],t['after'];reason=t['reason']
            self.same(t['version'],LIFECYCLE,'transition_version')
            self.need(isinstance(b,dict) and isinstance(a,dict),'transition_missing_endpoint')
            if not isinstance(b,dict) or not isinstance(a,dict):continue
            before,after=tuple(b['scores']),tuple(a['scores'])
            if reason.startswith('score:'):
                delta=[y-x for x,y in zip(before,after)]
                amount={'touchdown':6,'field_goal':3,'safety':2}.get(reason.split(':')[1])
                self.need(sorted(delta)==[0,amount] if amount is not None else False,'transition_score_delta')
                if amount in delta:scores.append((reason.split(':')[1],TEAMS[delta.index(amount)],after))
            elif reason=='try_resolved':
                self.need(b['phase']=='try_pending' and a['phase']!='try_pending','transition_try_phase')
                scores.append(('try',b['try_team'],after))
            else:self.same(after,before,'non_score_transition_changes_points')
            if reason=='new_possession':
                self.need(a['phase'] in ('scrimmage','period_end','final'),'transition_possession_phase')
                if a['series'] is not None:
                    s=a['series'];series_awards.append((a['quarter'],a['clock'],(s['offense'],s['defense'],s['down'],s['yardline_100'],s['to_go'])))
                elif a['phase']!='final':self.need(False,'transition_missing_series')
            if reason=='free_kick_started':
                k=b['restart'];self.need(b['phase']=='free_kick_pending','transition_kick_phase')
                kicks.append((b['quarter'],b['clock'],k['kind'],k['kicker'],k['receiver']))
        self.same(scores,self.expected_awards,'transition_score_sequence')
        # A legal terminal possession can decide OT without exposing a next snap.
        expected=self.expected_series
        if self.q==5 and self.final and len(series_awards)==len(expected)-1:expected=expected[:-1]
        self.same(series_awards,expected,'transition_series_sequence')
        # A failed kick can have a start obligation without completed result.
        self.same(kicks[:len(self.expected_kicks)],self.expected_kicks,'transition_kick_sequence')
        self.need(len(kicks)==len(self.expected_kicks) or self.r.get('blocker') and len(kicks)==len(self.expected_kicks)+1,'unmatched_kick_start')
        self.checked['macro_transitions']=len(self.r['lifecycle_transitions'])

    def run(self):
        groups=defaultdict(list);prev=-1
        for k in self.r['kickoffs']:
            gap=k['after_drive']
            self.need(type(gap) is int and prev<=gap<=len(self.r['drives']),'kick_order')
            groups[gap].append(k);prev=gap
        for i in range(len(self.r['drives'])+1):
            for k in groups[i]:self.kick(k)
            self.step_period()
            if i==len(self.r['drives']):break
            d=self.r['drives'][i];self.at=f'drive:{i+1}'
            self.same(d['index'],i+1,'drive_index')
            self.need(not self.final and self.pending is None and self.ball is not None,'unauthorized_drive')
            self.same((d['quarter_start'],d['clock_start']),(self.q,self.clock),'drive_start_clock')
            self.same(d['offense_team'],self.ball[0] if self.ball else None,'drive_offense')
            self.need(bool(d['plays']),'empty_exact_drive')
            start_q,start_c=self.q,self.clock
            self.team[d['offense_team']]['drives']+=1
            for j,p in enumerate(d['plays']):self.play(p,j==len(d['plays'])-1,d)
            elapsed=lambda q,c:(q-1)*900+(600 if q==5 else 900)-c
            self.team[d['offense_team']]['possession_seconds']+=elapsed(self.q,self.clock)-elapsed(start_q,start_c)
            self.checked['drives']+=1
        self.at='game_end'
        self.same(self.r['points'],dict(zip(TEAMS,self.score)),'final_score')
        self.same((self.r['final_quarter'],self.r['final_clock_seconds']),(self.q,self.clock),'final_clock')
        if self.r.get('complete_game') or self.r.get('valid_full_game') or self.r.get('lifecycle_final_phase')=='final':
            self.need(self.final and not self.pending and not self.untimed,'premature_game_completion')
            self.need(self.r.get('lifecycle_final_phase')=='final','final_phase')
            self.need(not self.r.get('blocker'),'complete_with_blocker')
        edges=[(b['from_quarter'],b['to_quarter']) for b in self.r['boundaries'] if b['kind']!='skipped_post_score_kick']
        self.same(edges,self.period_edges,'period_boundary_sequence')
        if self.r.get('overtime'):
            ot=self.r['overtime']
            self.same(ot.get('possessions'),self.ot_possessions,'ot_possession_history')
            self.need(set(ot.get('opportunities',[]))==self.ot_opportunities,'ot_opportunities')
            if self.final:
                winner=None if self.score[0]==self.score[1] else TEAMS[int(self.score[1]>self.score[0])]
                self.same(ot.get('winner'),winner,'ot_winner')
        self.stats();self.transition_evidence()


def reconcile(record):
    """Return structured findings without trusting any stored verdict."""
    if record.get('lifecycle_version')!=LIFECYCLE:
        exact=bool(record.get('lifecycle_version') or record.get('lifecycle_transitions') or
                   any(downs.is_exact(p) for d in record.get('drives',[]) for p in d.get('plays',[])) or
                   any((k.get('ceg_event') or {}).get('contract')=='ceg-play-4-exact-extended' for k in record.get('kickoffs',[])))
        if exact:return {'version':VERSION,'status':'fail','findings':[{'location':'game','code':'missing_or_unknown_lifecycle_version'}],'checked':{}}
        return {'version':VERSION,'status':'not_applicable','findings':[],'checked':{}}
    audit=None
    try:
        audit=Audit(record);audit.run()
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,ArithmeticError,AssertionError) as exc:
        finding={'location':audit.at if audit else 'game','code':'missing_or_malformed_evidence','detail':str(exc)}
        if audit:audit.findings.append(finding)
        else:return {'version':VERSION,'status':'fail','findings':[finding],'checked':{}}
    findings=audit.findings
    return {'version':VERSION,'status':'fail' if findings else 'prefix_pass' if record.get('blocker') or not audit.final else 'pass',
            'findings':findings,'checked':dict(audit.checked),
            'scope':'recorded exact lifecycle and selected actor/team statistics; not physical replay or comprehensive NFL rules certification'}
