# Test homepage photos before generating artwork

[Home Edition](../../specifications/HOME-EDITION.md) · December 26, 2026 · Offline experiment

Can we keep the actual athlete and get the desired layout with a cheaper edit? Start with the library. Only the Corum reconstruction test deliberately skips that step. No model calls, downloads or writes occur on lookup.

## Replay the exact Corum case

| Single input | Original output |
| --- | --- |
| [![Homepage mockup](homepage.webp)](homepage.webp) | [![AI illustration of Corum](corum-hero.png)](corum-hero.png) |

1. From this directory run `node --test library.test.mjs` (Node 18+). It verifies both files against their original SHA-256 hashes and tests selection.
2. Open a fresh ChatGPT image edit. Attach **only** [homepage.webp](homepage.webp), the complete 1536 × 1024 screenshot. Paste [prompt.txt](prompt.txt) verbatim. Do not attach the output or a real athlete photo for this control.
3. The original tool was `image_gen.imagegen` with `num_last_images_to_include: 1` and the prompt. All other options were omitted. This is a chat tool setting, not a public API parameter. The underlying model revision and seed were unavailable. Expect variation.
4. Compare the new result to [corum-hero.png](corum-hero.png), a 1672 × 941 PNG. Check the right-of-center face, ball under his right arm, blue #22 jersey, trailing Seattle defender and clean lower third. Inspect hands, eyes, helmet, numbers and tattoos at full size. Overlay the site's real headline separately. Do not reuse the mockup's statistics.
5. Save every attempt separately. The screenshot already supplies the entire pose. Reproducing it demonstrates reconstruction only. This output is an AI illustration, with likeness unverified. Never present it as a documented play.

## Check the persistent library first

Run from this directory. Arguments are league, player key, team, opponent and slot.

```sh
node library.mjs nfl fixture:corum LAR SEA hero
node library.mjs nba fixture:doncic LAL CLE story
node library.mjs nhl fixture:ovechkin WSH PHI story
```

The [catalog](library.json) stores the benchmark and three real photo leads. Only the benchmark is stored locally. The other entries are discovery links awaiting review. Corum initially returns `source-photo` because the PNG is test-only and the Browns game is a different matchup. Dončić and Ovechkin return `review`. These are test keys. For live records use the actual league and string form of `lead.featured.player_id` from Home Edition. Never join by name. Derive the opponent from the game, not from a filename.

The CLI reads human assessments and checks context, clearance, expiry and file integrity. It does not recognize faces or decide composition from pixels. Inspect the matches and reasons. Only `usable: true` permits reuse of the selected asset. Never render the first match by default.

## Review a candidate and save the decision

Open the full-resolution original. Verify athlete, team, uniform, opponent, game date, photographer, permitted use, edits and required attribution. Check the face, action, ball, headline space and edge clipping in the intended desktop and mobile slots. Record each independently.

| Slot verdict | Next step |
| --- | --- |
| as-is | Reuse the reviewed asset. Stop. |
| crop | Try CSS object-position or a non-generative crop first. Save focal point and preview it at actual card widths. |
| background | Preserve the athlete and equipment. Extend only the surrounding space or replace a distracting backdrop. Label synthetic scenery as an illustration. |
| review | Inspect before spending money. Missing approval is never permission to generate. |
| reference-only | Pose or composition cannot work. Seek a better original before considering a new scene with authorized references. |
| reject | Record the reason so another agent does not retry the same unsuitable image. |

Try the wide Dončić original unchanged first. For Ovechkin check whether cropping the portrait loses the stick or helmet before extending its sides. For Corum compare the [wider original](https://commons.wikimedia.org/wiki/File:Preseason_2025_Los_Angeles_Rams_at_Cleveland_Browns.jpg). A neutral image with no identifiable opponent may be reviewed separately for general use. Changing a background cannot turn a Cleveland photograph into evidence of a Seattle game.

Copy an entry into library.json with a unique id. Keep each original and derivative separate. Preserve source URL, original date, author, license link, required credit, changes, parent id, crop coordinates or prompt, reason, reviewer and review date. For example, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) requires attribution and disclosure of changes. Use `opponent: "*"` only for reviewed opponent-neutral assets. Never use it to bypass a mismatch.

Store permitted test files next to the catalog with relative paths. Compute `sha256` with `sha256sum FILE`. Keep restricted originals outside Git. Set rights to pending, blocked, test-only or cleared, with optional ISO UTC `expires`. Require a named reviewer and credit before clearance. Mark a finished derivative as `as-is` only after checking that slot. Use kind `photo` for real photos and ordinary crops or `illustration` for synthetic imagery. Save the catalog and rerun the identical query in a fresh process. Expect reuse with the same selected id and zero new generation calls. A missing or changed file requires repair and re-review.

## Decide whether generation earns its cost

For the separate replication experiment, retain three outputs per arm. A uses the mockup alone. B uses authorized identity photos alone with a standalone action prompt. C adds the Corum output as composition guidance only. For B and C specify the verified player, team, number, opponent, action and uniform. Ask for natural sideline lighting, telephoto depth of field, face near 67% across and 26% down, quiet lower third and no overlays. Never transfer Corum's identity to another athlete.

For each attempt log inputs, exact prompt, provider and model if exposed, elapsed time, cost if known, rejection reason and both rendered previews. Score likeness /25, realism /20, anatomy /15, uniform /15, composition /15 and matchup /10. Proposed pass is 85/100 with no identity, anatomy, uniform or context errors. Check against real photographs. A score cannot clear rights. Compare accepted cost and time against unchanged and cropped photos. Stop escalating an individual card once a simpler treatment passes. Test a player with no mockup before automating. Repeat with Cook, Nix and Maxey after verifying teams for the date.

## Automated pipeline (built December 27)

The manual workflow above (catalog file, `scripts/editorial_images.py`, named reviewer, pending rights) is gone. The owner's directive of December 27 asks for no manual selection, cropping or approval, so every step now runs on its own.

- **Library:** `backend/editorial_images.py` keeps athlete images in the database (`athlete_images`). Each row has the league and LP player id, team, season, an opponent or `*` for an opponent-neutral image reused all season, a status (`usable`, `needs_crop`, `needs_background_edit`, `reference_only`, `needs_generation`, `rejected`, `expired`), the file and its sha256, source, author, license and attribution, pose and action, focal points per card slot, the prompt and model when generated, the cost and the validation result. References and their verdicts go in `image_references`. Every step, with its cost and whether it called a generator, goes in `image_attempts`.
- **Pages only read:** a page asks for an image by player, team, opponent and slot. A usable asset is served; otherwise the page shows the team logo and the athlete is queued (`image_jobs`) at the priority of its place on the page. Nothing is generated during a request, and every lookup is logged with `generated = 0`.
- **Pipeline:** `backend/editorial_pipeline.py` works the queue in the background. It reuses a usable asset first. Otherwise it searches Wikimedia Commons for the athlete and keeps only machine-readable CC BY, CC BY-SA or public-domain grants: NC, ND and unreadable licenses are skipped, never assumed. Each eligible photo gets deterministic checks (size, sharpness) and a vision-model verdict in JSON: identity confidence, team, uniform, number, face, subject box, action, background, watermark, headline space and recommended action. The cheapest treatment that can work comes first: unchanged, smart crop, background extension, generative edit, then a new editorial illustration from an identity reference plus a current-uniform reference where Commons has one. A different model then checks the finished image as each card shows it (desktop lead, two phone heights, story card) with the headline drawn: likeness, uniform, number, anatomy, ball, artifacts, opponent-neutral, face clipping and headline readability, plus a measured contrast check. A failure is stored as `rejected` with its reasons and the next attempt tries again with those reasons in the prompt. When nothing passes within the budget the logo stays and the job is retried 24 hours later.
- **Money:** models run through OpenRouter with the server's `OPENROUTER_API_KEY`. Spending stops at `LP_EDITORIAL_RUN_BUDGET_USD` per run (default $1) and `LP_EDITORIAL_DAILY_BUDGET_USD` per day (default $2), with at most `LP_EDITORIAL_MAX_GENERATIONS` image calls per athlete (default 3). The recorded cost is OpenRouter's own figure for each call, plus the provider's figure when the call ran on our own provider key (OpenRouter reports those as 0).
- **Serving:** files go to `backend/data/editorial-media` (the writable data bind in Docker) and the backend serves them at `/api/editorial/<file>`, so a new image shows on web and in the app without rebuilding the frontend. Rejected images stay in `rejected/` and are never served.
- **Schedule:** `ops/systemd/legendarypicks-editorial-images.timer` queues today's lead, discoveries and free cards and works the queue every two hours from 8 AM to 10 PM Central. `python backend/editorial_pipeline.py enqueue-csv docs/research/editorial-images/players-needing-images.csv` adds the player list after the experiment has measured cost per usable image.
- **Disclosure:** a generated image carries "AI illustration" on the web card and in the app, and its attribution names the reference photo it was made from.
- `LP_EDITORIAL_ALLOW_TEST_ONLY=1` is a sandbox-only switch for rows marked test-only.

## Where the paid results are kept, and how prod reuses them

The first paid run was on dev on December 26: 4 athletes, 5 generated images, 1 rejected.

| What | Where |
| --- | --- |
| Working images, dev | `/root/legendarypicks/backend/data/editorial-media-dev/`, rejected ones in `rejected/` |
| Working rows, dev | `/root/legendarypicks/backend/data/picks.dev.db`: `athlete_images`, `image_attempts`, `image_references`, `image_jobs` |
| Backup | `/root/lp-data/editorial-library/dev-2026-12-26/`: `media/`, `library.db` (the four tables), `rows.json`, `reference-photos/` (the 46 eligible Commons photos at up to 1600 px, with `manifest.json`) |
| Run outputs, reports, screenshots | `/root/lp-data/editorial-run-2026-12-26/` |

All of these are on the server's disk, outside containers and `/tmp`. `backend/data/editorial-media*/` is ignored by git, so `git clean -fd` leaves it alone (`git clean -fdx` does not). The pipeline itself stores only the address and verdict of a reference photo, not the photo.

Prod can use the same images without generating them again. The LP player ids are the same in both databases for these four athletes. After the prod backend runs this code, and before the prod image timer is enabled:

```sh
cd /root/legendarypicks/backend
B=/root/lp-data/editorial-library/dev-2026-12-26
./venv/bin/python $B/restore.py data/picks.db data/editorial-media            # shows what it would do
./venv/bin/python $B/restore.py data/picks.db data/editorial-media --apply --skip=nfl-4775-19e927e58050
```

The script checks each file's sha256, refuses an athlete whose id, league or team differs in the target, and never overwrites a file or a row. The pipeline looks for a usable image before anything else, so these athletes then finish as `reuse` at $0. This was tested on a scratch database. The skipped image is Blake Corum's: it passed validation but shows two footballs.

## Integration boundary

This is an offline catalog, not a live homepage service. For production, keep files in durable media storage and persist the reviewed metadata. Resolve the selected asset before serving the edition in backend/home_edition.py. Pass only approved URLs, focal points, credit and disclosure through components/HomeEdition/types.ts to LeadStory.tsx and Sections.tsx. Keep the team-color fallback on misses. Never call a generator during page requests. Verify the rendered page on desktop and mobile, expired rights, team changes and a second request with zero additional generation.

## Players who need images (December 26)

`players-needing-images.csv` lists every player on the LP prop board (NFL, NBA, NHL, NCAAF) from December 20 to 26, 1,595 players, read from the production API with `scripts/editorial_image_needs.py` (its first argument is the database that holds the library). Each row gives the league, team, LP player id, name, days on the board and prop lines in those 7 days, whether the player led the homepage or a discovery and had a free card on December 26, and what the library holds for them. 1,592 have no image. Rows are ordered within each league by today's leads first, then days on the board, so the top of each league is the order to fill. Rerun the script on the server to refresh it.

Aaron Nesmith (nba, 25160), the December 26 lead, has no free Pacers-era photo on Commons. The only one, `File:Aaron Nesmith (51688510120).jpg` (CC BY 2.0), shows him with the Boston Celtics in 2021. The pipeline uses it as an identity reference for a generated Pacers illustration, never as the published image.

## Backfill the recent prop-board cohort

A local photo library should be populated before an athlete appears in a preview. Do not mirror
Commons: the December 29, 2026 media statistics list roughly 152 million files and 1.18 PB,
and this job needs only the relevant athletes. Use the existing free worker's queue and library;
never feed this cohort to the paid image job. The dated December 26 inventory contained 1,595
athletes across NHL (600), NFL (497), NBA (267) and NCAAF (231); regenerate the population
from the target database rather than importing IDs from another environment.

On the managed host, verify the checkout and LP runtime, then check free memory, filesystem
capacity and the media directory. On **dev only**, from the backend:

```bash
PY=/path/to/approved/lp-python
DB=/root/legendarypicks/backend/data/picks.dev.db
MEDIA=/root/legendarypicks/backend/data/editorial-media-dev
df -h "$DB" "$MEDIA"; df -i "$DB" "$MEDIA"; du -sh "$MEDIA"; free -h; uptime
"$PY" athlete_photo_worker.py --db "$DB" --media "$MEDIA" backfill --days 7
```

The default is read-only. It uses the target DB player identity and current team, group by league
and LP player ID, and the Central game-date window. It reports both hero and mobile slot
coverage, unresolved identities, existing queue status and new jobs. It covers only supported
free-worker leagues (NFL, NBA, NHL, MLB, NCAAF). It does not claim to cover every player in
other sports or the whole player database. The existing daily slate warmer supplies upcoming
rosters. Review the plan; after the owner approves dev queue writes:

```bash
"$PY" athlete_photo_worker.py --db "$DB" --media "$MEDIA" backfill --days 7 --apply
"$PY" athlete_photo_worker.py --db "$DB" --media "$MEDIA" --api http://127.0.0.1:8096/api work --max-jobs 20 --min-free-gib 5
"$PY" athlete_photo_worker.py --db "$DB" --media "$MEDIA" backfill --days 7
```

Do not run a second worker while the timer's worker is busy. The worker lock enforces this.
The suggested 5 GiB reserve is a starting point for this shared host: increase it if DB or other
service allocations require more. It is checked between players, not a hard per-file size
limit. Measure the first batch's wall time, candidate count, free space, bytes retained and
actual photo coverage; choose the next batch size from that evidence. Existing timer runs
can drain the queue; before relying on unattended processing, have the server agent confirm
the configured disk reserve, rate limits, bounded runtime and monitoring. Do not install or
restart timers without approval.

Re-running the seed command does not duplicate jobs or reset provider retry dates. Confirm that
the second plan has zero new targets on unchanged input. It leaves completed jobs with missing
slots visible in the report for investigation instead of repeatedly crawling the same athlete.
The worker additionally tries direct Wikidata P18 references as candidate titles without
skipping the existing Commons rights, identity, scene and crop checks. A source outage is
incomplete, not a negative finding. Respect backoff and do not bypass rate limits.

Acceptance: freeze the target population; report valid photos in both slots, partial coverage,
no eligible sources, provider failures, pending searches and unresolved identities separately.
Compare the five featured slides against their actual media URLs on desktop and mobile web.
### Carousel-first recovery (required before any further bulk batches)

The worker reads the target server's actual `/api/home/edition` and `/api/home/live` before
each athlete, including before the first job of every batch, and once more after the final job.
The Home lead/discoveries' athlete identity and both hero/mobile slots are the priority source,
not the speculative queue. An active result subject, when present, takes precedence over the
pregame prop. Canceled/postponed/suspended games are not eligible. A missing visible slot
reserves the queue even if no featured job is due: **zero background jobs may run** while that
miss remains. An unavailable/mismatched API response fails closed. A league filter cannot
exclude featured athletes from other leagues.

When a text-search-only retry was deferred by Commons' actual busy response, its old bulk
deadline is shortened to the end of the shared 10-minute provider cooldown, not reset on
each poll. Persisted provider refusals also restore text-search cooldown across process
restarts; skipped requests do not extend it. Other failures and fully exhausted searches
keep their existing retry policies. The worker exits a blocked batch with named missing players,
slots, queue statuses and retry dates in the log, rather than spinning or doing bulk work.
Do not immediately loop empty blocked batches. Retry after the indicated deadline; the current
two-hour timer may otherwise delay recovery, so supervise the dev test and arrange an approved
retry schedule. Never force-reset the provider wait.

Before more network requests, reuse valid local photos. For missing slots the worker can
atomically refresh only the carousel image fields in the matching published Home snapshot
under the publisher's lock, retaining the edition, text, research and provider exclusions.
It re-reads the served API and records the refresh in the image audit; if the publisher
changed concurrently, the snapshot is not overwritten. No change to production or native.

Server verification before merging:
1. Pause the old bulk loop and ensure no old worker holds the media lock. Confirm the branch
   commit, canonical 3.12 `lp-python`, matching dev DB/media/API and disk reserve. The service
   still names the legacy venv: do not restart it until the approved runtime path is verified
   and the managed unit change is authorized.
2. Fetch both live endpoints and list each current slide's athlete, game and hero/mobile URL.
   Record baseline coverage on desktop and mobile. Run the offline photo tests on the approved
   Python. On a copy, reproduce the delayed-featured-vs-due-background case and check the
   snapshot compare-and-swap and failure cases.
3. Run one explicit dev `work --max-jobs 20 --min-free-gib 5` batch using the API above.
   Confirm each logged carousel job belongs to the actual missing slide list, regardless of
   prior priority or league. Check job attempts and retry dates: if any missing slot is blocked,
   no unrelated attempts may increase. If the carousel changes, the next job must reflect it.
4. Fetch the edition again and GET each of the two image URLs per slide; verify HTTP success,
   real player identity, correct crop, attribution and visible desktop/mobile cards on the
   exact public dev tunnel. Report before/after coverage, unavailable sources, waiting jobs,
   background attempts and provider requests separately. If no eligible licensed photo exists,
   report it as unresolved, not a successful acquisition. Do not claim resolution from new
   library rows alone. Only after no visible slots are missing can background jobs resume.

No deploy, merge, timer installation or production operation is implied by this branch.
