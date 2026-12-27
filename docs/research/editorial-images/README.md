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

## Homepage integration (built December 26)

The rules above now run in the homepage. They do not replace this offline prototype, and a parity test keeps both in step.

- `backend/editorial_images.py` makes the same decision as `library.mjs` for the same row. It keys on Home Edition's real player id (Corum `4775`, Dončić `29413`, Ovechkin `25921`). It never generates, downloads or edits. Each lookup is logged in `editorial_image_lookups` with `generated = 0`.
- `data/editorial-images/catalog.json` is the reviewed catalog. Cleared files are served from `public/editorial/`. Imported originals stay in `backend/data/editorial-originals/` and are never served.
- `backend/home_edition.py` resolves the lead (`hero`, `mobile`), the discoveries and the story cards (`story`). It takes the opponent from the game. A miss keeps the team-color card.
- `components/HomeEdition/EditorialPhoto.tsx` draws the image at its focal point with the credit, plus "AI illustration" when the image is synthetic.
- `scripts/editorial_images.py` has four commands. `import` fetches a Commons original with its author, license and date (Creative Commons or public domain only, sha1 checked). `crop` makes a non-generative crop and records the box and focal point. `preview` renders each slot at real card widths. `review` records verdicts, rights and the reviewer, and clearing needs a named reviewer. `review --publish` serves an original unchanged.
- `LP_EDITORIAL_ALLOW_TEST_ONLY=1` is a sandbox-only switch. It lets a test-only `as-is` row render, labeled "Test only". Production never sets it.

Next for Dončić and Ovechkin, on a host that can reach Wikimedia:

```sh
python scripts/editorial_images.py import --commons "File:Luka_Doncic_and_Nae'Qwan_Tomlin_(55095317361).jpg" \
  --id doncic-cle-original --league nba --player 29413 --team LAL --opponent CLE
python scripts/editorial_images.py import --commons "File:Alexander_Ovechkin_in_2026.jpg" \
  --id ovechkin-2026-original --league nhl --player 25921 --team WSH --opponent PHI
python scripts/editorial_images.py preview --id doncic-cle-original   # unchanged first
python scripts/editorial_images.py preview --id ovechkin-2026-original
```

Then crop only where the unchanged original fails its slot. For example, crop Dončić without Tomlin, proposed as `--opponent '*'`, or make a landscape Ovechkin crop that keeps the stick and helmet. Preview the crop. A person then records the verdict with `review`. Rerun the same lookup in a fresh process and expect the same selected id with zero generation.

## Integration boundary

This is an offline catalog, not a live homepage service. For production, keep files in durable media storage and persist the reviewed metadata. Resolve the selected asset before serving the edition in backend/home_edition.py. Pass only approved URLs, focal points, credit and disclosure through components/HomeEdition/types.ts to LeadStory.tsx and Sections.tsx. Keep the team-color fallback on misses. Never call a generator during page requests. Verify the rendered page on desktop and mobile, expired rights, team changes and a second request with zero additional generation.

## Players who need images (December 26)

`players-needing-images.csv` lists every player on the LP prop board (NFL, NBA, NHL, NCAAF) from December 20 to 26, 1,595 players, read from the production API with `scripts/editorial_image_needs.py`. Each row gives the league, team, LP player id, name, days on the board and prop lines in those 7 days, whether the player led the homepage or a discovery and had a free card on December 26, and what the library holds for them. 1,592 have no image. Rows are ordered within each league by today's leads first, then days on the board, so the top of each league is the order to fill. Rerun the script on the server to refresh it.

Aaron Nesmith (nba, 25160), the December 26 lead, has no free Pacers-era photo that this search found. The only Commons photo, `File:Aaron Nesmith (51688510120).jpg`, shows him with the Boston Celtics in 2021, so if imported it belongs under team BOS, where it never serves a Pacers lead.
