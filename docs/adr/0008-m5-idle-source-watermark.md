# ADR 0008 — M5: watermark khi nguồn nhàn rỗi (*idle source*)

> Cập nhật 2026-12-13. [ADR 0009](0009-iceberg-maintenance-and-cycle-driver.md)
> thay chu kỳ 10 giây bằng 30 giây. [ADR 0010](0010-m6-retrieval-and-fusion.md)
> chốt cách đọc độ tươi cho M6. DDL áp dụng cho volume cũ ở
> [migrate_m5.sql](../../sql/migrate_m5.sql).

*(N1 Freshness Registry lưu hai mốc, event-time và completeness; MySQL có heartbeat như PostgreSQL; Silver/Gold/vector thừa hưởng completeness qua time-travel trên Bronze)*

**Status:** Accepted · **Date:** 2026-11-17 · **Relates to:** GR1 §4.4 (Table 4.3), §5.3.3 (Eq. 5.1);
STATUS.md finding 20, open question "Nguồn nhàn rỗi"; CHANGES-FROM-GR1 A9, A10, A11; ADR 0006 M4-A3, M4-C2

> Theo quy ước từ M4 (ADR 0006): câu hỏi định hướng được hỏi và chốt **trước** khi viết code; mỗi quyết
> định có mã `M5-xx` để code comment và báo cáo tra ngược. Phiên 2026-11-17. Ba câu hỏi đã được chốt
> theo phương án đề xuất (M5-A1, M5-A3, M5-A4). M5-A2 và mốc neo của M5-A4 là phần làm rõ từ dữ kiện đo
> được khi chuẩn bị câu hỏi, được ghi rõ ở từng mục.

---

## Context (bối cảnh)

Finding 20 (M4): Bronze trễ khoảng 20 s nhờ heartbeat CDC, trong khi mọi bảng Silver/Gold "trễ" 11 ngày chỉ
vì nguồn không có thay đổi. Watermark event-time, tức `max(_src_ts)`, **không phân biệt được "đứng yên" với
"kẹt"**. GR1 Eq. 5.1 dùng chính độ cũ này để suy giảm điểm của kênh SQL:

$$ s_{\mathrm{sql}}(d)=\frac{\mathrm{now}-\mathrm{last\_cdc}(d)}{T^{\mathrm{sla}}_{\mathrm{sql}}} $$

Nếu "độ cũ" đọc thẳng từ `max(_src_ts)`, một hệ khoẻ có nguồn đứng yên sẽ bị fusion phạt oan.

### Đo trên stack đang chạy, 2026-11-17 09:30:31 UTC

Nguồn đứng yên từ 07:51 UTC (cuối E1). Lần `dbt build` gần nhất bắt đầu lúc 08:02 UTC.

| Dataset | `max(_src_ts)` | Tuổi | Thực tế |
|---|---|---|---|
| Bronze `cdc_events`, cả bảng | 09:30:07 | 24 s | đó là heartbeat PostgreSQL; nó **che** việc các topic MySQL không có gì mới từ 07:51 |
| Bronze, topic MySQL | 07:51:19 | 1 h 39 m | MySQL không có heartbeat, nên không gì chứng minh được connector còn theo kịp |
| Bronze, topic `categories` | 2026-11-10 03:30 | 7 ngày | bảng không đổi; heartbeat PostgreSQL chứng minh connector vẫn theo kịp |
| Silver `users`, `products` | 07:51 | 1 h 39 m | dbt đọc Bronze lúc 08:02, khi heartbeat chứng minh không thiếu thay đổi nào của PostgreSQL |

Heartbeat PostgreSQL đi qua Bronze như một bảng thường: 559 sự kiện trong 95 phút, tức khoảng 10 s một lần.

### Hai khái niệm khác nhau

- **Event-time watermark.** Thời điểm commit ở nguồn của thay đổi mới nhất đã được materialise. Nó trả lời câu
  hỏi *"thay đổi mới nhất tôi có là lúc nào?"*.
- **Completeness watermark.** Mốc T lớn nhất mà ta chứng minh được rằng **mọi** thay đổi commit ở nguồn trước T
  đều đã có mặt. Nó trả lời câu hỏi *"tôi chắc chắn đã biết thế giới tới lúc nào?"*.

Khi nguồn bận, hai mốc gần như trùng nhau. Khi nguồn đứng yên, chúng tách ra. Chỉ completeness mới phân biệt được
"đứng yên" với "kẹt".

### Ba dữ kiện phát hiện khi chuẩn bị câu hỏi

1. **MySQL connector không có heartbeat nào.** Chỉ PostgreSQL có `heartbeat.action.query` (vì WAL guard, A9).
2. **Watermark một dòng cho cả Bronze bị heartbeat PostgreSQL chi phối**, như bảng trên cho thấy.
3. **Một lần build incremental không đổi dòng nào không commit Iceberg snapshot.** `silver.categories` không có
   snapshot nào sau 2026-11-10 03:36, dù dbt đã build nó thành công lúc 08:02:06 hôm nay (`run_results.json`).
   Dữ kiện này được tìm thấy *sau* khi câu hỏi M5-A4 đã được trả lời, và nó quyết định mốc neo của M5-A4.

---

## A. Quyết định

### M5-A1. Lưu cả hai mốc; fusion đọc completeness

**Quyết định.**
- `platform.watermarks.watermark_ts` **giữ nguyên nghĩa** đang ghi trong `sql/platform.sql`: max thời điểm commit
  ở nguồn của dữ liệu đã materialise (event-time). `lag_seconds` vẫn là `observed_at - watermark_ts`.
- Thêm hai cột completeness, và lưu cả vào history:

  ```sql
  ALTER TABLE platform.watermarks
      ADD COLUMN complete_through     TIMESTAMPTZ      NULL,
      ADD COLUMN complete_lag_seconds DOUBLE PRECISION NULL;
  ALTER TABLE platform.watermark_history
      ADD COLUMN complete_through     TIMESTAMPTZ      NULL;
  ```

- `complete_through IS NULL` nghĩa là **không chứng minh được**. Nó không có nghĩa là "rất cũ", và collector không
  được thay nó bằng `watermark_ts`.
- Trạng thái của một dataset suy ra từ hai mốc, so với `freshness_sla_seconds` của chính dataset đó:

  | event-time | completeness | Trạng thái |
  |---|---|---|
  | trong SLA | trong SLA | `fresh` |
  | quá SLA | trong SLA | `idle`: nguồn đứng yên, hệ khoẻ |
  | quá SLA | quá SLA | `stalled`: có thứ gì đó kẹt |
  | bất kỳ | NULL | `unproven` |

- M6 dùng `complete_through` cho độ cũ của kênh SQL. `watermark_ts` dùng cho chẩn đoán và cho báo cáo.

**Vì sao không chỉ nâng `watermark_ts` bằng heartbeat.** Gộp hai mốc vào một cột làm mất câu trả lời *"thay đổi cuối
thật sự là lúc nào"*. Nó cũng đổi nghĩa của một cột mà schema đã định nghĩa. Thêm nữa, E4 cần chỉ ra rằng fusion có
trọng số độ tươi **không** phạt oan một nguồn đứng yên. Muốn vậy, báo cáo phải đặt hai mốc cạnh nhau.

**Vì sao không giữ `max(_src_ts)` thuần.** Khi đó finding 20 vẫn còn nguyên. Fusion sẽ phạt kênh SQL đúng lúc nó
chính xác nhất, và trạng thái `idle` với `stalled` trông giống hệt nhau.

### M5-A2. Cái gì được tính là bằng chứng completeness *(làm rõ, đi kèm M5-A1)*

**Quyết định.** Bằng chứng được tính cho từng connector C, ở tầng Bronze:

```
proof(C) = max(_src_ts) trên mọi topic của C (cả topic dữ liệu lẫn topic heartbeat), với op <> 'r'
```

- **Mọi sự kiện thay đổi đều là bằng chứng, không riêng heartbeat.** Connector đọc log nguồn (binlog hoặc WAL) theo
  thứ tự commit. Nên một sự kiện của C có `_src_ts = t` đã tới Bronze chứng minh mọi commit của C trước t đã được
  phát ra. Heartbeat chỉ là một sự kiện được *bảo đảm* xuất hiện mỗi 10 s, kể cả khi bảng nghiệp vụ đứng yên.
- **Loại `op = 'r'`.** Sự kiện snapshot mang *thời điểm đọc*, không phải thời điểm commit. Trong lúc chạy blocking
  snapshot, streaming bị tạm dừng, và các thay đổi commit trong lúc đó tới *sau* các dòng snapshot. A10 đã khôi
  phục bằng chính loại snapshot này. Một `op = 'r'` lúc t vì thế không chứng minh gì về các commit trước t.
- **Bronze là một dataset cho mọi connector**, nên `complete_through(Bronze) = min_C proof(C)`. Giá trị của từng
  connector nằm trong `detail`. Silver và Gold không dùng con số tổng này; chúng dùng `proof` của chính connector
  nguồn (M5-A4).
- Danh sách topic của C lấy từ cấu hình connector đã khai báo, giống `declared_topics()` của Bronze. Topic heartbeat
  được nhận ra bằng cách parse `heartbeat.action.query`, giống `_heartbeat_relation()` trong `assemble.py`. Không có
  tên nghiệp vụ nào đi vào `platform/`.

**Giới hạn đã biết.** Producer của Connect có thể nhận ack từ các partition khác nhau không theo thứ tự. Một sự kiện
muộn hơn ở topic A vì thế có thể tới Kafka trước một sự kiện sớm hơn ở topic B. Cửa sổ này cỡ dưới một giây, và
heartbeat cũng chịu cùng giới hạn. Ghi rõ là caveat; không đo ở M5.

### M5-A3. MySQL có heartbeat, đối xứng với PostgreSQL

**Quyết định.**
- Bảng `cdc_heartbeat (ts TIMESTAMP(6) NOT NULL)` trong `ecommerce_tx`, khai báo ở
  `domains/ecommerce/ddl/mysql.sql`, và thêm vào `table.include.list` của `mysql-cdc.json`.
- `heartbeat.interval.ms = 10000` và
  `heartbeat.action.query = INSERT INTO ecommerce_tx.cdc_heartbeat(ts) VALUES (NOW(6))`, giống PostgreSQL.
- Cấp `GRANT INSERT ON ecommerce_tx.cdc_heartbeat TO 'cdc'@'%'`. Đây là quyền ghi trên **đúng một bảng**. Bên
  PostgreSQL, `cdc` là bootstrap user của container (`POSTGRES_USER: cdc`), nên vốn đã ghi được vào bảng heartbeat.

**Vì sao.** Nếu không có heartbeat, mọi dataset từ MySQL sẽ là `unproven` mỗi khi MySQL đứng yên. Gold nào join với
`orders` cũng mất completeness theo, vì M5-A4 lấy min qua các Silver cha. Với một heartbeat đi qua Bronze như bên
PostgreSQL, hai nguồn được đo bằng cùng một quy tắc.

**Vì sao không dùng topic heartbeat có sẵn của Debezium** (`__debezium-heartbeat.mosaic.mysql`). Bronze không
subscribe topic đó. Nó chỉ chứng minh được tầng Kafka, không chứng minh được Bronze hay Silver.

**Hệ quả phải ghi lại.**
- Grant INSERT này là một sai khác so với grant ở GR1 Appendix A. Khi implement, thêm một mục A mới vào
  CHANGES-FROM-GR1. Quy tắc "không cấp `FILE` cho `cdc`" trong CLAUDE.md không đổi.
- Bảng heartbeat không sinh Silver. `assemble.py` đã loại relation lấy từ `heartbeat.action.query` theo cơ chế
  chung, không cần sửa gì.
- Cột `ts` là `TIMESTAMP(6)`, nhưng bằng chứng dùng `source.ts_ms` (giờ commit ghi trong binlog), không dùng giá trị
  cột. Vì thế lỗi lệch 7 tiếng của A11 không áp dụng.
- Giống `REPLICA IDENTITY FULL`, phần DDL và grant phải **áp tay lên database đang chạy**. File DDL chỉ có hiệu lực
  với volume mới.

**Phải kiểm khi implement, không giả định.**
- `heartbeat.action.query` có hoạt động với connector MySQL của Debezium 2.7.3 trên worker này không.
- Bảng phải được tạo **trước** khi cập nhật `table.include.list`, để DDL của nó có trong schema history.
- Các dòng heartbeat phải tới Bronze với `op = 'c'`. Kiểm bằng negative control: tắt heartbeat thì `proof` của
  MySQL phải đứng lại khi MySQL đứng yên.

### M5-A4. Silver, Gold, vector thừa hưởng completeness qua time-travel trên Bronze

**Quyết định đã chốt.** Không đổi project dbt và không cho Trino ghi vào `mosaic_platform`. Completeness của một
tầng dưới được tính bằng cách đọc lại Bronze `FOR TIMESTAMP AS OF` một mốc neo.

**Mốc neo** *(làm rõ sau khi chốt, vì dữ kiện 3)*. Phương án được duyệt neo vào thời điểm dataset commit snapshot.
Nhưng một lần build không đổi dòng nào không commit snapshot. Với neo theo commit, `silver.categories` sẽ chỉ được
xác nhận tới 2026-11-10, và finding 20 quay lại đúng ở Silver. Vì vậy:

- Neo `anchor(S)` là thời điểm **bắt đầu execute** của lần chạy thành công gần nhất của model S, đọc từ
  `pipelines/transform/target/run_results.json` (file này nằm trên host qua bind mount).
- Mốc này **bảo thủ**: snapshot Bronze hiện hành tại thời điểm bắt đầu chắc chắn đã nằm trong dữ liệu mà query đọc,
  vì query lập kế hoạch *sau* thời điểm đó. Cách này cũng bỏ được caveat "lạc quan tối đa một trigger" của phương
  án ban đầu.
- `run_results.json` bị ghi đè ở mỗi lần gọi dbt, và một lần `--select` chỉ chứa các model được chọn. Vì vậy
  collector giữ neo gần nhất của từng dataset trong `watermarks.detail`, và `mosaic.py dbt` gọi table collector
  ngay sau một lần build thành công, để không lần chạy nào bị bỏ sót.
- **Fallback.** Nếu không có bản ghi lần chạy nào (dataset build trước khi có N1), neo vào `committed_at` của
  snapshot mới nhất, và ghi `detail.anchor = 'commit'`. Fallback này lạc quan tối đa một khoảng bằng thời gian chạy
  model (`products` hôm nay: bắt đầu 08:02:14, commit 08:02:21).

**Công thức.**
- **Silver S**, sinh từ topic của connector C (header của model sinh ra ghi `<- <topic>`):
  `complete_through(S) = proof(C)` đo trên Bronze `FOR TIMESTAMP AS OF anchor(S)`.
- **Gold G**: `complete_through(G) = min` qua các cha U trong `manifest.json` (`depends_on`) của
  `complete_through(U)`, lấy ở lần chạy gần nhất của U có neo `≤ anchor(G)` (đọc từ `watermark_history`).
- **Vector index**: `complete_through` = completeness của Gold đã đọc, lấy ở lần chạy gần nhất của Gold có neo
  `≤` thời điểm refresh pin snapshot (index đã ghi `snapshot_id` và `snapshot_committed_at`).
  `refreshed_at` của M4-A3 **không đổi**: nó vẫn là event-time watermark của Gold đã đọc.

**Chi phí cần đo.** Mỗi lần tính là một lần quét Bronze có time-travel. Ở `small` thì rẻ. Ở `full` phải đo lại.

---

## B. Hệ quả cho M6 (chưa chốt)

Eq. 5.1 viết `last_cdc(d)` cho từng thực thể. Convention hiện tại đọc nó inline từ `row_timestamp_column`, tức
thời điểm *d thay đổi lần cuối*. Theo M5-A1, cách đọc tự nhiên hơn là: `last_cdc(d)` = mốc mà CDC đã xác nhận trạng
thái của d, tức `complete_through` của dataset.

Tuổi của dòng (`now - row_ts(d)`) đo *d đã bao lâu không đổi*, không đo *thông tin về d đã cũ bao lâu*. Một sản phẩm
không đổi giá suốt một tháng vẫn được biết chính xác tới phút này. Ngược lại, `row_ts(d) > refreshed_at` là tín hiệu
cho biết index **sai** về d (ADR 0006 M4-A1). Đó là tín hiệu theo từng thực thể mà E4 cần.

Đây là câu hỏi đầu tiên của M6, không phải của M5. Nó được ghi ở đây vì M5-A1 làm nó trở thành câu hỏi.

---

## C. Định nghĩa "xong" cho M5 theo các quyết định này

- Ba collector ghi `platform.watermarks` và `watermark_history` cho mọi dòng trong `platform.datasets`, với cả hai mốc.
- **Idle.** Nguồn đứng yên từ 2 phút trở lên, worker sống: Bronze, Silver và Gold sau một lần `dbt` báo `idle`,
  không báo `stalled`.
- **Stalled.** Kill Connect: `proof` của cả hai connector đứng lại, và trạng thái chuyển `stalled` trong vòng một SLA.
- **No-op build.** Một lần `dbt build` không đổi dòng nào vẫn đẩy `complete_through` của Silver lên, dù không có
  snapshot mới.
- **MySQL.** Heartbeat MySQL tới Bronze. Negative control theo M5-A3.
- `check-abstraction` pass. Không có tên bảng hay topic nào xuất hiện trong `platform/`.

---

## Đảo ngược được?

Được. Các cột mới là additive. Bỏ heartbeat MySQL nghĩa là gỡ một bảng, một grant và hai dòng cấu hình. Khi đó các
dataset MySQL chuyển về `unproven`, không ảnh hưởng gì khác.
