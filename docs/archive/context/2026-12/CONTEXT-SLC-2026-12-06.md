# 2026-12-06 — Canonical catalog and portable export recovery

[December index](README.md) · [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-06.md)

Retrospective daily record reconstructed December 15, 2026 (Central time). Linked commits establish recorded changes, not independently verified runtime success. Test results described as reported were not rerun. This archive is not an authorization to deploy, merge research, repin an engine, or change active model definitions.

![Canonical catalog and portable export recovery](../diagrams/dec06-context.svg)

## Context and decisions

Owner needed Sunday slate operational. [03750891](https://github.com/micahp/legendarypicks/commit/03750891) registers V1 Complete in canonical catalog, delegating to pinned source; ordinary Gridiron pin 2e8b5a5c retained and score-quality gate enabled. Conversation reports engine tree identical to Week 13 a535995, not complete runtime parity. Model branch heads reported slc-v1 0002ccad, slc-v1.5 ea5d357c, slc-v1.6 42cc6e60; consolidation/export not complete.

[601ae836](https://github.com/micahp/legendarypicks/commit/601ae836) registers reconciled pins without repinning controls; [5aaf0f46](https://github.com/micahp/legendarypicks/commit/5aaf0f46) campaign retains successful packages; [6edbb328](https://github.com/micahp/legendarypicks/commit/6edbb328) resolves saved family configs and missing settings; [33e2c314](https://github.com/micahp/legendarypicks/commit/33e2c314) relocated inputs; [818a1521](https://github.com/micahp/legendarypicks/commit/818a1521) provenance/cutoff regression tests; [fec760ec](https://github.com/micahp/legendarypicks/commit/fec760ec) documents current preparation. Initial attempt reportedly built zero packages, ~27 missing host-local settings/artifacts. --family-config/--check-inputs recovery is not proof of successful export. Preserve per-model input provenance and avoid duplicate large datasets.
