# ADR 0009 — Bảo trì Iceberg và điều khiển chu kỳ thí nghiệm

Chấp nhận ngày 2026-12-13 cho catalog đơn nhánh của MOSAIC. Thay phần chu kỳ
heartbeat 10 giây trong [ADR 0008](0008-m5-idle-source-watermark.md).

## Bằng chứng và lựa chọn

Hai connector ghi heartbeat 30 giây một lần vào bảng nguồn. Với trigger 10 giây,
SLA Bronze vẫn là 60 giây. Đây là mục tiêu khi hệ ổn định. Đo riêng sau restart
vì thời gian khởi động và độ trễ của worker có thể làm nhịp đầu dài hơn.
Collector loại heartbeat khỏi thời gian thay đổi nghiệp vụ, loại snapshot đọc
ban đầu khỏi bằng chứng tiến độ và lấy min trên mọi connector. Khi tắt heartbeat
MySQL, số dòng MySQL dừng ở 18 còn PostgreSQL tăng 4.271 → 4.273. Bronze báo
`stalled`. Bật lại MySQL, số dòng tăng lên 19 và Bronze về `idle`.

**Kiểm tra lại sau restart.** MySQL với `heartbeat.interval.ms=30000` và
keepalive mặc định 60.000 ms ghi nhiều nhịp cách nhau 48 giây và có một
khoảng 59,238 giây. Một quan sát Bronze trễ 61,8 giây dù worker đang chạy.
Trên stack thường, giảm `connect.keep.alive.interval.ms` của MySQL xuống
10.000, giữ nguyên heartbeat và SLA. Sau nhịp đầu khi cập nhật connector,
ba khoảng tiếp theo là 46,056, 32,009 và 32,010 giây. Chưa đủ để cam kết
ngưỡng tối đa. Phiên full trước đó dùng keepalive mặc định.

Trên Nessie 0.90.4 và Iceberg 1.5.2, bảng thử `bronze.maintenance_trial_bfbcb0d0a02c`
cho phép tạm đặt `gc.enabled=true`. Sau rewrite và expire, 5 file dữ liệu,
5 manifest, 5 snapshot còn 1 file, 1 manifest, 2 snapshot. Vẫn đủ 5 dòng.
Iceberg báo đã xóa 5 file dữ liệu cũ. Điều này xác nhận compact có thể khiến
file cũ hết tham chiếu khi expire.

Bronze thật được compact khi stream vẫn chạy. Các số trước và sau là 5.125 → 31
file, 68 → 1 manifest và 4.226 → 4.230 snapshot. Đọc snapshot đã ghim trước khi
chạy vẫn cho 396.198 dòng. **Chưa expire lịch sử thật**, nên chưa có số đo giảm
kích thước metadata nhờ expire trên bảng này.

## Cách vận hành

- `python mosaic.py cycle --steps dbt,collect,maintain,embed` chạy đúng một lượt,
  ghi thời gian từng bước và dừng ở mã lỗi đầu tiên. Chu kỳ refresh là biến thí
  nghiệm của ADR 0006. Airflow giữ ở profile tùy chọn.
- `maintain` dùng Spark rewrite data files trên Bronze và Trino optimize trên
  Silver/Gold, sau đó Spark rewrite manifests. Không chạy remove_orphan_files.
- `maintain --trial` chỉ expire trên bảng mới chứa 5 dòng giả. `--expire` là
  lựa chọn riêng cho bảng thật, giữ ít nhất hai snapshot và bảy ngày lịch sử.
  Chỉ dùng trong cửa sổ bảo trì với duy nhất main, không tạo ref mới hoặc
  truy cập commit Nessie cũ. Kiểm tra các anchor đã được thu thập trước khi
  chạy. Nessie cảnh báo GC có thể làm hỏng việc đọc commit cũ. Nếu có branch
  hoặc tag khác, chuyển sang quy trình GC hiểu tham chiếu Nessie.
- Khi snapshot lúc ghim index khác snapshot của Gold đã đo, chỉ lần ngược
  các cạnh có operation `replace` của Iceberg. Dừng ở ghi dữ liệu đầu tiên
  hoặc khi chuỗi bị đứt. Ghi lại ID snapshot dùng làm bằng chứng trong detail.
- Mỗi dataset có anchor trong `watermarks.anchor_ts`, nguồn của anchor trong
  `detail` và lịch sử append-only. Một lần chạy dbt thành công dù MERGE 0 dòng
  vẫn tạo anchor. Collector dùng lại bằng chứng với cùng anchor để tránh phụ
  thuộc vào snapshot cũ sau khi dừng dài. Thay checkpoint hoặc dựng lại catalog
  cần đối chiếu lại registry trước khi sử dụng.
- Chi phí đổi lại là lịch sử và metadata vẫn tăng nếu chỉ compact. Khi có tải
  đồng thời, lượt refresh cần tuần tự với dbt và bảo trì để ghim đúng snapshot.
