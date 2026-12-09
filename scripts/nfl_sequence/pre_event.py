"""Participants chosen before the play's outcome is drawn (SLC v1, research, not adopted).

After the play-call layer picks the intent (run or dropback), this module picks who carries the ball or who is the target. The
choice depends on the pregame roster and usage shares only, and it is made before the outcome row is drawn. The outcome then
determines what happens to the chosen player (a completion, an incompletion, a sack, a rush), and the player is not re-chosen
after the outcome.

When the player-outcome adapter is enabled, the selected participant reweights eligible event and result rows before the game-state
transition. With that adapter off, the historical row is sampled without player-specific outcome weights.

Every draw is seeded from the snapshot hash, the game seed and the decision index, so a replay with the same inputs is identical.
"""
import hashlib
import random

PASS_EVENTS = ('pass_complete', 'pass_incomplete', 'interception', 'sack')
TARGET_EVENTS = ('pass_complete', 'pass_incomplete', 'interception')  # a sack has no target


def _draw(seed_text):
    return random.Random(int.from_bytes(hashlib.sha256(seed_text.encode()).digest()[:8], 'big'))


# decision category B (rusher role) to the positions that carry the ball: a WR or TE can run an end-around or a reverse
CARRY_ROLE_POSITIONS = {'RB': ('RB',), 'QB': ('QB',), 'WR_TE': ('WR', 'TE')}
# the plays a roster position does not usually make, measured on 2024 and 2025 pass plays (sacks excluded): a non-QB threw
# 63 of 35,293 passes, and a QB was the target on 17 of 33,802
TRICK_PASSER_RATE = 63 / 35293
QB_RECEIVER_RATE = 17 / 33802


def _passer(players, team, draw, trick_rate, injury_report=None):
    """The starting or next eligible QB, or a rostered back or receiver who throws at the trick rate."""
    if injury_report is None:
        starter = _qb1(players, team)
    else:
        eligible_qbs = sorted((p for p in players if p['pos_abb'] == 'QB'),
                              key=lambda p: (p['pos_rank'], p['gsis_id']))
        if not eligible_qbs:
            raise ValueError(f'pregame snapshot has no available quarterback for {team}')
        starter = eligible_qbs[0]
    if draw.random() >= trick_rate:
        return starter
    throwers = sorted((p for p in players if p['pos_abb'] in ('RB', 'WR', 'TE')), key=lambda p: (p['pos_rank'], p['gsis_id']))
    if not throwers:
        return starter
    return draw.choices(throwers, weights=[1 / p['pos_rank'] for p in throwers], k=1)[0]

def _qb1(players, team):
    starters = [p for p in players if p['pos_abb'] == 'QB' and p['pos_rank'] == 1]
    if len(starters) != 1:
        raise ValueError(f'pregame snapshot must have exactly one QB1 for {team}')
    return starters[0]


def _by_usage(players, usage, team, label, draw):
    shares = usage['shares']
    positions = [pos for pos, share in shares.items() if share > 0 and any(p['pos_abb'] == pos for p in players)]
    if not positions:
        raise ValueError(f'pregame snapshot has no eligible {label} positions for {team}')
    position = draw.choices(positions, weights=[shares[pos] for pos in positions], k=1)[0]
    eligible = sorted((p for p in players if p['pos_abb'] == position), key=lambda p: (p['pos_rank'], p['gsis_id']))
    return draw.choices(eligible, weights=[1 / p['pos_rank'] for p in eligible], k=1)[0]


def player_shares_positions(role):
    import player_shares as ps
    return ps.TARGET_POSITIONS if role == 'receive' else ps.CARRY_POSITIONS


def _run_eligible_players(players):
    """Keep the active QB1 in the designed-run pool; rostered backup QBs need an entry mechanism."""
    quarterbacks = sorted((p for p in players if p['pos_abb'] == 'QB'),
                          key=lambda p: (p['pos_rank'], p['gsis_id']))
    qb1_id = None
    if quarterbacks:
        best_rank = min(p['pos_rank'] for p in quarterbacks)
        leaders = [p for p in quarterbacks if p['pos_rank'] == best_rank]
        if len(leaders) != 1:
            raise ValueError('pregame snapshot must have exactly one active QB1 for run participation')
        qb1_id = leaders[0]['gsis_id']
    return [p for p in players if p['pos_abb'] != 'QB' or p['gsis_id'] == qb1_id]


def combine_role_priors(decision_prior, target_role_prior, available_roles):
    """Combine the two category-A priors by normalized geometric mean over roster-available roles."""
    roles = sorted(set(decision_prior) & set(target_role_prior) & set(available_roles))
    weights = {role: (max(0.0, decision_prior[role]) * max(0.0, target_role_prior[role])) ** 0.5
               for role in roles}
    total = sum(weights.values())
    if not roles:
        return {}
    if total <= 0:
        return {role: 1.0 / len(roles) for role in roles}
    return {role: weight / total for role, weight in weights.items()}


def _by_player_share(players, table, team, role, positions, draw):
    """A rostered player in the given positions, drawn in proportion to his prior-season share (the adapter)."""
    import player_shares as ps
    candidates = ps.eligible(players, positions)
    if not candidates:
        raise ValueError(f'pregame snapshot has no eligible {role} players for {team}')
    weights = [ps.weight(table, team, p['gsis_id'], 'receive' if role == 'receive' else 'carry') for p in candidates]
    return draw.choices(candidates, weights=weights, k=1)[0]


def lineup_filter(candidates, on_field, available_players, roster_players):
    """The candidates the skill lineup allows. A skill player is allowed only on the field. The starting QB and any player
    with no skill row are always allowed. The test is per player: depth charts list some returners as separate KR or PR
    rows, and a KR or PR row must not exempt a player who has a WR, TE or RB row."""
    import participation_field
    starter = participation_field.starter_qb(available_players)
    skill_players = {p['gsis_id'] for p in roster_players if p['pos_abb'] in participation_field.SKILL}
    return [p for p in candidates
            if p['gsis_id'] in on_field or p['gsis_id'] == starter
            or p['gsis_id'] not in skill_players and p['pos_abb'] not in participation_field.SKILL
            and p['pos_abb'] != 'QB']


def choose(snapshot, side, intent, seed, index, formation_priors=None, state=None, player_shares=None, defense_priors=None,
           role_table=None, decision_table=None, trick_passer_rate=TRICK_PASSER_RATE, qb_receiver_rate=QB_RECEIVER_RATE,
           share_table=None, playbook_table=None, share_cache=None, qb_decision_table=None,
           scramble_backoff_enabled=False, qb_receiver_package=False, qb_run_role_style_enabled=False, pbv1=None, seed_root=None,
           field=None, lineup_state=None, prepared=None):
    """{'passer': ..., 'receiver': ...} for a dropback, {'rusher': ...} for a run, None otherwise. Chosen before the outcome.

    With formation priors and the situation, also the formation and personnel grouping, from the historical shares.
    With `pbv1` (research flag, a pbv1_package.Draws), the personnel label is the PBV1 package when it can be drawn; the
    formation draw above is unchanged. With both `pbv1` and `field`, the package sets the lineup grouping, so runners and
    receivers are selected only from players on that PBV1-defined lineup. If a package cannot be drawn, the participation
    field draws its usual grouping.
    With `field` (research flag, a participation_field.Field) and this side's `lineup_state`, the skill lineup advances one
    snap before any player is chosen: the grouping is drawn from the previous snap's, and the runner, receiver and trick
    thrower come only from the RB, FB, TE and WR on the field. The starting QB is the passer and is not in the lineup; a
    second QB is on the field only in a grouping that has one (a -QB2 code), and only then can carry or catch. The
    game's share population stays the full eligible roster, so the Dirichlet shares are the same draw as with the flag off.
    The personnel label is the lineup's grouping (RB and FB together, then TE). A table with call-conditioned transitions
    (schema v4) draws the grouping given this play's run or dropback call, so heavy groupings go with runs unless PBV1
    supplies the grouping."""
    if intent not in ('run', 'dropback'):
        return None
    roster = snapshot['rosters'][side]
    team, players = roster['team'], roster['players']
    import share_distributions
    available_players = share_distributions.eligible_players(players, roster.get('injury_report'))
    observed = snapshot['model_reference']['observed_reference']
    # v1 keys the draws on the snapshot hash (legacy). v2 passes seed_root, keyed on stable inputs only.
    root = snapshot['snapshot_sha256'] if seed_root is None else seed_root
    base = f"{root}:{seed}:{index}"
    chosen = {'side': side, 'team': team}
    pbv1_package = None
    if prepared is None and pbv1 is not None and state is not None:  # call-first order: the package given the call
        pbv1_package = pbv1.draw(intent, state['down'], state['togo'], state['yl'], f'{base}:pbv1')
    if prepared is not None and 'lineup' in prepared:  # advanced before the call, by prepare()
        chosen['lineup'] = prepared['lineup']
        on_field = set(prepared['lineup']['on_field'])
    elif field is not None:
        on_field = _advance_lineup(field, lineup_state, team, available_players, state, base, chosen, intent,
                                   group_override=pbv1_package)
    else:
        on_field = None

    def on(candidates):  # the flag-off path returns the list unchanged
        if on_field is None:
            return candidates
        return lineup_filter(candidates, on_field, available_players, players)
    if share_table is not None:
        chosen['participant_share_model'] = 'dirichlet_multinomial'
    elif player_shares is not None:
        chosen['participant_share_model'] = 'fixed_player_share'
    elif player_shares is None:
        chosen['participant_share_model'] = 'position_usage'
    labels = None
    if decision_table is not None and state is not None:  # decision model categories A to N, drawn before the outcome
        import decision_layer
        label_only = None
        if role_table is not None and intent == 'dropback':
            label_only = tuple(category for category in decision_layer.PASS_CATS + decision_layer.ALIGN_CATS
                               if category != 'A')
        labels = decision_layer.draw(decision_table, team, state['down'], state['togo'], state['yl'], intent,
                                     f'{base}:labels', only=label_only)
        if role_table is not None and intent == 'dropback':
            import target_roles
            decision_distribution = decision_layer.distribution(
                decision_table, team, decision_layer.cell_of(state['down'], state['togo'], state['yl']), 'A')
            target_distribution = target_roles.distribution(
                role_table, team, state['down'], state['togo'], state['yl'])
            present = {target_roles.role_of(p['pos_abb']) for p in available_players
                       if p['pos_abb'] in player_shares_positions('receive')}
            roles = combine_role_priors(decision_distribution, target_distribution, present | {'Other'})
            if roles:
                role_draw = _draw(f'{base}:combined-target-role')
                selected_role = role_draw.choices(sorted(roles), weights=[roles[r] for r in sorted(roles)], k=1)[0]
                labels = dict(labels or {})
                labels['A'] = selected_role
                chosen['target_role'] = selected_role
                chosen['target_role_prior_used'] = True
                chosen['target_role_prior_combined'] = True
        if playbook_table is not None and labels is not None:  # the playbook's pass depth, location and run gap, where it has a prior
            book = decision_layer.draw(playbook_table, team, state['down'], state['togo'], state['yl'], intent,
                                       f'{base}:playbook', only=('D', 'E', 'C'))
            fallback = []
            used = []
            for cat in book:  # the categories this intent takes; a category the playbook has no prior for keeps the decision label
                if book[cat] is not None:
                    labels[cat] = book[cat]
                    used.append(cat)
                else:
                    fallback.append(cat)
            chosen['playbook_used'] = used
            if fallback:
                chosen['playbook_fallback'] = fallback
        if (intent == 'run' and labels is not None and labels.get('B') is not None
                and qb_decision_table is not None and qb_run_role_style_enabled and state is not None):
            import decision_layer
            import qb_decisions
            active_qbs = [p for p in _run_eligible_players(available_players) if p['pos_abb'] == 'QB']
            if len(active_qbs) == 1:
                role_probabilities = decision_layer.distribution(
                    decision_table, team,
                    decision_layer.cell_of(state['down'], state['togo'], state['yl']), 'B')
                role, style = qb_decisions.adjust_qb_run_role(
                    qb_decision_table, team, active_qbs[0]['gsis_id'], state['down'], state['togo'], state['yl'],
                    role_probabilities, f'{base}:qb-run-role-style')
                if style is not None:
                    chosen['qb_run_role_style'] = style
                if role is not None:
                    labels = dict(labels)
                    labels['B'] = role
        chosen['labels'] = labels
    if intent == 'dropback':
        qbd_players = on(available_players)
        if qb_decision_table is not None:
            eligible_qbs = sorted((p for p in qbd_players if p['pos_abb'] == 'QB'),
                                  key=lambda p: (p['pos_rank'], p['gsis_id']))
            if not eligible_qbs:
                raise ValueError(f'pregame snapshot has no available quarterback for {team}')
            chosen['passer'] = eligible_qbs[0]
            trick = _draw(f'{base}:passer:trick')
            if trick.random() < trick_passer_rate:
                throwers = sorted((p for p in qbd_players if p['pos_abb'] in ('RB', 'WR', 'TE')),
                                  key=lambda p: (p['pos_rank'], p['gsis_id']))
                if throwers:
                    chosen['passer'] = trick.choices(throwers, weights=[1 / p['pos_rank'] for p in throwers], k=1)[0]
        else:
            chosen['passer'] = _passer(qbd_players, team, _draw(f'{base}:passer:trick'), trick_passer_rate,
                                       injury_report=roster.get('injury_report'))
        if qb_decision_table is not None and chosen['passer']['pos_abb'] == 'QB' and state is not None:
            import qb_decisions
            available_roles = {qb_decisions.target_role(p['pos_abb']) for p in qbd_players
                               if p['pos_abb'] in player_shares_positions('receive')}
            qb_decision = qb_decisions.draw(
                qb_decision_table, team, chosen['passer']['gsis_id'], state['down'], state['togo'], state['yl'],
                available_roles, f'{base}:qb-decision', allow_scramble_backoff=scramble_backoff_enabled)
            chosen['qb_decision'] = qb_decision
            if qb_decision['action'] == 'scramble':
                chosen['rusher'] = chosen['passer']
                chosen['labels'] = None  # passing labels do not describe the QB's scramble decision
            else:
                labels = dict(labels or {})
                labels['A'] = qb_decision['target_role']
                chosen['labels'] = labels
                chosen['target_role'] = qb_decision['target_role']
        receivers = [p for p in qbd_players if p['gsis_id'] != chosen['passer']['gsis_id']]
        if chosen.get('qb_decision', {}).get('action') == 'scramble':
            pass  # the selected QB is the runner; a target is not assigned to a scramble
        else:
            eligible_qbs = sorted((p for p in qbd_players if p['pos_abb'] == 'QB'),
                                  key=lambda p: (p['pos_rank'], p['gsis_id']))
            if chosen['passer']['pos_abb'] == 'QB':
                # A backup QB may line up as a receiver only when the snapshot declares that package.
                qb_trick_targets = ([p for p in eligible_qbs if p['gsis_id'] != chosen['passer']['gsis_id']]
                                    if qb_receiver_package else [])
            else:
                qb_trick_targets = eligible_qbs[:1]
            if qb_trick_targets and _draw(f'{base}:receiver:qb').random() < qb_receiver_rate:
                chosen['receiver'] = qb_trick_targets[0]  # QB receiving is limited to active QB1 on a modeled trick pass
                if chosen.get('qb_decision') is not None:
                    chosen['qb_decision']['target_role'] = 'Other'
                    chosen['target_role'] = 'Other'
                    chosen['labels']['A'] = 'Other'
            elif player_shares is None and share_table is None:
                role = (chosen.get('qb_decision') or {}).get('target_role')
                if role in ('RB', 'WR', 'TE'):
                    eligible = sorted((p for p in receivers if p['pos_abb'] == role),
                                      key=lambda p: (p['pos_rank'], p['gsis_id']))
                    if not eligible:
                        raise ValueError(f'QB decision selected unavailable target role {role} for {team}')
                    chosen['receiver'] = _draw(f'{base}:receiver:qb-role').choices(
                        eligible, weights=[1 / p['pos_rank'] for p in eligible], k=1)[0]
                else:
                    chosen['receiver'] = _by_usage(receivers, observed['receiver_position_usage'], team, 'receiver',
                                                   _draw(f'{base}:receiver:position'))
            else:  # the adapter: rostered receivers in proportion to their prior-season target shares
                positions = player_shares_positions('receive')
                if labels is not None and labels.get('A') is not None:  # decision category A, including the QB-specific role
                    role = labels['A']
                    chosen['target_role'] = role
                    present = {p['pos_abb'] for p in receivers}
                    if role in ('RB', 'WR', 'TE') and role in present:
                        positions = (role,)
                elif role_table is not None and state is not None:  # the team target-role model when no decision label exists
                    import target_roles
                    present = {p['pos_abb'] for p in receivers if p['pos_abb'] in ('RB', 'WR', 'TE')}
                    role = target_roles.draw(role_table, team, state['down'], state['togo'], state['yl'], f'{base}:role',
                                             available=present | {'Other'})
                    chosen['target_role'] = role
                    chosen['target_role_prior_used'] = True
                    if role in ('RB', 'WR', 'TE'):
                        positions = (role,)
                if share_table is not None:  # the game's Dirichlet target shares over the eligible players, then this play's draw
                    import share_distributions
                    # A trick passer can also be an eligible receiver: keep the game population fixed and exclude
                    # the current passer only from this play's candidate list.
                    population = share_distributions.eligible_players(
                        [p for p in available_players if p['pos_abb'] in player_shares_positions('receive')],
                        roster.get('injury_report'))
                    expected_population_ids = tuple(sorted(
                        p['gsis_id'] for p in available_players
                        if p['pos_abb'] in player_shares_positions('receive')))
                    population_ids = tuple(sorted(p['gsis_id'] for p in population))
                    if population_ids != expected_population_ids:
                        raise AssertionError(f'receive share population for {team} differs from the full eligible roster')
                    receiver_ids = {p['gsis_id'] for p in receivers}
                    eligible = [p for p in population
                                if p['gsis_id'] in receiver_ids and p['pos_abb'] in positions]
                    if not eligible:  # fail loudly: the adapter below does not know about injuries
                        raise ValueError(f'no eligible receivers for {team} after the injury report')
                    share_group = ([p for p in population if p['pos_abb'] in positions]
                                   if share_distributions.conditional_role_shares(share_table) else population)
                    share_group_name = (share_distributions.group_for_positions('receive', positions)
                                        if share_distributions.conditional_role_shares(share_table) else 'all')
                    chosen['receiver'] = _by_game_share(eligible, share_table, team, 'receive', str(seed), root,
                                                        _draw(f'{base}:receiver:dirichlet'), share_cache, population=share_group,
                                                        group=share_group_name, trace=chosen, positions=positions)
                else:
                    chosen['receiver'] = _by_player_share(receivers, player_shares, team, 'receive', positions,
                                                          _draw(f'{base}:receiver:player'))
    else:
        run_population = _run_eligible_players(available_players)
        run_players = on(run_population)
        if player_shares is None and share_table is None:
            chosen['rusher'] = _by_usage(run_players, observed['runner_position_usage'], team, 'rusher',
                                         _draw(f'{base}:rusher:position'))
        else:
            positions = player_shares_positions('carry')
            if labels is not None and labels.get('B') is not None:  # decision category B: the carrier's role, from its prior
                carried = CARRY_ROLE_POSITIONS.get(labels['B'])
                if carried and any(p['pos_abb'] in carried for p in run_players):
                    positions = carried
            if share_table is not None:  # the game's Dirichlet carry shares over the eligible players, then this play's draw
                import share_distributions
                population = share_distributions.eligible_players(
                    [p for p in run_population if p['pos_abb'] in player_shares_positions('carry')],
                    roster.get('injury_report'))
                run_ids = {p['gsis_id'] for p in run_players}
                eligible = [p for p in population if p['pos_abb'] in positions and p['gsis_id'] in run_ids]
                if not eligible:
                    raise ValueError(f'no eligible rushers for {team} after the injury report')
                share_group = ([p for p in population if p['pos_abb'] in positions]
                               if share_distributions.conditional_role_shares(share_table) else population)
                share_group_name = (share_distributions.group_for_positions('carry', positions)
                                    if share_distributions.conditional_role_shares(share_table) else 'all')
                chosen['rusher'] = _by_game_share(eligible, share_table, team, 'carry', str(seed), root,
                                                  _draw(f'{base}:rusher:dirichlet'), share_cache, population=share_group,
                                                  group=share_group_name, trace=chosen, positions=positions)
            else:
                chosen['rusher'] = _by_player_share(run_players, player_shares, team, 'carry', positions,
                                                    _draw(f'{base}:rusher:player'))
    if formation_priors is not None and state is not None:
        import formation_layer  # local: the formation layer is optional
        if prepared is not None and 'formation' in prepared:  # drawn before the call, by prepare()
            chosen['formation'], chosen['personnel'] = prepared['formation'], prepared['personnel']
        else:
            chosen['formation'], chosen['personnel'] = formation_layer.choose(
                formation_priors, intent, state['down'], state['togo'], f'{base}:formation', team=team)
    if pbv1_package is not None:
        chosen['personnel'] = pbv1_package
    if on_field is not None:
        chosen['personnel'] = chosen['lineup']['group']
    if defense_priors is not None and intent == 'dropback':
        import defense_layer
        other = 'away' if side == 'home' else 'home'  # the defense is the other roster's team
        chosen['coverage'] = defense_layer.choose(defense_priors, snapshot['rosters'][other]['team'], f'{base}:coverage')
    return chosen


def _by_game_share(candidates, share_table, team, role, game_id, seed_text, draw, cache=None, population=None, group='all', trace=None, positions=None):
    """Choose from a game-level Dirichlet draw, reusing its eligible population and candidate group from the cache."""
    import share_distributions
    population = candidates if population is None else population
    population_ids = tuple(sorted(p['gsis_id'] for p in population))
    candidate_ids = {p['gsis_id'] for p in candidates}
    if not candidate_ids.issubset(population_ids):
        raise ValueError(f'{role} candidates for {team} are outside the game share population')
    key = (team, role, game_id, group, population_ids)
    if cache is not None and key in cache:
        cached_ids, shares = cache[key]
        if cached_ids != population_ids:
            raise ValueError(f'{role} eligible population changed within {team} game {game_id}')
    else:
        shares = share_distributions.game_shares(share_table, team, game_id, population_ids, role, seed_text, group=group)
        if cache is not None:
            cache[key] = (population_ids, shares)
    selected = draw.choices(candidates, weights=[shares[p['gsis_id']] for p in candidates], k=1)[0]
    if trace is not None:
        weight_sum = sum(shares[p['gsis_id']] for p in candidates)
        trace['participant_selection'] = {
            'team': team, 'role': role, 'group': group, 'selected_positions': list(positions or []),
            'population_weights': dict(sorted(shares.items())),
            'candidates': sorted(candidate_ids),
            'candidate_weights': {p: shares[p] / weight_sum for p in sorted(candidate_ids)},
            'selected': selected['gsis_id'],
        }
    return selected


def chooser(snapshot, seed, formation_priors=None, player_shares=None, defense_priors=None, role_table=None, decision_table=None,
            share_table=None, playbook_table=None, qb_decision_table=None, scramble_backoff_enabled=False,
            qb_receiver_package=False, qb_run_role_style_enabled=False, pbv1=None, seed_root=None, field=None):
    """A callable for PlayCallSampler.participant_chooser: called once per scrimmage play, after the intent, before the outcome.
    The decision index counts those calls, so it is the same on every replay of the same game. With `field`, each side's
    skill lineup carries from one of its scrimmage plays to the next, starting from an empty lineup."""
    counter = {'index': 0}
    lineups = {side: {'lineup': {}, 'group': None} for side in ('home', 'away')}
    share_cache = {}  # one game and seed: each team's Dirichlet draw is made once and reused by every play

    last = {'offense': None, 'half': None, 'personnel': None}  # the last scrimmage play's personnel, for the next in the drive

    def prepare(offense, state, p_dropback):
        """Personnel first, before the call is drawn: this play's index and, with the formation prior, the personnel, the
        formation and P(dropback | them) (formation_layer.personnel_first). The caller draws the call and passes this to
        pick. The previous personnel is the same offense's last play in the same half; any other play starts a drive.

        With the participation field, the lineup is advanced here, from the field's transition that does not see the
        call, and its grouping is the personnel. The formation and the call are then drawn given it.

        With PBV1, the package is drawn here from PBV1's cell with the run and pass families pooled, so it does not see
        the call either. It sets the personnel (and the lineup grouping with the field). A play PBV1 cannot draw (a named,
        counted fallback) keeps the personnel-first draw above."""
        if (field is not None or pbv1 is not None) and formation_priors is None:
            raise ValueError('personnel first with the participation field or PBV1 needs the formation priors (the call tables)')
        index = counter['index']
        counter['index'] += 1
        prepared = {'index': index}
        if formation_priors is not None and state is not None:
            import formation_layer
            side = 'home' if offense == 'A' else 'away'
            roster = snapshot['rosters'][side]
            team = roster['team']
            root = snapshot['snapshot_sha256'] if seed_root is None else seed_root
            base = f'{root}:{seed}:{index}'
            package = (pbv1.draw(None, state['down'], state['togo'], state['yl'], f'{base}:pbv1')
                       if pbv1 is not None else None)  # from the situation alone: no call yet
            if package is not None:
                prepared['pbv1_package'] = package
            if field is not None:
                import share_distributions
                available = share_distributions.eligible_players(roster['players'], roster.get('injury_report'))
                record = {}
                _advance_lineup(field, lineups[side], team, available, state, base, record, intent=None,
                                group_override=package)
                personnel = record['lineup']['group'].split('-')[0]  # '12-OL6' is 1 RB and 2 TE, as the formation layer codes it
                formation = formation_layer._draw(_draw(f'{base}:formation'),
                                                  formation_layer.formation_distribution(formation_priors, state, personnel, team))
                p_given = formation_layer.dropback_given(formation_priors, p_dropback, state, personnel, formation, team)
                prepared.update(lineup=record['lineup'], personnel=personnel, formation=formation, p_dropback=p_given)
                return prepared
            half = min(3, (int(state['quarter']) + 1) // 2)
            previous = (last['personnel'] if (last['offense'], last['half']) == (offense, half)
                        else formation_layer.START)
            if package is not None:
                personnel = package
                formation = formation_layer._draw(_draw(f'{base}:formation'),
                                                  formation_layer.formation_distribution(formation_priors, state, personnel, team))
                p_given = formation_layer.dropback_given(formation_priors, p_dropback, state, personnel, formation, team)
            else:
                personnel, formation, p_given = formation_layer.personnel_first(
                    formation_priors, p_dropback, state, previous, f'{base}:formation', team=team)
            last.update(offense=offense, half=half, personnel=personnel)
            prepared.update(personnel=personnel, formation=formation, p_dropback=p_given, previous_personnel=previous)
        return prepared

    def pick(intent, offense, state=None, prepared=None):
        if prepared is None:
            index = counter['index']
            counter['index'] += 1
        else:
            index = prepared['index']
        side = 'home' if offense == 'A' else 'away'
        return choose(snapshot, side, intent, seed, index, formation_priors=formation_priors, state=state,
                      player_shares=player_shares, defense_priors=defense_priors, role_table=role_table,
                      decision_table=decision_table, share_table=share_table, playbook_table=playbook_table,
                      share_cache=share_cache, qb_decision_table=qb_decision_table,
                      scramble_backoff_enabled=scramble_backoff_enabled,
                      qb_receiver_package=qb_receiver_package,
                      qb_run_role_style_enabled=qb_run_role_style_enabled, pbv1=pbv1, seed_root=seed_root,
                      field=field, lineup_state=lineups[side] if field is not None else None, prepared=prepared)
    pick.prepare = prepare
    return pick


def _advance_lineup(field, lineup_state, team, available_players, state, base, chosen, intent=None, group_override=None):
    """Advance this side's skill lineup by one snap and record it on `chosen`. Returns the on-field ids. Refuses, rather than
    falling back, when the situation has no grouping data or the grouping cannot be read."""
    import participation_field
    if state is None or lineup_state is None:
        raise ValueError('the participation field needs the play state and the side lineup')
    if team not in field.teams:  # a team code the table does not use (LAR for LA, say) would silently get league rates
        raise ValueError(f'participation field has no transitions for team {team!r}; its teams are {sorted(field.teams)}')
    status_before = field.status.copy()
    prev = lineup_state['group']
    situation = participation_field.cell_of(state['down'], state['togo'], state['yl'])
    cell = field.supported_cell(situation)
    if cell is None:
        raise ValueError(f'participation field has no supported cell for down {situation.split("|")[0]} ({situation})')
    group = group_override
    if group is None:  # only a grouping the available roster can field is drawn; the table's mass on the rest is not spent
        identities = participation_field.offense_identities(available_players)
        starter = participation_field.starter_of(identities)
        group = field.draw_group(team, participation_field.START if prev is None else prev, cell,
                                 _draw(f'{base}:field:group'), call=intent,  # a v4 table draws the grouping given the call
                                 can_fill=lambda g: participation_field.roster_can_fill(g, identities, starter))
    skill = [p for p in available_players if p['pos_abb'] in participation_field.SKILL or p['pos_abb'] == 'QB']
    lineup, record = field.advance(team, lineup_state['lineup'], group, skill, _draw(f'{base}:field:advance'),
                                   prev_group=prev, slots=lineup_state.get('slots'))
    if lineup is None or record['status'] != 'ok':
        raise ValueError(f"participation field: {record['status']} for {team} in cell {cell} (grouping {group!r}); "
                         f"missing slots {record.get('short', {})}")
    lineup_state['lineup'], lineup_state['group'], lineup_state['slots'] = lineup, group, record['slots']
    chosen['lineup'] = {'team': team, 'group': group, 'on_field': sorted(lineup), 'status': record['status'], 'cell': cell,
                        'cell_fallback_from': situation if cell != situation else None,
                        'entrants': record['entrants'], 'leavers': record['leavers'], 'short': record['short'],
                        'slots': record['slots'], 'field_status': dict(field.status - status_before),
                        'feasibility_repair': record.get('feasibility_repair', False),
                        'rotation_vetoed': record.get('rotation_vetoed', [])}
    return set(lineup)


def ids(pre):
    """The chosen players' GSIS ids, for the decision record."""
    if pre is None:
        return None
    out = {role: player['gsis_id'] for role, player in pre.items() if isinstance(player, dict) and 'gsis_id' in player}
    if pre.get('target_role') is not None:  # the decision model's category, not a player: kept so the record shows it
        out['target_role'] = pre['target_role']
    for key in ('participant_share_model', 'target_role_prior_used', 'target_role_prior_combined',
                'playbook_used', 'playbook_fallback', 'qb_run_role_style', 'lineup', 'participant_selection'):
        if pre.get(key) is not None:
            out[key] = pre[key]
    if pre.get('labels') is not None:  # the drawn decision labels, for the record
        out['labels'] = pre['labels']
    if pre.get('qb_decision') is not None:
        out['qb_decision'] = pre['qb_decision']
    return out
