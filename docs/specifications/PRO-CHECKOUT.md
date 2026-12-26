# Legendary Pro checkout

December 26, 2026 · Built on `feat/pro-checkout`, not deployed. Pilot context:
[STRATEGY-monetization.md](../STRATEGY-monetization.md).

Legendary Pro ($9.99 a month, $79.99 a year) is sold through Stripe's hosted Checkout on the web.
Pro belongs to the passwordless account the app already uses for the CFP challenge
([MOBILE-COMPETE.md](MOBILE-COMPETE.md)), so someone who pays on the web and signs in on the phone
with the same email gets Pro in the app too. The app has no purchase button: it is in no store
yet, and once it is, Apple and Google rules decide what it may show.

## What is where

| Piece | File |
| --- | --- |
| Stripe calls (standard library, no SDK) and webhook signature check | `backend/stripe_api.py` |
| Subscriptions table, Pro rule, event handling | `backend/billing_store.py` |
| Who may read history: Pro, today's free cards, or gate off | `backend/entitlements.py` |
| `/api/billing/*` routes | `backend/routers/billing.py` |
| History gate on `/api/props/history`, `/api/props/player/{id}/history`, `/performance` | `backend/routers/props.py` |
| Pro windows on every homepage research row | `backend/home_edition.py` (`with_windows`), `backend/routers/home.py` |
| Free cards recorded each time the homepage edition is built | `home_edition.build` → `entitlements.record_free_cards` |
| Web session, `authFetch`, `useAccount` | `lib/session.ts` |
| Email code sign-in on the web | `components/Account/SignIn.tsx` |
| Plans and checkout, welcome page | `pages/pro.tsx`, `pages/pro/welcome.tsx` |
| Locked preview in place of a chart | `components/Props/LockedResearch.tsx` (PropChart, MarketSlateBoard, /props performance) |
| Terms, Privacy, Refunds (drafts for the owner's approval) | `pages/terms.tsx`, `pages/privacy.tsx`, `pages/refunds.tsx` |
| App sends the session with history calls; locked note | `mobile/apiClient.cjs`, `mobile/AuthContext.js`, `mobile/NativePropsBoard.js` |
| Tests | `backend/test_billing.py`, `components/Props/LockedResearch.test.tsx`, `components/Account/ProPage.test.tsx`, `mobile/tests/readJsonStatus.test.cjs` |

## Routes

All under `/api/billing`, all `Cache-Control: no-store`.

- `GET /config` → `{open, test_mode}`. `open` only when a restricted key, both price ids, the site
  address and the webhook secret are set.
- `GET /status` (signed in) → `{signed_in, name, pro, plan, status, renews_at, cancel_at_period_end,
  can_manage}`. No Stripe ids leave the server.
- `POST /checkout` (signed in) `{plan: monthly|annual, return_to}` → `{url}` on
  `checkout.stripe.com`. The price comes from the server's env, never the browser. `return_to`
  must be a same-site path. Ten attempts an hour per account. An account that is already Pro gets 409.
- `GET /confirm?session_id=` (signed in) → reads the Checkout Session and its subscription from
  Stripe, checks it belongs to this account and this mode, then records it. The redirect alone
  grants nothing.
- `POST /portal` (signed in) → Stripe Customer Portal link to cancel, switch plans, update the card
  and see receipts.
- `POST /webhook` → Stripe only. Handles `checkout.session.completed`,
  `customer.subscription.created/updated/deleted`, `invoice.payment_failed`.

**Pro** means the latest subscription state says `active` or `trialing` and its period has not
ended. Cancel at period end keeps Pro until the end. `past_due`, `unpaid`, `incomplete`, `paused`
and `canceled` lock again. Deleting an account with a renewing subscription is refused until Pro
is cancelled, so nobody is charged for an account that no longer exists.

## The gate

`LP_PRO_GATE=1` turns it on. Until then every route behaves as it did, so this branch can merge
into `dev` before checkout opens. With the gate on, a guest asking for a line that is not one of
today's free cards gets `{locked: true, games_available, first_game, latest_game}` and no game
values or hit rates. Pages show the locked preview, never "no history". Players, markets and
today's lines stay searchable for everyone. The day's free set is every card the homepage showed
as free that day (Central time), so a link someone followed from a free card keeps working.

## Server env

| Variable | Value |
| --- | --- |
| `LP_STRIPE_KEY` | A **restricted** key, `rk_test_…` then later `rk_live_…`. A full `sk_` key is refused. |
| `LP_STRIPE_WEBHOOK_SECRET` | `whsec_…` for the endpoint `https://<site>/api/billing/webhook` |
| `LP_STRIPE_PRICE_MONTHLY`, `LP_STRIPE_PRICE_ANNUAL` | `price_…` ids of the $9.99/month and $79.99/year prices |
| `LP_SITE_URL` | The site's `https://` address, for Stripe's return links |
| `LP_PRO_GATE` | `1` to make history a Pro feature |
| `NEXT_PUBLIC_LP_SUPPORT_EMAIL` | Contact address shown on Terms, Privacy and Refunds (build time) |

Existing: `LP_COMPETITION_DB`, `LP_AUTH_SECRET`, `LP_SMTP_*` (sign-in codes by email).

## Security

Supply-chain attacks such as the May 2026 TanStack npm compromise stole credentials from every
machine that installed a bad package version, so this design assumes a key on a server can leak
and limits what a leaked key can do. Each measure says what it stops and what it doesn't.
Server-specific checks and hardening are kept outside this public repository.

### 1. Restricted Stripe keys with only what checkout needs

The backend refuses any key that isn't `rk_…`. The owner creates the key in the Stripe dashboard with
only these permissions:

| Resource | Permission | Used for |
| --- | --- | --- |
| Checkout Sessions | Write | start checkout, read it back on the welcome page |
| Subscriptions | Read | status and renewal date |
| Customer portal | Write | the Manage subscription link |
| Customers | Read | reuse a returning buyer's customer record (add only if Stripe asks for it) |

Everything else is None: charges, refunds, payouts, balance, transfers, payment methods, bank
accounts, webhooks endpoints and account settings. If Stripe refuses a call, its error names the
missing permission; add only that one.

- **Stops:** a stolen key being used to refund money away, pay out, move the balance or
  read card or bank details. With this key an attacker can create checkout pages for the account's own
  prices and see subscription status, nothing more.
- **Doesn't stop:** someone who gets into the Stripe **dashboard** (a stolen password or session).
  That is what section 6 is for. Changing the payout bank account is a dashboard action no API key
  can do.

### 2. A Stripe account of its own, and keys per product

Stripe lets one login hold several accounts, each with its own balance, payouts and keys.
Legendary Picks gets its own account, shared with no other product.

- **Stops:** a leak in another product touching Legendary Picks' money or customers, and the
  reverse.
- **Doesn't stop:** someone who gets the shared login. Section 6 covers that.

### 3. The key lives only in the backend's env, never in the repo or the browser

- `LP_STRIPE_KEY` and `LP_STRIPE_WEBHOOK_SECRET` go only in the API container's env file on the
  server: owned by the user that runs the stack, `chmod 600`, not in git, not baked into the image.
- The web never sees them: nothing named `NEXT_PUBLIC_` holds a Stripe value. The browser only
  ever gets a `checkout.stripe.com` or `billing.stripe.com` link.
- Errors and logs carry Stripe's message, never the key or a request body. A refused key's error
  doesn't print it either (tested).
- Rotate: create the new restricted key, swap it in, restart the API, then delete the old key in
  the dashboard. Do it at once if anything suggests exposure, and otherwise on a fixed schedule.

- **Stops:** the key leaking through git, a page's JavaScript, or a log someone shares.
- **Doesn't stop:** malware running as a user that can read that env file. Section 5 and keeping
  each product under its own Linux user shrink that risk.

### 4. Webhooks must prove they came from Stripe

Every webhook needs a valid `Stripe-Signature` (HMAC-SHA256 over the timestamp and raw body with
the `whsec_` secret). A timestamp more than five minutes off is refused, so a captured request
can't be replayed. Each event id is applied once, older events never overwrite newer ones, and a
live event is ignored by a test server and the reverse. Access also needs either a signed event or
a checkout the server read back from Stripe itself.

- **Stops:** anyone granting themselves Pro by posting fake "payment succeeded" events or by
  visiting the welcome page with a made-up session id.
- **Doesn't stop:** someone holding the `whsec_` secret could forge events, but only to grant
  Pro. It can't move money.

### 5. Fewer packages, pinned packages, no install scripts

- Billing adds **no new package** on either side: the backend talks to Stripe with Python's
  standard library and the web uses the existing React and Next.
- The web install has a lockfile (`package-lock.json`, 890 entries, no `@tanstack` package).
  Production installs use `npm ci` (exactly the lockfile) and not `npm install`.
- Only `@swc/core` and `fsevents` declare install scripts. If a production build works with
  `npm ci --ignore-scripts`, that becomes the standard, so a future bad package can't run code at
  install time.
- Don't take a dependency upgrade on the day it's published. Most bad versions are caught within
  hours or days, and the TanStack versions were pulled within about three hours.
- Python packages install only from the reviewed lock (`backend/requirements-*.lock`, with hashes),
  as AGENTS.md already requires.

- **Stops:** most install-time attacks like TanStack's, and surprise upgrades.
- **Doesn't stop:** a bad package that's already in the lockfile, or one that runs its payload
  when the app starts rather than at install. Lockfile reviews and the waiting period are the
  defense there.

### 6. Stripe dashboard settings (the account owner's steps)

- Two-step sign-in on the Stripe login with a passkey, a security key or an authenticator app,
  not SMS. Keep the backup codes offline.
- A unique password and a separate, secured email for the Stripe login. Whoever controls that
  email can reset the Stripe password.
- Email notifications on for payouts, bank-account changes, new team members and new API keys,
  sent to an inbox he reads.
- Team: only the owner as Administrator. If anyone else needs access, give them the narrowest role,
  and never let them create keys.
- Payout schedule: on a delay you're comfortable with, so a payout to a changed bank account can be
  noticed and stopped.
- Every few weeks, look over the API keys list and delete any key not in use.

- **Stops:** the dashboard takeover that API-key limits can't stop, and an unnoticed bank change.
- **Doesn't stop:** a compromised email account or phone. Secure those the same way.

## Owner's steps before live payments

1. Create a separate Legendary Picks account in Stripe (section 2). Test mode works right away.
2. In test mode: two products, monthly $9.99 and annual $79.99, a restricted key (section 1), a
   webhook endpoint for the five events, and the Customer Portal turned on with cancel and plan
   switching. Put the ids in the server env (section 3); never paste them in chat.
3. Activate live payments with Innovative Hype's details and bank account; repeat step 2 in live
   mode.
4. Approve or change the Terms, Privacy and Refund wording, and set a support address.
5. Decide how to handle sales tax. Stripe Tax costs 0.5% per transaction; Texas may treat a data
   subscription as taxable.

## How it's shown working

Stripe test mode on the LP server, real LP data, `LP_PRO_GATE=1`:

1. Guest: a free homepage card's chart opens; a locked row's player page shows the locked preview;
   `curl /api/props/history` for that line returns `locked: true` with no games.
2. Unlock with Pro → sign in with an email code → Stripe test Checkout → test card 4242 4242 4242
   4242 → welcome page → back on the same player, unlocked (GIF).
3. Homepage research signed in as Pro: every row shows L5/L10/L20.
4. Fresh browser, sign in again: still Pro.
5. Customer Portal cancel: still Pro, "won't renew"; a Stripe test clock past the period end
   locks it again.
6. In the Customer Portal, switch the card to test card 4000 0000 0000 0341 (it attaches but every
   charge fails), then move the test clock to the renewal: the renewal fails, the subscription goes
   past due and access ends.
7. A webhook with a bad signature gets 400; a replayed one is refused.
8. `python -m unittest test_billing`, the web tests and `npm ci --ignore-scripts && next build` pass.
