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

Use Mermaid for control flow and state transitions; preserve meaningful wording, wrap long labels with explicit line breaks, and split overly wide diagrams. Prefer SVG if the geometry or node width must be exact. Use an opaque neutral background, readable labels, accessible title/description and relative image links. Review desktop and narrow rendered widths; no claim of renderer verification without inspecting the rendered output. Keep schematic geometry distinct from actual traces and measured units.

## Diagram visual style — owner decision (2026-11-30)

Text-based SVGs and architecture diagrams must use a flat, light presentation: a single white or neutral canvas, dark text, muted secondary text, generous whitespace, simple neutral arrows, and thin dividers only where necessary. Do not wrap every heading, stage, task or list in a colored rectangle, nested card, gradient or decorative panel. Use typography and alignment for hierarchy. A thin unfilled outline is acceptable only when it communicates a real boundary or comparison; semantic status colors and football field/trajectory geometry are allowed where they carry information. No dark dashboard styling for text-based documentation SVGs. Preserve all labels, caveats, accessible title/description and links when restyling. Render and inspect before claiming visual verification. The [projection error attribution diagram](projection-error-attribution.svg) is the reference style.

## Fantasy projection research

- [Projection pipeline](fantasy-projection-pipeline.svg) — provider methodology and opportunity-first forecasting.
- [Projection error attribution](projection-error-attribution.svg) — LP opportunity, Gridiron execution and reducer accounting; separate predictive and gameplay acceptance.
- [Source methodology and evidence](../../PROJECTIONS-METHODOLOGY.md).
