"""Additive exact scrimmage transport. CEG 2 remains the statistical wire.

The exact before-state and legal dead-ball spot are authoritative. The V2
payload is validated against its own integer statistical projection only;
it is never used to decide downs, first downs, turnovers, or points.
The extended envelope retains validated V2/V3 statistical and role facts separately from exact legal placement.
"""
from dataclasses import dataclass, fields
import math
import ceg_contract as v2
import ceg_contract_v3 as v3
import reducer

VERSION = 'ceg-play-4-exact-scrimmage'


def statistical_spot(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError('statistical_projection_invalid_spot')
    if value in (0, 100):
        return int(value)
    return max(1, min(99, math.floor(value + 0.5)))


@dataclass(frozen=True)
class ExactScrimmageV4(v2.GeneratedPlayV2):
    legal_before: reducer.PossessionState = None
    legal_ruling: reducer.ScrimmageRuling = None


def from_base(base, before, ruling):
    if type(base) is not v2.GeneratedPlayV2 or base.contract != v2.CONTRACT_V2_VERSION:
        raise ValueError('exact_scrimmage_requires_v2_statistical_facts')
    values = {f.name: getattr(base, f.name) for f in fields(v2.GeneratedPlayV2)}
    values['contract'] = VERSION
    result = ExactScrimmageV4(**values, legal_before=before, legal_ruling=ruling)
    validate(before.as_mapping(), result)
    return result


def ruling_from_engine(before, absolute_x, direction, reason, event):
    """Convert an already adjudicated ordinary held-ball result exactly once."""
    if (type(direction) is not int or direction not in (-1, 1)
            or type(absolute_x) not in (int, float) or not math.isfinite(absolute_x)):
        raise ValueError('exact_scrimmage_geometry_invalid')
    y = 100 - absolute_x if direction == 1 else absolute_x
    if reason in ('touchdown', 'safety'):
        boundary = 0 if reason == 'touchdown' else 100
        # Explicit engine ruling is required; tolerate only wire roundoff.
        if abs(y - boundary) > 0.003:
            raise ValueError('exact_scrimmage_score_geometry_disagrees')
        return reducer.ScrimmageRuling(boundary, reason)
    if event in ('pass_incomplete', 'spike'):
        if reason != 'incomplete' or abs(y-before.yardline_100) > 0.003:
            raise ValueError('exact_scrimmage_incomplete_geometry_disagrees')
        return reducer.ScrimmageRuling(before.yardline_100)
    if reason not in ('tackle', 'out_of_bounds', 'sack') or not 0 < y < 100:
        raise ValueError('exact_scrimmage_terminal_not_supported')
    return reducer.ScrimmageRuling(y)


def validate(state, play):
    if not isinstance(play, ExactScrimmageV4) or play.contract != VERSION:
        raise ValueError('exact_scrimmage_contract_mismatch')
    before = reducer.PossessionState.from_mapping(state)
    if play.legal_before != before:
        raise ValueError('exact_scrimmage_before_state_mismatch')
    if play.fumble or play.kick is not None or play.event not in (
            'run', 'scramble', 'pass_complete', 'pass_incomplete', 'sack', 'kneel', 'spike', 'no_play'):
        raise ValueError('exact_scrimmage_event_not_supported')
    if play.penalty is not None and play.penalty.phase == 'live_ball' and (
            len(play.penalty.fouls) != 1 or play.penalty.fouls[0].penalty_type != 'defensive_pass_interference'):
        raise ValueError('exact_scrimmage_live_penalty_not_supported')
    if play.possession is not None and (play.possession.team != 'offense' or play.possession.how != 'kept'):
        raise ValueError('exact_scrimmage_possession_change_not_supported')
    values = {f.name: getattr(play, f.name) for f in fields(v2.GeneratedPlayV2)}
    values['contract'] = v2.CONTRACT_V2_VERSION
    base = v2.GeneratedPlayV2(**values)
    projected_start = statistical_spot(before.yardline_100)
    v2.validate_v2({'yl': projected_start}, base)
    if play.event == 'no_play':
        if play.legal_ruling is not None:
            raise ValueError('exact_no_play_cannot_have_dead_ball_ruling')
        return
    if not isinstance(play.legal_ruling, reducer.ScrimmageRuling):
        raise ValueError('exact_scrimmage_ruling_required')
    ruling = play.legal_ruling
    reducer.reduce_scrimmage_ruling(before, ruling)
    expected_score = {'touchdown': ('touchdown','offense'), 'safety': ('safety','defense')}.get(ruling.kind)
    score = (play.scoring.kind, play.scoring.team) if play.scoring else None
    if score != expected_score:
        raise ValueError('exact_scrimmage_scoring_disagrees')
    if projected_start - statistical_spot(ruling.dead_ball_yardline_100) != play.yards_gained:
        raise ValueError('exact_scrimmage_statistical_projection_disagrees')
    if play.event in ('pass_incomplete', 'spike') and ruling.dead_ball_yardline_100 != before.yardline_100:
        raise ValueError('exact_scrimmage_incomplete_moves_ball')
    if play.event == 'sack' and ruling.dead_ball_yardline_100 < before.yardline_100:
        raise ValueError('exact_scrimmage_sack_gains_legal_yards')


EXTENDED_VERSION = 'ceg-play-4-exact-extended'


@dataclass(frozen=True)
class ExactExtendedV4(v3.GeneratedPlayV3):
    """Typed exact legal placement plus the frozen statistical/role shell.

    All legal spots are in the snap offense/kicking team's frame except the
    awarded restart, which is in the final possessing team's own frame.
    """
    base_contract: str = ''
    legal_before: reducer.PossessionState = None
    legal_dead_ball_yardline_100: float = None
    legal_restart_yardline_100: float = None


def projected_state(state):
    before = reducer.PossessionState.from_mapping(state)
    y = statistical_spot(before.yardline_100)
    t = min(y, max(1, math.floor(before.to_go + .5)))
    return {**state, 'yl': y, 'togo': t}


def exact_field_spot(x, direction):
    if type(x) not in (int,float) or not math.isfinite(x) or not -10 <= x <= 110:
        raise ValueError('exact_extended_geometry_invalid')
    if type(direction) is not int or direction not in (-1,1):
        raise ValueError('exact_extended_direction_invalid')
    return min(100, max(0, 100-x if direction == 1 else x))


def base_record(play):
    cls = {v2.CONTRACT_V2_VERSION:v2.GeneratedPlayV2,
           v3.CONTRACT_V3_VERSION:v3.GeneratedPlayV3}.get(play.base_contract)
    if cls is None:
        raise ValueError('exact_extended_base_contract_invalid')
    values = {f.name:getattr(play,f.name) for f in fields(cls)}
    values['contract'] = play.base_contract
    return cls(**values)


def from_extended(base, before, dead, restart=None):
    if type(base) not in (v2.GeneratedPlayV2,v3.GeneratedPlayV3):
        raise ValueError('exact_extended_base_invalid')
    values = {f.name:getattr(base,f.name) for f in fields(v2.GeneratedPlayV2)}
    values['contract'] = EXTENDED_VERSION
    play = ExactExtendedV4(**values, turnover_chain=getattr(base,'turnover_chain',None),
                           base_contract=base.contract, legal_before=before,
                           legal_dead_ball_yardline_100=dead, legal_restart_yardline_100=restart)
    validate_extended(before.as_mapping(),play)
    return play


def validate_extended(state, play):
    if not isinstance(play,ExactExtendedV4) or play.contract != EXTENDED_VERSION:
        raise ValueError('exact_extended_contract_mismatch')
    before = reducer.PossessionState.from_mapping(state)
    if before != play.legal_before:
        raise ValueError('exact_extended_before_mismatch')
    base = base_record(play)
    projected = projected_state(state)
    if isinstance(base,v3.GeneratedPlayV3):
        v3.validate_v3(projected,base)
    else:
        v2.validate_v2(projected,base)
    dead = play.legal_dead_ball_yardline_100
    restart = play.legal_restart_yardline_100
    if restart is not None and (type(restart) not in (int,float) or not math.isfinite(restart) or not 0 < restart < 100):
        raise ValueError('exact_extended_restart_invalid')
    if base.kick is not None:
        k = base.kick
        if k.kick_spot.yardline_100 != projected['yl']:
            raise ValueError('exact_extended_kick_start_mismatch')
        if k.result in ('made','period_expired'):
            if dead is not None or restart is not None:
                raise ValueError('exact_extended_kick_terminal_has_placement')
            return base
        if k.result == 'missed':
            if dead is not None or restart != min(80,100-min(99,before.yardline_100+7)):
                raise ValueError('exact_extended_missed_restart_mismatch')
            return base
        expected = v3._in_frame(k.dead_ball_spot,'kicking_team')
        if k.result == 'touchback' or (k.result=='muff' and k.receiving_restart_spot is not None):
            if restart != v3.touchback_restart_yardline_100(k):
                raise ValueError('exact_extended_touchback_restart_mismatch')
        elif k.kickoff_oob is not None:
            option=k.kickoff_oob
            expected_restart = (100-before.yardline_100+option.distance_yards
                                if option.choice=='at_distance_from_kick' else 100-dead)
            if restart != expected_restart:
                raise ValueError('exact_extended_oob_restart_mismatch')
        elif restart is not None:
            raise ValueError('exact_extended_unexpected_kick_restart')
    else:
        if not base.fumble and base.event != 'interception':
            raise ValueError('exact_extended_not_a_possession_event')
        if base.penalty is not None and not (base.penalty.phase=='live_ball'
                and base.penalty.disposition in ('accepted','declined')
                and len(base.penalty.fouls)==1
                and base.penalty.fouls[0].penalty_type=='defensive_pass_interference'
                and base.penalty.fouls[0].team=='defense'
                and base.penalty.fouls[0].foul_spot is not None
                and 0<=base.penalty.fouls[0].foul_spot<=before.yardline_100):
            raise ValueError('exact_extended_combined_penalty_not_supported')
        if getattr(base,'turnover_chain',None) is not None:
            expected=v3._in_frame(base.turnover_chain.dead_ball_spot,'offense')
        else:
            expected=base.possession.dead_ball_yardline_100
        if base.possession.touchback:
            if restart != base.possession.next_yardline_100:
                raise ValueError('exact_extended_turnover_touchback_restart_mismatch')
        elif restart is not None:
            raise ValueError('exact_extended_unexpected_turnover_restart')
    if statistical_spot(dead) != expected:
        raise ValueError('exact_extended_dead_ball_projection_mismatch')
    if base.scoring is not None:
        role=base.scoring.team
        scoring_y = 0 if role in ('offense','kicking_team') else 100
        if dead != scoring_y or restart is not None:
            raise ValueError('exact_extended_scoring_geometry_mismatch')
    elif dead in (0,100) and restart is None:
        raise ValueError('exact_extended_goal_line_without_ruling')
    return base


LOOSE_VERSION = 'ceg-play-4-loose-fumble'


@dataclass(frozen=True)
class LooseFumbleV4(ExactScrimmageV4):
    """A loose ball becoming dead without a recovering player."""
    release_yardline_100: float = None
    exit_yardline_100: float = None
    boundary_kind: str = ''
    disposition: str = ''
    restart_yardline_100: float = None


def from_loose_fumble(base,before,fact,direction):
    if fact.get('impetus')!='fumbler' or direction not in (-1,1):
        raise ValueError('loose_fumble_impetus_or_frame_invalid')
    coordinate=lambda x: 100-x if direction==1 else x
    release=coordinate(fact['release']['x'])
    exit=coordinate(fact['boundary']['x'])
    placement=coordinate(fact['legal_x_yards'])
    kind=fact['kind']
    values={f.name:getattr(base,f.name) for f in fields(v2.GeneratedPlayV2)}
    values.update(contract=LOOSE_VERSION,fumble=True,
                  scoring=v2.ScoringV2('safety','defense') if kind=='safety' else None)
    play=LooseFumbleV4(**values,legal_before=before,
        legal_ruling=reducer.ScrimmageRuling(placement,'safety' if kind=='safety' else 'down')
            if kind!='touchback' else None,
        release_yardline_100=release,exit_yardline_100=exit,
        boundary_kind=fact['boundary']['kind'],disposition=kind,
        restart_yardline_100=fact['restart_yardline_100'])
    validate_loose_fumble(before.as_mapping(),play)
    if placement != (0 if kind=='touchback' else play.legal_ruling.dead_ball_yardline_100):
        raise ValueError('loose_fumble_placement_mismatch')
    return play


def validate_loose_fumble(state,play):
    before=reducer.PossessionState.from_mapping(state)
    if (not isinstance(play,LooseFumbleV4) or play.contract!=LOOSE_VERSION
            or play.legal_before!=before or not play.fumble or play.possession is not None
            or play.penalty is not None or play.kick is not None
            or play.players.fumbler.status!='named' or not play.out_of_bounds):
        raise ValueError('loose_fumble_contract_invalid')
    release,exit=play.release_yardline_100,play.exit_yardline_100
    if any(type(x) not in (int,float) or not math.isfinite(x) or not -10<=x<=110 for x in (release,exit)):
        raise ValueError('loose_fumble_geometry_invalid')
    if (play.boundary_kind not in ('sideline','end_line') or
            (play.boundary_kind=='end_line' and exit not in (-10,110))):
        raise ValueError('loose_fumble_boundary_invalid')
    kind='safety' if exit>=100 or release>=100 else 'touchback' if exit<=0 else 'retained'
    if play.disposition!=kind:
        raise ValueError('loose_fumble_disposition_mismatch')
    legal=100 if kind=='safety' else 0 if kind=='touchback' else max(release,exit)
    if kind=='touchback':
        if play.legal_ruling is not None or play.restart_yardline_100!=80 or play.scoring is not None:
            raise ValueError('loose_fumble_touchback_invalid')
        stat_end=statistical_spot(release)
    else:
        if (play.restart_yardline_100 is not None or play.legal_ruling!=
                reducer.ScrimmageRuling(legal,'safety' if kind=='safety' else 'down')):
            raise ValueError('loose_fumble_ruling_mismatch')
        if play.scoring!=(v2.ScoringV2('safety','defense') if kind=='safety' else None):
            raise ValueError('loose_fumble_score_mismatch')
        stat_end=statistical_spot(legal)
    if play.yards_gained!=statistical_spot(before.yardline_100)-stat_end:
        raise ValueError('loose_fumble_statistical_projection_mismatch')
    # Legacy shell is checked for player attribution and statistical identity.
    # It has no recovery/scoring authority over this new legal event.
    values={f.name:getattr(play,f.name) for f in fields(v2.GeneratedPlayV2)}
    values.update(contract=v2.CONTRACT_V2_VERSION,fumble=False,scoring=None)
    v2.validate_v2({'yl':statistical_spot(before.yardline_100)},v2.GeneratedPlayV2(**values))
