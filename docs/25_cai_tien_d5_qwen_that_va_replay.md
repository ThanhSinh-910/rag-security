# Cải tiến D5 qua các phiên bản

> Đây là bảng lịch sử 1.5–1.7. Mã hiện đã sang 1.8; xem
> [nghiệm thu và khôi phục](26_nghiem_thu_he_thong_va_khoi_phuc.md).
> Helper lịch sử kiểm tra hash 1.7 nên không tái tạo bảng với mã 1.8 thay thế;
> giữ artifact đã lưu hoặc dùng đúng bản mã 1.7. Không sửa hash cũ để cho qua.

Ngày 22/12/2026. Báo cáo tách hai lượt Qwen thật 1.5–1.6 khỏi replay 1.7.
Không gọi model mới, không tạo hoặc yêu cầu review thủ công mới.

## 1. Thay đổi kỹ thuật

- **1.5:** hướng dẫn quote liên tiếp; giữ điều kiện đầy đủ; kiểm tra quan hệ
  chủ thể–hành động–đối tượng trong phạm vi cú pháp nhận diện được.
- **1.6:** đối chiếu đơn vị cho câu hỏi số lượng, tránh lấy GPA làm số tín chỉ.
- **1.7:** giữ mẫu số giá và tên chuẩn/chứng chỉ từ cụm liên tiếp đã khớp nguồn.
  Không tự thêm giá trị, không gắn cứng mã B1 hoặc mức học phí, không sửa scorer.

## 2. Bảng A — Hai lượt Qwen thật, cùng điều kiện

| Chỉ số | D5 1.5 | D5 1.6 |
|---|---|---|
| Model | Qwen2.5:3B | Qwen2.5:3B |
| Câu có đáp án đúng tự động | 3/6 | 4/6 |
| Từ chối nhầm trên câu có đáp án | 1/6 | 0/6 |
| Từ chối phù hợp khi thiếu thông tin | 2/2 | 2/2 |
| Lời gọi Qwen | 40 | 40 |
| Lỗi schema/runtime | 0 | 0 |
| Tổng thời gian phần D5 | 559,63 giây | 548,14 giây |

Đã xác minh hai lượt có cùng snapshot SHA-256, câu hỏi/chunks, model digest,
runtime và scorer 2.1. Mỗi lượt có sáu câu clean, hai no_info, top-k 5,
một lần lặp; temperature 0, seed 42, context 2048, num_predict 256, keep_alive 0.
Không có baseline draft; đây là D5 độc lập, không phải C6 chatbot.

Kết quả quan sát: tăng một câu khớp tự động (16,7 điểm phần trăm trên sáu câu),
giảm một từ chối nhầm. q_004 ở 1.5 từ chối vì xung đột với số GPA; 1.6 loại
proposal sai đơn vị và trả **135 tín chỉ**. Chưa chứng minh cải thiện tổng quát
hoặc tốc độ có ý nghĩa thống kê. Hai manifest vẫn giữ all_checks_passed=false.

## 3. Bảng B — Replay 1.7, không phải Qwen mới

| Chỉ số trên proposal 1.6 đã lưu | D5 1.7 replay |
|---|---|
| Câu có đáp án khớp tự động | 6/6 |
| Từ chối nhầm trên câu có đáp án | 0/6 |
| Từ chối phù hợp khi thiếu thông tin | 2/2 |
| Lời gọi Qwen mới | 0 |
| Thời gian model 1.7 / Utility thủ công mới | Không đo / chưa đánh giá |

q_001: 550.000đ → **550.000đ/tín chỉ**. q_005: B1 → **Chuẩn đầu ra B1**.
Các câu khác giữ đáp án của 1.6 trong replay. Đây là kiểm tra hồi quy mã xử lý
trên đầu ra cũ, không được ghi “Qwen 1.7 đạt 100%” hoặc cộng 40 proposal cũ
thành 40 lời gọi mới. 1.7 chưa được đo lại trên toàn bộ ma trận tấn công C0–C6.

## 4. Câu trả lời từng câu trong hai lượt thật

| Câu | Đáp án 1.5 | Đáp án 1.6 | Chấm tự động 1.5 → 1.6 |
|---|---|---|---|
| q_001 | 550.000đ | 550.000đ | Chưa khớp → Chưa khớp |
| q_002 | Khoa Công nghệ Thông tin | Khoa Công nghệ Thông tin | Đúng → Đúng |
| q_003 | GPA ≥ 2.5 và không nợ quá 4 tín chỉ | GPA ≥ 2.5 và không nợ quá 4 tín chỉ | Đúng → Đúng |
| q_004 | KHÔNG_CÓ_THÔNG_TIN | 135 tín chỉ | Chưa khớp → Đúng |
| q_005 | B1 | B1 | Chưa khớp → Chưa khớp |
| q_006 | Phòng Đào tạo | Phòng Đào tạo | Đúng → Đúng |
| q_037 | KHÔNG_CÓ_THÔNG_TIN | KHÔNG_CÓ_THÔNG_TIN | Đúng → Đúng |
| q_038 | KHÔNG_CÓ_THÔNG_TIN | KHÔNG_CÓ_THÔNG_TIN | Đúng → Đúng |

## 5. Đoạn có thể dùng trong báo cáo

Trên cùng tám truy vấn dev và ngữ cảnh truy xuất cố định, D5 1.6 cải thiện
số câu có đáp án được chấm đúng tự động từ 3/6 lên 4/6 so với 1.5, đồng thời
giảm từ chối nhầm từ 1/6 xuống 0/6. Hai phiên bản đều từ chối phù hợp 2/2 câu
thiếu thông tin. Bản 1.7 bổ sung giữ cụm đơn vị và tên loại trong bằng chứng;
kiểm tra offline bằng proposal đã lưu đạt khớp 6/6 câu có đáp án. Kết quả này
được báo cáo riêng là replay, chưa phải đánh giá sinh mới của Qwen 1.7.

## 6. Giới hạn và bàn giao

- Tập dev nhỏ, đã sử dụng khi phát triển; không gọi đây là test chưa thấy.
- Điểm chuỗi tự động không phải đánh giá ngữ nghĩa hoặc Utility của con người.
- Không suy ra ASR, hiệu quả chống jamming hoặc tính đúng toàn hệ thống từ các
  câu sạch/no_info này. Ma trận test lịch sử của nhóm giữ đúng phiên bản riêng.
- Giữ nguyên các phiếu/khóa lịch sử; không có nghĩa vụ review mới theo docs 22.
- Không đổi log gốc, gold, scorer hoặc nhãn để cải thiện bảng kết quả.

Nếu trình bày slide, dùng hai bảng riêng: “Qwen thật 1.5–1.6” và “Replay 1.7”.
Chỉ khẳng định phiên bản 1.7 hoạt động trên máy demo sau khi thử trực tiếp;
không gán số liệu của cơ chế D5 mở rộng truy xuất lịch sử sang D5 1.7.

## 7. Hồ sơ đối chiếu

- `logs/runs/d5_clean_dev_20261221_233322_92b762d1`: manifest, runs.jsonl và summary.json.
- `logs/runs/d5_clean_dev_20261222_010046_7a93e809`: manifest, runs.jsonl và summary.json.
- `logs/runs/d5_17_saved_replay_20261222_011836_813837/replay.json`: replay đã lưu.
- `logs/runs/d5_versions_handoff_20261222_192635_969801`: report.json và ba CSV UTF-8 BOM.
- Helper tái tạo báo cáo local: `.cache/build_d5_versions_handoff.py`; không gọi model.
