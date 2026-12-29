# 2026-12-26 — Pro billing, athlete images and live game safeguards

[December index](README.md)

## Accounts and media

Server-side subscription checks and signed Stripe webhooks supported the web checkout and mobile entitlement work ([8eddfb4f](https://github.com/micahp/legendarypicks/commit/8eddfb4f), [f2cfcfcf](https://github.com/micahp/legendarypicks/commit/f2cfcfcf), [8cb6380a](https://github.com/micahp/legendarypicks/commit/8cb6380a)). The [billing implementation record](https://github.com/micahp/legendarypicks/commit/b3254f89) describes the history gate. No purchase count follows from those changes.

Home began using reviewed images and phone-specific crops. The athlete library gained automated collection and surfaced provider failures ([04da0dc9](https://github.com/micahp/legendarypicks/commit/04da0dc9), [3c40092d](https://github.com/micahp/legendarypicks/commit/3c40092d), [e38c47d2](https://github.com/micahp/legendarypicks/commit/e38c47d2)). Official NFL highlights linked to specific plays using existing ESPN data ([1f8e2589](https://github.com/micahp/legendarypicks/commit/1f8e2589)).

## Data integrity

[62f83476](https://github.com/micahp/legendarypicks/commit/62f83476) changed recent performance to count games and refused Bovada batches already underway. Check both the provider and stored start times when investigating historical lines. NBA injury and fantasy scheduling changed at [41770fdb](https://github.com/micahp/legendarypicks/commit/41770fdb), followed by hourly production scoring configuration at [d670cef2](https://github.com/micahp/legendarypicks/commit/d670cef2).
