# 2026-12-22 — Baltimore–Pittsburgh snapshot repair and mobile lineups

[December index](README.md)

## Keep the snapshot history with the grades

The builder now recognizes several ways RotoWire reports elevations. V1 Complete uses the roster in the supplied snapshot ([f0788af9](https://github.com/micahp/legendarypicks/commit/f0788af9)). All four models reran Baltimore–Pittsburgh with Badgley elevated as Pittsburgh’s kicker ([085f0179](https://github.com/micahp/legendarypicks/commit/085f0179)). The V1.5 pack hash changed, which changed the draws. Treat its before/after scores accordingly.

[99cf9531](https://github.com/micahp/legendarypicks/commit/99cf9531) and [4d57caf8](https://github.com/micahp/legendarypicks/commit/4d57caf8) allow completed research games on unverified snapshots to appear in evaluation. Preserve verification status when interpreting [Week 15 grades](../../../evaluation/week-15/REPORT.md).

## Product and feeds

The weekly NBA lineup work connected the published pool, injury status and scoring ([737e7595](https://github.com/micahp/legendarypicks/commit/737e7595), [43d42e9c](https://github.com/micahp/legendarypicks/commit/43d42e9c), [0a1960e6](https://github.com/micahp/legendarypicks/commit/0a1960e6)). NHL standings gained a separate hourly job ([d099dd17](https://github.com/micahp/legendarypicks/commit/d099dd17)). PWHL routing and timeouts were corrected ([4d43644f](https://github.com/micahp/legendarypicks/commit/4d43644f)). Release commits [22f6a4d3](https://github.com/micahp/legendarypicks/commit/22f6a4d3) and [4069c2c5](https://github.com/micahp/legendarypicks/commit/4069c2c5) recorded v10.5.1 and v10.5.2, including football play-by-play and bowl names.
