# E4 confirmation - narrowed candidates with freshness evidence

New queries, hypotheses and decision rule fixed beforehand in [ADR 0013](../../docs/adr/0013-narrowed-evidence-fusion.md), section D. Brackets are 95% bootstrap intervals over queries; differences are paired.

- **K1**: S7 wrong content@10, `fw_narrow` minus `rrf_narrow`, interval below 0.
- **K2**: S7 nDCG (label), `fw_narrow` minus `rrf_narrow`, then minus `freshness_weighted`, both intervals above 0.
- **K3**: S6 nDCG (narrow oracle), `fw_narrow` minus `rrf_narrow`, interval below 0. This one is a cost.
- **K4**: S6 nDCG (label), `fw_narrow` minus `rrf_narrow`, lower bound at least -0.02.

## ecommerce

Run `883292bee0` (2026-12-27T15:53:20 UTC), commit `841b925`, seed 20261227, 3 trials, 40 queries. Finished confirmation runs on this domain: 1; the latest is used.

| Policy | S0 nDCG (label) | S6 nDCG (label) | S6 nDCG (narrow oracle) | S7 nDCG (label) | S7 wrong content@10 | Fewest results |
|---|---:|---:|---:|---:|---:|---:|
| rrf | 0.408 [0.352, 0.462] | 0.408 [0.352, 0.462] | 0.488 [0.443, 0.532] | 0.339 [0.286, 0.392] | 0.139 [0.123, 0.156] | 10 |
| freshness_weighted | 0.408 [0.352, 0.462] | 0.376 [0.323, 0.429] | 0.448 [0.401, 0.492] | 0.369 [0.317, 0.421] | 0.062 [0.051, 0.074] | 10 |
| rrf_narrow | 0.671 [0.584, 0.756] | 0.671 [0.584, 0.756] | 0.992 [0.988, 0.995] | 0.574 [0.494, 0.655] | 0.135 [0.118, 0.152] | 10 |
| fw_narrow | 0.671 [0.584, 0.756] | 0.666 [0.584, 0.747] | 0.912 [0.896, 0.929] | 0.656 [0.574, 0.737] | 0.000 [0.000, 0.000] | 10 |

| | Difference | Held here |
|---|---|---|
| K1 | -0.135 [-0.152, -0.118] | yes |
| K2 | 0.081 [0.068, 0.095]; 0.287 [0.223, 0.347] | yes |
| K3 | -0.079 [-0.095, -0.063] | yes |
| K4 | -0.005 [-0.023, 0.012] | **no** |

Sensitivity to the number of candidates (not used to choose it):

| Candidates | rrf_narrow S6 label | rrf_narrow S7 label | rrf_narrow S7 wrong | fw_narrow S6 label | fw_narrow S7 label | fw_narrow S7 wrong |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.741 | 0.613 | 0.156 | 0.744 | 0.668 | 0.156 |
| 20 | 0.723 | 0.604 | 0.151 | 0.723 | 0.719 | 0.000 |
| 30 | 0.700 | 0.590 | 0.147 | 0.693 | 0.691 | 0.000 |
| 50 | 0.671 | 0.574 | 0.135 | 0.666 | 0.656 | 0.000 |

## jobmarket

Run `e89ae41889` (2026-12-27T16:20:44 UTC), commit `841b925`, seed 20261227, 3 trials, 40 queries. Finished confirmation runs on this domain: 1; the latest is used.

| Policy | S0 nDCG (label) | S6 nDCG (label) | S6 nDCG (narrow oracle) | S7 nDCG (label) | S7 wrong content@10 | Fewest results |
|---|---:|---:|---:|---:|---:|---:|
| rrf | 0.562 [0.515, 0.605] | 0.562 [0.515, 0.605] | 0.428 [0.381, 0.475] | 0.463 [0.422, 0.502] | 0.117 [0.103, 0.130] | 10 |
| freshness_weighted | 0.562 [0.515, 0.605] | 0.522 [0.473, 0.565] | 0.391 [0.344, 0.437] | 0.510 [0.465, 0.552] | 0.018 [0.011, 0.027] | 10 |
| rrf_narrow | 0.918 [0.848, 0.974] | 0.918 [0.848, 0.974] | 0.997 [0.995, 0.998] | 0.805 [0.745, 0.853] | 0.108 [0.094, 0.123] | 10 |
| fw_narrow | 0.918 [0.848, 0.974] | 0.920 [0.853, 0.972] | 0.928 [0.913, 0.943] | 0.922 [0.856, 0.974] | 0.000 [0.000, 0.000] | 10 |

| | Difference | Held here |
|---|---|---|
| K1 | -0.108 [-0.123, -0.094] | yes |
| K2 | 0.117 [0.100, 0.134]; 0.411 [0.369, 0.451] | yes |
| K3 | -0.068 [-0.083, -0.054] | yes |
| K4 | 0.002 [-0.005, 0.009] | yes |

Sensitivity to the number of candidates (not used to choose it):

| Candidates | rrf_narrow S6 label | rrf_narrow S7 label | rrf_narrow S7 wrong | fw_narrow S6 label | fw_narrow S7 label | fw_narrow S7 wrong |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.942 | 0.779 | 0.139 | 0.942 | 0.859 | 0.139 |
| 20 | 0.940 | 0.792 | 0.131 | 0.943 | 0.943 | 0.000 |
| 30 | 0.933 | 0.800 | 0.122 | 0.930 | 0.932 | 0.000 |
| 50 | 0.918 | 0.805 | 0.108 | 0.920 | 0.922 | 0.000 |

## Decision

| | K1 | K2 | K3 | K4 |
|---|---|---|---|---|
| Held on every domain | yes | yes | yes | **no** |

Report a trade-off: fewer wrong-content hits, less relevance. Do not adopt it yet.
