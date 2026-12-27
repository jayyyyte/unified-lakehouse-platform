# Thiết kế kỹ thuật: demo web của MOSAIC

**Trạng thái:** đã duyệt 2026-12-28 (cách A) · **Ngày:** 2026-12-28 · **Giao diện gốc:** `mosaic-prototype.zip` (xuất từ Claude Design)

## 1. Mục đích

Một trang web cho thấy lỗi mà MOSAIC sửa, trên dữ liệu thật: đổi một sản phẩm ở nguồn, theo dõi thay đổi đi qua từng tầng, và so ba cách tìm kiếm cạnh nhau.

**Người xem:** tác giả, giảng viên, và người dùng mục tiêu không biết về lakehouse. Ưu tiên: tìm kiếm tự do, và lời giải thích ngay trên màn hình.

**Đạt khi:** một người chưa biết dự án đi hết tour và nói lại được "index cũ nên trả lời sai, MOSAIC đối chiếu với dữ liệu mới hơn nên biết".

**Thất bại, dù chạy được, nếu:**

- màn hình báo một tầng "đã biết" khi hệ thống chưa thật sự biết;
- demo làm người xem tin rằng MOSAIC biết trước cả Gold;
- dữ liệu nguồn không được trả lại như cũ sau khi demo.

**Không làm:** đăng nhập và phân quyền, đưa lên Internet, bản điện thoại, sửa `platform/`, OPA, lịch refresh tự động, nhiều người thao tác cùng lúc.

## 2. Cột MOSAIC dùng cấu hình nào (đã chọn: A)

Cấu hình mặc định của nền tảng xếp kênh SQL theo tồn kho trên **toàn catalog**. Chạy thật ngày 2026-12-28, câu "waterproof hiking backpack", top 10 của
`freshness_weighted` chỉ có 4 balo. Còn lại gồm túi ngủ, gậy leo núi, đèn ngủ, lược chải lông thú, máy tiệt trùng bình sữa và loa.

| Cách | Người xem thấy | Đánh đổi |
|---|---|---|
| **A. Thu hẹp ứng viên cho cả RRF và MOSAIC** (đề xuất) | Cả ba cột gần như luôn đúng chủ đề. Khác biệt còn lại là ai phát hiện dữ liệu cũ | Dùng `rrf_narrow` và `fw_narrow`, chưa phải mặc định của nền tảng. Phải ghi rõ trên màn hình |
| B. Mặc định của nền tảng | Kết quả lạc đề ở cả RRF và MOSAIC | Khớp nền tảng, nhưng người xem chỉ nhớ "sao tìm balo ra đèn ngủ" |
| C. Cho chọn giữa hai cấu hình | Đủ cả hai | Thêm một khái niệm khó cho người không chuyên |

Thử cùng ngày trên tám câu mẫu của giao diện, lúc dữ liệu chưa đổi, số kết quả đúng nhóm trong top 5 cộng lại:

| Semantic | RRF thu hẹp (A) | RRF mặc định (B) |
|---:|---:|---:|
| 40/40 | 37/40 | 18/40 |

Ba kết quả lệch của A là nhóm lân cận: ghế ăn trẻ em, địu em bé, túi ngủ. Đây là phép thử nhỏ để chọn cách hiển thị, không phải kết quả thí nghiệm. Giữ
N = 50 như ADR 0013, dù N = 20 cho 40/40, để màn hình khớp với cấu hình đã đo.

**Chọn A có trái ADR 0013 không?** Không. D3 cấm đưa `fw_narrow` vào nền tảng. Ở đây demo tự ghép trong `services/`, gọi `fuse()` có sẵn, còn
`platform/` và `retrieval.yaml` giữ nguyên. Đổi lại, màn "Under the hood" có hai câu cố định:

> *Both fused columns rank only the index results that Gold still lists as available. This is an experimental setup, not the platform default.*
>
> *Known cost: a harmless text edit also lowers a result, because MOSAIC sees that the text changed, not how much.*

## 3. Kiến trúc

```text
Browser ──► mosaic.py demo  (máy host, 127.0.0.1:8500, chỉ thư viện chuẩn)
              ├─ file tĩnh: giao diện
              ├─ tìm kiếm ──► container api: POST /compare   (encoder, pgvector, Trino, fuse)
              ├─ độ tươi  ──► container api: GET /datasets, POST /collect
              ├─ tên, giá, trạng thái sống ──► Trino
              └─ đổi nguồn, build Gold, refresh index ──► adapter và lệnh E4 đang dùng
```

| Cách đã cân nhắc | Vì sao chọn hoặc bỏ |
|---|---|
| **Server trên host và container `api`** (chọn) | Host đã chạy được `dbt` và `embed refresh`; container đã có model. Không cấp thêm quyền cho ai |
| Đặt hết trong container `api` | Phải đưa Docker socket vào container, tức là cho một dịch vụ web quyền điều khiển cả máy |
| Trang chạy hoàn toàn bằng dữ liệu mẫu | Không chứng minh được gì. Giữ lại làm phương án dự phòng (mục 7) |

### File

| File | Việc |
|---|---|
| `services/demo/server.py` *(mới)* | HTTP, công việc nền, đổi và trả lại dữ liệu |
| `services/demo/static/` *(mới)* | `index.html`, `app.js`, `render.js`, `styles.css`, `fonts/` từ prototype; `adapter.js` viết lại; bản cũ giữ thành `adapter.sample.js` |
| `services/api/compare.py` *(mới)* và route `/compare` | Ba danh sách từ **một** lần đọc |
| `domains/<domain>/demo.json` *(mới)* | Mọi thứ riêng của domain: tên hiển thị, câu mẫu, nhãn nút, câu SQL lấy thông tin cho thẻ |
| `experiments/source_lock.py` *(mới)* | Khoá "chỉ một bên được đổi nguồn", dùng chung cho demo, E4 và `test-domain` |
| `mosaic.py` | Lệnh `demo [--sample] [--port 8500]` |

`demo.json` giữ đúng nguyên tắc "thêm domain chỉ đụng `domains/`": server và giao diện không chứa tên bảng nào.

## 4. API cho trình duyệt

Giữ năm hàm của prototype để `app.js` gần như không đổi.

| Hàm trong `adapter.js` | Gọi | Trả về |
|---|---|---|
| `getFreshness()` | `GET /demo/state` | công việc đang chạy, thay đổi gần nhất, sáu tầng, bảng dataset |
| `search(domain, text)` | `POST /demo/search` | cả ba cột cùng lúc (prototype gọi ba lần) |
| `changeEntity(domain, id, action)` | `POST /demo/change` | `sellout` hoặc `content` |
| `runUpdate(domain, stage)` | `POST /demo/update` | nhận việc rồi trả ngay; tiến độ đọc qua `/demo/state` |
| `reset()` | `POST /demo/reset` | như trên |

### 4.1 Tìm kiếm

`/compare` gọi `fetch(spec, text, "freshness_weighted")` **một lần**, rồi tính ba danh sách từ cùng dữ liệu đó:

- **Semantic:** thứ tự của index, giữ nguyên.
- **RRF:** `fuse(policy="rrf")`, kênh SQL thu hẹp trong 50 kết quả của index.
- **MOSAIC:** `fuse(policy="freshness_weighted")`, cùng hai kênh đó.

Nhờ vậy ba cột không bao giờ khác nhau chỉ vì đọc ở ba thời điểm. Trọng số, thứ hạng và điểm trong khung "Why?" là số `fuse()` trả về. Với `depth` 50 và
`rrf_k` 60, văn bản đã đổi có trọng số 0,555, không phải 0,25 như dữ liệu mẫu.

Server thêm tên, giá và trạng thái từ ba nơi, rồi mới trả về:

| | Lấy từ |
|---|---|
| **live** | bảng nguồn, đọc qua Trino ngay lúc tìm |
| **gold** | bảng Gold của domain |
| **index** | bản sao văn bản Gold, chụp ngay sau mỗi lần refresh index (index chỉ lưu vector và hash, không lưu chữ) |

### 4.2 Khi nào một kết quả bị coi là sai

So với **nguồn sống**, không so với MOSAIC:

- `soldout`: nguồn nói không còn hợp lệ.
- `content`: nhãn nhóm ở nguồn khác nhãn lúc index được dựng. Tìm kiếm tự do không có đáp án sẵn, nên demo **không** chấm "đúng chủ đề". Chip mặc định
  vì vậy đổi từ "Correct" thành "Up to date".

"Removed or demoted" liệt kê kết quả nằm trong top 5 của Semantic hoặc RRF, không còn trong top 5 của MOSAIC, và có bằng chứng `refuted` hoặc `changed`.

### 4.3 Đổi dữ liệu

Dùng `Adapter` của E4, đã được kiểm chứng: `invalidate([id])` cho "Sell out"/"Close job", `rewrite([id])` cho "Change content". `rewrite` **tráo** nội dung
với một thực thể thuộc nhóm khác, nên màn hình nói đúng như vậy: *"Its text was swapped with …"*.

Server chỉ nhận mã số nguyên có trong Gold và hai hành động trên. Không chuỗi nào từ trình duyệt đi vào câu lệnh ghi hay dòng lệnh.

### 4.4 Cập nhật

Mỗi lúc chỉ chạy một công việc; yêu cầu thứ hai nhận 409. Các bước hiển thị là các bước thật:

| Việc | Bước | Ước lượng, suy từ log E4 |
|---|---|---:|
| **Update Gold** | chờ Bronze nhận thay đổi → build Silver và Gold rồi đối chiếu với nguồn (lệnh `dbt` tự ghi độ tươi) | 35–50 giây |
| **Update index** | dựng index mới từ Gold (gồm kiểm tra PII) → chụp lại văn bản | 20–30 giây |
| **Reset** | trả dữ liệu nguồn → hai việc trên | 60–80 giây |

Khi Gold vẫn lệch nguồn sau bốn lần thử, công việc báo lỗi và tầng Gold **không** chuyển sang "đã biết".

### 4.5 Hành trình dữ liệu

| Tầng | Chuyển sang "Knows" khi |
|---|---|
| Source | câu `UPDATE` đã trả về |
| Kafka, Bronze | tìm thấy sự kiện của thay đổi đó trong bảng Bronze. Bronze chỉ đọc từ Kafka, nên có ở Bronze nghĩa là đã qua Kafka; hai tầng sáng cùng lúc |
| Silver, Gold | build xong **và** đối chiếu với nguồn không còn dòng lệch |
| Semantic index | refresh xong sau khi Gold đã biết |

Không tầng nào sáng theo đồng hồ như prototype. Tuổi của Gold và index lấy từ `complete_through` trong Freshness Registry. Khi demo chạy, cứ 30 giây nó lấy mẫu lại độ tươi của
Bronze, vì registry chỉ tiến khi có collector chạy.

## 5. An toàn dữ liệu

- **Khôi phục:** giá trị gốc được ghi xuống `e4_undo_<domain>.jsonl` *trước* thay đổi đầu tiên, như E4. Tắt demo bằng Ctrl+C sẽ trả lại nguồn; nếu bị kill,
  lần chạy sau tự khôi phục.
- **Không chạy cùng E4:** cả hai giữ cùng một cổng loopback làm khoá. Bên đến sau dừng và nói lý do. Khoá tự mất khi tiến trình chết.
- **Chỉ trên máy này:** bind `127.0.0.1`, kiểm tra `Host` và `Origin`, chỉ nhận JSON. Chữ từ dữ liệu được chèn dạng văn bản, không phải HTML.

## 6. Khởi động

`python mosaic.py demo` làm lần lượt: kiểm tra stack → bật container `api` → khôi phục nếu lần trước bị kill → refresh Gold và index cả hai domain →
chờ watermark dưới 1 SLA (hàm của E4) → chụp văn bản → mở cổng. Nếu stack chưa bật, lệnh dừng và chỉ ra `python mosaic.py up`.

Bước chuẩn bị đo được khoảng một phút mỗi domain khi stack đã ấm; ngay sau `up` sẽ lâu hơn. **Nên bật trước buổi trình bày.**

## 7. Dữ liệu mẫu

`python mosaic.py demo --sample` chạy nguyên prototype, không cần Docker. Đây là phương án dự phòng khi máy trình bày có vấn đề. Nhãn góc phải ghi
**"Sample data"** hoặc **"Live data"**. Demo thật **không** tự chuyển sang dữ liệu mẫu khi lỗi; nó báo mất kết nối.

## 8. Sửa nội dung trên giao diện

| Đang ghi | Sửa thành |
|---|---|
| "sales rank" | "stock rank" (Store), "priority rank" (Jobs) |
| Thẻ Evidence 9,9% và 1,9% | Số xác nhận của ADR 0013, đúng cấu hình đang hiển thị: Store 13,5% → 0%, Jobs 10,8% → 0%, 40 truy vấn mỗi domain, khi nội dung bị thay. Kèm câu về chi phí ở mục 2 |
| "22 sample products", "10 sample jobs" | 1,000 products, 2,000 job postings |
| "No results" | Chỉ hiện khi ô tìm trống. Index luôn trả về kết quả gần nhất, kể cả khi không có gì phù hợp; ghi rõ trong tooltip |
| "On the real system this can take minutes" | Bỏ, vì đây là hệ thống thật |
| Tour: reset giữa hai phần | Bỏ bước reset, chọn kết quả khác để đổi nội dung. Bớt khoảng một phút chờ |

Hàng "Source" trong bảng dataset được bỏ, vì registry không theo dõi nguồn. Trạng thái và số khác lấy nguyên từ registry.

## 9. Kiểm chứng

**Unit test, không cần stack:** `/compare` cho cùng thứ tự với `e4_analyze` trên cùng đầu vào; quy tắc `wrong`; quy tắc "Knows"; từ chối mã lạ, hành động lạ,
`Origin` lạ; công việc thứ hai nhận 409; hai `demo.json` đủ khoá.

**Chạy thật trên trình duyệt, cả hai domain:**

1. Đi hết tour. Sau "Sell out", cả ba cột phải sai cho tới khi Gold được cập nhật.
2. Sau "Update Gold", RRF và MOSAIC bỏ kết quả đó, Semantic vẫn giữ.
3. Đổi nội dung, "Update Gold": chỉ MOSAIC hạ kết quả đó. Nếu một câu mẫu không cho ra điều này thì ghi lại và đổi câu mẫu, không đổi công thức.
4. Kill server giữa chừng, chạy lại, rồi `python -m tools.lakehouse.reconcile` phải cho 0/0/0.
5. `check-abstraction` và toàn bộ unit test pass.

## 10. Thứ tự làm

1. `/compare` và test. 2. Server, công việc nền, khôi phục. 3. Nối giao diện, sửa nội dung. 4. Kiểm chứng thật, viết hướng dẫn trong RUNBOOK.

Nhánh mới `feat/demo-web`, tách sau khi nhánh ADR 0013 đã merge. `services/api/index.html` (console cũ) giữ nguyên.

## 11. Thay đổi so với bản được duyệt

- Cổng 8090 → **8500**: 8090 là cổng mặc định của Trino.
- Không sửa `refresh_gold`: hai bước build và đối chiếu được hiển thị chung một dòng, nên E4 không phải đổi hàm nào.
- Thêm `GET /datasets` và `POST /collect` vào container `api`, vì `/freshness` không nói dataset thuộc domain nào.
- Bỏ các trạng thái mở sẵn `?start=` của prototype: chúng chỉ phục vụ duyệt thiết kế.
