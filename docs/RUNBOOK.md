# Vận hành MOSAIC trên máy cá nhân

## Khởi động và dừng

Chạy từ thư mục repo bằng PowerShell. `python mosaic.py preflight` đọc cấu hình
Compose, đĩa hệ thống và các file số trong offsets/commits của checkpoint đang
dùng. Mặc định cần 5 GiB trống cho khởi động thông thường, điều chỉnh bằng
`MOSAIC_MIN_FREE_GIB`. Đây không phải dự báo chỗ trống cần cho nạp full.
`python mosaic.py up` chạy lại preflight trước khi bật dịch vụ.

Nếu máy sleep hoặc Docker Desktop dừng đột ngột, trạng thái Up không chứng
minh VM đang chạy. So sánh thời điểm cuối ở nguồn, Kafka và Bronze. Khi
preflight phát hiện file rỗng, giữ nguyên volume, xem finding 19 trong STATUS.
Giữ checkpoint đi cùng Nessie và MinIO. Không dùng `clean` để xử lý lỗi resume.

Sau khi dừng dài, xem checkpoint với volume chỉ đọc. Đối chiếu binlog với
offset đã flush của Connect trước khi resume nếu thời gian dừng sát 30 ngày.
Bật riêng Kafka và kiểm tra cấu hình thực cùng khoảng offset của từng topic.

```powershell
docker compose -f docker/compose.yaml up -d --wait kafka
docker exec mosaic-kafka /opt/kafka/bin/kafka-configs.sh --bootstrap-server localhost:9092 --entity-type brokers --entity-name 1 --describe --all | Select-String 'log.retention|log.segment.bytes'
docker exec mosaic-kafka /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --time earliest
docker exec mosaic-kafka /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --time latest
python mosaic.py up
python mosaic.py doctor
python mosaic.py bronze
python -m tools.lakehouse.reconcile
```

Mỗi offset kế tiếp Spark cần đọc phải nằm trong đoạn từ earliest đến latest.
Các topic có override cần kiểm riêng. Giữ `failOnDataLoss`. Khi đo MinIO,
đo cả `.minio.sys/tmp` trong volume. Danh sách bucket không cho biết dung lượng
trên đĩa. Khi cần compact VHDX, dừng MOSAIC bằng `python mosaic.py down`,
kiểm tra các workload khác, thoát Docker Desktop, tắt WSL và xác nhận file
đã được nhả rồi mới dùng DiskPart. Sau khi bật lại, đo đĩa và chạy doctor.

## Registry và chỉ mục

Volume cũ cần áp `sql/migrate_m5.sql` vào mosaic_platform, tạo bảng và
grant heartbeat từ DDL MySQL rồi mới đăng ký lại connectors. Restart Spark
sau khi đổi danh sách topic. Khi dựng mới, sau khi có dữ liệu trong Bronze,
chạy dbt, tags, embed refresh, register và collect theo thứ tự. Các lần sau
có thể chạy một chu kỳ có chọn bước.

```powershell
python mosaic.py cycle --steps dbt,collect,embed
python mosaic.py freshness --json
python mosaic.py query --text "waterproof hiking backpack" --policy freshness_weighted
python mosaic.py maintain --layer bronze
python mosaic.py up --profile console
```

Dashboard tại http://127.0.0.1:8000/ hiển thị quan sát mới nhất và tính lại
tuổi lúc đọc. Gọi `python mosaic.py collect` để lấy mẫu mới. `GET /watermarks`
trả chi tiết. `POST /query` nhận JSON gồm text, domain, policy. Endpoint
`POST /stockout` ghi vào nguồn demo, yêu cầu JSON product_id và header
`X-Mosaic-Demo: stockout`. Ghi lại previous_qty để restock sau đó. Console
chỉ phục vụ localhost. Không công khai cổng này.

PostgreSQL cần /dev/shm đủ cho HNSW song song. Kiểm tra bằng
`docker exec mosaic-postgres df -h /dev/shm`. Nếu Docker báo “No space left
on device” khi tạo shared memory segment, kiểm tra cả dung lượng này và
dung lượng đĩa. Compose của dự án đặt 1 GiB cho /dev/shm.

`python mosaic.py test-domain --domain jobmarket` tạo schema dữ liệu giả,
kích hoạt cấu hình từ bản mẫu .json.in, cập nhật connector, restart Spark,
chạy thử đóng tin và mở lại. Tệp .json sinh ra chỉ dùng trên máy đã triển khai.
Giữ nó khi dùng lại cùng volume. `python mosaic.py tags --domain jobmarket`
lan truyền tag qua cột Silver đã sinh và các phép chiếu Gold khai báo rõ.
Kiểm tra lại mappings sau khi đổi SQL. Job đồng bộ lại cạnh lineage và tag khai báo
của riêng domain đó trong một transaction rồi tính lại toàn bộ tag lan truyền
(không ảnh hưởng domain khác và không để sót tag/cạnh cũ).

Từ 2026-12-23, index lưu thêm `content_hash`. Index dựng trước đó làm `query` báo lỗi `built before content hashes
existed`. Chạy một lần cho mỗi domain: `python mosaic.py embed refresh -- --domain <domain>`.

## Demo web

```powershell
python mosaic.py up          # nếu stack chưa chạy
python mosaic.py demo        # rồi mở http://127.0.0.1:8500
```

**Bật trước buổi trình bày.** Lệnh này refresh Gold và index của cả hai domain trước khi mở trang; đo được 78–105 giây khi stack đã ấm. Ngay sau `up` sẽ
lâu hơn, vì phải chờ watermark mới.

| Nút | Thời gian đo ngày 2026-12-28 |
|---|---:|
| Update Gold (gồm chờ Bronze) | 21–32 giây |
| Update index | 14 giây |
| Reset demo, một domain đã đổi | 55 giây |

- **Dừng bằng Ctrl+C.** Nguồn được trả lại như cũ. Nếu bị kill hoặc mất điện, lần `demo` kế tiếp tự khôi phục; đừng xoá `experiments/results/e4_undo_*.jsonl`.
- **Không có bên ghi nào khác.** `demo`, `e4` và `test-domain` khoá lẫn nhau. `loadgen` và `stockout` không bị khoá, nên đừng chạy cùng lúc.
- **Dự phòng:** `python mosaic.py demo --sample` không cần Docker. Góc phải trang ghi "Sample data" hoặc "Live data".
- Bấm "Guided tour" để đi hết câu chuyện; "Do it for me" tự bấm nút của bước đó.
- Hai cột RRF và MOSAIC dùng cấu hình thu hẹp của [ADR 0013](adr/0013-narrowed-evidence-fusion.md), không phải mặc định của nền tảng. Trang có ghi điều này.

## Đo tải

`python mosaic.py e4` chạy quy trình ở [ADR 0011](adr/0011-evidence-based-fusion.md), mất khoảng 25 phút
với ba lượt (thêm khoảng 10 phút cho hai kịch bản đổi mô tả S6, S7; `e4 --only text` chỉ chạy hai kịch bản đó). Lệnh tự refresh hai kênh; điều duy nhất cần là **không có tác nhân ghi nào khác**. Bài đo đổi tạm
tồn kho, giá, tên, mô tả và nhóm hàng của vài chục sản phẩm rồi khôi phục cả giá trị lẫn timestamp, kể cả khi lỗi giữa chừng. Nếu
tiến trình bị tắt cứng, giá trị gốc còn trong `experiments/results/e4_undo_<domain>.jsonl`: **đừng xoá file này**, chạy lại `e4` cho đúng
domain đó và nó tự khôi phục trước khi đo. Pha S5 chạy `loadgen` 60 giây và **không** được
hoàn tác. `e4 --quick --trials 1` là bản rút gọn, bỏ lần đợi thật và pha S5. `e4 --analyze` tính lại báo cáo từ dữ liệu
đã ghi, không cần stack. Log của dbt và embed nằm ở `logs/e4.log`. Chạy reconcile sau lần đo. `python -m tools.lakehouse.verify_m5` tạm tắt
heartbeat MySQL rồi khôi phục. Tùy chọn `--stop-worker` dừng riêng Connect
để kiểm tra cả hai nguồn. Không chạy đồng thời với E4.

`python mosaic.py e4 --domain jobmarket` chạy cùng quy trình trên domain thứ hai, thêm S8 và S9 ([ADR 0012](adr/0012-multi-domain-e4.md)). Thời
gian thật ngày 2026-12-26: `jobmarket` 54 phút, `ecommerce` 31 phút. Ba điều cần nhớ:

- **Đợi vài phút sau `up`** rồi mới đo, nếu không watermark đầu lượt còn cũ (STATUS finding 31).
- Chạy lần lượt, `jobmarket` trước: báo cáo `ecommerce` đã nằm trong git, ghi đè nó làm lượt sau bị đánh dấu `-dirty`.
- S5 của `jobmarket` được hoàn tác, của `ecommerce` thì không.

Tạo lại bộ dữ liệu `jobmarket`: `python mosaic.py generate --domain jobmarket`, rồi `python -m domains.jobmarket.seed.load`. Đừng `TRUNCATE`
các bảng này: Debezium bỏ qua truncate, nên dòng cũ sẽ còn mãi trong Silver.

Sinh corpus mới bằng `python -m tools.seed.generate --scale full --out .seed/full`
trong thư mục mới. `python -u -m experiments.full_run` dùng project mosaicfull
và bản sao runtime trong .seed/full, tạm dừng stack thường để dùng cùng
tên container và cổng. Không dùng truncate. Volume benchmark được giữ lại.
Kiểm tra project và tên volume trước khi khởi động lại một lần đo dở.
Kết quả của phiên độc lập nằm dưới `.seed/full/runtime/experiments/results/`.
Để tiếp tục khi lỗi publish sau khi Gold đã qua dbt, dùng
`python -u -m experiments.full_run --from-step embed`. Runner chạy trên bản sao
mã và cấu hình lúc tạo runtime. Kiểm tra bản sao đó nếu đã sửa cấu hình gốc.
`python -m experiments.report_full` đọc hai ledger để tổng hợp E2 và E3.
