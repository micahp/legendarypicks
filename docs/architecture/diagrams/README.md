# Editable SVG architecture and football schematics

[Architecture](../README.md) · [Gridiron](../GRIDIRON.md) · [Liquid AI](../LIQUID-AI.md)

Standalone SVGs have explicit viewBox dimensions, box widths and label positions; they scale without rasterization. These are conceptual illustrations, not recorded simulation telemetry.

| Diagram | Purpose |
|---|---|
| [Model family](model-family.svg) | Full-label fixed-layout alternative to the shared architecture flow |
| [CEG fit/runtime](ceg-fit-runtime.svg) | Training/inference boundary and generated event lifecycle |
| [Conditioning methods](conditioning-methods.svg) | Four historical row-filtering alternatives |
| [Catch point](catch-point.svg) | Side view of catch-height versus ground-landing pursuit |
| [Player perception](player-perception.svg) | Assigned zone, observed cues and reachable catch opportunity |
| [Check-release](check-release.svg) | Protection, release and proactive contest eligibility |
| [Injury system](injury-system.svg) | Proposed injury occurrence, severity, availability and personnel lifecycle |

Use Mermaid for control flow and state transitions; preserve meaningful wording, wrap long labels with explicit line breaks, and split overly wide diagrams. Prefer SVG if the geometry or node width must be exact. Use an opaque neutral background, readable labels, accessible title/description and relative image links. Review desktop and narrow rendered widths; no claim of renderer verification without inspecting the rendered output. Keep schematic geometry distinct from actual traces and measured units.

## Diagram visual style — owner decision (2026-11-30)

Use visual judgment for each diagram. Prefer the simplest composition that communicates the information: typography and whitespace for simple text sequences; backgrounds, outlines and color when they clarify actual groups, boundaries, states, comparisons or reading order. Avoid gratuitous repeated or nested cards. Do not mechanically remove meaningful visual structure or apply one style to every diagram. Preserve geometry, labels, evidence caveats and links. Inspect the rendered result before changing existing visual assets or claiming visual verification.

## Fantasy projection research

- [Projection pipeline](fantasy-projection-pipeline.svg) — provider methodology and opportunity-first forecasting.
- [Projection error attribution](projection-error-attribution.svg) — LP opportunity, Gridiron execution and reducer accounting; separate predictive and gameplay acceptance.
- [Source methodology and evidence](../../PROJECTIONS-METHODOLOGY.md).
