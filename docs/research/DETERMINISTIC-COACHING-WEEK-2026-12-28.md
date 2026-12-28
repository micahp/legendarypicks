# How two coaching staffs prepare and adjust

**Implementation plan · December 28, 2026 · Autonomous V1 Complete**

**Decision.** Build one deterministic coaching policy in Legendary Picks (LP) and an executable play-call contract in Gridiron Physics (GP). Simulate the work of the week through seven ordered state transitions. Run both sides of the ball for both teams. Carry preparation, observed evidence and resource costs into every decision through overtime. No LLM, prompt, generative classifier, live service or random draw participates in coaching, including scouting, practice, ranking, recognition and explanations.

**Status.** Proposed design. The code links below identify the inspected dev snapshots. This document introduces no runtime behavior, model version, new forecast, production pin or rules change. The [V1 Complete card](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/docs/model-cards/nfl/slc-v1-complete.md) and [GP baseline](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/docs/AUTONOMOUS-STAGE-ONE-SPEC-v1.md) remain authoritative. Update the card, handbook, admitted scope and engine manifest alongside implementation. Keep this document and its SVG identical across repositories. LP owns policy revisions and GP owns execution revisions. Review both diffs together.

![Weekly responsibilities and deterministic outputs](DETERMINISTIC-COACHING-WEEK-2026-12-28.svg)

## 1. The change a viewer should see

A coordinator calls Power Right, sees the edge defender squeeze inside and returns to the same blocking scheme from another formation. The defense recognizes the pull and changes where it sets the edge. The next offensive call presents the same initial look and attacks elsewhere. Each decision has evidence available at that moment. Each can fail. The next call should still make sense when the previous play gained zero yards.

A second viewer should be able to pause before any snap and answer four questions. What did each staff expect? What could it actually see? Which assignment changed? What opportunity did that sacrifice? A strategic explanation created after seeing the result fails this standard.

### What runs today

| Boundary | Inspected behavior | Work required |
|---|---|---|
| [Launcher](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/simulate_autonomous_gridiron.py#L55-L73) and [drive](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/e1_drive.py#L269-L286) | The integrated launcher supplies frozen inputs and policy flags. The drive supplies situation, index, direction and margin. | Add a separately identified research policy and a persisted per-game coordinator state. Preserve the frozen entry points. |
| [Roster continuity](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/shared_participation.py#L62-L93) and [caller](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/autonomous_game.py#L671-L705) | The participation module can choose personnel. The caller forces 11 personnel. Previous-season pass rate gets first- and third-down offsets. | Select feasible packages before binding identities. Keep continuity and verify availability at each substitution. |
| [Concept selection](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/autonomous_game.py#L706-L766) and [catalog](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/gridiron_bridge.py#L64-L121) | Expanded options sample nine passes or four runs uniformly. [Ordinary assignments](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/gridiron_bridge.py#L865-L890) use slant-flat or inside zone. | Separate preference, presentation, assignment and execution. Do not assume expanded policies are enabled. |
| [Call construction](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/gridiron_bridge.py#L555-L575) | Right, singleback 11, center lateral spot, shotgun pass or under-center run, nickel over, Cover 1 and spill force. | Carry the actual legal spot, separate side from field direction and accept two independent calls. |
| [Fourth down](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/autonomous_game.py#L617-L669) | Ordinary expected-points selection ignores margin and time in its score. A distinct research control handles some late deficits. | Put legal paths to victory ahead of ordinary field-position value. Reconcile branches explicitly. |
| [Playable CPU](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/web/play/cpu.js#L52-L104) and [game](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/web/play/game.js#L190-L210) | Uses recent calls, observed run/pass and visible personnel. Repetition is discouraged. | Reuse visibility rules and diagrams. Intentional repetition must remain possible. Playable is a separate consumer. |
| [Server](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/slc-server.js#L13-L36) and [admission](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/simulator.js#L217-L260) | The unified path constrains personnel, fronts, coverage, snap types and assignments. Some playable concepts cannot enter it. | Publish a per-executor capability table. Fail closed on a mismatch. Never silently switch executor. |

The [Week 14 audit](https://github.com/micahp/legendarypicks/blob/12fe92f6a47ca5c9dfb34a4bb692cbfe9f60e364/docs/evidence/week14-admitted-arms-2026-12-19/pass-protection/README.md#L17-L45) found the same four-man rush and Cover 1 on 6,722 tracked simulated dropbacks, and throws clustered around one second. That sample spans older revisions. Recheck on the actual candidate before judging a pressure counter. The [system audit](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/docs/research/SYSTEM-CAPABILITY-AND-INTEGRATION-AUDIT-2026-12-11.md#L583-L590) and [evaluation protocol](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/docs/research/FOOTBALL-EVALUATION-METHODOLOGY-2026-11-29.md) govern acceptance. Preserve G0 scoring quarantine, G1 historical authority, G2 ball mechanics, G3 integration, G4 negative controls, G5 assignment coverage and G6 parity. Keep G7 deferred unless a specific failure requires it.

## 2. Responsibilities, data and replay

### Ownership

- **LP head coach** owns game objectives, risk limits, fourth down, timeouts, challenges where supported, tries, overtime, clock strategy and staff conflicts. A legal must-score constraint overrides script preference.
- **LP offensive coordinator** owns personnel requests, concepts, sequencing, protections and permitted quarterback checks. **Defensive coordinator** chooses personnel responses, fronts, pressure, coverage, leverage and disguise with a finite assignment budget.
- **LP position coaches** assign practice reps, diagnose failures and propose substitutions or technique changes. **Special teams coordinator** prepares return, coverage, punt, field goal, recovery and endgame alternatives within engine support. The head coach resolves mutually exclusive proposals before commitment.
- **GP** owns validated football geometry, movement, assignments, perception, exchanges, contacts, ball flight and event facts. The existing officiating and LP reducer boundary remains authoritative for legal state. No staff supplies a target outcome, catch, sack, gain, winner, forced separation or rating multiplier. Film Room retains historical authority. Human choices retain priority in Playable.

These are policy functions sharing a private team record. No background agents or simulated conversations are required.

### Proposed records

| Record | Required contents | Lifetime |
|---|---|---|
| EvidenceSnapshot | game, kickoff, as-of, source revision, event and availability times, provider IDs, eligible roster, staff tenures, ratings and data quality | Immutable per available cutoff |
| StaffProfile | actual play caller by side and date, scheme, supported calls, tendency counts, practice and adjustment budgets, source and fallback | Frozen before use |
| TeamWeekPlan | scouting beliefs, self-scout, matchup priorities, install, rep ledger, emergency packages, opening entries and conditional alternatives | Private to each team, versioned by day |
| CapabilityManifest | engine commit, executor, schema, supported combinations and passing fixture IDs | Pinned at launch |
| StaffGameState | active roles, remaining script, belief counts, recent visible cues, substitutions, pending adjustments, available time and possession | Per simulated game, never shared across seeds |
| DecisionRecord | phase, legal state hash, private evidence references, ranked options, exclusions, chosen intent, alternatives, reason codes and version hashes | Written before the corresponding action |
| PlayObservation | event ID, team, observation time, cue, location, player identity if known, reliability, official disposition | Append-only with correction references |

**Cutoff.** At each stage use only records whose occurrence and availability are no later than both that stage and the forecast cutoff. Late corrections cannot rewrite earlier meetings. Preserve missing and uncertain observations. Never filter a pregame target leader by who receives a target later in the game. Treat broadcast descriptions as evidence only after timestamp alignment and review. Inferred intention stays a hypothesis. Historical evaluation must never ingest the actual future opponent plan, final active list, injury, weather or score. A forecast made Friday completes later stages with Friday information unless explicitly rerun under a new cutoff. An in-game simulation learns only from its own events.

**Reproducibility.** Canonically serialize sorted keys, stable IDs, UTF-8, explicit nulls, integer time and distance units and fixed-point scores with documented rounding. Compare ratios by integer cross multiplication. Sort all equal scores by stable call ID after explicit preference rules. Use one authoritative LP ranking implementation. GP validates values and compiles assignments in stable slot order. Hash each stage with SHA-256 over its input, previous state, versioned configuration and output. Exclude wall time, worker order, elapsed durations and host paths. Pin runtime and physics builds. Require identical decision records for identical observable events, including across worker counts and save/resume.

**No coaching seed.** Existing physics seeds may vary physical outcomes. Identical histories must yield identical coaching decisions even when seed labels differ. Replace seeded participation draws in the new path with deterministic eligible-player ranking using availability, role fit, prior workload and rep history, then stable ID. Audit every downstream random choice including fourth down, timeout, penalty election, kick decisions, tries and overtime. Keep genuine game randomness such as the coin toss outside policy and replay its recorded result. Cache private preparation by cutoff, opponent, roster, configuration and engine hashes. Copy state on game start. Never reuse live learning across simulations.

## 3. Run the week for both teams

Both teams execute each stage against their own evidence and self-scout. They never read the other team's private output. Use calendar offsets relative to scheduled kickoff, with an explicit team time zone. For Thursday games combine stages and reduce available reps. For Monday games move the final review to game day. A bye provides additional review only within configured staff limits. Preserve chronological evidence boundaries and serialize every skipped or combined stage.

### Monday — review, self-scout and forecast the opponent

1. Reconstruct prior legal snaps by personnel, initial formation, movement, score, down, distance, hash, field zone, clock and staff tenure. Separate shown pressure from actual rushers and route opportunity from throws. Store unknown for unavailable coverage or assignments.
2. Offensive staff grades protection, spacing, reads and blocking by position. Defensive staff grades run fits, leverage, rush discipline and communication. Special teams grades field position, lanes, operation time and opponent return threats.
3. Produce a short ranked list of observable tendencies and vulnerabilities for each unit. A self-scout asks what an opponent could reasonably infer about us from the same past film. Retain contrary examples and sample sizes. Do not let one turnover establish a defensive tendency.
4. For each priority record a possible exploit, an alternative explanation, a cue that would weaken the belief and the cost of being wrong. Pick one plausible opponent response per priority before exploring deeper counters.

**Example.** San Francisco suspects Kansas City's linebackers step downhill on run action. Kansas City suspects San Francisco pairs outside runs and crossing routes. San Francisco's defense separately prepares for Kansas City's quick answers against pressure. Kansas City's offense considers a protection change if San Francisco's edge wins early. None knows the other's selections.

### Tuesday — install a matchup-specific plan

Filter the permanent catalog by current capability, personnel feasibility, practice time and scheme familiarity. Choose a core concept for each required situation, then add complementary looks, counters and an emergency call. Allocate defense and special teams their own budgets. Reject a package if a required role cannot be staffed legally. Save the excluded options and reason.

| Situation | Offensive preparation | Defensive preparation |
|---|---|---|
| Normal early downs | Base run, quick pass and complementary action | Sound front, edge rules and initial coverage |
| Short yardage and goal line | Interior run, perimeter alternative, quick release | Gap integrity, force and eligible-receiver checks |
| Third and medium | Mesh, stick and pressure outlet | Man, zone and a pressure alternative |
| Third and long | Protection first, routes respecting the sticks | Rush lanes, coverage depth, rally rules |
| Backed up or protecting a lead | Exchange security and clock-aware calls | Field position and timeout conservation |
| Two-minute or touchdown required | Boundary, clock-stop and end-zone options | Protect relevant depth and sideline without abandoning the middle |

Coverage of a situation requires a valid executable answer. The table is a target inventory. Mark unsupported entries unavailable and record a narrower substitute before install. A failed required situation blocks that configuration.

### Wednesday — practice, personnel and technique

Allocate an integer rep budget per unit and player. Charge every installation, motion timing change, protection check, backup substitution and scout-team look. Sort required safety and contingency work first, then candidate benefit per rep. Enforce workload ceilings. A player cannot simultaneously work with two units. Preserve the last valid assignment when an optional install cannot be completed.

Simulate rehearsal against a scout look derived from observed opponent behavior. The cheapest version walks assignments, timing windows and recognition rules against fixed cues. Record rehearsed cue, player, response, failure and correction. Use physical practice snaps only if they resolve a specific timing or spacing ambiguity, with recorded fixed inputs. Preparation initially determines which checks a player is authorized to execute. Add recognition effects only after isolating perception errors. Never improve speed or hands by decree.

**Example.** A starting linebacker has rehearsed a tight end's delayed release and can hold his passing landmark when the cue appears. A replacement has only practiced the base fit. Holding longer leaves a real running lane if the handoff is genuine. The prepared player can also misread the cue.

### Thursday — rehearse situations and contingencies

Run a decision table over third and fourth downs, red zone, sudden change, backed-up possessions, four-minute and two-minute offense, no timeouts, penalties, tries, overtime and loss of a starter. For each entry store primary call, observable trigger, permitted check, responsible communicator, time cost, rollback and expiration. Rehearse protection slides and hot routes against actual extra rushers and against pressure looks that drop out.

Special teams prepares safe return, touchback where legal, field goal range, punt, onside eligibility and recovery responses. Model field position, clock and remaining possessions under existing rules. No assumed successful recovery. Keep pregame availability separate from an in-game removal event.

### Friday — build a conditional opening sequence

Rank calls by matchup, player readiness, information value, exposure cost and fit with the next call. Every diagnostic call must name a visible question and two different next decisions. Remove its information bonus if the answer cannot change a decision. Defense prepares an opening response menu by personnel and surface alignment. Avoid treating every coordinator like Shanahan.

The [December 27 ESPN report at 7:35](https://www.youtube.com/watch?v=YpmrsT035z0&t=455s) describes Shanahan selecting favorites at home around 10 p.m. Friday. On Saturday he and Klay Kubiak finalize 24 calls, split evenly between runs and passes. Use that as one selectable staff fixture. Do not enforce a Sunday run/pass quota. A different staff may have a shorter script or none.

**Illustrative 24-call San Francisco fixture.** Each row contains two separate candidates. Read across the row for the nominal order. This is an invented teaching script. Several entries need expanded engine admission. A full-fixture test must report unsupported IDs until they work. A reduced-capability fixture gets a distinct identity.

| Pair | Run | Pass | What the offense wants to learn or exploit |
|---|---|---|---|
| 1 | Outside zone right | Slant-flat right | Edge pursuit and underneath leverage |
| 2 | Inside zone left | Run-action cross | Backside linebacker response |
| 3 | Jet sweep | Mesh | Motion travel and traffic in man coverage |
| 4 | Counter left | RB screen | Overpursuit and upfield rush |
| 5 | Power right | Flood | Force defender and deep rotation |
| 6 | Inside zone right | Four verticals | Safety depth after interior action |
| 7 | Power left | Stick | Opposite edge and tight end leverage |
| 8 | Outside zone left | Bootleg right | Backside contain |
| 9 | Duo | Dagger | Interior fit and intermediate window |
| 10 | Pitch right | Smash | Flat defender and corner depth |
| 11 | Jet motion into inside zone | Mesh from a condensed set | Whether the defense follows motion |
| 12 | Counter right | Slant-flat with alternate progression | Repeat an earlier question with a changed responsibility |

### Saturday — approve, communicate and walk through

Coordinator and head coach reconcile the script with the situational sheet. Validate all eleven roles on each unit, substitutions, available motion time, protection ownership, fallbacks and who is allowed to change the call. Walk through the starter and replacement versions. Store an ordered, immutable approved script and a separate mutable status ledger. The offensive hotel meeting described [at 8:56](https://www.youtube.com/watch?v=YpmrsT035z0&t=536s) becomes a deterministic assignment review. Confidence speeches create no scoring bonus. The defense rehearses how to survive changes of formation without revealing every check.

### Sunday before kickoff — make the final cuts

Apply only available inactive, role, weather and field updates. Rebind identities, remove impossible calls, and promote rehearsed backups. Publish the difference from Saturday with reasons. If an opposing corner is unavailable, the offense may isolate his replacement. The defense can give him help, at a cost elsewhere. Neither learns the other decision. Resolve receive/defer and field-end choices from the legal toss result. Preselect kickoff and return procedures. Start both game ledgers even if one offense does not take the field for a full quarter.

## 4. Change what a play call means

A concept is a reusable set of relationships. A call binds those relationships to people, location, timing and permitted checks. Keep three identities separate.

| Identity | Example | Why it matters |
|---|---|---|
| Concept family | Power O | Learn that the opponent struggles with a pulling guard across presentations. |
| Observable presentation | 11 personnel, tight end right, two receivers left, same motion | Recognize what two different plays look like before the exchange. |
| Executable variant | Power left from that look, right guard pulling, named players | Replay the exact assignments and attribute the first divergence. |

Keep the same concept across a change of presentation. Also allow the same presentation to lead to different concepts. [Sean McVay describes this relationship between the run and play-action pass](https://www.therams.com/news/transcript-sean-mcvay-press-conference-8-20-19231860). Use companion links for a setup and its counter. Preserve a separate protection ID and progression ID. A changed read order alone does not create a new formation.

### Required controls and their costs

| Control | Concrete change | Required validation |
|---|---|---|
| Run side | Power right pulls LG. Power left pulls RG. | Recompute kick-out target, down blocks, combination, aiming gap and exchange. LT remains LT. |
| Mirror the whole formation | Move attached TE, splits and back alignment to the opposite side. | Rebind eligible roles, lateral locations, release paths and spacing. Do not swap identities blindly. |
| Run toward or away from strength | Keep the TE right and call left. | Check backside responsibility and reachability. This differs from mirroring the whole set. |
| Field or boundary | Prefer the wide or short side from the current hash. | Derive space from the official lateral spot. On a centered ball use an explicit tie rule. |
| Formation and personnel | Call mesh from spread or bunch, or change which eligible player crosses. | Validate roster, line eligibility, spacing, route timing, substitution rights and practice. |
| Shift or motion | Send a player across and snap during legal motion, or reset after a shift. | Account for time, alignment, set requirements, legal snap, speed and observable defensive travel. |
| Tag | Keep the core call and change one responsibility, e.g. RB check-release to stay-in protection. | Remove the lost outlet from the progression and revalidate coverage and protection. |
| Progression | Read the flat before the slant against a rehearsed cue. | Change the order of eligible reads, never force a throw. |
| Protection | Slide toward a threat, ask the TE to chip, or retain the back. | Identify the extra blocker, the release delay and who becomes responsible elsewhere. |
| Check or kill | Carry two approved calls and switch on a visible box count. | Require time, authority, personnel compatibility and successful communication. |
| Complement | Show the same initial step and backfield action, then run, keep or pass. | Compare actual movements before the branch. A common label proves nothing. |
| Defensive adjustment | Rotate, exchange rushers, bracket a receiver or set a new front. | Name who vacates a zone or rush lane. Account for all eleven exactly once per phase. |

**Direction is four separate questions.** Which goal line are we attacking? Where is the ball laterally? Which side is the offense showing as its strength? Where is the play designed to go? Store field direction as +1 or −1, an actual lateral spot, formation strength and offensive left/right independently. Resolve field/boundary from that frame once. Keep formation mirror and play side independent. A change of ends rotates the field frame without changing who the left guard is. Do not infer hash from a centered default. Disable hash-sensitive options when the spot is unknown.

### Compile the calls independently

These proposed records are shown together for review. Each policy writes its own private record. Only the compiler may see both after commitment.

```json
{
  "offense": {
    "concept": "power_o", "personnel": "11", "formation": "singleback_11",
    "strength": "right", "play_side": "left", "mirror_formation": false,
    "snap_type": "under_center", "motion": null, "tags": [],
    "check": {"cue": "unblocked_left_edge_visible", "alternate": "installed_07"}
  },
  "defense": {
    "front": "nickel_over", "shell": "one_high", "coverage": "cover_1",
    "pressure": "four", "fit": "spill_force", "strength_rule": "visible_te",
    "check": {"cue": "motion_creates_trips", "alternate": "installed_D03"}
  }
}
```

1. GP publishes an allowlist of tested combinations per executor. Validate slot eligibility and practice prerequisites. Normalize duplicate variants. A concept with eight formations must not get eight votes.
2. LP selects offensive personnel. Reveal substitutions at the legal time and permit defensive response. Lock base calls independently. Defense sees personnel and then visible alignments. It cannot look up hidden routes, run side or intended target. Offense cannot see the true coverage or eventual rush count.
3. Reveal alignment and movement in time order. Resolve simultaneous checks from the same pre-check observations. Charge the play clock. Bound the number of checks and enforce communication time. If time runs short, keep the valid existing call, take an available timeout or enter the delay procedure.
4. Bind named players into slots each snap. A bracket on Pickens follows him only if the defense sees and communicates his new alignment. Validate outlet removal after a protection change. Ensure every defender has a legal fallback when an eligible receiver stays in.
5. Combine frozen responsibilities. Check all 22 players through [schema](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/schema.js#L116-L178), [alignment](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/formation-alignment.js) and [assignment validation](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/assignments.js#L140-L169). Reject advertised combinations that fail. Dispatch once through the pinned server. No reroll after seeing a failure.
6. GP emits physical facts. Officiate and reduce once. Commit observations by visibility and time. Exclude hidden task names from sideline and player views. Preserve the richer audit trace outside both policy inputs.

**Existing coupling to resolve.** [The diagrams](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/example-assignments.js#L78-L158) generate both sides together. In isolated generator checks, flipping Power changed the pulling guard and target. Flipping slant-flat retained the same read-order slots and changed defensive zone bounds. That does not establish actual world positions. Test the complete transform. A hidden offensive direction must not silently move the defense. Translate any play-relative gap labels from fixed defensive responsibilities. For identical visible looks, assert equal pre-snap defensive positions and intent until a perceptible cue differs.

## 5. Sunday decision and adjustment algorithm

**Legal and strategic filters first.** Remove unavailable, uninstalled, illegal, expired, unsupported and uncommunicable choices. Compute remaining scoring paths using time, possession, timeouts, field position and applicable rules. Down six with one final snap, a field goal cannot win. With 30 seconds left, explicitly consider whether another possession is possible, how it could be recovered and what it costs. A script never overrides a required scoring path.

**Rank deterministically.** Start with integer situation fit plus expected matchup fit over believed opposing responses, readiness, script priority and information value, minus exposure, clock and resource costs. Version all weights, thresholds, denominators and lookup tables. Use observable matchups such as potential rushers versus protectors. Keep preference distinct from execution quality. Log winner, runner-up, exclusions, factor breakdown and the first decisive term before the snap. Generate explanations from fixed templates. Unknown staff get a neutral, labeled baseline.

**Arithmetic fixture.** With every other term zero, Power Right gets 3 situation points, 2 matchup, 1 readiness and a 1-point exposure cost. Power Left gets 3, 1, 1 and no cost. Both score 5. Break the tie by script order and stable ID. If the right edge squeezes, revise only the affected evidence and matchup score. Allow intentional repeats. Test that a second formation cannot inflate a concept's score simply by appearing twice. These numbers are test inputs, not NFL estimates.

**Track uncertainty.** Keep separate evidence for concept, presentation, exact variant and matchup. Fall back to team, staff tenure and league situation when evidence is sparse. For a binary test prior of two positive and two negative counts, two observed downhill steps yield 4/6. A disciplined hold then yields 4/7. An obscured read adds nothing. For a fixture activate a response at two informative reps and at least 2/3 support, retire below 1/2 or on invalid personnel. This prevents switching on every snap. Compare with a simpler last-observation rule before retaining these thresholds. Preserve contrary evidence.

| When | Available evidence | Allowed response |
|---|---|---|
| At the line | Visible alignment, legal motion, time and communicated cues | Installed checks only. No instant access to a private play. |
| During action | Individual perception and rehearsed responsibilities | Players decide, move and react within GP. A coordinator cannot select a completion. |
| After snap | Visible travel, releases, rush paths, tackle spot and ruling | Update immediate observations. A sack can hide who the primary receiver was. |
| Between series | Reviewed evidence, sideline availability and technique grades | Separate assignment failure from physical defeat, identify a counterexample, promote an affordable change or hold. |
| Halftime | Both units' expectation errors and remaining personnel | Reallocate help, revise the second-half opening menu, rehearse limited changes and record undo conditions. Keep prior evidence. |
| Late game and overtime | Current period rules, possession needs, time and resources | Recompute fourth down, tempo, spike, kneel, tries, penalty, toss and kick choices. Carry learning into overtime. Stop at terminal state. |

**Script and event accounting.** Mark entries pending, deferred, consumed or retired. Third-and-long may interrupt an opener. Resume on the next compatible down until horizon, exhaustion or recorded abandonment. A canceled snap consumes no played rep. Retain a visible motion cue even when a timeout intervenes. A check consumes the executed variant and defers the unused intent. A live snap erased by penalty still generates observed evidence and workload, with voided official production excluded. Key observations by game, snap, phase, team and cue. Retries must not count twice. Replay corrected events from the preceding checkpoint. Never reset all 24 calls automatically at halftime.

## 6. Worked acceptance stories

These are synthetic scenarios with alternate outcomes. Names make decisions concrete. No story establishes what a real coach privately intended.

### A. San Francisco and Kansas City

| Situation | San Francisco offense | Kansas City defense | What persists |
|---|---|---|---|
| First and 10 at own 30 | Outside zone right tests pursuit. | Protect edge and observe tackle. | Suppose three yards. Weakside linebacker commits downhill. Right tackle struggles. Each staff notices a different weakness. |
| Second and 7 | Quick pass checks underneath leverage. | Conservative coverage. | Suppose five yards. Record coverage evidence, including ambiguity. |
| Third and 2 | Situational call interrupts script. Kittle has a pressure answer. | Bring an extra rusher. | Suppose a conversion. KC observes where the ball went. SF observes who left. |
| New first down | Repeat the initial run look with a crossing route behind it. | Linebacker steps or holds. | A step creates a potential window. A hold may favor a later handoff. Neither forces Purdy to throw. |
| Next series | Compare the same look against earlier reps. | Hold the linebacker, rotate help toward Kittle and rush four. | Can Purdy progress? Does the right tackle hold? A sack and a completed alternate throw are both valid. |

**Reverse possession.** Kansas City's offense sees San Francisco win outside twice. It retains a back in protection and loses an outlet. San Francisco can rush four and cover the remaining routes, or bring a fifth and give up coverage. If the extra blocker never engages, review the assignment before blaming play selection.

**Halftime at an illustrative 17–10.** San Francisco expected frequent pressure and saw mostly four rushers. It trims pressure answers, revisits the run against patient linebackers, helps the right tackle and tests space opened by safety help on Kittle. Kansas City weighs that help against McCaffrey's access to a lighter box. If no credible run threat emerges, keep the existing coverage. Replay the identical score with opposite evidence and require a different recommendation where a threshold is crossed.

### B. Jacksonville and Dallas

Use the [broadcast notes](https://github.com/micahp/redzone-booth-intel/blob/e499fc95285cb46d8e1653525b09c412d6dcbd6d/principles/COACHING-DECISIONS-FROM-THE-BOOTH-2026-12-27.md#L29-L44) and [drive ending](https://github.com/micahp/redzone-booth-intel/blob/e499fc95285cb46d8e1653525b09c412d6dcbd6d/principles/COACHING-DECISIONS-FROM-THE-BOOTH-2026-12-27.md#L91-L112) as questions. The injury report precedes two Pickens catches. Exact participation needs verification. Do not assume Lamb was present on those catches.

1. Dallas prepares to isolate a backup corner. Jacksonville prepares to protect that matchup without abandoning the opposite receiver. Keep Mingo and Lamb targets as contrary evidence to an automatic Pickens rule.
2. Inject a confirmed Lamb removal in the scenario. Dallas retires affected calls and considers Pickens, Turpin and replacement combinations. Jacksonville independently reconsiders safety help. An unconfirmed report alone cannot remove a player.
3. After two visible Pickens opportunities, Jacksonville compares balanced coverage, pressure and safety help. The [double-primary example](https://github.com/micahp/gridiron-physics/blob/2bd8f1b2caf29b0653587061af109e8cd1d5c122/engine/autonomous/example-assignments.js#L7-L15) moves the free safety to WR2. A true bracket requires complementary leverage, timing and a plan for the vacated deep responsibility. Locate the actual receiver. A static WR2 double fails if Pickens moves.
4. Dallas can retain slant-flat and prioritize the flat, move Pickens or attack the vacated area. A sack, breakup, Turpin catch short of the sticks or scramble toward Flournoy could emerge. None is prescribed. On fourth-and-eight weigh route depth against pressure. A concedable short catch may serve Jacksonville.
5. Repeat with Lamb active, a credible replacement, Pickens moved and Turpin punishing the extra help. Require a legal tradeoff and traceable reasoning. Do not require a double or a receiver penalty.

### C. Fourth down

Keep the ordinary-policy regression witness at the opponent's 20, fourth-and-eight, fourth quarter, 30 seconds left, prior pass rate 0.60, default quality, seed 300001 and play index 120. Isolated baseline selection chose a field goal at both −6 and +6. Supply timeouts, recovery rules and possession horizon explicitly. Compare both margins, then repeat with one snap left. Verify through the drive, kick or scrimmage executor, reducer, final clock and score. The isolated helper cannot establish full-game correctness.

## 7. Implementation sequence and acceptance

Each increment runs behind an explicit research configuration. The first vertical slice is two staffs, a small legal catalog, live adjustments and a complete replay. Expand the catalog only when an actual coaching decision requires it. Never report the full week complete from that slice.

| Order | LP change under the V1 Complete source folder | GP change under engine/autonomous | Evidence required before advancing |
|---|---|---|---|
| 0. Preserve controls | Pin launcher, cutoff and prior flags. Capture current calls, reducer and rankings. Add the fourth-down regression. | Pin server, schema and executor. Record supported combinations and retained failed witnesses. | Old mode replays unchanged. List prior failures. No new engine pin by default. |
| 1. Independent choices | Add coaching/decision.py and coaching/intents.py. Thread state through autonomous_game.py, shared_participation.py and gridiron_bridge.py. Correct victory constraints first. | Extract independent offensive and defensive builders from example-assignments.js. Add versioned capability query in slc-server.js. Preserve old op names. | Inside zone and slant-flat both directions against separately chosen admitted man and zone. Show a real defensive change against the same offense without reading it. |
| 2. Variant compiler | Add coaching/catalog.py with family, presentation and variant keys. Resolve role, hash, strength and substitution. | Add call-compiler.js and extend schema.js, formation-alignment.js and assignments.js. Audit simulator.js admission and split parity separately. | Power both ways, weak versus strong, mirrored slant-flat, legitimate protection and alternate progression. Reject unsupported combinations before kickoff. |
| 3. Preparation | Add coaching/scout.py, week.py and practice.py. Generate two private plans, all unit sheets, rehearsal ledger, scripts and availability diff. | Validate walkthrough geometry, motion time, role substitutions and cue visibility. | Rebuild each day independently and resume Saturday. Short week, missing player and uncertain evidence tests. Prove Tuesday choices constrain Sunday. |
| 4. Live coaching | Add coaching/observations.py and adjustments.py. Feed ordered events from e1_drive.py and game_state.py after legal disposition. Wire clock, timeout, kick and overtime decisions. | Report visible alignment, protection, pressure, motion and assignment outcomes separately from private diagnostics. | Both possession directions, checks, turnover, penalties, halftime, substitutions, overtime and script retirement. Duplicate and corrected events replay safely. |
| 5. Complete install | Expand both units and special teams. Cover every conditional entry, situation and fallback, including the 24-call example under its own profile. | Admit additional fronts, motions, formations, protection variants, pressure, disguise and bracket only after matched physical tests. | Every installed variant compiles, executes and reduces legally on its declared executor. Unsupported cells remain explicit. |
| 6. Review and release | Produce per-drive decision ledger, costs, changed assignments, degraded controls and held-out report. Update canonical definitions only for implemented scope. | Verify headless replay and viewer correspondence, preserve existing mode gates. | Joint review of two pinned revisions, manifests and results. Explicit promotion decision is separate. |

### Minimum validation suite

- **Replay.** Identical week and event stream produce identical decisions, reasons, script state and hashes on repeat, restart, reversed evaluation order, different worker count and changed coaching-external seed. Log the first divergent record. Compare physics replay only with identical physics inputs and runtime.
- **Privacy.** Mutate opponent private calls, future targets, future injury news and hidden check choices. Earlier decisions must be byte-identical. A visible motion can change a check. A concealed change cannot. Do not use true pressure labels before the snap. Block impossible defensive foreknowledge even if it improves results.
- **Geometry.** Cross two play sides with both field ends, both hashes and the center. Mirror twice to recover normalized input. Inspect actual locations, guard paths, release angles, ball exchange, gap fits, route spacing and coverage landmarks. Hold the formation still when testing only play direction. Swap asymmetric player ratings to demonstrate that reflected geometry does not require identical yardage.
- **Counterplay.** Compare one-high help and a double against the same frozen call. Identify the first changed defender decision, lost responsibility, quarterback observation, resulting target opportunity, physical outcome and reduced down. Check an unchanged opposite-side control. Repeat with the receiver in another slot and the back staying in.
- **Integration.** Extend the existing GP tests in test/unified-run-admission.mjs, test/double-team-call.mjs and test/play-gate-d.mjs where relevant. Add LP unit cases for every stage plus subprocess contract tests against the actual pinned server. Exercise both supported dispatch modes. Review the first divergent frame, assignment, event, box score and final state. A schema test alone never qualifies a call.
- **Differentiation.** Hold personnel fixed and swap staff profiles. Then hold staff fixed and change a matchup. Check that a staff's risk choices change independently of player speed or rating. A staff with no credible evidence must preserve uncertainty. Never give every coordinator perfect recognition.

### What would justify the extra complexity?

Compare the current launcher with three nested controls. First use deterministic situation-only calls with an independent defense. Then add the weekly plan with no live adaptation. Finally add adaptation. Hold the legal catalog, roster, execution build and evidence cutoff constant across the new controls. Separately ablate practice effects and diagnostic calls. Do not attribute a gain from a larger playbook to coaching.

Start with the three worked stories and negative controls. Require zero hidden-state violations, replay mismatches, invalid admitted assignments, forced outcomes or newly broken legal transitions. If the first change appears only in explanation text, stop and trace the disconnected component. If release timing prevents pressure from developing, isolate the protection and QB timeline before adding blitz logic. If the diagnosis depends on an unobservable cue, remove it. Do not postpone known pursuit or protection defects for a larger play catalog.

Before a broader evaluation, freeze a chronological holdout, feature cutoffs, known labels and minimum worthwhile changes. Measure next-call family and coverage prediction where labels exist, situational errors, assignment feasibility, adjustment lag and false adjustments. For deterministic choices report agreement and confusion tables. Use probability scores only for actual forecast distributions. Track downstream drives, time, scoring tails, sacks, targets, explosive plays, player outcomes, winner calibration and runtime. Pair identical calls up to divergence and compare full games separately. Equal seed numbers alone do not hold a changed game fixed. Report uncertainty by game and team, including regressions. Retain the simpler policy when added complexity produces no material held-out value. Never optimize physical outcomes to hit aggregate targets.

**Definition of done.** Both staffs can prepare separately, justify a conditional opener, change the same play without changing its identity, execute a companion play from the same look, lose a player, identify a credible counter, adjust at halftime and finish a legal game. A reviewer can replay every decision through the physical and legal result with no hidden information, language model or coaching randomness. Rollback selects the existing policy and its original pins. No partial game may mix policy versions.
