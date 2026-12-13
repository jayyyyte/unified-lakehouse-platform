# E4 · Controlled stockouts with an SLA grace period

UTC 2026-12-13T09:40:43.080775Z. Three queries, top ANN keys [342, 521, 606].
One shared pool per query. Live stock determines eligibility and SQL rank.
Oracle uses exact cosine over unchanged text vectors with live eligibility.
Linear relevance 10 to 1 by oracle rank. Means over three queries, one trial.

| Scenario | Policy | Stale-hit@10 | nDCG@10 |
|---|---|---:|---:|
| idle | rrf | 0.0000 | 1.0000 |
| idle | post_filter | 0.0000 | 1.0000 |
| idle | freshness_weighted | 0.0000 | 1.0000 |
| stockout | rrf | 0.1000 | 0.9724 |
| stockout | post_filter | 0.0000 | 0.9887 |
| stockout | freshness_weighted | 0.0000 | 0.9887 |
