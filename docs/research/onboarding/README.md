# Expanding Did you know? and News

December 30, 2026 · [Server audit](../../how-to/discovery-coverage.md) · [Onboarding spec](../../specifications/MOBILE-ONBOARDING.md) · [Interactive replay](LP-Discovery-Replay.html)

Download the HTML and open it locally. It includes 11 example profiles and a searchable directory of 225 school and league combinations across 142 schools. Search by school, athlete or team. Clear **Has news** to explore coverage gaps. Source links require a connection.

## What the fan should get

On the hometown and school screen, show one sourced connection as soon as a confirmed answer supports it. Recompute after each edit. On Discover, give the introduction, an eligible recent story if one exists, a reason and a real follow destination. Keep the next update useful on Home. Never force a news story to fill a slot.

**Houston · UT Austin · NBA**

**Did you know?** Kevin Durant and Jarrett Allen both played basketball at Texas.

**In the news** ESPN reported that Durant and Fred VanVleet would sit out Wednesday against Golden State. The December 30 headline used only their surnames. Matching the Rockets and a unique surname recovered a local story that a full-name search missed. A pregame status needs a game-time expiry.

**Follow** Kevin Durant, Jarrett Allen or the Houston Rockets. The school connects both players. The story concerns Durant and VanVleet. It says nothing about Allen's availability.

**Houston · UT Austin · NFL**

**Did you know?** Bijan Robinson and Cameron Williams both came through Texas and appeared together in the Atlanta snapshot.

**In the news** NBC Sports included Robinson in its Week 17 injury update alongside Drake London, Davante Adams and Jahmyr Gibbs. The headline alone cannot establish who will play.

**Follow** Bijan Robinson, Cameron Williams or the Falcons. Explain Atlanta through Texas. Do not claim an Atlanta preference.

## More combinations from the replay

These are editorial examples written after reviewing the matches. The program returns evidence and candidate links. It did not independently write or verify this copy. Recheck teams, dates and player identities before publication.

| Selection | Possible discovery | News connection and next action |
|---|---|---|
| Dallas · Duke · NBA | Cooper Flagg, Kyrie Irving and Dereck Lively II share Duke and Dallas ties in the snapshot. | [Flagg finished a 39-point triple-double after hurting his arm](https://www.espn.com/nba/story/_/id/50916901/cooper-flagg-hurts-arm-caps-39-point-triple-double-mavs-win). Follow Flagg or explore the Duke connections. |
| Dallas · Oklahoma · NFL | CeeDee Lamb and Tyler Guyton both played at Oklahoma. | Yahoo Sports' Week 17 injury coverage named Lamb. Open his next verified status. |
| Dallas · Georgia · NFL | George Pickens, Derion Kendrick and Broderick Jones share Georgia ties in the snapshot. | NFL.com covered Jerry Jones discussing Pickens' future. Follow the player through a move. |
| Chicago · Rutgers · NFL | Kyle Monangai connects the Bears to Rutgers. | [Ben Johnson addressed the play that injured him](https://www.espn.com/nfl/story/_/id/50913686/bears-ben-johnson-addresses-zaire-franklin-post-whistle-actions-injured-kyle-monangai). Check the next game update. |
| Boulder · Colorado · NBA | Cody Williams connects Colorado basketball to Minnesota. | Denver Gazette covered his career turning point. Follow Williams. |
| Michigan State · NBA | Draymond Green played at Michigan State. | [LeBron discussed Green's value to contenders](https://www.espn.com/nba/story/_/id/50918248/lebron-draymond-green-asset-contender). Distinguish commentary from a confirmed move. |
| Kentucky · NBA | Anthony Davis played at Kentucky. | Bleacher Report covered executives' reactions to the Davis and Green trade. Check transactions and availability before answering whether Davis will play. |
| Alabama · NFL | Jahmyr Gibbs has an Alabama connection. | The injury roundup also serves Alabama fans. Deduplicate it for people following multiple players. |

## Stories beyond roster matching

| Selection | Candidate angle from the captured news | Evidence to check |
|---|---|---|
| Chicago · Esports | A South Side tournament side project became a 17-year esports career. | CBS News. Verify the organizer and any next local event. |
| Vancouver · Soccer | Can first-time MLS Cup champions stay in Vancouver while the team is for sale? | Two MLS headlines. No relocation is established. |
| Austin · Soccer | Austin FC acquired Obinna Nwobodo from Cincinnati. | MLSsoccer.com. A Yankees story about Tyler Austin is a false city match. |
| Miami · Soccer | Inter Miami acquired Elías Báez from Atlanta United. | Yahoo Sports. Verify registration before suggesting a debut. |
| Chicago · Baseball | The White Sox named Nick Otte director of pitching. | MLB.com. Team update rather than athlete biography. |
| Las Vegas · Hockey | Blues at Golden Knights preview. | NHL.com. No Vanguards headline in this replay. Retain the sourced arena discovery only while verified. |
| Tennis | Lorenzo Musetti went from an injury exit to beating Djokovic 336 days later. | Multiple headlines support a potential comeback angle. Check the dates and original results before publishing. |

## Baseline and limits

The earlier mobile pilot at de333353 had 11 league choices, 33,974 places, 4,225 school records, six curated facts and seven introductions. Only three cities and two schools appeared in facts. With fresh preferences, successful hockey verification and Houston plus UT Austin, Jordy Reyes led all 2,047 nonempty league combinations. A local connection dominated even an NBA-only request. Keep the Reyes story for a meaningful soccer or esports connection. Other curated options included Tony Hills from Elsik to Texas, Blake Gideon's coaching return, Allen at Texas, and the Vegas Vanguards, Tessa Janecke and PWHL.

The December 13 directory used for this historical replay had 3,028 rows, including 2,548 NFL and 480 NBA. 2,723 rows had mapped schools (89.9%). These include historical players. Later dev snapshots added NHL and MLB records. Do not apply these baseline denominators to a new run.

| School | NFL | NBA | Both |
|---|---:|---:|---:|
| Alabama | 70 | 8 | 78 |
| Georgia | 65 | 4 | 69 |
| UT Austin | 51 | 10 | 61 |
| Oklahoma | 46 | 4 | 50 |
| Duke | 20 | 26 | 46 |
| Colorado | 13 | 4 | 17 |

Thirty filtered LP production and dev feed responses contained 551 headline appearances. From December 29 at midnight through December 30 at 8:21 pm Central, 434 appearances passed the publication window and yielded 271 normalized headlines. Unique same-league full names found 22 headlines and 17 athletes. Adding team-qualified surnames found 24 headlines and 19 athletes, spanning 15 schools. The two additional headlines involved the Rockets and the Bears. These are candidate counts, not precision estimates. There were no direct Alief or Elsik headlines. No hometown or attendance claim follows from a missing match.

A local SQLite reconstruction with shifted player IDs and synthetic first_seen at capture reproduced 271, 22, 24, 19 and 15. Its directory joins were all review-only by design. It did not reproduce production storage, timing, identity keys or filtering. Production has to be measured separately. No raw DB or private preference records are included here.

## Expansion priorities

1. Start with verified shared education, then add hometown, neighborhood and high school from explicit biographies. Separate birth, upbringing and team market. Confirm attendance dates before claiming someone was on campus with a fan. Start with Alief, Elsik and UT Austin during 2013–17.
2. Combine local teams with college ties, emerging organizations, women's leagues and crossover sports. Explore Houston basketball and the Comets, Houston esports and the Empire, and hockey in Vegas. Verify identities, schedule coverage and a followable destination first.
3. Detect changes involving followed athletes, including trades, injuries, first appearances, retirements and returns to coaching. Use fresh status evidence to answer a question. Preserve uncertainty if the corpus cannot answer it.
4. Keep personal inputs on the device. Use explicit preferences before behavior. Compare familiar and surprising suggestions with reasons, hide and undo controls. Preserve the order of live scores, props and news. Curated discoveries still help where structured coverage is thin.
5. Compare full-name matching with the incremental surname cases under human review. Drop incremental matches if they introduce identity mistakes. Compare profiles with a supported fact, a recent item, both or neither. Then measure voluntary follows and 7- and 30-day returns using the existing discovery report. More generated cards alone do not establish fan development.
