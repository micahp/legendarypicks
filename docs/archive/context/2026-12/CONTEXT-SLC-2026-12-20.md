# 2026-12-20 — Pass protection evidence and Week 15 grading

[December index](README.md)

## Correction to the contact diagnosis

The [pass protection audit](../../../evidence/week14-admitted-arms-2026-12-19/pass-protection/README.md) compared six Week 14 configurations with 2025 tracking data. The correction at [ed4dd1ab](https://github.com/micahp/legendarypicks/commit/ed4dd1ab) used whole-play labels to identify blocker assignments and distance only to time contact. Real labeled pairs closed to 0.72 yards, withdrawing the earlier arm’s-length explanation. Unified execution left 19–24% unblocked, concentrated at the left edge, against 4% in the matched tracking sample.

## Where to resume

Trace the left-edge assignments before changing physical parameters. [4128c147](https://github.com/micahp/legendarypicks/commit/4128c147) records the causal investigation rule. The bridge reused checked playbook profiles by file identity ([94e361c9](https://github.com/micahp/legendarypicks/commit/94e361c9)). The grading tool added weekly directories and V1 Complete rows ([8f1c770c](https://github.com/micahp/legendarypicks/commit/8f1c770c)). Roster handling recognized traded-away players and gave verified overrides precedence over a conflicting name match ([5059b463](https://github.com/micahp/legendarypicks/commit/5059b463), [e3cd62b1](https://github.com/micahp/legendarypicks/commit/e3cd62b1)).
