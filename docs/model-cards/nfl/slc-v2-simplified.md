# SLC V2 Simplified and conditioning arms

[Registry](README.md) · [SLC](../../architecture/SLC.md)

Research pin `41a759e3`, [conditioning implementation](https://github.com/micahp/legendarypicks/blob/41a759e3/scripts/nfl_sequence/slc_playcall.py#L766-L845). Same historical PlayCallSampler execution, with optional row conditioning mode disabled (Simplified), support-aware, or soft; legacy preserves original sequential filters. Disabled skips optional formation, coverage, streak, label, target role and exact-spot row filters, not necessarily upstream event-probability adjustments. Support-aware/soft retain optional conditioning differently; inspect [helper](https://github.com/micahp/legendarypicks/blob/41a759e3/scripts/nfl_sequence/slc_row_conditioning.py) and exact configuration. Not V2 Pure. No matched held-out results independently recovered here; no promotion. Reconcile with newer V2 personnel-first changes before integration.

## Reconciled export candidate — December 6

The original conditioning implementation has been reconciled with the current HE-enabled V2 source at [a0427d65](https://github.com/micahp/legendarypicks/commit/a0427d65c1fa8dc882d1bd2d2bb2ce51234cb116). The canonical dev package registry now defines `v2-simplified`, `v2-support-aware` and `v2-soft-conditioning` as distinct candidate identities, all with HE on and current/team/league streak layers off. Other layers, including point splits, are preserved. These are explicit working experiment defaults, not a winning-flavor decision. Build-time smoke must exercise the named method; runtime checks require the exact build snapshot. These are matchup-bound candidates, not interchangeable season-wide packages.

The registry builds all three reconciled flavors from code commit [7bbe522a](https://github.com/micahp/legendarypicks/commit/7bbe522a710b65b4cfa8d4fb9526c87debfdee4a). The reconciled source above is `a0427d65`; the registry does not build from it. On 2026-12-08, `v2-soft-conditioning` exported once for snapshot `2026_13_CIN_CLE`: one smoke-tested package (1 of 1 valid game, seed 300001), SHA-256 `0764f4ee6a9910590ae3e7b9b1d7935886921a329c394f2bcb8ef88a1bf1da4e`. `v2-simplified` and `v2-support-aware` have not been exported. No full-seed evaluation, portable parity or predictive adoption is claimed.

## Conditioning methods (visual)

**Legacy — sequential hard filters**

```mermaid
flowchart TD
 A["Mandatory eligible<br/>event pool"] --> B["Next optional filter"]
 B --> C{"Nonempty match?"}
 C -->|Yes| D["Keep matched subset"]
 C -->|No| E["Skip this filter"]
 D --> F{"More filters?"}
 E --> F
 F -->|Yes| B
 F -->|No| G["Weighted row draw"]
```

**Simplified — optional filters disabled**

```mermaid
flowchart TD
 A["Mandatory eligible<br/>event pool"] --> B["Keep all eligible rows"]
 B --> C["Retain base weights"]
 C --> D["Weighted row draw"]
```

**Support-aware — preserve adequate support**

```mermaid
flowchart TD
 A["Mandatory eligible<br/>event pool"] --> B["Intersect all optional<br/>conditions"]
 B --> C{"20 rows and<br/>ESS of at least 10?"}
 C -->|Yes| D["Weighted row draw"]
 C -->|No| E{"Optional filters<br/>remain?"}
 E -->|Yes| F["Relax the condition<br/>maximizing support"]
 F --> C
 E -->|No| G["Log insufficient support"]
 G --> D
```

**Soft — continuous contextual weights**

```mermaid
flowchart TD
 A["Mandatory eligible<br/>event pool"] --> B["Bound condition<br/>likelihood ratios"]
 B --> C["Shrink toward base pool"]
 C --> D["Combine by<br/>geometric mean"]
 D --> E["Multiply base weights"]
 E --> F["Weighted row draw"]
```

Support-aware checks both raw support and Kish effective sample size (ESS); the normalized relaxation score is the smaller of count/20 and ESS/10. If the eligible pool itself is insufficient, the algorithm relaxes all optional conditions and records the failure, not fake support. Soft defaults at the reviewed pin: ratio cap 4, shrinkage prior 25, unsupported conditions skipped, no optional hard exclusion. Legacy is order dependent: an earlier nonempty filter can prevent a later condition from ever applying. Simplified removes optional row filters, not mandatory event compatibility, cutoff, roster or legality constraints. These defaults describe [slc_row_conditioning.py at 41a759e3](https://github.com/micahp/legendarypicks/blob/41a759e3/scripts/nfl_sequence/slc_row_conditioning.py), not an adopted package.

### What to measure

Compare identical frozen input snapshots and seeds; measure candidate count, ESS, maximum weight share, order dependence, blocked seeds, football realism and out-of-sample Brier. A wider pool or fewer blocked seeds is not necessarily better predictive performance. CEG is a separate conditional generator, not a fifth row-filter mode.

For a fixed-layout comparison with the complete labels, see [conditioning-methods.svg](../../architecture/diagrams/conditioning-methods.svg).

![Four historical row conditioning methods](../../architecture/diagrams/conditioning-methods.svg)
