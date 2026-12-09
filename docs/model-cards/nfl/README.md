# NFL sequence model registry

[All model cards](../README.md) · [NFL league card](../nfl.md) · [Architecture](../../architecture/README.md)

Read model cards by identity, not by branch or informal version number. All entries below are research; this is not a release authorization.

| Model | Mechanism / distinction |
|---|---|
| [SLC V1](slc-v1.md) | Historical conditional row sampling; full-stack score/clock playcalling, team outcome ratios, formation, coverage, player shares/conditioning, QB and label layers, exact yardline and streak features. |
| [SLC V1.5](slc-v1.5.md) | Full-stack historical sampler; distinct frozen source policy from V1. A season-adaptation N0=4 control appears in the November 12 bounded comparison; do not assume every V1.5 package has that configuration. |
| [SLC V1.6](slc-v1.6.md) (ALT - cond. pass lbl, xct dist + yrd, + sack suppress. fix) | Conditional pass labels, exact-distance yardage, season adaptation; removes coverage-outcome layer relative to V1 stack. |
| [SLC V1.7](slc-v1.7.md) | V1.6 candidate with penalty proposal and enforcement under a research ruling policy. |
| [SLC V2](slc-v2.md) | Frozen V2 statistical full-game model adds participation lineup, snap-count update, kicker-specific field goals, backoff/blocker fixes, season adaptation and RNG v2; source pin distinct from moving slc-v2 branch. |
| [PBV1](pbv1.md) | Personnel-package sampler on HPV1 historical NFL scrimmage records 2022–25. Cell = run/pass, down, distance bucket, red zone; shrink cell counts to parent (play family, down), K=20. Observed support only. Label-only and off controls are distinct; not an executable playbook. |
| [V1 Pure](slc-v1-pure.md) | Minimal historical control |
| [V2 Pure](slc-v2-pure.md) | Separate intended control; exact identity not recovered |
| [V2 Simplified / support-aware / soft](slc-v2-simplified.md) | Optional row-conditioning experiments |
| [CEG](ceg.md) | New events from conditional distributions, no historical rows at inference |
| [V1 Complete](slc-v1-complete.md) | Autonomous 22-player physical execution; incomplete |

Frozen source policy: [Executable registry at e0d3f603](https://github.com/micahp/legendarypicks/blob/e0d3f603/scripts/nfl_sequence/slc_model_registry.py). This documentation is an index, not a replacement for the manifest. V1 points / EPA / Elo and Spec B are separate NFL model families.

### Current V2 export candidates

The dev registry also provides `v2-frozen-tnf` (source fa8c2ff9) and the three named [conditioning candidates](slc-v2-simplified.md) (source a0427d65). These preserve the old `v2` identity; use one output registry directory per exact matchup snapshot. Candidate export and runtime acceptance must pass before a full batch. Do not use `--all` as today's campaign selector: it also includes unrelated PBV1 controls.

### Reconciled source candidates (December 6)

The [dev registry](../../../scripts/nfl_sequence/slc_model_registry.py) now defines `CURRENT_MODELS` and distinct `-reconciled` identities for the current moving model source revisions. `slc_cli.py pack build --current` selects that campaign, not historical PBV1/old-package controls. Frozen TNF V2 stays unchanged. Source revisions and configuration are explicit; actual real-data pack builds, portable smoke and parity remain unverified. V1.7 penalty-enabled is research-only: the verified mechanical research scope is separate from forecast acceptance and the maintained launcher requires `--include-research-penalties`. Use `--source-repo` to materialize exact source commits from a single local Git repository, or the explicit source-root environment overrides. Completed exports are registered individually; an incomplete campaign returns nonzero. A mechanically complete research game is not an accepted forecast.

### Prepare and export the current campaign

`slc_cli.py pack build --current --snapshot SNAPSHOT --source-repo REPO --artifact-dir INPUTS --out-dir OUTPUT` is the build entry point. Use the centrally provisioned `lp-python` runtime, a frozen DB via `SLC_SOURCE_DB`, and one output registry per exact matchup snapshot. Saved `--family-config CONFIG` arguments are optional recovery inputs, not inherited model policy; repeat for each family if needed. The build searches the explicitly supplied input directories, saved-config directories, and the snapshot/output parent for matching artifacts. It rejects ambiguous local bytes and checks saved hashes, including when paths move between hosts. Target-specific streak and snap-count validations remain active.

Source-owned playcall/penalty files resolve from the pinned checkout, not the coordinator branch; the V2 participation field is matched against the known admitted field digest (or an explicit saved digest). The pinned V1.6/V1.7 materialized history builder runs on demand and caches by database identity and classifier code in `prepared-history` next to the package output. The engine independently revalidates the history on load. Keep adequate disk headroom.

The current campaign defaults to `--score-source-policy latest`: reuse a locally cached, hash-verified Parquet release if it passes the pinned engine's cutoff-game coverage check, otherwise automatically acquire the rolling NFLverse Parquet asset from publisher metadata, verify its digest and cache its provenance. Saved family configs do not freeze the current campaign to obsolete score releases. A post-cutoff publication is permitted for cutoff-filtered reconstruction, explicitly recorded in the package and run as `cutoff_filtered_reconstruction` with forecast eligibility false. The model still selects historical games using its existing cutoff and excludes the target. `--score-source-policy as-of` requires pre-cutoff publication (local Parquet manifests or eligible rolling asset); `pinned` retains exact explicit-input reproduction behavior. Neither policy installs R, reads RDS, nor changes the runtime lock.

`--check-inputs` is a read-only local-input diagnostic, not the preparation step: source checkout resolution and history generation happen during build. A nonzero diagnostic may include inputs that the actual build prepares automatically. Use `--prepare-inputs` for the actual preparation path across the selected pinned sources without invoking the compiler. This may write the generated history cache and temporary source checkouts; it is not a smoke test. Snap-count discovery filters by exact target season/week and both teams before rejecting ambiguous bytes; conflicting saved/environment hashes are rejected. The regular build runs the same preparation automatically. Successful packages retain their source and input hashes; an incomplete campaign remains nonzero. Retrying `--current` verifies and reuses already registered packages only when the exact snapshot file and frozen DB digests, model pin, resolved artifact digests, package digest and embedded manifest agree. Older registry entries without those input identities remain immutable and cannot be silently reused; use a separate output registry. Real-data exports, exact portable parity and matchup smoke gates must be verified before launching a batch. No new model pins or treatment defaults are implied by preparation.

December 7 score-source repair: V1.6-reconciled and V1.7-reconciled now require the same explicit current-season score file/hash inputs as V2. V1.6 already supported these arguments at `42cc6e60`; V1.7's current candidate advances from `a496d5ff` to [`60980da1`](https://github.com/micahp/legendarypicks/commit/60980da1224c035cc2f9d631db2de262c92f0451) solely to port the V1.6 source-selection, coverage, hash and replay-argument wiring. No penalty policy, season-adaptation weights, frozen model pins or historical package files are changed. The old candidate source remains available at its original SHA; a package from it cannot be reused as the new pin. Host execution and parity are pending.

The December 7 rolling Parquet publication may be used for the December 6 cutoff-filtered reconstruction. Exact historical publication is a different requirement. Keep the original pre-cutoff captures for exact reproduction; do not backdate newer data or present a reconstructed run as an original forecast.

### V1 Complete source route

V1 Complete is part of the current model catalog but not the statistical pack campaign. The canonical registry's `AUTONOMOUS_MODELS` pins the LP and Gridiron repositories; `slc_cli.py autonomous --help` exposes the existing strict launcher through those exact source revisions. See [V1 Complete](slc-v1-complete.md) for the unresolved transition/score gates. This source route requires the frozen DB and matchup inputs and is not an exported .slcpkg.

## Visual architecture reference

| Question | Diagram |
|---|---|
| What is shared across SLC, CEG and V1 Complete? | [Family comparison](../../architecture/README.md#model-family-comparison-visual) |
| How does a historical-row simulator run? | [SLC execution](../../architecture/SLC.md#historical-row-execution-visual) |
| How do legacy, simplified, support-aware and soft filters differ? | [Conditioning methods](slc-v2-simplified.md#conditioning-methods-visual) |
| How does CEG fit and generate events? | [CEG training, scrimmage and player flows](../../architecture/CEG.md#ceg-training-versus-execution-visual) |
| How do autonomous football players produce outcomes? | [Gridiron execution](../../architecture/GRIDIRON.md#v1-complete-execution-visual) and [role controllers](../../architecture/LIQUID-AI.md#reactive-controller-architecture-visual) |

Each diagram distinguishes historical, implemented candidate, and target architecture. Update the relevant diagram when execution ordering, model inputs or outcomes change.

For fixed-layout architecture and physical geometry, see the [SVG schematic gallery](../../architecture/diagrams/README.md).

### Portable package acceptance (development)

PR [#51](https://github.com/micahp/legendarypicks/pull/51) integrated the compiler and offline runtime. Use the single maintained compiler and runner on dev; a successful build smoke is not exact parity or forecast adoption. The parity comparison must use a nonempty, explicitly planned valid seed cohort; diagnostic failed-record comparisons do not certify the model. See [batch acceptance](../../API-AGENT-GUIDE.md#mandatory-model-readiness-and-batch-launch) and the [consolidation ledger](../../reports/BRANCH-CONSOLIDATION-2026-11-27.md#portable-packaging-reconciliation).

Frozen registry identities remain unchanged. The initial source-availability blocker on 2026-11-27 was resolved by recovering the original commits from local feature branches. GitHub independently resolves [V1.5 `2eab8a89`](https://github.com/micahp/legendarypicks/commit/2eab8a89efffad23c00a1d451ac80e856579ac5a) and [V1.7 `1ca59e0d`](https://github.com/micahp/legendarypicks/commit/1ca59e0d038b594b87c0dd5b4c78b0711b022043); restored refs `feat/overtime-required-v15-2026-11-18` and `feat/overtime-required-v17-2026-11-18` match the full pinned SHAs and must be retained. Full family offline parity and model-specific release gates remain pending.


### Historical automatic portable execution from finalized snapshots (December 7)

`slc_scheduled_runs.py` consumes the existing cutoff scheduler's verified READY markers (not slate previews), validates capture identity, freezes the authorized SQLite source once per snapshot, resolves the exact sibling kicker artifact and builds previous-week snap counts from digest-verified NFLverse Parquets. It dispatches each current model through `slc_cli.py pack build --current --current-model ... --reuse-registered` and the maintained `run_portable_batch.py` smoke and seed gates. All ready games are admitted before execution, then interleaved by model; an admitted game remains queued after kickoff. A failed model does not suppress unrelated models. Registered immutable packages and completed runs are reused, failed builds retried on subsequent checks, and failed/partially executed seed batches are not automatically rerun. A host-local lock prevents duplicate launch. Source revisions remain labeled. `latest-status.json` and per-model logs/manifests show exact blockers. The service/timer templates under ops/systemd require one-time host provisioning of the canonical lp-python PATH and /etc/legendarypicks/slc-automation.env (SLC_CAPTURE_ROOT, SLC_DATA_DB, SLC_AUTOMATION_OUT, SLC_AUTOMATION_SEEDS, SLC_AUTOMATION_WORKERS). No host activation, API publication, distributed execution, or V1 Complete route is claimed. The scheduler selects upcoming captures by default; past replay is explicit. Do not install/enable on the fast host without approval. Real-data integration and wall-clock performance remain to be measured.


### December 7 cutoff and kicker follow-up

The score-source preflight records both the actual frozen snapshot capture and the pinned model's T-90 season-adaptation cutoff. A later pregame snapshot does not increase the model's historical observation set; an earlier snapshot is accepted only if the engine would not add a game. Strict release publication must precede both boundaries; latest-mode revisions remain labeled. Kicker discovery recognizes matchup-specific filenames, validates pre-season fit, target week/team assignment and available frozen roster/evidence, prioritizes exact matchup scope and treats copies with identical fit and target assignments as equivalent. Genuine conflicting target assignments are not silently chosen. No model pins, snapshot bytes or runtime dependencies change. Real host replay remains unverified.


December 7: the current exporter derives the legacy V2 kicker input from the sealed PK role already present in roster resolution and a shared pre-2026 historical fit (202 kickers). Current snapshot construction and automatic dispatch no longer build or require separate weekly/matchup kicker tables. Only the frozen legacy engine ABI requires a transient content-addressed assignment adapter. Historical pinned reproduction retains its original explicit inputs. Unknown historical kicker ability retains the engine's existing league-curve fallback. No changes to model pins or probability fit. Host acceptance outstanding.

December 7 H/I: current V2 static participation asset is explicitly registered, resolved from the pinned source path and verified by digest, not discovered in weekly directories. Ordinary current retries skip input preparation for exact registered packages. Historical pinned input overrides remain available. Packaging retains existing shared-pool and memo omission; optional streaming per-attribute measurement adds no model state. Real host execution/parity pending.


### Source-first execution (December 8 refactor candidate)

The statistical CLI now separates the installed model, prepared inputs and execution. The model source is installed once per exact commit; it contains no matchup snapshot. Input preparation produces a small immutable manifest referencing the independently acquired/frozen artifacts and their digests. Execution consumes that manifest, rejects missing/changed required inputs, and uses the maintained source driver with a first-seed smoke, full seed census and roster postflight. It does not build a portable package or resolve new data during execution.

```sh
lp-python scripts/nfl_sequence/slc_cli.py install --model MODEL --models-dir SOURCES --source-repo REPO
lp-python scripts/nfl_sequence/slc_cli.py prepare --model MODEL --models-dir SOURCES --snapshot SNAPSHOT --db FROZEN_DB --cache-dir CACHE --artifact-dir INPUTS --out INPUT_MANIFEST
lp-python scripts/nfl_sequence/slc_cli.py run --models-dir SOURCES --inputs INPUT_MANIFEST --seeds N --out RUN_DIRECTORY
````

The eight current registry IDs are supported as source candidates, not yet accepted real-data runs. V1 Complete continues to use its existing autonomous command. Existing statistical engine source commits, treatments and historical pack contracts are unchanged. The candidate scheduler now installs source once per distinct commit and calls prepare/run instead of pack build/run_portable_batch; it refuses to reuse the previous portable campaign directory or silently accept multiworker execution. The live host is unchanged. This removes mandatory packaging in the candidate execution path but does not yet split reusable historical Reference construction from matchup-time adaptation in the pinned engines. See [architecture](../../architecture/SLC.md#source-execution-boundary-december-8-refactor-candidate) for limitations and acceptance requirements.
