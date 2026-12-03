# NFL injury simulation: Madden precedents and empirical evidence

[Handbook](../README.md) · [V1 Complete](../model-cards/nfl/slc-v1-complete.md#engine-handoff) · [Gridiron Physics](https://github.com/micahp/gridiron-physics) · [Implementation specification](../specifications/NFL-INJURY-SIMULATION.md)

**Status: research and proposed design, 2026-12-01.** We have considerably more information than EA would have had when developing Madden '95. Between historical play-by-play, individual participation data, injury reports, public tracking datasets and published epidemiological studies, there is a credible path toward a statistically grounded injury engine without requiring the NFL's proprietary Digital Athlete system. The objective is coherent football gameplay, not clinical prediction of a specific person's future injury.

## Historical Madden reference

| Edition | Documented gameplay | Evidence |
|---|---|---|
| John Madden Football (1988; home-computer manual) | Injury status, one-play fatigue absence, multiple-game absence persisted through saves | [Original manual, injuries](https://www.digitpress.com/library/manuals/c64/john_madden_football.pdf#page=26) |
| Madden NFL '95 (1994; SNES) | Over 70 injury types, automatic substitutions when incapacitated, recovery estimates, injury notices and reports; QB slide avoids tackle exposure | [Original manual](https://www.videogamemanual.com/snes/Madden%20NFL%2095%20%28USA%29.pdf#page=17), [manual transcription](https://www.notice-facile.com/en/manual/3158914/electronic%2Barts%2Bmadden-nfl-95) |
| Madden Football 64 (1997; N64) | Separate fatigue/injury settings, injury substitutions and injury reports, season context | [Original manual](https://www.emulation64.fr/pdf/N64%20-%20Madden%20Football%2064%20%28Anglais%29.pdf#page=24), [manual transcription](https://www.notice-facile.com/en/manual/2743258/nintendo%2Bmadden-football-64) |

LP already has a [Madden 64 mechanics audit, M1 and M12](https://github.com/micahp/legendarypicks/blob/a1e51103ff266c558abf5aff99ceddef38fecdf6/docs/research/MADDEN64-MECHANICS-MATRIX.md). Its static analysis of [roster_attribute_find](https://github.com/TheGh0stShip/Madden-64/blob/3f79881ce369abbba504c87eb3a6520af53c1cbf/src/code/roster_attribute_find.c) records an injury-status threshold controlled by a global flag. Later fallback passes omit that threshold: do not reproduce this weaker eligibility behavior. The injury byte's exact semantics, generation probability, collision dependence and fatigue coupling are unresolved. The manuals establish observable features, not EA's formula. Madden 64 is the immediate benchmark; Madden 2005/06 remains later research.

Controlled emulator studies (parallel, not a blocker): fixed edition/platform/mode/settings, CPU-vs-CPU repeated games, injury/fatigue toggle arms, quarter-length arms, run/pass-heavy and repeated-carry workloads, matched position/player ratings, save-state contact replay, return times and season persistence. Record seeds or reset method, actual snaps, injury counts and censoring. Inspect state fields and RNG calls only where available; do not claim recovered internals from screen observations. No emulator run was conducted for this note.

## NFL data and label reconstruction

| Source | Use |
|---|---|
| [nflverse PBP](https://github.com/nflverse/nflverse-data/releases/tag/pbp), 1999 onward | Injury text and play context |
| [Raw NFL PBP archives](https://github.com/nflverse/nflverse-pbp/releases) | Injury announcements and updates lost in cleaned rows |
| [Participation](https://nflreadr.nflverse.com/reference/load_participation.html), 2016 onward | Exposure, subsequent snaps and return; check source/year completeness |
| [Injury reports](https://nflreadr.nflverse.com/reference/load_injuries.html), 2009 onward | Body part, history and availability, not necessarily onset |
| [Snap counts](https://nflreadr.nflverse.com/reference/load_snap_counts.html), 2013 onward | Workload and missed participation |
| [NFL Playing Surface Analytics](https://www.kaggle.com/competitions/nfl-playing-surface-analytics/data) | InjuryRecord, PlayList, PlayerTrackData; selected lower-limb injuries, surface, speed and direction, days missed |
| [NFL Punt Analytics](https://www.kaggle.com/c/NFL-Punt-Analytics-Competition/data) | Special-teams concussion evidence |
| [Clinical surveillance study](https://pubmed.ncbi.nlm.nih.gov/32485114/) | Lower-extremity rates per player-play |

Reuse LP's existing history loader, PBP, historical injury and participation tables, FTN charting and snap counts; see [data inventory](../NFL-CONTEXT-PHASE0-INVENTORY-2026-10-26.md) and [history loader](../../backend/load_nfl_history.py). Earlier chat research reported 48,771 2025 PBP rows and 1,628 injury-related text rows (3.34%), and approximately 13,000 historical descriptions. These are unreplicated search counts, not distinct injury events or a hazard denominator. Database coverage is not independently measured in this note. [2026 injury recovery audit](nfl-injury-history-2026-weeks2-9/README.md) found 2,639 retrospective weekly report rows and no verified archived pre-kickoff captures in that audit. Preserve the [timestamped replay constraints](SLC-PARKED-WORK-2026-11-05.md): target-game outcomes must never enter pregame features.

Example: [Dallas–Philadelphia, Dec 29 2024 official gamebook, p. 14](https://www.nflgsis.com/2024/REG/17/59761/Gamebook.pdf). The Q4 15:00 Rico Dowdle rush is associated with C.J. Gardner-Johnson and Jalyx Hunt injury announcements; Hunt's return is announced at 10:03 and a tackle at 9:53. This illustrates multiple injuries on one play, return evidence and missed participation; adjudicate actual play linkage from the full gamebook rather than assuming nearest text is correct.

Playing Surface Analytics was previously reported as 267,005 player-play records, 105 selected lower-limb injuries across 250 player histories, 10 Hz tracking; around 27% of injury records lack a play ID. Treat these as prior research figures pending local file reconciliation, not a league-wide hazard or confirmed current download. Join exact available IDs only; do not fabricate a play for an unknown onset.

## Published calibration references

[Burke et al. (2021), Effect of Passing Plays on Injury Rates](https://pubmed.ncbi.nlm.nih.gov/34846327/): 2,721 reported in-game injuries in the 2013–2016 regular seasons, 1.33 per team-game (2.66 across both teams). Passing vs running odds ratio 1.4 (95% CI 1.3–1.5). Reported positional odds ratios (pass vs run): QB 6.9, receiver 5.0, defensive back 2.3, linebacker 0.9, lineman 0.7, runner 0.4; consult [full study](https://doi.org/10.1519/JSC.0000000000004172) for intervals and definitions. Odds ratios are not absolute probabilities; the outcome is recorded injuries, not all medical incidents.

[Lower Extremity Strains in the NFL, 2015–2019 (2023)](https://pubmed.ncbi.nlm.nih.gov/37259957/): per 1,000 plays, punts 14.9, kickoffs 7.5, passes 4.3, runs 2.6. These are strain-specific rates, not all-injury rates or per-player-play rates. [Lower extremity injury surveillance](https://pubmed.ncbi.nlm.nih.gov/32485114/) reports 9.4 regular-season lower-extremity injuries per 10,000 player-plays in 2015–2018; different ascertainment and outcome definition, not directly interchangeable with gamebook rates.

## Proposed architecture

![Injury-system flow: execution to probability, severity, availability and personnel management](../architecture/diagrams/injury-system.svg)

Separate occurrence and consequences. A simple exposure model should precede conditioning by position/play type, workload/fatigue/history, contact/movement and individualized susceptibility. These are nested challengers, not mandatory new production model versions. Reuse LP's existing roster eligibility and participation; let Gridiron supply observed physical facts when available. Statistical SLC and CEG use equivalent available facts, not synthetic collision force. Unknown information remains unknown.

Proposed consequence categories: minor (zero or several missed plays), temporary (series/drives), game-ending, short-term (subsequent games), long-term, season-ending. Infer frequency, duration and return eligibility from linked evidence, not invented diagnosis or recovery distributions. Do not require all 70 Madden labels.

## Pace and evaluation

An illustrative 130-play NFL game at 2.66 recorded injuries/game implies 0.02046 recorded events per combined game play, not a player hazard. At unchanged exposure, 65 plays imply 1.33 events; preserving 2.66 would double the per-play expectation. These are arithmetic illustrations, not adopted settings. Distinguish shortened football from compressed football, and do not change pace or compensate automatically. Full statistical games use actual exposure. Madden-style pacing decisions remain governed by [simulation learnings](../SIMULATION-LEARNINGS.md).

Evaluate injuries per game, per 10,000 player-plays, by position, play type, quarter and accumulated snaps; return-to-game rate, missed snaps and games, recurrence, substitutions and downstream stat integrity. Proposed training 2016–2022 and held-out 2023–2025 subject to actual data coverage. Compare Brier/log loss and calibration on consistent risk sets, plus simulation distributions and unchanged legality; do not judge by event classification accuracy alone. Keep game-winner, prop and gameplay evaluation independent.

**Next:** implement the bounded evidence extraction and baseline in the [specification](../specifications/NFL-INJURY-SIMULATION.md), not a new clinical predictor or unsupported in-game probability. No runtime changes or fitted rates in this documentation.
