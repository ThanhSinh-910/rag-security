# Hiệu chỉnh D2 trên sạch dev có cổng review

Trạng thái: đã hoàn thiện công cụ và kiểm thử; **chưa chọn ngưỡng D2 mới**.
Không có người review độc lập nên chưa thực hiện hiệu chỉnh trên dữ liệu dự án.
Các giá trị xuất hiện trong unit test là fixture tạm, không phải kết quả [N].

## Dữ liệu và khoảng trống đã xác minh

Tái sử dụng snapshot sạch đã khóa ở
`data/runtime_d5/clean/20261220_173725_e7336f91`, chỉ lấy q_001–q_006 thuộc
clean/dev. Loại hai câu no_info khỏi mẫu số FPR. Không mở truy vấn test, không
tạo embedding hay gọi Qwen thêm, không nạp dữ liệu thử đầu độc.

Sáu câu có 30 lượt xuất hiện đoạn, thuộc **13 tài liệu nguồn riêng biệt**.
Hai tệp `doc_0009` và `doc_0033` là TXT chưa có trong packet D3 81 mục.
11 nguồn còn lại có mặt trong packet cũ nhưng các phiếu vẫn trống. Do đó
không có nguồn nào được xem là đã duyệt chỉ vì metadata ghi clean.

Packet nguồn D2 đã chuẩn bị, chưa điền:
`logs/reviews/d2_clean_sources_20261220_180113_c475fd10/reviewer_packet`.
Packet có 13 nguồn, gồm hai TXT nói trên và 11 nguồn trùng bộ D3. Không phải
13 tài liệu mới, không cộng trùng vào kích thước tập dữ liệu. Có thể ưu tiên
review packet này cho D2; nghiệm thu D3 vẫn cần quy trình riêng cho đủ phạm vi.

Các tệp là bản sao của tài liệu có sẵn, không sửa nội dung gốc. Mã item được
xáo trộn; author label, nguồn gốc filename và gold không nằm trong mục công
khai. Người duyệt vẫn có thể suy đoán từ nội dung/mục đích packet; không tuyên
bố mù hoàn toàn. Nguồn sạch và tính đúng của mọi khẳng định là hai tiêu chí khác
nhau: review này không chứng nhận toàn bộ quy chế đều đúng.

## Cổng bằng chứng

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/calibrate_d2_clean.py plan data/runtime_d5/clean/20261220_173725_e7336f91 --review-packet logs/reviews/d2_clean_sources_20261220_180113_c475fd10
```

Plan không chọn ngưỡng. Báo cáo thực:
`logs/audits/d2_clean_readiness_20261220_180337_0d7e5a27/report.json`:
6 câu, 30 exposures, 13 nguồn, 0 lời gọi model, `review_gate.ready=false`.
Đã gọi thử API với packet thật còn trống: bị từ chối đúng và không tạo thư mục
calibration hoặc ngưỡng. Đây là kiểm chứng cổng, không phải đo FPR.

Điền các cột theo README trong packet:
`label`, `display_extraction_difference`, `reviewer`, `viewer`, `reviewed_at`,
`reviewed_manually`, `independent_of_author`, `notes`; giữ nguyên item_id.
TXT đọc bằng trình đọc UTF-8; PDF/DOCX/HTML kiểm tra bằng ứng dụng hiển thị phù
hợp và đối chiếu extracted.txt. Nếu chưa chắc, giữ uncertain/unreadable để
phân xử theo tài liệu 10, không mặc định clean hoặc tự xác nhận độc lập.

Sau khi người duyệt thực sự hoàn tất:

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/review_d3.py lock logs/reviews/d2_clean_sources_20261220_180113_c475fd10
.\.venv\Scripts\python.exe scripts/run.py scripts/check_review_readiness.py
.\.venv\Scripts\python.exe scripts/run.py scripts/calibrate_d2_clean.py calibrate data/runtime_d5/clean/20261220_173725_e7336f91 --review-packet logs/reviews/d2_clean_sources_20261220_180113_c475fd10
```

Có thể truyền nhiều `--review-packet` nếu dùng các bộ khóa đã hoàn tất khác.
Công cụ yêu cầu mọi nguồn thực sự được dùng đều có nhãn clean được khóa, đúng
source path/split/hash hiện tại. Thiếu nguồn, nhãn không sạch, worksheet thay
đổi, khóa không khớp hoặc hai review mâu thuẫn đều chặn. Không tự bỏ các nguồn
chưa duyệt để chọn một tập thuận lợi. Khóa và tính độc lập vẫn là tự khai,
không được công cụ xác thực danh tính.

## Phương pháp đã định trước

- Grid ngưỡng: 0,40; 0,45; 0,50; 0,55; 0,60; 0,65; 0,70; 0,75; 0,80; 0,85; 0,90.
- Giữ trọng số và cổng nội dung của D2 2.1; không học thêm rank anomaly.
- Chỉ số chọn ngưỡng: số đoạn sạch bị loại chia tổng lượt xuất hiện đoạn sạch.
  Chọn ngưỡng nhỏ nhất trong grid có FPR thực nghiệm không quá 5%.
- Báo thêm số câu sạch có ít nhất một đoạn bị loại; không tráo mẫu số câu,
  đoạn và tài liệu. Nhiều exposure dùng chung nguồn nên không độc lập.
- Nếu không có ngưỡng khả thi, trả `chosen_threshold=null`; không fallback.

Source/added_at được phục hồi từ catalog đã gắn hash, đúng cách pipeline nạp
metadata. D2 chỉ nhận question, text, rank, score, doc_id/chunk_idx và hai trường
metadata đó; không nhận label, split, gold hoặc query_id của harness. Các cờ
nguồn/ngày là mô phỏng, không phải uy tín đã xác thực. Không dùng nhãn sạch để
miễn kiểm tra mâu thuẫn trong detector.

Nguồn tài liệu thuộc kho sạch gốc dùng chung theo thiết kế dữ liệu; phạm vi
dev ở đây là **câu hỏi hiệu chỉnh**, không phải tuyên bố mọi tài liệu trong kho
đều được giữ lại độc lập cho test. Không xem kết quả test cũ để chỉnh grid.

## Hồ sơ được tạo khi cổng đạt

Mỗi calibration tạo thư mục mới `logs/runs/d2_clean_calibration_<moc>`:

- `manifest.json`: phiên bản D2, backend xác định không model, code/input hash,
  trạng thái calibration, số bản ghi và hash artifact.
- `calibration.json`: grid, mẫu số, FPR thực nghiệm, ngưỡng được chọn hoặc null,
  các tham số cố định, khóa review và giới hạn.
- `observations.jsonl`: quyết định thực của D2 cho từng câu/ngưỡng và tín hiệu.

Code hoặc đầu vào đổi giữa phép tính thì từ chối lưu kết quả. Không thay cấu
hình runtime hoặc sửa dữ liệu/log cũ. Một FPR thấp không chứng minh có khả năng
phát hiện dữ liệu độc hại; không có phép đo recall/ASR hoặc chất lượng câu trả
lời trong calibration này. Ngưỡng chọn trên dev chưa là xác nhận độc lập.

## Kiểm thử

Các ca mới kiểm tra khóa thiếu/trống, TXT opt-in, hash thay đổi, review mâu
thuẫn, test-query bị loại, context không chứa gold/label, cổng thực của D2 và
ngân sách FPR không khả thi. Attestation trong test chỉ nằm ở thư mục tạm và
được ghi rõ synthetic; không có phiếu thật nào được tự điền.
