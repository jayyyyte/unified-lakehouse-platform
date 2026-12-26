# ADR 0012 — E4 chạy trên nhiều domain, và bộ dữ liệu `jobmarket`

*(Multi-domain E4: cùng kịch bản, công thức và thước đo; mỗi domain chỉ khai báo cách tạo thay đổi ở nguồn của nó)*

**Status:** **Đã duyệt 2026-12-25. Đã có code và đã đo 2026-12-26 (mục F)** · **Date:** 2026-12-25 · **Relates to:**
[ADR 0011](0011-evidence-based-fusion.md) (công thức, E4 bản 2); [STATUS](../STATUS.md) finding 30; PROBLEM.md L3.

> **Mục D (giả thuyết) được viết trước khi đo.** Kết quả sẽ ghi vào mục F, không sửa mục D.

---

## Bối cảnh

Luận điểm trung tâm là MOSAIC là một nền tảng, không phải pipeline cho một bài toán. Hiện mới chứng minh được một nửa: domain thứ
hai **chạy được**, nhưng mọi số đo về fusion đều từ `ecommerce`.

- `jobmarket` có 4 tin và `depth: 4`. Cả hai kênh đều trả về toàn bộ tin, nên fusion gần như không được thử.
- `experiments/e4_fusion.py` ghi thẳng vào `products` và `inventory`. Phần chấm điểm đã gần như độc lập với domain.

**Mục tiêu.** (1) `jobmarket` đủ lớn, đủ khó, có đáp án. (2) `python mosaic.py e4 --domain <domain>` chạy cho cả hai domain.
(3) Có số đo để nói kết luận của ADR 0011 đúng, hoặc không đúng, trên domain thứ hai.

**Không làm:** đổi công thức fusion (đang đóng băng), dữ liệu bẩn và bảng cách ly (FR-LH-13), đo quy mô lớn (E2/E3), k-means (E5).

**Coi là thất bại nếu:** thêm domain thứ ba vẫn phải sửa `experiments/`; hoặc số của `ecommerce` đổi vì refactor.

---

## A. Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| A. Chỉ thêm dữ liệu và mở rộng demo | Ít việc nhất | Không có số đo để so với `ecommerce` |
| **B. E4 chung, mỗi domain có một adapter** (đã chọn 2026-12-25) | So sánh trực tiếp hai domain | Phải sửa code E4 đang chạy đúng |
| C. Script riêng cho `jobmarket` | Không đụng E4 | Trùng code; domain mới lại cần thực nghiệm mới, trái với luận điểm |

---

## B. Bộ dữ liệu `jobmarket`

### M8-B1. Quy mô và lược đồ

Toàn bộ nội dung bằng tiếng Anh. Sinh theo cách của `tools/seed`: ghép từ vựng theo nhóm nghề, tất định theo `(seed, now)`, có manifest.

| Bảng | Số dòng | Cột thêm |
|---|---:|---|
| `companies` | 120 | `industry`; một số là công ty môi giới, đăng nhiều tin cùng nghề |
| `job_postings` | 2.000 | `role_family`, `seniority`, `location`, `salary_min`, `salary_max`, `deadline` |
| `candidates` | 500 | không |
| `applications` | 3.000 | không |
| `job_status_events` | khoảng 2.500 | không |

- Có 24 nhóm nghề. `role_family` là **đáp án**: có trong Gold nhưng **không** được embed, để truy vấn không trúng chỉ vì trùng tên nhãn.
- Một tin còn hiệu lực khi `is_open AND deadline > current_timestamp`. Điều kiện được tính **lúc truy vấn**, trong cả ba câu SQL của
  `retrieval.yaml`, không tính sẵn trong Gold.
- Ban đầu khoảng 10% tin đã đóng và 5% đã hết hạn. Các tin còn lại có hạn sau 180 đến 540 ngày, để bộ dữ liệu không tự hỏng dần
  giữa hai lần đo. Đây là chỗ cố ý kém thực tế.
- `fusion.depth` tăng từ 4 lên 50, bằng `ecommerce`.

### M8-B2. Các ca khó, đều có nhãn

| Ca | Cách tạo | Thử điều gì |
|---|---|---|
| Gần trùng (twin) | 150 cặp: khác công ty, văn bản gần như giống nhau | Loại đúng tin đã đóng và giữ tin còn mở |
| Chức danh gây nhầm | "Data Engineer" và "Data Center Engineer" | Embedding có phân biệt được nghề không |
| Cùng nghề, khác từ | "Site Reliability Engineer" và "Production Engineer" | Tìm theo nghĩa, không theo từ |
| Trùng điểm | `priority` từ 1 đến 100 cho 2.000 tin | Thứ tự có ổn định khi bằng điểm không |

Bộ truy vấn có 40 câu viết tay: 24 câu thường (mỗi nhóm nghề một câu) và 16 câu khó. Mỗi câu có `kind` để báo cáo riêng. Truy vấn
được chốt trước lần đo đầu tiên và không sửa sau khi xem kết quả.

### M8-B3. Nạp dữ liệu bằng upsert và `DELETE`, không dùng `TRUNCATE`

Theo mặc định, Debezium bỏ qua sự kiện truncate, và Silver chỉ coi `op=d` là xoá. Nếu `TRUNCATE` rồi nạp lại, các tin cũ không có
trong bộ mới sẽ **sống mãi** trong Silver. Vì vậy: COPY vào bảng tạm, `INSERT ... ON CONFLICT DO UPDATE` khi có khác biệt, rồi
`DELETE` dòng thừa. Volume hiện có được nâng cấp bằng `ADD COLUMN IF NOT EXISTS`.

---

## C. E4 cho nhiều domain

### M8-C1. Adapter nằm trong `domains/<domain>/e4/`

| Thành phần | `ecommerce` | `jobmarket` |
|---|---|---|
| Làm mất hiệu lực, khôi phục (S1, S2, S4) | tồn kho về 0 | `is_open = false` |
| Đổi thông tin phụ (S3) | giá | lương |
| Sửa nhẹ, thay nội dung (S6, S7) | mô tả; đổi chỗ với sản phẩm khác nhóm | mô tả; đổi chỗ với tin khác nghề |
| 60 giây tải (S5) | `loadgen` | thêm ứng tuyển, sửa `priority` |
| Phép so Gold với nguồn, model dbt cần build | `product_catalog` | `open_roles` |
| Truy vấn, nhãn, chữ dùng trong báo cáo | có sẵn, chuyển chỗ | mới |

`experiments/` giữ thứ tự kịch bản, ghi pool, chấm điểm và viết báo cáo. Adapter phải hoàn nguyên được mọi thay đổi, kể cả khi lỗi.
Riêng tải S5 của `ecommerce` giữ như cũ: không hoàn nguyên. Một unit test cấm từ vựng domain trong hai file E4 chung.

Ledger thêm trường `domain`; dòng cũ không có trường này là `ecommerce`. Mỗi domain có một file báo cáo.

### M8-C2. Hai kịch bản mới, domain tự khai báo có hỗ trợ hay không

- **S8, hết hạn theo giờ.** Đặt `deadline` của các tin được chọn vào vài phút tới, build Gold, refresh index. Kiểm tra rằng index
  **có** các tin này khi chúng còn hạn, rồi chờ qua hạn. Tại lúc hết hạn không có dòng nào đổi, nên **CDC không phát sự kiện**.
- **S9, đóng hàng loạt.** Với mỗi truy vấn, đóng mọi tin của công ty xuất hiện nhiều nhất trong top 10, rồi build Gold.

`ecommerce` không có khái niệm tương đương, nên báo cáo của nó ghi "không áp dụng".

### M8-C3. Đường cơ sở `rrf_narrow` (finding 30)

Kênh SQL chỉ xếp hạng trong các kết quả của index mà Gold còn coi là hợp lệ, sau đó dùng RRF thường.

Pool cũ không ghi điểm SQL của từng kết quả. Có thể dựng lại chính xác khi Gold khớp nguồn, nhưng **không** dựng được ở S1. Vì vậy
`fetch()` trong `platform/retrieval` trả thêm giá trị xếp hạng của từng thực thể. Đây là thay đổi duy nhất trong `platform/`: chỉ thêm
dữ liệu trả về, không đổi thứ hạng.

---

## D. Giả thuyết, viết trước khi đo

H1 đến H8 của ADR 0011 được kiểm lại nguyên văn trên `jobmarket`. Thêm:

| | Giả thuyết | Bị bác bỏ khi |
|---|---|---|
| **H9** | Ở S2, `rrf_narrow` có stale-hit@10 bằng 0 trên `jobmarket`, bằng `freshness_weighted` | một trong hai khác 0 |
| **H10** | Ở S7, `freshness_weighted` có ít kết quả sai nội dung hơn `rrf_narrow`, trên cả hai domain | không ít hơn ở một domain |
| **H11** | Ở S8, `rrf` có stale-hit lớn hơn 0; `freshness_weighted` bằng 0 dù không build lại Gold | một trong hai vế sai |
| **H12** | Ở S9, `freshness_weighted` có stale-hit bằng 0 và vẫn trả đủ 10 kết quả cho mọi truy vấn | có stale hit hoặc thiếu kết quả |

Trên `ecommerce`, H9 đã thấy trong số thăm dò của finding 30, và phần S7 của H10 cũng vậy. Hai giả thuyết này chỉ là dự đoán thật với `jobmarket`.

H11 có thể sai vì một lý do cụ thể: không có dòng nào đổi, nên việc loại tin dựa hoàn toàn vào điều kiện watermark
`sql.proof >= ann.proof`. Nếu registry chưa có watermark của Gold, tin hết hạn sẽ là `unchecked` và không bị loại.

---

## E. Thứ tự làm và nghiệm thu

1. **Tách adapter, chưa đổi hành vi.** Tính lại báo cáo `ecommerce` từ pool đã ghi: nội dung phải giống hệt bản đang có. Đã thử
   trên code hiện tại ngày 2026-12-25: giống hệt, trừ ký tự xuống dòng. Phép thử này chỉ phủ phần chấm điểm, nên phần tạo thay đổi cần
   một lượt `e4 --quick` thật.
2. **`rrf_narrow` và trường điểm SQL.** Các cột cũ của báo cáo không đổi.
3. **Bộ sinh và nạp `jobmarket`.** Có unit test: cùng seed cho cùng file, khoá ngoại đúng, đủ số ca khó. Sau khi nạp, Silver khớp nguồn
   và các dòng thừa đã bị xoá.
4. **Sửa `test-domain`.** Demo cũ giả định tin số 1 luôn đứng đầu; bản mới đóng đúng tin mà index đang xếp đầu.
5. **Chạy thử `--quick` trên `jobmarket`,** sau đó chạy đủ 3 lượt trên **cả hai** domain bằng cùng một phiên bản code.
6. **Ghi kết quả** vào mục F, STATUS, BUILD-LOG và CHANGES-FROM-GR1, kể cả giả thuyết bị bác bỏ.

Trước khi commit: `check-abstraction` và toàn bộ unit test pass.

**Để người làm tự quyết:** từ vựng cụ thể, tên hàm của adapter, thời gian chờ của S8 (đủ dài để build Gold và refresh index xong).

---

## F. Kết quả (đo 2026-12-26)

Báo cáo đầy đủ: [jobmarket](../../experiments/results/e4_evidence_report_jobmarket.md),
[ecommerce](../../experiments/results/e4_evidence_report.md). Mỗi domain 40 truy vấn × 3 lượt, trên commit `72d2e1e`. Ledger ghi
`72d2e1e-dirty` vì `mosaic.py` có ba dòng comment được rút ngắn trước khi đo; code chạy không khác.

| Domain | Run | Số kịch bản × lượt | Thời gian |
|---|---|---:|---:|
| `jobmarket` | `fe3ca85590` | 36, đủ 40 truy vấn mỗi pool | 3.217 giây |
| `ecommerce` | `7fe6a36ab7` | 30, đủ 40 truy vấn mỗi pool | 1.838 giây |

Sau khi đo: dữ liệu `jobmarket` giống hệt trước khi đo. Ở `ecommerce`, tên, mô tả và nhóm của 1.000/1.000 sản phẩm đúng như seed;
giá và tồn kho chỉ đổi do tải S5. `reconcile` khớp 12/12 bảng.

### F1. Giả thuyết

| | `ecommerce` | `jobmarket` | Số đo chính (`ecommerce` / `jobmarket`) |
|---|---|---|---|
| H1 | đúng | đúng | 960/960 thứ hạng lúc yên bằng RRF, ở mỗi domain |
| H2 | đúng | đúng | `freshness_weighted` 0 ở mọi tuổi; hai công thức cũ tới 0,121 / 0,120 |
| H3 | đúng | đúng | Gold chưa biết: bằng RRF, 0,114 / 0,149 |
| H4 | đúng | đúng | `v2` mất 0,008 / 0,009 nDCG khi chỉ đổi giá hoặc lương |
| H5 | đúng | đúng | 0 câu lệnh tới nguồn; post-filter 40 |
| H6 | đúng | đúng | sai nội dung@10: RRF 0,099 / 0,161; `freshness_weighted` 0,019 / 0,067 |
| H7 | đúng | đúng | sửa nhẹ làm mất 0,023 / 0,059 nDCG |
| H8 | **sai** | **sai** | embed lại lúc truy vấn thua mức phạt ở S7: −0,007 / −0,004 |
| H9 | đúng | đúng | S2: `rrf_narrow` 0, `freshness_weighted` 0 |
| H10 | đúng | đúng | sai nội dung@10: `freshness_weighted` 0,019 / 0,067; `rrf_narrow` 0,114 / 0,116 |
| H11 | không áp dụng | đúng | S8: RRF 0,110; `freshness_weighted` 0 dù không build lại Gold |
| H12 | không áp dụng | đúng | S9: stale-hit 0, luôn đủ 10 kết quả; mỗi lượt đóng 617 tin |

**Mười giả thuyết chạy được ở cả hai domain cho cùng kết luận,** kể cả giả thuyết sai. Công thức và phần chấm điểm là một; hai domain
chỉ khác adapter, truy vấn và nhãn.

### F2. `rrf_narrow` hơn `freshness_weighted` về độ liên quan

nDCG theo nhãn (đúng nhóm và còn hiệu lực):

| | RRF | `freshness_weighted` | `rrf_narrow` | `rrf_narrow` trừ `freshness_weighted` |
|---|---:|---:|---:|---|
| `ecommerce`, S2 | 0,360 | 0,386 | **0,691** | +0,305 [0,236; 0,369] |
| `jobmarket`, S2 | 0,475 | 0,535 | **0,944** | +0,409 [0,362; 0,454] |
| `jobmarket`, S8 | 0,470 | 0,530 | **0,946** | +0,416 [0,371; 0,461] |
| `jobmarket`, S9 | 0,455 | 0,502 | **0,951** | +0,450 [0,400; 0,499] |
| `ecommerce`, S7 | 0,360 | 0,385 | **0,609** | |
| `jobmarket`, S7 | 0,446 | 0,504 | **0,813** | |

*(Khoảng tin cậy 95%, bootstrap theo truy vấn, tính lại từ pool đã ghi. So sánh này không có trong giả thuyết viết trước, nên là
quan sát thêm, không phải kiểm định.)*

Lý do: kênh SQL xếp **toàn bộ** thực thể theo tồn kho hoặc `priority`, không liên quan tới câu hỏi. RRF rộng vì vậy đưa nhiều kết quả
lạc đề vào top 10. Thu hẹp kênh SQL trong kết quả của index loại bỏ phần đó.

- Khi chỉ có **thông tin nhanh** đổi (hết hàng, đóng tin, hết hạn), thu hẹp đã đủ để loại kết quả lỗi thời.
- Khi **văn bản** đổi, chỉ `freshness_weighted` giảm mạnh số kết quả sai nội dung (H10).
- Hai cách sửa hai lỗi khác nhau. Kết hợp chúng là hướng tiếp theo hợp lý (FR-FUS-10), **chưa đo chính thức**; mới có số
  thăm dò trên `ecommerce`. Thiết kế: [ADR 0013](0013-narrowed-evidence-fusion.md).

### F3. Chi phí

p50 `ecommerce` / `jobmarket`: RRF 59 / 74 ms, post-filter 93 / 118 ms, `freshness_weighted` 96 / 115 ms. Fusion **không nhanh hơn**
post-filter; lợi thế là không đọc nguồn.

Mức phạt khi văn bản đổi chỉ có lợi trung bình nếu hơn 54% / 61% lần sửa văn bản là thay hẳn nội dung.

### F4. Không được suy ra từ các số này

- **H9 và vế "đủ 10 kết quả" của H12 gần như chắc đúng do thiết kế**, không phải bằng chứng mạnh. Với k = 60 và `depth` 50, thực thể
  có ở cả hai kênh luôn đứng trên thực thể chỉ có ở một kênh.
- **`jobmarket` chưa thử thách được phần tìm kiếm ngữ nghĩa.** Nhóm truy vấn khó đạt điểm bằng hoặc cao hơn nhóm thường (S0,
  `rrf_narrow`: thường 0,914; gây nhầm 1,000; khác từ 0,986; gần trùng 1,000). Chỉ dùng index đã đạt 0,95 đến 0,99. Truy vấn được
  giữ nguyên, không sửa sau khi thấy số.
- **nDCG (oracle) của `rrf_narrow` không so được với các policy khác**, vì oracle là RRF rộng.
- **`v1` và `gr1_eq52` ở `jobmarket` bị kéo lệch bởi lượt 0.** Lượt đo bắt đầu 13 giây sau khi Connect khởi động, nên watermark đầu
  tiên còn cũ 17,5 giờ dù dữ liệu không đổi. Hai công thức này dùng tuổi tuyệt đối, nên bỏ gần hết kênh index. Ở S0, `v1` có nDCG 0,508 trong lượt
  0 và 1,000 trong hai lượt sau. `freshness_weighted`, RRF và `rrf_narrow` không bị ảnh hưởng. H2 vẫn đúng: ở lượt 1 và 2, `gr1_eq52`
  vẫn có stale-hit 0,107 ở S2.
- **Số S8 của `v1` và `gr1_eq52` phụ thuộc thời gian chờ** (`EXPIRY_LEAD`, 240 giây).
- Dữ liệu tổng hợp, một máy, điểm SQL chưa có ý nghĩa với người dùng.

### F5. Khác với thiết kế, và việc để lại

- `EXPIRY_LEAD` là 240 giây; build Gold và refresh index mất khoảng 100 giây.
- Bảng gần trùng gộp S2, S8 và S9, vì riêng S2 có quá ít ca. Kết quả: 221 ca, `freshness_weighted` loại đúng 100% tin đã mất hiệu lực, nhưng chỉ
  giữ tin còn mở trong top 10 ở 24% số ca (`rrf_narrow` 44%).
- E4 ghi giá trị gốc ra đĩa trước khi sửa nguồn, nên lượt bị tắt cứng được khôi phục ở lần chạy sau. Đã thử kill thật trên cả hai domain.
- Adapter hiện yêu cầu khoá số nguyên và quan hệ điều kiện nằm trong PostgreSQL. Domain không thoả sẽ phải sửa `experiments/`.
- Chưa làm: E4 chờ watermark mới trước lượt 0; ghi tốc độ thật của S5 và phiên bản corpus vào ledger; đưa quy mô S9 vào báo cáo;
  `mismatch_sql` của `ecommerce` chưa bắt dòng thiếu.
