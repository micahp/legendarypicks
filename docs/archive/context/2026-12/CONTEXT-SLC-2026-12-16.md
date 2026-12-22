# 2026-12-16 — Week 14 engine comparison and legacy configuration

Historical Central-time handoff reconstructed Dec 17. Not an approval, production change, or independent run.

## Benchmark scope and provenance
V1 Complete executed 15 actual Week 14 matchups × 10 seeds × 8 engine revisions (1,200 games), LP [3ac0f638](https://github.com/micahp/legendarypicks/commit/3ac0f638). Early partial report 605 games and matched 4-game slice not final prediction ranking. Revisions were 9eb885f, bc8b58a, 79af483, 523823a, 447572e, 469ff1d, c7c2005, 2e8b5a5. Retain engine revision versus SLC model identity distinction. The user requested actual box scores and advanced stats, not just winning predictions.

Subsequent published launcher shows legacy split/exact placement false, all policy flags false, overridden engine pin; bc8b58a received a coordinate workaround. Full games repeatedly call singleback_11, nickel_over, cover_1, slant-flat or inside zone. This cannot qualify the unified full-game architecture. Existing expanded pass and run policies already landed Dec 15 (9dba9bd9, 0c6f07b2, 6547425a). Use the canonical source and unchanged gate for future research, not bypasses. [Launcher evidence](https://github.com/micahp/gridiron-physics/blob/b8115fd/docs/evidence/week14-engine-compare-2026-12-16/launcher/runner.py).

## Evidence and interpretation
Early PR #37/38 audit found excessive drives, short drives, boom-or-bust rushing and weak passing. Kicking improvement increased scoring, revealing offensive issues rather than creating all of them. Week 14 main ran about 61 points/team and zero sacks; full stats and corrected definitions published Dec 17. No engine close to real football on the initial slice; do not rank predictive ability from four games. Keep historical benchmarks and source/model snapshots immutable.

Witness mining should reuse original calls across engines and include passing, catching, rushing, kicking and special teams. [Gridiron companion](https://github.com/micahp/gridiron-physics/blob/dev/docs/research/context/2026-12/CONTEXT-SLC-2026-12-16.md). No broad extra batch or production repin authorized by this context.
