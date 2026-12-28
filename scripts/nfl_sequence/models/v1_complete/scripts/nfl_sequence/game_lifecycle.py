"""Pure game lifecycle transitions for the exact-placement research runtime.

The existing possession reducer owns the result of a down; this module owns
time, phase, points, pending restarts and period boundaries. No data, RNG or
player execution enters here. Orchestration executes the returned obligation.
"""
from dataclasses import dataclass, replace
import math
from reducer import PossessionState

VERSION = 'nfl-2026-lifecycle-v1'
TEAMS = ('A', 'B')
SCORES = {'touchdown': 6, 'field_goal': 3, 'safety': 2}
POSSESSION_ENDS = (None, 'turnover', 'turnover_on_downs', 'punt')


def opponent(team):
    if team not in TEAMS:
        raise ValueError('unknown_lifecycle_team')
    return TEAMS[1-TEAMS.index(team)]


@dataclass(frozen=True)
class Restart:
    kind: str
    kicker: str
    receiver: str

    def __post_init__(self):
        if self.kind not in ('half_start','post_score','post_field_goal','safety_free_kick','overtime_start'):
            raise ValueError('unknown_restart_kind')
        if opponent(self.kicker)!=self.receiver:
            raise ValueError('invalid_restart_teams')


@dataclass(frozen=True)
class ClockRuling:
    quarter: int
    clock: int
    runoff: int
    expired: bool
    changed_ends: bool
    terminal: str | None
    warning: bool
    untimed: bool
    restart: str


def down_clock(quarter,clock,terminal,proposed_runoff,*,live_seconds=None,
               warning_taken=False,untimed=False,extend=False,no_play=False,
               stopped=False):
    """Resolve measured live interval and proposed dead-ball game-clock time.

    Warning on a live down occurs at its whistle, otherwise at 120.
    Untimed extensions consume no game-clock seconds; a fresh extension is
    an explicit officiating choice, not a consequence of arbitrary penalty.
    """
    if type(quarter) is not int or not 1<=quarter<=5:
        raise ValueError('invalid_period')
    if type(clock) is not int or not 0<=clock<=(600 if quarter==5 else 900):
        raise ValueError('invalid_clock')
    if clock==0 and not untimed:
        raise ValueError('snap_after_period_expired')
    if type(proposed_runoff) not in (float,int) or not math.isfinite(proposed_runoff) or proposed_runoff<0:
        raise ValueError('invalid_runoff')
    if live_seconds is not None and (type(live_seconds) not in (int,float) or not math.isfinite(live_seconds) or live_seconds<0):
        raise ValueError('invalid_live_interval')
    if no_play:
        if live_seconds not in (None,0) or proposed_runoff!=0:
            raise ValueError('no_play_with_live_clock_runoff')
        runoff=0
    elif untimed:
        runoff=0
    else:
        if live_seconds is None:
            raise ValueError('missing_measured_live_interval')
        live=max(1,math.ceil(live_seconds))
        runoff=live if stopped else max(live,int(round(proposed_runoff)))
    warning=False
    if quarter in (2,4,5) and not warning_taken and clock>120:
        if clock-runoff<=120:
            warning=True
            if not no_play:
                runoff=max(clock-120,min(runoff,max(1,math.ceil(live_seconds))))
    after=max(0,clock-runoff)
    warning=warning and after>0
    # Report the charged interval, not hypothetical seconds beyond expiry.
    charged=clock-after
    if after==0 and (extend or (untimed and no_play)):
        if terminal is not None:
            raise ValueError('untimed_extension_requires_continuing_series')
        return ClockRuling(quarter,0,charged,False,False,None,warning,True,'next_snap')
    expired=after==0
    changed=expired and quarter in (1,3) and terminal in POSSESSION_ENDS
    end=terminal
    if expired and terminal in POSSESSION_ENDS and not changed:
        end={2:'halftime',4:'end_of_regulation',5:'end_of_overtime'}[quarter]
    return ClockRuling(quarter+1 if changed else quarter,900 if changed else after,charged,
                       expired,changed,end,warning,False,
                       'period_restart' if expired else 'next_snap' if stopped or warning else 'continuous')


@dataclass(frozen=True)
class State:
    quarter: int
    clock: int
    phase: str
    scores: tuple
    timeouts: tuple
    series: PossessionState | None = None
    restart: Restart | None = None
    try_team: str | None = None
    untimed: bool = False
    clock_status: str = 'stopped'
    directions: tuple = ()
    ot_opportunities: tuple = ()
    ot_possessions: tuple = ()
    ot_receiver: str | None = None

    def __post_init__(self):
        if type(self.quarter) is not int or not 1<=self.quarter<=5 or type(self.clock) is not int or not 0<=self.clock<=(600 if self.quarter==5 else 900):
            raise ValueError('invalid_lifecycle_period_clock')
        if self.phase not in ('scrimmage','live','try_pending','free_kick_pending','period_end','intermission','overtime_pending','final','blocked'):
            raise ValueError('invalid_lifecycle_phase')
        if len(self.scores)!=2 or any(type(v) is not int or v<0 for v in self.scores):
            raise ValueError('invalid_lifecycle_score')
        limit=2 if self.quarter==5 else 3
        if len(self.timeouts)!=2 or any(type(v) is not int or not 0<=v<=limit for v in self.timeouts):
            raise ValueError('invalid_lifecycle_timeouts')
        if self.phase in ('scrimmage','live') and self.series is None:
            raise ValueError('scrimmage_without_series')
        if self.phase not in ('scrimmage','live','period_end') and self.series is not None:
            raise ValueError('non_scrimmage_phase_has_series')
        if (self.phase=='try_pending') != (self.try_team in TEAMS):
            raise ValueError('invalid_pending_try')
        if (self.phase=='free_kick_pending') != (self.restart is not None):
            raise ValueError('invalid_pending_restart')
        if self.untimed and (self.clock!=0 or self.phase not in ('scrimmage','live')):
            raise ValueError('invalid_untimed_state')
        if self.phase=='scrimmage' and not (self.clock>0 or self.untimed):
            raise ValueError('scrimmage_at_expired_clock')
        if self.directions and (len(self.directions)!=5 or any(d not in (-1,1) for d in self.directions)
                                or self.directions[0]!=-self.directions[1] or self.directions[2]!=-self.directions[3]):
            raise ValueError('invalid_direction_ledger')
        if any(t not in TEAMS for t in self.ot_opportunities+self.ot_possessions):
            raise ValueError('invalid_overtime_opportunity')

    def points(self,team):
        return self.scores[TEAMS.index(team)]

    def leader(self):
        return None if self.scores[0]==self.scores[1] else TEAMS[int(self.scores[1]>self.scores[0])]

    def direction(self,team):
        if not self.directions:
            raise ValueError('direction_ledger_missing')
        return self.directions[self.quarter-1] * (1 if team=='A' else -1)


def charge_timeout(counts,team):
    i=TEAMS.index(team)
    if counts[i]<=0:
        raise ValueError('timeout_limit_exceeded')
    return tuple(v-int(j==i) for j,v in enumerate(counts))


def schedule(state,restart):
    if state.phase in ('try_pending','final','blocked'):
        raise ValueError('restart_before_pending_action_resolved')
    return replace(state,phase='free_kick_pending',series=None,restart=restart,
                   try_team=None,untimed=False,clock_status='stopped')


def start_series(state,series,*,new_possession=True):
    if state.phase in ('try_pending','final','blocked'):
        raise ValueError('series_before_pending_action_resolved')
    if {series.offense,series.defense}!=set(TEAMS):
        raise ValueError('invalid_series_teams')
    if state.clock==0:
        return replace(state,phase='period_end',series=series,restart=None,try_team=None,untimed=False)
    opportunities=state.ot_opportunities
    possessions=state.ot_possessions
    if state.quarter==5 and new_possession:
        # A legal kicking-team recovery consumes the receiver's opportunity.
        ended_second_kick=(state.phase=='free_kick_pending' and state.restart.kicker==series.offense
                           and len(set(opportunities))==2 and bool(possessions))
        # When a trailing second possession has ended, do not start a
        # third possession. A leading team cannot win merely on receipt of
        # the second team's first opportunity.
        if (len(set(possessions))==2 or ended_second_kick) and state.leader() is not None:
            return replace(state,phase='final',series=None,restart=None,try_team=None,untimed=False)
        if series.offense not in opportunities:
            opportunities+= (series.offense,)
        possessions+= (series.offense,)
    return replace(state,phase='scrimmage',series=series,restart=None,try_team=None,
                   clock_status='next_snap',untimed=False,
                   ot_opportunities=opportunities,ot_possessions=possessions)


def award(state,kind,team,*,article_5a=False):
    """A completed scoring down creates an obligation, not another down."""
    if state.phase not in ('live','scrimmage','free_kick_pending','period_end'):
        raise ValueError('scoring_in_wrong_phase')
    i=TEAMS.index(team)
    scores=tuple(v+(SCORES[kind] if j==i else 0) for j,v in enumerate(state.scores))
    scored=replace(state,scores=scores,phase='period_end',series=None,restart=None,try_team=None,untimed=False,clock_status='stopped')
    lead=scored.leader()
    ot_decided=(state.quarter==5 and lead is not None and
        (len(set(state.ot_opportunities))==2 or
         (kind=='safety' and state.ot_receiver==opponent(team) and len(state.ot_possessions)<=1) or
         (kind=='touchdown' and state.ot_receiver==opponent(team) and len(state.ot_possessions)<=1)))
    # First-team scoring still requires the second team's opportunity. At
    # expiry a try is meaningful only if it can affect win/tie/loss.
    margin=scored.points(team)-scored.points(opponent(team))
    # Both teams can score on the try. A lead of one or two may be lost/tied.
    irrelevant_last_try=state.clock==0 and state.quarter in (4,5) and abs(margin)>2
    if kind=='touchdown':
        # A second possession can score a touchdown yet still trail by one or two.
        ot_no_try=ot_decided and (margin>0 or margin<-2) and not article_5a
        if ot_no_try or irrelevant_last_try:
            return replace(scored,phase='final' if ot_decided or state.quarter==4 or state.quarter==5 else 'period_end')
        return replace(scored,phase='try_pending',try_team=team)
    if ot_decided:
        return replace(scored,phase='final')
    restart=Restart('safety_free_kick',opponent(team),team) if kind=='safety' else Restart('post_field_goal',team,opponent(team))
    return schedule(scored,restart)


def resolve_try(state,team,points,opponent_points):
    if state.phase!='try_pending' or state.try_team!=team:
        raise ValueError('try_without_matching_touchdown')
    if type(points) is not int or points not in (0,1,2) or type(opponent_points) is not int or opponent_points not in (0,2) or (points and opponent_points):
        raise ValueError('invalid_try_score')
    i=TEAMS.index(team)
    scores=tuple(v+(points if j==i else opponent_points) for j,v in enumerate(state.scores))
    settled=replace(state,scores=scores,phase='period_end',try_team=None)
    if state.quarter==5 and len(set(state.ot_opportunities))==2 and settled.leader() is not None:
        return replace(settled,phase='final')
    return schedule(settled,Restart('post_score',team,opponent(team)))


def advance_period(state,half_start):
    """Only called after all untimed obligations have been resolved."""
    if state.clock!=0 or state.untimed or state.phase in ('try_pending','final','blocked'):
        raise ValueError('period_advance_before_down_or_try_resolved')
    q=state.quarter
    if q in (1,3):
        if state.restart:
            return replace(state,quarter=q+1,clock=900)
        if state.series is None:
            raise ValueError('period_change_missing_possession')
        return replace(state,quarter=q+1,clock=900,phase='scrimmage',clock_status='next_snap')
    if q==2:
        return replace(state,quarter=3,clock=900,phase='free_kick_pending',series=None,restart=half_start,
                       timeouts=(3,3),clock_status='stopped')
    if q==4 and state.leader() is None:
        return replace(state,phase='overtime_pending',series=None,restart=None,clock_status='stopped')
    return replace(state,phase='final',series=None,restart=None,clock_status='stopped')


def begin_overtime(state,restart,direction):
    if state.phase!='overtime_pending' or restart.kind!='overtime_start' or direction not in (-1,1):
        raise ValueError('overtime_not_pending')
    dirs=state.directions[:4]+(direction,)
    return replace(state,quarter=5,clock=600,timeouts=(2,2),directions=dirs,phase='free_kick_pending',
                   restart=restart,ot_receiver=restart.receiver,ot_opportunities=(),ot_possessions=())


def kick_opportunity(state,restart):
    if state.phase!='free_kick_pending' or state.restart!=restart:
        raise ValueError('free_kick_without_matching_obligation')
    if state.quarter==5 and restart.receiver not in state.ot_opportunities:
        return replace(state,ot_opportunities=state.ot_opportunities+(restart.receiver,))
    return state


def free_kick_clock(quarter,clock,live_seconds,*,warning_taken=False,period_expired=False):
    """Free kicks with no legal clock start may consume zero seconds."""
    if type(clock) is not int or not 0<clock<=(600 if quarter==5 else 900) or quarter not in range(1,6):
        raise ValueError('free_kick_clock_invalid')
    if type(live_seconds) not in (int,float) or not math.isfinite(live_seconds) or live_seconds<0:
        raise ValueError('free_kick_live_interval_invalid')
    after=0 if period_expired else max(0,clock-math.ceil(live_seconds))
    warning=quarter in (2,4,5) and not warning_taken and clock>120>=after>0
    return ClockRuling(quarter,after,clock-after,after==0,False,None,warning,False,
                       'period_restart' if after==0 else 'next_snap')
