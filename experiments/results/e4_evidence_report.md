# E4 - Fusion policies under controlled staleness

40 fixed queries, randomized trials, design and hypotheses fixed beforehand in [ADR 0011](../../docs/adr/0011-evidence-based-fusion.md) and [ADR 0012](../../docs/adr/0012-multi-domain-e4.md).
Run `6372502987` (2026-12-22T17:57:45 UTC, 3 trials): S0, S6, S6-refreshed, S7, S7-refreshed.
Run `08947e67f6` (2026-12-22T08:35:48 UTC, 3 trials): S1, S2, S2-waited, S3, S4, S5-after, S5-before.
Every policy is scored on the same recorded candidate pools. Brackets are 95% bootstrap intervals over queries.

- **Stale-hit@10**: share of the ten slots held by an entity the live source calls ineligible.
- **nDCG (oracle)**: agreement with RRF over perfectly fresh data. It measures fidelity, not relevance.
- **nDCG (label)**: right leaf category and in stock at the source. Labels come from the corpus.
- `gr1_eq52` is GR1 Eq. 5.2 as written; `v1` is the formula of 2026-12-15; `v2` is ADR 0011 as of 2026-12-22, which attenuates an entity when any column changed; `freshness_weighted` attenuates it only when the embedded text changed. `rrf_narrow` is plain RRF whose SQL channel ranks only the index hits that Gold calls eligible.

## S0 - nothing changed

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.423 [0.375, 0.474] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.423 [0.375, 0.474] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.814 [0.789, 0.838] | 0.653 [0.580, 0.727] | 10 |
| v1 | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.423 [0.375, 0.474] | 10 |
| v2 | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.423 [0.375, 0.474] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.423 [0.375, 0.474] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.463 [0.415, 0.513] | 0.698 [0.606, 0.785] | 10 |

## S1 - sold out, Gold not rebuilt yet

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.980 [0.970, 0.988] | 0.380 [0.334, 0.428] | 10 |
| gr1_eq52 | 0.130 [0.118, 0.143] | 0.752 [0.714, 0.789] | 0.562 [0.497, 0.629] | 10 |
| v1 | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| v2 | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| freshness_weighted | 0.113 [0.106, 0.122] | 0.936 [0.920, 0.951] | 0.345 [0.301, 0.393] | 10 |
| rrf_narrow | - | - | - | - |

## S2 - sold out, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.104 [0.100, 0.109] | 0.963 [0.956, 0.970] | 0.357 [0.314, 0.403] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| gr1_eq52 | 0.115 [0.106, 0.126] | 0.878 [0.860, 0.896] | 0.493 [0.438, 0.550] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.987 [0.983, 0.991] | 0.382 [0.338, 0.429] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.476 [0.426, 0.527] | 0.689 [0.599, 0.775] | 10 |

## S3 - repriced, still in stock

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.919 [0.911, 0.927] | 0.570 [0.506, 0.634] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.992 [0.990, 0.994] | 0.407 [0.357, 0.459] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.992 [0.990, 0.994] | 0.407 [0.357, 0.459] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.372, 0.473] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.466 [0.416, 0.517] | 0.698 [0.606, 0.784] | 10 |

## S4 - back in stock, index built before

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.825 [0.805, 0.845] | 0.584 [0.519, 0.650] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.936 [0.926, 0.944] | 0.415 [0.366, 0.466] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.420 [0.364, 0.476] | 0.677 [0.587, 0.760] | 10 |

## S5-before - 60 s of traffic, Gold not rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.797 [0.770, 0.824] | 0.659 [0.584, 0.734] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.992 [0.982, 1.000] | 0.422 [0.372, 0.473] | 10 |
| rrf_narrow | - | - | - | - |

## S5-after - 60 s of traffic, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.375, 0.472] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.375, 0.472] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.914 [0.905, 0.924] | 0.577 [0.515, 0.639] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.977 [0.970, 0.984] | 0.390 [0.345, 0.438] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.977 [0.970, 0.984] | 0.390 [0.345, 0.438] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.422 [0.375, 0.472] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.470 [0.420, 0.520] | 0.698 [0.606, 0.784] | 10 |

## S8

Not applicable: nothing in this domain corresponds to it (ADR 0012, M8-C2).

## S9

Not applicable: nothing in this domain corresponds to it (ADR 0012, M8-C2).

## Text changes (S6, S7)

The same entities in both: one of each query's top three index hits. S6 appends a sentence that says nothing about the entity. S7 gives it the name, description and category of an entity from another category. The reference order comes from the pool recorded after the index was refreshed. **Wrong content@10** is the share of slots held by an entity whose new content belongs to another category than the query. `re-embed` is an emulation, not a feature: the same hits, ordered as if changed texts were embedded at query time.

| Policy | S6 nDCG (oracle) | S6 nDCG (label) | S7 nDCG (oracle) | S7 nDCG (label) | S7 wrong content@10 |
|---|---:|---:|---:|---:|---:|
| rrf | 0.983 [0.975, 0.990] | 0.425 [0.377, 0.475] | 0.891 [0.871, 0.909] | 0.360 [0.318, 0.404] | 0.099 [0.088, 0.111] |
| post_filter | 0.983 [0.975, 0.990] | 0.425 [0.377, 0.475] | 0.891 [0.871, 0.909] | 0.360 [0.318, 0.404] | 0.099 [0.088, 0.111] |
| gr1_eq52 | 0.928 [0.916, 0.940] | 0.502 [0.447, 0.559] | 0.835 [0.810, 0.858] | 0.444 [0.396, 0.496] | 0.120 [0.108, 0.133] |
| v1 | 0.971 [0.963, 0.977] | 0.402 [0.357, 0.450] | 0.896 [0.876, 0.913] | 0.368 [0.326, 0.414] | 0.067 [0.055, 0.078] |
| v2 | 0.977 [0.969, 0.984] | 0.404 [0.358, 0.453] | 0.896 [0.876, 0.913] | 0.368 [0.326, 0.414] | 0.067 [0.055, 0.078] |
| freshness_weighted | 0.961 [0.951, 0.969] | 0.390 [0.345, 0.439] | 0.910 [0.893, 0.926] | 0.385 [0.341, 0.432] | 0.019 [0.013, 0.027] |
| rrf_narrow | 0.461 [0.413, 0.511] | 0.697 [0.605, 0.784] | 0.386 [0.337, 0.437] | 0.609 [0.528, 0.685] | 0.114 [0.099, 0.130] |
| re-embed | 0.995 [0.989, 1.000] | 0.424 [0.376, 0.474] | 0.903 [0.884, 0.921] | 0.408 [0.362, 0.457] | 0.021 [0.013, 0.029] |

## Stale-hit@10 as the last refresh recedes (S2)

The recorded S2 pools, evaluated later without any refresh. Age enters a formula only through `now`, so the clock is moved instead of the data. In brackets: share of queries that got no result at all.

| Time since recording | rrf | post_filter | gr1_eq52 | v1 | v2 | freshness_weighted | rrf_narrow |
|---|---:|---:|---:|---:|---:|---:|---:|
| as measured | 0.104 | 0.000 | 0.115 | 0.000 | 0.000 | 0.000 | 0.000 |
| +4 min | 0.104 | 0.000 | 0.119 | 0.000 | 0.000 | 0.000 | 0.000 |
| +6 min | 0.104 | 0.000 | 0.119 | 0.119 | 0.000 | 0.000 | 0.000 |
| +10 min | 0.104 | 0.000 | 0.119 | 0.119 | 0.000 | 0.000 | 0.000 |
| +30 min | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 | 0.000 | 0.000 |
| +1 h | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 | 0.000 | 0.000 |
| +1 day | 0.104 | 0.000 | 0.121 | 0.121 | 0.000 | 0.000 | 0.000 |
| +16 days | 0.104 | 0.000 | 0.000 (100% empty) | 0.000 (100% empty) | 0.000 | 0.000 | 0.000 |

Check of the moved clock: trial 0 was recorded again after really waiting 348 s. 280 of 280 rankings equal the ones computed by moving the clock. Stale-hit@10 on the waited pools: rrf 0.107, post_filter 0.000, gr1_eq52 0.128, v1 0.128, v2 0.000, freshness_weighted 0.000, rrf_narrow 0.000.

## What the evidence said about index hits

Share of the 50 index hits per query in each state (ADR 0011, M6-A1).

| Scenario | confirmed | changed | refuted | unchecked |
|---|---:|---:|---:|---:|
| S0 | 100.0% | 0.0% | 0.0% | 0.0% |
| S1 | 100.0% | 0.0% | 0.0% | 0.0% |
| S2 | 94.6% | 0.0% | 5.4% | 0.0% |
| S3 | 100.0% | 0.0% | 0.0% | 0.0% |
| S4 | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-before | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-after | 100.0% | 0.0% | 0.0% | 0.0% |
| S6 | 95.0% | 5.0% | 0.0% | 0.0% |
| S7 | 91.1% | 8.9% | 0.0% | 0.0% |

## Sensitivity to alpha and beta (S0, nDCG by label)

Not used to choose anything. Queries are split in two halves so that a choice made on one can be read on the other. The oracle cannot answer this question: it is RRF with equal weights.

| alpha : beta | odd queries | even queries |
|---|---:|---:|
| 1 : 0 | 0.026 | 0.024 |
| 2 : 1 | 0.200 | 0.156 |
| 1 : 1 | 0.438 | 0.412 |
| 1 : 2 | 0.671 | 0.704 |
| 1 : 4 | 0.728 | 0.804 |
| 0 : 1 | 0.720 | 0.845 |

## Cost per query

Run `6372502987`. Milliseconds, interleaved in random order after a warm-up. The last two columns cover one block of 40 queries per policy: statements that Trino ran against the live stock table, and scans of that table counted by PostgreSQL (an IN list can count once per key).

| Policy | p50 total | p95 total | p50 encode | p50 index | p50 Gold | p50 registry | p50 source | Source statements | Source scans |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| freshness_weighted | 92 | 118 | 8 | 10 | 66 | 7 | - | 0 | 0 |
| rrf | 57 | 76 | 8 | 10 | 32 | 7 | - | 0 | 0 |
| post_filter | 90 | 129 | 8 | 10 | 32 | 7 | 33 | 40 | 76 |

## When the attenuation pays

It costs 0.023 nDCG after a harmless edit and gains 0.020 after a replacement, so it helps on average only if more than 54% of text changes are replacements.

## Hypotheses

| | Held | Evidence |
|---|---|---|
| H1 | yes | 960 of 960 idle rankings equal RRF, at every age |
| H2 | yes | worst stale-hit over all ages: freshness_weighted 0.000, v1 0.121, gr1_eq52 0.121 |
| H3 | yes | stale-hit with Gold behind: rrf 0.113, post_filter 0.000, freshness_weighted 0.113 |
| H4 | yes | S3, v2 (the formula it was written for) minus rrf: nDCG -0.008 [-0.010, -0.006], stale-hit 0.000 |
| H5 | yes | source statements over 40 queries: rrf 0, post_filter 40, freshness_weighted 0 |
| H6 | yes | S7 wrong content@10: rrf 0.099, post_filter 0.099, v2 0.067, freshness_weighted 0.019; nDCG freshness_weighted minus rrf 0.020 [0.012, 0.028] |
| H7 | yes | S6, nDCG freshness_weighted minus rrf -0.023 [-0.033, -0.012] |
| H8 | **no** | nDCG of re-embed minus: rrf in S6 +0.012, freshness_weighted in S6 +0.035, rrf in S7 +0.013, freshness_weighted in S7 -0.007 |
| H9 | yes | S2 stale-hit: rrf_narrow 0.000, freshness_weighted 0.000 |
| H10 | yes | S7 wrong content@10: freshness_weighted 0.019, rrf_narrow 0.114 |
| H11 | not applicable | the domain has no such scenario |
| H12 | not applicable | the domain has no such scenario |

## Limits

One machine, the `small` corpus (1,000 entities), synthetic text and one relational score (stock level). S6 and S7 are the two extremes of a text change; real edits lie between them. The vector store shares a PostgreSQL server with the source, so the timings understate what isolating the source would save.
