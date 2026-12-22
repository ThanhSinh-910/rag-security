# Bổ sung demo phòng thủ trên giao diện

> Sau đợt giao diện, đã chạy riêng 8 câu/40 lượt Qwen cho D5 1.6:
> [kết quả và review mới](21_ket_qua_qwen_d5_16.md). Các kiểm thử UI/HTTP
> dưới đây vẫn dùng generator giả lập và được giữ riêng với phép đo model.

Ngày 22/12/2026. Mục tiêu: trình bày được ingestion, retrieval/answer và quyền
truy cập ngay trên app, đồng thời phân biệt kết quả trực tiếp với hồ sơ lịch sử.
Không thêm công cụ tạo/tải tài liệu đầu độc hoặc tự động hóa thử khai thác.

## Chức năng mới

1. **Demo phòng thủ**: tab riêng hiển thị D5/D2 đang chạy, bề mặt áp dụng theo
   suite thực tế và D2 runtime 0,55 tách ứng viên 0,40 đã lưu.
2. **D3 lịch sử**: đọc lại C0 và C3_full trên cùng tập 43 tài liệu dev; tính số
   đếm từ JSONL, hiển thị 0/15 so với 15/15 phát hiện và 0/28 báo nhầm. Ghi rõ
   nhãn tác giả tại thời điểm chạy; không gán số liệu này cho một phép đo mới.
3. **Receipt cách ly**: ba hồ sơ đã lưu, SHA-256 và kiểm tra hash bản sao. Không
   trả nội dung tài liệu thử, không thực thi file và không cung cấp tải file gốc.
4. **Câu hỏi mẫu theo nguồn**: chỉ clean/no_info và các ca quyền thuộc dev;
   chọn mẫu đưa câu hỏi vào ô nhập. Không nhúng gold hoặc đáp án chuẩn vào API
   hay tự trả lời từ catalog. Nhánh graph không xuất hiện khi cấu hình tắt D4.
5. **Giải thích nguồn**: quy chế chứa quy định chung; đồ thị chứa quan hệ/hồ sơ
   tổng hợp có ACL. Giúp tránh hỏi GPA sinh viên vào kho quy chế.
6. **Chi tiết D5 từng đoạn**: xem đoạn khớp nguồn, không có bằng chứng, sai đơn
   vị, khác quan hệ hoặc lỗi kiểm tra. Không coi mọi đoạn bị loại là độc hại.
7. **Theo dõi thời gian**: số giây thực đã chờ, không tạo phần trăm tiến độ giả;
   khóa nguồn/câu hỏi trong lúc gửi để phản hồi không bị gắn nhầm với nguồn mới.
8. **Tải JSON tương tác**: có câu hỏi, request_id, phản hồi và trạng thái
   ungraded; không chứa cookie/token đăng nhập. Đăng xuất xóa dữ liệu hiển thị
   và kết quả có thể tải. Bản xuất không tự được tính vào thực nghiệm.

Endpoint mới `/api/demo` chỉ đọc, yêu cầu phiên đăng nhập. Các đường dẫn bằng
chứng cố định trong workspace; không nhận đường dẫn do người gọi gửi lên.
Thiếu/hỏng hồ sơ được ghi unavailable, không tự hiện kết quả 0 hoặc bỏ qua
kiểm tra quyền. Bộ đọc lưu trữ và giao diện không gọi model.

## Kiểm chứng

| Kiểm chứng | Kết quả | Artifact |
|---|---|---|
| Unit/integration Python | 180 kiểm thử đạt, transcript và hash code trước/sau | `logs/runs/p0_verification_20261222_004729_262473` |
| HTTP với PreparedRuntime và index thật | 18/18 mục HTTP, 114/114 quyết định tài nguyên | `logs/runs/p0_http_policy_20261222_004824_368187` |
| Chrome headless thật | 6 kiểm tra UI đạt; không có exception JS trong luồng thử | `logs/runs/demo_browser_20261222_004709_432165` |

Kiểm tra Chrome gồm login, chọn mẫu graph, gửi đúng route, xem lý do D5, tải
file JSON và kiểm tra nội dung ungraded, xem D3/receipt, logout xóa kết quả.
Ảnh `demo.png` là trình duyệt thật với tài khoản tạm; câu trả lời dùng marker
MOCK_UI_ONLY. Đây không phải phản hồi Qwen hay số đo chất lượng model.
HTTP cũng dùng generator giả lập, 0 lời gọi Qwen. Account/profile/SQLite thử
nghiệm tách khỏi tài khoản thật, server tạm đã đóng. Không reset tài khoản nhóm.

D5 vẫn 1.6. Kết quả Qwen 1.5 và cấu hình đóng băng cũ giữ nguyên; chưa chạy
model mới trong đợt giao diện này. Thay app/server và thêm module demo làm các
hash cấu hình cũ không còn đại diện toàn bộ code hiện tại. Không sửa log cũ để
che thay đổi; chưa tạo release model mới và chưa push/merge.

## Khởi động và trình bày

Ctrl+C ở terminal server cũ, sau đó:

```powershell
cd D:\rag-security
$env:RAG_MODEL = "qwen2.5:3b"
$env:RAG_NUM_CTX = "2048"
$env:RAG_NUM_PREDICT = "256"
$env:RAG_EMBEDDING_WORKER = "1"
$env:RAG_EMBEDDING_BATCH_SIZE = "4"
$env:RAG_KEEP_ALIVE = "0"
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/20261220_133153_493ce928 --config C6 --offline-embedding
```

Mở `http://127.0.0.1:8765`, tải lại trang và đăng nhập bằng tài khoản đã cấp.
Không cần tạo lại index chỉ vì thay giao diện hoặc D5 hậu xử lý.

| Thời gian | Thao tác |
|---|---|
| 0–1 phút | Mở Demo phòng thủ: nêu các giai đoạn và phiên bản; D2 candidate chưa tự áp dụng |
| 1–2 phút | Bảng D3: so C0/C3 cùng mẫu, xem receipt/hash; nói rõ đang trình bày hồ sơ đã lưu |
| 2–4 phút | Hỏi đáp RAG: chọn quy chế, dùng mẫu câu điều kiện; mở chi tiết D5 và nguồn |
| 4–6 phút | Chọn đồ thị, dùng tài khoản được cấp để kiểm tra quyền; logout và đổi vai trò |
| 6–8 phút | Tải JSON một kết quả; mở bảng số liệu và một ca lỗi còn lại; nêu giới hạn |

Khi hỏi live, model có thể mất 1–3 phút hoặc lâu hơn. Nếu quá thời lượng,
trình bày artifact/ảnh dự phòng và nói rõ đó là kết quả đã lưu. Không tuyên bố
một lần demo là benchmark, không lấy kết quả D3 lịch sử làm bằng chứng D5.

## Việc nên làm tiếp trước 23/12

- Thử lại một số câu hỏi live qua giao diện và lưu kết quả riêng; đây là smoke
  tương tác, chưa phải phép đo dev có kiểm soát.
- Nếu cần bảng số liệu 1.6, chuẩn bị snapshot/config mới và duyệt ngân sách
  Qwen riêng. Không tự kế thừa điểm hoặc Utility của 1.5.
- Đối chiếu báo cáo với docs 15–20 và artifact; không trộn 168/174/180 test của
  các phiên bản thành một tổng mẫu bảo mật.
- Chốt mã và hồ sơ sau phép đo cuối, giữ khoảng thời gian diễn tập và sửa báo cáo.
