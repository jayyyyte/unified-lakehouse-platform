# Implementation status (Trạng thái implement)

**Cập nhật 2026-12-28.** Đã đo bản kết hợp `fw_narrow` trên 80 truy vấn mới, hai domain ([ADR 0013, mục F](adr/0013-narrowed-evidence-fusion.md)).
Khi văn bản bị thay hẳn, nó tốt nhất: sai nội dung@10 bằng 0 (`rrf_narrow`: 0,135 / 0,108). Nhưng K4 không đạt trên `ecommerce` (cận dưới −0,023,
ngưỡng −0,02), nên **chưa đưa vào nền tảng**; báo cáo GR2 nêu nó như một đánh đổi.

**Demo web đã chạy thật trên cả hai domain** (`python mosaic.py demo`, [RUNBOOK](RUNBOOK.md#demo-web), [thiết kế](superpowers/specs/2026-12-28-mosaic-demo-design.md)).
Đã kiểm trên trình duyệt: bán hết và tráo nội dung ở Store, tráo nội dung ở Jobs, dựng lại index, reset, mất và có lại kết nối. Kill giữa chừng rồi chạy lại
khôi phục nguồn, Ctrl+C trả lại nguồn, `reconcile` 0/0/0 trên 12 bảng sau đó. Chưa thử: nút "Close job" bằng chuột, máy khác, màn hình nhỏ, trình duyệt ngoài Chromium.

**Cập nhật 2026-12-26.** E4 đã đo trên **cả hai domain** ([ADR 0012, mục F](adr/0012-multi-domain-e4.md)). `jobmarket` nay có 2.000 tin
và 40 truy vấn có nhãn. Mười giả thuyết chung cho cùng kết luận ở hai domain (chín đúng, H8 sai). Phát hiện quan trọng nhất:
thu hẹp kênh SQL trong kết quả của index (`rrf_narrow`) có độ liên quan cao hơn hẳn `freshness_weighted`; `freshness_weighted` chỉ hơn khi
**văn bản** đổi. Phần kết quả của báo cáo GR2 phải nêu cả hai.

**Cập nhật 2026-12-25.** Chốt phạm vi theo bài toán trong đặc tả v1.2, mục 2.9, và vẽ lại [sơ đồ kiến trúc](diagrams/system-architecture.md).
Bốn yêu cầu mới, **chưa có code**: FR-LH-13, FR-FUS-10, FR-OPS-07, FR-EXP-07. Finding 30 đã được đo chính thức ngày 2026-12-26.

**Cập nhật 2026-12-23.** ADR 0011 được tạm duyệt. Fusion giờ chỉ phạt khi văn bản được embed đã đổi (`content_hash`): đổi giá hay tồn
kho không còn làm giảm nDCG; kết quả sai nội dung giảm từ 9,9% xuống 1,9%. Mức phạt vẫn quá nặng với sửa nhẹ
([ADR 0011, mục E](adr/0011-evidence-based-fusion.md)).

**Cập nhật 2026-12-22.** Đã viết lại fusion ([ADR 0011](adr/0011-evidence-based-fusion.md)) và đo lại E4 với 40 truy
vấn. Khi Gold đã biết về thay đổi, stale-hit@10 giảm từ 0,104 xuống 0 mà không đọc OLTP. Khi Gold chưa biết, fusion không hơn
RRF. Còn thiếu lớn nhất: báo cáo GR2, OPA với 5 role. Thứ tự ưu tiên ở [REVIEW-2026-12-22](REVIEW-2026-12-22.md); việc đã làm
trong phiên ở [SESSION-2026-12-22](SESSION-2026-12-22.md). Lần cập nhật trước, 2026-12-13, khôi phục stack và chạy N1, N2 trên hai domain.
Xem [RUNBOOK](RUNBOOK.md) để vận hành, [ADR 0009](adr/0009-iceberg-maintenance-and-cycle-driver.md)
và [ADR 0010](adr/0010-m6-retrieval-and-fusion.md) để hiểu giới hạn phép đo.

Cách nhanh nhất để xem trạng thái thật của hệ thống: `python mosaic.py doctor`.

> *Thuật ngữ khó tra ở [PROBLEM.md, Phụ lục C](PROBLEM.md#phụ-lục-c--bảng-thuật-ngữ-glossary).*

**File này để làm gì.** Đây là thứ đầu tiên một phiên làm việc mới phải đọc sau
[CLAUDE.md](../CLAUDE.md). Nhiệm vụ của nó là tránh phải **suy luận lại** những gì đã làm xong. File
này là một **snapshot** và bị ghi đè liên tục; còn lịch sử theo thời gian thì nằm ở
[BUILD-LOG.md](BUILD-LOG.md).

**Quy tắc cập nhật:**
- Chỉ chuyển một milestone sang **done** khi bước kiểm chứng của nó **đã thật sự chạy và pass**.
- Thứ gì đã viết mà chưa chạy là **unverified**, và phải ghi rõ như vậy.
- Phát hiện không hiển nhiên ghi vào mục *Findings*, đừng chỉ để trong commit message.

---

## Milestones

| | Milestone | Nội dung | Trạng thái |
|---|---|---|---|
| **M0** | Problem spec, skeleton, stack definition | Viết PROBLEM.md, dựng khung repo, định nghĩa stack Docker | **done, verified** |
| **M1** | Sources, seed corpus, load generator | DB nguồn, bộ dữ liệu mẫu, công cụ sinh tải | **done, verified**: CDC chạy thật trên cả hai nguồn, masking đã chứng minh, load generator và "công tắc" stock-out hoạt động |
| **M2** | CDC ingestion + restart-safety demo | Chứng minh CDC không mất dữ liệu khi sập | **done, verified**: không có gap khi SIGKILL dưới tải; WAL guard của GR1 §4.4 được chạy thử, phát hiện **không có tác dụng**, sửa, đo lại |
| **M3** | Medallion on Iceberg | Spark ghi Bronze, dbt-trino ghi Silver/Gold | **done, verified**: Bronze exactly-once với *cả hai* nguồn replay; đo được KPI latency end-to-end; Silver khớp nguồn sống từng dòng sau các MERGE incremental dưới tải; Gold khớp các số tổng hợp từ nguồn sống |
| **M4** | Trino federation + embedding pipeline | Kênh chậm (vector index) + đăng ký dataset | **done, verified**: index chỉ chứa thực thể đủ điều kiện lúc refresh kèm ảnh chụp fact nhanh; **L0 tái hiện end-to-end**; 14 dataset đã đăng ký. Quyết định: [ADR 0006](adr/0006-m4-embedding-pipeline.md) |
| M5 | N1 Freshness Registry | CDC, bảng, vector | **Đã kiểm chứng** bốn trạng thái, cache anchor, no-op build, negative control MySQL, dừng và khôi phục worker. Đã dùng dừng có kiểm soát cho phép thử mất heartbeat. |
| M6 | N2 Retrieval + fusion engine | SQL, ANN, RRF, post-filter, freshness-weighted | Đã chạy trên hai domain. Công thức mới ở [ADR 0011](adr/0011-evidence-based-fusion.md), tạm duyệt 2026-12-23. Có tác dụng khi Gold đã cập nhật, không hơn RRF khi Gold chưa biết |
| M7 | Experiments E1–E4 | [E1](../experiments/results/e1_cdc_report.md), [E2/E3 full](../experiments/results/e2_e3_full_report.md), E4 [ecommerce](../experiments/results/e4_evidence_report.md), [jobmarket](../experiments/results/e4_evidence_report_jobmarket.md) | Đã chạy cả bốn. E2 dưới mốc 10 triệu dòng của GR1. E4 chạy trên hai domain, mỗi domain 40 truy vấn × 3 lượt, giả thuyết chốt trước. |
| M8 | N3, jobmarket, console | lineage, guard, demo, API | Đã kiểm tra lan truyền tag trên các phép chiếu khai báo, đóng và mở lại tin (`test-domain` pass lại 2026-12-25 trên bộ 2.000 tin), dashboard, GET watermarks và POST query. POST stockout trả 403, 404 trong hai thử nghiệm âm và 200 với bảng tạm rollback. **Chưa có OPA và 5 role**, nên chưa đạt tiêu chí nghiệm thu M8 của SRS. |

---

## What is verified working (đã kiểm chứng bằng chạy thật)

Mọi dòng dưới đây được xác nhận bằng **một lần chạy thật**, không phải bằng cách đọc code.

**Stack**: `python mosaic.py up` cho 10/10 service healthy; `doctor` pass mọi check (2026-10-05),
gồm cả check mới `bronze stream`.

| Hạng mục | Bằng chứng | Diễn giải |
|---|---|---|
| MySQL CDC prerequisites | `binlog_format=ROW`, `binlog_row_image=FULL`, `gtid_mode=ON` | MySQL đã bật đủ điều kiện để Debezium đọc binlog đầy đủ cả dòng trước lẫn sau |
| PostgreSQL CDC prerequisites | `wal_level=logical`, publication `mosaic_pub`, pgvector đã cài | PostgreSQL giải mã WAL được; có publication; có extension vector |
| Domain schemas | MySQL 3 bảng; PostgreSQL 6 bảng | Đúng schema của GR1 Appendix A |
| Platform metadata DB | `mosaic_platform` với đủ 6 bảng `platform.*` | DB riêng cho metadata của nền tảng (N1, N3) |
| Nessie | API v2 ở cổng 19120; lưu `ROCKSDB` trên volume `nessie-data`, sống qua restart | Catalog Iceberg bền vững, restart không mất danh sách bảng |
| Trino catalogs | `iceberg` (Nessie), `mysql`, `postgresql`, `platform`, tất cả query được | Federation hoạt động |
| Abstraction gate | `check-abstraction` pass (M0: quét 6 file; phạm vi mở rộng ở M4, xem dòng bên dưới) | `platform/` không chứa từ vựng domain |
| Debezium connectors | cả hai `RUNNING`, có khai báo Kafka signal channel | Đang stream thay đổi |
| PII masking | `cdc-verify` pass trên cả hai nguồn, cả ảnh **before** lẫn **after** | Không có plaintext PII nào trên Kafka |
| Load generator | 5,401 ops trong 240 s, chênh lệch số dòng khớp **chính xác** trên cả 4 bảng (2026-10-05) | Công cụ sinh tải ghi đúng những gì nó báo |
| Restart safety (M2, chạy lại ở M3) | SIGKILL Connect 45 s dưới tải: **0 missing**, **183 replayed events** (khớp theo danh tính sự kiện), đuổi kịp 30.2 s sau restart | Không mất sự kiện nào; có trùng do replay, đúng như at-least-once |
| WAL guard (M2) | Mức tiến của flush trong 130 s nhàn rỗi: 0 byte (lỗi) → 688,776 byte (đã sửa) | Heartbeat giờ thực sự giữ WAL không phình |
| **Bronze stream (M3)** | `mosaic-spark` chạy `bronze_stream.py` làm tiến trình chính; healthy = query đang active + có progress trong < 60 s; 8 topic → `iceberg.bronze.cdc_events` | Luồng Bronze sống và có tiêu chí "khoẻ" rõ ràng |
| **Bronze bootstrap (M3)** | sau `resnapshot`, Bronze chứa đúng số dòng nguồn của mỗi bảng dưới dạng `op=r` (`n = distinct keys = distinct event_id`), 114,709 dòng, 0 `_src_ts` null | Nạp lại toàn bộ từ đầu và khớp tuyệt đối |
| **Bronze exactly-once, phía Connect (M3)** | với các insert nằm trong khoảng id bị khoanh lúc test restart, Kafka có 1,107 / 2,010 / 724 / 95 insert event cho 1,088 / 1,980 / 719 / 95 key; Bronze chứa **đúng một bản ghi mỗi key** | Kafka nhận trùng, Bronze khử trùng hoàn toàn |
| **Bronze exactly-once, phía Spark (M3)** | `docker kill` stream rơi đúng vào khe giữa lúc Iceberg commit batch 77 và lúc checkpoint commit; khi restart, batch 77 chạy lại: **673 vào, 0 ghi, 673 bị bỏ**; vẫn chỉ có 1 Iceberg snapshot cho batch đó | Trường hợp nguy hiểm nhất của streaming đã xảy ra thật, và không sinh trùng |
| **End-to-end latency (M3, GR1 Table 4.4)** | từ commit ở nguồn tới Iceberg Bronze snapshot, 120 s ở 20 ops/s: MySQL p50 **7.76 s** / p95 11.66 / p99 12.29 / max 13.21; PostgreSQL p50 **7.99 s** / p95 12.03 / p99 12.91 / max 13.51. Riêng capture (commit → Kafka) p50 0.26 s MySQL, 0.49 s PostgreSQL; phần còn lại là trigger 10 s | Debezium chưa tới 1 giây; phần lớn độ trễ là do Spark đợi trigger 10 s |
| **Silver (M3)** | 7 model sinh tự động, `MERGE` incremental; sau 4 lần build dưới tải đồng thời, `reconcile` cho **0 missing / 0 extra / 0 differing** ở cả 7 bảng so với nguồn sống (36,678 orders, 70,056 items, 29,827 payments, 6,479 users, 1,000 products, 48 categories, 1,000 inventory) | Silver là bản sao chính xác của nguồn |
| Silver negative control | cùng phép kiểm nhưng cố tình đặt sai múi giờ nguồn: mọi dòng MySQL đều khác, PostgreSQL 0 | Phép kiểm tra **có khả năng** báo lỗi, tức là nó "có răng" |
| **Gold (M3)** | `orders` (MERGE incremental, phân vùng theo GR1 §4.3), `users` (`bucket(user_id, 32)`), `product_sales`, `user_category_affinity`; 78/78 dbt node pass, gồm cả hai test tham chiếu chéo nguồn | Tầng Gold đầy đủ, đúng spec |
| Gold vs live sources | `gold.orders` so với số tổng hợp MySQL: 36,678 orders, 0 missing/extra/differing; `product_sales.stock_qty` so với tồn kho sống: 0/1,000 khác (lúc hệ đứng yên) | Gold đúng khi không có ghi mới |
| GR1 Listing 4.2 | câu query federation `iceberg.gold.orders` × `postgresql.public.users` chạy được, 100 dòng, 1.61 s | Ví dụ federation trong báo cáo GR1 chạy được thật |
| ANALYZE post-hook | `SHOW STATS` trên `gold.orders`: NDV `order_id` = 36,678 | Thống kê cho optimizer được cập nhật sau mỗi lần ghi |
| **Embedding index (M4)** | `embed refresh`: 946/1,000 sản phẩm còn hàng từ `gold.product_catalog` (pin Iceberg snapshot), MiniLM-L6-v2 @ `1110a243`, ~205 text/s CPU, tổng 8–9 s; publish nguyên tử (build bảng mới + HNSW, swap trong một transaction); `refreshed_at` = `max(_src_ts)` của snapshot đã đọc | Kênh chậm tồn tại, và độ cũ của nó là độ cũ *thật* của dữ liệu nó đọc |
| **M4 nghiệm thu** | `embed-verify --with-refresh` 7/7 PASS (2026-10-16): counts khớp ở đúng snapshot; 3 query ngữ nghĩa đều 10/10 đúng category gốc; recall@10 = 1.0 với plan đã kiểm; guard từ chối khi gắn tag; 0 drift trước công tắc | Mọi kiểm tra đều có khả năng fail |
| **L0 end-to-end (M4)** | stockout kết quả #1 của "waterproof hiking backpack" (sản phẩm 342, sống 160 → 0): index **vẫn trả nó ở #1 với `stock_qty=160`**, stale-hit rate@10 = 1/10. Đưa qua Bronze (4 s) → dbt → refresh: biến mất, 0/10 | Lỗi cốt lõi của đề tài giờ là sự kiện quan sát được, không còn là lời kể |
| **Dataset registry (M4)** | `register`: 14 dataset (1 Bronze, 7 Silver, 5 Gold, 1 vector) trong `platform.datasets`, mỗi cái được probe; negative control (bảng không tồn tại + cột sai) → không đăng ký gì, exit 1 | Điểm bàn giao cho M5 |
| **Abstraction gate (M4)** | quét `platform/` **và** `pipelines/embeddings/` (25 file), miễn trừ đúng `ORDER BY`; negative control `"orders"` vẫn bị bắt | Runner embedding domain-free được máy kiểm |
| Trino memory bound | `-Xmx3G` (`docker/trino/jvm.config`) + `mem_limit: 6g` + `MALLOC_ARENA_MAX=2`, 2026-10-16. Cùng workload, trước → sau khi giới hạn: đỉnh `dbt build` incremental 6.20 → **2.59 GiB**, ghi 2,944 phân vùng 7.04 → **3.90 GiB**, đỉnh kernel 7.39 → **3.93 GiB**; 0 lần OOM; 78/78 pass. Riêng `MALLOC_ARENA_MAX` giảm off-heap 1.47 → 0.87 GiB | Trino trước đó "ăn" hết RAM của Docker VM; nay đã bị chặn trần mà không hỏng gì |
| **E1: CDC comparison (M7)** | `python mosaic.py e1`, 2026-11-17, 6 phase, cả hai nguồn cùng phiên. Latency p50 **7.38 s** MySQL / **7.96 s** PostgreSQL (capture 0.26 / 0.51 s). Bậc thang 25/50/100 ops/s → sustained 25.0 / 29.7 / **41.0** ops/s, Kafka 53 / 64 / 88 ev/s MySQL và 30 / 36 / 48 ev/s PostgreSQL, p95 Bronze 11.9–13.1 s ở mọi bậc. SIGKILL 45 s: 0 gap, 193 replay, phẳng 42.1 s sau restart (1.97 s sau lần ghi cuối). DDL `ADD COLUMN` dưới tải: cả hai connector RUNNING, cột mới trên Kafka sau 3.7 s, Bronze ~1 s, Silver đúng giá trị sau build incremental, DROP tự lan, hoàn nguyên kiểm bằng máy. `wal-guard` pass | Table 4.4 của GR1 giờ có số thật; lần chạy DDL đầu **fail** ở Silver và dẫn tới finding 23 |

## Written but NOT yet executed (đã viết nhưng CHƯA chạy)

- **Nhánh withheld-commit** của `bronze-verify replay`: nhánh code cố tình dời file `commits/N` đi
  để ép Spark chạy lại một batch. Cả hai lần chạy test đều tự rơi vào các trạng thái mà Spark tự xử
  lý được (một lần giữa batch, một lần đúng vào khe commit đã ghi / checkpoint chưa ghi), nên nhánh
  này **chưa bao giờ được kích hoạt**.
- Chưa expire snapshot thật hoặc chạy remove_orphan_files. Thử nghiệm GC chỉ dùng bảng giả.
- Profile gov và orch chưa kiểm. Refresh vẫn chủ động qua cycle, không có lịch nền.
- Chưa có policy Rego nào; chưa có code ghi `platform.query_audit`; chưa đo truy vấn trước và sau `ANALYZE`.
- E4 chưa đo tải truy vấn đồng thời. Embed lại lúc truy vấn mới là mô phỏng, chưa có code.
- Workflow `full-stack.yml` trên GitHub Actions chưa chạy lần nào.

## Current runtime state (trạng thái đang chạy)

**Kiểm tra ngày 2026-12-13.** Trước khi khởi động, checkpoint 1816 nguyên vẹn.
Bảy topic dữ liệu đã đọc hết. Kafka còn một heartbeat PostgreSQL 7411,
Bronze đã nhận với op=c. A10 áp dụng retention theo dung lượng, zstd được
xác nhận trong worker, MySQL trả binlog_expire_logs_seconds=2592000.
MinIO tự dọn tmp từ 11 GiB xuống 29–45 MiB. Dọn build cache báo 19,01 GB.
Sau compact, VHDX giảm 90,50 → 68,22 GiB, ổ C còn 39,14 GiB trống ngay lúc đo.
WSL cấu hình 22 GB, Docker báo 23.087.403.008 byte RAM. Trino có heap 6 GiB,
giới hạn 8 GiB và spill volume riêng. PostgreSQL đã xác nhận 1 GB shared_buffers
và 512 MB maintenance_work_mem.

Stack thường dùng 49.556 orders, 93.290 items, 38.243 payments, 7.660 users,
1.000 products, 48 categories, 1.000 inventory. Reconcile 0/0/0 trên 7 bảng
sau cả hai lần đo E4. Heartbeat 30 giây trên hai nguồn. Domain jobmarket
dùng schema và slot riêng. Tổng 21 dataset khi cả hai domain được đăng ký.
Lần chạy chung sau khi trở về small có 18 model + 107 test dbt thành công,
reconcile 12 bảng đạt 0/0/0, 21/21 dataset có complete_through. Console
trả 10 kết quả cho truy vấn mẫu qua trình duyệt. Các mốc tiến khi chạy
collector. Chạy `python mosaic.py collect` để lấy mẫu mới và `cycle` để
refresh dữ liệu. Xem [runbook](RUNBOOK.md).

**N1.** Bronze idle khi không có ghi nghiệp vụ, stalled khi tắt heartbeat
MySQL rồi idle sau khôi phục. Index cũ thiếu lịch sử báo unproven. Sau
stockout, inventory báo fresh. Qua hai lần MERGE 0 dòng với snapshot categories
389613330395935545 không đổi, complete_through tiến 09:28:12.047 → 09:28:43.965 UTC.
Guard chặn cả ba trường văn bản trong thử nghiệm tag có rollback.
Khi dừng riêng Connect, lần đo ngày 13/12 lúc 23:11:24 giờ Việt Nam cho
complete_lag_seconds = 91,5 và stalled. Sau khi khởi động lại, lúc 23:12:37
độ trễ còn 33,9 giây và trạng thái idle. Đây là hai lần lấy mẫu, không đo
chính xác thời điểm chuyển trạng thái. Lần này dùng dừng có kiểm soát,
không lặp lại SIGKILL của M2.

Với heartbeat MySQL khai báo 30 giây, keepalive mặc định vẫn có thể làm
nhịp ghi thực tế dài 48–59 giây. Đã đặt keepalive 10 giây trên stack
thường và đo lại, xem ADR 0009. Theo dõi độ trễ trong các phiên dài.

**E2/E3.** Bảy bảng nguồn và Bronze op=r khớp manifest 8.317.313 dòng.
dbt 84/84. Khi bật pushdown, số dòng Trino nhận còn 100 cho cả MySQL
và PostgreSQL. Hai bộ đếm byte trả 0 ở cả hai chế độ nên không suy ra
dung lượng mạng. Phân vùng tháng cho Top-100 nhanh gấp 9,92 lần trong
phép đo này. PostgreSQL chọn HNSW cho cả 96.892 vector đủ điều kiện và
100.000 vector thử. Với 100 truy vấn có cả self-match, m=16,
ef_construction=128, ef_search=40 cho recall@10 1,000 và p95 1,75 ms.
Giữ cấu hình index phục vụ hiện tại để có baseline. Các bảng đo E2 và
volume `mosaicfull_*` được giữ riêng, E3 dùng các bảng tạm rollback.

**E4 trên hai domain (2026-12-26).** `jobmarket` run `fe3ca85590` (54 phút), `ecommerce` run `7fe6a36ab7` (31 phút). Sau khi đo:
reconcile khớp 12/12 bảng, `doctor` pass. Pha S5 của `ecommerce` để lại đơn hàng mới (nay 51.243 orders); `jobmarket` khôi phục nguyên vẹn.

**E4 bản 2 (2026-12-22).** Stack bật lại sau 9 ngày tắt, reconcile khớp 12 bảng trước và sau khi đo. Kết quả ở
[ADR 0011 mục C](adr/0011-evidence-based-fusion.md). Pha S5 chạy `loadgen` 60 giây nên số đơn hàng đã tăng so với các con số
ghi ở trên.

**E4 bản cũ (2026-12-13, đã được thay).** Với ba truy vấn khi hết hàng, RRF trả 10% kết quả stale. Post-filter
và fusion có khoảng miễn giảm trong SLA đều đạt 0%, nDCG 0,9887. Khi idle,
cả ba đạt nDCG 1,0. [Lượt đầu](../experiments/results/e4_fusion_report.md)
giảm trọng số ngay cả trong SLA và có nDCG idle 0,8456. Cần tập kiểm tra độc lập.

Checkpoint của Bronze đã được **cất sang chỗ khác, không xoá**, ngày 2026-10-05:
`spark-state:/opt/mosaic/state/checkpoints/bronze.stale-2026-09-23`. Lý do: offset trong checkpoint
trỏ vào dữ liệu đã bị Kafka retention xoá, và bảng tương ứng thì rỗng. Có thể xoá khi không còn ai
cần. Ngày 2026-10-16 thêm `checkpoints/bronze.torn-2026-10-16/`: bốn file offset/commit **0 byte** của
batch 1890–1891, bị rách khi Docker Desktop dừng cứng (finding 19). Ngày 2026-11-10 thêm
`checkpoints/bronze.kafka-lost-2026-11-10/` (batch cuối 2330): offset của các topic đã mất cùng Kafka
(finding 22), không còn dùng được.

`mosaic_pub` publish 5 bảng: 4 bảng domain + `cdc_heartbeat` (finding 10).

---

## Findings worth carrying into the report (phát hiện nên đưa vào báo cáo GR2)

> Bản đầy đủ, có bằng chứng và gợi ý cách trình bày: [CHANGES-FROM-GR1.md](CHANGES-FROM-GR1.md).
> Mã trong ngoặc (A6, A7…) là mã mục trong file đó.

1. **Chuỗi SMT masking ở GR1 Appendix C không thể chạy như đã viết.** Muốn mask được thì phải làm
   phẳng envelope, mà làm phẳng thì phá đúng cái envelope Bronze cần giữ. Xem
   [ADR 0004](adr/0004-connector-native-masking.md).
2. **Hai image tag trong GR1 Appendix B không tồn tại** (`debezium/connect:2.7`, và
   `projectnessie/nessie:0.90.4` trên Docker Hub).
3. **MySQL báo thiếu quyền `FILE` bằng lỗi `ERROR 1045 Access denied`**, trông y hệt sai mật khẩu.
4. **Avro converter trong GR1 Appendix B không load được**: image không có class đó, worker chết
   ngay khi khởi động ([ADR 0005](adr/0005-json-converter.md)).
5. **`docker compose ps` giấu các container đã thoát**, từng dẫn tới một kết luận sai là "all
   healthy".
6. **PostgreSQL không phát before image với replica identity mặc định** (A6): mọi UPDATE đều có
   `before: null`.
7. **Debezium cắt ngắn hash mask theo độ rộng cột nguồn** (A7): cột `VARCHAR(32)` chỉ nhận 32 ký tự
   hex.
8. **Load generator báo "tốc độ gửi" là đang nói sai**: tốc độ commit thực tế chỉ khoảng 100 ops/s.
9. **"Restart safety" thực chất là at-least-once kèm một cửa sổ replay** (A8). *Đính chính ở M3:*
   con số "110 duplicates" của M2 đếm số sự kiện trên mỗi key, nên lẫn cả các UPDATE hợp lệ; đếm
   đúng theo danh tính sự kiện thì một lần chạy tương đương có 183 replay. Kết luận không đổi.
10. **WAL-bloat guard ở GR1 §4.4 không có tác dụng với cấu hình như viết** (A9): heartbeat ghi vào
    bảng không nằm trong publication.
11. **Kafka retention đã xoá lịch sử CDC trước khi Bronze kịp nạp, hai lần** (A10). Ngày
    2026-09-12: topic `categories` rỗng. Ngày 2026-10-05, sau 10 ngày tắt máy: *mọi* topic bảng đều
    rỗng, và checkpoint Bronze trỏ vào offset đã bị xoá (`OffsetOutOfRange`). Cả hai lần đều khôi
    phục bằng BLOCKING ad-hoc snapshot, và Bronze nạp lại chính xác.
12. **Trino không ghi được thuộc tính tuỳ biến vào Iceberg snapshot summary.** Spark thì ghi được
    (Bronze đóng dấu `max(_src_ts)` và `ingest_ts_us` vào mỗi commit). Vì vậy watermark của
    Silver/Gold phải đọc **từ dữ liệu**. Thêm nữa: **bảng `$files` của Trino 451 không liệt kê
    delete file**; position delete của MERGE chỉ thấy được trong snapshot summary
    (`total-position-deletes`). N1 phải dùng summary.
13. **Bronze đạt exactly-once trên một nguồn chỉ at-least-once** (kết quả tích cực, M3). Một
    idempotency key duy nhất, là SHA-256 trên op, record key, vị trí nguồn, `source.ts_ms` và cả hai
    image, hấp thụ được *cả* replay của Connect *lẫn* việc Spark chạy lại batch. Hai phương án thay
    thế đều **không** dùng được: hash cả envelope thất bại vì `ts_ms` của envelope là thời điểm xử
    lý, mỗi lần replay một khác; hash cả khối `source` thất bại vì trường `sequence` của PostgreSQL
    được khởi tạo lại từ offset đã lưu sau mỗi restart.
14. **MySQL `DATETIME` đến lệch 7 tiếng** (A11), vì giờ địa phương bị mã hoá như thể là UTC.
    `TimestampConverter` trong GR1 hoá ra là thứ **thiết yếu** (*load-bearing*). Vì các SMT của A1 đã
    bị bỏ, giờ Silver làm việc chuyển đổi. Negative control chứng minh điều này.
15. **Cách phân vùng `gold.orders` ở GR1 §4.3 được thiết kế cho một quy mô khác** (A12): 2,944
    phân vùng, trung bình 12.6 dòng mỗi phân vùng; phải nâng giới hạn writer của Trino; `ANALYZE` chậm
    33 lần và full scan chậm 14 lần so với bảng không phân vùng. Tạm giữ như spec; **quyết định còn
    để ngỏ** (xem Open questions). Đo ngày 2026-10-13: một lần build incremental thay đổi **0 dòng**
    vẫn tốn 45–61 s cho `gold.orders` (một câu lệnh quét 27,142 split cho 95 MiB dữ liệu), và chính
    nó đẩy heap Trino lên 6+ GiB trước khi heap bị giới hạn.
16. **Seed và load generator dùng hai bộ từ vựng vùng miền khác nhau** (D15): một bên dùng tên thành
    phố, bên kia dùng `north`/`central`/…, nên các số tổng hợp theo vùng bị tách đôi. Đã sửa trong
    generator; các dòng cũ giữ năm giá trị vùng lớn.
17. **Silver phải sắp thứ tự theo vị trí trong log nguồn, không theo thời gian** (thiết kế M3). Một
    dòng đọc từ snapshot mang **thời điểm đọc**, thời điểm này có thể muộn hơn commit của một UPDATE
    nằm *sau* nó trong log. Nếu sắp theo thời gian, bản UPDATE mới hơn có thể bị bản snapshot cũ đè
    lên. Đã kiểm tra cho từng nguồn: `source.pos` của MySQL là riêng cho từng binlog event (orders
    và items trong cùng một GTID có vị trí khác nhau), `lsn` của PostgreSQL là riêng cho từng thay
    đổi.
18. **Planner bỏ qua index HNSW ở quy mô prototype** (A13, M4). Ở 946 vector, sequential scan + sort có
    cost 230, còn HNSW có cost 417. Query "ANN" không pin thì thực chất là exact, nên thí nghiệm HNSW vs
    exact của GR1 §4.5 sẽ cho recall 1.0 và đường cong `ef_search` phẳng, **vô nghĩa**. Đã pin access
    path cho từng đường đi, và mỗi lần đo đều `EXPLAIN` để kiểm.
19. **Checkpoint Spark bị rách khi Docker Desktop dừng cứng** (D17, M4). Bốn file offset/commit 0 byte;
    stream chết với `Incomplete log file`. Cất chúng đi và chạy lại từ cặp nguyên vẹn gần nhất. Idempotency
    key chặn đúng 2 dòng đã ghi: **exactly-once được chứng minh thêm một lần, lần này từ sự cố thật**.
20. **Bài toán nguồn nhàn rỗi** (M4, việc của M5). Bronze trễ 20 s nhờ heartbeat CDC, trong khi mọi bảng
    Silver/Gold "trễ" 11 ngày chỉ vì nguồn không có thay đổi. Index build hôm nay vì thế "cũ 11.5 ngày lúc
    ra đời". Watermark event-time **không phân biệt được "đứng yên" với "kẹt"**; collector của N1 phải kết
    hợp heartbeat (A9) để biết connector đã đọc tới "bây giờ". **Đã chốt ở ADR 0008:** lưu cả event-time lẫn
    completeness (`complete_through`); fusion đọc completeness.
21. **Kênh chậm phải "sai", không chỉ "già"** (M4, thiết kế, ADR 0006 M4-A1). Embedding chỉ mã hoá mô tả, mà
    mô tả không bao giờ đổi (C9). Index cũ chỉ *sai* nếu nó chụp lại tập thực thể đủ điều kiện cùng các fact
    nhanh lúc refresh. Đây là điều kiện để E4 đo được một hiệu ứng có thật.
22. **Volume Kafka của GR1 Appendix B không bao giờ được ghi** (A14, 2026-11-10). `apache/kafka` ghi vào
    `/tmp/kafka-logs`; volume mount vào `/var/lib/kafka/data` là đường dẫn của image Confluent. Dữ liệu
    sống trong lớp ghi của container: qua được restart, nhưng **mất ở mỗi lần tạo lại container**, kể cả
    `mosaic.py down`. Đã sửa (`KAFKA_LOG_DIRS`), chứng minh bằng force-recreate (topic probe còn nguyên),
    khôi phục bằng snapshot ban đầu của connector; Silver vẫn khớp nguồn từng dòng.
23. **DDL ở nguồn làm hỏng tầng transform, không phải tầng CDC** (A15, E1, 2026-11-17). Cả hai connector stream
    qua `ADD COLUMN` như nhau; chính `dbt build` incremental của Silver vỡ (`Column 't.e1_ddl_probe' cannot be
    resolved`), vì dbt build bảng tạm *trước* khi áp `on_schema_change`, còn macro tự join với bảng đích bằng
    danh sách cột mới. Trước bản sửa, mọi `ALTER TABLE ADD COLUMN` ở nguồn làm Silver ngừng cập nhật tới khi
    `--full-refresh`. Đã sửa macro + `sync_all_columns` (ADR 0007 E1-B6); cặp fail/pass nằm trong ledger.
24. **Nút cổ chai của throughput là tốc độ commit ở nguồn, không phải CDC** (E1). Khi đòi 100 ops/s, nguồn chỉ
    commit được **41 ops/s** (M1 từng thấy ~100 ops/s khi chưa có Spark chạy song song; nguyên nhân chênh lệch
    chưa tách), trong khi p95 commit → Bronze gần như không đổi qua các bậc (11.9–13.1 s) và capture p50 giữ
    0.26–0.28 s MySQL, 0.45–0.51 s PostgreSQL. CDC chưa bão hoà ở mức tải máy này tạo được.
25. **Ba dữ kiện cho N1, đo khi chốt câu hỏi nguồn nhàn rỗi** (M5, 2026-11-17, ADR 0008). (a) MySQL connector **không
    có heartbeat nào**, nên khi MySQL đứng yên không gì chứng minh được nó còn theo kịp. (b) Watermark một dòng cho cả
    Bronze **bị heartbeat PostgreSQL chi phối**: lúc 09:30 UTC nó báo tuổi 24 s trong khi các topic MySQL không có gì
    mới suốt 1 h 39 m. Vì vậy completeness phải tính theo từng connector. (c) **Một lần build incremental không đổi dòng
    nào không commit Iceberg snapshot**: `silver.categories` không có snapshot nào sau 2026-11-10, dù dbt build nó
    thành công hôm nay. Mốc neo của completeness ở Silver vì thế lấy từ `run_results.json`, không lấy từ snapshot.
26. **Metadata của Bronze tăng theo N², không phải dữ liệu** (2026-12-01). Mỗi micro-batch là một commit Iceberg, và
    mỗi commit ghi một `metadata.json` *mới* chứa toàn bộ danh sách snapshot (~1 KB/snapshot). Sau 4,146 commit:
    **10.8 GB metadata cạnh 98 MB dữ liệu**, file mới nhất 5.5 MB. Có **3,983/4,146 commit (96%) chỉ chứa một dòng
    heartbeat PostgreSQL**: bản sửa WAL guard (finding 10) chính là thứ sinh ra commit. Không có gì xoá file cũ,
    vì `NessieCatalog` (Iceberg 1.5.2) tạo bảng với `table-default.gc.enabled=false` và
    `table-default.write.metadata.delete-after-commit.enabled=false` (kiểm bằng `javap`), để bảo vệ branch/tag và
    commit lịch sử của Nessie. **Đã xử lý**: (a) `ALTER TABLE` bật `delete-after-commit` +
    `previous-versions-max=10` (cũng đã đưa vào DDL của `bronze_stream.py`); chính commit này tự xoá 91 file ra khỏi
    log. (b) Xoá qua MinIO API 4,046 `metadata.json` cũ nằm ngoài `metadata-log` (10.25 GiB). Kiểm trước khi xoá:
    Nessie chỉ có `main`, `main` trỏ đúng file có số thứ tự lớn nhất, không có file nào mới hơn, không code nào đọc
    lịch sử Nessie. Kiểm sau khi xoá, bằng **cả Spark lẫn Trino**: 396,109 dòng = 396,109 `event_id` khác nhau,
    fingerprint nội dung không đổi, 4,146 snapshot, time-travel về snapshot cũ nhất (2026-10-05), 2026-10-16 và
    2026-11-10 cho đúng số dòng như trước. `bronze/` trên MinIO: 11 GB → **195 MiB**. Chưa làm: `expire_snapshots`
    (snapshot vẫn ~1 KB mỗi cái trong file hiện tại) và nén `docker_data.vhdx` để Windows lấy lại chỗ trống.
    Ghi chú phụ: `nessie.gc.no-warning` không ghi xuống file được (`NessieUtil` chèn nó vào metadata trong bộ nhớ ở
    mỗi lần load, nên `ALTER` thành no-op). Vì vậy Bronze log một `WARN NessieUtil` ở mỗi lần load bảng. Chỉ là
    nhiễu log.
    **Đính chính 2026-12-09: dung lượng chưa được trả lại.** Object bị xoá qua S3 API được MinIO chuyển vào
    `.minio.sys/tmp` (thùng rác, dọn bất đồng bộ), mà MinIO dừng ngay sau đợt xoá. Đo bằng `du` trên volume (`:ro`):
    `docker_minio-data` vẫn 11.31 GB, trong đó **11 GB / 8,043 file nằm ở `.minio.sys/tmp`**; `mosaic/warehouse` chỉ
    427 MB. Con số "11 GB → 195 MiB" ở trên đúng với danh sách object, không đúng với ổ đĩa. Kỳ vọng MinIO dọn thùng
    rác khi khởi động lại: **chưa kiểm**, phải đo lại volume sau lần `up` tới.

27. **Eq. 5.1 của GR1 phạt nhầm kênh mới hơn** (A17, 2026-12-22). Chia độ cũ cho SLA riêng của từng kênh làm kênh Gold mất trọng
    số nhanh hơn index. Đo thật sau 348 giây: Eq. 5.2 nguyên bản cho stale-hit 0,128, tệ hơn RRF không xét độ tươi (0,107).
28. **`psql` in cả command tag sau `RETURNING`** (2026-12-22). `query_rows()` nhận thừa một dòng `UPDATE n`, làm E4 bản 15/12 luôn tự
    báo lỗi. Đã thêm `-q` vào phía đọc của `PostgresSession`.
29. **Dấu "đã đổi" của Gold quá thô cho fusion** (E4, 2026-12-22). `_src_ts` của `product_catalog` nhảy khi bất kỳ cột nào đổi. Chỉ 60
    giây tải đã làm 37% kết quả của index mang trạng thái `changed`, dù văn bản được embed không đổi. **Đã sửa 2026-12-23** bằng
    `content_hash`.
30. **RRF có tập ứng viên hẹp cũng loại được hàng hết** (thăm dò 2026-12-25; **đã đo chính thức 2026-12-26**, xem cuối mục).
    Nếu kênh SQL chỉ xếp trong 50 kết quả của index và Gold đã biết hàng hết, RRF có stale-hit@10 = 0 ở S2, bằng
    `freshness_weighted`. Lý do: với k = 60 và depth dưới 62, thực thể có ở cả hai kênh luôn đứng trên thực thể chỉ có ở một kênh.
    `freshness_weighted` **trên cùng tập đã thu hẹp** vẫn hơn khi văn bản đổi (S7: sai nội dung 0 so với 0,114).
    **Đo chính thức:** stale-hit@10 ở S2 bằng 0 trên cả hai domain. nDCG theo nhãn ở S2: `rrf_narrow` 0,691 / 0,944, `freshness_weighted`
    0,386 / 0,535 (`ecommerce` / `jobmarket`). Ở S7, sai nội dung@10 là 0,114 / 0,116 so với 0,019 / 0,067. Số thăm dò "0" ở trên là
    của bản **kết hợp** hai cách; đo chính thức 2026-12-27 cũng cho 0 trên cả hai domain ([ADR 0013](adr/0013-narrowed-evidence-fusion.md)).
31. **E4 chạy ngay sau `up` đo phải watermark cũ** (2026-12-26). Lượt 0 của `jobmarket` bắt đầu 13 giây sau khi Connect khởi động, watermark
    còn cũ 17,5 giờ dù dữ liệu không đổi. `v1` và `gr1_eq52` vì vậy bỏ gần hết kênh index; `freshness_weighted`, RRF và `rrf_narrow` không bị ảnh hưởng.
    **Đã sửa trong E4 (2026-12-27):** trước lượt 0, E4 refresh và chờ tới khi watermark của cả hai kênh dưới 1 SLA, tối đa 10 lần, không được thì dừng.
32. **Build Gold từng lỗi thoáng qua `Schema gold not found`** (một lần, 2026-12-25). Xảy ra ở `gold.orders` khi bốn model Gold cùng khởi
    động; lần build kế tiếp 125/125. **Chưa rõ nguyên nhân**, nghi do Trino và Nessie. E4 thử lại tối đa 4 lần; `cycle` và `dbt` thì không. Không
    lặp lại trong hai lượt đo ngày 2026-12-26.
33. **Package `platform/` che module chuẩn khi chạy từ thư mục gốc trên Linux** (CI, 2026-12-25). `import uuid` gọi `platform.system()` và
    hỏng; Windows bỏ qua nhánh này nên không lộ. Đã sửa ở E4. `experiments/e2_lakehouse.py` vẫn `import uuid`, nên `mosaic.py e2` nhiều khả
    năng lỗi trên máy Linux (chưa thử).

## Open questions (câu hỏi còn mở)

> **Backlog của công thức fusion** (7 việc, có thứ tự và tiêu chí xong): [ADR 0011, mục F](adr/0011-evidence-based-fusion.md).
> Hoãn từ 2026-12-23 tới khi có bản nháp báo cáo GR2 và OPA tối thiểu. Công thức được giữ nguyên trong lúc viết báo cáo.

- **Phạt bao nhiêu khi văn bản đổi?** Mức φ hiện tại coi sửa lỗi chính tả như viết lại toàn bộ. Ứng viên: embed lại lúc truy vấn
  ([ADR 0011, mục E4](adr/0011-evidence-based-fusion.md)). Chưa làm.
- **N4, hỏi nguồn sống khi Gold trễ quá ngưỡng: HOÃN** (2026-12-23), làm sau báo cáo GR2 và OPA. Thiết kế, điều kiện làm sớm và
  tiêu chí xong: [ADR 0011, mục D](adr/0011-evidence-based-fusion.md).
- **Điểm của kênh SQL** đang là số lượng tồn kho, không liên quan tới câu hỏi của người dùng.

- **A12 đã chốt cho lần tạo mới.** Phân vùng theo tháng thay cho ngày × bucket 16.
  Trên hai triệu đơn hàng, số file giảm 2.928 → 13, trung vị Top-100 giảm
  1,357 → 0,137 giây. Bảng đang tồn tại giữ layout cũ. Chưa đo lại thời gian MERGE
  trên layout tháng. Đặt biến dbt `orders_gr1_layout: true` để dựng lại baseline.
- **Quy mô.** Corpus full sinh được 8.317.313 dòng, gồm 2 triệu orders và 100 nghìn products.
  Mốc 10 triệu dòng của GR1 chưa đạt. Các thí nghiệm full dùng volume riêng.
- **Phân vùng Silver (D12).** Silver hiện là các bảng trạng thái hiện tại, không phân vùng; chỉ xem
  lại nếu có consumer cần pruning.
- ~~**Nguồn nhàn rỗi (finding 20).**~~ **Đã chốt 2026-11-17** ([ADR 0008](adr/0008-m5-idle-source-watermark.md)): lưu cả
  hai mốc, MySQL có heartbeat, tầng dưới thừa hưởng qua time-travel trên Bronze.
- ~~Cách đọc last_cdc(d) theo ADR 0010.~~ Thay bằng ADR 0011, đã đo trên tập truy vấn độc lập.

---

## Tooling added for future sessions (công cụ đã có)

- `python mosaic.py doctor`: báo cáo trạng thái một phát, giờ có cả Bronze stream.
- `python mosaic.py check-ports` / `check-abstraction` / `cdc-verify` / `loadgen` / `stockout` /
  `restock` / `restart-safety` / `wal-guard`: xem CLAUDE.md.
- `python mosaic.py resnapshot`: chạy Debezium BLOCKING snapshot cho mọi bảng được capture qua
  Kafka signal channel, rồi kiểm số lượng `op=r` với số dòng ở nguồn.
- `python mosaic.py bronze`: Bronze stream còn sống không, backlog, tổng số, batch gần nhất.
- `python mosaic.py bronze-verify exactly-once`: lấy lần chạy `restart-safety` gần nhất và kiểm
  tới tận Bronze: mỗi key trong khoảng bị khoanh có đúng một insert event.
- `python mosaic.py bronze-verify replay`: SIGKILL Bronze stream dưới tải, ép batch đang chạy dở
  phải chạy lại, chứng minh không trùng và không mất.
- `python mosaic.py bronze-verify latency`: KPI end-to-end của GR1 Table 4.4, chính xác tới từng
  dòng (`_ingest_ts` nối mỗi dòng với snapshot đã publish nó).
- `python mosaic.py dbt [-- <args>]`: build Silver/Gold. Image chạy `assemble.py` trước để sinh
  Silver từ cấu hình connector và chép `domains/*/gold/` vào.
- `python -m tools.lakehouse.reconcile`: so Silver với nguồn sống từng dòng. Chạy khi hệ đứng yên.
- `tools/trino.py`: Trino REST client chỉ dùng thư viện chuẩn; có `query()`, `scalar()`.
- `python mosaic.py embed refresh|status|query|recall [-- args]` (M4): index của kênh chậm, chạy trong
  image `jobs`. Ví dụ: `embed query -- --text "tent" --k 5 [--exact]`.
- `python mosaic.py register [--dry-run]` (M4): probe + đăng ký dataset vào `platform.datasets`.
- `python mosaic.py embed-verify [--with-refresh]` (M4): sáu kiểm tra nghiệm thu, kết thúc bằng tái hiện
  L0; `--with-refresh` cho thấy stale hit biến mất sau Gold + refresh. Tự restock sau khi chạy.
- `python mosaic.py e1 [--phase latency|throughput|restart|ddl|wal|report]` (M7): thí nghiệm E1, GR1 Table 4.4 trên cả hai nguồn; `report` sinh `experiments/results/e1_cdc_report.md` (file duy nhất trong `results/` được commit). Giao thức: ADR 0007.
- Các ledger trong `experiments/results/`: `restart_events`, `snapshot_events`, `bronze_events`,
  `lakehouse_events`, `stockout_events`, `embedding_events`, `e1_cdc_events` (`.jsonl`, append-only, **cố ý giữ cả lần thất bại**;
  dòng 2 của `lakehouse_events` là lần chạy negative control sai múi giờ có chủ đích).
- `docs/BUILD-LOG.md`, `docs/ADVISOR-BRIEFING.md`, `docs/CHANGES-FROM-GR1.md`, `CLAUDE.md`.

## Immediate next steps (việc tiếp theo)

Thứ tự chốt ngày 2026-12-25. Công thức fusion giữ nguyên; chỉ tập ứng viên thay đổi. Báo cáo GR2 (gồm khảo sát tài liệu về tính
mới, GR1 §5.3.4) viết song song.

1. ~~Thêm RRF có tập ứng viên hẹp làm đường cơ sở cho E4 (finding 30).~~ Xong 2026-12-26, trên cả hai domain.
2. FR-FUS-10 và E5: thu hẹp kênh SQL bằng top-N, so với k-means. Làm trước bản kết hợp thu hẹp với bằng
   chứng độ tươi: thiết kế và giả thuyết ở [ADR 0013](adr/0013-narrowed-evidence-fusion.md), **chờ duyệt**.
3. FR-OPS-07: `cycle` kiểm tra thứ tự và cô lập lỗi.
4. OPA với 5 role của GR1 Table 4.6 và masking lúc truy vấn, kèm `opa test`.
5. FR-LH-13: luật chất lượng và bảng cách ly.
6. So sánh truy vấn trước và sau `ANALYZE` (GR1 §4.5). Đo MERGE trên layout tháng. Không thay layout của bảng đang dùng
   nếu chưa có kế hoạch chuyển đổi.
7. N4, sau khi xong báo cáo và OPA ([ADR 0011, mục D](adr/0011-evidence-based-fusion.md)).
8. Theo dõi metadata và thời gian time-travel trước khi quyết định expire lịch sử thực.

### Caveats to carry forward (lưu ý mang theo)

- Bản sửa publication (finding 10) và `REPLICA IDENTITY FULL` được áp **bằng tay lên database đang
  chạy**. Phần sửa trong file DDL chỉ có hiệu lực với volume mới tạo.
- Kafka đang chứa một lần re-snapshot (2026-10-05) chồng lên lịch sử streaming. Silver sắp thứ tự
  theo vị trí nguồn nên nhiều `op=r` cho cùng một key là vô hại; **đừng "sửa" chúng**.
- Khi `loadgen` đang chạy, phần sản phẩm hết hàng có sẵn trong seed sẽ được nhập lại trong vài
  phút. **Muốn tạo lỗi theo yêu cầu thì dùng `stockout`.**
- Gold chỉ tươi bằng lần chạy `dbt` gần nhất. Trong bài test tải M3, nguồn sống cho thấy sản phẩm 68
  có tồn kho 0, trong khi Silver/Gold vẫn ghi 9. Đó chính là **sự bất đối xứng L0, quan sát được
  ngay trong stack này**.
- **Refresh index không làm nó tươi hơn Gold** (M4-A3): `refreshed_at` là watermark của Gold đã đọc. Muốn
  index tươi thì `python mosaic.py dbt` trước, rồi `embed refresh`.
- `product_embeddings` được **tạo lại** ở mỗi refresh (DROP + RENAME). Đừng thêm FK, grant hay index tay
  lên nó: mất sau lần refresh kế tiếp. Muốn đổi định nghĩa thì sửa `retrieval.yaml`.
- Trên volume PostgreSQL **mới**, `product_embeddings` không tồn tại cho tới lần `embed refresh` đầu tiên
  (DDL không còn tạo nó); `doctor` báo `--` chứ không FAIL.
- Truy vấn ANN phải **pin access path** (A13). Đừng bỏ `SET LOCAL enable_seqscan = off` trong
  `pipelines/embeddings/ann.py`: ở quy mô nhỏ planner sẽ lặng lẽ chạy exact.
