# 2026-12-23 — Mobile acceptance, graded picks and daily fantasy

[December index](README.md)

## Release boundary

The [mobile ledger at acceptance](https://github.com/micahp/legendarypicks/blob/40dee3b5/mobile/RELEASES.md) closed V0. V0.2 still had unresolved requirements, V0.3 remained a candidate and V0.4 was deferred. Device verification used the production API. Email sign-in and real notification delivery still needed the evidence listed in the ledger.

## Implementation

The app shared one account session ([3b6d0c89](https://github.com/micahp/legendarypicks/commit/3b6d0c89)). Scheduled game-winner grading and the mobile record connected picks to outcomes ([f6a47a2d](https://github.com/micahp/legendarypicks/commit/f6a47a2d), [8173ebac](https://github.com/micahp/legendarypicks/commit/8173ebac)). NBA daily classic slates superseded the weekly format ([98dd74b4](https://github.com/micahp/legendarypicks/commit/98dd74b4)). News grouped related publisher coverage within league scope ([9e3b25df](https://github.com/micahp/legendarypicks/commit/9e3b25df)). Season totals were scheduled after the underlying logs ([3092a2ae](https://github.com/micahp/legendarypicks/commit/3092a2ae)).
