# Free photos for NFL recap stories

[Specifications](README.md) · [Current game page](GAME-HIGHLIGHTS.md) · [Existing library and experiments](../research/editorial-images/README.md)

Proposed implementation contract · 28 December 2026 · Baseline `81534fe2`

Give each NFL recap a visual that explains the headline. Prefer a real action photo of the named athlete. Every card must render even when no reusable photo exists. Measure photo coverage separately from fallback coverage. Spend zero on image licenses, paid inference, generation and paid discovery. Keep previews, other leagues, written recaps and highlight playback unchanged.

## 1. Preserve the subject from headline to screen

| Existing path at the baseline | Required change |
|---|---|
| `backend/game_angle.py:29–46,113–149` reads LP IDs but discards the ID in the standout loop. A streak has a featured ID. The returned angle contains text and team. | Carry a structured subject on each candidate before ranking. Use the stat row's LP ID for a player angle and the featured ID for a streak. Carry the selected team's ID for team headlines. Keep headline selection independent of image availability. |
| `backend/game_story_feed.py:164–198` applies the final angle only in the list projection. `backend/routers/news.py:272–286` reads the single story separately. | Share final-angle enrichment between list and detail. Preserve body on detail, omit it on list. Batch local asset reads for the visible cards. If preview lead loading fails, still run final enrichment with no lead. Never attach the pregame pick by default. |
| `backend/home_edition.py:452–463` decorates stories via the preview lead. `components/News/GameStories.tsx` has no photo renderer. | Pass the enriched recap image through Home unchanged. Render on News and Home with credits. Keep preview lookup separate. Verify the native mapping in `mobile/gameStoryFeed.cjs` and consumers in `mobile/NativeNews.js` and `mobile/NativeHome.js`. |
| `backend/routers/games/game_detail.py:527–535` calls `backend/nfl_recap.py`. Its hero looks for the scoring player then passer. `components/Game/GameRecap.tsx` falls back to winner color. | Resolve the hero against its actual headline. Map ESPN participants to one LP ID using game, side and league. Prefer event IDs over name matching. Reject ambiguous names before building a name map. If the hero names a different scorer than News, select separately. A team-only result may use a verified deciding participant with an accurate caption. |

Use one pure selection function with league, game ID, event date, team, opponent, subject ID or null, role, slot and stored candidates. Never parse a rendered headline to recover identity. Check game-time affiliation against the final, including traded players. Missing evidence yields a team fallback. The same subject and slot must produce the same choice across routes.

## 2. Improve discovery without activating the paid pipeline

Start from the existing media directory, `athlete_images`, references and attempt history. In `backend/editorial_pipeline.py:275–310`, category titles precede search results and the combined list is sliced to 12 by default. A full first category page can displace every search hit. In `process` an existing usable asset can end discovery before any comparison, and later stages can call paid models. In `backend/editorial_images.py:133–176` lookup returns the first usable opponent/newest match. Neither result establishes the best free action shot.

1. Add an explicit free recap worker entry point. Run it from the existing background schedule after finals and corrections, with a backfill for saved recaps. Derive work from the same subjects as the readers. Deduplicate by game, subject, evidence revision and policy version. Do not send these jobs into the ordinary paid queue. Never call `resolve`, `process`, paid vision, image editing services or generation from this path. No publisher requests, discovery or queue writes on page reads.
2. Inventory existing originals and deterministic crops first. Recheck provenance even on usable rows. An illustration, portrait or practice shot cannot suppress a search for game action. Keep serving a valid incumbent while discovery runs.
3. On Wikimedia Commons, page category members and file search independently through continuation. Include athlete subcategories, spelling variants, team and season, relevant game galleries and college names. Inspect descriptions and captions as well as filenames. Follow only relevant categories, remember visited IDs, deduplicate by source ID and content hash, and retain provenance. Fetch metadata in batches. Persist cursors on interruption or throttling, retry with backoff, and distinguish incomplete, exhausted and failed searches.
4. Evaluate Commons alone first. For uncovered cases extend the same adapter contract to explicitly reusable Flickr originals, public-domain collections and team or photographer files with documented free permission. Check each file. Gallery access, an embed, a social post, a video thumbnail or a broadcast frame supplies no standalone publication evidence by itself.
5. Cache source evidence and rejection reasons. Compare new eligible candidates to the incumbent. Refresh incomplete or weak results on new evidence. Avoid repeated full scans on every run. A partial outage must not erase a valid photo.

## 3. Apply hard gates before ranking

Use `eligibility` as a starting filter. Require a verified original source, explicit no-fee commercial reuse and permission for the intended treatment. Accept documented public domain or CC0, CC BY and CC BY-SA where obligations can be fulfilled, or a recorded equivalent grant. Validate canonical license host, path and version against the metadata. Reject contradictory, unclear, NC, ND, expired, revoked or test-only material. Preserve creator, title, source page, license name/version/link, evidence timestamp, file hash, attribution, modification notice and applicable ShareAlike terms for distributed crops. Skip the file if a destination cannot provide required credit.

Verify the depicted person, visible uniform, activity, date and opponent from reliable metadata and visual evidence. A filename, jersey number or mention among several players alone is insufficient. Use local processing or reviewed evidence. Uncertain cases remain unpublished while the fallback renders. Do not use generated or generatively extended pixels. Check decoded content, crop sharpness, subject visibility, face or helmet, ball when relevant, overlay legibility and focal position at the actual slot sizes in `editorial_images.SLOT_BOXES`. A failed hero crop can still qualify for a smaller card.

Keep depicted team, opponent and capture date separate from the current story context. Record evidence, scene type, verified subject, event ID if known, supported crops and policy version in existing metadata where possible. Never tag a college photo as NFL or an earlier meeting as today's game. Keep archive-only assets outside ordinary preview lookup. Publish files atomically before promoting metadata. Invalidate missing or withdrawn assets and reselect.

## 4. Select the first eligible tier per slot

| Priority | Visual | Required context |
|---|---|---|
| 1 | Named player in action in this game | Verify the event. Claim the exact play only with play evidence. |
| 2 | Same player in NFL game action for the story team | Label as a file photo with actual date or season. Prefer a matching action and opponent. |
| 3 | Same player in NFL action for a prior team or in college | Identify the actual team and period prominently. Skip if the context would mislead. |
| 4 | Same player in practice, warmups or a clear real portrait | Label the setting. Prefer current team. Never describe it as game action. |
| 5 | Verified team scene or relevant stadium | Use a wide, contextual photo. Do not substitute an unrelated player's close-up. |
| 6 | LP-rendered matchup graphic | Use verified teams and final score, team colors and typography. Include the headline stat only when supported. No remote dependency or third-party marks required. |

This ordering is the proposed default for the replay. For team-only headlines start with relevant game action, then team context and the graphic. Within each tier prefer story relevance, clear subject, crop quality, then recency and stable asset ID. Keep a reason for each rejection and winning comparison. Do not use a weighted score that lets resolution outweigh identity or rights.

Extend the existing `EditorialImage` payload additively with alt text, scene, archive caption, tier and change/license notices. Keep `image: null` for no eligible photo and supply local fallback data from the verified final. Render a reusable score graphic even on legacy null responses or image load failure. Remove stale credit on failure, reset failure state when the asset changes, and keep source and license links accessible outside card navigation. No blank slot, fake play button or guessed score.

## 5. Prove the migration

Freeze the December 27, 2026 finals, original headline inputs, asset inventory and source responses. Compare baseline and proposed output on the same inputs. The first search produced leads only. Recheck every original and its rights.

| Story fixture | Regression to catch |
|---|---|
| Jaguars–Cowboys · Trevor Lawrence | Earlier NFL action needs an archive caption even if the opponent matches. |
| Raiders–Titans · Ashton Jeanty | Compare all eligible NFL candidates against college shots and portraits. |
| Chargers–Dolphins · Ladd McConkey | Training camp must lose to eligible game action found on a later page. |
| Ravens–Browns · Justice Hill | Keep the 102-yard headline tied to Hill. Exhaust NFL results before accepting the 2018 college candidate. Include a fixture where the correct NFL file is beyond the first 12. |

1. Extend `backend/test_editorial_images.py`, `test_game_story_feed.py`, `test_home_edition.py` and `test_nfl_recap.py`. Cover continuation, duplicate results, interrupted scans, ambiguous identity, conflicting licenses, a newer illustration, missing media, invalid crops, a changed headline, a different scorer and a second run with no changes. Make paid calls fail tests. Assert no external requests or image jobs on recap reads.
2. Replay the worker into a temporary database and media directory. Exercise News list and detail, Home edition, NFL recap and actual media URLs. Render desktop, phone and native consumers. Force a 404 and a cold library. Check credit links, archive labels, navigation, fallback and image recovery. Verify previews and non-NFL output remain unchanged.
3. Deliver a viewable before/after contact sheet with embedded images and a per-story ledger of source links, licenses, rejected alternatives, winning tier, crop and cost. Inspect the full available NFL slate as a holdout. Report denominators, real action coverage, other photo coverage, graphic-only rate, incorrect subjects, unsupported rights, incomplete searches, paid calls and read latency.
4. Require a working visual on every tested card, zero false identities or event claims, zero unsupported uses and zero paid calls. Require an improvement in verified action coverage on the known misses without losing valid action photos elsewhere. If coverage stalls, report whether discovery, rights, identity or crop quality blocked each miss before adding another provider. Never count graphics as photo wins.

Ship behind a recap-only switch. Compare in shadow mode before enabling reads. Roll back by disabling the new selection and worker, preserving the existing library and audit evidence. This document does not authorize deployment.

## Implementation status · December 28, 2026

Built on `feat/nfl-recap-photo-fallbacks` (not merged). Proof steps for the server and desktop agents: [runbook](../research/editorial-images/NFL-RECAP-PHOTOS-RUNBOOK.md).

| Part | Where |
|---|---|
| Subject on each headline candidate | `backend/game_angle.py` (`subject` on every angle) |
| One list/detail/Home enrichment, lead failure tolerated | `backend/game_story_feed.py` (`enrich`, `detail`, `recap_story`), `backend/routers/news.py`, `backend/home_edition.py` |
| Game page hero against its own headline | `backend/nfl_recap.py` (`hero_story`: play participant ids first, duplicate box-score names rejected, team-only caption) |
| Pure selection, gates, tiers, score graphic | `backend/recap_photos.py` (`select`, `license_gate`, `classify`, `tier_of`, `score_graphic`) |
| Free worker, Commons paging, cursors, inventory, crops, atomic publish, ledger, freeze | `backend/recap_photo_worker.py`; schedule `ops/systemd/legendarypicks-recap-photos.*` (not installed) |
| Web | `components/News/RecapMedia.tsx`, `components/News/GameStories.tsx`, `components/HomeEdition/Sections.tsx`, `components/Game/GameRecap.tsx` |
| App | `mobile/RecapPicture.js`, `mobile/gameStoryFeed.cjs` (`recapPicture`), `mobile/NativeNews.js`, `mobile/NativeHome.js` |
| Switch | `LP_RECAP_PHOTOS=off|shadow|on`, default `shadow` (`docker-compose.yml`) |

Limits of the first version, recorded so the ledger can name what blocks each miss:

- **Identity** uses only file metadata: a structured Commons "depicts" statement matching the athlete's single Wikidata item (with every other depicted item checked and none a person), or his personal category plus a caption (not the filename) that names him and no other person, in the caption or a second personal category. If the people lookup fails, the file is unverified and the work stays incomplete. There is no face matching on the host (Pillow only). Anything else stays unpublished.
- **Team scenes** (tier 5, and tier 1 for team headlines) must be wide and show no particular person: no personal category, no person named in the caption or filename, and no person in "depicts".
- **Rights**: public domain counts only under the plain names (Public domain, CC0, PDM). Any disputed, uncertain or conditional claim is rejected.
- **Crops** use a saved earlier vision result for the exact file when one exists. Otherwise the subject box comes from local edge energy and the head is taken as its top fifth. This approximates the face/helmet check; the ledger records which method passed each slot.
- **Providers**: Commons and Wikidata only. Flickr and other free sources wait for the per-miss report the spec requires.
- **Review fixes (December 28)**: the five findings from the independent review of `f0b6b6f2` each have a test in `backend/test_recap_photos.py` (`ReviewFindings`, and the two resumability tests in `Worker`) or `components/News/recapCredit.test.mts` and `components/Game/GameRecap.test.tsx`.
- **Verified here**: offline tests (`backend/test_recap_photos.py` and the four named test files, `mobile/tests/gameStoryFeed.test.cjs`, `components/News/recapCredit.test.mts`). Not run here: live Commons search, TypeScript build and jest (no node_modules in the build sandbox), and every screenshot. Those are steps 1 to 5 of the runbook.
