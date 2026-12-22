"""Translate frozen SLC football states into pinned live Gridiron executions.

Historical playbook outcomes are reduced to team-season tendencies only;
player assignments and play results come from the live executor.
"""
import argparse
import hashlib
import json
import math
import random
import re
import subprocess
import time
from pathlib import Path

import game_stats
import live_participation
import participation_field
import pregame_snapshot
import reducer
import roster_preflight
import v1_complete_roster
from scripts import nfl_team_codes

ENGINE_COMMIT = '2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19'
ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT = '2fdf146ce73d30118eaf00110f789c19142c4e51'
# Exact-placement research only: newer shared engine, NOT unified game dispatch.
# Frozen previous exact reference: 9044efc1ba3c7a3b858c3c301d6ca0ed8d1415a1.
EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT = '0fb220068564f9397a96ea330df5d5eb43b6624f'
# Independent contact checkpoint, before QB read/lead experiments.
# Source checkout only; no portable package or production pin changes.
EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT = '80f0f54551ff4ad3bd57c27bcdf0af038b868049'
PLAYBOOK_MANIFEST_SHA256 = '220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac'
DEFENSE_SLOTS = ('LEDGE', 'LDT', 'RDT', 'REDGE', 'MLB', 'WLB', 'NB', 'LCB', 'RCB', 'SS', 'FS')
DEFENSE_POSITION_CANDIDATES = {
    'LEDGE': ('LDE', 'RDE', 'DE', 'EDGE', 'LOLB', 'ROLB', 'OLB'),
    'LDT': ('LDT', 'NT', 'DT', 'RDT'),
    'RDT': ('RDT', 'NT', 'DT', 'LDT'),
    'REDGE': ('RDE', 'LDE', 'DE', 'EDGE', 'ROLB', 'LOLB', 'OLB'),
    'MLB': ('MLB', 'ILB', 'RILB', 'LILB'),
    'WLB': ('WLB', 'SLB', 'RILB', 'LILB', 'OLB'),
    'NB': ('NB', 'CB', 'LCB', 'RCB', 'SS', 'FS', 'S'),
    'LCB': ('LCB', 'CB', 'RCB'),
    'RCB': ('RCB', 'CB', 'LCB'),
    'SS': ('SS', 'S', 'FS'),
    'FS': ('FS', 'S', 'SS'),
}
DEFENSE_POSITION_FALLBACKS = {
    # Some current rosters identify a 3-4 end as LDE/RDE instead of DT. If a
    # team has only one eligible interior label, its next interior assignment
    # can use a distinct eligible end in the authored nickel front.
    'LDT': ('LDE', 'RDE', 'DE', 'EDGE'),
    'RDT': ('LDE', 'RDE', 'DE', 'EDGE'),
}
OFFENSE_PERSONNEL_POSITIONS = {
    'QB': 'QB', 'RB': 'RB', 'LT': 'OL', 'LG': 'OL', 'C': 'OL', 'RG': 'OL', 'RT': 'OL',
    'TE': 'TE', 'WR': 'WR', 'WR1': 'WR', 'WR2': 'WR', 'WR3': 'WR',
}
GENERIC_DEFENSE_POSITIONS = {
    'LEDGE': ('DL',), 'REDGE': ('DL',), 'LDT': ('DL',), 'RDT': ('DL',),
    'MLB': ('LB',), 'WLB': ('LB',), 'NB': ('DB',), 'LCB': ('DB',),
    'RCB': ('DB',), 'SS': ('DB',), 'FS': ('DB',),
}
EXAMPLE_ASSIGNMENT_COVERAGE = {'cover_1': 'man', 'cover_3': 'zone'}
MIN_COVERAGE_ASSIGNMENTS = {'cover_1': ('man', 1), 'cover_3': ('zone', 3)}
# Authored concepts supported by the pinned assigned executor, not team frequencies.
RESEARCH_PASS_CONCEPTS = ('slant_flat', 'flat_first', 'curls', 'four_verticals')
RESEARCH_PASS_POLICY = 'uniform_authored_pass_breadth_v1'
EXPANDED_PASS_CONCEPTS = ('slant_flat', 'curls', 'four_verticals', 'flood', 'smash',
                          'mesh', 'stick', 'dagger', 'play_action')
EXPANDED_PASS_POLICY = 'uniform_authored_pass_breadth_v2'


def pass_catalog(expanded=False):
    if expanded:
        return EXPANDED_PASS_CONCEPTS, EXPANDED_PASS_POLICY, 'research_pass_concept_v2'
    return RESEARCH_PASS_CONCEPTS, RESEARCH_PASS_POLICY, 'research_pass_concept_v1'
RESEARCH_RUN_CONCEPTS = ('inside_zone', 'power_o', 'jet_sweep', 'pitch')
RESEARCH_RUN_POLICY = 'uniform_implemented_run_breadth_v1'


def assign_research_pass(session, call, concept):
    """Attach an existing executable diagram; never supply a target or result."""
    if concept not in RESEARCH_PASS_CONCEPTS + EXPANDED_PASS_CONCEPTS:
        raise ValueError('gridiron_research_pass_concept_unsupported:' + str(concept))
    action = call['offense']['call']
    if action['family'] != 'pass' or action['concept'] != 'assigned' or 'assignments' in call:
        raise ValueError('gridiron_research_pass_call_invalid')
    coverage = EXAMPLE_ASSIGNMENT_COVERAGE.get(call['defense']['call']['coverage'])
    if coverage is None:
        raise ValueError('gridiron_research_pass_coverage_unsupported')
    assignments = session.request('example_assignments',
        concept='slant_flat' if concept == 'flat_first' else concept,
        coverage=coverage, direction=action['direction'])['value']
    if concept == 'flat_first':
        assignments['offense']['QB']['read_order'] = ['WR3', 'WR2', 'WR1', 'RB']
    call['assignments'] = assignments
    _validate_coverage_assignments(call)


def assign_research_run(session, call, concept):
    """Attach an existing validated run assignment set to the selected call."""
    if concept not in RESEARCH_RUN_CONCEPTS:
        raise ValueError('gridiron_research_run_concept_unsupported:' + str(concept))
    action = call['offense']['call']
    if action['family'] != 'run' or 'assignments' in call:
        raise ValueError('gridiron_research_run_call_invalid')
    operations = {
        'inside_zone': 'example_run_assignments',
        'power_o': 'example_power_assignments',
        'jet_sweep': 'example_jet_assignments',
        'pitch': 'example_pitch_assignments',
    }
    action['concept'] = concept
    coverage = EXAMPLE_ASSIGNMENT_COVERAGE.get(call['defense']['call']['coverage'])
    if coverage is None:
        raise ValueError('gridiron_research_run_coverage_unsupported')
    call['assignments'] = session.request(operations[concept], direction=action['direction'],
                                          coverage=coverage)['value']

COMMON_LIVE_RATINGS = ('SPD', 'ACC', 'AGI', 'STR', 'AWR')
OFFENSE_LIVE_RATINGS = {
    'QB': ('THA',),
    'RB': ('BCV', 'BTK', 'CAR', 'ELU'),
    'WR': ('CTH',),
    'TE': ('CTH',),
    'LT': ('PBK', 'RBK', 'IBL'), 'LG': ('PBK', 'RBK', 'IBL'),
    'C': ('PBK', 'RBK', 'IBL'), 'RG': ('PBK', 'RBK', 'IBL'),
    'RT': ('PBK', 'RBK', 'IBL'),
}
SCRIMMAGE_RATING_KEYS = frozenset({
    'SPD', 'ACC', 'AGI', 'STR', 'AWR', 'RBK', 'IBL', 'PBK', 'BSH', 'PMV', 'FMV',
    'TAK', 'BTK', 'ELU', 'BCV', 'TRK', 'PUR', 'CAR', 'PRC', 'CTH', 'CIT', 'THA',
})
CEG_CONTRACT_V3_COMMIT = '6788bff4'
CEG_CONTRACT_V3_SHA256 = '8654bd8322a1fab04642001e1030f3ec5a8f63582b2729b9f365529d30f53768'


def _scrimmage_ratings(ratings, *, family, player_id, quarterback_id):
    """Pass only ratings accepted by the pinned scrimmage schema and concept."""
    supported = {name: value for name, value in ratings.items() if name in SCRIMMAGE_RATING_KEYS}
    if family == 'run' or player_id != quarterback_id:
        supported.pop('THA', None)
    if family == 'pass':
        for name in ('IBL', 'BCV', 'TRK', 'CIT'):
            supported.pop(name, None)
    return supported


def _player_roles(offense_roles, defense_slots):
    """Index all 22 selected players by their executor role."""
    roles = {player_id: role for player_id, role in offense_roles.items()}
    roles.update({player_id: role for role, player_id in defense_slots.items()})
    return roles


def _validate_player_ratings(player_id, role, ratings, family):
    if role in OFFENSE_LIVE_RATINGS:
        required = list(COMMON_LIVE_RATINGS)
        required.extend(name for name in OFFENSE_LIVE_RATINGS[role]
                        if name != 'THA' or family == 'pass')
    elif role in ('LEDGE', 'LDT', 'RDT', 'REDGE'):
        required = [*COMMON_LIVE_RATINGS, 'BSH', 'FMV', 'PMV']
    elif role in ('MLB', 'WLB', 'NB', 'LCB', 'RCB', 'SS', 'FS'):
        required = [*COMMON_LIVE_RATINGS, 'PRC', 'PUR', 'TAK']
    else:
        raise ValueError(f'gridiron_bridge_player_role_missing:{player_id}:{role}')
    for name in required:
        if type(ratings.get(name)) is not int or not 1 <= ratings[name] <= 99:
            raise ValueError(f'gridiron_bridge_player_rating_missing:{player_id}:{name}')


def _validate_coverage_assignments(call):
    """Reject explicit passing assignments that contradict the declared shell."""
    offense_call = call.get('offense', {}).get('call', {})
    if offense_call.get('family') != 'pass' or offense_call.get('concept') != 'assigned':
        return
    coverage = call.get('defense', {}).get('call', {}).get('coverage')
    requirement = MIN_COVERAGE_ASSIGNMENTS.get(coverage)
    if requirement is None:
        raise ValueError('gridiron_bridge_coverage_assignment_unsupported:' + str(coverage))
    assignments = call.get('assignments')
    defense = assignments.get('defense') if isinstance(assignments, dict) else None
    if not isinstance(defense, dict):
        raise ValueError('gridiron_bridge_coverage_assignments_missing:' + str(coverage))
    kind, minimum = requirement
    actual = sum(1 for task in defense.values()
                 if isinstance(task, dict) and task.get('kind') == kind)
    if actual < minimum:
        raise ValueError(f'gridiron_bridge_coverage_assignment_mismatch:{coverage}:{kind}_count_{actual}_min_{minimum}')


def _defensive_lineup(resolved, roster):
    """Select a complete eligible nickel lineup, preserving viable depth preferences.

    Greedy allocation can consume a multi-position player needed in a later slot.
    A deterministic matching feasibility check avoids that dead end without
    widening role eligibility or changing a previously successful greedy lineup.
    """
    allowed = v1_complete_roster.eligible_ids(resolved)
    options = {}
    for slot in DEFENSE_SLOTS:
        groups = [DEFENSE_POSITION_CANDIDATES[slot],
                  DEFENSE_POSITION_FALLBACKS.get(slot, ()),
                  GENERIC_DEFENSE_POSITIONS[slot]]
        candidates = []
        for group in groups:
            for position in group:
                rows = sorted(
                    (p for p in roster if p.get('gsis_id') in allowed
                     and p.get('pos_abb') == position
                     and type(p.get('pos_rank')) is int and p['pos_rank'] > 0),
                    key=lambda p: (p['pos_rank'], p['gsis_id']))
                candidates.extend(p['gsis_id'] for p in rows)
        options[slot] = tuple(dict.fromkeys(candidates))

    def complete_matching(slots, unavailable):
        assigned = {}

        def augment(slot, visited):
            for pid in options[slot]:
                if pid in unavailable or pid in visited:
                    continue
                visited.add(pid)
                if pid not in assigned or augment(assigned[pid], visited):
                    assigned[pid] = slot
                    return True
            return False

        return all(augment(slot, set()) for slot in slots)

    # Preserve the old first-failure slot in the diagnostic, but do not
    # treat a greedy failure as proof that no valid lineup exists.
    greedy = {}
    first_failure = None
    for slot in DEFENSE_SLOTS:
        pid = next((p for p in options[slot] if p not in greedy), None)
        if pid is None:
            first_failure = slot
            break
        greedy[pid] = slot
    if first_failure is None:
        return greedy
    if not complete_matching(DEFENSE_SLOTS, set()):
        # The engine's edge slot is a rushing assignment, not a roster label.
        # NFL depth/membership feeds also label outside linebackers WLB, SLB,
        # or simply LB. Use these only after the original compatibility graph
        # has no complete assignment. Explicit inside-LB labels are not edges.
        for slot in ('LEDGE', 'REDGE'):
            extra = []
            for position in ('SLB', 'WLB', 'LB'):
                rows = sorted(
                    (p for p in roster if p.get('gsis_id') in allowed
                     and p.get('pos_abb') == position
                     and type(p.get('pos_rank')) is int and p['pos_rank'] > 0),
                    key=lambda p: (p['pos_rank'], p['gsis_id']))
                extra.extend(p['gsis_id'] for p in rows)
            options[slot] = tuple(dict.fromkeys((*options[slot], *extra)))
        if not complete_matching(DEFENSE_SLOTS, set()):
            counts = ','.join(f'{slot}={len(options[slot])}' for slot in DEFENSE_SLOTS)
            candidates = ';'.join(f'{slot}={",".join(options[slot])}' for slot in DEFENSE_SLOTS)
            raise ValueError('gridiron_live_defense_role_unresolved:' + first_failure
                             + ':eligible_candidate_counts:' + counts
                             + ':team:' + str(resolved.get('team', 'unknown'))
                             + ':eligible_candidate_ids:' + candidates)

    selected = {}
    for index, slot in enumerate(DEFENSE_SLOTS):
        remaining = DEFENSE_SLOTS[index + 1:]
        pid = next(p for p in options[slot] if p not in selected
                   and complete_matching(remaining, set(selected) | {p}))
        selected[pid] = slot
    return selected


def _add_offensive_line(players, roster):
    for role in ('LT', 'LG', 'C', 'RG', 'RT'):
        rows = [p for p in roster if p['gsis_id'] not in players and p['pos_abb'] == role]
        if not rows:
            compatible = {'LT': ('OT', 'T', 'OL'), 'RT': ('OT', 'T', 'OL'),
                          'LG': ('G', 'OG', 'OL'), 'RG': ('G', 'OG', 'OL'), 'C': ('OL',)}[role]
            rows = [p for p in roster if p['gsis_id'] not in players and p['pos_abb'] in compatible]
        if not rows:
            raise ValueError('gridiron_missing_line_role:' + role)
        rank = min(p['pos_rank'] for p in rows)
        best = {p['gsis_id'] for p in rows if p['pos_rank'] == rank}
        if len(best) != 1 and any(p.get('rank_source') != 'unranked_sort_only'
                                  for p in rows if p['pos_rank'] == rank):
            raise ValueError('gridiron_ambiguous_line_role:' + role)
        players[sorted(best)[0]] = role
    return players


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _check_engine(root, *, exact_legal_placement=False, ordinary_exact_placement=False, research_commits=()):
    if ordinary_exact_placement and not exact_legal_placement:
        raise ValueError('ordinary_exact_candidate_requires_exact_placement')
    if research_commits and (exact_legal_placement or ordinary_exact_placement):
        raise ValueError('research_commits_require_ordinary_placement')
    if any(not isinstance(c, str) or not re.fullmatch(r'[0-9a-f]{40}', c) for c in research_commits):
        raise ValueError('research_commits_must_be_exact_40_hex')
    expected_commit = (ORDINARY_EXACT_CANDIDATE_ENGINE_COMMIT if ordinary_exact_placement else
                       EXACT_PLACEMENT_RESEARCH_ENGINE_COMMIT if exact_legal_placement else ENGINE_COMMIT)
    root = Path(root)
    manifest_path = root / 'slc-gridiron-manifest.json'
    if manifest_path.is_file() and not (root / '.git').exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest.get('schema') != 'slc-gridiron-files-1' or manifest.get('commit') not in (expected_commit, *research_commits):
            raise ValueError('gridiron_engine_manifest_mismatch')
        expected = manifest.get('files')
        if not isinstance(expected, dict) or not expected:
            raise ValueError('gridiron_engine_manifest_invalid')
        engine = root / 'engine'
        actual = {}
        for path in engine.rglob('*'):
            if path.is_symlink():
                raise ValueError('gridiron_engine_symlink_forbidden')
            if path.is_file():
                actual[path.relative_to(root).as_posix()] = _sha(path)
        package = root / 'package.json'
        if not package.is_file() or package.is_symlink():
            raise ValueError('gridiron_engine_package_metadata_missing')
        actual['package.json'] = _sha(package)
        if actual != expected:
            raise ValueError('gridiron_engine_integrity_mismatch')
        return manifest['commit']
    commit = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    admitted = ((expected_commit, EXACT_PLACEMENT_CONTACT_ENGINE_COMMIT)
                if exact_legal_placement and not ordinary_exact_placement else (expected_commit, *research_commits))
    if commit not in admitted:
        raise ValueError('gridiron_engine_commit_mismatch:' + commit)
    if subprocess.check_output(['git', '-C', str(root), 'status', '--porcelain',
                                '--untracked-files=all', '--', 'engine'], text=True).strip():
        raise ValueError('gridiron_engine_modified')
    return commit


# The unified kernel can run with more than one QB release mechanism under the
# same kernel name, so the kernel name alone does not prove the configuration.
UNIFIED_KERNEL = 'unified-local-possession-v1'
UNIFIED_QB_RELEASE_MODE = 'timed_control'


def _check_unified_configuration(result):
    diagnostics = result.get('diagnostics') or {}
    if diagnostics.get('scrimmage_kernel') != UNIFIED_KERNEL:
        raise ValueError('gridiron_unified_kernel_required')
    mode = diagnostics.get('qb_release_mode')
    if mode != UNIFIED_QB_RELEASE_MODE:
        raise ValueError('gridiron_qb_release_mode_mismatch:' + str(mode))
    return {'scrimmage_kernel': UNIFIED_KERNEL, 'qb_release_mode': mode}


def _check_unified_engine(root, expected_commit):
    if not isinstance(expected_commit, str) or not re.fullmatch(r'[0-9a-f]{40}', expected_commit):
        raise ValueError('gridiron_unified_requires_explicit_exact_engine_commit')
    actual = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != expected_commit:
        raise ValueError('gridiron_engine_commit_mismatch:' + actual)
    if subprocess.check_output(['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=all', '--', 'engine'], text=True).strip():
        raise ValueError('gridiron_engine_modified')
    return actual


def _check_ceg_contract_v3():
    path = Path(__file__).resolve().with_name('ceg_contract_v3.py')
    if not path.is_file() or _sha(path) != CEG_CONTRACT_V3_SHA256:
        raise ValueError('ceg_play_3_contract_hash_mismatch')
    return CEG_CONTRACT_V3_COMMIT


_PROFILE_CACHE = {}


def _profile(path, manifest_path, season, team):
    """Checked prior-season playbook aggregate, cached by file identity.

    build_call runs on every play; re-reading and re-hashing the manifest and profile each time cost
    about 15 s per full game. A changed file (size or mtime) is read and checked again."""
    st, sm = Path(path).stat(), Path(manifest_path).stat()
    key = (str(Path(path).resolve()), st.st_size, st.st_mtime_ns,
           str(Path(manifest_path).resolve()), sm.st_size, sm.st_mtime_ns, season, team)
    if key not in _PROFILE_CACHE:
        _PROFILE_CACHE[key] = _profile_uncached(path, manifest_path, season, team)
    return dict(_PROFILE_CACHE[key])


def _profile_uncached(path, manifest_path, season, team):
    if _sha(manifest_path) != PLAYBOOK_MANIFEST_SHA256:
        raise ValueError('gridiron_playbook_manifest_hash_mismatch')
    manifest = json.loads(Path(manifest_path).read_text())
    playbook_team = nfl_team_codes.to_nflverse_team_code(team)
    matches = [row for row in manifest.get('team_seasons', []) if row.get('team') == playbook_team
               and int(row.get('season', -1)) == season - 1 and row.get('output') == Path(path).name]
    if len(matches) != 1 or _sha(path) != matches[0].get('output_sha256'):
        raise ValueError('gridiron_playbook_hash_or_identity_mismatch')
    profile = json.loads(Path(path).read_text())
    if profile.get('team_id') != playbook_team or int(profile.get('season', -1)) != season - 1:
        raise ValueError('gridiron_playbook_cutoff_invalid')
    # Only the pregame aggregate is read; never pass observed plays or outcomes.
    rate = profile['offense']['profile']['run_pass']['categories']['pass']['rate']
    if not isinstance(rate, (float, int)) or not 0 <= rate <= 1:
        raise ValueError('gridiron_playbook_prior_invalid')
    return {'team': team, 'playbook_team_code': playbook_team,
            'season': season - 1, 'pass_rate': rate, 'sha256': _sha(path),
            'manifest_sha256': _sha(manifest_path), 'use': 'prior_season_aggregate_only'}


_RATING_CACHE = {}


def _ratings(path):
    if path is None:
        return {}, {}
    path = Path(path)
    key = (str(path.resolve()), path.stat().st_mtime_ns)
    if key not in _RATING_CACHE:
        payload = json.loads(path.read_text())
        rows = payload.get('players', {})
        _RATING_CACHE.clear()
        meta = payload.get('meta', {})
        _RATING_CACHE[key] = ({row['gsis']: row for row in rows.values() if row.get('gsis')},
                              {'dataset': path.name, 'season': meta.get('season'),
                               'through_week': meta.get('through_week'),
                               'game_id': meta.get('game_id'),
                               'as_of': meta.get('cutoff_utc'),
                               'schema': meta.get('schema'),
                               'source_class': meta.get('rating_source_class', 'estimated'),
                               'evidence_source_class': meta.get('evidence_source_class', 'nfl_derived'),
                               'roster_snapshot_sha256': meta.get('roster_snapshot_sha256'),
                               'source': 'provenance_aware_player_ratings'})
    return _RATING_CACHE[key]


def exact_call_placement(state, direction):
    """Use the legal snap frame, never a sampling/statistical integer bucket."""
    if type(direction) is not int or direction not in (-1, 1):
        raise ValueError('gridiron_bridge_offense_direction_invalid')
    legal = reducer.PossessionState.from_mapping(state)
    x = 100 - legal.yardline_100 if direction == 1 else legal.yardline_100
    placement = {'yardline_100': x, 'yards_to_go': legal.to_go}
    if (state.get('exact_legal_placement') or not float(legal.yardline_100).is_integer()
            or not float(legal.to_go).is_integer()):
        placement['legal_placement_version'] = 'exact-legal-placement-v1'
    return placement


def build_call(snapshot_path, field_path, field_hash, profile_path, manifest_path, *, seed, family, state,
               ratings_path=None, prepared_participation=None, resolved_rosters=None, choose_family=None):
    snapshot = pregame_snapshot.load_frozen_snapshot(snapshot_path)
    resolved = resolved_rosters
    if resolved is None:
        checks, resolved = roster_preflight.check(snapshot)
        if roster_preflight.failed(checks) or roster_preflight.exclusions_applied(snapshot, resolved)[1] != 'PASS':
            raise ValueError('gridiron_roster_preflight_failed')
    team_by_side = {'home': snapshot['schedule']['home_team'], 'away': snapshot['schedule']['away_team']}
    if state['offense'] in ('A', 'B'):
        offense_team = team_by_side['home' if state['offense'] == 'A' else 'away']
        defense_team = team_by_side['home' if state['defense'] == 'A' else 'away']
    else:
        offense_team, defense_team = state['offense'], state['defense']
    side_by_team = {team: side for side, team in team_by_side.items()}
    if offense_team not in side_by_team or defense_team not in side_by_team or offense_team == defense_team:
        raise ValueError('gridiron_bridge_team_identity_mismatch')
    offense_side, defense_side = side_by_team[offense_team], side_by_team[defense_team]
    if choose_family is not None:
        if family is not None or not callable(choose_family):
            raise ValueError('gridiron_bridge_family_selector_invalid')
    elif family not in ('run', 'pass', 'prior'):
        raise ValueError('gridiron_bridge_family_unsupported')
    season = int(snapshot['schedule']['season'])
    selected_profile_path = profile_path.get(offense_team) if isinstance(profile_path, dict) else profile_path
    if selected_profile_path is None:
        raise ValueError('gridiron_team_playbook_profile_missing:' + offense_team)
    prior = _profile(selected_profile_path, manifest_path, season, offense_team)
    selection = 'explicit_supported_concept'
    field = (field_path if isinstance(field_path, participation_field.Field)
             else participation_field.Field.load(field_path, field_hash))
    roster = v1_complete_roster.eligible_rows(resolved[offense_side])
    selected = prepared_participation
    if selected is None:
        selected = live_participation.advance(field, team=offense_team, season=season, resolved=resolved[offense_side],
                                              roster=roster, group='11', seed=seed)
    elif (selected['team'] != offense_team or selected['group'] != '11' or
          selected['source_sha256'] != field.sha256):
        raise ValueError('gridiron_prepared_participation_mismatch')
    allowed = v1_complete_roster.eligible_ids(resolved[offense_side])
    players = {selected['qb1']: 'QB', **selected['slots']}
    if not set(players).issubset(allowed):
        raise ValueError('gridiron_prepared_participation_ineligible')
    _add_offensive_line(players, roster)
    required_roles = ('QB', 'RB', 'TE', 'LT', 'LG', 'C', 'RG', 'RT')
    if sorted(players.values()) != sorted((*required_roles, 'WR', 'WR', 'WR')):
        raise ValueError('gridiron_offensive_group_unsupported')
    slots = {role: next(pid for pid, value in players.items() if value == role)
             for role in required_roles}
    receivers = sorted(pid for pid, role in players.items() if role == 'WR')
    slots.update({f'WR{i + 1}': pid for i, pid in enumerate(receivers)})
    dslots = _defensive_lineup(resolved[defense_side], v1_complete_roster.eligible_rows(resolved[defense_side]))
    dslots = {slot: next(pid for pid, value in dslots.items() if value == slot) for slot in DEFENSE_SLOTS}
    player_roles = _player_roles(players, dslots)
    ids = list(slots.values()) + list(dslots.values())
    if len(ids) != 22 or len(set(ids)) != 22:
        raise ValueError('gridiron_lineup_not_unique')
    # The pinned game-facing singleback_11 / nickel_over package admits these
    # two families. Historical tendencies do not expand engine capabilities.
    supported_families = ('run', 'pass')
    if choose_family is not None:
        family = choose_family({'personnel': '11', 'formation': 'singleback_11',
                                'defense_front': 'nickel_over',
                                'offense_lineup': dict(slots), 'defense_lineup': dict(dslots),
                                'supported_families': supported_families})
        selection = 'personnel_first_supported_family'
    elif family == 'prior':
        family = 'pass' if random.Random(f'slc-gridiron-prior:{seed}').random() < prior['pass_rate'] else 'run'
        selection = 'seeded_prior_season_team_pass_rate'
    if family not in supported_families:
        raise ValueError('gridiron_bridge_family_unsupported:' + str(family))
    # Gridiron uses absolute x despite the contract field's name. For +x offense,
    # LP's offense-relative yardline_100 maps to 100 - yardline_100.
    direction = state.get('offense_direction', 1)
    if direction not in (-1, 1):
        raise ValueError('gridiron_bridge_offense_direction_invalid')
    placement = exact_call_placement(state, direction)
    rating_rows, rating_source = _ratings(ratings_path)
    if rating_source.get('schema') == 'gridiron-player-ratings-provenance-v1':
        if (rating_source.get('game_id') != snapshot['schedule']['game_id']
                or rating_source.get('as_of') != snapshot.get('as_of')
                or rating_source.get('roster_snapshot_sha256') != _sha(snapshot_path)
                or rating_source.get('through_week') != int(snapshot['schedule']['week']) - 1):
            raise ValueError('gridiron_bridge_player_rating_provenance_mismatch')
    rating_ids = {}
    player_profiles = {}
    for pid in ids:
        record = rating_rows.get(pid)
        if not isinstance(record, dict):
            raise ValueError('gridiron_bridge_player_rating_profile_missing:' + pid)
        ratings = dict(record.get('ratings', {}))
        role = player_roles.get(pid)
        _validate_player_ratings(pid, role, ratings, family)
        mass = record.get('physics', {}).get('mass')
        if not isinstance(mass, (int, float)) or not math.isfinite(mass) or mass <= 0:
            raise ValueError('gridiron_bridge_player_physics_missing:' + pid)
        ratings = _scrimmage_ratings(ratings, family=family, player_id=pid,
                                     quarterback_id=slots['QB'])
        player_profiles[pid] = {'ratings': ratings,
                                 'physics': ({'mass': record['physics']['mass']}
                                             if record.get('physics', {}).get('mass') else {})}
        if role in OFFENSE_PERSONNEL_POSITIONS:
            player_profiles[pid]['personnel_position'] = OFFENSE_PERSONNEL_POSITIONS[role]
        rating_ids[pid] = rating_source
    call = {'schema_version': 'gridiron.autonomous-play.v1', 'mode': 'autonomous_from_snap',
            'play_id': f"{snapshot['schedule']['game_id']}:{offense_team}:{family}:{seed}", 'seed': str(seed),
            'situation': {'quarter': state['quarter'],
                          'period_type': state.get('period_type',
                                                   'overtime' if state['quarter'] > 4 else 'regulation'),
                          'clock_seconds': state['clock'], 'down': state['down'],
                          **placement, 'offense_direction': direction,
                          'ball_lateral_yards': 160 / 6},
            'offense': {'team': offense_team, 'formation': 'singleback_11',
                        'call': {'family': family, 'concept': 'inside_zone' if family == 'run' else 'assigned',
                                 'direction': 'right', 'snap_type': 'under_center' if family == 'run' else 'shotgun'},
                        'lineup': slots},
            'defense': {'team': defense_team, 'call': {'front': 'nickel_over', 'coverage': 'cover_1', 'run_fit': 'spill_force'},
                        'lineup': dslots},
            'player_profiles': player_profiles}
    return call, {'snapshot_sha256': snapshot['snapshot_sha256'], 'snapshot_verified': snapshot['evaluation']['verified'],
                  'participation_sha256': field_hash, 'playbook_prior': prior,
                  'lineup_selection': selected, 'attribute_source': 'named_player_specific_estimated_ratings',
                  'concept_selection': selection, 'formation_selection': 'explicit_11_personnel',
                  'supported_families': list(supported_families),
                  'family_selection_after_lineup': choose_family is not None or selection == 'seeded_prior_season_team_pass_rate',
                  'player_rating_sources': rating_ids,
                  'player_rating_coverage': len(rating_ids) / len(ids)}


def executed_rpo_branch(call, result):
    """Validate the live mesh evidence, not merely the executor's family label.

    The original assigned pass call remains unchanged for replay. Only an
    observed QB-to-RB give can become a designed rushing attempt. Unresolved
    mesh plays fail closed until their own ruling is implemented.
    """
    outcome = result.get('result') or {}
    events = result.get('events') or []
    offense = call.get('offense') or {}
    assignment = ((call.get('assignments') or {}).get('offense') or {}).get('QB') or {}
    rpo = assignment.get('rpo_read')
    actual = outcome.get('actual_family')
    reads = [(i, e) for i, e in enumerate(events) if e.get('type') == 'rpo_read']
    gives = [(i, e) for i, e in enumerate(events) if e.get('type') == 'handoff'
             and e.get('kind') == 'rpo_give']
    if rpo is None and actual is None and not reads and not gives:
        return None
    if (not isinstance(rpo, dict)
            or (offense.get('call') or {}).get('family') != 'pass'
            or actual not in ('run', 'pass')):
        raise ValueError('gridiron_rpo_contract_mismatch')
    qb, rb = (offense.get('lineup') or {}).get('QB'), (offense.get('lineup') or {}).get('RB')
    defender = ((call.get('defense') or {}).get('lineup') or {}).get(rpo.get('defender_slot'))
    receives = [(i, e) for i, e in enumerate(events) if e.get('type') == 'snap_receive']
    if (not qb or not rb or qb == rb or not defender or len(receives) != 1
            or receives[0][1].get('quarterback_id') != qb or len(reads) != 1):
        raise ValueError('gridiron_rpo_mesh_evidence_missing')
    i, read = reads[0]
    if (i <= receives[0][0] or read.get('player_id') != qb or read.get('defender_id') != defender
            or read.get('choice') != ('give' if actual == 'run' else 'pass')):
        raise ValueError('gridiron_rpo_read_mismatch')
    passing_events = [(j, e) for j, e in enumerate(events)
                      if e.get('type') in ('throw', 'catch', 'interception', 'pass_interference')]
    if actual == 'run':
        original_actor = ((outcome.get('fumble') or {}).get('fumbler_id')
                          or (outcome.get('loose_ball_ruling') or {}).get('fumbler_id')
                          or outcome.get('carrier_id'))
        if (len(gives) != 1 or gives[0][0] <= i or gives[0][1].get('from') != qb
                or gives[0][1].get('to') != rb or original_actor != rb or passing_events
                or (result.get('participants') or {}).get('sackers')
                or outcome.get('event') in ('incomplete', 'sack', 'touchback')):
            raise ValueError('gridiron_rpo_give_evidence_mismatch')
    elif gives or any(j <= i for j, _ in passing_events):
        raise ValueError('gridiron_rpo_pass_evidence_mismatch')
    return actual


def _validate_result(call, result):
    if result.get('schema_version') != 'gridiron.autonomous-result.v1' or result.get('status') != 'complete':
        raise ValueError(_execution_failure_message('gridiron_play_incomplete', call, result, 'play'))
    if not result.get('diagnostics', {}).get('reconciliation', {}).get('ok'):
        raise ValueError('gridiron_reconciliation_failed')
    payload = result.get('result') or {}
    if 'backward_pass' in payload:
        _validate_backward_pass_result(call, result)
    executed_rpo_branch(call, result)
    if result['diagnostics'].get('outcome_inputs') != [] or result.get('seed') != str(call['seed']):
        raise ValueError('gridiron_outcome_or_seed_mismatch')
    expected = set(call['offense']['lineup'].values()) | set(call['defense']['lineup'].values())
    recorded = [p['id'] for p in result['trajectory']['roster']]
    if len(recorded) != 22 or set(recorded) != expected:
        raise ValueError('gridiron_result_roster_mismatch')
    if (result['call']['offense'] != call['offense']['team'] or result['call']['defense'] != call['defense']['team']
            or result['call']['concept'] != call['offense']['call']['concept']):
        raise ValueError('gridiron_result_call_mismatch')
    return result


def _validate_backward_pass_result(call, result):
    """Validate the observed live backward-pass resolution before game mapping."""
    payload = result.get('result') or {}
    fact = payload.get('backward_pass')
    events = result.get('events') or []
    releases = [event for event in events if event.get('type') == 'pitch_release']
    if not isinstance(fact, dict) or len(releases) != 1:
        raise ValueError('gridiron_backward_pass_release_evidence_invalid')
    release = releases[0]
    direction = call['situation']['offense_direction']
    if (release.get('from') != fact.get('passer_id') or not isinstance(release.get('release'), dict)
            or not isinstance(release.get('aim'), dict)
            or (release['aim'].get('x', 0) - release['release'].get('x', 0)) * direction >= 0):
        raise ValueError('gridiron_backward_pass_direction_or_passer_invalid')
    recovery, boundary = fact.get('recovery'), fact.get('boundary')
    if (recovery is None) == (boundary is None):
        raise ValueError('gridiron_backward_pass_must_resolve_once')
    if recovery is not None:
        if not isinstance(recovery, dict):
            raise ValueError('gridiron_backward_pass_recovery_actor_invalid')
        row = next((event for event in events if event.get('type') in
                    ('pitch_acquisition', 'backward_pass_recovery')
                    and (event.get('player_id') or event.get('recoverer_id')) == recovery['player_id']), None)
        if row is None:
            raise ValueError('gridiron_backward_pass_recovery_event_missing')
        recovery_team = recovery.get('team')
        if recovery_team not in ('O', 'D'):
            raise ValueError('gridiron_backward_pass_recovery_team_invalid')
        final_carrier = payload.get('carrier_id')
        final_team = recovery_team
        if final_carrier != recovery.get('player_id'):
            # A later fumble may change the carrier and possession after the
            # pitch itself was legally acquired. Validate that second event
            # against the final carrier instead of conflating the two actors.
            fumble = payload.get('fumble') or {}
            if (fumble.get('fumbler_id') != recovery.get('player_id')
                    or fumble.get('recoverer_id') != final_carrier
                    or fumble.get('recovery_side') not in ('O', 'D')):
                raise ValueError('gridiron_backward_pass_recovery_actor_invalid')
            final_team = fumble['recovery_side']
            if payload.get('turnover') is not (final_team != recovery_team):
                raise ValueError('gridiron_backward_pass_followup_fumble_turnover_mismatch')
        expected_team = call['offense']['team'] if final_team == 'O' else call['defense']['team']
        if result['result'].get('possession_team') != expected_team:
            raise ValueError('gridiron_backward_pass_possession_mismatch')
    else:
        rows = [event for event in events if event.get('type') == 'backward_pass_boundary_ruling']
        if len(rows) != 1 or rows[0].get('reason') != boundary.get('reason'):
            raise ValueError('gridiron_backward_pass_boundary_evidence_invalid')


def _validate_special_teams_result(call, result):
    if (result.get('schema_version') != 'gridiron.autonomous-special-teams.v1'
            or result.get('status') != 'complete' or result.get('kind') != call.get('kind')
            or result.get('seed') != str(call.get('seed'))):
        raise ValueError(_execution_failure_message(
            'gridiron_special_teams_incomplete', call, result, 'special_teams'))
    if result.get('diagnostics', {}).get('outcome_inputs') != []:
        raise ValueError('gridiron_special_teams_outcome_input_detected')
    if (result['diagnostics'].get('assignments_executed') != 22
            or result['diagnostics'].get('expected_assignments') != 22):
        raise ValueError('gridiron_special_teams_assignment_count_mismatch')
    expected = {call['lineups']['kicking']['punter' if call['kind'] == 'punt' else 'kicker'],
                *call['lineups']['kicking']['coverage'], call['lineups']['receiving']['returner'],
                *call['lineups']['receiving']['blockers']}
    roster = result.get('trajectory', {}).get('roster', [])
    if len(roster) != 22 or {row.get('id') for row in roster} != expected:
        raise ValueError('gridiron_special_teams_roster_mismatch')
    assigned = {event.get('player_id') for event in result.get('events', [])
                if event.get('type') == 'assignment_executed'}
    if assigned != expected:
        raise ValueError('gridiron_special_teams_assignments_missing')
    events = result.get('events', [])
    if not events or events[-1].get('type') != 'whistle':
        raise ValueError('gridiron_special_teams_whistle_missing')
    trajectory = result.get('trajectory', {})
    frames, stride = trajectory.get('frames'), trajectory.get('stride')
    if (not isinstance(frames, list) or not frames or type(stride) is not int
            or any(not isinstance(frame, list) or len(frame) != stride
                   or any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in frame)
                   for frame in frames)):
        raise ValueError('gridiron_special_teams_trajectory_invalid')
    expected_results = (('made', 'missed', 'blocked') if call.get('kind') == 'field_goal'
                        else ('return', 'touchback', 'muff', 'downed', 'fair_catch', 'out_of_bounds'))
    if call.get('kind') == 'kickoff':
        expected_results += ('short_of_landing_zone', 'kicking_team_recovery')
    facts = result.get('result', {})
    if facts.get('result') not in expected_results:
        raise ValueError('gridiron_special_teams_result_classification_invalid')
    contact = facts.get('kick_contact')
    if call.get('kind') == 'kickoff' and (contact is not None or
            facts['result'] in ('short_of_landing_zone', 'kicking_team_recovery')):
        if not isinstance(contact, dict):
            raise ValueError('gridiron_kick_contact_missing')
        first = contact.get('first')
        x = None if first is None else first.get('at', {}).get('x')
        if first is not None and (type(x) not in (int, float) or not math.isfinite(x)):
            raise ValueError('gridiron_kick_first_contact_invalid')
        landed = x is not None and 80 <= x < 100
        if contact.get('landing_zone_touched') is not landed:
            raise ValueError('gridiron_kick_landing_zone_evidence_mismatch')
        if facts['result'] == 'touchback' or facts.get('touchback'):
            expected_restart = 20 if landed or facts['kick_spot_yardline_100'] == 50 else 35
            if facts.get('receiving_restart_yardline_100') != expected_restart:
                raise ValueError('gridiron_kick_touchback_restart_mismatch')
        if facts['result'] == 'short_of_landing_zone' and (x is None or x >= 80):
            raise ValueError('gridiron_short_landing_evidence_mismatch')
        if facts['result'] == 'kicking_team_recovery' and (
                not landed or contact.get('last_player_touch_team') != 'K' or
                facts.get('possession_after') != 'kicking_team' or not facts.get('recoverer_id')):
            raise ValueError('gridiron_kicking_team_recovery_evidence_mismatch')
        if facts['result'] == 'out_of_bounds':
            cause = ('receiving_team_last_touched' if contact.get('last_player_touch_team') == 'R'
                     else 'kicking_team_out_of_bounds')
            if facts.get('kickoff_oob_cause') != cause:
                raise ValueError('gridiron_kick_oob_last_touch_mismatch')
    return result


def _execution_failure_message(prefix, call, result, operation):
    """Preserve a replayable input and compact terminal state on rejected runs."""
    trajectory = result.get('trajectory') or {}
    roster = trajectory.get('roster') or []
    frames = trajectory.get('frames') or []
    stride = trajectory.get('stride')
    last_frame = frames[-1] if frames else None
    players = []
    ball = None
    if (isinstance(last_frame, (list, tuple)) and isinstance(stride, int)
            and stride == len(roster) * 6 + 6 and len(last_frame) == stride):
        for index, player in enumerate(roster):
            offset = index * 6
            players.append({
                'player_id': player.get('id'), 'team': player.get('team'),
                'role': player.get('roleKey') or player.get('slot'),
                'x_yards': last_frame[offset], 'y_yards': last_frame[offset + 1],
                'height': last_frame[offset + 2], 'speed_yards_per_second': last_frame[offset + 3],
                'pose': last_frame[offset + 4], 'has_ball': bool(last_frame[offset + 5]),
            })
        offset = len(roster) * 6
        ball = {'x_yards': last_frame[offset], 'y_yards': last_frame[offset + 1],
                'height': last_frame[offset + 2]}
    if not players and isinstance(result.get('diagnostics'), dict):
        players = result['diagnostics'].get('player_execution', [])
    events = result.get('events') or []
    state_events = [event for event in events if event.get('type') in {
        'snap', 'snap_receive', 'throw', 'catch', 'interception', 'fumble', 'fumble_recovery',
        'muff', 'kick_recovery', 'loose_ball_recovery_attempt', 'tackle', 'return_tackle',
        'engage', 'engagement', 'disengage', 'decision', 'whistle', 'simulation_failure',
    }]
    diagnostic = {
        'operation': operation,
        'call': call,
        'failure': result.get('failure'),
        'result_status': result.get('status'),
        'seed': result.get('seed'),
        'carrier_id': result.get('carrier_id'),
        'ball_state': ball,
        'players_at_timeout': players,
        'recent_state_events': state_events[-30:],
        'last_transition': state_events[-1] if state_events else None,
        'event_count': len(events),
        'elapsed_seconds': (events[-1].get('t') if events else None),
        'failure_state': (result.get('diagnostics') or {}).get('failure_state'),
        'diagnostics': result.get('diagnostics'),
    }
    return prefix + ':' + str(result.get('failure')) + '; replay_diagnostic=' + json.dumps(
        diagnostic, sort_keys=True, separators=(',', ':'), allow_nan=False)


class GridironSession:
    """One persistent, sequential engine process for many independent plays."""

    def __init__(self, engine_root, player_evaluation_mode=None, *, exact_legal_placement=False,
                 unified=False, unified_engine_commit=None, ordinary_exact_placement=False,
                 research_commits=()):
        if player_evaluation_mode not in (None, 'legacy_sequential', 'shared_snapshot'):
            raise ValueError('gridiron_player_evaluation_mode_unsupported')
        self.player_evaluation_mode = player_evaluation_mode
        self.unified = unified
        if unified:
            if not exact_legal_placement:
                raise ValueError('gridiron_unified_requires_exact_placement')
            if ordinary_exact_placement:
                raise ValueError('gridiron_unified_forbids_ordinary_exact_placement')
            if research_commits:
                raise ValueError('gridiron_unified_forbids_research_commits')
            self.commit = _check_unified_engine(engine_root, unified_engine_commit)
        else:
            if unified_engine_commit is not None:
                raise ValueError('gridiron_unified_commit_without_unified')
            self.commit = _check_engine(engine_root, exact_legal_placement=exact_legal_placement,
                                        ordinary_exact_placement=ordinary_exact_placement,
                                        research_commits=tuple(research_commits))
        self.proc = subprocess.Popen(['node', str(Path(engine_root) / 'engine/autonomous/slc-server.js')],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.next_id = 0

    def request(self, op, **kwargs):
        self.next_id += 1
        request = {'id': self.next_id, 'op': op, **kwargs}
        try:
            self.proc.stdin.write(json.dumps(request, separators=(',', ':')) + '\n')
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
        except (BrokenPipeError, OSError) as exc:
            raise ValueError('gridiron_server_failed') from exc
        if not line:
            raise ValueError('gridiron_server_closed')
        response = json.loads(line)
        if response.get('id') != self.next_id:
            raise ValueError('gridiron_server_response_id_mismatch')
        if not response.get('ok'):
            raise ValueError('gridiron_executor_failed:' + str(response.get('error')))
        return response

    def play(self, call):
        # Validate the football facts at the existing result boundary. A
        # playbook marker is not itself evidence of an unsupported ruling.
        # Engine revision checks and _validate_result still fail closed.
        if call.get('offense', {}).get('call', {}).get('family') == 'run' and 'assignments' not in call:
            direction = call['offense']['call']['direction']
            coverage = EXAMPLE_ASSIGNMENT_COVERAGE.get(call.get('defense',{}).get('call',{}).get('coverage')) if self.unified else None
            call['assignments'] = self.request('example_run_assignments', direction=direction,
                **({'coverage':coverage} if coverage else {}))['value']
        elif call.get('offense', {}).get('call', {}).get('concept') == 'assigned' and 'assignments' not in call:
            coverage = call.get('defense', {}).get('call', {}).get('coverage')
            assignment_coverage = EXAMPLE_ASSIGNMENT_COVERAGE.get(coverage)
            if assignment_coverage is None:
                raise ValueError('gridiron_bridge_example_assignment_coverage_unsupported:' + str(coverage))
            call['assignments'] = self.request(
                'example_assignments', concept='slant_flat', coverage=assignment_coverage,
                direction=call['offense']['call']['direction'])['value']
        _validate_coverage_assignments(call)
        mode = getattr(self, 'player_evaluation_mode', None)
        if mode is not None:
            call['player_evaluation_mode'] = mode
        if self.unified and call.get('research_playbook_version') is None:
            call['research_playbook_version'] = 'playbook-lab-v1'
        start = time.monotonic()
        unified = getattr(self, 'unified', False)
        response = self.request('play', call=call, **({'executor': 'unified'} if unified else {}))
        result = _validate_result(call, response['value'])
        configuration = _check_unified_configuration(result) if unified else None
        if mode is not None and result.get('diagnostics', {}).get('player_evaluation_mode') != mode:
            raise ValueError('gridiron_player_evaluation_mode_mismatch')
        return result, {'engine_commit': self.commit,
                **({'engine_configuration': configuration} if configuration else {}),
                'elapsed_wall_seconds': time.monotonic() - start, 'engine_ms': response['engine_ms']}

    def special_teams(self, call):
        mode = getattr(self, 'player_evaluation_mode', None)
        if mode is not None:
            call['player_evaluation_mode'] = mode
        start = time.monotonic()
        response = self.request('special_teams', call=call)
        result = _validate_special_teams_result(call, response['value'])
        if mode is not None and result.get('diagnostics', {}).get('player_evaluation_mode') != mode:
            raise ValueError('gridiron_player_evaluation_mode_mismatch')
        return result, {'engine_commit': self.commit,
                'elapsed_wall_seconds': time.monotonic() - start, 'engine_ms': response['engine_ms']}

    def close(self):
        if self.proc.stdin:
            self.proc.stdin.close()
        if self.proc.stdout:
            self.proc.stdout.close()
        self.proc.wait(timeout=10)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def run(engine_root, call):
    with GridironSession(engine_root) as session:
        return session.play(call)


def reduce_result(call, result, state):
    """Map supported live events to the SLC reducer and player stats at whistle."""
    direction = call['situation'].get('offense_direction')
    expected_direction = state.get('offense_direction', 1)
    expected_los = state['yl'] if direction == -1 else 100 - state['yl']
    if (direction not in (-1, 1) or direction != expected_direction
            or call['situation']['yardline_100'] != expected_los):
        raise ValueError('gridiron_coordinate_contract_mismatch')
    if any(call['situation'][key] != state[other] for key, other in
           (('quarter', 'quarter'), ('clock_seconds', 'clock'), ('down', 'down'), ('yards_to_go', 'togo'))):
        raise ValueError('gridiron_situation_contract_mismatch')
    if (call['offense']['team'], call['defense']['team']) != (state['offense'], state['defense']):
        raise ValueError('gridiron_team_contract_mismatch')
    outcome = result['result']
    if any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in
           (outcome['yards_gained'], outcome['final_ball_spot']['x_yards'], outcome['elapsed_seconds'])) or outcome['elapsed_seconds'] <= 0:
        raise ValueError('gridiron_nonfinite_or_invalid_result')
    if not outcome['turnover'] and outcome['possession_team'] != call['offense']['team']:
        raise ValueError('gridiron_possession_mismatch')
    expected_final_x = call['situation']['yardline_100'] + direction * outcome['yards_gained']
    if abs(outcome['final_ball_spot']['x_yards'] - expected_final_x) > 0.003:
        raise ValueError('gridiron_final_spot_mismatch')
    events = result['events']
    if any(e['type'] in ('fumble', 'safety') for e in events):
        raise ValueError('gridiron_fumble_or_safety_unsupported')
    thrown = next((e for e in events if e['type'] == 'throw'), None)
    caught = next((e for e in events if e['type'] == 'catch'), None)
    interception = next((e for e in events if e['type'] == 'interception'), None)
    reason = outcome['event']
    if outcome['turnover']:
        if not interception or outcome['possession_team'] != call['defense']['team']:
            raise ValueError('gridiron_turnover_unsupported')
        event = 'interception'
    elif reason == 'incomplete':
        event = 'pass_incomplete'
    elif reason == 'sack':
        event = 'sack'
    elif call['offense']['call']['family'] == 'run':
        event = 'run'
    elif not thrown and outcome['carrier_id'] == call['offense']['lineup']['QB']:
        event = 'run'
    elif caught:
        event = 'pass_complete'
    else:
        raise ValueError('gridiron_result_classification_unsupported:' + str(reason))
    if reason not in ('tackle', 'out_of_bounds', 'incomplete', 'sack', 'touchdown', 'interception'):
        raise ValueError('gridiron_terminal_unsupported:' + str(reason))
    if outcome['is_touchdown'] and outcome['turnover']:
        raise ValueError('gridiron_defensive_touchdown_unsupported')
    gain = math.floor(outcome['yards_gained'])
    yards = gain if event in ('run', 'pass_complete', 'sack') else 0
    yards = min(state['yl'], max(state['yl'] - 100, yards))
    spot = 100 - state['yl'] + gain if event == 'interception' else None
    if spot is not None and not 1 <= spot <= 99:
        raise ValueError('gridiron_turnover_spot_unsupported')
    elapsed = math.ceil(outcome['elapsed_seconds'])
    if elapsed >= state['clock'] or (state['quarter'] in (2, 4) and state['clock'] > 120 >= state['clock'] - elapsed):
        raise ValueError('gridiron_clock_boundary_unsupported')
    after, terminal, flags = reducer.apply_play(state, event, yards, spot)
    if flags['safety']:
        raise ValueError('gridiron_safety_unsupported')
    if bool(flags['touchdown']) != bool(outcome['is_touchdown']):
        raise ValueError('gridiron_touchdown_disagreement')
    qb = call['offense']['lineup']['QB']
    offense_ids = set(call['offense']['lineup'].values())
    if event == 'run' and outcome['carrier_id'] not in offense_ids:
        raise ValueError('gridiron_rusher_not_on_offense')
    if caught and caught.get('player_id') not in offense_ids:
        raise ValueError('gridiron_receiver_not_on_offense')
    participants = {'passer_id': None if event == 'run' else qb,
                    'rusher_id': outcome['carrier_id'] if event == 'run' else None,
                    'receiver_id': caught.get('player_id') if caught else (thrown.get('target_id') if thrown else None),
                    'attribution': 'gridiron_autonomous'}
    play = {'event_type': event, 'state_before': {'yardline_100': state['yl']},
            'participants': participants, 'outcome': {'yards_gained': yards, **flags}}
    return {'play': play, 'state_at_whistle': after, 'terminal': terminal,
            'clock_at_whistle': state['clock'] - elapsed,
            'player_statistics': game_stats.player_lines([{'plays': [play]}]),
            'clock_scope': 'live_ball_only; next_snap_not_modelled'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('snapshot', 'participation', 'participation-sha256', 'playbook', 'manifest', 'engine', 'out'):
        parser.add_argument('--' + option, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--family', choices=('run', 'pass', 'prior'), default='prior')
    parser.add_argument('--state', required=True, help='JSON file containing the pre-snap SLC state')
    args = parser.parse_args()
    state = json.loads(Path(args.state).read_text())
    call, provenance = build_call(args.snapshot, args.participation, args.participation_sha256,
                                  args.playbook, args.manifest, seed=args.seed, family=args.family, state=state)
    result, timing = run(args.engine, call)
    output = {'schema_version': 'slc.gridiron-single-play.v1', 'call': call, 'provenance': provenance,
              'gridiron_result': result, 'slc_reduction': reduce_result(call, result, state), 'timing': timing}
    destination = Path(args.out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(output, separators=(',', ':')), encoding='utf-8')
    print(f'record {destination} sha256 {_sha(destination)}')


if __name__ == '__main__':
    main()
