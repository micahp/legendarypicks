# Pregame story lead and preview freshness

[Pregame story strategy](../STRATEGY-pregame-stories.md) · [Roadmap](../ROADMAP.md) · December 25, 2026 · Built on `feat/pregame-story-lead`, not deployed

This is how the game page leads with one verified comparison beside one featured prop.
It also covers how the existing preview paragraph stays in step with the data it cites.

## Story lead

`GET /api/game/{league}/{game_id}/lead` (`backend/story_lead.py`) covers NFL, NBA and NHL. No model is called.

**Featured prop.** A candidate is a player-market from `FEATURE_MARKETS` that meets all of these:

- The line was captured before the game's start. A line last seen after the start is not a pregame line.
- The player's team is one of the two teams.
- The line is at least the market's minimum.
- The player has at least 10 earlier games in the same history the prop chart reads (`routers.props.prop_history`).

Lines follow the [prop history audit](../evaluation/prop-history-audit/2026-12-25/REPORT.md)'s rule (`audit_prop_history.choose_main_line`):

- Each provider is judged alone, in `PROVIDER_ORDER` (PrizePicks first).
- Only the provider's last pregame capture counts. Its main line is the only line there, or the two-sided line priced closest to even money. With no single main line (a tie, or several unpriced lines), the next provider is used.
- A provider family whose recent rows for the league were last seen after the start more than 20% of the time is not used (`load_provider_health`, last 14 days, at least 50 rows). In December that left out Bovada for NBA (85%) and NFL (44%). The lead lists them in `excluded_providers`.

Version 2 compares the last five games with the preceding sample using a standardized change in clearance rate. Pushes get half credit. The line-size adjustment is capped at 0.05. Ties favor the larger line, then the player name.

The game page keeps the winner at `lead` and reads up to four more player-market pairs from `lead.alternatives`, in rank order. One player may appear in multiple markets. The entire set freezes at kickoff. Older single-card payloads still render. Use arrows, dots or a horizontal swipe to switch. The shared URL adds `card=player_id:market:line` to `?story=lead`. If that line leaves the set before kickoff, show a notice and the top card.

The matchup preview appears once beneath the prop research. If the preview is unavailable, use the lead's scoreboard context there. NFL model-written previews use captured pregame records, with schedule wins, losses and ties as fallback. Never reconstruct a record from wins and losses alone when a tie exists.

**Homepage follow-up, separate change.** Let readers browse multiple ranked stories in the homepage lead slot with the same arrows, touch gestures and dots. Preserve the first story, per-card links and existing research access rules. Decide whether to group by matchup or mix games before changing the edition API.

**Withheld evidence.** A team gets no featured player while its latest final has no box scores in the logs (`stale_teams` in the response). Its history would be missing that game.

**Content.** Each lead has:

- a header: matchup, date and time in CT
- a headline in one of three forms: a streak over the line, five straight under it, or k of five
- a supporting paragraph
- the window comparison: last 5, 10 and 20 games against the same threshold, the preceding 15, and pushes counted separately
- a last-5 table
- the provider, line and capture time
- the caveat from the strategy document
- records and streaks, plus any certain stakes lines from `stakes.py`
- links to the player's history (`/player/{id}?league=&market=&line=`, which opens that chart), all game props (`#props`) and the shared link (`?story=lead`)
- an evidence list giving the source and observation time of each material claim

**Storage.** Leads are stored in `game_story_lead`:

- A lead is rechecked at most every `LP_STORY_LEAD_RECHECK_SECONDS` (default 900).
- `built_at` changes only when the visible content changes.
- When the evidence no longer supports a stored lead, it is marked `withheld` and served nowhere.
- After the game starts, the last pregame lead is served with `frozen: true`. A shared link therefore shows the evidence that was sent.
- `kick_game_stories` warms leads for upcoming games in the background, so News can title a preview with its lead.

**News.** `/api/news/game-stories` titles a preview by its lead headline and adds a `lead` summary and `link`. The web News page shows these cards. The native feed uses the same titles.

## Preview freshness (legacy model-written paragraph)

Before this change, `generate_game_story` returned a cached preview that had form and stakes forever. The 76ers-Lakers preview kept 22-6 and 19-10 after both records moved.

**Rechecking.** Each preview now stores a fingerprint of its grounding, which holds every fact the writer may use. The grounding is rebuilt at most every `LP_STORY_EVIDENCE_RECHECK_SECONDS` (default 900).

- When the facts change, the whole story is rewritten, so its claims are recomputed together.
- When the facts change but the rewrite fails, the story is withheld (`status: withheld_stale`).
- `generated_at` moves only with the text.
- A live game never rewrites its preview.
- The last preview before kickoff is kept in `game_story_pregame`. `/story` serves it as `pregame` next to the recap.

**Differential label.** The grounding's differential label now names the sport's unit:

| League | Label | Source |
| --- | --- | --- |
| NFL, NBA | Point differential per game | Our standings stores |
| NHL, soccer | Goal differential, season total | ESPN |
| MLB | Run differential | — |

Untraced fields are omitted. A model-written story that says "run differential" outside baseball is discarded.

## Not built

- Injury, lineup and role changes in the lead. LP has no verified current availability feed.
- The Pro offer and paywall, keeping the selection through sign-in, and the daily three to five unlocked cards.
- Measurement of chart opens, sends, recipient opens and the A/B split.
- A preview image (Open Graph) for shared links.
