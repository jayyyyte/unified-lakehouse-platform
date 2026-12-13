# Full corpus · E2 and E3

Generator seed 20260824, anchored at 2026-12-13T09:00:00+00:00. Seven source tables contain 8,317,313 rows. No table reaches the GR1 target of ten million rows. These are single-machine pilot measurements.

## E2 · Top-N through Trino

The same top 100 query ran with the connector's topn_pushdown_enabled flag on and off. One warm-up per setting preceded five timed runs in alternating sequence. The runner compared the returned keys and scores on every run. Rows and bytes are Trino counters. Zero reported bytes cannot establish zero I/O.

| Connector | Flag | Median seconds | Rows processed | Reported bytes | TopN in Trino plan |
|---|---|---:|---:|---:|---|
| mysql | true | 0.776 | 100 | 0 | False |
| mysql | false | 1.356 | 2,000,000 | 0 | True |
| postgresql | true | 0.115 | 100 | 0 | False |
| postgresql | false | 0.141 | 100,000 | 0 | True |

## E2 · Iceberg layout

Both copies use 2,000,000 rows from snapshot 7285406958603075019. Each was optimized and analyzed before the first query. The seven-day window starts at 2026-12-06T01:59:32.000000Z. Medians exclude one warm-up. Times include the client round trip.

| Workload | Day × bucket 16 (s) | Month (s) | Daily / monthly |
|---|---:|---:|---:|
| top | 1.357 | 0.137 | 9.92× |
| recent | 0.182 | 0.126 | 1.44× |

## E3 · pgvector

The serving index contains 96,892 eligible entities from 100,000 source rows. HNSW construction took 29.77 seconds. The unforced planner chose HNSW on the first probe. The temporary benchmark pool contains 100,000 vectors, including the remaining entities encoded from the same pinned Gold snapshot. With m=16 and ef_construction=64, the unforced plan on this pool used HNSW = True.

Each setting used the same 100 vectors sampled from the index and includes self matches. Recall compares the top 10 keys against a forced exact scan. Timings exclude encoding. Index sizes are relation sizes on disk. Each build used a temporary table in a rolled-back transaction.

![Recall@10 and p95 latency](e3_recall.svg)

Exact p50 / p95 / p99 in milliseconds were 68.69 / 91.38 / 97.28.

| m | ef construction | ef search | Build (s) | MiB | Recall@10 | p50 ms | p95 ms | p99 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 64 | 10 | 23.5 | 194.6 | 0.9280 | 0.88 | 1.30 | 1.40 |
| 8 | 64 | 40 | 23.5 | 194.6 | 0.9500 | 1.14 | 1.77 | 2.05 |
| 8 | 64 | 100 | 23.5 | 194.6 | 0.9790 | 1.86 | 2.99 | 3.46 |
| 8 | 64 | 200 | 23.5 | 194.6 | 0.9900 | 3.05 | 5.00 | 5.42 |
| 16 | 64 | 10 | 31.4 | 194.6 | 0.9540 | 0.77 | 1.10 | 1.25 |
| 16 | 64 | 40 | 31.4 | 194.6 | 0.9740 | 1.22 | 1.90 | 2.31 |
| 16 | 64 | 100 | 31.4 | 194.6 | 0.9740 | 1.97 | 3.41 | 4.45 |
| 16 | 64 | 200 | 31.4 | 194.6 | 0.9830 | 4.01 | 6.50 | 7.28 |
| 16 | 128 | 10 | 51.6 | 194.6 | 0.9900 | 1.05 | 1.49 | 1.69 |
| 16 | 128 | 40 | 51.6 | 194.6 | 1.0000 | 1.22 | 1.75 | 2.41 |
| 16 | 128 | 100 | 51.6 | 194.6 | 1.0000 | 1.86 | 2.67 | 3.00 |
| 16 | 128 | 200 | 51.6 | 194.6 | 1.0000 | 3.21 | 4.32 | 4.59 |
| 32 | 128 | 10 | 86.2 | 201.6 | 0.9900 | 1.11 | 1.44 | 1.51 |
| 32 | 128 | 40 | 86.2 | 201.6 | 0.9900 | 1.97 | 3.18 | 3.82 |
| 32 | 128 | 100 | 86.2 | 201.6 | 1.0000 | 2.85 | 4.50 | 5.38 |
| 32 | 128 | 200 | 86.2 | 201.6 | 1.0000 | 4.64 | 5.83 | 6.33 |
