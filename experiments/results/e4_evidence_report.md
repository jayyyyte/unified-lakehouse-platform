# E4 - Fusion policies under controlled staleness

Run `08947e67f6`, started 2026-12-22T08:35:48 UTC. 40 fixed queries, 3 randomized trial(s), design and hypotheses fixed beforehand in [ADR 0011](../../docs/adr/0011-evidence-based-fusion.md).
Every policy is scored on the same recorded candidate pools. Brackets are 95% bootstrap intervals over queries.

- **Stale-hit@10**: share of the ten slots held by an entity the live source calls ineligible.
- **nDCG (oracle)**: agreement with RRF over perfectly fresh data. It measures fidelity, not relevance.
- **nDCG (label)**: right leaf category and in stock at the source. Labels come from the corpus.
- `gr1_eq52` is GR1 Eq. 5.2 as written; `v1` is the formula of 2026-12-15; `freshness_weighted` is ADR 0011.

## S0 - nothing changed

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.805 [0.777, 0.833] | 0.657 [0.583, 0.732] | 10 |
| v1 | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |

## S1 - sold out, Gold not rebuilt yet

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.980 [0.970, 0.988] | 0.380 [0.334, 0.428] | 10 |
| gr1_eq52 | 0.130 [0.118, 0.143] | 0.752 [0.714, 0.789] | 0.562 [0.497, 0.629] | 10 |
| v1 | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| freshness_weighted | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |

## S2 - sold out, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.104 [0.100, 0.109] | 0.963 [0.956, 0.970] | 0.357 [0.314, 0.403] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| gr1_eq52 | 0.115 [0.106, 0.126] | 0.878 [0.860, 0.896] | 0.493 [0.438, 0.550] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |

## S3 - repriced, still in stock

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.919 [0.911, 0.927] | 0.570 [0.506, 0.634] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.992 [0.990, 0.994] | 0.407 [0.357, 0.459] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.992 [0.990, 0.994] | 0.407 [0.357, 0.459] | 10 |

## S4 - back in stock, index built before

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.825 [0.805, 0.845] | 0.584 [0.519, 0.650] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |

## S5-before - 60 s of traffic, Gold not rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.797 [0.770, 0.824] | 0.659 [0.584, 0.734] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |

## S5-after - 60 s of traffic, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.375, 0.472] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.375, 0.472] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.914 [0.905, 0.924] | 0.577 [0.515, 0.639] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.977 [0.970, 0.984] | 0.390 [0.345, 0.438] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.977 [0.970, 0.984] | 0.390 [0.345, 0.438] | 10 |

## Stale-hit@10 as the last refresh recedes (S2)

The recorded S2 pools, evaluated later without any refresh. Age enters a formula only through `now`, so the clock is moved instead of the data. In brackets: share of queries that got no result at all.

| Time since recording | rrf | post_filter | gr1_eq52 | v1 | freshness_weighted |
|---|---:|---:|---:|---:|---:|
| as measured | 0.104 | 0.000 | 0.115 | 0.000 | 0.000 |
| +4 min | 0.104 | 0.000 | 0.119 | 0.000 | 0.000 |
| +6 min | 0.104 | 0.000 | 0.119 | 0.119 | 0.000 |
| +10 min | 0.104 | 0.000 | 0.119 | 0.119 | 0.000 |
| +30 min | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 |
| +1 h | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 |
| +1 day | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 |
| +16 days | 0.104 | 0.000 | 0.000 (100% empty) | 0.000 (100% empty) | 0.000 |

Check of the moved clock: trial 0 was recorded again after really waiting 348 s. 200 of 200 rankings equal the ones computed by moving the clock. Stale-hit@10 on the waited pools: rrf 0.107, post_filter 0.000, gr1_eq52 0.128, v1 0.128, freshness_weighted 0.000.

## What the evidence said about index hits

Share of the 50 index hits per query in each state (ADR 0011, M6-A1).

| Scenario | confirmed | changed | refuted | unchecked |
|---|---:|---:|---:|---:|
| S0 | 100.0% | 0.0% | 0.0% | 0.0% |
| S1 | 100.0% | 0.0% | 0.0% | 0.0% |
| S2 | 94.6% | 0.0% | 5.4% | 0.0% |
| S3 | 84.7% | 15.3% | 0.0% | 0.0% |
| S4 | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-before | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-after | 62.7% | 37.2% | 0.0% | 0.0% |

## Decay form (S3 and S5-after, nDCG against the oracle)

| Scenario | exponential | linear | step |
|---|---:|---:|---:|
| S3 | 0.9923 | 0.9923 | 1.0000 |
| S5-after | 0.9770 | 0.9768 | 1.0000 |

Exploratory, added after S0-S4 had been seen: S3 reprices entities seconds after the refresh, so the attenuation is close to 1. The last column gives every changed entity the floor weight instead, which is where an index many SLAs old ends up.

| Scenario | rrf | as measured | every change at the floor |
|---|---:|---:|---:|
| S3 | 1.000 [1.000, 1.000] | 0.992 [0.990, 0.994] | 0.936 [0.924, 0.947] |
| S5-after | 1.000 [1.000, 1.000] | 0.977 [0.970, 0.984] | 0.925 [0.907, 0.942] |

## Sensitivity to alpha and beta (S0, nDCG by label)

Not used to choose anything. Queries are split in two halves so that a choice made on one can be read on the other. The oracle cannot answer this question: it is RRF with equal weights.

| alpha : beta | odd queries | even queries |
|---|---:|---:|
| 1 : 0 | 0.026 | 0.024 |
| 2 : 1 | 0.192 | 0.161 |
| 1 : 1 | 0.435 | 0.409 |
| 1 : 2 | 0.672 | 0.702 |
| 1 : 4 | 0.728 | 0.798 |
| 0 : 1 | 0.721 | 0.842 |

## Cost per query

Milliseconds, interleaved in random order after a warm-up. The last two columns cover one block of 40 queries per policy: statements that Trino ran against the live stock table, and scans of that table counted by PostgreSQL (an IN list can count once per key).

| Policy | p50 total | p95 total | p50 encode | p50 index | p50 Gold | p50 registry | p50 source | Source statements | Source scans |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| freshness_weighted | 85 | 134 | 9 | 11 | 56 | 8 | - | 0 | 0 |
| rrf | 66 | 81 | 10 | 11 | 37 | 8 | - | 0 | 0 |
| post_filter | 105 | 144 | 9 | 11 | 37 | 8 | 39 | 40 | 80 |

## Hypotheses

| | Held | Evidence |
|---|---|---|
| H1 | yes | 960 of 960 idle rankings equal RRF, at every age |
| H2 | yes | worst stale-hit over all ages: freshness_weighted 0.000, v1 0.121, gr1_eq52 0.121 |
| H3 | yes | stale-hit with Gold behind: rrf 0.113, post_filter 0.000, freshness_weighted 0.113 |
| H4 | yes | S3, freshness_weighted minus rrf: nDCG -0.008 [-0.010, -0.006], stale-hit 0.000 |
| H5 | yes | source statements over 40 queries: rrf 0, post_filter 40, freshness_weighted 0 |

## Limits

One machine, the `small` corpus (1,000 entities), synthetic text and one relational score (stock level). Text never changes, so nothing here measures an embedding that is itself out of date. The vector store shares a PostgreSQL server with the source, so the timings understate what isolating the source would save.
