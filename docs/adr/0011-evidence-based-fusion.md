# ADR 0011 — Fusion theo bằng chứng, và thiết kế lại E4

*(Evidence-based fusion: kênh mới hơn được quyền bác bỏ kênh cũ hơn; độ cũ chỉ tính theo phần chênh lệch)*

**Status:** **Tạm duyệt 2026-12-23**, công thức có thể còn đổi (mục E) · **Date:** 2026-12-22 · **Relates to:** GR1 §5.3 (Eq. 5.1, 5.2);
[ADR 0006](0006-m4-embedding-pipeline.md) M4-A2; [ADR 0008](0008-m5-idle-source-watermark.md);
[REVIEW-2026-12-22](../REVIEW-2026-12-22.md) F1–F5. **Thay phần công thức freshness-weighted của**
[ADR 0010](0010-m6-retrieval-and-fusion.md).

> **Mục A và B được viết trước khi chạy phép đo mới.** Đây là chủ ý: ADR 0010 chọn ngưỡng sau khi đã xem kết quả trên
> chính tập thử. Lần này công thức, truy vấn, giả thuyết và cách kết luận được chốt trước. Mục C ghi kết quả sau.

---

## Context (bối cảnh)

Bản fusion ngày 2026-12-15 có bốn vấn đề (REVIEW-2026-12-22):

- **F1.** Trong SLA, hàm suy giảm luôn bằng 1, nên E4 chưa đo tác động của độ tươi.
- **F2.** Quá SLA, phép loại thực thể hết hiệu lực bị tắt, và kênh SQL bị phạt nặng hơn kênh ANN dù nó mới hơn.
- **F3.** Khi Gold chưa biết về thay đổi, fusion không khác gì RRF.
- **F4.** Lập luận "chỉ cần watermark" của ADR 0006 không khớp với bản hiện thực.

F2 có gốc ở chính Eq. 5.1. Công thức đó chia độ cũ của mỗi kênh cho SLA riêng:

$$ s_{\mathrm{sql}}=\frac{\mathrm{now}-C_{\mathrm{sql}}}{T_{\mathrm{sql}}},\qquad s_{\mathrm{ann}}=\frac{\mathrm{now}-C_{\mathrm{ann}}}{T_{\mathrm{ann}}} $$

Ví dụ hai kênh cùng được xác nhận một giờ trước. Với SLA 5 phút và 30 phút, ta có `s_sql = 12` và `s_ann = 2`. Hàm mũ cho
trọng số `e^-12` và `e^-2`: kênh SQL gần như biến mất, dù hai kênh cũ **như nhau**.

---

## A. Quyết định

### M6-A1. Kênh mới hơn được quyền bác bỏ kênh cũ hơn, bất kể SLA

**Quyết định.** Index được dựng từ Gold, nên Gold hiện tại luôn mới bằng hoặc mới hơn index. Với mỗi kết quả ANN, runner
hỏi Gold hiện tại nói gì về đúng thực thể đó, rồi xếp nó vào một trong bốn trạng thái:

| Trạng thái | Điều kiện | Trọng số ANN |
|---|---|---|
| `refuted` | Gold mới hơn index **và** thực thể không còn đủ điều kiện | 0 |
| `confirmed` | Gold mới hơn index và thực thể không đổi từ lúc refresh | β |
| `changed` | Thực thể đã đổi sau lúc refresh nhưng vẫn đủ điều kiện | β · max(φ, g(khoảng cách hai phiên bản / T_ann)) |
| `unchecked` | Không có bằng chứng dùng được | β · max(φ, g(độ tụt hậu của kênh / T_ann)) |

> *Dòng `changed` trong bảng này đã được thay ở [mục E](#e-sửa-đổi-2026-12-23-chỉ-phạt-khi-văn-bản-đổi): từ 2026-12-23,
> `changed` nghĩa là văn bản đã đổi, và trọng số cố định là β · φ.*

"Gold mới hơn index" nghĩa là `complete_through` của Gold ≥ của index, hoặc chính dòng đó có `_src_ts` lớn hơn
`refreshed_at`.

**Vì sao không gắn với SLA.** SLA trả lời câu hỏi *"dữ liệu này có đủ tươi để dùng không?"*. Fusion cần câu trả lời cho câu
hỏi khác: *"hai nguồn nói khác nhau thì tin ai?"*. Gold cũ 10 phút vẫn đáng tin hơn index cũ 6 tiếng.

**Hệ quả.** Một thực thể `confirmed` giữ nguyên trọng số dù index đã cũ bao lâu. Index cũ không có nghĩa là index sai; đây
là điều ADR 0006 M4-A1 đã nêu, và giờ được đưa vào công thức.

### M6-A2. Độ cũ tính theo phần chênh lệch, không theo đồng hồ

**Quyết định.** Khi phải dùng độ cũ mức kênh (trạng thái `unchecked`, và trọng số của kênh SQL):

$$ s_c=\frac{\max_j C_j - C_c}{T_c} $$

Kênh mới nhất luôn có `s = 0`. `now` không còn xuất hiện trong công thức xếp hạng.

**Vì sao.** Nhân mọi trọng số của RRF với cùng một số không làm đổi thứ tự. Vì vậy phần độ cũ mà hai kênh **cùng** chịu
không thể mang thông tin xếp hạng. Đưa nó vào chỉ sinh ra lỗi F2. Phần này vẫn quan trọng với người dùng, nên nó được
**báo cáo** trong kết quả (`ages`), thay vì âm thầm đổi thứ tự.

### M6-A3. Có mức sàn, nên dữ liệu cũ không bao giờ làm rỗng kết quả

**Quyết định.** Trọng số của một thực thể còn đủ điều kiện không xuống dưới

$$ \varphi=\frac{k+1}{k+\mathrm{depth}} $$

Với `k = 60`, `depth = 50` thì φ ≈ 0,555.

**Vì sao con số này.** Điểm RRF rất "nén": hạng 1 đáng 1/61, hạng 50 đáng 1/110. Trọng số φ đưa kết quả đứng đầu xuống đúng
bằng kết quả đứng cuối của chính danh sách đó. Phạt nặng hơn không còn ý nghĩa xếp hạng, chỉ có nguy cơ làm mất kết quả.
φ suy ra từ cấu hình có sẵn, không phải hằng số chọn tay.

Kênh không có bằng chứng completeness (`complete_through IS NULL`) nhận trọng số φ nếu kênh kia có bằng chứng. Nếu **không**
kênh nào có bằng chứng thì hai kênh ngang nhau, tức là RRF, và `ages` báo `null`. Trước đây trường hợp này trả về rỗng.

### M6-A4. α và β là cấu hình của domain, mặc định 1:1

**Quyết định.** `fusion.weights: {sql: α, ann: β}` trong `retrieval.yaml`, không khai báo thì bằng 1. Thêm policy `weighted`
dùng α, β mà không xét độ tươi, đúng như đã hứa ở CHANGES-FROM-GR1 C3.

**Vì sao mặc định 1:1.** Khi đó có một bất biến kiểm được: *nếu không có gì thay đổi, freshness-weighted cho đúng danh sách
của RRF, ở mọi tuổi*. Chọn α, β khác 1 cần nhãn phù hợp độc lập (xem M6-B2), không chọn được bằng oracle.

**Khác với SRS FR-FUS-04.** SRS ghi "trên điểm đã chuẩn hoá". Ở đây α, β nhân vào điểm theo hạng, để không phải chuẩn hoá hai
thang điểm khác nhau. GR1 §5.3.1 nêu chính việc chuẩn hoá đó là một khó khăn.

### M6-A5. Sửa lại lập luận M4-A2

Fusion theo độ tươi **có** dùng điều kiện "đủ điều kiện" do domain khai báo, giống post-filter. Runner của cả hai đều không
chứa từ vựng domain. Khác biệt thật nằm ở **nơi đọc bằng chứng**:

| | Post-filter | Freshness-weighted |
|---|---|---|
| Đọc bằng chứng ở | OLTP sống | Gold trong lakehouse |
| Chi phí mỗi truy vấn | một lượt đọc OLTP | không đọc OLTP |
| Cửa sổ còn lỗi | gần như 0 | từ lúc nguồn đổi tới lần `dbt` kế tiếp |
| Khi OLTP không truy cập được | không chạy được | vẫn chạy |

Vì vậy freshness-weighted **không** thay thế post-filter khi cần chính xác tới từng giây. Nó thu cửa sổ lỗi từ chu kỳ refresh
index (hàng giờ) xuống chu kỳ Gold (vài phút) mà không thêm tải cho OLTP. E4 phải đo cả hai vế của câu này.

---

## B. Thiết kế E4 bản 2 (chốt trước khi đo)

### M6-B1. Truy vấn

40 truy vấn, mỗi nhóm sản phẩm lá một truy vấn, viết tay, lưu ở `domains/ecommerce/e4/queries.json` (trước 2026-12-25: `experiments/e4_queries.json`). Ba truy vấn đã dùng để hiệu
chỉnh ở ADR 0010 **không** nằm trong tập này.

### M6-B2. Thước đo

- **stale-hit@10**: như ADR 0010.
- **nDCG@10 so với oracle**: như ADR 0010. Đọc là *"giống thứ hạng khi mọi thứ đều tươi tới đâu"*.
- **nDCG@10 theo nhãn** *(mới)*: một kết quả được 1 điểm nếu thuộc đúng nhóm lá của truy vấn **và** đang còn hàng ở nguồn
  sống. Nhãn lấy từ corpus, không từ RRF, nên không vòng tròn (F5).
- **Số kết quả trả về**, để bắt lỗi "ít lỗi vì trả về ít".
- **Chi phí**: thời gian mỗi truy vấn theo từng policy, và số câu lệnh Trino gửi tới bảng tồn kho sống. Số lượt quét bảng
  do PostgreSQL đếm được ghi kèm để đối chiếu; một câu `IN (...)` có thể tính thành nhiều lượt.

Hai điểm cần biết khi đọc số:
- Ở S4, index được dựng lúc sản phẩm đang hết hàng nên oracle của chính S4 cũng không thấy sản phẩm đó. Vì vậy S4 được chấm
  theo oracle của S0, khi mọi sản phẩm đều có mặt.
- Post-filter chỉ hỏi nguồn về các ứng viên trong tập hợp nhất (tối đa 100 khoá), không đọc cả bảng như bản trước. Đây là
  dạng post-filter mà người ta sẽ dùng thật, nên phép so sánh chi phí không thiên vị phương pháp đề xuất.

Khoảng tin cậy 95% bằng bootstrap theo truy vấn (lấy mẫu lại cả truy vấn, để các lần lặp của một truy vấn không bị coi là
độc lập).

### M6-B3. Kịch bản

| Mã | Kịch bản | Gold |
|---|---|---|
| S0 | Không có gì thay đổi | đã cập nhật |
| S1 | Mỗi truy vấn: một trong ba kết quả ANN đầu, chọn ngẫu nhiên, hết hàng | **chưa** cập nhật |
| S2 | Như S1 | đã cập nhật |
| S3 | Giá của các kết quả ANN đầu thay đổi, vẫn còn hàng | đã cập nhật |
| S4 | Sản phẩm hết hàng lúc refresh nay có hàng lại | đã cập nhật |
| S5 | Tải tự nhiên từ `loadgen` | trước và sau khi cập nhật |

S1–S4 lặp ba lần với ba hạt giống. Trục tuổi (4 phút tới 16 ngày) được tính lại trên cùng dữ liệu bằng cách dời `now`, vì
tuổi chỉ vào công thức qua `now`. Để chứng minh phép dời này hợp lệ, một điểm được đo bằng cách **đợi thật** quá 5 phút.

### M6-B4. Policy được so

`rrf`, `post_filter`, `freshness_weighted` (bản này), cộng hai bản cũ giữ nguyên trong `experiments/fusion_history.py`:
`gr1_eq52` (Eq. 5.2 đúng như viết, không có bằng chứng theo thực thể) và `v1` (bản 2026-12-15). Mọi policy chấm trên **cùng**
tập ứng viên.

### M6-B5. Giả thuyết, viết trước khi đo

| | Giả thuyết | Bị bác bỏ nếu |
|---|---|---|
| H1 | S0: freshness-weighted cho đúng danh sách của RRF, ở mọi tuổi | có một danh sách khác |
| H2 | S2: stale-hit = 0 ở mọi tuổi; `v1` và `gr1_eq52` thì không | freshness-weighted có stale-hit > 0 |
| H3 | S1: freshness-weighted **không tốt hơn** RRF; post-filter = 0 | freshness-weighted có stale-hit thấp hơn RRF |
| H4 | S3: phần phạt `changed` làm nDCG giảm mà không giảm được stale-hit | nDCG không giảm |
| H5 | Freshness-weighted không gửi câu lệnh nào tới OLTP; post-filter gửi một câu mỗi truy vấn | đếm được số khác |

H3 và H4 là hai giả thuyết **bất lợi** cho phương pháp đề xuất. Chúng được nêu ra để không bị bỏ qua khi viết báo cáo.

**Quy tắc quyết định cho H4.** Nếu nDCG so với oracle giảm quá 0,01 mà stale-hit không đổi, phần phạt `changed` cần được bỏ
hoặc thu hẹp ở lần sửa sau. Không đổi công thức giữa chừng rồi đo lại trên cùng tập này.

---

## Phương án đã loại

- **Đọc bằng chứng từ Bronze** thay vì Gold. Bronze chậm hơn nguồn khoảng 8 giây, nên cửa sổ S1 gần như biến mất. Nhưng mỗi
  domain phải viết thêm cách đọc JSON thô, và mỗi truy vấn phải quét Bronze. Để lại làm hướng mở rộng.
- **Tự động hỏi nguồn sống khi Gold quá SLA** (N4, định tuyến theo SLA). Đây là cách hợp lý nhất để lấp cửa sổ S1, và chi phí
  đo ở E4 sẽ cho biết có đáng làm không. N4 là phần mở rộng, chưa được duyệt, nên không gộp vào đây.
- **Giữ khoảng miễn giảm 1 SLA của ADR 0010.** Khoảng này được thêm vào vì suy giảm từ thời điểm 0 làm hỏng kết quả lúc hệ
  đứng yên. Với M6-A1 và M6-A2, lúc đứng yên không có gì bị phạt nên không cần miễn giảm nữa.

---

## C. Kết quả (điền sau khi đo, 2026-12-22)

*(Các số trong mục C và E là của lượt ngày 2026-12-22. File báo cáo nay chứa lượt đo lại ngày 2026-12-26, cùng kết luận: xem
[ADR 0012, mục F](0012-multi-domain-e4.md).)*

Báo cáo đầy đủ: [e4_evidence_report.md](../../experiments/results/e4_evidence_report.md). 40 truy vấn, 3 lượt, một lần chạy
1.304 giây trên stack thật. Cả năm giả thuyết đều đúng.

### Stale-hit@10

| Tình huống | RRF | Post-filter | `v1` | `gr1_eq52` | **Bản này** |
|---|---:|---:|---:|---:|---:|
| S2 · hết hàng, Gold đã biết | 0,104 | 0 | 0 | 0,115 | **0** |
| S2, đợi thật 348 giây | 0,107 | 0 | **0,128** | **0,128** | **0** |
| S2, dời đồng hồ 1 ngày | 0,104 | 0 | 0,121 | 0,121 | **0** |
| S2, dời đồng hồ 16 ngày | 0,104 | 0 | rỗng 100% | rỗng 100% | **0** |
| S1 · hết hàng, Gold **chưa** biết | 0,113 | 0 | 0,113 | 0,130 | **0,113** |

- **H1 đúng.** 960/960 danh sách lúc đứng yên trùng với RRF, ở mọi tuổi.
- **H2 đúng.** Bản này giữ 0 ở mọi tuổi. Lần đợi thật xác nhận lỗi F2: quá 5 phút, `v1` và Eq. 5.2 nguyên bản đều **tệ hơn
  RRF**. Phép dời đồng hồ cho kết quả trùng với lần đợi thật ở 200/200 danh sách.
- **H3 đúng, và bất lợi.** Khi Gold chưa biết, bản này bằng đúng RRF. Đây là giới hạn phải nói khi trình bày.

### Chất lượng và chi phí

- Khi Gold đã biết, nDCG so với oracle là 0,987, bằng post-filter và cao hơn RRF (0,963).
- **H5 đúng.** Trên 40 truy vấn, post-filter gửi 40 câu lệnh tới bảng tồn kho sống, bản này gửi 0.
- Thời gian trung vị mỗi truy vấn *(bản 22/12; đã đổi, xem mục E3)*: RRF 66 ms, bản này 85 ms, post-filter 105 ms. Phần tăng thêm so với RRF là 19 ms đọc bằng
  chứng từ Gold. Đo với một người dùng, không có tải đồng thời.

### Phần phạt `changed` tốn mà không được gì (H4)

| Tình huống | nDCG so với RRF | Stale-hit |
|---|---:|---:|
| S3 · đổi giá ngay sau refresh | −0,008 [−0,010; −0,006] | không đổi |
| S5 · 60 giây tải tự nhiên, Gold đã cập nhật | −0,023 | không đổi |
| S5, giả sử index đã rất cũ *(phân tích thêm sau khi xem S0–S4)* | −0,075 | không đổi |

Theo quy tắc ở M6-B5, S3 chưa chạm ngưỡng 0,01. Nhưng S5 thì vượt, chỉ sau 60 giây tải: 37% kết quả của index đã ở trạng thái
`changed`. Lý do là Gold đánh dấu một dòng "đã đổi" khi **bất kỳ** cột nào đổi, kể cả khi tồn kho chỉ giảm một đơn vị, trong khi
văn bản được embed vẫn nguyên.

**Đề xuất, chưa làm vì cần duyệt:** chỉ phạt khi thứ mà index *dựa vào* đã đổi (văn bản), không phạt khi các fact nhanh đổi.
Muốn vậy, kênh SQL trong `retrieval.yaml` cần trả thêm thời điểm văn bản đổi lần cuối. Công thức hiện tại **không** bị sửa
sau khi xem số, đúng quy tắc đã đặt.

**So sánh hai quy tắc phạt** *(2026-12-23, tính lại trên tập ứng viên đã ghi, sau khi đã xem kết quả)*:

| Tình huống | Quy tắc | Stale-hit | nDCG (oracle) | nDCG (nhãn) | Truy vấn bị đổi tập top 10 so với RRF |
|---|---|---:|---:|---:|---:|
| S3 · đổi giá | mọi thay đổi *(hiện tại)* | 0 | 0,992 | 0,407 | 28% |
| S3 · đổi giá | chỉ khi văn bản đổi | 0 | 1,000 | 0,422 | 0% |
| S5 · tải tự nhiên | mọi thay đổi *(hiện tại)* | 0 | 0,977 | 0,390 | 60% |
| S5 · tải tự nhiên | chỉ khi văn bản đổi | 0 | 1,000 | 0,422 | 0% |

Ở S2 hai quy tắc cho kết quả như nhau, vì việc loại hàng hết không phụ thuộc phần phạt này. Văn bản trong corpus không bao
giờ đổi, nên bảng chỉ đo được **cái giá** của việc phạt thừa. Nó không đo được lợi ích của việc phạt khi văn bản đổi thật.

Lưu ý khi làm: không dùng được `products._src_ts` để biết văn bản có đổi không, vì giá nằm cùng bảng với mô tả. Cần lưu mã băm
của văn bản lúc embed và so với văn bản hiện tại trong Gold.

### Điều phép đo này không cho biết

- **nDCG theo nhãn cho thấy kênh SQL không giúp gì về độ phù hợp.** Chỉ dùng index đạt 0,72–0,84; trộn 1:1 còn 0,41–0,44. Kênh
  SQL đang xếp theo số lượng tồn kho, không liên quan tới câu hỏi. Cũng vì lý do này, `gr1_eq52` có nDCG theo nhãn cao hơn:
  nó làm câm kênh SQL, chứ không phải vì nó đúng hơn. Muốn nói về độ phù hợp, cần thay điểm SQL bằng doanh số hoặc sở thích
  (`gold.product_sales`, `gold.user_category_affinity` đã có sẵn).
- **Tải tự nhiên 60 giây không sinh ra stale hit nào** ở cả năm policy. Lỗi này xảy ra thường xuyên tới đâu trong vận hành
  thật vẫn chưa đo.
- Văn bản trong corpus không bao giờ đổi, nên chưa có gì đo trường hợp chính embedding bị lỗi thời.
- Một máy, 1.000 sản phẩm. Vector store nằm chung máy chủ PostgreSQL với nguồn.

---

## D. Để làm sau: N4, hỏi nguồn sống khi Gold trễ quá ngưỡng

**Trạng thái:** hoãn, ghi lại ngày 2026-12-23. **Làm khi:** đã có bản nháp báo cáo GR2 và OPA tối thiểu. Làm sớm hơn nếu giảng
viên yêu cầu, hoặc nếu demo phải cho thấy một sản phẩm vừa hết hàng biến mất trước lần build Gold kế tiếp.

**Vì sao hoãn được.** Policy `post_filter` đã xử lý đúng tình huống S1 (stale-hit 0), nên hệ thống không thiếu lời giải khi cần
chính xác tức thời. N4 chỉ tối ưu: đọc nguồn khi cần, thay vì ở mọi truy vấn. Nó là phần mở rộng; báo cáo và OPA là cam kết.

**Ý tưởng.** Mỗi truy vấn khai báo độ trễ chịu được τ. Nếu `now - complete_through(Gold) ≤ τ` thì dùng fusion hiện tại. Nếu lớn
hơn, hỏi nguồn sống về đúng các ứng viên (câu lệnh có sẵn trong `fetch()`), rồi loại những khoá không còn đủ điều kiện.

**Giới hạn phải nói rõ.** N4 giới hạn cửa sổ lỗi ở τ, không xoá nó: sản phẩm hết hàng ngay sau khi Gold build vẫn lọt trong τ.
`τ = 0` chính là post-filter; `τ = ∞` là fusion hiện tại.

**Xong khi:**
1. τ khai báo được trong `retrieval.yaml` và ghi đè được theo từng truy vấn; câu trả lời ghi rõ có hỏi nguồn hay không.
2. Nguồn không truy cập được thì vẫn trả kết quả từ Gold kèm cảnh báo.
3. E4 có thêm đường cong stale-hit theo số câu lệnh tới nguồn, với nhiều giá trị τ, dưới tải có hết hàng rải đều theo thời gian.
4. Giả thuyết được viết trước khi đo, như mục B.

---

## E. Sửa đổi 2026-12-23: chỉ phạt khi văn bản đổi

> Mục E1 và E2 được viết **trước** khi chạy kịch bản đổi mô tả. E3 điền sau.

### E1. Quyết định (M6-A6)

**Bằng chứng là nội dung, không phải thời gian.** Lúc refresh, index lưu `content_hash`: mã băm của đúng các cột văn bản đã đem
embed. Lúc truy vấn, runner tính cùng biểu thức đó trên Gold hiện tại rồi so sánh. Trạng thái `changed` ở M6-A1 giờ có nghĩa là
**văn bản đã đổi**. Giá hoặc tồn kho đổi mà văn bản giữ nguyên thì là `confirmed`.

**Mức phạt cố định bằng φ**, không còn phụ thuộc thời gian. Hai lý do:
- Khoảng cách thời gian đo từ `_src_ts`, mà cột này nhảy khi bất kỳ cột nào đổi (STATUS finding 29). Giữ nó là giữ lại lỗi cũ.
- Văn bản đổi 10 giây trước hay 10 ngày trước thì vector đều mô tả một văn bản không còn tồn tại.

Hàm `g` vẫn dùng cho trường hợp không có bằng chứng (`unchecked`) và cho độ tin cậy mức kênh. Việc loại hàng hết hiệu lực
(`refuted`) không đổi.

**Cái giá đã biết trước:** φ không phân biệt sửa một lỗi chính tả với viết lại toàn bộ.

**Khi triển khai:** index cũ chưa có cột `content_hash`; phải chạy `embed refresh` một lần cho mỗi domain.

### E2. Phép đo

Hai kịch bản mới, trên **cùng** các sản phẩm: mỗi truy vấn chọn ngẫu nhiên một trong ba kết quả ANN đầu, ba lượt.

| Mã | Kịch bản | Vector cũ còn dùng được không |
|---|---|---|
| S6 | Thêm một câu vô hại vào cuối mô tả | gần như còn nguyên giá trị |
| S7 | Tên, mô tả, nhóm hàng bị thay bằng của một sản phẩm thuộc nhóm khác | sai hoàn toàn |

- **Oracle** lấy từ tập ứng viên ghi lại *sau khi* refresh index, tức là thứ hạng khi vector đã đúng.
- **Sai nội dung@10**: tỉ lệ vị trí trong top 10 thuộc về sản phẩm đã bị thay nội dung và không còn thuộc nhóm của truy vấn.
- S0–S5 **không chạy lại**. Văn bản không đổi trong các kịch bản đó, nên công thức mới được chấm trên đúng tập ứng viên đã ghi
  ngày 22/12. Kết quả phần này đã biết trước từ bảng so sánh ở mục C, nên không tính là giả thuyết.
- Bản 22/12 được giữ lại dưới tên `v2`. Ngoài ra có một cột **mô phỏng** `re-embed`: giả sử lúc truy vấn ta embed lại những kết
  quả có văn bản đổi, rồi xếp hạng lại. Cột này để biết có đáng làm hay không; nó chưa được hiện thực.

| | Giả thuyết | Bị bác bỏ nếu |
|---|---|---|
| H6 | S7: sai nội dung@10 thấp hơn RRF, post-filter và `v2`; nDCG cao hơn RRF | một trong hai vế không đúng |
| H7 | S6: phạt làm nDCG **thấp hơn** RRF *(bất lợi)* | nDCG không giảm |
| H8 | `re-embed` có nDCG không thấp hơn cả "phạt φ" lẫn RRF ở S6 và S7 | thấp hơn ở một chỗ |

**Cách kết luận.** Gọi `L` là phần nDCG mất ở S6 và `G` là phần được ở S7. Phạt φ chỉ có lợi khi tỉ lệ viết lại trong số các lần
đổi văn bản lớn hơn `L / (L + G)`. Báo cáo sẽ nêu con số này thay vì nói chung chung là "tốt hơn".

### E3. Kết quả

Đo ngày 2026-12-23, 40 truy vấn × 3 lượt ([báo cáo](../../experiments/results/e4_evidence_report.md)).

**Đổi giá và tồn kho không còn bị phạt.** nDCG ở S3 từ 0,992 lên 1,000, ở S5 từ 0,977 lên 1,000. Stale-hit ở S2 vẫn là 0.

**Khi văn bản đổi thật:**

| Policy | S6 · sửa nhẹ, nDCG | S7 · thay nội dung, nDCG | S7 · sai nội dung@10 |
|---|---:|---:|---:|
| RRF, post-filter | 0,983 | 0,891 | 0,099 |
| `v2` (22/12) | 0,977 | 0,896 | 0,067 |
| **Bản này, phạt φ** | **0,961** | **0,910** | **0,019** |
| `re-embed` *(mô phỏng)* | 0,995 | 0,903 | 0,021 |

- **H6 đúng.** Kết quả sai nội dung giảm từ 9,9% xuống 1,9%. Post-filter không giúp được gì ở đây, vì sản phẩm vẫn còn hàng.
- **H7 đúng, bất lợi.** Sửa nhẹ mô tả làm mất 0,023 nDCG [0,012; 0,033].
- **H8 bị bác bỏ.** `re-embed` hơn RRF ở cả hai kịch bản và hơn phạt φ ở S6 (+0,035), nhưng **thua** phạt φ 0,007 [0,001; 0,015] ở S7
  theo oracle. Theo nhãn thì ngược lại (0,408 so với 0,385).
- **Điểm hoà vốn:** phạt φ chỉ có lợi về nDCG nếu hơn 54% số lần đổi văn bản là thay hẳn nội dung. Khoảng tin cậy rộng, 35% tới
  68%. Trong vận hành thật, sửa nhẹ có lẽ phổ biến hơn, nên **φ chưa phải mức phạt tốt**.

**Đính chính về tốc độ.** Lần này trung vị là 92 ms, post-filter 90 ms, RRF 57 ms. So mã băm làm phần đọc Gold chậm thêm khoảng 10 ms.
Con số "nhanh hơn post-filter" ở mục C không còn đúng. Lợi thế còn lại là **không gửi câu lệnh nào tới nguồn**, không phải tốc độ.

### E4. Kết luận và bước tiếp theo

Quy tắc *khi nào* phạt đã đúng: chỉ khi nội dung đổi. Quy tắc phạt *bao nhiêu* thì chưa: φ coi mọi lần sửa là viết lại.

**Ứng viên cho bản kế tiếp: embed lại lúc truy vấn** (*read repair*). Với các kết quả có văn bản đổi, lấy văn bản mới từ Gold, tính
vector mới và xếp lại. Trung bình chỉ 2,5 tới 4,5 kết quả mỗi truy vấn cần làm, và nó thay mức phạt phỏng đoán bằng độ giống thật.
Cần làm rõ trước khi chọn: vì sao nó thua φ ở S7, chi phí thật khi nhiều văn bản cùng đổi, và chốt chặn PII phải chạy cả ở bước này.

---

## F. Backlog của công thức (ghi 2026-12-23, làm sau báo cáo GR2 và OPA)

Công thức hiện tại đủ để trình bày và được **giữ nguyên** trong lúc viết báo cáo, để mọi con số trong báo cáo khớp với code. Khi quay
lại, làm theo thứ tự này. Mỗi mục viết giả thuyết trước khi đo.

| # | Việc | Vì sao | Xong khi |
|---|---|---|---|
| FB1 | Tìm hiểu vì sao `re-embed` thua φ ở S7 (−0,007) | Chưa rõ là do công thức hay do cách mô phỏng: mô phỏng chỉ xếp lại 50 kết quả cũ và đẩy kết quả hết liên quan xuống cuối, không loại | Giải thích được bằng từng truy vấn |
| FB2 | Embed lại lúc truy vấn, thay cho mức phạt φ | Sửa nhẹ mô tả đang mất 0,023 nDCG | S6 không thấp hơn RRF, S7 không thấp hơn φ; đo được độ trễ khi 1, 10, 50 văn bản cùng đổi; guard PII chạy cả ở bước này |
| FB3 | N4, hỏi nguồn sống khi Gold trễ quá τ | Khi Gold chưa biết, stale-hit vẫn 0,113 | Xem mục D |
| FB4 | Đổi điểm kênh SQL từ tồn kho sang doanh số hoặc sở thích | nDCG theo nhãn: chỉ index 0,72–0,84, trộn 1:1 còn 0,41–0,44 | Có oracle mới tương ứng; đo lại S0–S7 |
| FB5 | Chọn α, β trên nhãn, tách tập chỉnh và tập kiểm tra | Chỉ có nghĩa **sau FB4** | Báo cáo số trên tập kiểm tra |
| FB6 | Thực thể vừa đủ điều kiện mà index chưa có (S4) | Fusion không sửa được: mọi policy cùng 0,936 | Quyết định: thêm vào index từng phần, hoặc ghi là giới hạn |
| FB7 | Giảm chi phí đọc bằng chứng | Bản có mã băm: 92 ms, ngang post-filter | Thử lưu sẵn mã băm trong Gold; đo dưới tải đồng thời |
