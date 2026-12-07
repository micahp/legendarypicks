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

For new score releases, put a local `score-source-manifest.json` (or similarly named score manifest) beside the archived release, with `path`, `sha256`, and actual `available_at_utc`. The exporter evaluates candidate manifests against the frozen snapshot cutoff and invokes Oracle's existing exact-engine coverage validator. A previously pinned file may still be supplied explicitly. Missing or unverifiable releases block; the exporter does not download today's mutable NFLverse data and label it prospective. See [corrected TNF manifests](../../research/tnf-2026-12-03/corrected-runs/manifests/) for archived input evidence.

`--check-inputs` is a read-only local-input diagnostic, not the preparation step: source checkout resolution and history generation happen during build. A nonzero diagnostic may include inputs that the actual build prepares automatically. Use `--prepare-inputs` for the actual preparation path across the selected pinned sources without invoking the compiler. This may write the generated history cache and temporary source checkouts; it is not a smoke test. Snap-count discovery filters by exact target season/week and both teams before rejecting ambiguous bytes; conflicting saved/environment hashes are rejected. The regular build runs the same preparation automatically. Successful packages retain their source and input hashes; an incomplete campaign remains nonzero. Retrying `--current` verifies and reuses already registered packages only when the exact snapshot file and frozen DB digests, model pin, resolved artifact digests, package digest and embedded manifest agree. Older registry entries without those input identities remain immutable and cannot be silently reused; use a separate output registry. Real-data exports, exact portable parity and matchup smoke gates must be verified before launching a batch. No new model pins or treatment defaults are implied by preparation.

December 7 score-source repair: V1.6-reconciled and V1.7-reconciled now require the same explicit current-season score file/hash inputs as V2. V1.6 already supported these arguments at `42cc6e60`; V1.7's current candidate advances from `a496d5ff` to [`60980da1`](https://github.com/micahp/legendarypicks/commit/60980da1224c035cc2f9d631db2de262c92f0451) solely to port the V1.6 source-selection, coverage, hash and replay-argument wiring. No penalty policy, season-adaptation weights, frozen model pins or historical package files are changed. The old candidate source remains available at its original SHA; a package from it cannot be reused as the new pin. Host execution and parity are pending.

A pre-cutoff NFLverse archive exists: [archive-2026-12-04 / play_by_play_2026.rds](https://github.com/nflverse/nflverse-data-archives/releases/download/archive-2026-12-04/play_by_play_2026.rds), asset 831272531, updated 2026-12-04T08:46:42Z, publisher digest `4ac0fb1d3e6ff2df219ec259268855c23388e81d1ea835055e2ded1a3a552e40`. Verify the RDS against that digest, convert losslessly to Parquet, record both digests and the original asset availability in the local score-source manifest, then run the existing Oracle coverage gate. The conversion timestamp is not the source publication time. Exact archive rows and target coverage are not established by the release metadata alone. Do not use final game results CSV as a replacement for per-play scores.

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
