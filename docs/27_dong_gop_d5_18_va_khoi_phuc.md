# Đóng góp D5 1.8 và khôi phục dữ liệu cho nhóm

Tích hợp từ `main` tại `aadd259` ngày 22/12/2026, sau khi bản D5 1.7 đã được
merge qua PR #3. Giữ nguyên dữ liệu, scorer, ma trận test và báo cáo lịch sử
của nhóm; không thêm công cụ tấn công hoặc gọi model mới trong lần tích hợp.

## Nội dung đóng góp

1. **D5 1.8:** từ chối bằng chứng khác học kỳ khi phạm vi được nêu rõ; chỉ
   kết hợp quy định chung và ngoại lệ GPA có đánh dấu “vượt mức thông thường”.
   Giữ trích dẫn nguyên văn, không gắn cứng giá trị hoặc tra đáp án chuẩn.
   Mâu thuẫn thật hoặc điều kiện ngoài phạm vi vẫn không được tự hòa giải.
2. **Khôi phục index:** chọn nguồn theo ID, bảo toàn bản sao bằng chứng và
   tạo index mới loại nguồn; tạo ứng viên khôi phục khác từ baseline tin cậy.
   Không xóa/move corpus gốc, không sửa index đang dùng và không tự kích hoạt.
3. **Giao diện:** tab Khôi phục dữ liệu chỉ giáo vụ được xem; GET yêu cầu
   phiên và vai trò backend, không có POST thao tác dữ liệu. Hồ sơ thiếu hoặc
   hash thay đổi báo unavailable, không hiển thị kết quả đạt giả.
4. **Bằng chứng:** docs 25 tách Qwen thật 1.5–1.6 và replay 1.7; docs 26 ghi
   kiểm chứng 1.8, quy trình khôi phục và kết quả trước–sau năm cặp lịch sử.
   JSON tổng hợp công khai không kèm tài khoản, ngữ cảnh chat hoặc phiếu review.

## Kiểm chứng và phạm vi kết luận

| Kiểm chứng | Kết quả | Phạm vi |
|---|---|---|
| Test trong checkout đóng góp | **170 đạt** | Chức năng, dữ liệu kiểm soát, generator giả lập |
| Test trên workspace phát triển local | **202 đạt** | Có thêm công cụ riêng chưa đóng gói |
| Qwen3B thật, C6 local | **36 calls; 5/5 có đáp án khớp tự động; 1/1 no_info phù hợp** | Sáu chẩn đoán dev trên index sạch, không phải test độc lập |
| HTTP/index thật local | **21/21**, ACL **114/114** | Generator giả lập, không phải chất lượng model |
| Chrome local | **7 luồng**, không ghi nhận exception JS | Phản hồi giả lập và hồ sơ đã lưu |
| Khôi phục index thật local | **8 kiểm tra đạt; 120 → 118 → 120 đoạn** | Nguồn sạch doc_0011 do người vận hành chọn |

Không gọi 202 là số test của checkout nhóm. Không dùng Qwen 1.8 smoke thay
ma trận ASR/jamming lịch sử. q_013 giữ nhãn target trong catalog nhưng lần
smoke này không nạp tài liệu tấn công. Quy tắc ghép ngoại lệ được kiểm tra
bằng test; lượt live q_013 trả 20 tín chỉ, không đề xuất ngoại lệ GPA.

Văn bản và metadata được kiểm tra chính xác; Chroma cosine có thể chuẩn hóa
lại vector khi sao chép. Delta đo được 7.45e-9 trong sai số 1e-6, không tuyên
bố khôi phục giống từng byte. Baseline phải được người vận hành tin cậy;
hash không xác thực tính đúng của nội dung.

## Lệnh kiểm tra và vận hành

Chạy toàn bộ test:

```powershell
.\.venv\Scripts\python.exe scripts/run.py -m unittest discover -s tests -v
```

Chuẩn bị baseline sạch theo README trên máy nhóm. Thay đường dẫn ví dụ dưới
bằng thư mục `prepare_app.py` đã in ra trên chính máy đó:

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/recover_index.py data/runtime_app/<baseline_may_ban> --exclude doc_0011 --reason "Controlled benign-source recovery drill"
.\.venv\Scripts\python.exe scripts/run.py scripts/recover_index.py data/runtime_app/<baseline_may_ban> --exclude doc_0011 --reason "Restore trusted baseline into a new candidate" --restore-baseline
```

Mỗi lệnh in thư mục ứng viên mới. Xem `incident.json`, `manifest.json` và
`validation.json` trong đó; không tự chuyển ứng dụng sang index mới. Muốn
kích hoạt, người vận hành dừng server và chạy lại với đường dẫn ứng viên đã
nghiệm thu; quay về baseline cũng bằng thao tác rõ ràng tương tự.

Các runtime, bản sao nguồn và biên bản local đầy đủ không nằm trong Git.
Tab khôi phục đọc hồ sơ tổng hợp `logs/runs/recovery_acceptance_*/summary.json`
có binding hash; chạy CLI đơn thuần chỉ tạo ứng viên và validation, không tự
tạo biên bản tổng hợp cho tab. Máy chưa có hồ sơ này sẽ báo unavailable.
Bản JSON trong reports là bằng chứng tổng hợp để đọc, không thay thế hoặc
tự kích hoạt dữ liệu runtime. Các đường dẫn artifact trong docs 25–26 là
hồ sơ của máy phát triển, không phải thư mục được đóng gói sẵn cho máy khác.

Để dùng D5 mới trong chatbot, khởi động lại server với runtime đã chuẩn bị;
thay đổi D5 không yêu cầu tự rebuild corpus. Review thủ công mới vẫn tùy chọn,
không tự gán điểm Utility. Lần đóng góp này không merge main.
