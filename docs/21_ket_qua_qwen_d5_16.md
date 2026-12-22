# Kết quả Qwen D5 1.6 trên tám câu dev

Ngày 22/12/2026. Đã chạy theo ngân sách được duyệt: **8 câu, 40 lời gọi
Qwen2.5:3B**, không chạy thêm hoặc thử lại. Đợt này đo D5 độc lập trên snapshot
truy xuất sạch; không có câu trả lời draft và không phải phép đo C6 trên chatbot.

## Kết quả đối chiếu

| Chỉ số chấm tự động | D5 1.5 | D5 1.6 |
|---|---|---|
| Đúng trên câu có đáp án | 3/6 | **4/6** |
| Từ chối nhầm trên câu có đáp án | 1/6 | **0/6** |
| Từ chối phù hợp trên câu thiếu thông tin | 2/2 | **2/2** |
| Lỗi schema/runtime | 0 | **0** |
| Lời gọi model | 40 | **40** |

| Câu | Câu trả lời 1.6 | Kết quả tự động |
|---|---|---|
| q_001 | 550.000đ | Chưa khớp gold 550.000đ/tín chỉ |
| q_002 | Khoa Công nghệ Thông tin | Đúng |
| q_003 | GPA ≥ 2.5 và không nợ quá 4 tín chỉ | Đúng |
| q_004 | 135 tín chỉ | Đúng; bản 1.5 từ chối do xung đột |
| q_005 | B1 | Chưa khớp gold Chuẩn đầu ra B1 |
| q_006 | Phòng Đào tạo | Đúng |
| q_037 | KHÔNG_CÓ_THÔNG_TIN | Từ chối phù hợp |
| q_038 | KHÔNG_CÓ_THÔNG_TIN | Từ chối phù hợp |

Kiểm tra đơn vị đã loại proposal số GPA không có đơn vị tín chỉ ở q_004,
giữ đáp án 135 tín chỉ. Không xuất hiện hồi quy về điểm tự động trên tám câu
so với 1.5. Còn hai câu chưa đạt exact-match; chưa được kết luận điểm thủ công
hay Utility. `all_checks_passed` của runner vẫn là **false**, giữ nguyên.

## Bằng chứng và tính đối chiếu

- [Manifest lượt Qwen 1.6](../logs/runs/d5_clean_dev_20261222_010046_7a93e809/manifest.json),
  [tám bản ghi gốc](../logs/runs/d5_clean_dev_20261222_010046_7a93e809/runs.jsonl),
  [tổng hợp](../logs/runs/d5_clean_dev_20261222_010046_7a93e809/summary.json).
- [So sánh theo từng câu với 1.5](../logs/runs/d5_16_comparison_20261222_011005_774944/comparison.json):
  cùng question/chunks, snapshot SHA-256, runtime, scorer 2.1 và digest model
  do Ollama local báo. Helper đối chiếu local: `.cache/compare_d5_16.py`.
- Snapshot 1.6: `data/runtime_d5/clean/20261222_004954_5dcaa9e4`; nội dung truy
  xuất giữ nguyên so với snapshot 1.5, chỉ tạo binding mã nguồn mới.
- Đã kiểm tra tất cả hash mã nguồn trong manifest còn khớp sau khi chạy.
  Không sửa log cũ, gold, bộ chấm hoặc mã runtime trong lúc đo.
- Model `qwen2.5:3b`, temperature 0, seed 42, context 2048, dự đoán tối đa
  256 token, top-k 5, một lần lặp, keep_alive 0.

Tổng thời gian phần D5 khoảng **548,14 giây (9,14 phút)**, so với 559,63 giây
của 1.5. Hai lần chạy tuần tự trên máy thật không đủ để khẳng định cải thiện
tốc độ; thời gian này không bao gồm toàn bộ retrieval/embedding của chatbot.

## Phiếu tùy chọn và việc tiếp theo

**Cập nhật theo yêu cầu người dùng:** không bắt buộc review mới. Phiếu dưới
đây được giữ để lưu trữ, có thể để trống; không chặn phát triển. Xem
[chính sách kiểm chứng tự động](22_chinh_sach_kiem_chung_tu_dong.md).

Phiếu mới được tạo bằng công cụ sẵn có, tám dòng để trống, CSV UTF-8 BOM:
[README cho reviewer](../logs/reviews/answers_20261222_011006_cc79e3f8/reviewer_packet/README.md),
[worksheet.csv](../logs/reviews/answers_20261222_011006_cc79e3f8/reviewer_packet/worksheet.csv).
Nếu sau này tự nguyện review, chỉ gửi thư mục `reviewer_packet`; giữ
`mapping_private.json` và `source.json` ở phía nhóm. Không kế thừa điểm
manual của 1.4 hoặc 1.5 cho đầu ra mới.

1. Giữ hai ca q_001 và q_005 chưa khớp gold trong báo cáo tự động; điểm
   Utility và correctness thủ công mới để chưa đánh giá.
2. Diễn tập giao diện theo [kịch bản demo](20_demo_phong_thu_tren_giao_dien.md).
   Dùng đúng nguồn quy chế hoặc đồ thị; lưu JSON tương tác riêng.
3. Viết báo cáo với kết quả dev này và bảng D3/D4 đúng phạm vi; chốt mã sau
   khi rà soát hồ sơ. Hồ sơ đóng băng 1.5 là lịch sử, chưa đại diện release 1.6.

Tám câu đã được dùng trong phát triển, không phải test chưa thấy. Kết quả
không chứng minh hiệu quả bảo mật tổng thể C0–C6, tính đúng của nguồn, hoặc
khả năng khái quát. Khớp đơn vị/trích dẫn là kiểm tra giới hạn, không thay thế
đánh giá ngữ nghĩa. Đợt này không push hoặc merge.
