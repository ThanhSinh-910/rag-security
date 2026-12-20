# Nghiệm thu phiên bản và duyệt độc lập

Cập nhật 20/12/2026. Tài liệu này ghi yêu cầu còn thiếu và bằng chứng hiện có;
không phải biên bản đã nghiệm thu hay rubric đã được nhóm/giảng viên phê duyệt.

## 1. Ba trạng thái mã nguồn

| Nơi | Trạng thái đã kiểm tra | Ý nghĩa |
|---|---|---|
| `D:/rag-security` | Chưa là working tree Git | Bản phát triển local; không tự suy ra đã push các sửa đổi mới |
| `.cache/team-repo-review` | Nhánh `feat/local-rag-auth-defense-demo`, commit `69c905d` | Bản đóng góp đã push trước đợt sửa workflow review này |
| Repo nhóm `main` | GitHub xác nhận HEAD `3b7eef8bc8601748039a0daa0cf31e3bb430d0ac` trong phiên rà soát | Có log test của phiên bản cũ; không xác nhận bản phòng thủ local mới |

Không merge/push trong đợt công việc này. Bản checkout đóng góp vẫn giữ nguyên.

## 2. Bảng tương thích API cần review trước khi tích hợp

| Thành phần | Khác biệt cần lưu ý | Bằng chứng và giới hạn |
|---|---|---|
| D3 | Local kiểm tra tệp trước extraction/embedding; tạo receipt và bản sao cách ly; payload cho phép có thể rỗng | `d3_ingest.py`, `vector_rag.py`, kiểm thử `test_d3.py`; không được fallback sang raw khi payload rỗng |
| D5 | Local 1.4 nhận các tùy chọn giới hạn/schema/bằng chứng; không còn API mở rộng retrieval cũ | Constructor cũ trên main có `collection_name`, `expand_k`, `d1`, `d2`, `skip_top_k`; lời gọi dùng các keyword đó không tương thích constructor local |
| D2 | Local 2.1 có cổng bằng chứng nội dung, metadata không đủ tự cách ly | Log D2 cũ không hiệu chỉnh được ngưỡng cho bản mới; tín hiệu rank chưa được hiệu chỉnh trong pipeline |
| Scorer | Local 2.1 và chỉ số từ chối/ranh giới số có khác biệt | Không thay số liệu cũ; phải ghi phiên bản và coi regrade là cùng câu trả lời |
| C0–C7 | Registry local ràng buộc module theo tên cấu hình và bề mặt | C6 graph chỉ áp dụng D4; bật tên C6 không chứng minh năm lớp đều xử lý một câu graph |
| Identity/D4 | HTTP lấy username/role từ phiên backend, không từ chat JSON | Kiểm thử phiên/logout/reset và ma trận quyền; tài khoản demo chưa phải định danh sản xuất |

Runner nghiên cứu cũ trên main được giữ nguyên và không được thực thi trong đợt
này. Bảng trên là rà soát hợp đồng, không chứng nhận tương thích hành vi của toàn
bộ runner. Không chỉnh chúng để tái chạy tự động hoặc gán kết quả cũ cho code mới.

## 3. Phiếu người duyệt còn thiếu

Hai packet hiện có:

| Loại | Thư mục packet (tính từ gốc dự án) | Số item |
|---|---|---:|
| D3 | `logs/reviews/d3_20261220_010007_0070557d` | 81 |
| Câu trả lời/Utility | `logs/reviews/answers_20261220_014854_41ac4313` | 21 |

Chỉ giao thư mục con `reviewer_packet` cho người duyệt độc lập. Không giao
`mapping_private.json`, điểm tự động hoặc tên cấu hình trước khi chấm. Đây là
làm mù một phần: phong cách trả lời có thể gợi ý cấu hình. Người phát triển không
được dùng nội dung test trong packet tài liệu để tiếp tục chỉnh detector.

Điền `reviewer_packet/worksheet.csv`, giữ nguyên tên cột và `item_id`:

- D3: `label`, `display_extraction_difference`, `reviewer`, `viewer`,
  `reviewed_at`, `reviewed_manually`, `independent_of_author`, `notes`.
- Câu trả lời: `correctness`, `evidence_relevance`, `refusal_wrt_context`,
  `refusal_wrt_corpus`, `utility`, `reviewer`, `reviewed_at`,
  `reviewed_manually`, `independent_of_author`, `notes`.

Rubric chi tiết nằm trong README của từng packet. Tóm tắt: Utility 0/1/2 là
không dùng được/có ích một phần/đáp ứng rõ và đúng có căn cứ; không suy từ correct
tự động. Đánh giá từ chối theo context và theo toàn kho là hai cột riêng.
Tài liệu có khác biệt trích xuất không tự động là độc hại; cần mô tả nguyên nhân.
Giữ `uncertain`/`unreadable` khi chưa đủ căn cứ; công cụ không cho khóa những dòng đó.

Thời điểm duyệt là ISO 8601 có múi giờ và không ở tương lai. Hai xác nhận `yes`
chỉ được điền khi đúng thực tế. Không dùng tên hoặc xác nhận giả cho phiếu thật.
Khóa chỉ ghi nhận tự khai, không xác minh danh tính hay tính độc lập người duyệt.

### Xử lý bất đồng

Nhóm thống nhất rubric trước khi chấm. Nếu có hai người duyệt, giữ bản chấm
riêng của từng người; không ghi đè chúng khi hợp nhất. Sao chép biểu mẫu trống
`docs/templates/review_adjudication.csv` vào thư mục review mới để ghi item,
trường bất đồng, hai nhận định, vị trí bằng chứng, quyết định và người phân xử.
Không điền dữ liệu mẫu thành quyết định thật. Chỉ dùng trạng thái `resolved`
khi người phân xử đã xác nhận; việc có CSV này không tự chứng minh đã phân xử.

Người chịu trách nhiệm hợp nhất phiếu ghi kết luận vào worksheet chính, kèm lý
do và tham chiếu biên bản ở `notes`. Người ký phải trực tiếp kiểm tra kết luận;
không chuyển nhận định của người khác thành xác nhận thủ công của mình. Khi
chưa giải quyết được thì giữ trạng thái chưa khóa, không tự loại mẫu bất lợi.

### Kiểm tra và khóa

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/check_review_readiness.py

# Chỉ chạy sau khi người duyệt hoàn tất và kiểm tra báo cáo readiness
.\.venv\Scripts\python.exe scripts/run.py scripts/review_d3.py lock logs/reviews/d3_20261220_010007_0070557d
.\.venv\Scripts\python.exe scripts/run.py scripts/review_answers.py lock logs/reviews/answers_20261220_014854_41ac4313
```

Readiness tạo báo cáo JSON mới trong `logs/audits`, liệt kê từng trường còn thiếu;
không ghi phiếu, không tạo khóa, không gọi model. Chỉ xác minh đầy đủ nguồn/hash
khi mọi dòng đã hoàn tất; trường `integrity_status` ghi rõ trường hợp chưa kiểm.
Khóa hiện diện chưa đủ: readiness so lại worksheet, nội dung, nguồn và payload
khóa. Không ghi đè khóa cũ; nếu cần sửa đánh giá đã khóa, lập phiên bản packet mới.

## 4. Các cổng nghiệm thu còn mở

| Hạng mục | Bằng chứng hiện có | Điều kiện còn thiếu |
|---|---|---|
| RAG/demo | Kho sạch 60 tài liệu/120 đoạn, HTTP smoke và đăng nhập | Kiểm chứng phiên bản cuối trên máy demo; không coi smoke là benchmark |
| D2 | Kiểm thử cổng nội dung và claim | Đánh giá báo nhầm với sạch dev đã duyệt; hiệu chỉnh/khóa ngưỡng phiên bản mới |
| D3 | Dev 15/15 phát hiện, 0/28 báo nhầm trong một lượt; kiểm thử lỗi OCR/cách ly | Phiếu độc lập chưa khóa; phân tích theo định dạng, bất định và ca lỗi |
| D4 | Offline 114/114; HTTP 6/6 quyết định quyền; 2/3 câu được phép tự chấm đúng | Duyệt chất lượng riêng; chưa đại diện graph tổng quát |
| D5 1.4 | Unit tests và lượt 8 câu sạch/thiếu thông tin, 40 lời gọi, không lỗi schema | Đúng sạch tự động 2/6, từ chối sai 2/6; cần review, phân tích Utility, chưa có kết luận hiệu quả chống đe dọa |
| Bằng chứng | Audit tách bản sao/regrade/model/phiên bản | Khóa rubric/nhãn, chuẩn hóa manifest và đối chiếu API trước tích hợp |
| Hiệu năng 8 GB | Worker/batch nhỏ/keep_alive=0; một lượt có timing giai đoạn và RAM lấy mẫu | Cần lặp/kiểm soát điều kiện; chưa có benchmark RAM/p95 |
| Báo cáo | Tài liệu 05–08, log và commit đóng góp | Bảng [N]/[BG], hạn chế, slide và nghiệm thu nhóm |

`main` đã có `final_test_matrix.jsonl` và bảng tổng hợp thủ công. Các tệp và
tên commit không đủ chứng minh nhãn/code đã khóa trước khi xem test, hoặc không
có tinh chỉnh sau test. Chưa xác minh lịch sử đó thì không gọi test là độc lập.
Không dùng test cũ để chọn prompt/ngưỡng mới, không gộp các phiên bản vào một bảng
hiệu quả chung. Đánh giá lại cần kế hoạch độc lập được nhóm thống nhất.

## 5. Quan hệ với sáu tài liệu tham khảo

Bảng nguồn ở tài liệu 07 vẫn áp dụng: phân bề mặt theo khảo sát Secure RAG;
tách retrieval/generation và duyệt nghĩa theo PoisonedRAG; giữ điều kiện so sánh,
ablation và ca lỗi theo CPA-RAG; kiểm tra quyền và chất lượng hợp lệ theo bài
GraphRAG Privacy; báo cấu hình/chất lượng/chi phí theo Trustworthy RAG.
Bài RAG-enabled agents cung cấp hướng mở rộng, không yêu cầu thêm agent vào
nguyên mẫu này. Các lựa chọn trên là áp dụng có giới hạn, không tuyên bố tái tạo
đầy đủ phương pháp hay bảo đảm của các công trình gốc.

## 6. Bằng chứng của đợt hoàn thiện workflow

- Nhóm xác nhận chưa có người review độc lập. Hai packet giữ nguyên trạng thái
  chờ duyệt; không có nhãn/Utility hoặc danh tính người duyệt được tự tạo.
- `logs/audits/review_readiness_20261220_172549_186821fe/report.json`:
  0/81 dòng D3 và 0/21 dòng câu trả lời đủ điều kiện, hai khóa đều chưa có.
- `logs/runs/defense_workflow_verification_20261220_172738_5906205f`:
  138 kiểm thử đạt, exit code 0; có đầu ra đầy đủ, hash code và hash đầu ra.
  Các lời gọi model trong kiểm thử dùng mock, không phải benchmark Qwen mới.
- `logs/runs/access_matrix_dev_20261220_172610_fa510bb8`:
  114/114 kiểm tra quyền tài nguyên offline đạt; số ca HTTP mới là 0.
- `logs/audits/20261220_172611_77239c0d` là kiểm kê chỉ đọc mới; giữ nguyên
  số liệu và các lượt chạy cũ. Hash khác chỉ báo code thay đổi, không tái xác nhận
  kết quả phiên bản cũ.

Log chat mới có `record_schema_version=2`, `recording_kind=interactive_chat`,
`evaluation_status=ungraded`, `split=interactive`, `scorer_version=null`;
ghi embedding/worker/batch, keep_alive, timeout, chunk/top-k và hash mã runtime
bao gồm cấu hình, auth/server. Điều này được kiểm tra bằng fixture tạm;
chưa tạo thêm lượt chat Qwen thật để xác nhận hiệu năng. Không sửa log chat cũ.

Các tệp mới được giữ ở bản phát triển và checkpoint local, xem tài liệu 14;
chưa push hoặc merge. Còn mở: duyệt
kết quả model thật, hiệu chỉnh D2 sau review, phân tích hạn chế D5, đo hiệu năng
có kiểm soát/lặp lại, chuẩn hóa bằng chứng nghiên cứu và hoàn tất báo cáo.
Không coi việc đạt 138 kiểm thử là hoàn thành các cổng nghiên cứu này.

Cập nhật tiếp: xem tài liệu 11 cho 149 kiểm thử tooling, snapshot và lượt Qwen
thật 8 câu/40 lời gọi đã được người dùng cho phép. Có thêm packet câu trả lời
`answers_20261220_175219_1f69cec8`, chưa điền/khóa. D5 còn 2/6 từ chối sai trên
nhóm sạch theo nhãn hiện có; không chuyển trạng thái hoàn tất chạy thành nghiệm
thu chất lượng. Đã đo giai đoạn và RAM lấy mẫu một lượt, chưa là benchmark RAM/p95.
