# Coaching week decisions · December 28, 2026

**Simulate how two staffs prepare, call plays and respond to each other. We do not simulate practice.** The last approved change removed the repetition budget. Other simplifications below remain proposals.

[Model card and reproduction commands](../model-cards/nfl/slc-v1-complete.md) · [Original implementation plan](https://github.com/micahp/legendarypicks/blob/d2bd8754a983e21152280a3de62e0b2220c7d27e/docs/research/DETERMINISTIC-COACHING-WEEK-2026-12-28.md) · [Booth observations](https://github.com/micahp/redzone-booth-intel/blob/a0bc874/principles/HOW-COACHES-PREPARE-2026-12-28.md)

## Decisions in effect

- Keep the work opt-in on `feat/deterministic-staff-week-2026-12-28` off dev in both repositories. No merge, production repin or forecast approval.
- [Legendary Picks 890745fd](https://github.com/micahp/legendarypicks/commit/890745fd88d7303c68836c981a8f857bad6671d1) owns scouting, weekly plans, both coordinators’ decisions, game management and memory. [Gridiron Physics 1dc31d05](https://github.com/micahp/gridiron-physics/commit/1dc31d05bc412551dbbd65db2568b0c55e71f81e) compiles assignments and executes the play. Preserve independent calls. A defense cannot read the current offensive intent. Record the evidence and alternatives behind each decision before seeing the result.
- Use deterministic rules and stable tiebreakers. No LLM or random coaching draws. Preserve the physics seed schedule for replay. Bind supplied scouting to the frozen snapshot and respect when evidence became available. Keep each staff’s history separate.
- [LP 372fbcfa](https://github.com/micahp/legendarypicks/commit/372fbcfa4df8c3b50f874ace601ceb0b5a08ce1a) supersedes the plan’s practice accounting. Removed spending, repetition thresholds and eligibility gates for plays, tags, checks and coverages. Ignore legacy `reps`. Supported calls remain available. Roster availability, execution support and game context still matter. No physics change was needed.
- Judge the reasoning and execution separately. The Vikings’ planned opener failed. Shakir broke two tackles despite the defensive plan. For a trait the scout team cannot reproduce, like Milton’s arm, prepare a contingency. Do not award a practice bonus or force a successful outcome.

## How the week works

| When | Staff responsibility |
|---|---|
| Monday | Review own weaknesses, opponent tendencies and unknowns. |
| Tuesday | Pick the side to attack, what to take away and what to concede. |
| Wednesday | Identify supported concepts, crowd-noise cues and contingencies for hard-to-reproduce threats. |
| Thursday | Set protection and route options, situational answers and late-clock roles. |
| Friday | Shortlist conditional opening calls. |
| Saturday | Review availability, alternatives and the opening sequence. |
| Sunday | Make final cuts, set tempo, call both sides independently and update from observed snaps. Review each series and reassess at halftime. |

The [ESPN Shanahan segment at 7:35](https://www.youtube.com/watch?v=YpmrsT035z0&t=455s) inspired one example. Friday favorites feed Saturday review with Klay Kubiak. Twelve runs and twelve passes describe that shortlist. Sunday has no 50/50 quota. A third-and-long can interrupt the script.

Keep the concept separate from its presentation. Flip direction, swap receiver assignments, read the flat first or keep the back in protection at the cost of an outlet. The current catalog supports four runs, nine passes and six defensive packages. The exhibition used five packages. Personnel is limited to 11 against nickel.

## What we observed

Same fictional Ridgeline State and Coastal Tech teams, synthetic scouting, four 15-minute quarters and seed 300001. The control used LP’s original family and fourth-down selectors with fixed assignments. Both arms used GP exhibition rules. These are the final comparison figures.

| RSU–CTU | Final | Events | Scrimmage | Concepts | Doubles | Sacks |
|---|---|---:|---:|---:|---:|---:|
| Control | 29–49 | 288 | 238 | 2 | 0 | 0 |
| Weekly staffs | 72–58 | 212 | 161 | 13 | 68 | 6 |

The control opened with an interception. The coached offense gained 5.9 on inside zone and 34.8 on slant-flat with the flat read first. On third-and-12 it interrupted the script for curls, gained 9.5 and settled for three.

**The counter.** After two WR2 targets, Coastal moved the free safety to WR2. Ridgeline already had a right jet sweep pending. Replaying the identical first 13 events and varying only coverage on event 14 produced 35.1 yards against the double, 18.8 against man and 13.8 against zone. All converted. This isolates one snap. Once game states diverge, equal seeds alone cannot isolate a coaching effect.

**Budget removal.** Both teams already had all 13 concepts. All 212 coached event states, decisions and outcomes matched after removal. Eight focused tests passed including legacy inputs and real server calls. Earlier engine checks validated 672 variants and executed 336 through unified physics.

## Scenarios to preserve

- Dallas–Jacksonville illustrates how predictability can change sides. With Lamb available, Dak had another answer. After Lamb left, Jacksonville could concentrate help on Pickens. The drive included a sack, a breakup and a fourth-and-eight scramble and incompletion toward Flournoy. Jacksonville won by six. Treat it as one example. The proposed receiver-absence study remains unrun.
- San Francisco–Kansas City is a design example. Show the same run look, observe linebacker commitment and consider a crossing route behind it. In reverse, extra protection costs a receiving option. On fourth down, consider score, distance and time remaining. These examples were not simulated NFL games.

## Still open

**Recommended removals, awaiting a decision.** Stop flipping direction automatically on repeats, penalizing repeated calls on either side, capping scripts at 24, retiring them after 32 offensive snaps and restricting recent evidence to six snaps. Keep exploiting an advantage while it works. Let observed responses justify changes. These rules remain in [the policy](../../scripts/nfl_sequence/models/v1_complete/scripts/nfl_sequence/coaching_week.py).

**Unvalidated assumptions.** Two targets make a double eligible, two stopped runs can trigger a side change, field goal range uses 55 yards and ranking weights are hand-set. The deterministic rotation selector and tempo shortcuts also need scrutiny. None is an established NFL rule.

**Limits on adoption.** The 130-point total and 68 doubles warrant a review of clock, possessions, explosive plays and defensive incentives. No evidence yet of improved accuracy. Full production NFL execution, roster and ratings propagation, scoring reconciliation, broader personnel, live injuries, pre-snap observations and automated scouting remain unverified or incomplete. The exhibition cannot establish those capabilities. Preserve existing admission gates.
