# ADR 0013 — Kết hợp thu hẹp ứng viên với bằng chứng độ tươi

*(Narrowed candidates + evidence-based fusion: kênh SQL chỉ xếp trong kết quả của index, rồi Gold xác nhận hoặc bác bỏ từng kết quả)*

**Status:** **Đã duyệt 2026-12-27, đã đo. K1–K3 đúng, K4 không đạt trên `ecommerce`: báo cáo như một đánh đổi, chưa đưa vào nền tảng (mục F)** · **Date:** 2026-12-26 · **Relates to:**
[ADR 0011](0011-evidence-based-fusion.md) (công thức), [ADR 0012](0012-multi-domain-e4.md) (E4 hai domain); đặc tả v1.2 mục 2.9,
FR-FUS-10, FR-EXP-07.

> **Mục D (giả thuyết) được viết trước khi tính.** Sau khi duyệt không sửa mục D. Kết quả ghi vào mục F.

---

## Bối cảnh

E4 ngày 2026-12-26 cho hai cách sửa, mỗi cách mạnh ở một chỗ (`ecommerce` / `jobmarket`):

| | `freshness_weighted` | `rrf_narrow` |
|---|---:|---:|
| S2, nDCG theo nhãn | 0,386 / 0,535 | **0,691 / 0,944** |
| S7, sai nội dung@10 | **0,019 / 0,067** | 0,114 / 0,116 |

### Có cần đo bản kết hợp không?

**Cần**, vì ba lý do:

1. **Báo cáo hiện thiếu một câu trả lời.** Nếu chỉ có hai cột trên, câu hỏi đầu tiên của hội đồng sẽ là "sao không dùng cả hai?".
2. **Đóng góp N2 phụ thuộc vào nó.** Khi đã thu hẹp, bằng chứng độ tươi chỉ còn giá trị nếu vẫn giảm được lỗi do văn bản đổi.
3. **Rẻ.** FR-FUS-10 đã nằm trong phạm vi. Công thức không đổi, và pool đã ghi có đủ dữ liệu cho bước đầu.

**Không cần** chạy lại toàn bộ E4 (khoảng 85 phút). Chỉ S0, S6 và S7 cần dữ liệu mới (mục C2).

### Đã biết trước những gì

- Trên `ecommerce`, số thăm dò ngày 2026-12-25 cho bản kết hợp: sai nội dung@10 bằng 0 ở S7. Trên `jobmarket` chưa ai tính.
- Kết quả của từng thành phần đã biết trên cả hai domain. Vì vậy tính trên pool cũ chỉ là **bước thăm dò**, không phải kiểm định.

---

## A. Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| **A1. Thu hẹp kênh SQL, giữ nguyên `fuse()`** (đề xuất) | Không thêm tham số; công thức ADR 0011 vẫn đóng băng; so sánh sạch vì chỉ đổi đầu vào | Thực thể chưa có trong index không vào được kết quả |
| A2. Thu hẹp, rồi loại hẳn mọi kết quả có văn bản đổi | Đơn giản nhất, sai nội dung bằng 0 | Sửa một lỗi chính tả cũng làm mất kết quả |
| A3. Thu hẹp, rồi embed lại lúc truy vấn | Có thể phân biệt sửa nhẹ với viết lại | Thêm chi phí, cần guard PII; H8 đã sai nên chưa hiểu rõ. Đã nằm ở backlog FB2 |

---

## B. Quyết định đề xuất

### M9-B1. Chỉ đổi đầu vào của kênh SQL

Policy mới, tên trong E4 là `fw_narrow`:

1. Lấy 50 kết quả gần nhất từ index, như hiện tại.
2. Kênh SQL xếp hạng **chỉ những kết quả đó** mà Gold còn coi là hợp lệ.
3. Đưa vào `fuse()` với `freshness_weighted`, không sửa dòng nào trong `fusion.py`.

| Policy | Kênh SQL xếp trong | Dùng bằng chứng từ Gold |
|---|---|---|
| `rrf` | cả catalog | không |
| `freshness_weighted` | cả catalog | có |
| `rrf_narrow` | kết quả của index | chỉ để lọc kênh SQL |
| **`fw_narrow`** | kết quả của index | có |

Bốn dòng này là một phép so 2 × 2, nên tách được tác dụng của từng phần.

### M9-B2. Kích thước tập N = `depth` = 50, không chọn theo điểm

Báo cáo có bảng độ nhạy N = 10, 20, 30, 50, nhưng **không dùng nó để chọn N**. Điểm SQL (tồn kho, `priority`) không liên quan tới câu hỏi, nên nDCG
theo nhãn nhiều khả năng ưu tiên N nhỏ, tức là gần như bỏ kênh SQL. Chọn N theo thước đo này chỉ có nghĩa sau khi có điểm SQL tốt hơn (FB4).

### M9-B3. Khi áp dụng vào nền tảng

Chỉ làm khi đạt quy tắc ở D3. `retrieval.yaml` thêm một khoá tuỳ chọn; không khai báo thì giữ hành vi hiện tại:

```yaml
fusion: {depth: 50, rrf_k: 60, decay: exponential, candidates: index}   # mặc định: catalog
```

Khoá này không chứa từ vựng domain, nên `check-abstraction` không bị ảnh hưởng.

---

## C. Cách đo

### C1. Bước thăm dò: tính trên pool đã ghi

Thêm `fw_narrow` vào `e4 --analyze`, tính lại hai run `fe3ca85590` và `7fe6a36ab7`. Không cần bật stack. Bước này dùng để bắt lỗi code
và mô tả S0–S9. **Không** kết luận K1–K4 từ đây.

### C2. Bước xác nhận: truy vấn mới

- **40 truy vấn mới cho mỗi domain,** viết và chốt trước khi chạy, lưu ở `domains/<domain>/e4/queries_confirm.json`. Cùng cơ cấu nhãn và `kind` với
  tập cũ, không trùng câu. Chỉ kiểm tra nhãn có tồn tại, không xem điểm trước.
- Seed mới `20261227`, 3 lượt, `--only text` (S0, S6, S7). `ecommerce` từng mất khoảng 13 phút; `jobmarket` chưa đo riêng.
- Đợi watermark mới trước lượt 0 (STATUS finding 31).
- Hai domain chạy trên cùng một commit sạch.

Các kịch bản còn lại không cần dữ liệu mới, vì ở đó kết quả suy ra được từ công thức (mục D2).

### C3. Thước đo

- **Sai nội dung@10** và **nDCG theo nhãn**, như ADR 0012.
- **nDCG so với oracle hẹp** *(mới)*: thứ tự tham chiếu là `rrf_narrow` trên pool ghi lại **sau khi** refresh index. Oracle cũ là RRF rộng nên không công bằng
  với hai policy hẹp.
- Khoảng tin cậy 95%, bootstrap theo truy vấn, trên **hiệu số từng cặp** giữa hai policy.
- **Số kết quả trả về,** để bắt lỗi "ít sai vì trả về ít".

---

## D. Giả thuyết, viết trước khi tính

### D1. Giả thuyết kiểm định, trên truy vấn mới

| | Giả thuyết | Bị bác bỏ khi |
|---|---|---|
| **K1** | S7: `fw_narrow` có ít kết quả sai nội dung hơn `rrf_narrow` | khoảng tin cậy của hiệu số chạm 0, ở một trong hai domain |
| **K2** | S7: `fw_narrow` có nDCG theo nhãn cao hơn cả `rrf_narrow` và `freshness_weighted` | khoảng tin cậy của một trong hai hiệu số chạm 0, ở một trong hai domain |
| **K3** *(bất lợi)* | S6: `fw_narrow` có nDCG so với oracle hẹp **thấp hơn** `rrf_narrow` | khoảng tin cậy chạm 0 ở một trong hai domain |
| **K4** | S6: `fw_narrow` mất không quá 0,02 nDCG theo nhãn so với `rrf_narrow` | cận dưới của hiệu số dưới −0,02, ở một trong hai domain |

**Vì sao K3 có thể nặng hơn trước.** Trong tập hẹp, hầu hết ứng viên có điểm từ cả hai kênh, nên điểm rất sát nhau. Mức φ đưa một kết quả từ
hạng 1 xuống ngang hạng 50 của index, đủ để đẩy nó khỏi top 10 trong phần lớn trường hợp. Một lỗi chính tả vì vậy có thể gần như loại một kết quả tốt.

**Vì sao K4 vẫn có thể đúng.** Kết quả bị đẩy ra thường được thay bằng một kết quả khác cùng nhóm. Nhãn theo nhóm không thấy mất mát này, nên phải đọc
K4 cùng với K3.

### D2. Tính chất suy ra từ công thức, kiểm bằng unit test

Những điều sau đúng do cách xây dựng, nên **không** được trình bày như bằng chứng thực nghiệm:

- Không có gì đổi, hoặc chỉ đổi giá hay lương (S0, S3): `fw_narrow` cho đúng danh sách của `rrf_narrow`.
- Gold đã biết và còn ít nhất 10 kết quả hợp lệ trong 50 (S2, S8, S9): hai policy cho cùng top 10, không có stale hit.
- Còn **dưới 10** kết quả hợp lệ: `rrf_narrow` lấp chỗ trống bằng kết quả lỗi thời; `fw_narrow` trả về ít hơn 10. Đây là chỗ duy nhất
  bằng chứng về thông tin nhanh còn tạo khác biệt sau khi đã thu hẹp.
- Gold chưa biết (S1): `fw_narrow` không tốt hơn `rrf_narrow`.
- Thực thể chưa có trong index (S4) không bao giờ xuất hiện, trong khi RRF rộng có thể đưa nó vào qua kênh SQL.

### D3. Quy tắc quyết định, chốt trước

| Kết quả | Quyết định |
|---|---|
| K1, K2, K4 đúng | Đưa `fw_narrow` vào nền tảng và dùng làm cấu hình đề xuất trong báo cáo |
| K1 đúng, K2 hoặc K4 sai | Báo cáo như một đánh đổi: ít sai nội dung hơn, kém liên quan hơn. Chưa đưa vào nền tảng |
| K1 sai | Đề xuất `rrf_narrow`; báo cáo rằng bằng chứng về văn bản không thêm giá trị sau khi thu hẹp |

K3 không chặn quyết định. Nếu đúng, nó là lý do để làm FB2 (embed lại lúc truy vấn).

---

## E. Thứ tự làm và phạm vi

1. Unit test cho các tính chất ở D2, rồi thêm `fw_narrow` và oracle hẹp vào `experiments/e4_analyze.py`.
2. Bước thăm dò (C1). Các cột cũ của báo cáo không được đổi.
3. Viết và chốt 80 truy vấn mới; thêm lựa chọn tập truy vấn cho `e4`; chờ watermark trước lượt 0.
4. Commit, rồi chạy bước xác nhận (C2) lần lượt trên hai domain.
5. Ghi mục F, kể cả giả thuyết bị bác bỏ, và áp dụng D3. Nếu đưa vào nền tảng: đo thêm chi phí mỗi truy vấn và số câu lệnh tới nguồn.

**Không làm trong ADR này:** k-means và corpus chỉ có mô tả (phần còn lại của E5, FR-EXP-07), đổi φ, α, β, điểm SQL mới, N4.

**Giới hạn đã biết:** vẫn là dữ liệu tổng hợp với nhóm dễ tách, S6 và S7 là hai cực của việc sửa văn bản, và truy vấn mới do cùng một người soạn với tập cũ.

---

## F. Kết quả

**Quyết định theo D3 (2026-12-28): chưa đưa `fw_narrow` vào nền tảng.** K1, K2, K3 đúng trên cả hai domain. K4 không đạt trên `ecommerce`.

Đo ngày 2026-12-27, 40 truy vấn mới × 3 lượt mỗi domain, seed `20261227`, cùng commit sạch `841b925`: run `883292bee0` (`ecommerce`, 792 giây) và
`e89ae41889` (`jobmarket`, 795 giây). Mỗi domain chỉ có một lượt xác nhận hoàn tất. Watermark ở dưới 0,16 SLA trước lượt 0. Số đầy đủ:
[e4_confirm_report.md](../../experiments/results/e4_confirm_report.md).

| | Hiệu số, `ecommerce` | Hiệu số, `jobmarket` | Kết luận |
|---|---:|---:|---|
| **K1** sai nội dung@10, S7 | −0,135 [−0,152; −0,118] | −0,108 [−0,123; −0,094] | đúng |
| **K2** nDCG nhãn, S7, trừ `rrf_narrow` | +0,081 [0,068; 0,095] | +0,117 [0,100; 0,134] | đúng |
| **K2** nDCG nhãn, S7, trừ `freshness_weighted` | +0,287 [0,223; 0,347] | +0,411 [0,369; 0,451] | đúng |
| **K3** nDCG oracle hẹp, S6 *(bất lợi)* | −0,079 [−0,095; −0,063] | −0,068 [−0,083; −0,054] | đúng |
| **K4** nDCG nhãn, S6, cận dưới ≥ −0,02 | −0,005 [**−0,023**; 0,012] | +0,002 [−0,005; 0,009] | **không đạt** |

### Đọc kết quả

- **Khi văn bản bị thay hẳn (S7), bản kết hợp tốt nhất trên cả hai domain:** sai nội dung@10 bằng 0, và nDCG theo nhãn cao nhất trong bốn policy.
- **K4 không đạt không có nghĩa là đã chứng minh `fw_narrow` kém liên quan hơn.** Khoảng tin cậy chứa 0; nó chỉ chưa đủ hẹp để loại trừ mức mất
  hơn 0,02. Trên `ecommerce`, 20 truy vấn kém đi, 14 tốt lên, 6 không đổi (mô tả sau khi đo, không dùng để kết luận).
- **K3 là cái giá đã đo được:** một câu thêm vào vô hại vẫn làm đổi thứ tự kết quả. `content_hash` chỉ biết văn bản *có* đổi, không biết đổi *nhiều hay ít*.
- **Với N = 10, `fw_narrow` không giảm lỗi nào** (0,156 và 0,139, bằng `rrf_narrow`): chỉ có 10 ứng viên cho 10 chỗ thì không có gì để thay vào.

### Không làm gì tiếp với kết quả này

Không nới ngưỡng 0,02, không đo thêm truy vấn cho tới khi đạt, không chọn lại N theo bảng độ nhạy. Muốn xét lại thì cần cơ chế mới, viết giả thuyết mới
trước khi đo. Ứng viên hợp lý nhất là FB2 (embed lại lúc truy vấn), vì nó nhắm đúng vào K3.
