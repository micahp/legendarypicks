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

### Recover saved input configurations

`slc_cli.py pack build --current --snapshot SNAPSHOT --family-config CONFIG ... --check-inputs` reads explicit data arguments from previous family-run JSON and reports missing settings without compiling or writing packages. Repeat the config option per source family. The registry still supplies code and policy; no historical seed plan is inherited. Target-specific streak files are checked against the snapshot, snap counts must cover the matchup, saved input hashes are checked where present, and actual file and config hashes are recorded for successful packages. Omitted implicit artifacts remain blocked until supplied explicitly. V2 variants inherit explicit data paths only, not old treatment flags. Use distinct output registries for matchup-bound V2 builds. See [corrected TNF manifests](../../research/tnf-2026-12-03/corrected-runs/manifests/) for the actual host-local configuration locations. Input inspection is not an export, parity check, or proof of cutoff provenance.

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
