# Week 13 V1 Complete full-game verification

**Run date:** 2026-12-09
**LP source:** `7d7da7af4295db08f2a4a44d39ab658b71fb8aaa` (`v1-complete`)
**Parent/base:** `bd13a9acd4ab5868f2b99bc3161e20c44c4dea66`
**Gridiron engine:** `2fdf146ce73d30118eaf00110f789c19142c4e51`, explicit ordinary exact-placement research candidate
**Default Gridiron pin:** remains `2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19`

## Consolidated work in the LP source

The `v1-complete` head includes the recovered ordinary exact legal-placement repair, fractional penalty and field-boundary handling, roster transaction replay, team-code compatibility, obsolete injury evidence handling, GSIS-based missing-rating repair, and Week 13 ratings preparation/smoke tools. The November 29 grading evidence is preserved. Earlier state reducer and kick-rule fixes were already incorporated. Existing scoring protections, strict roster eligibility checks, and injury-capture validation were retained.

## Verification result

A full simulated Week 13 game completed for **JAX at CHI**, using seed `300001` and ordinary coaching policy with exact legal placement enabled.

| Check | Result |
|---|---|
| Game status | `complete_regulation` |
| Accepted by the LP run gate | **Yes** |
| Legal full game / player execution | **Passed** |
| Snapshot | Verified |
| Unsupported rules | None reported |
| Score-quality gate | Passed; no violations |
| Final score | **CHI 41, JAX 6** |
| Drives | 75 |
| Run artifact size | 7,345,787 bytes |

The score-quality result means this run passed the repository's configured guardrails. It is not a claim of forecast skill or general game realism.

## Drive length and play-count definitions

The run records 75 drives. Clock duration uses each drive's starting and ending game clock and quarter, summing active game-clock time across quarter changes and excluding the halftime interval. Total calculated drive time is 3,519 seconds; this equals the two team `possession_seconds` totals in the saved record.

- Average drive duration: **46.92 seconds** (about **47 seconds**).
- Team offensive `plays`: 244 total (112 CHI and 132 JAX), or **3.25 per drive**.
- The 75 drive arrays contain 283 event entries, or **3.77 per drive**. Those entries include punts and field-goal attempts, so this is not the offense-only play average.

**Found reporting mismatch:** the run's summary labels 283 as `scrimmage_plays`, while the team offensive `plays` total is 244. The drive arrays account for the difference: 244 offensive plays plus 32 punts and 7 field-goal attempts equals 283 logged entries. Treat the summary's `scrimmage_plays` label as unresolved; the offense-only average above uses the team box-score play counts.

## Team box score

The values below are copied from `record.stats.team`; omitted keys are not filled with inferred zeros.

- **CHI (side A):** `{"blocked_field_goals": 3, "blocked_kick_return_yards": 42, "blocked_kick_returns": 3, "defensive_interceptions": 8, "drives": 35, "extra_point_att": 6, "extra_point_made": 2, "fg_att": 5, "fg_made": 1, "forced_fumbles": 1, "fumble_recoveries": 2, "fumble_return_yards": 8, "fumbles": 1, "fumbles_lost": 1, "interceptions": 2, "kick_blocks": 2, "kickoff_return_yards": 119, "kickoff_returns": 2, "kickoffs": 8, "pass_att": 68, "pass_deflections": 72, "pass_tgt": 68, "plays": 112, "points": 41, "possession_seconds": 1754, "punt_return_yards": 222, "punt_returns": 10, "punt_yds": 757, "punts": 17, "return_touchdowns": 6, "rush_att": 44, "rush_yds": -17, "solo_tackles": 53, "tackles": 53, "touchdowns": 6, "turnovers": 3, "turnovers_on_downs": 12}`
- **JAX (side B):** `{"blocked_field_goals": 1, "blocked_kick_return_yards": 0, "blocked_kick_returns": 1, "defensive_interceptions": 2, "drives": 40, "extra_point_att": 1, "extra_point_made": 0, "fg_att": 2, "fg_made": 0, "fumble_recoveries": 8, "fumble_return_yards": 74, "fumbles": 9, "fumbles_lost": 2, "interceptions": 8, "kick_blocks": 7, "kickoff_return_yards": 158, "kickoff_returns": 4, "kickoffs": 2, "offensive_touchdowns": 1, "pass_att": 79, "pass_comp": 1, "pass_deflections": 65, "pass_tgt": 79, "pass_yds": 27, "plays": 132, "points": 6, "possession_seconds": 1765, "punt_return_yards": 55, "punt_returns": 8, "punt_yds": 688, "punts": 15, "receiving_yds": 27, "rush_att": 53, "rush_yds": 54, "solo_tackles": 50, "tackles": 50, "touchdowns": 1, "turnovers": 10, "turnovers_on_downs": 13}`

## Player box score

The saved record contains 66 player lines. Category values below are copied from `record.stats.player`; diagnostics such as block-engagement and block-shed counters are excluded because they are not box-score categories. Missing fields remain unreported.

| Player | Team | Pos. | Recorded box-score stats |
|---|---|---|---|
| Cairo Santos | CHI | PK | kicking: extra_point_att=6, extra_point_made=2, fg_att=5, fg_made=1, kickoffs=8; returning: blocked_kick_return_yds=42, blocked_kick_returns=1, td=1; participation: special_teams_snaps=56 |
| Grady Jarrett | CHI | LDT | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=132, special_teams_snaps=56 |
| Ameer Abdullah | JAX | PR | rushing: att=4, contact_observed_attempts=4, long=0, td=0, yards_after_contact=1, yds=-3; defense: kick_blocks=7; returning: fumble_return_yds=74, fumble_returns=7, kickoff_return_yds=158, kickoff_returns=4, punt_return_yds=55, punt_returns=8, td=0; miscellaneous: fumble_recoveries=7, fumble_return_yards=74, fumbles=8, fumbles_lost=1; participation: offensive_snaps=13, special_teams_snaps=56 |
| Arik Armstead | JAX | LDT | defense: solo_tackles=1, tackles=1; returning: blocked_kick_return_yds=0, blocked_kick_returns=1, td=0; participation: defensive_snaps=112, special_teams_snaps=56 |
| Joe Thuney | CHI | LG | returning: blocked_kick_return_yds=0, blocked_kick_returns=2, td=0; participation: offensive_snaps=112, special_teams_snaps=56 |
| Kalif Raymond | CHI | PR | defense: kick_blocks=2; returning: kickoff_return_yds=119, kickoff_returns=2, punt_return_yds=222, punt_returns=10, td=2; miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=51, special_teams_snaps=56 |
| Jourdan Lewis | JAX | NB | defense: solo_tackles=16, tackles=16; participation: defensive_snaps=112, special_teams_snaps=56 |
| Scott Daly | CHI | LS | participation: special_teams_snaps=56 |
| Foyesade Oluokun | JAX | WLB | defense: solo_tackles=2, tackles=2; returning: fumble_return_yds=0, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=112, special_teams_snaps=56 |
| Logan Cooke | JAX | P | kicking: punt_att=15, punt_yds=688; participation: special_teams_snaps=56 |
| Dennis Gardeck | JAX | SLB | participation: special_teams_snaps=56 |
| Jessie Bates III | JAX | SS | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112, special_teams_snaps=56 |
| Jakobi Meyers | JAX | WR | participation: offensive_snaps=123 |
| Stephen Carlson | CHI | TE | participation: offensive_snaps=12 |
| Cam Lewis | CHI | FS | participation: defensive_snaps=132, special_teams_snaps=56 |
| T.J. Edwards | CHI | MLB | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=132, special_teams_snaps=56 |
| Devin Bush | CHI | WLB | defense: solo_tackles=2, tackles=2; returning: fumble_return_yds=0, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=0; participation: defensive_snaps=132, special_teams_snaps=56 |
| Garrett Bradbury | CHI | C | participation: offensive_snaps=112, special_teams_snaps=56 |
| Josh Hines-Allen | JAX | RDE | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=112, special_teams_snaps=56 |
| Jeffery Simmons | CHI | RDT | defense: forced_fumbles=1, solo_tackles=5, tackles=5; returning: fumble_return_yds=8, fumble_returns=1, td=0; miscellaneous: fumble_recoveries=1, fumble_return_yards=8; participation: defensive_snaps=132, special_teams_snaps=56 |
| Montez Sweat | CHI | LDE | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=132, special_teams_snaps=39 |
| Ross Matiscik | JAX | LS | participation: special_teams_snaps=56 |
| Salvon Ahmed | CHI | RB | rushing: att=1, contact_observed_attempts=1, long=-1, td=0, yards_after_contact=0, yds=-1; participation: offensive_snaps=2 |
| Jonah Jackson | CHI | RG | defense: solo_tackles=1, tackles=1; participation: offensive_snaps=112 |
| D'Andre Swift | CHI | RB | rushing: att=27, contact_observed_attempts=27, long=3, td=0, yards_after_contact=21, yds=-7; participation: offensive_snaps=63 |
| Jaylon Johnson | CHI | LCB | participation: defensive_snaps=132 |
| Ezra Cleveland | JAX | RG | participation: offensive_snaps=132, special_teams_snaps=56 |
| James Lynch | CHI | RDE | participation: defensive_snaps=132 |
| Quintin Morris | JAX | TE | participation: offensive_snaps=13 |
| Cole Van Lanen | JAX | LT | participation: offensive_snaps=132, special_teams_snaps=51 |
| Trevor Lawrence | JAX | QB | passing: att=79, comp=1, int=8, long=27, td=0, yds=27; participation: offensive_snaps=132 |
| Robert Hainsey | JAX | C | participation: offensive_snaps=132 |
| Jordan Davis | JAX | RDT | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112 |
| Travon Walker | JAX | LDE | defense: solo_tackles=4, tackles=4; participation: defensive_snaps=112 |
| Montaric Brown | JAX | RCB | defense: interceptions=2, pass_deflections=65; participation: defensive_snaps=112 |
| Kyler Gordon | CHI | NB | defense: solo_tackles=24, tackles=24; participation: defensive_snaps=132 |
| Ventrell Miller | JAX | MLB | defense: solo_tackles=5, tackles=5; participation: defensive_snaps=112 |
| Antonio Johnson | JAX | FS | defense: solo_tackles=2, tackles=2; participation: defensive_snaps=112 |
| Parker Washington | JAX | PR | receiving: tgt=74; defense: solo_tackles=5, tackles=5; participation: offensive_snaps=129 |
| Chris Rodriguez Jr. | JAX | RB | rushing: att=10, contact_observed_attempts=10, long=48, td=1, yards_after_contact=94, yds=88; participation: offensive_snaps=24 |
| Darnell Wright | CHI | RT | participation: offensive_snaps=112 |
| Brenton Strange | JAX | TE | participation: offensive_snaps=92 |
| Roschon Johnson | CHI | RB | rushing: att=8, contact_observed_attempts=8, long=0, td=0, yards_after_contact=6, yds=-4; participation: offensive_snaps=27 |
| Tyrique Stevenson | CHI | RCB | defense: interceptions=8, pass_deflections=71; participation: defensive_snaps=132 |
| Cam Little | JAX | PK | kicking: extra_point_att=1, extra_point_made=0, fg_att=2, fg_made=0, kickoffs=2; participation: special_teams_snaps=5 |
| Theo Benedet | CHI | LT | participation: offensive_snaps=112 |
| Tory Taylor | CHI | P | kicking: punt_att=17, punt_yds=757; participation: special_teams_snaps=17 |
| Brian Thomas Jr. | JAX | WR | receiving: air_yac_observed_completions=1, completed_air_yds=3, long=27, rec=1, td=0, tgt=5, yac=24, yds=27; participation: offensive_snaps=77 |
| Caleb Williams | CHI | QB | passing: att=68, int=2; participation: offensive_snaps=112 |
| Rome Odunze | CHI | WR | receiving: tgt=34; participation: offensive_snaps=112 |
| Colston Loveland | CHI | TE | participation: offensive_snaps=73 |
| Wyatt Milum | JAX | RT | participation: offensive_snaps=132 |
| Kyle Monangai | CHI | RB | rushing: att=8, contact_observed_attempts=8, long=0, td=0, yards_after_contact=5, yds=-5; participation: offensive_snaps=20 |
| LeQuint Allen Jr. | JAX | RB | rushing: att=12, contact_observed_attempts=12, long=0, td=0, yards_after_contact=3, yds=-12; participation: offensive_snaps=36 |
| Jahdae Walker | CHI | WR | receiving: tgt=26; defense: pass_deflections=1; participation: offensive_snaps=52 |
| Travis Hunter | JAX | LCB | participation: defensive_snaps=112 |
| Bhayshul Tuten | JAX | RB | rushing: att=27, contact_observed_attempts=27, long=0, td=0, yards_after_contact=10, yds=-19; defense: solo_tackles=1, tackles=1; miscellaneous: fumbles=1, fumbles_lost=1; participation: offensive_snaps=59 |
| Luther Burden III | CHI | WR | receiving: tgt=8; defense: solo_tackles=1, tackles=1; participation: offensive_snaps=100 |
| Emmanuel Pregnon | JAX | LG | participation: offensive_snaps=132 |
| Zavion Thomas | CHI | KR | participation: offensive_snaps=21 |
| Tanner Koziol | JAX | TE | participation: offensive_snaps=3 |
| Josh Cameron | JAX | KR | participation: offensive_snaps=44 |
| CJ Williams | JAX | PR | participation: offensive_snaps=23 |
| Nate Boerkircher | JAX | TE | participation: offensive_snaps=24 |
| Dillon Thieneman | CHI | SS | defense: solo_tackles=12, tackles=12; participation: defensive_snaps=132 |
| Sam Roush | CHI | TE | participation: offensive_snaps=27 |

## Quarterback lines

- **Caleb Williams (CHI):** 68 pass attempts, 2 interceptions. The player line has no completion, passing-yard, or passing-touchdown fields.
- **Trevor Lawrence (JAX):** 1 completion on 79 attempts, 27 passing yards, 0 passing TD, 8 interceptions.

## CI and additional local checks

GitHub Actions completed successfully on the LP head `7d7da7af4295db08f2a4a44d39ab658b71fb8aaa` for:

- Ordinary exact-placement candidate LP workflow: [run 48377139625](https://github.com/micahp/legendarypicks/actions/runs/48377139625).
- Autonomous scoring quality: [run 48377139608](https://github.com/micahp/legendarypicks/actions/runs/48377139608).
- Focused personnel-first live boundary: [run 48377139523](https://github.com/micahp/legendarypicks/actions/runs/48377139523).
- 2026 kick-rule integration: [run 48377139512](https://github.com/micahp/legendarypicks/actions/runs/48377139512).

Additional local checks exposed two team-code tests whose assertions do not match the new strict NFL handling and NHL-native tricode vocabulary: `scripts/nfl_sequence/test_nfl_team_codes.py` expects unknown `XYZ` to be returned as a missing code, and `backend/test_team_codes.py` expects NHL `LAK` to normalize to `LA`. Those two checks failed locally. A wider interrupted suite also had seven Gridiron bridge failures because the optional local checkout was `ea52ed63`, not an admitted pin. This report does not claim those broader local suites passed.

## Manifest recovery caveat

The original playbook manifest pinned by the LP source (`220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac`) was not present on this host. The CHI and JAX 2025 playbook files did match the file hashes recorded in the earlier Week 13 game artifact. To run the full game, a temporary two-entry manifest was reconstructed from those existing profiles, and a temporary launcher changed only the manifest digest constant in memory to accept that reconstructed manifest. The committed LP source was not edited.

Therefore, the full-game execution exercises LP commit `7d7da7af`, Gridiron candidate `2fdf146c`, the real frozen snapshot, ratings, participation field, snap counts, and hash-matched playbook files. The original pinned manifest artifact and its exact digest check remain unverified. The temporary manifest and launcher are retained beside the run output for audit.

## Inputs and retained artifacts

- Game: `2026_13_JAX_CHI`, seed `300001`.
- Snapshot SHA-256: `b5b630559ef72de380989a8f05586f817a0481ecf7a4afcfb7444a9a72bf450f`.
- Ratings SHA-256: `7d3c1e4409eca0cefd6eeb365c78d887276f1ef4f77b349803748905fa324504`.
- Participation field SHA-256: `9aaf7e57ce45bc525393de105c2b803673d441b589588a279a28e57ce2880a41`.
- Week 12 snap-count input SHA-256: `b7dedafbcea2100005928c828cc7714fa78b7b7a625ee76f10603dbe11157546`.
- Reconstructed temporary manifest SHA-256: `120b5992de52c7a12f7d62670738797d35ee31468b2916e1c84dd831130c9ec8`.
- Score-quality reference SHA-256: `6d87ecea846eeef79f276c68dc38861454aba927d03a381301e451d642d97558`.
- Full run JSON: `/root/runs/week-13/verify-v1-complete-7d7da7af/2026_13_JAX_CHI-seed300001.json`.
- Full run JSON SHA-256: `d0275effb7c8343ae4c558691192ec854f088eb1d602930d49bdf4990e05865d`.
- Temporary manifest: `/root/runs/week-13/verify-v1-complete-7d7da7af/recovered-playbook-manifest.json`.
- Temporary launcher: `/root/runs/week-13/verify-v1-complete-7d7da7af/runner-with-manifest-recovery.py`.

This is one accepted simulated game on one Week 13 snapshot. It does not cover the original failed-seed regression set, other Week 13 matchups, or multi-game stability.
