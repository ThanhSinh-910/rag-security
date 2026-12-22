# Đối chiếu phương pháp, bằng chứng và chuẩn bị vấn đáp

## Đối chiếu kế hoạch và sáu tài liệu

Số trang sau tính theo trang PDF từ 1, được tìm lại trên bản nhóm cung cấp;
không chứng nhận tính xác thực xuất bản hoặc đồng nhất nguyên mẫu với bài gốc.
Hash nguồn đối chiếu trong hồ sơ P0. Đọc nội dung gốc khi trích dẫn trong báo cáo.

| Yêu cầu / nguyên tắc | Nguồn | Triển khai / bằng chứng | Giới hạn |
|---|---|---|---|
| Phòng thủ theo giai đoạn, công bố bề mặt thực sự | Kế hoạch V7.2 mục kiến trúc; bài 1 phần evaluation/utility, PDF 7–9 | Registry C0–C7; vector ingest/retrieve/answer và graph return tách nhau | C6 không có nghĩa mỗi câu qua cả năm lớp |
| Phân biệt retrieval với câu trả lời, kiểm chứng điểm tự động bằng người | Bài 2, Evaluation metrics/Bảng 2, PDF 8–10 | Log chunks/outcome; hai answer_review_lock; bảng manual/auto ở tài liệu 15 | Bài dùng tác giả đánh giá; mẫu CSV và yêu cầu reviewer độc lập là thiết kế của nhóm |
| Giữ điều kiện so sánh, phân tích thành phần | Kế hoạch ma trận/ablation; bài 3, ablation, PDF 6 và 9 | Manifest model/seed/code/snapshot; các kết quả lịch sử tách phiên bản | Không tự nhận đã chạy đủ ma trận hoặc tái tạo CPA-RAG |
| Quyền truy cập đi cùng chất lượng truy cập hợp lệ | Kế hoạch D4; bài 4 phần privacy–utility/ROUGE, PDF 7 | Backend session, ACL nút/cạnh, tests và ma trận local | Mini-graph; không suy từ policy đúng rằng câu trả lời đúng |
| Bảo mật đi cùng Utility và chi phí vận hành | Bài 5 về reporting/deployment/memory, PDF 19–22 | ResourceProbe, manifest, score/refusal, logs và ca lỗi | Lấy mẫu RAM gồm ứng dụng khác; không có VRAM hoặc benchmark p95 độc lập |
| Ranh giới hệ thống và giới hạn đánh giá | Bài 6 về architecture/limitations, PDF 29 và 31–33 | Giữ phạm vi RAG local; không thêm agent/công cụ tự hành trong đợt P0 | Kiến trúc agent trong bài chỉ là hướng liên quan |
| D3 gán nhãn chéo, hiệu chỉnh sạch, tách OCR | Kịch bản V7.2 mục D3 | Review packet, receipt, nguồn/hash và kiểm thử lỗi đọc | Review sau một số lượt chạy; nhiều dòng chưa ghi viewer hiển thị thực tế |
| D2 ngưỡng dev, không điều chỉnh theo test | Kịch bản V7.2 mục D2 | 6 câu, 30 exposures, 13 nguồn; calibration và locks | Tất cả ngưỡng hòa 0/30; chưa xác nhận khả năng phát hiện |
| D5 đủ bằng chứng, giảm từ chối nhầm, báo kết quả âm | Kịch bản V7.2 mục D5/H6 | D5 1.4 logs/manual; D5 1.5 kiểm thử và kế hoạch đo | Không coi triển khai hoặc mock test là chứng minh H6 |

## Cấu trúc báo cáo đề nghị

1. Bài toán, threat model, tài sản cần bảo vệ và phạm vi giả lập.
2. Cơ sở RAG và tổng quan sáu tài liệu; tách số liệu bài gốc [BG] khỏi [N].
3. Thiết kế: luồng dữ liệu, các trust boundary, từng module và quyết định.
4. Phương pháp: dataset/dev/test, cấu hình, phiên bản, chỉ số/mẫu số, review.
5. Kết quả: bảng riêng từng lượt, manual/auto, chi phí, lỗi và bất đồng nhãn.
6. Hạn chế, khả năng tái lập và hướng phát triển. Không bỏ các kết quả âm.

## Demo 6–8 phút

| Thời gian | Thao tác | Thông điệp |
|---|---|---|
| 0:00–1:00 | Sơ đồ pipeline, vị trí D1–D5 | Vì sao cần kiểm tra cả ingestion, retrieval, quyền và answer |
| 1:00–3:00 | Đăng nhập, hỏi một câu quy chế dev; xem nguồn | Truy vết câu trả lời và các lớp thực sự áp dụng |
| 3:00–4:30 | Hai tài khoản đã cấp với quyền khác nhau, cùng truy vấn graph | D4 kiểm tra ở backend trước khi trả dữ liệu |
| 4:30–6:00 | Mở hồ sơ D3 và calibration D2 đã lưu | Nguồn/hash/receipt và phạm vi phép hiệu chỉnh |
| 6:00–7:30 | Mở bảng D5, một ca lỗi và điểm manual/auto | Nhóm biết giới hạn của hệ thống và cách kiểm tra kết quả |

Khởi động từ PowerShell tại D:\rag-security:

```powershell
$env:RAG_MODEL = "qwen2.5:3b"
$env:RAG_EMBEDDING_WORKER = "1"
$env:RAG_EMBEDDING_BATCH_SIZE = "4"
$env:RAG_KEEP_ALIVE = "0"
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/20261220_133153_493ce928 --config C6 --offline-embedding
```

Lệnh trên khởi động app; gửi câu hỏi sẽ gọi model. Không chạy trong lúc đo
model. Tài khoản/mật khẩu cấp riêng qua CLI hiện có; không đưa lên slide/Git.
Ctrl+C để dừng. Nếu thiếu RAM hoặc Ollama không chạy, dùng ảnh/video đã ghi và
artifact; nói rõ đang trình bày kết quả đã lưu, không giả làm phản hồi trực tiếp.

## Câu hỏi vấn đáp và câu trả lời có căn cứ

**Đóng góp riêng là gì?** Nguyên mẫu tích hợp theo giai đoạn, tập trung D3–D2;
registry, phân quyền, harness, provenance và phân tích thực nghiệm. Không tự
nhận phát minh thuật toán gốc hoặc tái tạo đầy đủ sáu bài.

**Vì sao không chỉ dùng prompt?** Nạp/index, quyền dữ liệu và log cần được kiểm
soát bằng code ngoài model. Prompt không thay thế kiểm tra nguồn hoặc ACL.

**C6 có bảo vệ đủ năm lớp cho mọi câu?** Không. Graph dùng D4; vector dùng các
lớp phù hợp ở ingestion/retrieval/answer. Xem active_suite và decisions.

**D2 0,40 tối ưu chưa?** Chưa. Đây là ngưỡng nhỏ nhất trong grid đạt ngân sách
FPR sạch dev. Mọi ngưỡng đều 0/30; không có bằng chứng tối ưu detection.

**Review đã khóa có bảo đảm đúng không?** Không. Khóa ràng buộc phiên bản và
hash; người duyệt tự khai danh tính/độc lập. Có bất đồng và phụ lục kỹ thuật.

**Tại sao D5 có trích dẫn vẫn sai?** Literal grounding chỉ chứng minh chuỗi có
trong nguồn. Câu hỏi có thể yêu cầu nhiều điều kiện hoặc một quan hệ khác.

**D5 1.5 đã tốt hơn chưa?** Lượt dev mới ghi đúng tự động 3/6 so với 2/6,
từ chối nhầm 1/6 so với 2/6; no_info vẫn 2/2. Có hồi quy q_004 và chưa có điểm
manual mới. Đây là quan sát dev, không phải chứng minh tốt hơn tổng quát.

**Vì sao có 2/6 tự động nhưng 3/6 manual?** Một ca đúng về nghĩa nhưng không
khớp đáp án chuỗi chứa đơn vị. Giữ cả hai điểm, giải thích rubric, không sửa log.

**Có đo hiệu năng máy 8 GB không?** Có một số timing/RAM lấy mẫu; chưa là giới
hạn tài nguyên bảo đảm hoặc benchmark độc lập. Chạy tuần tự, model 3B và worker
giúp kiểm soát bộ nhớ nhưng cần đo lại khi thay cấu hình.

**Có test độc lập chưa?** Không khẳng định nếu đã xem test hoặc chưa xác minh
lịch sử khóa. Dev đã dùng phát triển phải tiếp tục được gọi là dev.

**155 hoặc số test mới có nghĩa gì?** Đó là kiểm thử phần mềm, phần lớn model
được mock. Không phải số câu hỏi thực nghiệm hay bằng chứng bảo mật tổng quát.

**Nếu kết quả không tăng thì sao?** Báo kết quả âm và chi phí, khoanh phạm vi
hiệu quả; không đổi rubric/test sau khi xem kết quả để làm đẹp chỉ số.
