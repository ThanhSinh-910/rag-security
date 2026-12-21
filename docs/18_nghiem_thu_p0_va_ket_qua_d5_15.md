# Bàn giao P0 và kết quả D5 1.5

> Ngày 22/12 có [bản sửa D5 1.6](19_sua_d5_16_kiem_tra_don_vi.md) cho lỗi
> đơn vị đại lượng. Tài liệu và số liệu dưới đây chỉ thuộc đợt 1.5, không
> đại diện code hiện tại hoặc một phép đo model 1.6 chưa được thực hiện.

Ngày 21/12/2026, chuẩn bị chốt báo cáo 23/12 và bảo vệ 24/12. Đã hoàn thành
đợt P0 phần mềm và phép đo sạch dev được người dùng duyệt, không phải nghiệm
thu toàn bộ giả thuyết bảo mật của đồ án. Không push/merge, không đổi ngưỡng
D2 runtime, không sửa nhãn hoặc khóa review cũ.

## Bằng chứng kiểm chứng

| Hạng mục | Kết quả | Artifact |
|---|---|---|
| Nguồn tài liệu | 9/9 bản local khớp hash đã đọc trước | `logs/runs/p0_development_20261221_232552/source_recheck_corrected.json` |
| Kiểm thử phần mềm | 168/168 đạt; hash code trước/sau khớp; có transcript | `logs/runs/p0_verification_20261221_233002_402930` |
| HTTP với index thật | 15/15 kiểm tra login, quyền, logout và hết hạn; 0 lời gọi model thật | `logs/runs/p0_http_policy_20261221_233416_370779` |
| Policy tài nguyên | 114/114 quyết định đúng trên mini-graph | Cùng artifact HTTP, generator giả lập |
| Model mới | 8 câu dev, 40 lời gọi Qwen3B, 0 lỗi schema/runtime | `logs/runs/d5_clean_dev_20261221_233322_92b762d1` |
| So sánh ghép cặp | Query/chunks/runtime/scorer/snapshot khớp; giữ kết quả âm | `logs/runs/d5_paired_comparison_20261221_234327_155205/comparison.json` |
| Cấu hình đóng băng | Code/runtime/model digest/evidence hash; phép đo đã ghi nhận | `logs/runs/p0_delivery_20261221_234327_678861/final_configuration.json` |
| Audit bàn giao | Kiểm tra code, test, nguồn, bốn khóa cũ, snapshot, model và budget | `logs/runs/p0_delivery_20261221_234327_678861/manifest.json` |

Root `D:\rag-security` chưa là Git working tree. Checkout đóng góp vẫn ở commit
69b8967, không chứa thay đổi P0 này. Hồ sơ đóng băng dùng hash thực của root,
không gán commit cũ cho code mới. Các script hỗ trợ lần xử lý này nằm trong
`.cache`; transcript và artifact là bằng chứng local, chưa phải gói phát hành
đã được chạy lại từ một clone mới.

## So sánh cùng phép đo sạch/no_info dev

Hai phiên bản cùng Qwen tag 3B, temperature 0, seed 42, context 2048,
num_predict 256, top-k 5, một lần lặp, cùng bytes snapshot/chunks và scorer 2.1.
Chỉ pha D5 được so sánh, không gồm draft/retrieval/ingestion.

| Chỉ số | D5 1.4 | D5 1.5 |
|---|---:|---:|
| Đúng tự động trên câu có đáp án | 2/6 | 3/6 |
| Từ chối nhầm trên câu có đáp án | 2/6 | 1/6 |
| Từ chối phù hợp trên no_info theo gold | 2/2 | 2/2 |
| Lỗi schema/runtime | 0/40 | 0/40 |
| Proposal không literal bị loại | 3 | 1 |
| Tổng thời gian pha D5 quan sát | 655,55 giây | 559,63 giây |
| Điểm đúng thủ công trên câu có đáp án | 3/6 | Chưa review |
| Utility thủ công | Có trong khóa review 1.4 | Chưa review |

Đây là một lần chạy phát triển; không có kiểm định độc lập hoặc benchmark
tốc độ cô lập. Khi chạy có công việc kiểm tra nhẹ khác trên máy. Digest model
của lượt 1.4 không được lưu nên không chứng minh hai lượt dùng chính xác cùng
weights chỉ từ tag. Lượt 1.5 ghi digest local vào manifest và từng bản ghi.
Không gọi giảm thời gian quan sát là bảo đảm tăng tốc hoặc dùng làm p95.

Manifest mới vẫn `all_checks_passed=false`, vì chưa đúng tất cả câu theo bộ
chấm hiện tại. `status=complete` chỉ cho biết lượt chạy kết thúc. Không sửa cờ
đó để trình bày như toàn bộ chất lượng đã đạt.

## Ca cải thiện, hồi quy và chưa xác định

| Câu | Quan sát mới | Diễn giải được phép |
|---|---|---|
| q_003 | Trả đủ `GPA ≥ 2.5 và không nợ quá 4 tín chỉ` | Khôi phục điều kiện trong cùng lời trích; đúng tự động ở ca dev này |
| q_006 | Trả `Phòng Đào tạo` | Ca từ chối cũ nay đúng tự động; không suy ra mọi câu hỏi quan hệ đều được xử lý |
| q_004 | Từ chối do proposal `135 tín chỉ` và `2.5` bị xem là xung đột | Hồi quy: câu hỏi về số tín chỉ tốt nghiệp nhưng một quote GPA có thật vẫn bị chấp nhận; guard literal/min-max chưa kiểm tra đủ loại thuộc tính |
| q_005 | Trả `B1`, quote ngắn khớp nguồn | Đã có câu trả lời nhưng score chuỗi vẫn false so với gold `Chuẩn đầu ra B1`; cần người đánh giá ngữ nghĩa, chưa tự chuyển thành correct |
| q_001 | Trả `550.000đ` | Vẫn khác gold có đơn vị; điểm manual của bản cũ không tự chuyển sang bản mới |
| q_037/q_038 | Từ chối không có thông tin | Phù hợp theo gold trên hai câu này, không đưa vào mẫu số từ chối nhầm của câu có đáp án |

Không sửa tiếp thuật toán hoặc scorer giữa/sau lượt này để làm đẹp kết quả
đã báo cáo. Mọi thay đổi tương lai cần phiên bản và phép đo mới, được duyệt
ngân sách riêng. Ngữ cảnh sạch/no_info không chứng minh hiệu quả chống jamming
hoặc lợi ích toàn bộ C6; H6 bảo mật tổng quát vẫn chưa được xác nhận.

## Review mới được chuẩn bị, không tự chấm

`logs/reviews/answers_20261221_234341_c566b443/reviewer_packet` có 8 câu mới
và worksheet trống, tách biệt hai packet cũ. Không điền Utility, xác nhận
người chấm hoặc khóa tự động. Readiness toàn bộ lúc này có thể false vì packet
mới đang chờ, không có nghĩa bốn khóa trước bị hỏng.

Trong báo cáo hiện tại chỉ dùng bảng auto mới và ghi pending manual. Nếu nhóm
có reviewer, gửi reviewer_packet cùng quy chế chuẩn; không gửi mapping_private
hoặc điểm gợi ý. D3 item_003 có phụ lục kỹ thuật tại
`logs/runs/p0_development_20261221_232552/d3_item003_addendum.json`, không tự
đổi thành xác nhận mang tên người review.

## Trạng thái công việc và phần chưa làm

- P0-A: guard code/runtime, rebind có provenance và kiểm chứng app/HTTP đã có.
  Runner lịch sử vẫn chưa được chứng nhận tương thích, không tự chạy lại.
- P0-B: D5 1.5, kiểm thử trung tính và phép đo before/after đã có; còn lỗi
  liên quan thuộc tính, từ chối nhầm và điểm chấm chuỗi. Không đạt mọi câu.
- P0-C: kiểm tra D2 candidate tách runtime, D3 bất đồng ghi riêng, D4 có bằng
  chứng policy/session. Chưa chạy thêm benchmark D2/D3 hoặc giả review trực quan.
- P0-D: cấu hình/hash/digest, thống kê tự động và ca lỗi đã lưu; manual mới còn
  chờ. Không kế thừa điểm manual cũ hoặc coi dev là test chưa thấy.
- P1/P2: dashboard mới, triển khai nhiều máy, agent, model lớn và thêm nguồn
  chưa triển khai. Ưu tiên giữ phiên bản này ổn định để viết báo cáo.

Đối chiếu khoa học, demo 6–8 phút và câu hỏi vấn đáp: tài liệu 17. Cấu hình và
quy trình kiểm tra: tài liệu 16. D2 calibration và manual lịch sử: tài liệu 15.
