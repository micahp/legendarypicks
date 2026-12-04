# KC at LA Rams: Week 13, 100 seeds per model

The five requested batches completed on workspace host vmi2215705 using CPython 3.12.13 and the locked runtime. Each model used seeds 300001–300100. Counts and scores below were reconstructed from the chunk reports; every chunk hash was checked against its manifest and every reported game was complete and valid under its runner's acceptance gate.

| Model | Valid | KC wins | LAR wins | Ties | Mean KC points | Mean LAR points |
|---|---:|---:|---:|---:|---:|---:|
| v1 | 100 / 100 | 45 | 55 | 0 | 27.31 | 28.51 |
| v1.5 | 100 / 100 | 51 | 49 | 0 | 27.91 | 27.19 |
| v1.6 | 100 / 100 | 51 | 48 | 1 | 27.91 | 27.47 |
| v1.7 | 100 / 100 | 51 | 49 | 0 | 29.18 | 28.86 |
| v2_frozen | 100 / 100 | 51 | 48 | 1 | 26.26 | 25.63 |

The 100 simulations per model are a small sample, and their results are not evidence of model accuracy. Inputs were frozen for this matchup; execution completed after kickoff, so this report does not establish a prospective prediction published before kickoff. No comparison against the actual game result has been performed.

## Provenance and acceptance

The exact model commits, input hashes, runtime lock, chunk hashes and results are in the three accompanying manifests; individual scores and seed identifiers are in [scores.json](scores.json). The raw outputs remain on vmi2215705 under `/root/runs/week-13/tnf-kc-la-2026-12-03-100seed-workspace/`.

V1.7's initial smoke was rejected because the runner accepted `valid_final` but the result used `release_validated_final`. The isolated retry changed the gate to accept that scope only with `forecast_release_validated=true`; its runner commit is `c214579f6574cfcff0112418157b65aed92b2f86`. This is a different acceptance gate from the original and the change is recorded in [v1.7-gate.patch](v1.7-gate.patch). The rejected artifacts are retained in `outputs-run3/v1.7`; the completed retry is in `outputs-run4/v1.7`. These results have not been independently audited beyond the checks described above.
