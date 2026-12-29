# 2026-12-24 — Account picks, Watch and college football coverage

[December index](README.md)

## Participation

The picks service stored scores, state, participation events and account-owned picks ([22acf8f9](https://github.com/micahp/legendarypicks/commit/22acf8f9)). Follow-ups preserved text account IDs and kept evening games open across UTC midnight ([5da8dec4](https://github.com/micahp/legendarypicks/commit/5da8dec4), [783bb829](https://github.com/micahp/legendarypicks/commit/783bb829)). A live pick could lead mobile Home ([91c144ea](https://github.com/micahp/legendarypicks/commit/91c144ea)). The NBA schedule gained ESPN IDs from stored scoreboards ([0e3ebbca](https://github.com/micahp/legendarypicks/commit/0e3ebbca)).

## Coverage and failure handling

Watch collected verified broadcasts, surfaced the publisher and start time, and exposed fetch failures ([ecc46cf6](https://github.com/micahp/legendarypicks/commit/ecc46cf6), [505a4def](https://github.com/micahp/legendarypicks/commit/505a4def)). Mobile added Watch under More ([328e6fd7](https://github.com/micahp/legendarypicks/commit/328e6fd7)). When CFBD quota runs out, the college football fallback uses SportsDataverse logs, records their source in settlement reasons and runs hourly on game days ([550e2ed5](https://github.com/micahp/legendarypicks/commit/550e2ed5), [3841bc4a](https://github.com/micahp/legendarypicks/commit/3841bc4a), [3d1dbf02](https://github.com/micahp/legendarypicks/commit/3d1dbf02)).
