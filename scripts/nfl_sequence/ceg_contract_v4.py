"""Additive exact scrimmage transport. CEG 2 remains the statistical wire.

The exact before-state and legal dead-ball spot are authoritative. The V2
payload is validated against its own integer statistical projection only;
it is never used to decide downs, first downs, turnovers, or points.
This slice intentionally excludes live fouls, kick and loose-ball rulings.
"""
from dataclasses import dataclass, fields
import math
import ceg_contract as v2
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
    if play.penalty is not None and play.penalty.phase != 'pre_snap':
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
