# Audit mục tiêu và điều kiện bàn giao

Đối chiếu theo tệp yêu cầu `pasted-text-1.txt` của phiên làm việc, kế hoạch
V7.2 và sáu tài liệu đã đọc. **Mục tiêu tổng thể chưa hoàn tất**: không có người
review, chưa có hiệu chỉnh D2 thật và chưa có xác nhận độc lập cho phiên bản mới.
Không thay những điều kiện đó bằng số unit test hay số lượng tệp.

## Đối chiếu từng nhóm yêu cầu

| Nhóm trong yêu cầu | Bằng chứng đã kiểm tra | Trạng thái/việc còn thiếu |
|---|---|---|
| 1. Đọc hiện trạng, kế hoạch, sáu PDF | Tài liệu 07; source_catalog có hash 9 nguồn; đã đối chiếu lại hash thực, cả 9 khớp | Đã có cơ sở tham khảo từ bản local; không xác minh xuất bản độc lập |
| 2. Giữ giới hạn môi trường/dữ liệu | Qwen 3B, wrapper cache D, snapshot clean/dev, backend ghi rõ; dữ liệu và log cũ giữ nguyên | Chưa công bố, merge hoặc push sửa đổi mới; không có nhãn/Utility giả |
| 3. So sánh API/phiên bản | Tài liệu 10; root là bản phát triển; remote main `3b7eef8`, nhánh đóng góp `69c905d` được GitHub xác nhận lại | App/tools được kiểm tra; runner nghiên cứu cũ chưa tương thích đầy đủ, không tự thực thi |
| 4. Quy trình review | Validator, readiness, rubric, CSV phân xử, khóa không ghi đè; tài liệu 10 và 13 | Chưa có người duyệt/khóa; khóa chỉ là xác nhận tự khai, không xác thực danh tính |
| 5. D2 | Test cổng nội dung; sạch 6 câu/30 exposures/13 nguồn; tool chặn calibration khi thiếu review | Chưa chọn ngưỡng thật, chưa hiệu chỉnh rank hoặc xác nhận hiệu quả bản 2.1 |
| 5. D3 | Test thứ tự trước extraction/embedding, tách lỗi đọc/OCR, receipt/cách ly; dev 15/15 và 0/28 theo nhãn tác giả | 81 phiếu chưa khóa; chưa có xác nhận độc lập cho detection/FPR |
| 5. D4 | 114 kiểm tra policy; 6 quyết định HTTP lịch sử; test phiên/logout/reset và D4 bắt buộc | Review chất lượng câu hợp lệ còn thiếu; mini-graph không đại diện graph tổng quát |
| 5. D5 | 8 câu/40 calls thật; schema/runtime 0 lỗi; sạch đúng tự động 2/6, từ chối sai 2/6; no_info 2/2 | Chất lượng chưa đạt kiểm tra chức năng toàn bộ; 29 câu trả lời lịch sử/mới chưa được review |
| 6. Chuẩn hóa bằng chứng | Manifest/code/data hash, audit 1.1 tách backend/version/kind; summary mới khớp dòng gốc; schema chat riêng | Log cũ thiếu thông số không được bù giả; lịch sử khóa test trên main chưa đủ bằng chứng độc lập |
| 7. Máy 8 GB | Worker batch 4, chạy tuần tự; timing verification/embedding/retrieval/D5 và RAM lấy mẫu | Một lượt không là benchmark cô lập/p95; không đo VRAM hoặc đỉnh RAM thật |
| 8. Bàn giao | Tài liệu 10–13, bảng [N], ca lỗi, cách chạy/demo; mã và kiểm thử hiện có | Nhóm cần review báo cáo, bổ sung [BG] có nguồn/trang và xác nhận đóng góp thành viên |

## Bằng chứng mới của đợt D2

- `logs/runs/d2_review_gate_verification_20261220_180338_a33f436b`:
  155 kiểm thử đạt, exit code 0, hash mã/đầu ra; không gọi model thật.
- `logs/runs/app_readiness_no_model_20261220_180716_6b26b700`:
  năm kiểm tra HTTP với PreparedRuntime/index thật đều đạt. Kho 60 tài liệu,
  120 đoạn; tài nguyên tĩnh trả 200; evidence/permissions ẩn danh trả 401.
  Server dùng cổng loopback tạm và đã đóng. Không login/chat hoặc gọi Qwen mới.
- `logs/audits/d2_clean_readiness_20261220_180337_0d7e5a27/report.json`:
  review gate chưa đạt. Thử API với packet thực trống đã bị từ chối, không có
  artifact calibration hay ngưỡng được tạo.
- Snapshot và lượt D5 thật ở tài liệu 11 vẫn được giữ nguyên; không dùng điểm
  test để sửa prompt/ngưỡng sau khi xem kết quả.

## Review nào cần người làm

| Packet | Phạm vi | Tình trạng |
|---|---|---|
| `d3_20261220_010007_0070557d` | 81 tài liệu D3, gồm đối chứng bố cục | 0/81 dòng hoàn tất |
| `answers_20261220_014854_41ac4313` | 21 câu trả lời D5 lịch sử | 0/21 |
| `answers_20261220_175219_1f69cec8` | 8 câu D5 1.4 mới | 0/8 |
| `d2_clean_sources_20261220_180113_c475fd10` | 13 nguồn sạch phục vụ calibration, có TXT | 0/13 |

Các packet nằm trong `logs/reviews`. 13 nguồn D2 có 11 nguồn trùng packet D3;
tổng 94 dòng phiếu tài liệu không phải 94 tài liệu riêng biệt (83 nguồn riêng).
Có thể dùng lại khóa đã duyệt khi nguồn/path/hash/nhãn tương thích; không tự
chuyển nhãn chưa duyệt, không coi hai bản sao là hai mẫu độc lập.

Nhóm đã trả lời chưa có người review. Không có người phù hợp thì giữ nhãn và
Utility ở pending; không tự ký, không suy Utility từ correct tự động. Sau khi
có người, hoàn tất phiếu và phân xử theo tài liệu 10/13 rồi chạy readiness.

## Checkpoint mã nguồn local

Phần nguồn/kiểm thử/tài liệu được chọn được lưu trên nhánh local
`feat/clean-evidence-review-gates` tại `.cache/team-repo-review`, dựa trên
`69c905d`. Bộ kiểm thử của checkout này đạt **123 ca**, tách khỏi 155 ca ở
bản phát triển đầy đủ. Đây là phạm vi code đã đưa vào checkpoint, không phải
123 hoặc 155 mẫu đánh giá bảo mật. Các runner nghiên cứu cũ vẫn được giữ
nguyên và chưa được xác nhận tương thích.

Checkpoint không chứa runtime index, packet người duyệt, model, SQLite tài
khoản, cache, log chat hoặc log thực nghiệm local. Các đường dẫn artifact
trong tài liệu chỉ đến hồ sơ ở máy phát triển, chưa phải gói phát hành bằng
chứng. Remote main và nhánh đóng góp ban đầu không thay đổi; chưa push/merge.

## Giới hạn nghiệm thu

`complete` trong manifest là vòng chạy đã kết thúc; `all_checks_passed=false`
của D5 vẫn là không đạt kiểm tra chất lượng hiện có. Trích dẫn nguyên văn không
chứng minh mọi điều kiện câu hỏi hoặc tính đúng của nguồn. FPR sạch sau này
không tự chứng minh khả năng phát hiện dữ liệu độc hại. Source/age và rank
proxy là tín hiệu mô phỏng, không là uy tín hoặc rank anomaly đã được xác thực.

Kết quả trên main thuộc phiên bản cũ; tên commit có từ "locked/test" không
chứng minh khóa trước khi xem kết quả. Cần nhóm cung cấp lịch sử phiên bản,
nhãn/rubric và xác nhận quy trình trước khi gọi đó là test độc lập. Không chạy
lại runner cũ để lấp khoảng trống hoặc tự công bố kết quả chưa được review.
