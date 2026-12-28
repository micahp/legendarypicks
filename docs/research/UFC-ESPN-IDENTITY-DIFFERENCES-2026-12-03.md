# UFC: our database versus the ESPN athlete list

Date: 2026-12-03
Status: read-only audit. No database was changed by this audit.
Decision needed: how to join the two sources without losing any ESPN ID.

## Short answer

- Our production players table already stores an ESPN ID for 543 of 592 UFC players.
- 541 of those 543 IDs are in ESPN's UFC athlete list. For all 541, the ESPN name matches our name exactly and ESPN marks the athlete Active.
- So the join should use the stored ESPN ID, not names. The name-based crosswalk table built earlier today (`ufc_identity_crosswalk` in the dev database) ignored this column. It must be rebuilt or dropped.
- 2 stored IDs are not in ESPN's list: Saygid Izagakhmaev (4276646) and Anthony Romero (5454993).
- ESPN marks 1,126 athletes as Active. Only 541 of them are linked to our players. The other 585 are not in our database by ID.
- ESPN's Active flag is not reliable. It marks retired fighters as Active, for example Mauricio Rua, Matt Brown, Jeremy Stephens, Clay Guida and Ed Herman.

## Sources compared

| Source | What it is | Size |
|---|---|---|
| Our players table (`players`, league `ufc`, production) | Canonical LP players | 592 rows |
| ESPN UFC athlete list (bulk endpoint, 2 pages) | ID-only list of athletes | 1,928 IDs |
| ESPN athlete record (one request per ID) | Name, status, weight class, nationality, date of birth | 1,928 records, 0 errors |
| UFCStats source keys (`player_source_ids`, source `ufcstats`) | Our link to UFCStats fighters | 294 players |
| Underdog source keys (`player_source_ids`, source `underdog`) | Our link to Underdog players | 261 players |
| UFC.com athlete directory | Official profile pages | Not used. Directory shows about 3,247 athletes. Status is only on each profile page. |

## Column differences

| Meaning | Our players table | ESPN record | Notes |
|---|---|---|---|
| Player key | `id` (internal integer) | `id` (ESPN athlete ID, text) | Our `espn_id` column holds the ESPN key. |
| ESPN ID | `espn_id` (text, filled for 543 UFC players) | `espn_id` in our CSV | Stable key. Use this for joins. |
| Name | `name` | `display_name`, `short_name` | ESPN spells some names differently (Osmanli: ESPN "Mehemmedeli", ours "Mahammadali"). |
| Status | `active` (1 for all 592 rows) | `status` ("Active" or "Inactive"), `active` (true or false) | Our flag is not usable. ESPN flag includes retired fighters. |
| Weight class | `position` is empty for all 592 UFC rows. No weight class field. | `weight_class` | Missing in our table. |
| Nationality | No field | `citizenship` | Missing in our table. |
| Date of birth | No field | `date_of_birth` | Missing in our table. |
| Team | `team`: filled for 514 UFC rows. For 503 of them the value is another fighter's name, not a team. | None | Unreliable for UFC. Do not join on it. |
| Publisher | `publisher`, `publisher_id` (mostly empty for UFC) | None | Not used for UFC. |
| UFCStats key | Separate table `player_source_ids` | None | 294 players have one. |
| Underdog key | Separate table `player_source_ids` | None | 261 players have one. |
| UFC.com slug | None | None | Only in the UFC.com directory. |

## How many of our players match ESPN

| Our players (592) | Count |
|---|---|
| Have a stored ESPN ID | 543 |
| Stored ID is in ESPN's list, name matches, ESPN Active | 541 |
| Stored ID is not in ESPN's list | 2 |
| No stored ESPN ID | 49 |
| Without an ID, name matches an ESPN athlete who is not already linked or is inactive | 0 new links |
| Without an ID, no ESPN name match at all | 36 |
| Without an ID, name matches an ESPN athlete who is already linked or inactive | 13 |

## How many ESPN athletes match our players

| ESPN athletes (1,928) | Count |
|---|---|
| Active on ESPN | 1,126 |
| Active on ESPN and linked to one of our players by ID | 541 |
| Active on ESPN and not linked by ID | 585 |
| Inactive on ESPN | 802 |
| Inactive on ESPN and linked to one of our players | 0 |

Of the 585 unlinked active ESPN athletes, many are retired. Examples: Jon Jones, Mauricio Rua, Matt Brown, Jeremy Stephens, Clay Guida, Ed Herman, Cub Swanson.

## Name-based candidate counts (for reference only)

Name matching is not a join key. These counts show where names alone would have pointed.

- 528 active ESPN athletes have exactly one name match in our players table.
- 14 active ESPN athletes have more than one name match. Examples: Jiří Procházka, Farés Ziam, Roberto Soldić, Morgan Charrière, Ode' Osbourne, Anthony Romero.
- 584 active ESPN athletes have no name match.
- 37 of our players have no ESPN name match.

## Other findings

- The UFC.com status page and ESPN disagree about retired fighters. We have not checked which one is right for each athlete.
- Our `name_alias` table holds 55 UFC alias rows. 35 of them match an ESPN name. Aliases are used as trusted matches by the resolver, so no ESPN names should be added there without review.
- The 2 IDs that are not in ESPN's list may be real athletes missing from the bulk list. They have not been checked by ID.

## Questions for Micah

1. **Join key:** Use our stored `espn_id` as the join key for all UFC work? (Recommended: yes. It matched 541 of 541 checked names exactly.)
2. **The 2 missing IDs:** Keep Izagakhmaev (4276646) and Romero (5454993) and check each by ID? (Recommended: yes.)
3. **The 49 players without an ESPN ID:** Review the 36 with no ESPN name match and the 13 with a possible match, one by one? (Recommended: yes. No automatic linking.)
4. **The 585 unlinked active ESPN athletes:** Add them to our players table, or leave them out? (Recommended: leave them out until each one is reviewed. Many are retired.)
5. **What "active" means:** Use ESPN's Active flag, or check each athlete's last fight date? (Recommended: last fight date, because the flag includes retired fighters.)
6. **The crosswalk table:** Rebuild `ufc_identity_crosswalk` so it reads `espn_id` from our players table, or drop it? (Recommended: rebuild. It is in the dev database only.)
7. **Our `active` column:** It is 1 for all UFC players. Leave it alone, or fix it? (Recommended: leave it alone in this change. Fix it separately.)

## Next steps after answers

1. Rebuild the crosswalk from the stored `espn_id` column. Read-only check against production.
2. Review the 49 players without an ESPN ID and the 2 missing IDs. Use a short list.
3. Apply reviewed links to production only after approval.
4. Decide the active-status rule, then build the active roster list.
