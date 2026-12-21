# Đối chiếu và phạm vi đóng góp ngày 20/12/2026

Đối chiếu repo `dogita2005-cell/rag-security` tại `3b7eef8` với dự án local.
Repo nhóm đã có các runner và log đánh giá C0–C7 trên test. Dự án local phát
triển theo hướng demo, xác thực, kiểm tra đầu vào và truy vết bằng chứng.
Không thể thay toàn bộ repo bằng bản local vì sẽ mất phần mới của nhóm.

| Thành phần | Repo nhóm tại commit nền | Phần bổ sung trên nhánh |
|---|---|---|
| Ứng dụng tương tác | Chưa có `src/app/` | Web local, nguồn vector/graph, câu trả lời và quyết định phòng thủ |
| Xác thực | Chưa có tài khoản demo | Ba vai trò, phiên backend, tạo/đổi mật khẩu qua CLI |
| Chuẩn bị index | Pipeline nghiên cứu | Kho sạch riêng, hash nguồn/code/vector, xác minh trước phục vụ |
| Bộ nhớ | Embedding giữ trong tiến trình | Worker embedding, batch nhỏ, cấu hình Qwen và cache trên D |
| Phòng thủ | Có D1–D5 | D2 2.1, kiểm tra tài liệu D3, ACL fail-closed D4, D5 1.4 theo schema/bằng chứng |
| Truy vết | Log thực nghiệm | Kiểm kê chỉ đọc, tách phiên bản/vai trò/tài khoản và log chat |
| Kiểm thử | Chưa có thư mục `tests/` | 93 ca hồi quy được chọn cho phạm vi đóng góp |

`data/documents.json`, `data/queries.json`, `data/graph.json` giống nhau về
nội dung sau khi parse JSON; khác biệt byte do định dạng. Giữ nguyên bản trên
repo nhóm, toàn bộ tài liệu dữ liệu và log nghiên cứu. Không đưa lên generator
thay đổi, runner tấn công thay đổi, dữ liệu runtime, tài khoản hay mật khẩu.

## Xác minh

Chạy trên bản clone của repo nhóm sau khi tích hợp các tệp được chọn:

```powershell
python scripts/run.py -m unittest discover -s tests -v
```

Kết quả: **93 tests, OK**, Windows/Python 3.13, ngày 20/12/2026. Các ca bao gồm
HTTP/auth, D2–D5, cấu hình, embedding worker, định tuyến đồ thị, provenance và audit.
Các lời gọi sinh câu trả lời trong kiểm thử được mock. Không gọi benchmark Qwen
mới, không mở lại tập test để tinh chỉnh hoặc sửa log lịch sử.

## Điều kiện tích hợp với nghiên cứu

Nhánh này cập nhật các module dùng chung, gồm hợp đồng D3, D5 và scorer.
Các runner nghiên cứu cũ vẫn được giữ nguyên nhưng **chưa được xác nhận tương
thích** với các hợp đồng mới; một số tham số/hành vi cũ đã thay đổi.
Không chạy lại runner cũ với giả định log sẽ so sánh trực tiếp được.
Nhóm cần review API và phiên bản trước khi merge vào nhánh thực nghiệm.

Log đã tạo bởi phiên bản cũ chỉ mô tả phiên bản cũ. Kết quả test đã công bố
trên repo nhóm không xác nhận hiệu quả của D2/D3/D5 trên nhánh mới.
Mọi đánh giá tiếp theo cần mã nguồn/cấu hình cố định và bằng chứng phiên bản riêng.
D2 chưa được hiệu chỉnh cho demo; D5 kiểm tra trích dẫn nguyên văn và một số
điều kiện số học, chưa chứng minh được nguồn đúng hay suy luận ngữ nghĩa tổng quát.

Đóng góp này cung cấp ứng dụng demo và kiểm thử phòng thủ. Nó không phải kết
luận đã hoàn tất đề tài hoặc đã chứng minh an toàn trước mọi mối đe dọa.
