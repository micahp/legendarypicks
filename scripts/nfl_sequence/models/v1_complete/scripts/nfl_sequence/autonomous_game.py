"""Autonomous Gridiron execution through the SLC regulation-game lifecycle.

Historical team playbooks supply pregame aggregate tendencies only. Executable
calls and player assignments are authored in Gridiron; live results are never
looked up in historical play outcomes.
"""
from __future__ import annotations

import copy
import hashlib
import math
import random
from dataclasses import asdict, replace
from pathlib import Path

import ceg_contract
import ceg_contract_v3
import ceg_contract_v4
import reducer
import event_expansion_rules
from event_expansion import EventExpansionSwitches
import game_state
import field_coordinates
from execution_evidence import compact_live_execution
import gridiron_bridge
import participation_field
import pregame_snapshot
import roster_preflight
import snap_clock
import snap_update
import shared_participation
import coaching_week
import v1_complete_roster


SPECIAL_TEAMS_RATING_KEYS = frozenset({
    'SPD', 'ACC', 'AGI', 'STR', 'AWR', 'PUR', 'TAK', 'BSH', 'RBK', 'IBL',
    'CTH', 'CAR', 'BCV', 'ELU', 'TRK', 'PRC', 'KPW', 'KAC',
})
GRIDIRON_FUMBLE_RETURN_RAW_TOLERANCE_YARDS = 0.001


def _gridiron_yardline_round(value, label):
    """Match JavaScript Math.round for nonnegative, continuous field spots."""
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not 0 <= value <= 100):
        raise ValueError(f'gridiron_{label}_spot_invalid')
    return math.floor(value + 0.5)


def _physical_stat_spot(x, direction):
    """Statistical projection of measured coordinates, including legal end zones.

    Mirror Gridiron's statFieldSpot. A physical interior point must not
    become a scoring boundary just because an integer stat spot rounds there.
    Raw geometry is never overwritten.
    """
    if (direction not in (-1, 1) or isinstance(x, bool)
            or not isinstance(x, (int, float)) or not math.isfinite(x)
            or not -10 <= x <= 110):
        raise ValueError('gridiron_physical_spot_or_direction_invalid')
    value = 100 - x if direction == 1 else x
    if value <= 0:
        return 0
    if value >= 100:
        return 100
    return max(1, min(99, _gridiron_yardline_round(value, 'physical_stat')))


def _pass_interference_foul_spot_yardline100(spot_x, direction):
    """Map live x to the nearest legal field spot in the offense-at-snap frame.

    Player/ball geometry can continue a few inches beyond an end line. For DPI,
    the rules spot is on the field boundary; the untouched raw coordinate stays
    in the Gridiron execution record for diagnostics.
    """
    if direction not in (-1, 1):
        raise ValueError('gridiron_pass_interference_direction_invalid')
    if (isinstance(spot_x, bool) or not isinstance(spot_x, (int, float))
            or not math.isfinite(spot_x)):
        raise ValueError('gridiron_pass_interference_spot_invalid')
    on_field_x = _clamp(spot_x, 0, 100)
    in_offense_frame = 100 - on_field_x if direction == 1 else on_field_x
    return _gridiron_yardline_round(in_offense_frame, 'pass_interference')


def _validate_gridiron_fumble_return(fumble, direction):
    """Validate continuous geometry and whole-yard stats as separate facts."""
    if direction not in (-1, 1):
        raise ValueError('gridiron_fumble_return_direction_invalid')
    side = fumble.get('recovery_side')
    if side not in ('O', 'D'):
        raise ValueError('gridiron_fumble_recovery_team_invalid')
    recovery = fumble.get('recovery_spot') or {}
    dead = fumble.get('dead_ball_spot') or {}
    recovery_x = recovery.get('x')
    dead_x = dead.get('x')
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(value) or not -10 <= value <= 110
           for value in (recovery_x, dead_x)):
        raise ValueError('gridiron_fumble_return_endpoint_missing_or_invalid')
    recovery_y = _physical_stat_spot(recovery_x, direction)
    dead_y = _physical_stat_spot(dead_x, direction)
    advance_sign = -1 if side == 'O' else 1
    expected_stat_yards = (dead_y - recovery_y) * advance_sign
    stat_yards = fumble.get('return_yards')
    if type(stat_yards) is not int:
        raise ValueError('gridiron_fumble_statistical_return_yards_missing_or_invalid')
    if stat_yards != expected_stat_yards:
        raise ValueError('gridiron_fumble_statistical_return_yards_disagree_with_rounded_spots')
    displacement = fumble.get('return_displacement_yards')
    if (isinstance(displacement, bool) or not isinstance(displacement, (int, float))
            or not math.isfinite(displacement)):
        raise ValueError('gridiron_fumble_return_displacement_missing_or_invalid')
    expected_displacement = (dead_x - recovery_x) * (direction if side == 'O' else -direction)
    if abs(displacement - expected_displacement) > GRIDIRON_FUMBLE_RETURN_RAW_TOLERANCE_YARDS:
        raise ValueError('gridiron_fumble_return_yards_disagree_with_raw_endpoints')
    return {'recovery_yardline_100': recovery_y, 'dead_ball_yardline_100': dead_y,
            'return_yards': stat_yards, 'return_displacement_yards': displacement}


GRIDIRON_SCRIMMAGE_DEAD_BALL_REASONS = frozenset({
    'tackle', 'out_of_bounds', 'incomplete', 'sack', 'touchdown', 'safety', 'touchback',
})
GRIDIRON_SCRIMMAGE_POSSESSION_EVENTS = frozenset({
    'interception', 'fumble', 'fumble_recovery',
})
GRIDIRON_SPECIAL_TEAMS_EMITTED_RESULTS = {
    'punt': frozenset({'return', 'muff', 'touchback', 'fair_catch', 'downed', 'out_of_bounds'}),
    'field_goal': frozenset({'made', 'missed', 'blocked'}),
    'kickoff': frozenset({'return', 'muff', 'touchback', 'downed', 'out_of_bounds',
                          'short_of_landing_zone', 'kicking_team_recovery'}),
}
# Each listed result has an explicit V3 conversion branch below. Unlisted
# executor output is a named blocker; it is never rewritten into a nearby case.
GRIDIRON_SPECIAL_TEAMS_RESULT_HANDLERS = {
    'punt': {
        'return': 'return_facts', 'muff': 'muff_roles_and_recovery',
        'touchback': 'dead_ball_and_receiving_restart', 'fair_catch': 'fair_catch_signal',
        'downed': 'dead_ball_spot', 'out_of_bounds': 'dead_ball_spot',
    },
    'field_goal': {
        'made': 'field_goal_scoring', 'missed': 'missed_kick_restart',
        'blocked': 'blocked_field_goal_recovery',
    },
    'kickoff': {
        'return': 'return_facts', 'muff': 'muff_roles_and_recovery',
        'touchback': 'dead_ball_and_receiving_restart', 'fair_catch': 'fair_catch_signal',
        'downed': 'dead_ball_spot', 'out_of_bounds': 'kickoff_oob_choice_and_restart',
        'short_of_landing_zone': 'kickoff_short_landing_choice_and_restart',
        'kicking_team_recovery': 'kickoff_dead_ball_recovery',
    },
}


def playbook_profile_path(playbook_dir, team, season=2025):
    """Resolve schedule/PBP team codes to the nflverse playbook filename vocabulary."""
    profile_team = gridiron_bridge.nfl_team_codes.to_nflverse_team_code(team)
    return str(Path(playbook_dir) / f'{profile_team}-{season}.json')


def _clamp(value, low, high):
    return min(high, max(low, value))


def _sigmoid(value):
    return 1 / (1 + math.exp(-_clamp(value, -30, 30)))


# Use the same live-evidence validation at transport and game mapping boundaries.
_executed_rpo_branch = gridiron_bridge.executed_rpo_branch


def _fumble_recovery_touchback(result):
    """A defender gained an opponent's loose ball in his own end zone and died there.

    Requires the engine's own ruling event; never inferred from a goal-line spot.
    """
    outcome = result.get('result') or {}
    if outcome.get('event') != 'touchback' or (outcome.get('fumble') or {}).get('recovery_side') != 'D':
        return False
    rulings = [event for event in result.get('events') or [] if event.get('type') == 'own_end_zone_ruling']
    if len(rulings) != 1 or rulings[0].get('ruling') != 'touchback' or rulings[0].get('team') != 'D':
        raise ValueError('gridiron_fumble_touchback_evidence_invalid')
    return True


def classify_live_scrimmage_result(call, result):
    """Separate snap action, possession history, score facts and dead-ball cause."""
    outcome = result.get('result') or {}
    events = result.get('events') or []
    action = (call.get('offense') or {}).get('call') or {}
    family = action.get('family')
    reason = outcome.get('event')
    interceptions = [event for event in events if event.get('type') == 'interception']
    throws = [event for event in events if event.get('type') == 'throw']
    catches = [event for event in events if event.get('type') == 'catch']
    sackers = (result.get('participants') or {}).get('sackers') or []
    fumble = outcome.get('fumble')
    if reason not in GRIDIRON_SCRIMMAGE_DEAD_BALL_REASONS:
        raise ValueError('gridiron_dead_ball_reason_unsupported:' + str(reason))

    # This is the offensive action that began at the snap. It remains distinct
    # from the later carrier, which may be a defender or a fumble recoverer.
    if family not in ('run', 'pass'):
        raise ValueError('gridiron_original_offensive_action_unsupported:' + str(family))
    rpo_branch = _executed_rpo_branch(call, result)
    if reason == 'touchback' and not interceptions and not _fumble_recovery_touchback(result):
        raise ValueError('gridiron_touchback_missing_defensive_possession')
    if interceptions:
        snap_event = 'interception'
    elif reason == 'incomplete':
        snap_event = 'pass_incomplete'
    elif reason == 'sack' or sackers:
        snap_event = 'sack'
    elif family == 'run' or rpo_branch == 'run':
        snap_event = 'run'
    elif catches:
        snap_event = 'pass_complete'
    elif (not throws and outcome.get('carrier_id')
          == ((call.get('offense') or {}).get('lineup') or {}).get('QB')):
        snap_event = 'run'  # a live QB scramble is a run even when the call began as a pass
    else:
        raise ValueError('gridiron_action_and_live_events_do_not_classify:' + str(reason))

    possession_history = []
    for event in events:
        if event.get('type') not in GRIDIRON_SCRIMMAGE_POSSESSION_EVENTS:
            continue
        possession_history.append({key: event.get(key) for key in (
            'type', 'player_id', 'fumbler_id', 'recoverer_id', 'team', 'recovery_team',
            'recovery_spot', 'at', 'spot') if key in event})
    if fumble is not None:
        fumble_event = next((item for item in possession_history if item['type'] == 'fumble'), None)
        if fumble_event is None:
            fumble_event = {'type': 'fumble'}
            possession_history.append(fumble_event)
        recovery_event = next((item for item in possession_history if item['type'] == 'fumble_recovery'), None)
        if recovery_event is None:
            recovery_event = {'type': 'fumble_recovery'}
            possession_history.append(recovery_event)
        for key in ('fumbler_id', 'fumble_spot'):
            if key in fumble:
                fumble_event.setdefault(key, fumble[key])
        for key in ('fumbler_id', 'recoverer_id', 'recovery_team', 'recovery_spot'):
            if key in fumble:
                recovery_event.setdefault(key, fumble[key])

    scoring_events = [event for event in events if event.get('type') in ('touchdown', 'safety')]
    if len(scoring_events) > 1:
        raise ValueError('gridiron_multiple_terminal_scoring_events')
    score_kind = ('touchdown' if outcome.get('is_touchdown') else
                  'safety' if reason == 'safety' else None)
    if score_kind is not None and not scoring_events:
        raise ValueError('gridiron_terminal_scoring_fact_missing')
    if scoring_events and score_kind != scoring_events[0].get('type'):
        raise ValueError('gridiron_scoring_event_disagrees_with_terminal_facts')
    scoring_side = scoring_events[0].get('team') if scoring_events else None
    if scoring_side not in (None, 'O', 'D'):
        raise ValueError('gridiron_scoring_team_side_invalid:' + str(scoring_side))
    scoring = ({'kind': score_kind,
                'team': scoring_side}
               if score_kind else None)
    final_possession = outcome.get('possession_team')
    if fumble is not None and fumble.get('recovery_team') is not None:
        if final_possession is not None and final_possession != fumble.get('recovery_team'):
            raise ValueError('gridiron_final_possession_disagrees_with_fumble_recovery')
        final_possession = fumble.get('recovery_team')
    return {
        'original_offensive_action': {'family': family, 'concept': action.get('concept')},
        'snap_event': snap_event,
        **({'executed_rpo_family': rpo_branch} if rpo_branch is not None else {}),
        'possession_history': possession_history,
        'final_possession_team': final_possession,
        'scoring': scoring,
        'dead_ball_reason': reason,
    }


class AutonomousTimeoutDecisions:
    """Timeout calls from live clock, score and possession, with a separate quality rating."""

    def __init__(self, execution, remaining, points):
        self.execution = execution
        self.left = dict(remaining)
        self.points = dict(points)
        self.clock = execution.snap_clock

    def decide(self, _rng, before, after, terminal, event, row):
        if (after is not None and after.get('offense') != before.get('offense')):
            return None, {'caller_team': None,
                          'decision': 'possession_change_already_stops_clock'}
        if (after is None or after.get('down') is None or terminal in ('touchdown', 'safety', 'field_goal_attempt', 'punt')
                or event == 'pass_incomplete' or row.get('out_of_bounds')):
            return None, {'caller_team': None, 'decision': 'no_live_clock_value'}
        quarter, clock = before['quarter'], before['clock']
        exact=getattr(self.execution,'exact_legal_placement',False)
        if quarter not in ((2,4,5) if exact else (2,4)) or not 0 < clock <= 120:
            return None, {'caller_team': None, 'decision': 'outside_late_half_window'}
        if exact and math.ceil(row.get('live_elapsed_seconds',0))>=clock:
            return None, {'caller_team': None, 'decision': 'period_expired_before_timeout'}
        offense, defense = after['offense'], after['defense']
        trailing = [team for team in (offense, defense)
                    if self.points.get(team, 0) < self.points.get(defense if team == offense else offense, 0)]
        eligible = [team for team in trailing if self.left.get(team, 0) > 0]
        if not eligible or row.get('clock_stopped'):
            return None, {'caller_team': None, 'decision': 'no_trailing_team_timeout_value'}
        caller = max(eligible, key=lambda team: (self.execution.coaching_quality(team, 'timeout'), team))
        quality = self.execution.coaching_quality(caller, 'timeout')
        urgency = _clamp((121 - clock) / 120, 0, 1)
        probability = quality / 100 * urgency
        rng = random.Random(self.execution._decision_seed(row['play_id'], 'timeout'))
        if getattr(self.execution,'staff',None):
            probability = int(clock <= 95)
        called = bool(probability) if getattr(self.execution,'staff',None) else rng.random() < probability
        if called:
            self.left[caller] -= 1
        return (caller if called else None), {
            'caller_team': caller if called else None,
            'decision': 'preserve_clock_for_trailing_team',
            'clock_seconds': clock,
            'score_margin_for_caller': self.points.get(caller, 0) - self.points.get(
                defense if caller == offense else offense, 0),
            'timeouts_before': self.left.get(caller, 0) + int(called),
            'quality_rating': quality,
            'call_probability': probability,
            'called': called,
            'information_available': ['current_score', 'current_clock', 'current_possession', 'timeouts_remaining'],
        }

    def runoff(self, _rng, _cell, _event, _row, runoff, called, _late):
        return runoff

    def out_of_bounds(self, row):
        return bool(row.get('out_of_bounds'))

    def margin(self, team):
        other = next((key for key in self.points if key != team), None)
        return self.points.get(team, 0) - (self.points.get(other, 0) if other else 0)


def validate_special_teams_profiles(call):
    """Mirror the required profile fields at the pinned special-teams.js input boundary.

    The full smoke game still exercises the real Node validator; this gate
    exposes missing fields before kickoff, even if the game never punts.
    """
    kicking, receiving = call['lineups']['kicking'], call['lineups']['receiving']
    common = ('SPD', 'ACC', 'AGI', 'STR', 'AWR')
    units = [
        ([kicking['punter' if call['kind'] == 'punt' else 'kicker']], ('KPW', 'KAC')),
        (kicking['coverage'], ('PUR', 'TAK', 'BSH', 'RBK')),
        ([receiving['returner']], ('CTH', 'CAR', 'BCV', 'ELU', 'TRK', 'PRC')),
        (receiving['blockers'], ('RBK', 'IBL', 'CTH', 'CAR')),
    ]
    for ids, required in units:
        for pid in ids:
            ratings = call['player_profiles'][pid]['ratings']
            for name in (*common, *required):
                value = ratings.get(name)
                if type(value) not in (int, float) or not math.isfinite(value) or not 1 <= value <= 99:
                    raise ValueError(f'AUTONOMOUS_SPECIAL_TEAMS_RATING_MISSING_OR_INVALID:{call["kind"]}:{pid}:{name}')
            for name, value in ratings.items():
                if (name not in SPECIAL_TEAMS_RATING_KEYS or type(value) not in (int, float)
                        or not math.isfinite(value) or not 1 <= value <= 99):
                    raise ValueError(f'AUTONOMOUS_SPECIAL_TEAMS_RATING_INVALID:{call["kind"]}:{pid}:{name}')


def require_snapshot_for_launch(snapshot, *, allow_unverified_snapshot=False):
    """Use the roster the snapshot sealed. Every model reads this same roster_resolution, so V1 Complete
    does not rebuild it with its own copy of the roster code (a copy that lagged the builder rejected
    week 15 snapshots made with the newer return-date rule). The snapshot hash covers the roster.
    Snapshot verification is reported evidence, not a gate (Micah 2026-12-22). The keyword stays for
    callers that still pass it."""
    expected = snapshot.get('snapshot_sha256')
    body = {key: value for key, value in snapshot.items() if key != 'snapshot_sha256'}
    if not isinstance(expected, str) or expected != pregame_snapshot._canonical_hash(body):
        raise ValueError('AUTONOMOUS_SNAPSHOT_HASH_MISMATCH')
    frozen = snapshot.get('roster_resolution')
    if not isinstance(frozen, dict) or not all(isinstance(frozen.get(side), dict) for side in ('home', 'away')):
        raise ValueError('AUTONOMOUS_SNAPSHOT_ROSTER_RESOLUTION_MISSING')
    if frozen.get('matchup_blocks'):
        raise ValueError('AUTONOMOUS_SNAPSHOT_ROSTER_BLOCKED: ' + ', '.join(map(str, frozen['matchup_blocks'])))
    return frozen

class AutonomousGameExecution:
    """The SLC callback provider backed by one persistent Gridiron process."""
    staff = None

    def __init__(self, *, seed, snapshot_path, participation_path, participation_sha256,
                 playbook_dir, playbook_manifest, engine_root, ratings_path=None,
                 coaching_profiles=None, participation_snap_counts=None, participation_entry_current=True,
                 allow_unverified_snapshot=False, exact_legal_placement=False,
                 research_play_policy=False, expanded_pass_policy=False, expanded_run_policy=False,
                 unified_engine_commit=None, ordinary_exact_placement=False, research_commits=(), coaching_week_path=None):
        if coaching_week_path and (not unified_engine_commit or not exact_legal_placement or
                                   expanded_pass_policy or expanded_run_policy or research_play_policy or
                                   ordinary_exact_placement):
            raise ValueError('staff requires dedicated exact unified execution')
        self.unified_engine_commit = unified_engine_commit
        self.research_commits = tuple(research_commits)
        self.ordinary_exact_placement = bool(ordinary_exact_placement)
        self.exact_legal_placement = bool(exact_legal_placement or ordinary_exact_placement)
        self.research_play_policy = bool(research_play_policy)
        self.expanded_pass_policy = bool(expanded_pass_policy)
        self.expanded_run_policy = bool(expanded_run_policy)
        if self.research_play_policy and self.ordinary_exact_placement:
            raise ValueError('ordinary_exact_candidate_forbids_research_play_policy')
        if self.research_play_policy and not self.exact_legal_placement:
            raise ValueError('research_play_policy_requires_exact_placement')
        if self.expanded_pass_policy and (not self.exact_legal_placement or unified_engine_commit is None):
            raise ValueError('expanded_pass_policy_requires_exact_unified_execution')
        if self.expanded_run_policy and (not self.exact_legal_placement or unified_engine_commit is None):
            raise ValueError('expanded_run_policy_requires_exact_unified_execution')
        self.seed = int(seed)
        self.snapshot_path = str(snapshot_path)
        self.snapshot = pregame_snapshot.load_frozen_snapshot(self.snapshot_path)
        self.allow_unverified_snapshot = allow_unverified_snapshot
        self.teams = (self.snapshot['schedule']['home_team'], self.snapshot['schedule']['away_team'])
        self.team_by_side = {'A': self.teams[0], 'B': self.teams[1]}
        self._actor_resolved_rosters = require_snapshot_for_launch(
            self.snapshot, allow_unverified_snapshot=allow_unverified_snapshot)
        self._eligible_rosters = {side: v1_complete_roster.eligible_rows(self._actor_resolved_rosters[side])
                                  for side in ('home', 'away')}
        prior_season = int(self.snapshot['schedule']['season']) - 1
        self.profile_paths = {team: playbook_profile_path(playbook_dir, team, prior_season) for team in self.teams}
        self.playbook_manifest = str(playbook_manifest)
        self.participation_sha256 = participation_sha256
        self.field = participation_field.Field.load(participation_path, participation_sha256)
        snaps = snap_update.SnapCounts.load(*participation_snap_counts) if participation_snap_counts else None
        self.participation = shared_participation.Policy(self.field, self.snapshot, snaps, participation_entry_current,
                                                         resolved=self._actor_resolved_rosters)
        self.engine_root = str(engine_root)
        self.ratings_path = ratings_path
        self.coaching_profiles = coaching_profiles or {}
        self.snap_clock = snap_clock.SnapClock.load()
        self.contract_v3_commit = gridiron_bridge._check_ceg_contract_v3()
        self._play_prior_cache = {}
        self.preflight_report = self.preflight_inputs()
        self.session = gridiron_bridge.GridironSession(self.engine_root, player_evaluation_mode='shared_snapshot',
            exact_legal_placement=self.exact_legal_placement, unified=unified_engine_commit is not None,
            unified_engine_commit=unified_engine_commit,
            ordinary_exact_placement=self.ordinary_exact_placement, research_commits=self.research_commits)
        try:
            if coaching_week_path:
                self.staff = coaching_week.from_snapshot(coaching_week_path, self.snapshot, self.session)
                self.snap_clock.staff_tempo = True
                self.preflight_report['staff_digest'] = coaching_week.digest(self.staff.plans)
            # Exercise the actual server protocol without simulating or consuming a seed.
            self.session.request('example_run_assignments', direction='right')
            self.session.request('example_assignments', concept='slant_flat', coverage='man', direction='right')
            if self.research_play_policy or self.expanded_pass_policy:
                for concept in self._pass_catalog()[0]:
                    for coverage in ('cover_1', 'cover_3'):
                        for direction in ('left', 'right'):
                            call = {'offense': {'call': {'family': 'pass', 'concept': 'assigned',
                                                         'direction': direction}},
                                    'defense': {'call': {'coverage': coverage}}}
                            gridiron_bridge.assign_research_pass(self.session, call, concept)
            if self.expanded_run_policy:
                for concept in gridiron_bridge.RESEARCH_RUN_CONCEPTS:
                    call = {'offense': {'call': {'family': 'run', 'concept': concept, 'direction': 'right'}},
                            'defense': {'call': {'coverage': 'cover_1'}}}
                    gridiron_bridge.assign_research_run(self.session, call, concept)
        except Exception:
            self.session.close()
            raise
        self.event_switches = EventExpansionSwitches()
        self.event_manifest_sha256 = hashlib.sha256(
            (f'{self.session.commit}:{gridiron_bridge.PLAYBOOK_MANIFEST_SHA256}:{participation_sha256}:'
             f'{self.snap_clock.sha256}:{shared_participation.VERSION}:'
             f'{snaps.sha256 if snaps else None}:{participation_entry_current}').encode()
        ).hexdigest()
        if self.exact_legal_placement:
            self.event_manifest_sha256 = hashlib.sha256(
                (self.event_manifest_sha256 + ':exact-legal-placement-v1').encode()).hexdigest()
        if self.ordinary_exact_placement:
            self.event_manifest_sha256 = hashlib.sha256(
                (self.event_manifest_sha256 + ':ordinary-exact-candidate').encode()).hexdigest()
        if self.research_play_policy or self.expanded_pass_policy:
            self.event_manifest_sha256 = hashlib.sha256(
                (self.event_manifest_sha256 + ':' + self._pass_catalog()[1] + ':' +
                 ','.join(self._pass_catalog()[0])).encode()).hexdigest()
        if self.expanded_run_policy:
            self.event_manifest_sha256 = hashlib.sha256(
                (self.event_manifest_sha256 + ':' + gridiron_bridge.RESEARCH_RUN_POLICY + ':' +
                 ','.join(gridiron_bridge.RESEARCH_RUN_CONCEPTS)).encode()).hexdigest()
        if self.staff:
            self.event_manifest_sha256 = coaching_week.digest([self.event_manifest_sha256, self.staff.plans])
        self.play_index = 0
        self.last_generated_play = None
        self.last_failed_transition = None
        self.current_score_diff = 0

    def preflight_inputs(self):
        """Validate the actual runtime dependencies before starting a live game.

        Build calls with the same bridge and eligibility policy used during play.
        This tests executable role coverage, not just the generic snapshot schema.
        No play is executed and no participation state is committed.
        """
        engine_commit = (gridiron_bridge._check_unified_engine(self.engine_root,self.unified_engine_commit)
            if self.unified_engine_commit else gridiron_bridge._check_engine(self.engine_root,
                exact_legal_placement=getattr(self, 'exact_legal_placement', False),
                ordinary_exact_placement=getattr(self, 'ordinary_exact_placement', False),
                research_commits=getattr(self, 'research_commits', ())))
        rating_path = self._rating_profile_path()
        if not Path(rating_path).is_file():
            raise ValueError('AUTONOMOUS_RATINGS_FILE_MISSING: ' + rating_path)
        ratings, rating_source = gridiron_bridge._ratings(rating_path)
        if not self.allow_unverified_snapshot and rating_source.get('schema') != 'gridiron-player-ratings-provenance-v1':
            raise ValueError('AUTONOMOUS_RATINGS_PROVENANCE_MISSING')
        missing = []
        for side, roster in self._eligible_rosters.items():
            for player in roster:
                pid = player['gsis_id']
                row = ratings.get(pid)
                if not isinstance(row, dict) or not isinstance(row.get('ratings'), dict):
                    missing.append(f'{side}:{pid}')
                    continue
                mass = (row.get('physics') or {}).get('mass')
                if (type(mass) not in (int, float) or not math.isfinite(mass) or not 50 <= mass <= 200):
                    missing.append(f'{side}:{pid}:mass')
                role = participation_field.SKILL.get(player['pos_abb'], player['pos_abb'])
                if role in ('QB', 'RB', 'WR', 'TE'):
                    gridiron_bridge._validate_player_ratings(pid, role, row['ratings'], 'pass')
                    gridiron_bridge._validate_player_ratings(pid, role, row['ratings'], 'run')
        if missing:
            raise ValueError('AUTONOMOUS_ELIGIBLE_PLAYER_PROFILES_MISSING: ' + ','.join(missing))
        checks = []
        for side, team in self.team_by_side.items():
            other = 'B' if side == 'A' else 'A'
            opponent = self.team_by_side[other]
            self._playbook_prior(team)
            state = {'offense': side, 'defense': other, 'quarter': 1, 'clock': 900,
                     'down': 1, 'togo': 10, 'yl': 75, 'offense_direction': 1 if side == 'A' else -1}
            prepared = self.participation.prepare(team, state, 0, group='11')
            for family in ('run', 'pass'):
                gridiron_bridge.build_call(
                    self.snapshot_path, self.field, self.participation_sha256,
                    self.profile_paths, self.playbook_manifest, seed=0, family=family, state=state,
                    ratings_path=rating_path, prepared_participation=prepared,
                    resolved_rosters=self._actor_resolved_rosters)
                checks.append(f'{team}:{family}')
            for kind, spot in (('kickoff', 65), ('punt', 60), ('field_goal', 25)):
                call, _, _ = self._special_teams_call(kind, team, opponent, spot, 0)
                validate_special_teams_profiles(call)
                checks.append(f'{team}:{kind}')
        return {'snapshot_sha256': self.snapshot['snapshot_sha256'],
                'snapshot_verified': (self.snapshot.get('evaluation') or {}).get('verified') is True,
                'roster_resolution_hash': self._actor_resolved_rosters['content_hash'],
                'rating_profile_sha256': gridiron_bridge._sha(rating_path),
                'rating_source': rating_source,
                'participation_sha256': self.participation_sha256,
                'participation': self.participation.provenance,
                'snap_clock_sha256': self.snap_clock.sha256,
                'playbook_manifest_sha256': gridiron_bridge.PLAYBOOK_MANIFEST_SHA256,
                'playbook_profiles_sha256': {team: gridiron_bridge._sha(path) for team, path in self.profile_paths.items()},
                'gridiron_engine_commit': engine_commit, 'validated_call_types': checks,
                'legal_placement_mode': 'exact' if self.exact_legal_placement else 'legacy_integer',
                'research_play_policy': self.research_play_policy,
                'expanded_pass_policy': self.expanded_pass_policy,
                'expanded_run_policy': self.expanded_run_policy,
                'ordinary_exact_placement': self.ordinary_exact_placement,
                'research_mode': bool(self.allow_unverified_snapshot or self.exact_legal_placement)}

    def close(self):
        self.session.close()

    def _rating_profile_path(self):
        if self.ratings_path:
            return str(self.ratings_path)
        game_id = self.snapshot.get('schedule', {}).get('game_id')
        if game_id:
            game_profile = Path(self.engine_root) / 'data' / f'ratings-{game_id}.json'
            if game_profile.is_file():
                return str(game_profile)
        return str(Path(self.engine_root) / 'data' / 'ratings.json')

    def coaching_quality(self, team, decision):
        profile = getattr(self, 'coaching_profiles', {}).get(self.team_by_side.get(team, team), {})
        value = profile.get(f'{decision}_quality', 70)
        return int(_clamp(value, 1, 99))

    def timeout_model(self, remaining, points):
        return AutonomousTimeoutDecisions(self, remaining, points)

    def apply_event(self, state, event_record):
        try:
            if isinstance(event_record, ceg_contract_v4.ExactExtendedV4):
                applied = event_expansion_rules.apply_exact_extended(state,event_record,switches=self.event_switches)
            elif isinstance(event_record, ceg_contract_v3.GeneratedPlayV3):
                applied = event_expansion_rules.apply_v3_play(
                    state, event_record, switches=self.event_switches)
            else:
                adapters = {
                    'punt': event_expansion_rules.apply_punt_play,
                    'field_goal_attempt': event_expansion_rules.apply_field_goal_play,
                    'kickoff': event_expansion_rules.apply_kickoff_play,
                }
                adapter = adapters.get(event_record.event)
                applied = (event_expansion_rules.apply_scrimmage_play(
                    state, event_record, switches=self.event_switches) if adapter is None else
                    adapter(state, event_record, switches=self.event_switches))
        except Exception as exc:
            generated = getattr(self, 'last_generated_play', None) or {}
            self.last_failed_transition = {
                **generated,
                'state': dict(state),
                'error_type': type(exc).__name__,
                'error': str(exc),
                'event_record': asdict(event_record),
            }
            raise
        if applied.scoring_team is not None:
            self.current_team = applied.scoring_team
        return applied

    def _decision_seed(self, play_index, purpose):
        material = f'{self.seed}:{play_index}:{purpose}'.encode()
        return int.from_bytes(hashlib.sha256(material).digest()[:8], 'big')

    def _playbook_prior(self, team):
        if team not in self._play_prior_cache:
            path = self.profile_paths[team]
            prior = gridiron_bridge._profile(path, self.playbook_manifest,
                                             int(self.snapshot['schedule']['season']), team)
            self._play_prior_cache[team] = prior
        return self._play_prior_cache[team]

    def _select_fourth_down(self, state, side, play_index):
        """Select the gameplay policy independently of the precision of legal placement."""
        yl, togo = state['yl'], state['togo']
        if self.staff:
            action, reason = coaching_week.fourth(dict(state, margin=self.current_score_diff))
            action = 'field_goal' if action == 'fg' else action
            return action, dict(choice=action, reason=reason, policy='staff-v1',
                                information_available=['down','distance','field_position','score','clock'])
        if getattr(self,'research_play_policy',False):
            # Do not optimize fabricated conversion/make probabilities. A deliberately
            # simple control policy until measured engine capability is available.
            margin=self.current_score_diff
            late=state['quarter'] in (4,5) and state['clock']<=120
            distance=yl+17
            if late and margin<-3:
                choice,reason='go','late_deficit_requires_touchdown'
            elif togo<=1:
                choice,reason='go','one_yard_or_less'
            elif distance<=40:
                choice,reason='field_goal','short_kick_control'
            else:
                choice,reason='punt','field_position_control'
            return choice,{'choice':choice,'policy':'uncalibrated_fourth_down_control_v1',
                'reason':reason,'kick_distance_yards':distance,'score_margin':margin,
                'candidate_expected_points':None,'conversion_probability':None,'field_goal_make_probability':None,
                'information_available':['down','distance','field_position','score','clock'],
                'calibration_status':'not_calibrated'}
        prior = self._playbook_prior(self.team_by_side[side])
        q_go = _sigmoid(1.65 - 0.2 * togo)
        def expected_points(yards_to_goal):
            return max(0.0, 5.5 - 0.072 * _clamp(yards_to_goal, 0, 100))

        go_ev = q_go * expected_points(max(1, yl - togo)) - (1 - q_go) * expected_points(100 - yl)
        candidates = {'go': go_ev}
        punt_net = 42.0
        punt_start = int(_clamp(round(100 - yl + punt_net), 1, 99))
        candidates['punt'] = -expected_points(punt_start)
        kick_distance = yl + 17
        if kick_distance <= 65:
            p_make = _sigmoid((62 - kick_distance) * 0.16 + 0.45)
            missed_start = (game_state.missed_field_goal_spot(game_state.kick_spot_yardline_100(yl))
                            if getattr(self,'exact_legal_placement',False) else max(80,int(_clamp(round(100-yl-7),1,99))))
            candidates['field_goal'] = p_make * 3 - (1 - p_make) * expected_points(missed_start)

        quality = self.coaching_quality(side, 'fourth_down')
        # Lower decision quality spreads probability across alternatives; it never changes execution.
        temperature = max(0.08, (100 - quality) / 18)
        weights = {option: math.exp(_clamp((value - max(candidates.values())) / temperature, -40, 0))
                   for option, value in candidates.items()}
        # Team season play calling is a tendency prior, independent of the coach's decision quality.
        if 'go' in weights:
            weights['go'] *= 0.75 + 0.5 * (1 - prior['pass_rate'])
        rng = random.Random(self._decision_seed(play_index, 'fourth_down'))
        choice = rng.choices(list(weights), weights=list(weights.values()), k=1)[0]
        return choice, {'choice': choice, 'candidate_expected_points': candidates,
                        'coaching_quality': quality, 'team_run_pass_tendency': prior['pass_rate'],
                        'decision_temperature': temperature,
                        'information_available': ['down', 'distance', 'field_position', 'score', 'clock']}

    def _choose_family(self, state, side, play_index, personnel):
        supported = personnel['supported_families']
        if not supported or any(f not in ('run', 'pass') for f in supported):
            raise ValueError('autonomous_unsupported_family_candidates')
        if len(supported) == 1:
            return supported[0]
        team = self.team_by_side[side]
        pass_rate = self._playbook_prior(team)['pass_rate']
        # Distance and down shape the decision around the prior; nothing uses a future result.
        if state['down'] == 1:
            pass_rate += 0.02
        elif state['down'] == 3:
            pass_rate += _clamp((state['togo'] - 5) * 0.035, -0.1, 0.25)
        return 'pass' if random.Random(self._decision_seed(play_index, 'play_family')).random() < _clamp(
            pass_rate, 0.05, 0.95) else 'run'

    def _prepare_scrimmage_call(self, state, side, play_index, purpose, forced_family=None):
        """Resolve persistent skill players and the complete lineup before choosing a call."""
        seed = self._decision_seed(play_index, purpose)
        if self.staff:
            team = self.team_by_side[side]
            opponent = self.team_by_side[state['defense']]
            is_try = purpose.startswith('two_point')
            view = dict(index=play_index, team=team, opponent=opponent, margin=self.current_score_diff,
                        quarter=state['quarter'], clock=state['clock'], down=state['down'],
                        togo=state['togo'], yl=state['yl'], pending='two' if is_try else None,
                        attempt=purpose)
            prepared = self.participation.prepare(team, state, seed, group='11',
                selector=coaching_week.Rotation(), unavailable=self.staff.live[team]['outs'])
            receivers = sorted(pid for pid, role in prepared['slots'].items() if role == 'WR')
            view['receivers'] = {f'WR{i+1}': pid for i, pid in enumerate(receivers)}
            decision = self.staff.decide(view)
            forced_family = 'run' if decision['attack']['concept'] in self.staff.catalog['run'] else 'pass'
        else:
            prepared = self.participation.prepare(self.team_by_side[side], state, seed, group='11')
        def select(personnel):
            return forced_family if forced_family is not None else self._choose_family(
                state, side, play_index, personnel)
        call, provenance = gridiron_bridge.build_call(
            self.snapshot_path, self.field, self.participation_sha256,
            self.profile_paths, self.playbook_manifest, seed=seed, family=None, state=state,
            ratings_path=self._rating_profile_path(), prepared_participation=prepared,
            resolved_rosters=getattr(self, '_actor_resolved_rosters', None), choose_family=select)
        if self.staff:
            for unit in ('offense','defense'):
                if set(call[unit]['lineup'].values()).intersection(self.staff.live[call[unit]['team']]['outs']):
                    raise ValueError('staff unavailable player still in lineup')
            coaching_week.bind(self.session, call, decision)
            provenance.update(staff_decision=decision,staff_state=view)
        return call, provenance, prepared

    def _commit_scrimmage_participation(self, prepared, result):
        # A pre-snap penalty is not a played snap. Tries share normal stints.
        if any(event.get('type') == 'snap' for event in result.get('events', ())):
            self.participation.commit(prepared)

    def _pass_catalog(self):
        return gridiron_bridge.pass_catalog(getattr(self, 'expanded_pass_policy', False))

    def _choose_research_pass_concept(self, play_index):
        # Independent pre-snap RNG domain. Equal support is a diagnostic control,
        # not an estimated NFL call distribution or a promise of equal outcomes.
        concepts, _, domain = self._pass_catalog()
        return random.Random(self._decision_seed(play_index, domain)).choice(concepts)

    def _choose_research_run_concept(self, play_index):
        return random.Random(self._decision_seed(play_index, 'research_run_concept_v1')).choice(
            gridiron_bridge.RESEARCH_RUN_CONCEPTS)

    def event_source(self, state, context):
        self.play_index = int(context['play_index'])
        self.current_score_diff = int(context.get('score_diff', 0))
        side = state['offense']
        decision_note = None
        family = None
        selected = 'scrimmage'
        if state['down'] == 4:
            selected, fourth_down = self._select_fourth_down(state, side, self.play_index)
            decision_note = {'coaching_decision': fourth_down}
        if selected == 'field_goal':
            event, play_type = 'field_goal_attempt', 'field_goal'
        elif selected == 'punt':
            event, play_type = 'punt', 'punt'
        else:
            call_state = {**state, 'offense_direction': context['direction'],
                          'exact_legal_placement':getattr(self,'exact_legal_placement',False)}
            call, provenance, prepared = self._prepare_scrimmage_call(
                call_state, side, self.play_index, 'gridiron',
                forced_family=selected if selected in ('run', 'pass') else None)
            family = call['offense']['call']['family']
            if family == 'pass' and (self.research_play_policy or self.expanded_pass_policy):
                concept = self._choose_research_pass_concept(self.play_index)
                concepts, policy, domain = self._pass_catalog()
                selection = {'policy': policy,
                             'selected_concept': concept,
                             'eligible_concepts': list(concepts),
                             'selection_seed': self._decision_seed(self.play_index, domain),
                             'calibration_status': 'not_calibrated'}
                provenance['pass_concept_selection'] = selection
                decision_note = {**(decision_note or {}), 'pass_concept_selection': selection}
                self.last_generated_play = {'call': call, 'state': dict(state), 'provenance': provenance}
                gridiron_bridge.assign_research_pass(self.session, call, concept)
            elif family == 'run' and self.expanded_run_policy:
                concept = self._choose_research_run_concept(self.play_index)
                selection = {'policy': gridiron_bridge.RESEARCH_RUN_POLICY,
                             'selected_concept': concept,
                             'eligible_concepts': list(gridiron_bridge.RESEARCH_RUN_CONCEPTS),
                             'selection_seed': self._decision_seed(self.play_index, 'research_run_concept_v1'),
                             'calibration_status': 'not_calibrated'}
                provenance['run_concept_selection'] = selection
                decision_note = {**(decision_note or {}), 'run_concept_selection': selection}
                self.last_generated_play = {'call': call, 'state': dict(state), 'provenance': provenance}
                gridiron_bridge.assign_research_run(self.session, call, concept)
            if self.staff:
                decision_note = dict(decision_note or {}, staff=provenance['staff_decision'])
            result, timing = self.session.play(call)
            self._commit_scrimmage_participation(prepared, result)
            return self._map_scrimmage_result(call, result, timing, provenance, state, context,
                                              decision_note, family)
        play_id = int(context['play_index'])
        row = {'game_id': self.snapshot['schedule']['game_id'], 'play_id': play_id,
               'play_type': play_type,
               'dead_ball_seconds': 0.0, 'clock_stopped': True, 'out_of_bounds': False,
               'decision_note': decision_note,
               'participants': {'attribution': 'autonomous_execution', 'timeout': False,
                                'out_of_bounds': False}}
        # E1 requires a row shell before invoking the live kick executor. This
        # zero-runoff placeholder is never a punt or field-goal outcome.
        return {'event': event, 'row': row, 'clock_runoff_seconds': 0.0, 'spot': None}

    def _map_scrimmage_result(self, call, result, timing, provenance, state, context,
                              decision_note, family):
        if self.staff:
            coaching_week.observe_result(self.staff, call, result, provenance)
        engine_result = result
        backward = (result.get('result') or {}).get('backward_pass')
        if backward and backward.get('recovery') and (
                backward['recovery'].get('kind') == 'ground_recovery'
                or backward['recovery'].get('team') == 'D'):
            result = self._backward_pass_fumble_result(call, result, context['direction'])
        outcome = result['result']
        self.last_generated_play = {
            'call': call,
            'gridiron_result': {'result': engine_result['result'], 'participants': engine_result.get('participants'),
                                'events': engine_result.get('events')},
            'state': dict(state),
            **({'pass_concept_selection': provenance['pass_concept_selection']}
               if 'pass_concept_selection' in provenance else {}),
            **({'run_concept_selection': provenance['run_concept_selection']}
               if 'run_concept_selection' in provenance else {}),
        }
        if (not all(isinstance(outcome.get(key), (int, float)) and math.isfinite(outcome[key])
                    for key in ('yards_gained', 'elapsed_seconds'))
                or not isinstance(outcome.get('final_ball_spot'), dict)
                or not isinstance(outcome['final_ball_spot'].get('x_yards'), (int, float))
                or not math.isfinite(outcome['final_ball_spot']['x_yards'])):
            raise ValueError('gridiron_nonfinite_live_result')
        if outcome.get('loose_ball_ruling') is not None:
            return self._map_loose_fumble(call,result,timing,provenance,state,context,decision_note,family)
        direction = context['direction']
        los_x = call['situation']['yardline_100']
        final_x = outcome['final_ball_spot']['x_yards']
        events = result['events']
        fumble = outcome.get('fumble')
        fumble_geometry = (_validate_gridiron_fumble_return(fumble, direction)
                           if fumble is not None else None)
        classification = classify_live_scrimmage_result(call, result)
        pass_interference = next((item for item in events if item['type'] == 'pass_interference'), None)
        if (pass_interference is None
                and abs(final_x - (los_x + direction * outcome['yards_gained'])) > 0.003):
            raise ValueError('gridiron_final_spot_mismatch')
        thrown = next((item for item in events if item['type'] == 'throw'), None)
        caught = next((item for item in events if item['type'] == 'catch'), None)
        interception = next((item for item in events if item['type'] == 'interception'), None)
        reason = classification['dead_ball_reason']
        if pass_interference is not None:
            if (family != 'pass' or thrown is None
                    or not isinstance(pass_interference.get('spot'), dict)):
                raise ValueError('gridiron_pass_interference_terminal_facts_invalid')
        event = classification['snap_event']
        # A legacy executor may report a tackle or sideline exit in the snap
        # offense's own end zone without adjudicating the safety. Use the
        # observed whistle and established possession, not rounded yardage.
        # The raw result remains immutable; only the typed legal ruling changes.
        if (event in ('run', 'pass_complete', 'sack') and fumble is None
                and interception is None and pass_interference is None
                and reason in ('tackle', 'sack', 'out_of_bounds')):
            whistle = next((item for item in reversed(events) if item.get('type') == 'whistle'), None)
            measured_x = final_x
            if whistle is not None:
                wx = (whistle.get('ball_spot') or {}).get('x')
                if (whistle.get('reason') != reason or type(wx) not in (int, float)
                        or not math.isfinite(wx) or abs(wx - final_x) > .003):
                    raise ValueError('gridiron_whistle_spot_disagrees_with_result')
                measured_x = wx
            own_relative = 100 - measured_x if direction == 1 else measured_x
            if own_relative >= 100:
                offensive_ids = set(call['offense']['lineup'].values())
                if (whistle is None or not 100 <= own_relative <= 110
                        or outcome.get('possession_team') != call['offense']['team']
                        or outcome.get('carrier_id') not in offensive_ids
                        or outcome.get('turnover') or outcome.get('is_touchdown')
                        or any(item.get('type') in GRIDIRON_SCRIMMAGE_POSSESSION_EVENTS
                               for item in events)):
                    raise ValueError('gridiron_own_end_zone_dead_ball_needs_established_offense_possession')
                reason = 'safety'
                final_x = 0 if direction == 1 else 100
                classification['legal_dead_ball_ruling'] = {
                    'reason': reason, 'raw_reason': classification['dead_ball_reason'],
                    'raw_x_yards': measured_x, 'legal_x_yards': final_x,
                    'basis': 'established_snap_offense_possession_dead_in_own_end_zone'}
            elif own_relative <= 0:
                raise ValueError('gridiron_opponent_goal_line_needs_explicit_touchdown_fact')
            else:
                final_x = measured_x
        if getattr(self,'exact_legal_placement',False) and pass_interference is not None:
            foul_index=events.index(pass_interference)
            if any(events.index(item)<=foul_index for item in (caught,interception) if item is not None):
                raise ValueError('dpi_must_precede_possession_acquisition')
        if outcome['turnover'] and interception is None and not (
                fumble is not None and fumble.get('recovery_side') == 'D'):
            raise ValueError('gridiron_turnover_lacks_possession_change_fact')
        if interception is not None and fumble is not None:
            gain = 0
        elif fumble is not None:
            fumble_x = fumble.get('fumble_spot', {}).get('x')
            if not isinstance(fumble_x, (int, float)) or not math.isfinite(fumble_x):
                raise ValueError('gridiron_fumble_spot_missing')
            # Use the same statistical spot as the typed possession fact.
            gain = state['yl'] - _physical_stat_spot(fumble_x, direction)
        elif event == 'interception':
            interception_at = interception.get('at')
            if not isinstance(interception_at, dict) or not isinstance(interception_at.get('x'), (int, float)):
                raise ValueError('gridiron_interception_location_missing')
            # The contract and possession geometry must share one projection.
            turnover_yl = _physical_stat_spot(interception_at['x'], direction)
            gain = state['yl'] - turnover_yl
        elif event in ('run', 'pass_complete', 'sack'):
            if outcome.get('is_touchdown'):
                gain = state['yl']
            elif reason == 'safety':
                gain = state['yl'] - 100
            else:
                gain = math.floor(outcome['yards_gained'])
                end = state['yl'] - gain
                projected = _physical_stat_spot(final_x, direction)
                if 0 < projected < 100 and not 0 < end < 100:
                    gain = state['yl'] - projected
        else:
            gain = 0
        exact_before = exact_ruling = None
        if getattr(self, 'exact_legal_placement', False):
            exact_before = reducer.PossessionState.from_mapping(state)
            if interception is None and fumble is None:
                # A DPI-whistled incomplete pass returns to the previous spot;
                # the foul's actual location is separately recorded.
                exact_ruling = ceg_contract_v4.ruling_from_engine(
                    exact_before, los_x if pass_interference and event=='pass_incomplete' else final_x,
                    direction, reason, event)
                gain = (ceg_contract_v4.statistical_spot(exact_before.yardline_100)
                        - ceg_contract_v4.statistical_spot(exact_ruling.dead_ball_yardline_100))
            else:
                stat_end = (fumble['fumble_spot']['x'] if fumble is not None else interception['at']['x'])
                gain = (0 if interception is not None and fumble is not None else
                        ceg_contract_v4.statistical_spot(exact_before.yardline_100)
                        - _physical_stat_spot(stat_end,direction))
        spot = None
        penalty_decision = (self._decide_pass_interference(call, result, state, direction,
                            pass_interference, context['play_index']) if pass_interference else None)
        event_record = self._ceg_play(call, result, event, gain, state, direction, los_x,
                                      final_x, reason, interception, caught, thrown, pass_interference,
                                      penalty_decision)
        if interception is not None and fumble is not None:
            event_record = self._ceg_play_v3_turnover_chain(event_record, result, interception, direction)
        if exact_before is not None:
            if exact_ruling is not None:
                event_record = ceg_contract_v4.from_base(event_record, exact_before, exact_ruling)
            else:
                dead_x = fumble['dead_ball_spot']['x'] if fumble is not None else final_x
                dead = ceg_contract_v4.exact_field_spot(dead_x,direction)
                restart = event_record.possession.next_yardline_100 if event_record.possession.touchback else None
                event_record = ceg_contract_v4.from_extended(event_record,exact_before,dead,restart)
        if event == 'interception':
            receiving_yl = final_x if direction == 1 else 100 - final_x
            spot = int(round(receiving_yl))
        elapsed = max(0.0, float(outcome['elapsed_seconds']))
        live_clock_seconds = max(1, math.ceil(elapsed))
        dead = 0
        yardage_for_slc = (0 if event == 'interception' and event_record.possession is not None
                           and event_record.possession.touchback else gain)
        row = {'game_id': self.snapshot['schedule']['game_id'], 'play_id': int(context['play_index']),
               'play_type': 'run' if event == 'run' else 'pass', 'yards_gained': yardage_for_slc,
               'live_elapsed_seconds': elapsed, 'dead_ball_seconds': dead,
               'clock_stopped': reason in ('out_of_bounds', 'incomplete', 'touchdown', 'safety', 'touchback'),
               'out_of_bounds': reason == 'out_of_bounds',
               'decision_note': decision_note or {'selection': family,
                   'team_playbook_prior': self._playbook_prior(call['offense']['team'])['use'],
                   'concept': call['offense']['call']['concept'],
                   'assignments': 'authored_executable_gridiron_diagram'},
               'participants': self._participants(call, result, event, state)}
        if fumble is not None:
            row['participants'].update({
                'fumbler_id': fumble['fumbler_id'],
                'recoverer_id': fumble['recoverer_id'],
                'returner_id': fumble.get('returner_id') or outcome.get('carrier_id'),
                'fumble_spot_yards_gained': gain,
                'fumble_recovery_team': state['defense'] if fumble['recovery_side'] == 'D' else state['offense'],
                'fumble_return_yards': fumble_geometry['return_yards'],
            })
            if event == 'run':
                row['participants']['rushing_yards'] = gain
            elif event == 'pass_complete':
                row['participants']['passing_yards'] = gain
                row['participants']['receiving_yards'] = gain
        if pass_interference is not None:
            defender_id = pass_interference.get('defender_id')
            defender_side = 'B' if state['offense'] == 'A' else 'A'
            defender = self._actor_row(defender_id, defender_side)
            row['participants'].update({
                'penalty_offender_id': defender_id,
                'penalty_offender_name': defender.get('player_name'),
                'penalty_offender_position': defender.get('pos_abb'),
                'penalty_offender_team': defender.get('team'),
                'penalty_offender_side': 'B' if state['offense'] == 'A' else 'A',
            })
            row['decision_note'] = {**(row.get('decision_note') or {}),
                                    'pass_interference_decision': penalty_decision}
        row['participants']['out_of_bounds'] = reason == 'out_of_bounds'
        if decision_note:
            row['decision_note'] = {**decision_note, 'play_family': family,
                                    'executable_concept': call['offense']['call']['concept']}
        runoff = elapsed + dead
        execution = {'schema_version': result['schema_version'], 'call': call,
                     'result': result, 'engine_result': engine_result,
                     'provenance': provenance, 'timing': timing,
                     'classification': classification,
                     'ceg_event': asdict(event_record),
                     'viewer': 'gridiron_result.trajectory.frames'}
        self.last_generated_play = {
            **self.last_generated_play,
            'call': call,
            'gridiron_result': {'result': engine_result['result'],
                                'participants': engine_result.get('participants'),
                                'events': engine_result.get('events')},
            'state': dict(state),
            'event_record': asdict(event_record),
        }
        return {'event': event, 'row': row, 'clock_runoff_seconds': runoff, 'spot': spot,
                'execution': execution, 'event_record': event_record}

    @staticmethod
    def _backward_pass_fumble_result(call, result, direction):
        """Project a loose backward pass into the existing live fumble facts."""
        backward = result['result']['backward_pass']
        recovery = backward['recovery']
        release = next((event for event in result.get('events', ())
                        if event.get('type') == 'pitch_release'), None)
        if release is None:
            raise ValueError('gridiron_backward_pass_fumble_release_missing')
        side = recovery['team']
        recovery_spot = recovery.get('spot')
        dead_ball_spot = result['result'].get('final_ball_spot')
        fumble_spot = release.get('release')
        if (not isinstance(fumble_spot, dict) or not isinstance(fumble_spot.get('x'), (int, float))
                or not isinstance(recovery_spot, dict) or not isinstance(recovery_spot.get('x'), (int, float))
                or not isinstance(dead_ball_spot, dict)
                or not isinstance(dead_ball_spot.get('x_yards'), (int, float))):
            raise ValueError('gridiron_backward_pass_fumble_geometry_missing')
        recovery_y = _physical_stat_spot(recovery_spot['x'], direction)
        dead_y = _physical_stat_spot(dead_ball_spot['x_yards'], direction)
        return_yards = (dead_y - recovery_y) * (-1 if side == 'O' else 1)
        if int(return_yards) != return_yards:
            raise ValueError('gridiron_backward_pass_fumble_return_not_whole_yard')
        displacement = ((dead_ball_spot['x_yards'] - recovery_spot['x'])
                        * (direction if side == 'O' else -direction))
        outcome = dict(result['result'])
        outcome['fumble'] = {
            'fumbler_id': backward['passer_id'],
            'recoverer_id': recovery['player_id'],
            'returner_id': recovery['player_id'],
            'recovery_side': side,
            'fumble_spot': {'x': fumble_spot['x'], 'y': fumble_spot.get('y')},
            'recovery_spot': dict(recovery_spot),
            'dead_ball_spot': {'x': dead_ball_spot['x_yards'], 'y': dead_ball_spot.get('y_yards')},
            'return_yards': int(return_yards),
            'return_displacement_yards': displacement,
        }
        outcome['turnover'] = side == 'D'
        return {**result, 'result': outcome}

    def _map_loose_fumble(self,call,result,timing,provenance,state,context,decision_note,family):
        from dataclasses import replace
        outcome=result['result']; fact=outcome['loose_ball_ruling']; events=result['events']
        if (not getattr(self,'exact_legal_placement',False) or outcome['event']!='fumble_out_of_bounds'
                or outcome.get('carrier_id') is not None or outcome.get('fumble') is not None
                or any(e['type'] in ('interception','pass_interference','fumble_recovery') for e in events)):
            raise ValueError('loose_fumble_context_unsupported')
        releases=[e for e in events if e['type']=='fumble']
        boundaries=[e for e in events if e['type']=='loose_ball_boundary_ruling']
        if (len(releases)!=1 or len(boundaries)!=1 or releases[0]['fumbler_id']!=fact['fumbler_id']
                or releases[0]['ball_spot']!=fact['release']
                or any(boundaries[0].get(k)!=v for k,v in fact.items())
                or abs(outcome['final_ball_spot']['x_yards']-fact['boundary']['x'])>1e-8):
            raise ValueError('loose_fumble_evidence_mismatch')
        before=reducer.PossessionState.from_mapping(state)
        direction=context['direction']; los=call['situation']['yardline_100']
        caught=next((e for e in events if e['type']=='catch'),None)
        thrown=next((e for e in events if e['type']=='throw'),None)
        fumbler=fact['fumbler_id']
        if fumbler not in call['offense']['lineup'].values():
            raise ValueError('loose_fumble_actor_not_on_offense')
        if family=='run' or _executed_rpo_branch(call, result) == 'run':
            event='run'
        elif caught and caught['player_id']==fumbler:
            event='pass_complete'
        elif not thrown and fumbler==call['offense']['lineup']['QB']:
            release= fact['release']['x']
            event='sack' if (release-los)*direction<0 else 'run'
        else:
            raise ValueError('loose_fumble_original_action_unresolved')
        end=fact['release']['x'] if fact['kind']=='touchback' else fact['legal_x_yards']
        gain=ceg_contract_v4.statistical_spot(before.yardline_100)-ceg_contract_v4.statistical_spot(
            ceg_contract_v4.exact_field_spot(end,direction))
        # The role adapter uses the last possessor only for snap-action attribution;
        # the recorded physical result still has no carrier and no recovery.
        roles_result={**result,'result':{**outcome,'carrier_id':fumbler},
                      'participants':{**result['participants']}}
        if event=='sack':
            roles_result['participants']['sackers']=[fact['forced_by_id']]
        base=self._ceg_play(call,roles_result,event,gain,state,direction,los,end,'out_of_bounds',
                            None,caught,thrown)
        base=replace(base,players=replace(base.players,fumbler=ceg_contract.PlayerRoleV2.named(fumbler)))
        record=ceg_contract_v4.from_loose_fumble(base,before,fact,direction)
        part=self._participants(call,roles_result,event,state)
        part.update(fumbler_id=fumbler,fumbler_side=state['offense'],out_of_bounds=True)
        actor=self._actor_row(fumbler,state['offense'])
        part.update(fumbler_name=actor.get('player_name'),fumbler_position=actor.get('pos_abb'),
                    fumbler_team=actor.get('team'))
        elapsed=float(outcome['elapsed_seconds'])
        row={'game_id':self.snapshot['schedule']['game_id'],'play_id':int(context['play_index']),
             'play_type':'run' if event=='run' else 'pass','yards_gained':gain,
             'live_elapsed_seconds':elapsed,'dead_ball_seconds':0,'clock_stopped':True,
             'out_of_bounds':True,'decision_note':decision_note,'participants':part}
        execution={'schema_version':result['schema_version'],'call':call,'result':result,
                   'provenance':provenance,'timing':timing,'ceg_event':asdict(record),
                   'viewer':'gridiron_result.trajectory.frames'}
        self.last_generated_play={**self.last_generated_play,'event_record':asdict(record)}
        return {'event':event,'row':row,'clock_runoff_seconds':elapsed,'spot':None,
                'execution':execution,'event_record':record}

    @staticmethod
    def _ceg_play_v3_turnover_chain(base, result, interception, direction):
        facts = result['result'].get('fumble') or {}
        if result['result'].get('event') == 'touchback':
            # The ordered turnover chain has no restart field. Stop, never guess.
            raise ValueError('gridiron_turnover_chain_touchback_unsupported')
        interceptor_id = (result.get('participants') or {}).get('interceptor') or result['result'].get('interception_id')
        fumbler_id, recoverer_id = facts.get('fumbler_id'), facts.get('recoverer_id')
        recovery_role = {'O': 'offense', 'D': 'defense'}.get(facts.get('recovery_side'))
        post_returner_id = result['result'].get('carrier_id') or recoverer_id
        if (not interceptor_id or not fumbler_id or not recoverer_id or not post_returner_id
                or recovery_role is None):
            raise ValueError('gridiron_interception_return_fumble_roles_incomplete')

        fumble_geometry = _validate_gridiron_fumble_return(facts, direction)

        def yardline(point):
            x = (point or {}).get('x')
            if (isinstance(x, bool) or not isinstance(x, (int, float))
                    or not math.isfinite(x) or not -10 <= x <= 110):
                raise ValueError('gridiron_interception_return_fumble_spot_missing')
            return _physical_stat_spot(x, direction)

        interception_y = yardline(interception.get('at'))
        fumble_y = yardline(facts.get('fumble_spot'))
        recovery_y = fumble_geometry['recovery_yardline_100']
        dead_y = fumble_geometry['dead_ball_yardline_100']
        initial_return_yards = fumble_y - interception_y
        post_return_yards = fumble_geometry['return_yards']
        scoring_kind = base.scoring.kind if base.scoring is not None else None
        scoring_team = base.scoring.team if base.scoring is not None else None
        chain = ceg_contract_v3.ScrimmageTurnoverChainV3(
            initial_turnover='interception', initial_possession_team='defense',
            turnover_spot=ceg_contract_v3.FieldSpotV3(interception_y, 'offense'),
            initial_returner=ceg_contract.PlayerRoleV2.named(interceptor_id),
            initial_return_yards=initial_return_yards,
            fumbler=ceg_contract.PlayerRoleV2.named(fumbler_id),
            fumble_spot=ceg_contract_v3.FieldSpotV3(fumble_y, 'offense'),
            recoverer=ceg_contract.PlayerRoleV2.named(recoverer_id),
            recovery_team=recovery_role,
            recovery_spot=ceg_contract_v3.FieldSpotV3(recovery_y, 'offense'),
            post_recovery_returner=ceg_contract.PlayerRoleV2.named(post_returner_id),
            post_recovery_return_yards=post_return_yards,
            dead_ball_spot=ceg_contract_v3.FieldSpotV3(dead_y, 'offense'),
            final_possession_team=recovery_role,
            interceptor=ceg_contract.PlayerRoleV2.named(interceptor_id),
            scoring_kind=scoring_kind, scoring_team=scoring_team)
        values = {name: getattr(base, name) for name in ceg_contract.GeneratedPlayV2.__dataclass_fields__}
        final_possession = ceg_contract.PossessionV2(
            team=recovery_role, how='fumble_recovery',
            turnover_spot_yardline_100=fumble_y,
            recovery_spot_yardline_100=recovery_y,
            dead_ball_yardline_100=dead_y,
            return_yards=post_return_yards,
            returner=ceg_contract.PlayerRoleV2.named(post_returner_id),
            recovered_by=ceg_contract.PlayerRoleV2.named(recoverer_id),
            fumble_spot_yardline_100=fumble_y)
        values.update(contract=ceg_contract_v3.CONTRACT_V3_VERSION,
                      possession=final_possession,
                      players=replace(
                          base.players, returner=ceg_contract.PlayerRoleV2.named(post_returner_id)),
                      turnover_chain=chain)
        return ceg_contract_v3.GeneratedPlayV3(**values)

    def _decide_pass_interference(self, call, result, state, direction, pass_interference, play_index):
        spot_x = pass_interference['spot']['x']
        foul_spot = (ceg_contract_v4.exact_field_spot(spot_x,direction) if getattr(self,'exact_legal_placement',False)
                     else _pass_interference_foul_spot_yardline100(spot_x,direction))
        accepted_y = (min(1,state['yl']/2) if getattr(self,'exact_legal_placement',False) else 1) if foul_spot == 0 else foul_spot
        def expected_points(yards_to_goal):
            return max(0.0, 5.5 - 0.072 * _clamp(yards_to_goal, 0, 100))

        accepted_ev = expected_points(accepted_y) + 0.35  # spot foul plus automatic first down
        outcome = result['result']
        if outcome.get('turnover'):
            dead_x = _clamp(outcome['final_ball_spot']['x_yards'], 0, 100)
            dead_spot = int(round(100 - dead_x if direction == 1 else dead_x))
            declined_ev = -6.5 if outcome.get('is_touchdown') else (
                -2.0 if outcome.get('event') == 'safety' else
                -expected_points(100 - dead_spot))
        elif outcome.get('is_touchdown'):
            declined_ev = 6.5
        elif outcome.get('event') == 'safety':
            declined_ev = -2.0
        elif outcome['event'] == 'incomplete':
            if state['down'] == 4:
                declined_ev = -expected_points(100 - state['yl'])
            else:
                declined_ev = expected_points(state['yl']) - 0.18 * state['down']
        else:
            gain = math.floor(outcome['yards_gained'])
            declined_y = max(1, state['yl'] - gain)
            first = gain >= state['togo']
            next_down = 1 if first else state['down'] + 1
            if next_down > 4:
                declined_ev = -expected_points(100 - declined_y)
            else:
                declined_ev = expected_points(declined_y) - 0.18 * next_down
        quality = self.coaching_quality(state['offense'], 'penalty')
        best = 'accepted' if accepted_ev >= declined_ev else 'declined'
        rng = random.Random(self._decision_seed(play_index, 'dpi_acceptance'))
        if self.staff or rng.random() < quality / 100:
            disposition = best
        else:
            disposition = 'declined' if best == 'accepted' else 'accepted'
        return {'disposition': disposition, 'foul_spot_yardline_100': foul_spot,
                'raw_foul_spot_x_yards': spot_x,
                'accepted_expected_value': round(accepted_ev, 3),
                'declined_expected_value': round(declined_ev, 3), 'quality_rating': quality,
                'optimal_disposition': best, 'probability_of_optimal_choice': quality / 100,
                'information_available': ['foul_spot', 'pass_terminal_state', 'resulting_possession',
                                          'return_endpoint', 'down', 'yards_to_go',
                                          'yardline_100', 'penalty_rule']}

    def _ceg_play(self, call, result, event, yards, state, direction, los_x, final_x, reason,
                  interception, caught, thrown, pass_interference=None, penalty_decision=None):
        outcome = result['result']
        live_clock_seconds = max(1, math.ceil(outcome['elapsed_seconds']))
        players = result.get('participants', {})
        offense_players = call['offense']['lineup']
        fumble_info = outcome.get('fumble')
        fumble_geometry = (_validate_gridiron_fumble_return(fumble_info, direction)
                           if fumble_info is not None else None)
        original_carrier = fumble_info.get('fumbler_id') if fumble_info else outcome.get('carrier_id')
        passer_id = None if event == 'run' and original_carrier != offense_players['QB'] else offense_players['QB']
        rusher_id = (fumble_info.get('fumbler_id') if fumble_info and event == 'run'
                     else outcome.get('carrier_id') if event == 'run' else None)
        receiver_id = (caught.get('player_id') if caught else
                       thrown.get('target_id') if thrown else None)
        interceptor_id = players.get('interceptor')
        sacker_ids = players.get('sackers') or []
        rpo_branch = _executed_rpo_branch(call, result)
        call_intent = ('designed_run' if call['offense']['call']['family'] == 'run'
                       or rpo_branch == 'run' else 'dropback')
        ceg_event = ('scramble' if event == 'run' and call_intent == 'dropback' else event)
        touchdown = bool(outcome.get('is_touchdown'))
        scoring = None
        possession = None
        fumbler_id = fumble_info.get('fumbler_id') if fumble_info else None
        recoverer_id = fumble_info.get('recoverer_id') if fumble_info else None
        returner_id = ((fumble_info.get('returner_id') or outcome.get('carrier_id'))
                       if fumble_info else None)
        if fumble_info is not None and (not returner_id or not recoverer_id):
            raise ValueError('gridiron_fumble_return_roles_incomplete')
        roles = ceg_contract.PlayerRolesV2(
            passer=(ceg_contract.PlayerRoleV2.named(passer_id) if passer_id else ceg_contract.PlayerRoleV2.none()),
            rusher=(ceg_contract.PlayerRoleV2.named(rusher_id) if rusher_id else ceg_contract.PlayerRoleV2.none()),
            receiver=(ceg_contract.PlayerRoleV2.named(receiver_id) if receiver_id else ceg_contract.PlayerRoleV2.none()),
            interceptor=(ceg_contract.PlayerRoleV2.named(interceptor_id) if interceptor_id else ceg_contract.PlayerRoleV2.none()),
            sacker=(ceg_contract.PlayerRoleV2.named(sacker_ids[0]) if sacker_ids else ceg_contract.PlayerRoleV2.none()),
            fumbler=(ceg_contract.PlayerRoleV2.named(fumbler_id) if fumbler_id else ceg_contract.PlayerRoleV2.none()),
            recoverer=(ceg_contract.PlayerRoleV2.named(recoverer_id) if recoverer_id else ceg_contract.PlayerRoleV2.none()),
            returner=(ceg_contract.PlayerRoleV2.named(returner_id) if returner_id else ceg_contract.PlayerRoleV2.none()))

        if fumble_info is not None:
            recovery_side = fumble_info.get('recovery_side')
            if recovery_side not in ('O', 'D'):
                raise ValueError('gridiron_fumble_recovery_team_invalid')
            fumble_x = fumble_info['fumble_spot']['x']
            recovery_x = fumble_info['recovery_spot']['x']
            dead_spot_x = fumble_info['dead_ball_spot']['x']
            fumble_y = _physical_stat_spot(fumble_x, direction)
            recovery_y = fumble_geometry['recovery_yardline_100']
            dead_y = fumble_geometry['dead_ball_yardline_100']
            fumble_role = 'offense' if recovery_side == 'O' else 'defense'
            # The live executor can report the carrier being tackled at the
            # goal line without setting is_touchdown. A defensive recovery
            # dead at the offense's own goal line is nevertheless a defensive
            # touchdown; carry that rules fact into the reducer explicitly.
            touchdown = touchdown or (recovery_side == 'D' and dead_y == 100)
            fumble_touchback = reason == 'touchback' and _fumble_recovery_touchback(result)
            if fumble_touchback and (dead_y != 0 or recovery_y != 0 or touchdown):
                raise ValueError('gridiron_fumble_touchback_spot_mismatch')
            if recovery_side == 'O':
                possession = ceg_contract.PossessionV2(
                    team='offense', how='kept', recovery_spot_yardline_100=recovery_y,
                    dead_ball_yardline_100=dead_y, recovered_by=ceg_contract.PlayerRoleV2.named(recoverer_id),
                    # Kept possession has no turnover-return fields in ceg-play-2.
                    # Raw recovery geometry is validated above; the actor and
                    # original facts remain in the execution record.
                    fumble_spot_yardline_100=fumble_y)
            else:
                possession = ceg_contract.PossessionV2(
                    team='defense', how='fumble_recovery', turnover_spot_yardline_100=fumble_y,
                    recovery_spot_yardline_100=recovery_y, dead_ball_yardline_100=dead_y,
                    return_yards=fumble_geometry['return_yards'],
                    recovered_by=ceg_contract.PlayerRoleV2.named(recoverer_id),
                    returner=ceg_contract.PlayerRoleV2.named(returner_id),
                    fumble_spot_yardline_100=fumble_y,
                    touchback=fumble_touchback,
                    next_yardline_100=80 if fumble_touchback else None)
            if touchdown:
                scoring = ceg_contract.ScoringV2('touchdown', fumble_role)
            elif reason == 'safety':
                scoring = ceg_contract.ScoringV2('safety', 'defense' if recovery_side == 'O' else 'offense')
        elif ceg_event == 'interception':
            catch_x = interception['at']['x']
            turnover_spot = _physical_stat_spot(catch_x, direction)
            dead_spot = _physical_stat_spot(final_x, direction)
            return_yards = dead_spot - turnover_spot
            events = result.get('events', [])
            touchback_events = [e for e in events if e.get('type') == 'touchback']
            field_exit = any(e.get('type') == 'interception_possession_established_in_field'
                             for e in events)
            if touchdown and dead_spot != 100:
                raise ValueError('gridiron_defensive_touchdown_spot_mismatch')
            if dead_spot == 100 and not touchdown:
                raise ValueError('gridiron_interception_goal_line_needs_touchdown')
            # The old adapter inferred a touchback from rounded spots, then
            # independently assigned a safety when reason == 'safety'. That
            # produced contradictory typed facts. Use explicit live evidence.
            touchback = reason == 'touchback'
            if touchback and (len(touchback_events) != 1 or turnover_spot != 0
                              or dead_spot != 0 or field_exit or touchdown):
                raise ValueError('gridiron_interception_touchback_evidence_invalid')
            # Historical boundary fixture: genuinely dead at the acquiring
            # goal line, no safety event or intervening field exit. Never
            # convert a near-goal interior point to a touchback.
            if not touchback and reason in ('tackle', 'out_of_bounds') and not touchdown \
                    and turnover_spot == 0 and dead_spot == 0 and not field_exit:
                touchback = True
            return_safety = reason == 'safety'
            if return_safety and (touchback or dead_spot != 0 or touchdown):
                raise ValueError('gridiron_interception_safety_spot_mismatch')
            if dead_spot == 0 and not touchback and not return_safety:
                raise ValueError('gridiron_defensive_end_zone_impetus_or_momentum_unresolved')
            possession = ceg_contract.PossessionV2(
                team='defense', how='interception',
                turnover_spot_yardline_100=turnover_spot,
                dead_ball_yardline_100=dead_spot, return_yards=return_yards,
                returner=ceg_contract.PlayerRoleV2.named(interceptor_id),
                touchback=touchback,
                next_yardline_100=80 if touchback else None)
            if touchdown:
                scoring = ceg_contract.ScoringV2('touchdown', 'defense')
            elif return_safety:
                scoring = ceg_contract.ScoringV2('safety', 'offense')
        elif touchdown:
            scoring = ceg_contract.ScoringV2('touchdown', 'offense')
        elif reason == 'safety':
            scoring = ceg_contract.ScoringV2('safety', 'defense')
            possession = ceg_contract.PossessionV2(
                team='offense', how='kept', dead_ball_yardline_100=100)

        air_yards = yac = None
        if event == 'pass_complete':
            catch = caught.get('at') if caught else None
            if not isinstance(catch, dict) or not isinstance(catch.get('x'), (int, float)):
                raise ValueError('gridiron_completion_location_missing')
            air_yards = math.floor((catch['x'] - los_x) * direction + 0.5)
            yac = yards - air_yards
        contract_yards = (0 if event == 'interception' and possession is not None
                          and possession.touchback else yards)

        provenance = ceg_contract.ProvenanceV2(
            generator='gridiron.autonomous_from_snap', version=result['schema_version'],
            manifest_sha256=self.event_manifest_sha256,
            components=('authored_assignments', 'bounded_player_movement', 'live_ball_interaction'),
            draw_ids=(str(call['play_id']),))
        call_provenance = ceg_contract.ProvenanceV2(
            generator='slc.autonomous_playcall', version='v1',
            manifest_sha256=self.event_manifest_sha256,
            components=('team_season_playbook_prior', 'situation_policy'),
            draw_ids=(str(call['seed']),))
        penalty = None
        if pass_interference is not None:
            foul_spot = (ceg_contract_v4.exact_field_spot(pass_interference['spot']['x'],direction)
                         if getattr(self,'exact_legal_placement',False) else
                         _pass_interference_foul_spot_yardline100(pass_interference['spot']['x'],direction))
            penalty = ceg_contract.PenaltyV2(
                phase='live_ball',
                fouls=(ceg_contract.PenaltyFoulV2(
                    'defensive_pass_interference', 'defense', 0, foul_spot=foul_spot,
                    player=ceg_contract.PlayerRoleV2.named(pass_interference['defender_id'])),),
                disposition=penalty_decision['disposition'],
                automatic_first_down=(True if penalty_decision['disposition'] == 'accepted' else None),
                provenance=provenance)
        return ceg_contract.GeneratedPlayV2(
            contract=ceg_contract.CONTRACT_V2_VERSION,
            call=ceg_contract.PlayCallV2(call_intent, provenance=call_provenance),
            event=ceg_event, yards_gained=contract_yards, air_yards=air_yards,
            yards_after_catch=yac, possession=possession, scoring=scoring,
            fumble=fumble_info is not None, penalty=penalty, provenance=provenance,
            clock=ceg_contract.ClockV2(
                runoff_seconds=live_clock_seconds,
                live_seconds=live_clock_seconds,
                dead_ball_seconds=0,
                stop_class=('stopped' if reason in ('out_of_bounds', 'incomplete', 'touchdown', 'safety')
                            else 'running')),
            out_of_bounds=reason == 'out_of_bounds', players=roles,
            probabilities=({'dpi_decision': penalty_decision} if penalty_decision else {}))

    def _actor_row(self, pid, side):
        """Resolve a live actor against its expected game-side roster."""
        roster_side = {'A': 'home', 'B': 'away'}[side]
        club = self.team_by_side[side]
        if hasattr(self, '_eligible_rosters'):
            row = next((row for row in self._eligible_rosters[roster_side] if row['gsis_id'] == pid), None)
            if row is None:
                raise ValueError(f'gridiron_actor_not_on_expected_roster:{pid}:{side}')
            return row
        rows = [row for row in self.snapshot['rosters'][roster_side]['players']
                if row['gsis_id'] == pid and row.get('team') == club]
        if not rows and any(row.get('gsis_id') == pid for row in
                            (self.snapshot['rosters'][roster_side].get('membership') or {}).get('players', [])):
            # Participation includes eligible weekly-roster players who do not
            # appear on the published depth chart. Resolve those actors using
            # the same eligibility policy that selected them.
            resolved = getattr(self, '_actor_resolved_rosters', None)
            if resolved is None:
                resolved = self.snapshot['roster_resolution']
                self._actor_resolved_rosters = resolved
            team_roster = resolved[roster_side]
            if pid in v1_complete_roster.eligible_ids(team_roster):
                player = next(row for row in team_roster['players'] if row['gsis_id'] == pid)
                return {'gsis_id': pid, 'player_name': player['name'],
                        'pos_abb': player['pos'], 'team': club}
        if not rows:
            raise ValueError(f'gridiron_actor_not_on_expected_roster:{pid}:{side}')
        return rows[0]

    def _participants(self, call, result, event, state):
        side = state['offense']
        defense = 'B' if side == 'A' else 'A'
        qb = call['offense']['lineup']['QB']
        outcome = result['result']
        receiver_event = next((e for e in result['events'] if e['type'] == 'catch'), None)
        throw_event = next((e for e in result['events'] if e['type'] == 'throw'), None)
        receiver = receiver_event['player_id'] if receiver_event else throw_event.get('target_id') if throw_event else None
        fumble = outcome.get('fumble')
        carrier = (fumble.get('fumbler_id') if fumble else None) or outcome.get('carrier_id')
        passer = None if event == 'run' else qb
        rusher = carrier if event == 'run' else None
        participants = {'passer_id': passer, 'rusher_id': rusher, 'receiver_id': receiver,
                        'interceptor_id': result['participants'].get('interceptor'),
                        'attribution': 'autonomous_execution', 'timeout': False}

        def actor(role, pid, actor_side):
            if pid is None:
                return
            data = self._actor_row(pid, actor_side)
            participants.update({f'{role}_name': data.get('player_name'),
                                 f'{role}_position': data.get('pos_abb'),
                                 f'{role}_team': data['team'],
                                 f'{role}_side': actor_side})

        for role, pid in (('passer', passer), ('rusher', rusher), ('receiver', receiver)):
            actor(role, pid, side)
        actor('interceptor', participants['interceptor_id'], defense)
        participants['sacker_ids'] = list(dict.fromkeys(result['participants'].get('sackers') or []))
        for index, pid in enumerate(participants['sacker_ids']):
            actor(f'sacker_{index}', pid, defense)
        # Preserve observed snap participants and interaction facts, not inferred outcomes.
        offense_lineup = (call.get('offense') or {}).get('lineup') or {}
        defense_lineup = (call.get('defense') or {}).get('lineup') or {}
        roles = {pid: side for pid in offense_lineup.values()}
        roles.update({pid: defense for pid in defense_lineup.values()})
        facts = []
        def stat(pid, category, key, value=1):
            if pid not in roles:
                return
            role = f'stat_actor_{len(facts)}'
            actor(role, pid, roles[pid])
            facts.append({'player_id': pid, 'role': role, 'category': category,
                          'key': key, 'value': value})
        events = result['events']
        if any(e['type'] == 'snap' for e in events):
            for pid, player_side in roles.items():
                stat(pid, 'participation', 'offensive_snaps' if player_side == side else 'defensive_snaps')
        tacklers = list(dict.fromkeys(result['participants'].get('tacklers') or []))
        if outcome.get('event') in ('tackle', 'sack') and tacklers:
            for pid in tacklers:
                stat(pid, 'defense', 'tackles')
                stat(pid, 'defense', 'solo_tackles' if len(tacklers) == 1 else 'assisted_tackles')
        for e in events:
            if e['type'] == 'fumble':
                stat(e.get('forced_by_id'), 'defense', 'forced_fumbles')
            elif e['type'] == 'pass_deflected':
                stat(e.get('by'), 'defense', 'pass_deflections')
            elif e['type'] == 'broken_tackle':
                stat(e.get('carrier_id'), 'diagnostics', 'broken_tackles')
            elif e['type'] == 'block_engage':
                stat(e.get('blocker_id'), 'diagnostics', 'block_engagements')
            elif e['type'] == 'block_release' and e.get('by') == e.get('defender_id'):
                stat(e.get('defender_id'), 'diagnostics', 'block_sheds')
        # Catch depth and post-catch gain use the same credited endpoint.
        if event == 'pass_complete' and receiver_event and not fumble:
            catch_spot = receiver_event.get('at') or {}
            direction = (call.get('situation') or {}).get('offense_direction')
            los = (call.get('situation') or {}).get('yardline_100')
            if direction in (-1, 1) and isinstance(los, (int, float)) and isinstance(catch_spot.get('x'), (int, float)):
                participants['catch_depth_yards'] = field_coordinates.offense_relative_depth_from_x(
                    catch_spot['x'], los, direction)
        if event in ('run', 'fumble_lost') and rusher:
            contacts = [e for e in events if e['type'] in ('tackle_contact', 'tackle_attempt', 'broken_tackle')
                        and e.get('carrier_id') == rusher]
            direction = (call.get('situation') or {}).get('offense_direction')
            los = (call.get('situation') or {}).get('yardline_100')
            if contacts and direction in (-1, 1) and isinstance(los, (int, float)):
                spot = contacts[0].get('carrier_spot') or {}
                if isinstance(spot.get('x'), (int, float)):
                    participants['first_contact_depth_yards'] = field_coordinates.offense_relative_depth_from_x(
                        spot['x'], los, direction)
            # A pinned contact-coordinate engine reports every physical contact
            # candidate, including an empty set. Keep absence of contact distinct
            # from an engine that did not record contact geometry.
            contact_pins = {
                gridiron_bridge.ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT,
                gridiron_bridge.ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT,
            }
            contact_events = ([e for e in events if e.get('type') in
                               ('tackle_contact', 'tackle_attempt', 'broken_tackle')]
                              if isinstance(events, list) else [])
            participants['contact_evidence_complete'] = (
                getattr(getattr(self, 'session', None), 'commit', None) in contact_pins
                and isinstance(events, list)
                and all(isinstance(e.get('carrier_spot'), dict)
                        and isinstance(e['carrier_spot'].get('x'), (int, float))
                        and isinstance(e['carrier_spot'].get('y'), (int, float))
                        for e in contact_events))
        participants['stat_facts'] = facts
        participants['stat_facts_complete'] = (
            getattr(getattr(self, 'session', None), 'commit', None) in {
                gridiron_bridge.ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT,
                gridiron_bridge.ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT,
            } and isinstance(events, list) and len(roles) == 22)
        if fumble:
            fumbler_side = defense if event == 'interception' else side
            recovery_side = {'O': side, 'D': defense}.get(fumble.get('recovery_side'))
            if recovery_side is None:
                raise ValueError('gridiron_fumble_recovery_team_invalid')
            post_returner_id = (fumble.get('returner_id') or outcome.get('carrier_id')
                                or fumble.get('recoverer_id'))
            participants.update({
                'fumbler_id': fumble.get('fumbler_id'),
                'recoverer_id': fumble.get('recoverer_id'),
                'post_recovery_returner_id': post_returner_id,
                'returner_id': post_returner_id,
            })
            actor('fumbler', fumble.get('fumbler_id'), fumbler_side)
            actor('recoverer', fumble.get('recoverer_id'), recovery_side)
            actor('returner', post_returner_id, recovery_side)
        return participants

    def _special_teams_call(self, kind, kicking_team, receiving_team, yardline_100, play_index):
        roster_side = 'home' if kicking_team == self.snapshot['schedule']['home_team'] else 'away'
        receiving_roster_side = 'home' if receiving_team == self.snapshot['schedule']['home_team'] else 'away'
        resolved = getattr(self, '_actor_resolved_rosters', None)
        if resolved is None:
            checks, resolved = roster_preflight.check(self.snapshot)
            if (roster_preflight.failed(checks)
                    or roster_preflight.exclusions_applied(self.snapshot, resolved)[1] != 'PASS'):
                raise ValueError('gridiron_roster_preflight_failed')
        kicking_roster = (self._eligible_rosters[roster_side] if hasattr(self, '_eligible_rosters')
                          else self.snapshot['rosters'][roster_side]['players'])
        receiving_roster = (self._eligible_rosters[receiving_roster_side] if hasattr(self, '_eligible_rosters')
                            else self.snapshot['rosters'][receiving_roster_side]['players'])
        allowed_kicking = v1_complete_roster.eligible_ids(resolved[roster_side])
        allowed_receiving = v1_complete_roster.eligible_ids(resolved[receiving_roster_side])

        def ordered(rows, allowed):
            ranked = sorted((p for p in rows if p.get('gsis_id') in allowed),
                            key=lambda p: (p.get('pos_rank') if type(p.get('pos_rank')) is int
                                           and p['pos_rank'] > 0 else 999, p['gsis_id']))
            unique, seen = [], set()
            for player in ranked:
                if player['gsis_id'] not in seen:
                    unique.append(player)
                    seen.add(player['gsis_id'])
            return unique

        kick_order = ordered(kicking_roster, allowed_kicking)
        receive_order = ordered(receiving_roster, allowed_receiving)
        spec_positions = ('P',) if kind == 'punt' else ('PK', 'K')
        specialists = [p for p in kick_order if p.get('pos_abb') in spec_positions]
        if not specialists:
            raise ValueError(f'autonomous_eligible_{"punter" if kind == "punt" else "kicker"}_missing:{kicking_team}')
        specialist = specialists[0]
        return_positions = ('PR', 'RB', 'WR', 'CB', 'DB', 'FS', 'SS', 'S')
        returners = [p for p in receive_order if p.get('pos_abb') in return_positions]
        if not returners:
            raise ValueError(f'autonomous_eligible_returner_missing:{receiving_team}')
        selected_returner = returners[0]
        coverage = [p for p in kick_order if p['gsis_id'] != specialist['gsis_id']][:10]
        blockers = [p for p in receive_order if p['gsis_id'] != selected_returner['gsis_id']][:10]
        if len(coverage) != 10:
            raise ValueError(f'autonomous_special_teams_coverage_unit_short:{kicking_team}:{len(coverage)}')
        if len(blockers) != 10:
            raise ValueError(f'autonomous_special_teams_return_unit_short:{receiving_team}:{len(blockers)}')

        ratings_path = self._rating_profile_path()
        if not Path(ratings_path).is_file():
            raise ValueError('autonomous_special_teams_ratings_dataset_missing')
        ratings, rating_source = gridiron_bridge._ratings(ratings_path)
        rating_sha256 = gridiron_bridge._sha(ratings_path)
        ids = [specialist['gsis_id'], *(p['gsis_id'] for p in coverage),
               selected_returner['gsis_id'], *(p['gsis_id'] for p in blockers)]
        if len(ids) != 22 or len(set(ids)) != 22:
            raise ValueError('autonomous_special_teams_lineup_not_22_unique_players')
        profiles = {}
        for pid in ids:
            profile = ratings.get(pid)
            if not profile or not isinstance(profile.get('ratings'), dict):
                raise ValueError('autonomous_special_teams_rating_profile_missing:' + pid)
            profiles[pid] = {'ratings': {key: value for key, value in profile['ratings'].items()
                                         if key in SPECIAL_TEAMS_RATING_KEYS},
                              'physics': profile.get('physics') or {}}
        call = {
            'schema_version': 'gridiron.autonomous-special-teams.v1',
            'kind': kind, 'seed': str(self._decision_seed(play_index, 'gridiron_' + kind)),
            'kicking_team': kicking_team, 'receiving_team': receiving_team,
            'yardline_100': yardline_100, 'ball_lateral_yards': 26.67,
            'lineups': {
                'kicking': {('punter' if kind == 'punt' else 'kicker'): specialist['gsis_id'],
                            'coverage': [p['gsis_id'] for p in coverage]},
                'receiving': {'returner': selected_returner['gsis_id'],
                              'blockers': [p['gsis_id'] for p in blockers]},
            },
            'player_profiles': profiles,
        }
        # Resolve actors from the selected live units, not a merged roster.
        player_rows = {p['gsis_id']: p for p in (specialist, *coverage, selected_returner, *blockers)}
        provenance = {'dataset': Path(ratings_path).name, 'sha256': rating_sha256,
                      **rating_source, 'player_ids': ids}
        return call, player_rows, provenance

    def _execute_live_special_teams(self, kind, kicking_team, receiving_team, yardline_100,
                                    play_index, row=None, free_kick_kind=None, state=None):
        kicking_side = (kicking_team if kicking_team in self.team_by_side else
                        next((side for side, team in self.team_by_side.items() if team == kicking_team), None))
        receiving_side = (receiving_team if receiving_team in self.team_by_side else
                          next((side for side, team in self.team_by_side.items() if team == receiving_team), None))
        if kicking_side is None or receiving_side is None or kicking_side == receiving_side:
            return {'blocker': 'autonomous_special_teams_team_identity_invalid'}
        kicking_club = self.team_by_side[kicking_side]
        receiving_club = self.team_by_side[receiving_side]
        # GridIron's field-goal input yardline is the line of scrimmage. The
        # rules restart is measured from the holder's spot, seven yards behind
        # the line, where the live executor places the ball for the kick.
        exact = getattr(self,'exact_legal_placement',False)
        projected_y = ceg_contract_v4.statistical_spot(yardline_100) if exact else int(yardline_100)
        kick_spot_yardline = (game_state.kick_spot_yardline_100(projected_y)
                              if kind == 'field_goal' else projected_y)
        try:
            call, player_rows, rating_provenance = self._special_teams_call(
                kind, kicking_club, receiving_club, yardline_100, play_index)
            if exact:
                call['legal_placement_version']='exact-legal-placement-v1'
            if self.staff:
                self.staff.special_decision(kicking_club, receiving_club, kind, yardline_100, play_index)
            result, timing = self.session.special_teams(call)
        except (OSError, TypeError, ValueError) as exc:
            return {'blocker': str(exc)}
        if result.get('status') != 'complete' or not isinstance(result.get('result'), dict):
            reason = (result.get('failure') or {}).get('reason', 'result_record_missing')
            return {'blocker': f'gridiron_special_teams_execution_failed:{kind}:{reason}',
                    'execution': {'call': call, 'result': result, 'timing': timing,
                                  'rating_provenance': rating_provenance,
                                  'viewer': 'gridiron_result.trajectory.frames'}}
        facts = result['result']
        result_name = facts.get('result')
        if result_name not in GRIDIRON_SPECIAL_TEAMS_RESULT_HANDLERS.get(kind, {}):
            return {'blocker': f'gridiron_special_teams_outcome_unmapped:{kind}:{result_name}',
                    'execution': {'call': call, 'result': result, 'timing': timing,
                                  'rating_provenance': rating_provenance,
                                  'viewer': 'gridiron_result.trajectory.frames'}}

        # The rule choice is made after the live kick has gone out, from the
        # receiving coach's available options and pre-whistle field position.
        if kind == 'kickoff' and result_name in ('out_of_bounds', 'short_of_landing_zone'):
            short = result_name == 'short_of_landing_zone'
            cause = ('short_of_landing_zone' if short else
                     facts.get('kickoff_oob_cause', 'kicking_team_out_of_bounds'))
            spot_key = 'landing_spot_yardline_100' if short else 'out_of_bounds_spot_yardline_100'
            out_spot = facts.get(spot_key, facts.get('dead_ball_yardline_100'))
            if type(out_spot) is not int:
                return {'blocker': 'kickoff_out_of_bounds_spot_missing',
                        'execution': {'call': call, 'result': result, 'timing': timing}}
            distance = 30 if free_kick_kind == 'safety_free_kick' else 25
            distance_spot = int(yardline_100) - distance
            if cause == 'receiving_team_last_touched':
                legal_options = [('inbounds_spot', out_spot)]
            elif short:
                legal_options = [('distance_from_kick', distance_spot)]
                if out_spot > distance_spot:
                    legal_options.append(('short_landing_spot', out_spot))
            else:
                legal_options = [('inbounds_spot', out_spot), ('distance_from_kick', distance_spot)]
            legal_options = [(name, spot) for name, spot in legal_options if 0 < spot < 100]
            if not legal_options:
                return {'blocker': 'autonomous_kickoff_out_of_bounds_has_no_legal_restart_spot'}

            def expected_points(kicking_frame_spot):
                receiver_yardline = 100 - kicking_frame_spot
                return max(0.0, 5.5 - 0.072 * receiver_yardline)

            quality = self.coaching_quality(receiving_side, 'kickoff')
            best = max(legal_options, key=lambda item: (expected_points(item[1]), item[0]))
            worst = min(legal_options, key=lambda item: (expected_points(item[1]), item[0]))
            choose_best = bool(self.staff) or random.Random(self._decision_seed(
                play_index, 'kickoff_out_of_bounds_option')).random() < quality / 100
            restart_option, enforced_spot = best if choose_best else worst
            facts = {**facts, 'kickoff_oob_cause': cause, spot_key: out_spot,
                     'dead_ball_yardline_100': out_spot,
                     'restart_yardline_100': enforced_spot,
                     'restart_option': restart_option,
                     'restart_options': [{'option': name, 'dead_ball_yardline_100': spot,
                                          'expected_points': round(expected_points(spot), 3)}
                                         for name, spot in legal_options],
                     'decision': {'coaching_quality': quality,
                                  'selected_best_option': choose_best,
                                  'information_available': ['kick_spot', 'out_of_bounds_spot',
                                                            'safety_kick_status', 'rule_options']}}
            result = {**result, 'result': facts}

        named = lambda pid: (ceg_contract.PlayerRoleV2.named(pid) if pid
                             else ceg_contract.PlayerRoleV2.none())
        spot = lambda value, frame='kicking_team': (
            ceg_contract_v3.FieldSpotV3(int(value), frame) if type(value) in (int, float)
            and math.isfinite(value) and int(value) == value else None)
        none_role = ceg_contract.PlayerRoleV2.none()
        returner = named(facts.get('returner_id'))
        recovery_team = facts.get('recovery_team')
        possession_after = facts.get('possession_after')
        if possession_after not in ('kicking_team', 'receiving_team') and result_name not in ('made', 'missed', 'period_expired'):
            return {'blocker': f'gridiron_special_teams_possession_missing:{kind}:{result_name}',
                    'execution': {'call': call, 'result': result, 'timing': timing}}

        dead_spot = spot(facts.get('dead_ball_yardline_100'))
        restart_spot = None
        recovery_spot = spot(facts.get('recovery_yardline_100'))
        recoverer = named(facts.get('recoverer_id'))
        return_facts = None
        fair_catcher = None
        kickoff_oob = None
        safety = None
        blocked_fg = None
        scoring = None

        if result_name == 'return':
            start = spot(facts.get('return_start_yardline_100'))
            returner = named(facts.get('returner_id'))
            if returner.status == 'none' or start is None or dead_spot is None:
                return {'blocker': 'kick_return_execution_roles_or_spots_missing',
                        'execution': {'call': call, 'result': result, 'timing': timing}}
            return_facts = ceg_contract_v3.KickReturnV3(
                returning_team=possession_after, returner=returner,
                return_start_spot=start, dead_ball_spot=dead_spot,
                return_yards=int(facts['return_yards']), muffing_returner=none_role,
                recoverer=none_role, post_recovery_returner=none_role,
                scoring_kind=facts.get('scoring'), scoring_team=facts.get('scoring_team'))
        elif result_name == 'muff':
            muffing = named(facts.get('muffing_returner_id') or facts.get('fumbler_id'))
            recoverer = named(facts.get('recoverer_id'))
            post_returner = named(facts.get('post_recovery_returner_id'))
            recovery_spot = spot(facts.get('recovery_yardline_100'))
            fumble_spot = spot(facts.get('fumble_spot_yardline_100'))
            if any(role.status == 'none' for role in (muffing, recoverer, post_returner)):
                return {'blocker': 'kick_muff_player_roles_missing',
                        'execution': {'call': call, 'result': result, 'timing': timing}}
            if any(location is None for location in (dead_spot, recovery_spot, fumble_spot)):
                return {'blocker': 'kick_muff_spot_or_frame_missing',
                        'execution': {'call': call, 'result': result, 'timing': timing}}
            return_facts = ceg_contract_v3.KickReturnV3(
                returning_team=possession_after, returner=none_role,
                return_start_spot=None, dead_ball_spot=dead_spot,
                return_yards=int(facts['return_yards']), muffing_returner=muffing,
                recoverer=recoverer, post_recovery_returner=post_returner,
                recovery_spot=recovery_spot, fumble_spot=fumble_spot,
                scoring_kind=facts.get('scoring'), scoring_team=facts.get('scoring_team'))
            if facts.get('touchback'):
                restart_yardline = facts.get('receiving_restart_yardline_100')
                restart_spot = (spot(100 - restart_yardline, 'receiving_team')
                                if type(restart_yardline) is int else None)
                if restart_spot is None:
                    return {'blocker': 'kick_muff_touchback_restart_spot_missing',
                            'execution': {'call': call, 'result': result, 'timing': timing}}
        elif result_name == 'touchback':
            if type(facts.get('dead_ball_yardline_100')) is not int:
                return {'blocker': 'kick_touchback_restart_spot_missing'}
            # GridIron publishes the receiving restart in the kicking-team frame;
            # ceg-play-3 also records the physical ball dead at the goal line.
            restart_spot = ceg_contract_v3.FieldSpotV3(
                100 - int(facts['dead_ball_yardline_100']), 'receiving_team')
            dead_spot = ceg_contract_v3.FieldSpotV3(0, 'kicking_team')
        elif result_name == 'fair_catch':
            dead_spot = spot(facts.get('dead_ball_yardline_100'))
            fair_catcher = named(facts.get('returner_id'))
            if dead_spot is None or fair_catcher.status == 'none':
                return {'blocker': 'fair_catch_player_or_spot_missing'}
        elif result_name == 'downed':
            if dead_spot is None:
                return {'blocker': 'downed_kick_spot_missing'}
        elif result_name == 'kicking_team_recovery':
            if (kind != 'kickoff' or recovery_team != 'kicking_team' or
                    possession_after != 'kicking_team' or recovery_spot != dead_spot or
                    recoverer.status == 'none'):
                return {'blocker': 'kickoff_recovery_facts_invalid'}
        elif result_name in ('out_of_bounds', 'short_of_landing_zone'):
            short = result_name == 'short_of_landing_zone'
            dead_spot = spot(facts.get('landing_spot_yardline_100' if short else
                                       'out_of_bounds_spot_yardline_100'))
            if dead_spot is None:
                return {'blocker': 'kick_out_of_bounds_spot_missing'}
            if kind == 'kickoff':
                cause = facts.get('kickoff_oob_cause', 'kicking_team_out_of_bounds')
                choice = {'inbounds_spot': ('at_inbounds_spot' if cause == 'receiving_team_last_touched'
                                           else 'at_out_of_bounds_spot'),
                          'short_landing_spot': 'at_short_landing_spot',
                          'distance_from_kick': 'at_distance_from_kick'}.get(facts.get('restart_option'))
                raw_restart = facts.get('restart_yardline_100')
                if choice is None or type(raw_restart) is not int:
                    return {'blocker': 'kickoff_out_of_bounds_choice_unresolved'}
                restart_spot = ceg_contract_v3.FieldSpotV3(100 - raw_restart, 'receiving_team')
                kickoff_oob = ceg_contract_v3.KickoffOutOfBoundsV3(
                    cause=cause, choice=choice,
                    out_of_bounds_spot=None if short else dead_spot, restart_spot=restart_spot,
                    landing_spot=dead_spot if short else None,
                    distance_yards=(30 if free_kick_kind == 'safety_free_kick' else 25)
                    if choice == 'at_distance_from_kick' else None)
        elif result_name == 'missed':
            restart_yardline = game_state.missed_field_goal_spot(kick_spot_yardline)
            restart_spot = ceg_contract_v3.FieldSpotV3(restart_yardline, 'receiving_team')
            dead_spot = ceg_contract_v3.FieldSpotV3(0, 'kicking_team')
            possession_after = 'receiving_team'
        elif result_name == 'blocked':
            if kind != 'field_goal':
                return {'blocker': 'blocked_punt_live_recovery_not_supported_by_ceg_play_3'}
            recovery_team = facts.get('recovery_team')
            post_returner = named(facts.get('post_block_returner_id') or facts.get('returner_id'))
            recoverer = named(facts.get('recoverer_id'))
            if recovery_team not in ('kicking_team', 'receiving_team'):
                return {'blocker': 'blocked_field_goal_recovery_team_missing'}
            if post_returner.status == 'none' or recoverer.status == 'none':
                return {'blocker': 'blocked_field_goal_recovery_player_missing'}
            if recovery_spot is None or dead_spot is None or type(facts.get('return_yards')) is not int:
                return {'blocker': 'blocked_field_goal_recovery_or_return_spot_missing'}
            blocked_fg = ceg_contract_v3.BlockedFieldGoalReturnV3(
                recovery_team=recovery_team, recovery_spot=recovery_spot,
                recoverer=recoverer, post_block_returner=post_returner,
                return_yards=int(facts['return_yards']), dead_ball_spot=dead_spot,
                possession_after=possession_after,
                scoring_kind=facts.get('scoring'), scoring_team=facts.get('scoring_team'))

        if facts.get('scoring') in ('touchdown', 'safety'):
            score_team = facts.get('scoring_team')
            if score_team not in ('kicking_team', 'receiving_team'):
                return {'blocker': 'kick_scoring_team_missing'}
            scoring = ceg_contract.ScoringV2(facts['scoring'], score_team)
            if facts['scoring'] == 'safety':
                possessing_team = possession_after
                if possessing_team not in ('kicking_team', 'receiving_team'):
                    return {'blocker': 'kick_safety_possessing_team_missing'}
                free_kick_team = 'receiving_team' if score_team == 'kicking_team' else 'kicking_team'
                safety = ceg_contract_v3.KickSafetyV3(
                    scoring_team=score_team, possessing_team=possessing_team,
                    safety_dead_ball_spot=ceg_contract_v3.FieldSpotV3(100, possessing_team),
                    free_kick_team=free_kick_team,
                    free_kick_spot=ceg_contract_v3.FieldSpotV3(80, free_kick_team),
                    free_kick_spot_basis='own_20', receiving_team=score_team,
                    restart_status='pending')
        elif kind == 'field_goal' and result_name == 'made':
            scoring = ceg_contract.ScoringV2('field_goal', 'kicking_team')

        kick_kind = ('safety_kick' if kind == 'kickoff' and free_kick_kind == 'safety_free_kick'
                     else 'field_goal' if kind == 'field_goal' else kind)
        event_name = 'field_goal_attempt' if kind == 'field_goal' else ('kickoff' if kind == 'kickoff' else kind)
        if result_name == 'blocked':
            result_name = 'blocked'
        kick = ceg_contract_v3.KickV3(
            kind=kick_kind, kicking_team=kicking_side, receiving_team=receiving_side,
            # The contract's pre-kick state spot is the LOS. Miss enforcement
            # separately derives the actual holder spot from that LOS.
            kick_spot=ceg_contract_v3.FieldSpotV3(projected_y, 'kicking_team'),
            distance_yards=(int(facts['distance_yards']) if type(facts.get('distance_yards')) in (int, float)
                            and math.isfinite(facts['distance_yards']) else None),
            result=result_name, possession_after=possession_after,
            dead_ball_spot=dead_spot,
            receiving_restart_spot=(None if kind == 'kickoff' and result_name in ('out_of_bounds', 'short_of_landing_zone')
                                    else restart_spot),
            recovery_team=recovery_team, recovery_spot=recovery_spot, recoverer=recoverer,
            return_facts=return_facts, fair_catcher=fair_catcher,
            out_of_bounds_spot=(dead_spot if result_name == 'out_of_bounds' else None),
            kickoff_oob=kickoff_oob, safety=safety, blocked_field_goal_return=blocked_fg,
            landing_zone_touched=(facts.get('kick_contact', {}).get('landing_zone_touched')
                                  if kind == 'kickoff' else None))
        elapsed = max(0, int(math.ceil(facts.get('live_elapsed_seconds', facts.get('elapsed_seconds')) or 0)))
        runoff = max(0, int(facts.get('clock_runoff_seconds') or 0))
        dead_seconds = 0
        clock = ceg_contract.ClockV2(runoff, runoff, 0, 'stopped')
        roles = (ceg_contract.PlayerRolesV2(punter=named(call['lineups']['kicking'].get('punter')),
                    returner=(return_facts.post_recovery_returner if result_name == 'muff' else returner),
                    recoverer=recoverer,
                    fumbler=(return_facts.muffing_returner if result_name == 'muff' else none_role))
                 if kind == 'punt' else
                 ceg_contract.PlayerRolesV2(kicker=named(call['lineups']['kicking'].get('kicker')),
                    returner=(return_facts.post_recovery_returner if result_name == 'muff' else returner),
                    recoverer=recoverer,
                    fumbler=(return_facts.muffing_returner if result_name == 'muff' else none_role)))
        provenance = ceg_contract.ProvenanceV2(
            generator='gridiron.autonomous_special_teams', version='v1',
            manifest_sha256=self.event_manifest_sha256,
            components=('player_rating', 'authored_kick_model', 'live_player_execution', 'field_geometry'),
            draw_ids=(f"{self.seed}:{play_index}:{kind}",))
        event_record = ceg_contract_v3.GeneratedPlayV3(
            contract=ceg_contract_v3.CONTRACT_V3_VERSION,
            call=ceg_contract.PlayCallV2('kickoff' if kind == 'kickoff' else kick_kind, provenance=provenance),
            event=event_name, yards_gained=None, provenance=provenance, clock=clock,
            fumble=(result_name == 'muff'), scoring=scoring, kick=kick, players=roles,
            probabilities=({'fair_catch': True} if result_name == 'fair_catch' else {}),
            turnover_chain=None)
        if exact:
            before = (reducer.PossessionState.from_mapping(state) if state is not None else
                      reducer.new_series(kicking_side,receiving_side,yardline_100))
            legal_dead = legal_restart = None
            if result_name == 'missed':
                legal_restart=game_state.missed_field_goal_spot(game_state.kick_spot_yardline_100(yardline_100))
            elif result_name not in ('made','period_expired'):
                if result_name == 'touchback' or (result_name=='muff' and restart_spot is not None):
                    legal_dead=0
                    legal_restart=ceg_contract_v3.touchback_restart_yardline_100(kick)
                else:
                    raw=facts.get('dead_ball_at') or {}
                    legal_dead=ceg_contract_v4.exact_field_spot(raw.get('x'),1)
                    if kickoff_oob is not None:
                        legal_restart=(100-yardline_100+kickoff_oob.distance_yards
                                       if kickoff_oob.choice=='at_distance_from_kick' else 100-legal_dead)
            event_record=ceg_contract_v4.from_extended(event_record,before,legal_dead,legal_restart)
        participants = {'attribution': 'autonomous_execution',
                        'punter_id': call['lineups']['kicking'].get('punter') if kind == 'punt' else None,
                        'kicker_id': call['lineups']['kicking'].get('kicker') if kind != 'punt' else None,
                        'returner_id': (facts.get('post_recovery_returner_id') if result_name == 'muff'
                                        else facts.get('returner_id')),
                        'muffing_returner_id': facts.get('muffing_returner_id'),
                        'fumbler_id': facts.get('fumbler_id') or facts.get('muffing_returner_id'),
                        'post_recovery_returner_id': facts.get('post_recovery_returner_id'),
                        'recoverer_id': facts.get('recoverer_id'),
                        'fumble_recovery_team': possession_after if result_name == 'muff' else None,
                        'fumble_return_yards': facts.get('return_yards') if result_name == 'muff' else None,
                        'return_touchdown': facts.get('scoring') == 'touchdown',
                        'fair_catch': result_name == 'fair_catch',
                        'out_of_bounds': bool(facts.get('out_of_bounds')),
                        'kickoff_out_of_bounds_restart_option': facts.get('restart_option')}
        for role, pid in (('punter' if kind == 'punt' else 'kicker',
                           call['lineups']['kicking'].get('punter' if kind == 'punt' else 'kicker')),
                          ('returner', participants.get('returner_id')),
                          ('fumbler', participants.get('fumbler_id')),
                          ('muffing_returner', facts.get('muffing_returner_id')),
                          ('recoverer', facts.get('recoverer_id'))):
            if pid is None:
                continue
            player = player_rows.get(pid)
            if player is None or player.get('team') not in (kicking_club, receiving_club):
                raise ValueError(f'gridiron_special_teams_actor_not_on_live_roster:{pid}')
            participants.update({f'{role}_{field}': player.get(key) for field, key in (
                ('name', 'player_name'), ('position', 'pos_abb'), ('team', 'team'))})
            participants[f'{role}_side'] = (kicking_side if player['team'] == kicking_club
                                             else receiving_side)
        stat_facts = []
        def special_stat(pid, category, key):
            player = player_rows.get(pid)
            if player is None or player.get('team') not in (kicking_club, receiving_club):
                raise ValueError(f'gridiron_special_teams_stat_actor_invalid:{pid}')
            role = f'stat_actor_{len(stat_facts)}'
            participants.update({f'{role}_{field}': player.get(source) for field, source in (
                ('name', 'player_name'), ('position', 'pos_abb'), ('team', 'team'))})
            participants[f'{role}_side'] = kicking_side if player['team'] == kicking_club else receiving_side
            stat_facts.append({'player_id': pid, 'role': role, 'category': category, 'key': key, 'value': 1})
        for unit in call['lineups'].values():
            for value in unit.values():
                for pid in (value if isinstance(value, list) else [value]):
                    special_stat(pid, 'participation', 'special_teams_snaps')
        for kick_event in result.get('events', ()):
            if kick_event['type'] == 'kick_blocked' and kick_event.get('blocker_id'):
                special_stat(kick_event['blocker_id'], 'defense', 'kick_blocks')
        participants['stat_facts'] = stat_facts
        participants['stat_facts_complete'] = (
            getattr(getattr(self, 'session', None), 'commit', None) in {
                gridiron_bridge.ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT,
                gridiron_bridge.EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT,
                gridiron_bridge.ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT,
            } and isinstance(result.get('events'), list))
        execution = {'schema_version': result['schema_version'], 'call': call, 'result': result,
                     'timing': timing, 'rating_provenance': rating_provenance,
                     'ceg_event': asdict(event_record), 'viewer': 'gridiron_result.trajectory.frames'}
        field_goal_evidence = None
        if kind == 'field_goal':
            kicker_id = call['lineups']['kicking']['kicker']
            kicker_ratings = call['player_profiles'][kicker_id]['ratings']
            field_goal_evidence = {
                'source': 'gridiron_live_ball_trajectory', 'result': result_name,
                'kick_distance_yards': facts.get('distance_yards'),
                'kick_power_rating': kicker_ratings['KPW'],
                'kick_accuracy_rating': kicker_ratings['KAC'],
            }
        if row is not None:
            row['participants'].update(participants)
            row['live_elapsed_seconds'] = elapsed
            row['dead_ball_seconds'] = dead_seconds
            row['clock_stopped'] = True
            row['out_of_bounds'] = bool(facts.get('out_of_bounds'))
            row.setdefault('decision_note', {})['special_teams_result'] = result_name
            row['decision_note']['fair_catch'] = bool(facts.get('fair_catch'))
        return {'event': event_name, 'clock_runoff_seconds': runoff, 'event_record': event_record,
                'execution': execution, 'participants': participants,
                'metadata': {'special_teams_execution': {
                    'kind': kind, 'distance_yards': facts.get('distance_yards'),
                    'return_yards': facts.get('return_yards'), 'fair_catch': bool(facts.get('fair_catch')),
                    'out_of_bounds': bool(facts.get('out_of_bounds')),
                    'restart_option': facts.get('restart_option'),
                    'out_of_bounds_spot_yardline_100': facts.get('out_of_bounds_spot_yardline_100'),
                    'restart_options': facts.get('restart_options'),
                    'gridiron_engine_commit': timing['engine_commit'],
                    **({'field_goal_execution': field_goal_evidence} if field_goal_evidence else {})}}}

    def special_teams(self, event, state, row, _runoff, _spot, rng):
        if event == 'punt':
            return self._execute_live_special_teams('punt', state['offense'], state['defense'], state['yl'],
                                                    row['play_id'], row, state=state)
        if event == 'field_goal_attempt':
            return self._execute_live_special_teams('field_goal', state['offense'], state['defense'], state['yl'],
                                                    row['play_id'], row, state=state)
        return {'blocker': 'autonomous_special_teams_event_unsupported:' + str(event)}
    def _player_rating(self, player_id, name):
        path = self._rating_profile_path()
        rows, _ = gridiron_bridge._ratings(path) if Path(path).is_file() else ({}, {})
        player = rows.get(player_id)
        rating = (player.get('ratings', {}).get(name) if player else None)
        if type(rating) is not int or not 1 <= rating <= 99:
            raise ValueError(f'autonomous_player_rating_missing:{player_id}:{name}')
        return rating

    def kick(self, kind, kicker, receiver, context):
        kick_spot = 80 if kind == 'safety_free_kick' else 65
        sequence = getattr(self, 'kickoff_index', 0)
        self.kickoff_index = sequence + 1
        result = self._execute_live_special_teams(
            'kickoff', kicker, receiver, kick_spot,
            self._decision_seed(sequence, 'gridiron_' + kind), free_kick_kind=kind)
        if result.get('blocker'):
            return result
        result.update({'clock_starts_on': 'legal_touch',
                       'execution': {**result['execution'], 'kick_kind': kind}})
        return result

    def try_after_touchdown(self, situation):
        scoring_side = situation['scoring_team']
        scorer = self.team_by_side[scoring_side]
        quality = self.coaching_quality(scoring_side, 'two_point')
        profile = getattr(self, 'coaching_profiles', {}).get(scorer, {})
        tendency = _clamp(float(profile.get('two_point_tendency', 0.08)), 0.0, 1.0)
        expected_two, expected_extra = 2 * 0.46, 0.94
        urgent_two = (situation['margin'] == -2
                      or situation['margin'] == -1 and situation['quarter'] == 4
                      and situation['clock'] <= 120)
        two_is_optimal = urgent_two or expected_two > expected_extra
        if getattr(self,'research_play_policy',False):
            # Explicit scoreboard control, not an invented engine success rate.
            # In late/OT situations a one-point deficit can be won with two.
            urgent_two=(situation['margin']==-2 or (situation['margin']==-1 and
                situation['quarter'] in (4,5) and (situation['quarter']==5 or situation['clock']<=120)))
            two_is_optimal=urgent_two
        two_probability = (tendency + quality / 100 * (1 - tendency) if two_is_optimal
                           else tendency * (1 - quality / 100))
        choose_two = two_is_optimal if self.staff else random.Random(
            self._decision_seed(self.play_index, 'two_point_choice')).random() < two_probability
        direction = situation.get('offense_direction', 1)
        try_index = self.play_index + 1
        if choose_two:
            side = scoring_side
            opponent = 'B' if side == 'A' else 'A'
            # The try is untimed, but the call needs the actual game period and clock.
            # LP yardline_100 measures distance to the opponent's goal.
            play_state = {'offense': side, 'defense': opponent, 'quarter': situation['quarter'],
                          'clock': situation['clock'], 'down': 1, 'togo': 2, 'yl': 2,
                          'offense_direction': direction,
                          'exact_legal_placement':getattr(self,'exact_legal_placement',False)}
            replay_evidence=[]
            exact=getattr(self,'exact_legal_placement',False)
            for replay_count in range(16):
                try:
                    call, provenance, prepared = self._prepare_scrimmage_call(
                        play_state, side, try_index,
                        'two_point_gridiron' if not replay_count else f'two_point_gridiron_replay_{replay_count}')
                    family = call['offense']['call']['family']
                    result, timing = self.session.play(call)
                    self._commit_scrimmage_participation(prepared, result)
                    generated = self._map_scrimmage_result(
                        call, result, timing, provenance, play_state,
                        {'play_index': try_index, 'direction': direction},
                        {'selection': 'two_point_try', 'family': family}, family)
                    applied = self.apply_event(play_state, generated['event_record'])
                except (AssertionError, OSError, TypeError, ValueError) as exc:
                    generated_play = getattr(self, 'last_generated_play', None) or {}
                    self.last_failed_transition = {
                        **generated_play, 'state': dict(play_state),
                        'error_type': type(exc).__name__, 'error': str(exc),
                    }
                    return 0, game_state.try_record('two_point', False), 'autonomous_two_point_execution:' + str(exc)
                if not exact:
                    break
                enforcement=applied.penalty_enforcement or {}
                if applied.terminal=='safety':
                    return 0,game_state.try_record('two_point',False),'exact_try_one_point_safety_unmodelled'
                if enforcement and not enforcement.get('play_counts'):
                    after=applied.state_after
                    if (after is None or after['offense']!=side or not 0<after['yl']<100
                            or (not enforcement.get('accepted') and not enforcement.get('offsetting'))):
                        return 0,game_state.try_record('two_point',False),'exact_try_penalty_disposition_unmodelled'
                    if enforcement.get('penalty_type') not in ('defensive_pass_interference','false_start','encroachment',
                            'neutral_zone_infraction','delay_of_game') and not enforcement.get('offsetting'):
                        return 0,game_state.try_record('two_point',False),'exact_try_foul_unmodelled'
                    replay_evidence.append(compact_live_execution(generated['execution']))
                    play_state={**play_state,'yl':after['yl'],'togo':after['yl'],'down':1}
                    continue
                if enforcement.get('accepted'):
                    return 0,game_state.try_record('two_point',False),'exact_try_penalty_carryover_unmodelled'
                break
            else:
                return 0,game_state.try_record('two_point',False),'exact_try_replay_limit'
            made = applied.terminal == 'touchdown' and applied.scoring_team == side
            opponent_points = (2 if applied.terminal == 'touchdown'
                               and applied.scoring_team == opponent else 0)
            record = {**game_state.try_record('two_point', made),
                      'opponent_points': opponent_points,
                      'decision': {'expected_points_two': expected_two,
                                   'expected_points_extra_point': expected_extra,
                                   'two_point_probability': round(two_probability, 4),
                                   'coaching_quality': quality, 'tendency': tendency,
                                   'information_available': ['score', 'quarter', 'clock',
                                                             'expected_points_of_available_tries']},
                      'execution': {**generated['execution'], 'kind': 'two_point_scrimmage',
                                    'family': family}}
            if replay_evidence:
                record['replayed_attempts']=replay_evidence
            participants = (generated.get('row') or {}).get('participants') or {}
            record['execution']['player_ids'] = participants
            record['try_actor_ids'] = [pid for pid in (
                participants.get('rusher_id'), participants.get('receiver_id'),
                participants.get('passer_id')) if pid]
            record['try_player_details'] = participants
            return (2 if made else 0), record, None
        opponent = next(team for team in self.teams if team != scorer)
        result = self._execute_live_special_teams(
            'field_goal', scorer, opponent, 15, try_index)
        if result.get('blocker'):
            return 0, game_state.try_record('extra_point', False), result['blocker']
        kicker_id = result['execution']['call']['lineups']['kicking']['kicker']
        execution_result = result['execution']['result']['result']
        if getattr(self,'exact_legal_placement',False) and execution_result.get('scoring')=='safety':
            return 0,game_state.try_record('extra_point',False),'exact_try_one_point_safety_unmodelled'
        made = execution_result['result'] == 'made'
        opponent_points = (2 if execution_result.get('scoring') == 'touchdown'
                           and execution_result.get('scoring_team') == 'receiving_team' else 0)
        record = {**game_state.try_record('extra_point', made),
                  'opponent_points': opponent_points, 'kicker_id': kicker_id,
                  'stat_participants': result['participants'],
                  'kicker_details': {field: result['participants'].get('kicker_' + field)
                                     for field in ('name', 'position', 'team', 'side')},
                  'decision': {'expected_points_extra_point': expected_extra,
                               'expected_points_two': expected_two,
                               'two_point_probability': round(two_probability, 4),
                               'coaching_quality': quality, 'tendency': tendency,
                               'information_available': ['score', 'quarter', 'clock',
                                                         'expected_points_of_available_tries']},
                  'execution': {**result['execution'], 'kind': 'extra_point_field_goal'}}
        return int(made), record, None

    def overtime_first_choice(self, winner, _loser, _score):
        # Receiving has the higher authored V1 value; the toss decision is a
        # coaching decision, independent of any eventual drive result.
        quality = self.coaching_quality(winner, 'overtime')
        return 'receive' if quality >= 50 else 'kick'

    def set_offense(self, side):
        self.current_team = side


def play_autonomous_game(seed, ref, *, snapshot_path, participation_path, participation_sha256,
                         playbook_dir, playbook_manifest, engine_root, ratings_path=None,
                         coaching_profiles=None, participation_snap_counts=None,
                         participation_entry_current=True, allow_unverified_snapshot=False,
                         exact_legal_placement=False, research_play_policy=False,
                         expanded_pass_policy=False, expanded_run_policy=False,
                         unified_engine_commit=None, ordinary_exact_placement=False,
                         research_commits=(), coaching_week_path=None, **game_kwargs):
    """Run one complete SLC game whose snaps are generated by Gridiron agents."""
    source = AutonomousGameExecution(
        seed=seed, snapshot_path=snapshot_path, participation_path=participation_path,
        participation_sha256=participation_sha256, playbook_dir=playbook_dir,
        playbook_manifest=playbook_manifest, engine_root=engine_root, ratings_path=ratings_path,
        coaching_profiles=coaching_profiles, participation_snap_counts=participation_snap_counts,
        participation_entry_current=participation_entry_current,
        allow_unverified_snapshot=allow_unverified_snapshot, exact_legal_placement=exact_legal_placement,
        research_play_policy=research_play_policy,expanded_pass_policy=expanded_pass_policy,
        expanded_run_policy=expanded_run_policy,
        unified_engine_commit=unified_engine_commit, ordinary_exact_placement=ordinary_exact_placement,
        research_commits=research_commits, coaching_week_path=coaching_week_path)
    try:
        original_event_source = source.event_source
        def event_source(state, context):
            source.current_team = state['offense']
            try:
                return original_event_source(state, context)
            except Exception as exc:
                generated_play = getattr(source, 'last_generated_play', None) or {}
                source.last_failed_transition = {
                    **generated_play, 'state': dict(state),
                    'error_type': type(exc).__name__, 'error': str(exc),
                }
                raise
        source.event_source = event_source
        if source.staff:
            game_kwargs.setdefault('winner_choice','receive')
        record = game_state.play_game(seed, ref, pregame_snapshot=source.snapshot,
                                      execution_source=source, **game_kwargs)
        if source.staff:
            record['coaching_week'] = dict(plans=source.staff.plans, decisions=source.staff.ledger,
                                           memory=source.staff.live, special=source.staff.special)
        record['autonomous_input_preflight'] = source.preflight_report
        if source.last_failed_transition is not None:
            record['autonomous_failed_transition'] = source.last_failed_transition
        players = record.get('stats', {}).get('player', [])
        if players:
            checks = roster_preflight.postflight(
                source.snapshot, {'player_boxscores_by_seed': [{'players': players}]},
                resolved=source._actor_resolved_rosters)
            identity = next(row for row in checks if row[0] == 'player box scores belong to eligible team rosters')
            if identity[1] != 'PASS':
                raise ValueError('autonomous_roster_postflight_failed:' + identity[2])
        return record
    finally:
        source.close()
