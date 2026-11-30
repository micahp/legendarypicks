# Phase 7: prove execution before calibration — 2026-11-28

**Scope:** same consolidated `research/football-state-reducer-2026-11-28` branches. Do not merge, repin production, modify frozen package, change historical inputs, start calibration, or add cross-play learning. This is a research-only run. The exact research engine pin is 183fa973bb4741dbacaee64483bdd73f7229191a; it adds the positive gate and CI only, no physics behavior change relative to aa3e9db2. LP source includes the phase 1–6 candidate and explicit coaching/clock repairs. Read the repository guidance and [limitations](../rules/AUTHORITATIVE-FOOTBALL-REDUCER-2026-11-28.md).

## What was actually demonstrated

Gridiron [CI 46182622045](https://github.com/micahp/gridiron-physics/actions/runs/46182622045) passed the new fixed-seed positive assigned scrimmage gate and the full autonomous regression. Synthetic, unchanged profiles, real 22-player assigned executor, shared snapshot, exact placement. Known positive run seed 5 produced 2.317 yards in each direction. Passing seed 1042 produced a 55-yard TD in direction +1; seed 4 produced a 45-yard TD in direction -1. Fixed sweep 0–31 per cell: 28/32 positive runs in each direction; 12/32 positive completed passes in each direction; 128/128 resolved. Four deterministic witness traces and every attempt are in the CI artifact. No NFL frequency calibration or named-roster proof.

## System corrections and non-claims

* The pre-phase mapper's dead-ball placeholder is zero, **but E1 already uses the pinned SnapClock model** to draw huddle/ready-to-snap time after live execution. Excessive incompletions legitimately stop that clock. Do not add artificial dead time to incomplete passes. The exact candidate now uses actual whistle time for Q4/OT OOB restart, follows Q4 timing in regular-season OT (NFL Rule 16-1-3(e)), records the historical Q4 timing proxy and measured/proposed interval separately, checks that interval independently, and does not label ordinary first downs as requiring a next-snap clock restart. This is not full clock-rule closure.
* Replace disconnected fourth-down expected points / go and make probabilities with a deliberately simple research control policy: late deficit >3 go, <=1 yard go, <=40-yard field goal, otherwise punt. The 40-yard and one-yard choices are authored controls, NOT estimated engine success probabilities, NFL-optimal coaching, or a fix for bad kick execution. No tuning to DEN–PIT. Conversion choices in the exact candidate use the scoreboard, not the fabricated expected-value comparison. Preserve legacy control.
* No physical parameter changes are justified by the synthetic capability gate alone. A large synthetic vs named-roster gap implicates the actual named inputs, assignment/coverage, reaction/throw/catch, blocking, or attribution path. Trace that difference with the same seeds before editing. Do not manufacture a catch, yardage, tackle, or FG make, widen contact merely to force positive results, or disable defenders.

## Required outputs and order

Use unique output folders, immutable exact hashes, full stdout/stderr, no replacement seed. Report attempted, completed, blocked, reconciliation-failed, and all denominators. Return a report with links to raw files and exact git/package/input SHA-256s. Use the existing fast-host snapshot and the original pre-phase run manifest to recover **all** input paths/hashes and HE/paired-RNG settings. The original report is LP `dd6e6c44`, `docs/research/week12-thanksgiving-blackfriday-slc-2026/REPORT.md`. Snapshot file SHA256 `af7d7ad6b18bf2e2c528848655620b2eb9b817e5f1724cb03f054849db383293`; its internal logical snapshot SHA is different. Baseline LP `5564a0c0a03104c167c03d859a43858039b8f9bf`, engine `1cb375c6d95bdb24caea263f5d41801016ef173f`, pack `1ae5b6848b8973ddff7fe74dba7bc079607457fdae07ca5a3e8bdcbc5c61c33a`. Do not use a registry package that silently carries an old engine or old Python code.

### Gate B0 first: named-roster positive execution, before any full-game batch

1. Checkout candidate LP and exact pinned engine; verify clean trees and record SHAs. Re-run `node scripts/verify-positive-scrimmage.mjs <unique-output-dir>` from Gridiron. Preserve all attempts and full witnesses.
2. On the fast host run the new `python scripts/nfl_sequence/verify_named_scrimmage.py --help` then invoke with the **same** frozen DEN–PIT inputs. Provide `--snapshot --participation-field --participation-sha256 --playbook-dir --playbook-manifest --engine-root --rating-profile --output` and original `--participation-snap-counts --participation-snap-counts-sha256` or explicitly `--no-participation-entry-current` only if original used it. Use `--allow-unverified-snapshot` only for the original explicitly authorized research replay; do not modify snapshot verification. This probe uses seeds 300001–300032 in each cell: two teams × two play families × two field directions = 256 isolated snaps. One pre-snap family fixed per cell, actual personnel selection and named ratings, same default assignments and exact transport. No inter-snap history. Output manifest, attempts.jsonl, summary.json, first deterministic full trajectory witness per cell. Need at least one positive legal pass and run for each team and direction. Stop if any cell lacks a witness; report every attempt and actual blockers.
3. If named-roster capability fails or is very weak, compare full stored calls against synthetic witnesses. Replay identical calls on frozen and candidate engines; compare QB reads/throw target and flight vs receiver catch envelope, eligible receiver recognition, contact attempts, blocking and pursuit, actual velocity, handoff and runner gap decisions. Report first broken layer, event timing, and paired before/after evidence. Separate mapping from execution by reporting raw vs typed event and legal state. No rating sweep or target-success adjustment. Keep all named-player calls, including unsuccessful attempts. Produce a complete real positive witness before proceeding; further systematic defects require targeted fixes and unchanged-control regressions.

### Gate A: legal correctness

Use `simulate_autonomous_gridiron.py --help` and the original frozen paths above, plus its `--db` when needed. Run exact candidate with `--exact-legal-placement`, separately requested single seeds **300016, 300074, 300091, 300097** and successful control seed 300001. Do not use `--games 100` for diagnostic attempts: the strict batch runner stops after its first invalid seed. Single-seed files preserve actual failure results; capture any exceptions and keep the raw input/call/trace. Use `--preflight-only` first. Check raw record independent report status, `validation_error`, all guards, exact penalty/goal-line geometry, final score/clock, 22-player assignment evidence, box-score and player identity checks. Run `python scripts/nfl_sequence/evidence_e2/legality_check.py <seed-json>` independently. Require 5/5 acceptance, not merely "completed"; do not clear unresolved phase 4/5 flags. Return per-seed before/after blocker table and first divergent legal transition. If any fail, stop and fix the first root cause without loosening validation. Note the changed coach/clock can change the full seed trajectory: replay the original blocked *play* from retained pre-phase archive to verify the actual boundary defect separately.

### Gate B: gameplay causality, not NFL tuning

After B0/A, use the stored pre-phase raw archive `/root/runs/week-12/smoke-v1-complete-20261128/den-pit-5564-100-attempts.jsonl.gz`. On paired representative actual named calls and one accepted full game, report ordered pass funnel (called passes, throw/scramble/throwaway/sack, catch attempts, contacts, completions, interceptions, DPI, positive gains); designed run funnel (snap, handoff, gap read, engagement/shed, tackle and fumble); kicking launch, speed vs power limit, block, plane crossing/height and make/miss; clock measured live, proposed legally running dead time, charged time by event, stop reasons; fourth-down/try decisions and actual execution. Distinguish true sack zero from missing attribution; count fumbles/turnovers by possession. Return full raw traces and first-layer causal findings. Compare controls and candidate with same calls; changing seed trajectory is not causal proof. Stop on unphysical or unsupported behavior, do not proceed just because isolated positive plays exist. No NFL target-frequency fit yet.

### Gate C: only after A and B gates pass

With exact candidate and original pre-phase frozen inputs, run seeds 300001–300100, each once, preserving every blocked/rejected result. Use single-seed invocation per seed and a manifest with exit codes rather than changing strict batch semantics. Start sequential smoke then bounded workers subject to measured RSS. Preserve raw JSON/JSONL.gz, summary, player/team boxscores, seed-specific blockers, proof of input hashes, runtime/RSS. Compare with pre-phase 96/100, DEN/PIT completion 1.07%/0.35%, pass attempts 87.24/82.73, rush 47.75/43.55, punts 17.94/14.52, FG accuracy 12.20%/12.40%, score 10.50/19.53. Report complete vs blocked counts; per-seed delta and valid intersection; no survivor-only claims. Include score, snap/clock, completion/interception/sack, rush, fumble, kick and penalty distributions; compare against independently specified historical NFL reference distributions and statistical SLC controls, not targets fitted to this single matchup. Calibration is a separate authorization after structural and causal gates; no parameter search or model promotion in this run.

## Still unverified

The named-roster probe and full-game gates have not been executed in this chat: original host artifacts are not accessible through the GitHub connector. The new probe is source-level implementation; confirm it runs on the host before treating any output as evidence. Existing phase 4–6 limitations remain binding. The positive synthetic run and pass gate proves capability only, not realism, and the baseline policy changes do not solve physical throw/receive, blocking or kicking defects without paired named-call evidence.

## Passing breadth amendment

A single explosive gain is insufficient. In addition to the prior run/pass witnesses, classify physical completed gain as short [1,10) yards, medium [10,20), or explosive >=20. Separately record air yards from the LOS to actual catch point and yards after catch from that point to terminal spot; air-depth bins behind LOS, [0,10), [10,20), >=20. Never classify depth from route name or total gain. These are authored diagnostic bins, not calibration targets. The synthetic gate sweeps the same unmodified profiles with slant-flat, curls and four-verticals, man and zone coverage, both directions, seeds 0–63 in every cell (768 extra passing attempts). It requires a clean short, medium, and explosive gain in each direction, and retains deterministic witnesses and all attempts. The named probe retains the original 256-attempt fixed population and now requires a short and medium legal completion for each side/direction, plus positive runs; explosive witnesses are reported but not required on the named probe. Missing bins are blockers, not an invitation to cherry-pick more seeds or weaken pursuit. Record air/YAC distributions even for successful bins. Distinguish gain capability from mean completion or NFL calibration.

## Committed snapshot inventory

LP dev includes `docs/research/cutoff-snapshots-2026/` (weeks 1–11), `docs/research/walkforward-2026/snapshots/` (weeks 1–10), and `docs/research/model-snapshots-2026/` (weeks 9–12). At the inspected dev tree, Week 12 contains CHI–DET and GB–LA model snapshots, but no matching DEN–PIT frozen snapshot. The report branch has DEN–PIT results and the snapshot hashes, not the snapshot file itself in its tree. The consolidated branch predates those snapshot collections. Retrieve a matching file from its pinned source ref rather than merging unrelated dev changes into the candidate. Confirm the exact pre-phase file hash (not only game ID or internal logical hash), resolved roster, ratings file, participation field and snap-count hashes, playbook files and manifest. A snapshot alone is not a complete V1 Complete execution package. Do not invent named ratings or roster eligibility; if the DEN–PIT file is on a different ref, use it after hash verification. If using another committed matchup for a supplementary named probe, explicitly label the different snapshot and keep it separate from paired DEN–PIT comparisons.

## Passing breadth follow-up — measured evidence and adoption scope

Baseline [Gridiron 7f615c04, CI 46183432407](https://github.com/micahp/gridiron-physics/actions/runs/46183432407): 768 fixed passing attempts; 227 raw catch-event plays; 129 clean positive completions (0 short, 5 medium, 124 explosive); mean gain 44.550 and mean YAC 35.204 yards on clean positives. The expanded gate failed. The trace of seed 1042 shows the man defender 5.55 m from the receiver at the catch, followed by fresh possession search and first broken tackle 3.2 s after the catch. All the old 45 slant-flat man clean completions were explosive. This is a post-catch pursuit and call-breadth warning, not a pass-frequency estimate.

Candidate [Gridiron 9044efc1, CI 46183845876](https://github.com/micahp/gridiron-physics/actions/runs/46183845876) passed the stricter gate in both directions, frozen unassigned parity and all autonomous regressions. Replace the assigned post-catch fixed lead steering point with a bounded constant-velocity intercept computed from the *delivered* carrier estimate and defender's own speed; the 1.5s prediction horizon is authored, not fitted to NFL data. Preserve observation delays, contact rules, tackle probabilities, ratings and turnover-return control. No forced outcomes. A separate flat-first pre-snap call changes only QB read order to prioritize the already-authored flat route; it does not prescribe a target or gain.

Same 768 calls/seed matrix: 227 raw catches (unchanged); 125 clean positives, 0 short, 5 medium, 120 explosive; mean clean gain 30.418 yd (baseline 44.550). This is directional evidence of improved pursuit, not closure of excessive YAC. Additional 256 flat-first calls: 130 raw catches, 126 clean positive, 22 short, 65 medium, 39 explosive, mean clean gain 17.185 yd. Deterministic clean short witnesses: man flat-first seed 10 direction +1, 2.163 gain (2.163 air, 0 YAC); seed 1 direction -1, 1.348 gain (1.348 air, 0 YAC). Medium curls: seed 44 man direction -1, 12.496 gain (10.602 air, 1.894 YAC); seed 4 zone direction +1, 19.361 gain (8.637 air, 10.724 YAC). Run seed 5 unchanged +2.317 both directions. Full CI artifacts retain calls, events and tick traces. The short gain witnesses come from the additional pre-snap call, not from a claim that the default slant-flat path now has short completions. That default path is still a blocker for realistic full-game play selection and distribution.

The LP research engine pin is advanced to 9044efc1ba3c7a3b858c3c301d6ca0ed8d1415a1; frozen production pin unchanged. Named probe now retains the original 256 default attempts and adds 256 flat-first/curls attempts, **512 total**. For each team/direction, require positive designed run and short/medium legal completed gains over predeclared pass concepts; preserve by-concept counts, including the default path and all failures. Named probe and full game gates remain unexecuted. A full-game call-selection redesign is a separate task; do not silently switch all game calls to flat-first or fit concept weights to this fixture. Before Gate C, test the actual default game call selection and diagnose the remaining excessive YAC. Supersedes earlier 256-attempt-only scope and earlier exact pin in this runbook.


## Play-selection breadth candidate — research control, not calibration

The exact-placement ordinary scrimmage path now chooses a named executable pass
concept after personnel and family selection, using an independent seeded
domain. Four equally supported alternatives: slant-flat, flat-first (same
diagram, changed QB progression), curls, four verticals. It attaches the actual
existing engine assignments before execution, records selection policy, eligible
set, seed and selected concept in decision/provenance evidence, and verifies
the assignment protocol at startup. The historical no-assignment fallback and
frozen engine pin are unchanged. No new routes or physics, no historical
outcomes, no probability or rating tuning. The named probe uses the same
assignment helper but retains its predeclared 512 attempts.

Equal support is an authored baseline, not a coaching model or a claim that the
concepts are equally appropriate at every field position. Ordinary run calls
remain inside zone; the fixed 11 personnel, fixed defensive coverage/front,
fixed snap and direction, WR role ordering and separate two-point try policy
remain unchanged. Do not interpret this as a complete playbook. In particular
the two-point path is not included in ordinary-scrimmage selection metrics.

### Required paired experiment before Gate C

* First execute B0 with immutable named inputs and all prescribed attempts.
  Report each concept/family/direction separately, including all failures.
* With the same actual pre-snap calls and named rosters, execute four pass
  variants for each of 32 seeds, two teams, two field directions, two shells
  (man/zone): 1024 attempts. Keep the same roster, seed, ratings, snap and
  geometry within each matched cell; vary only the concept (and shell between
  shell cells). Include clean short/medium/explosive gains, air depth, YAC,
  pass funnel, sacks, interceptions, penalties, and reconciliation failures
  by concept. No seed replacement and no historical post-snap input.
* On the full-game entry path use Gate A's five seeds; compare original
  533a4117 to this candidate with the same inputs and engine. Count all called
  ordinary scrimmage passes including failed attempts, by selected concept
  and actual assignment/read-order fingerprint. Report unique diagrams and
  progressions, coverage, formations, personnel, down/distance, field
  position, outcome and raw event/reducer agreement. Verify all four calls
  are reachable and that selected assignments really execute; do not count
  the generic wire label "assigned" as a concept. Preserve every blocker,
  and separately report tries. If full-game attempts fail early, use isolated
  matched calls and report the game gate as blocked, not passed.
* Keep frozen legacy mode unchanged; paired comparisons are diagnostic,
  not NFL calibration. If breadth still yields unrealistic results, isolate
  execution defects by concept before building a situational/team-specific
  selector. Do not optimize weights to hide poor execution. Further run
  schemes, coverage breadth and roster-role choice require their own
  executable witnesses. Stop before Gate C until A/B/B0 and breadth evidence
  pass.

Source-level candidate; host execution and named-roster evidence are pending.


## Playbook capability boundary correction — 2026-11-28

The Gridiron lab at 0fa53f9d completed only 768/864 attempts. All 96 pitch
calls failed, and no screen had a clean mechanism witness. Diagnostic CI
success was not acceptance. At 895cae90, the identical 864-attempt matrix
completed with 864 reconciled records; pitch recovery was executed but zero
clean airborne pitch acquisitions were demonstrated. The existing regression
suite passed; strict lab acceptance failed (230/432 cells without a positive
mechanism witness). RPO give/pass positive witnesses were 10/8. These are
synthetic mechanism experiments, not named roster or NFL-rate evidence.

Candidate 45d2dc71 shares the existing receiving contact geometry and
skill policy with backward transfers, coordinates screen protection release
and lead blocking, and checks the actual snap alignment with a seven-on-line
body-centre proxy. Alternate packages require explicitly declared player
positions. No claim of acceptance before CI results. Neither the existing LP
research pin nor the game-facing four-alternative selector is expanded.
Experimental lab calls and lab-only backward-pass/RPO attribution records
must not enter the pinned LP game reducer. This boundary is an admission
guard, not a substitute for implementing missing engine behavior.

Next: separate complete legal execution from clean positive witnesses,
verify the extended fixed seeds and first failing mechanism by coverage,
package, direction and play side, finish shared scrimmage phase/possession
and penalty adjudication, support real defensive and offensive personnel
mappings, then integrate actual play family and credited players into the
LP reducer and named-roster gates. Do not increase selector breadth or
calibrate rates to hide the engine defects. No production or research repin
until cross-repo acceptance.
