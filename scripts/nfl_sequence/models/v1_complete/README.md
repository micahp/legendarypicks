# V1 Complete — same-checkout migration candidate

Source origin: LP `bd13a9acd4ab5868f2b99bc3161e20c44c4dea66`; Gridiron remains `2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19`.

This is an incremental compatibility boundary, not the final shared architecture. The nested layout retains the existing model's relative artifact paths, unqualified imports, pinned contract bytes and runtime checks. Only the inspected autonomous runtime modules and required source-owned fixtures are included; no entire branch history, unrelated site/backend code, model package, or weekly data is copied. Temporarily duplicated shared components must be reconciled against canonical equivalents through matched-seed tests before retiring the old source route. Optional statistical-policy paths in this subset are not admitted; this candidate uses the ordinary autonomous launcher defaults only.

From the same clean checkout, use the existing `slc_cli.py autonomous` invocation with `--model v1-complete-integrated` and the same explicit frozen inputs and pinned Gridiron repository. No LP worktree or model branch checkout is created for this candidate. The run is explicitly research and its provenance records the canonical checkout commit under the integrated model ID. The historical `v1-complete` registry entry is unchanged.

First gate: dependency import and focused component tests in the locked environment; then actual preflight and a single complete game using the same frozen inputs and seed as the admitted reference. Compare records excluding intentional provenance labels. Preserve all failures. No forecast promotion, no engine repin, no deletion of old branches, and no claim of all-model consolidation until those gates and the remaining statistical model migrations pass.
