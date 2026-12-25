# ADR 0012 — E4 chạy trên nhiều domain, và bộ dữ liệu `jobmarket`

*(Multi-domain E4: cùng kịch bản, công thức và thước đo; mỗi domain chỉ khai báo cách tạo thay đổi ở nguồn của nó)*

**Status:** **Đã duyệt 2026-12-25. Chưa có code** · **Date:** 2026-12-25 · **Relates to:**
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

## F. Kết quả

*Chưa đo.*
