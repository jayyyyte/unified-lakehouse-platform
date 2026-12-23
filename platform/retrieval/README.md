# platform/retrieval — channels and fusion (N2)

A **channel** is one ranked list: an engine, a query template, the dataset whose watermark
governs it, and a freshness SLA. A **fusion policy** combines channels into one ranking.

Policies:

| Policy | Behaviour |
|---|---|
| `rrf` | the baseline of Cormack et al. (2009). Rank position only; no freshness term. |
| `weighted` | fixed channel weights (alpha, beta from `fusion.weights`), still no freshness term. |
| `post_filter` | RRF followed by an eligibility check on the live source, for the pooled keys only. |
| `freshness_weighted` | the fresher channel confirms or refutes each index hit, and attenuates it when the embedded text has changed (`content_hash`); age counts only as lag behind the freshest channel. See ADR 0011. |

`freshness_weighted` equals `weighted` as long as no text or eligibility changed since the index was built, however
old the index is. It never contacts the source, so it cannot see a change that Gold has not absorbed yet.

Every result carries provenance: which channels contributed, the rank within each, the weight applied,
the channel's age in SLA units, and for index hits the evidence (`confirmed`, `changed`, `refuted`,
`unchecked`). That provenance is what makes the difference between policies
legible in the five minutes an examiner will give a demo — and it is also what experiment E4
reads back.

The runner never names a business entity. It reads a validated `domains/*/retrieval.yaml` and
treats every identifier in it as an opaque string.
