# Đóng góp D5 1.7 và demo phòng thủ cho repo nhóm

Đóng góp được tích hợp trên `main` tại `2e39e89` ngày 22/12/2026. Hai PR
đóng góp trước đã merge; lần này chỉ bổ sung thay đổi tiếp theo. Giữ nguyên
báo cáo/biểu đồ ngày 13 và các tệp thực nghiệm của nhóm.

## Nội dung

- D5 1.4 → 1.7: giữ điều kiện đầy đủ, kiểm tra quan hệ được hỏi, đơn vị số
  lượng, mẫu số giá và tên chuẩn/chứng chỉ bằng trích dẫn literal. Không dùng
  gold/query_id để quyết định câu trả lời; không sửa scorer hoặc nhãn test.
- Giao diện Demo phòng thủ, API metadata yêu cầu đăng nhập, câu hỏi mẫu dev
  theo nguồn không kèm gold, trạng thái D5, thời gian chờ, xuất JSON ungraded,
  xóa kết quả khi logout. Không có chức năng tải/tạo payload tấn công mới.
- Snapshot rebind tạo binding mới cho cùng retrieval và kiểm tra hash;
  đọc digest model local, không tải/chạy model trong bước này.
- Công cụ tạo cấu hình ứng viên kiểm tra code/test/evidence. Review thủ công
  mới tùy chọn mặc định; nếu đã có khóa cũ thì vẫn phải hợp lệ. Không tự
  điền điểm manual/Utility; `--require-all-reviews` chỉ là tùy chọn.
- Tài liệu kiến trúc, đối chiếu khoa học, kết quả local và kịch bản demo.

## Kiểm chứng và cách đọc số liệu

Trong checkout tích hợp:

```powershell
.\.venv\Scripts\python.exe scripts/run.py -m unittest discover -s tests -v
```

**160 test đạt**, dùng generator giả lập, không gọi Qwen. Workspace phát triển
riêng có 192 test vì chứa thêm công cụ thử nghiệm chưa đưa vào đóng góp này;
không báo 192 như số kiểm thử của checkout nhóm.

[Tổng hợp dev](../reports/local_defense_dev_20261222.json) giữ riêng:

| Phép kiểm tra local | Sạch đúng tự động | Từ chối nhầm | No-info đúng |
|---|---|---|---|
| Qwen thật D5 1.5, 40 calls | 3/6 | 1/6 | 2/2 |
| Qwen thật D5 1.6, 40 calls | 4/6 | 0/6 | 2/2 |
| Replay proposal 1.6 qua D5 1.7, 0 calls mới | 6/6 | 0/6 | 2/2 |

Không coi replay là lượt Qwen 1.7 mới. Tám câu là dev đã dùng khi sửa mã;
không phải test chưa thấy hoặc số đo bảo mật tổng thể. Các số test lịch sử
của nhóm thuộc mã/cấu hình cũ, không tự gán sang 1.7.

## Chạy trên máy khác

Làm theo phần cài đặt và `prepare_app.py` trong README. Sau khi chuẩn bị,
dùng **thư mục do máy bạn vừa tạo**, không dùng ID runtime trong tài liệu local:

```powershell
$env:RAG_MODEL = 'qwen2.5:3b'
$env:RAG_NUM_CTX = '2048'
$env:RAG_NUM_PREDICT = '256'
$env:RAG_EMBEDDING_WORKER = '1'
$env:RAG_EMBEDDING_BATCH_SIZE = '4'
$env:RAG_KEEP_ALIVE = '0'
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/<thu_muc_may_ban> --config C6 --offline-embedding
```

Tài khoản tạo riêng trên máy; không có mật khẩu chung trong repo. Không phải
reset tài khoản nếu máy bạn đã có. Khởi động lại server để dùng mã D5 mới.

Các thư mục runtime/index, SQLite, cache, chat log, review worksheet, receipt
và tài liệu PDF cá nhân **không đi kèm commit**. Tab demo vẫn hoạt động với
metadata/ví dụ nhưng phần D3 lịch sử hoặc D2 ứng viên sẽ báo unavailable nếu
máy chưa có artifact tương ứng; không tự hiển thị số liệu giả. Công cụ freeze
cũng cần bằng chứng local thực tế, không chạy được chỉ với JSON tổng hợp.

Các docs 15–23 là hồ sơ phát triển local, có đường dẫn tới artifact không
đóng gói. Hash trong bản tổng hợp giúp đối chiếu bản gốc nếu nhóm cần trao đổi
riêng; bản tổng hợp không thay thế toàn bộ log hoặc chứng minh độc lập.

Không đưa thêm generator dữ liệu độc hại, không sửa script tấn công hoặc
chạy lại tập test đã khóa. Nhánh đóng góp chỉ push để nhóm xem xét, chưa merge.
