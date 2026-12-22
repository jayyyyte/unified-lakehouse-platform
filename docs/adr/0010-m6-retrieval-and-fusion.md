# ADR 0010 — Truy hồi và hợp nhất theo độ tươi

Quyết định thử nghiệm ngày 2026-12-13, tiếp theo ADR 0006 và 0008.

> **Công thức freshness-weighted và thiết kế E4 ở đây đã được thay** bởi [ADR 0011](0011-evidence-based-fusion.md)
> ngày 2026-12-22. Lý do: khoảng miễn giảm 1 SLA làm E4 không đo được tác động của độ tươi, và ngoài khoảng đó công thức cho
> kết quả kém hơn RRF. Phần khai báo kênh trong `retrieval.yaml`, RRF và post-filter vẫn giữ nguyên. Bản công thức này được
> lưu ở `experiments/fusion_history.py` (`v1`) để E4 so sánh.

Mỗi `retrieval.yaml` khai báo một truy vấn SQL qua Trino trả về khóa số,
điểm, điều kiện hợp lệ và thời điểm dòng thay đổi. Kênh ANN tham chiếu index
pgvector. Truy vấn live dùng cho đối chứng trả về khóa, điểm và điều kiện
tại nguồn. Với ecommerce, điểm SQL là số lượng tồn kho và ANN dùng cosine
trên văn bản. Đây là mô hình thí điểm cho stockout. Chưa đo thay đổi giá.

RRF cộng 1/(60 + hạng) trên từng kênh. Post-filter lấy cùng danh sách và
lọc bằng điều kiện sống, bù từ phần sau. Freshness-weighted nhân từng số hạng
với trọng số. Tuổi x bằng (now − complete_through) / SLA. Khi thiếu bằng chứng
thì trọng số bằng 0. Khi SQL còn trong SLA:
- Nếu thực thể **không còn hợp lệ** (`not eligible`), bỏ hoàn toàn đóng góp ANN
  (trọng số bằng 0 — *hard veto* chặn lỗi L0 stale hit).
- Nếu thực thể **vẫn hợp lệ** nhưng đã thay đổi sau `refreshed_at` (`changed`),
  chỉ **suy giảm mềm** (*soft decay*) theo độ trễ `(changed_at − refreshed_at) / SLA_ann`
  (cập nhật 2026-12-15, xem [REVIEW-2026-12-15](../REVIEW-2026-12-15.md)) thay vì
  đặt về 0, tránh phạt mất hạng ngữ nghĩa của các sản phẩm bán chạy khi tồn kho
  hoặc giá vừa cập nhật nhẹ.

Kết quả giải thích hạng, trọng số, tuổi, tính hợp lệ và tín hiệu thay đổi của từng kênh.

Lượt đầu dùng exp(−x) từ thời điểm 0 làm giảm nDCG khi nguồn đứng yên do
hai kênh có SLA khác nhau. [Kết quả đầu](../../experiments/results/e4_fusion_report.md).
Lượt sau dùng u = max(0, x − 1), với exponential = exp(−u), linear =
max(0, 1 − u), step = 1 khi x ≤ 1 và 0 sau đó. Việc chọn ngưỡng sau khi
xem kết quả là hiệu chỉnh trên tập thử. Cần đánh giá độc lập trước khi
khẳng định hiệu quả tổng quát.

E4 cố định văn bản và chỉ thay tồn kho. Oracle dùng exact cosine trên vector
đã mã hoá của tập đủ điều kiện lúc đầu, áp điều kiện và hạng SQL từ OLTP sống.
Phép đo này không đại diện cho văn bản mới hoặc thực thể mới vào kho sau refresh.
Cả ba policy dùng chung tập truy hồi. nDCG dùng gain 10 đến 1 theo hạng oracle,
0 ngoài top 10, hệ số chiết khấu 1/log2(hạng + 1). Stale-hit@10 là số khóa
trong top 10 vi phạm điều kiện nguồn chia cho 10. Báo cáo ghi trung bình
ba truy vấn trong một lượt. Không suy rộng thành kết luận thống kê.
