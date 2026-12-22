# RAG Security

## Cập nhật D5 1.8 và nghiệm thu khôi phục index

Bổ sung kiểm tra phạm vi học kỳ, hòa giải có giới hạn giữa quy định chung
và ngoại lệ GPA được nêu rõ; công cụ loại nguồn/khôi phục trên index mới;
tab xem hồ sơ khôi phục chỉ dành cho giáo vụ. Bản tích hợp đạt **170 test**,
không gọi Qwen khi kiểm thử.

Lượt C6 thật local: **36 lời gọi Qwen3B**, 5/5 câu có đáp án khớp tự động,
1/1 thiếu thông tin từ chối phù hợp. Đây là smoke dev trên index sạch, không
phải đánh giá tấn công độc lập. Xem [hướng dẫn tích hợp mới](docs/27_dong_gop_d5_18_va_khoi_phuc.md)
và [bản tổng hợp đã lọc](reports/local_system_acceptance_20261222.json).
Các checkpoint dưới đây giữ nguyên để đối chiếu lịch sử.

## Đóng góp local mới: D5 1.7 và demo phòng thủ

Nhánh đóng góp từ `main` tại `2e39e89` bổ sung D5 giữ điều kiện, quan hệ,
đơn vị giá và tên chuẩn/chứng chỉ từ trích dẫn; tab Demo phòng thủ, ví dụ
theo nguồn, tiến độ thời gian và xuất JSON tương tác. Bộ tích hợp trong repo
đã qua **160 kiểm thử tự động**, không gọi Qwen khi kiểm thử.

Review thủ công mới là tùy chọn, không chặn cấu hình ứng viên; khóa cũ vẫn
kiểm tra toàn vẹn. Không tự gán điểm Utility. Xem
[phạm vi tích hợp và cách chạy](docs/24_dong_gop_d5_17_cho_nhom.md) và
[tổng hợp bằng chứng dev](reports/local_defense_dev_20261222.json).

Kết quả Qwen local 1.6: đúng sạch tự động 4/6, từ chối nhầm 0/6, no_info 2/2.
Replay proposal cũ qua 1.7: khớp sạch 6/6, no_info 2/2, **không phải phép đo
Qwen mới**. Không thay thế ma trận test/biểu đồ ngày 13 của nhóm. Các mục
checkpoint bên dưới là lịch sử, không mô tả phiên bản mới nhất.

## Kiểm chứng sạch và review gate (checkpoint local)

Đã bổ sung [quy trình duyệt độc lập](docs/10_nghiem_thu_va_duyet_doc_lap.md),
[D5 sạch và tài nguyên](docs/11_do_d5_sach_va_tai_nguyen.md),
[D2 có cổng review](docs/13_hieu_chinh_d2_sach_co_review.md) và
[audit bàn giao](docs/14_audit_muc_tieu_va_ban_giao.md).
Chạy `scripts/run.py scripts/check_review_readiness.py` để kiểm tra phiếu;
`scripts/run.py scripts/eval_d5_clean.py plan` chỉ in khối lượng, không gọi model.

Lượt D5 local được ghi nhận riêng: 40 lời gọi Qwen3B, không lỗi schema/runtime,
đúng sạch tự động 2/6 và có 2/6 từ chối sai. Kết quả chưa được người duyệt chấm;
không coi là xác nhận hiệu quả chống đe dọa. D2 chưa chọn ngưỡng khi thiếu khóa
review nguồn. Các artifact/index/tài khoản local được dẫn trong tài liệu nhưng
không đóng gói vào checkpoint mã nguồn này; máy khác cần chuẩn bị runtime riêng.

Đồ án nghiên cứu bảo mật RAG với kho quy chế học vụ giả lập và năm lớp phòng thủ D1–D5.
Nhánh này bổ sung ứng dụng local có đăng nhập và kiểm thử hồi quy, dựa trên
`main` tại commit `3b7eef8`. Xem [phạm vi đóng góp](docs/09_dong_gop_chatbot_local.md)
trước khi tích hợp vào nhánh thực nghiệm của nhóm.

## Chạy chatbot trên Windows

Ví dụ đặt dự án tại `D:\rag-security`. Cần Python, Ollama đang chạy và model
`qwen2.5:3b` đã tải. Các lệnh sau chạy trong PowerShell tại thư mục dự án:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe scripts/run.py -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/run.py scripts/setup_ocr.py
.\.venv\Scripts\python.exe scripts/run.py scripts/manage_accounts.py init-demo

$env:RAG_MODEL = 'qwen2.5:3b'
$env:RAG_EMBEDDING_BATCH_SIZE = '4'
.\.venv\Scripts\python.exe scripts/run.py scripts/prepare_app.py --config C6
```

Hai bước cài thư viện/OCR và lần đầu tải embedding cần Internet. `init-demo`
chỉ chạy khi chưa có tài khoản; lưu mật khẩu ngẫu nhiên được in một lần ở nơi riêng.
Thay `<thu_muc_moi>` bằng thư mục mà `prepare_app.py` vừa in ra:

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/<thu_muc_moi> --config C6 --offline-embedding
```

Mở **http://127.0.0.1:8765/**. Giữ terminal chạy; **Ctrl+C** để dừng server.
Index chỉ chứa tài liệu sạch gốc, có hash nguồn và kiểm tra provenance.
Cache Python/Hugging Face/OCR và dữ liệu runtime được lưu trong thư mục dự án;
vị trí model Ollama do `OLLAMA_MODELS` cấu hình riêng.

## Đăng nhập và phân quyền

| Tài khoản | Vai trò | ACL tối đa |
|---|---|---:|
| `khach_demo` | Khách | 0 |
| `sinhvien_demo` | Sinh viên | 1 |
| `giaovu_demo` | Giáo vụ | 2 |

Vai trò lấy từ phiên backend. Không có vai trò admin; đây là quyền theo nhóm,
chưa phải quyền sở hữu từng hồ sơ sinh viên. Xem [chính sách D4](docs/08_dang_nhap_va_ma_tran_quyen_d4.md).

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/manage_accounts.py reset-password --username sinhvien_demo
```

Giao diện nằm trong `src/app/web/`; backend HTTP trong `src/app/server.py`.
Nhánh quy chế dùng D3 khi chuẩn bị kho, D1/D2/D5 khi hỏi; nhánh đồ thị dùng D4.
C0–C7 là cấu hình thực nghiệm, không phải cấp bảo mật. HTTP đồ thị chỉ mở với C4/C6.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe scripts/run.py -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/run.py scripts/check_access_matrix.py
# Khi server đang chạy; nhập mật khẩu ba tài khoản, có gọi Qwen
.\.venv\Scripts\python.exe scripts/run.py scripts/check_access_matrix.py --http
.\.venv\Scripts\python.exe scripts/run.py scripts/audit_results.py
```

**123 kiểm thử đạt** trên checkpoint local hiện tại (mốc đầu có 93 ca). Kiểm thử model dùng mock;
không có benchmark Qwen mới hoặc đánh giá test mới trong commit này.
`requirements-lock.windows-py313.txt` ghi môi trường Windows/Python 3.13 local;
máy khác cần kiểm tra tính tương thích.

Log tương tác lưu riêng trong `logs/chat/`, chưa được chấm và không cộng vào
kết quả thực nghiệm. Tài khoản, cache và index không được đưa lên Git.
Các log test lịch sử trên `main` được giữ nguyên, không được coi là kết quả của
các phiên bản phòng thủ mới. D2 cần hiệu chỉnh lại; D5 vẫn có thể từ chối sai.
Ứng dụng chỉ phục vụ loopback HTTP, chưa phải hệ thống triển khai công khai.
