# E4 - Fusion policies under controlled staleness

40 fixed queries, randomized trials, design and hypotheses fixed beforehand in [ADR 0011](../../docs/adr/0011-evidence-based-fusion.md) and [ADR 0012](../../docs/adr/0012-multi-domain-e4.md).
Run `fe3ca85590` (2026-12-26T07:54:03 UTC, 3 trials): S0, S1, S2, S2-waited, S3, S4, S5-after, S5-before, S6, S6-refreshed, S7, S7-refreshed, S8, S9.
Every policy is scored on the same recorded candidate pools. Brackets are 95% bootstrap intervals over queries.

- **Stale-hit@10**: share of the ten slots held by an entity the live source calls ineligible.
- **nDCG (oracle)**: agreement with RRF over perfectly fresh data. It measures fidelity, not relevance.
- **nDCG (label)**: right role family, open and before its deadline at the source. Labels come from the corpus.
- `gr1_eq52` is GR1 Eq. 5.2 as written; `v1` is the formula of 2026-12-15; `v2` is ADR 0011 as of 2026-12-22, which attenuates an entity when any column changed; `freshness_weighted` attenuates it only when the embedded text changed. `rrf_narrow` is plain RRF whose SQL channel ranks only the index hits that Gold calls eligible. `fw_narrow` is `freshness_weighted` on that same narrowed channel ([ADR 0013](../../docs/adr/0013-narrowed-evidence-fusion.md)); here it is exploratory, its hypotheses are judged on new queries only.

## S0 - nothing changed

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.656 [0.644, 0.669] | 0.953 [0.898, 0.989] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.836 [0.827, 0.845] | 0.699 [0.658, 0.731] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.431 [0.383, 0.480] | 0.946 [0.890, 0.988] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.431 [0.383, 0.480] | 0.946 [0.890, 0.988] | 10 |

## S1 - closed, Gold not rebuilt yet

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.149 [0.139, 0.158] | 0.930 [0.917, 0.942] | 0.463 [0.426, 0.498] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.985 [0.975, 0.994] | 0.540 [0.498, 0.577] | 10 |
| gr1_eq52 | 0.119 [0.111, 0.128] | 0.598 [0.582, 0.615] | 0.807 [0.759, 0.841] | 10 |
| v1 | 0.131 [0.124, 0.137] | 0.764 [0.750, 0.777] | 0.574 [0.537, 0.602] | 10 |
| v2 | 0.149 [0.139, 0.158] | 0.930 [0.917, 0.942] | 0.463 [0.426, 0.498] | 10 |
| freshness_weighted | 0.149 [0.139, 0.158] | 0.930 [0.917, 0.942] | 0.463 [0.426, 0.498] | 10 |
| rrf_narrow | 0.093 [0.080, 0.106] | 0.393 [0.349, 0.441] | 0.837 [0.780, 0.882] | 10 |
| fw_narrow | 0.093 [0.080, 0.106] | 0.393 [0.349, 0.441] | 0.837 [0.780, 0.882] | 10 |

## S2 - closed, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.105 [0.102, 0.109] | 0.952 [0.945, 0.959] | 0.475 [0.435, 0.512] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.991 [0.985, 0.995] | 0.535 [0.491, 0.574] | 10 |
| gr1_eq52 | 0.072 [0.068, 0.076] | 0.800 [0.792, 0.809] | 0.420 [0.390, 0.447] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.852 [0.843, 0.861] | 0.372 [0.339, 0.403] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.991 [0.985, 0.995] | 0.535 [0.491, 0.574] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.991 [0.985, 0.995] | 0.535 [0.491, 0.574] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.431 [0.385, 0.481] | 0.944 [0.886, 0.988] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.431 [0.385, 0.481] | 0.944 [0.886, 0.988] | 10 |

## S3 - salary changed, still open

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.887 [0.878, 0.895] | 0.809 [0.762, 0.846] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.991 [0.988, 0.993] | 0.547 [0.505, 0.584] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.991 [0.988, 0.993] | 0.547 [0.505, 0.584] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.999 [0.998, 1.000] | 0.564 [0.523, 0.601] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.431 [0.383, 0.480] | 0.946 [0.890, 0.988] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.431 [0.383, 0.480] | 0.946 [0.890, 0.988] | 10 |

## S4 - reopened, index built before

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.923 [0.914, 0.931] | 0.559 [0.518, 0.597] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.923 [0.914, 0.931] | 0.559 [0.518, 0.597] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.809 [0.793, 0.825] | 0.786 [0.739, 0.824] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.923 [0.914, 0.931] | 0.559 [0.518, 0.597] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.923 [0.914, 0.931] | 0.559 [0.518, 0.597] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.923 [0.914, 0.931] | 0.559 [0.518, 0.597] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.361 [0.313, 0.410] | 0.944 [0.887, 0.987] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.361 [0.313, 0.410] | 0.944 [0.887, 0.987] | 10 |

## S5-before - 60 s of traffic, Gold not rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 0.631 [0.595, 0.666] | 0.564 [0.522, 0.601] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.631 [0.595, 0.666] | 0.564 [0.522, 0.601] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.610 [0.574, 0.645] | 0.944 [0.887, 0.985] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.631 [0.595, 0.666] | 0.564 [0.522, 0.601] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.631 [0.595, 0.666] | 0.564 [0.522, 0.601] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.631 [0.595, 0.666] | 0.564 [0.522, 0.601] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.372 [0.323, 0.420] | 0.946 [0.890, 0.988] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.372 [0.323, 0.420] | 0.946 [0.890, 0.988] | 10 |

## S5-after - 60 s of traffic, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.548 [0.500, 0.592] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.548 [0.500, 0.592] | 10 |
| gr1_eq52 | 0.000 [0.000, 0.000] | 0.909 [0.899, 0.920] | 0.769 [0.716, 0.810] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.987 [0.981, 0.992] | 0.525 [0.477, 0.569] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.987 [0.981, 0.992] | 0.525 [0.477, 0.569] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.548 [0.500, 0.592] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.418 [0.366, 0.469] | 0.943 [0.883, 0.986] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.418 [0.366, 0.469] | 0.943 [0.883, 0.986] | 10 |

## S8 - deadline passed, no row changed, Gold not rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.110 [0.104, 0.118] | 0.950 [0.941, 0.958] | 0.470 [0.431, 0.507] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.989 [0.982, 0.994] | 0.530 [0.487, 0.569] | 10 |
| gr1_eq52 | 0.123 [0.113, 0.133] | 0.666 [0.637, 0.696] | 0.813 [0.765, 0.850] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.989 [0.982, 0.994] | 0.530 [0.487, 0.569] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.989 [0.982, 0.994] | 0.530 [0.487, 0.569] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.989 [0.982, 0.994] | 0.530 [0.487, 0.569] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.425 [0.381, 0.470] | 0.946 [0.889, 0.988] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.425 [0.381, 0.470] | 0.946 [0.889, 0.988] | 10 |

## S9 - whole companies withdrew their postings, Gold rebuilt

| Policy | Stale-hit@10 | nDCG (oracle) | nDCG (label) | Fewest results |
|---|---:|---:|---:|---:|
| rrf | 0.143 [0.115, 0.173] | 0.857 [0.823, 0.891] | 0.455 [0.406, 0.505] | 10 |
| post_filter | 0.000 [0.000, 0.000] | 0.887 [0.856, 0.918] | 0.502 [0.455, 0.548] | 10 |
| gr1_eq52 | 0.211 [0.182, 0.240] | 0.799 [0.767, 0.831] | 0.594 [0.545, 0.642] | 10 |
| v1 | 0.000 [0.000, 0.000] | 0.887 [0.856, 0.918] | 0.502 [0.455, 0.548] | 10 |
| v2 | 0.000 [0.000, 0.000] | 0.887 [0.856, 0.918] | 0.502 [0.455, 0.548] | 10 |
| freshness_weighted | 0.000 [0.000, 0.000] | 0.887 [0.856, 0.918] | 0.502 [0.455, 0.548] | 10 |
| rrf_narrow | 0.000 [0.000, 0.000] | 0.483 [0.441, 0.526] | 0.951 [0.900, 0.989] | 10 |
| fw_narrow | 0.000 [0.000, 0.000] | 0.483 [0.441, 0.526] | 0.951 [0.900, 0.989] | 10 |

## Text changes (S6, S7)

The same postings in both: one of each query's top three index hits. S6 appends a sentence that says nothing about the job. S7 gives it the title, description and role family of a posting from another family. The reference order comes from the pool recorded after the index was refreshed. **Wrong content@10** is the share of slots held by a posting whose new content belongs to another role family than the query. `re-embed` is an emulation, not a feature: the same hits, ordered as if changed texts were embedded at query time.

| Policy | S6 nDCG (oracle) | S6 nDCG (label) | S7 nDCG (oracle) | S7 nDCG (label) | S7 wrong content@10 |
|---|---:|---:|---:|---:|---:|
| rrf | 0.993 [0.990, 0.997] | 0.564 [0.523, 0.601] | 0.875 [0.856, 0.893] | 0.446 [0.406, 0.485] | 0.161 [0.146, 0.175] |
| post_filter | 0.993 [0.990, 0.997] | 0.564 [0.523, 0.601] | 0.875 [0.856, 0.893] | 0.446 [0.406, 0.485] | 0.161 [0.146, 0.175] |
| gr1_eq52 | 0.914 [0.905, 0.923] | 0.772 [0.725, 0.809] | 0.788 [0.763, 0.812] | 0.604 [0.562, 0.641] | 0.132 [0.120, 0.143] |
| v1 | 0.980 [0.976, 0.985] | 0.549 [0.508, 0.587] | 0.899 [0.882, 0.915] | 0.471 [0.430, 0.511] | 0.130 [0.113, 0.147] |
| v2 | 0.980 [0.976, 0.985] | 0.549 [0.508, 0.587] | 0.899 [0.882, 0.915] | 0.471 [0.430, 0.511] | 0.130 [0.113, 0.147] |
| freshness_weighted | 0.935 [0.925, 0.944] | 0.530 [0.488, 0.570] | 0.913 [0.899, 0.926] | 0.504 [0.462, 0.543] | 0.067 [0.058, 0.074] |
| rrf_narrow | 0.428 [0.380, 0.477] | 0.946 [0.890, 0.988] | 0.335 [0.297, 0.377] | 0.813 [0.761, 0.857] | 0.116 [0.099, 0.132] |
| fw_narrow | 0.367 [0.321, 0.416] | 0.944 [0.887, 0.987] | 0.370 [0.330, 0.413] | 0.945 [0.889, 0.987] | 0.000 [0.000, 0.000] |
| re-embed | 0.999 [0.998, 1.000] | 0.566 [0.525, 0.603] | 0.909 [0.893, 0.923] | 0.547 [0.506, 0.584] | 0.054 [0.043, 0.064] |

## Narrowed candidates and evidence together (exploratory, ADR 0013)

Narrow oracle: `rrf_narrow` on the pool recorded after the index was refreshed. This query set was seen before the hypotheses were written, so nothing is judged here.

| Policy | S0 nDCG (label) | S6 nDCG (label) | S6 nDCG (narrow oracle) | S7 nDCG (label) | S7 wrong content@10 | Fewest results |
|---|---:|---:|---:|---:|---:|---:|
| rrf | 0.564 [0.523, 0.601] | 0.564 [0.523, 0.601] | 0.427 [0.380, 0.475] | 0.446 [0.406, 0.485] | 0.161 [0.146, 0.175] | 10 |
| freshness_weighted | 0.564 [0.523, 0.601] | 0.530 [0.488, 0.570] | 0.395 [0.352, 0.440] | 0.504 [0.462, 0.543] | 0.067 [0.058, 0.074] | 10 |
| rrf_narrow | 0.946 [0.890, 0.988] | 0.946 [0.890, 0.988] | 0.995 [0.991, 0.998] | 0.813 [0.761, 0.857] | 0.116 [0.099, 0.132] | 10 |
| fw_narrow | 0.946 [0.890, 0.988] | 0.944 [0.887, 0.987] | 0.923 [0.907, 0.939] | 0.945 [0.889, 0.987] | 0.000 [0.000, 0.000] | 10 |

| `fw_narrow` | Difference |
|---|---:|
| S7 wrong content@10, minus rrf_narrow | -0.116 [-0.132, -0.099] |
| S7 nDCG (label), minus rrf_narrow | 0.132 [0.108, 0.155] |
| S7 nDCG (label), minus freshness_weighted | 0.442 [0.393, 0.486] |
| S6 nDCG (narrow oracle), minus rrf_narrow | -0.072 [-0.087, -0.057] |
| S6 nDCG (label), minus rrf_narrow | -0.003 [-0.010, 0.001] |

Number of index hits the SQL channel may rank:

| Candidates | rrf_narrow S6 label | rrf_narrow S7 label | rrf_narrow S7 wrong | fw_narrow S6 label | fw_narrow S7 label | fw_narrow S7 wrong |
|---:|---:|---:|---:|---:|---:|---:|
| 10 | 0.970 | 0.787 | 0.153 | 0.969 | 0.875 | 0.153 |
| 20 | 0.961 | 0.791 | 0.142 | 0.959 | 0.958 | 0.000 |
| 30 | 0.956 | 0.806 | 0.128 | 0.952 | 0.951 | 0.000 |
| 50 | 0.946 | 0.813 | 0.116 | 0.944 | 0.945 | 0.000 |
## By kind of query (nDCG by label)

| Policy | S0 plain (24) | S0 confusable (6) | S0 synonym (6) | S0 twin (4) | S2 plain (24) | S2 confusable (6) | S2 synonym (6) | S2 twin (4) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rrf | 0.544 | 0.636 | 0.561 | 0.578 | 0.463 | 0.542 | 0.467 | 0.464 |
| post_filter | 0.544 | 0.636 | 0.561 | 0.578 | 0.522 | 0.603 | 0.522 | 0.527 |
| gr1_eq52 | 0.925 | 1.000 | 0.985 | 1.000 | 0.403 | 0.481 | 0.426 | 0.424 |
| v1 | 0.679 | 0.758 | 0.707 | 0.719 | 0.362 | 0.431 | 0.359 | 0.363 |
| v2 | 0.544 | 0.636 | 0.561 | 0.578 | 0.522 | 0.603 | 0.522 | 0.527 |
| freshness_weighted | 0.544 | 0.636 | 0.561 | 0.578 | 0.522 | 0.603 | 0.522 | 0.527 |
| rrf_narrow | 0.914 | 1.000 | 0.986 | 1.000 | 0.910 | 1.000 | 0.986 | 1.000 |
| fw_narrow | 0.914 | 1.000 | 0.986 | 1.000 | 0.910 | 1.000 | 0.986 | 1.000 |

## Near-duplicates (S2, S8, S9)

221 cases in which an index hit is no longer eligible while its near-duplicate still is and is an index hit too. An answer should drop the first and may keep the second.

| Policy | Ineligible one absent | Eligible one in the top ten |
|---|---:|---:|
| rrf | 82% | 21% |
| post_filter | 100% | 24% |
| gr1_eq52 | 75% | 29% |
| v1 | 100% | 23% |
| v2 | 100% | 24% |
| freshness_weighted | 100% | 24% |
| rrf_narrow | 100% | 44% |
| fw_narrow | 100% | 44% |

## Stale-hit@10 as the last refresh recedes (S2)

The recorded S2 pools, evaluated later without any refresh. Age enters a formula only through `now`, so the clock is moved instead of the data. In brackets: share of queries that got no result at all.

| Time since recording | rrf | post_filter | gr1_eq52 | v1 | v2 | freshness_weighted | rrf_narrow | fw_narrow |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| as measured | 0.105 | 0.000 | 0.072 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| +4 min | 0.105 | 0.000 | 0.079 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| +6 min | 0.105 | 0.000 | 0.080 | 0.079 | 0.000 | 0.000 | 0.000 | 0.000 |
| +10 min | 0.105 | 0.000 | 0.082 | 0.081 | 0.000 | 0.000 | 0.000 | 0.000 |
| +30 min | 0.105 | 0.000 | 0.082 | 0.082 | 0.000 | 0.000 | 0.000 | 0.000 |
| +1 h | 0.105 | 0.000 | 0.082 | 0.082 | 0.000 | 0.000 | 0.000 | 0.000 |
| +1 day | 0.105 | 0.000 | 0.120 | 0.120 | 0.000 | 0.000 | 0.000 | 0.000 |
| +16 days | 0.105 | 0.000 | 0.000 (100% empty) | 0.000 (100% empty) | 0.000 | 0.000 | 0.000 | 0.000 |

Check of the moved clock: trial 0 was recorded again after really waiting 354 s. 320 of 320 rankings equal the ones computed by moving the clock. Stale-hit@10 on the waited pools: rrf 0.105, post_filter 0.000, gr1_eq52 0.000, v1 0.000, v2 0.000, freshness_weighted 0.000, rrf_narrow 0.000, fw_narrow 0.000.

## What the evidence said about index hits

Share of the 50 index hits per query in each state (ADR 0011, M6-A1).

| Scenario | confirmed | changed | refuted | unchecked |
|---|---:|---:|---:|---:|
| S0 | 100.0% | 0.0% | 0.0% | 0.0% |
| S1 | 100.0% | 0.0% | 0.0% | 0.0% |
| S2 | 96.2% | 0.0% | 3.9% | 0.0% |
| S3 | 100.0% | 0.0% | 0.0% | 0.0% |
| S4 | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-before | 100.0% | 0.0% | 0.0% | 0.0% |
| S5-after | 100.0% | 0.0% | 0.0% | 0.0% |
| S6 | 96.1% | 3.9% | 0.0% | 0.0% |
| S7 | 94.1% | 5.9% | 0.0% | 0.0% |
| S8 | 96.0% | 0.0% | 4.0% | 0.0% |
| S9 | 64.4% | 0.0% | 35.6% | 0.0% |

## Sensitivity to alpha and beta (S0, nDCG by label)

Not used to choose anything. Queries are split in two halves so that a choice made on one can be read on the other. The oracle cannot answer this question: it is RRF with equal weights.

| alpha : beta | odd queries | even queries |
|---|---:|---:|
| 1 : 0 | 0.061 | 0.033 |
| 2 : 1 | 0.223 | 0.194 |
| 1 : 1 | 0.558 | 0.569 |
| 1 : 2 | 0.929 | 0.973 |
| 1 : 4 | 0.943 | 0.987 |
| 0 : 1 | 0.952 | 0.988 |

## Cost per query

Run `fe3ca85590`. Milliseconds, interleaved in random order after a warm-up. The last two columns cover one block of 40 queries per policy: statements that Trino ran against the live postings table, and scans of that table counted by PostgreSQL (an IN list can count once per key).

| Policy | p50 total | p95 total | p50 encode | p50 index | p50 Gold | p50 registry | p50 source | Source statements | Source scans |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| freshness_weighted | 115 | 153 | 9 | 11 | 88 | 8 | - | 0 | 0 |
| rrf | 74 | 111 | 9 | 11 | 46 | 8 | - | 0 | 0 |
| post_filter | 118 | 177 | 8 | 11 | 46 | 8 | 44 | 40 | 96 |

## When the attenuation pays

It costs 0.059 nDCG after a harmless edit and gains 0.038 after a replacement, so it helps on average only if more than 61% of text changes are replacements.

## Hypotheses

| | Held | Evidence |
|---|---|---|
| H1 | yes | 960 of 960 idle rankings equal RRF, at every age |
| H2 | yes | worst stale-hit over all ages: freshness_weighted 0.000, v1 0.120, gr1_eq52 0.120 |
| H3 | yes | stale-hit with Gold behind: rrf 0.149, post_filter 0.000, freshness_weighted 0.149 |
| H4 | yes | S3, v2 (the formula it was written for) minus rrf: nDCG -0.009 [-0.010, -0.007], stale-hit 0.000 |
| H5 | yes | source statements over 40 queries: rrf 0, post_filter 40, freshness_weighted 0 |
| H6 | yes | S7 wrong content@10: rrf 0.161, post_filter 0.161, v2 0.130, freshness_weighted 0.067; nDCG freshness_weighted minus rrf 0.038 [0.028, 0.049] |
| H7 | yes | S6, nDCG freshness_weighted minus rrf -0.059 [-0.069, -0.048] |
| H8 | **no** | nDCG of re-embed minus: rrf in S6 +0.006, freshness_weighted in S6 +0.065, rrf in S7 +0.034, freshness_weighted in S7 -0.004 |
| H9 | yes | S2 stale-hit: rrf_narrow 0.000, freshness_weighted 0.000 |
| H10 | yes | S7 wrong content@10: freshness_weighted 0.067, rrf_narrow 0.116 |
| H11 | yes | S8 stale-hit: rrf 0.110, freshness_weighted 0.000 |
| H12 | yes | S9 stale-hit: freshness_weighted 0.000; fewest results 10 |

## Limits

One machine, 2,000 synthetic postings and one relational score (priority). Text comes from a controlled vocabulary, so families are more separable than real ones. Deadlines lie 180 to 540 days ahead, longer than in reality, so that the corpus does not shrink between runs. S6 and S7 are the two extremes of a text change; real edits lie between them. The vector store shares a PostgreSQL server with the source, so the timings understate what isolating the source would save.
