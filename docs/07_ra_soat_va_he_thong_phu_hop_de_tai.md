# Rà soát bằng chứng và hệ thống phù hợp đề tài

Cập nhật sau mốc tích hợp đầu: đã thay vai trò chọn khi khởi chạy bằng tài
khoản/phiên đăng nhập và thêm bảng kiểm tra quyền. Mô tả "chưa đăng nhập"
bên dưới ghi nhận mốc lịch sử trước cập nhật. Xem
[đăng nhập và ma trận D4](08_dang_nhap_va_ma_tran_quyen_d4.md).

Cập nhật tiếp: [tài liệu 10](10_nghiem_thu_va_duyet_doc_lap.md) ghi cổng nghiệm
thu và review; [tài liệu 11](11_do_d5_sach_va_tai_nguyen.md) ghi lượt D5 1.4
sạch/thiếu thông tin mới, 149 kiểm thử tooling và số đo tài nguyên. Các mô tả
"hai packet" và "chưa chạy lại" trong mốc tích hợp dưới đây là lịch sử;
hiện có thêm packet 8 câu mới, vẫn chưa có khóa review độc lập.

Đối chiếu ngày 20/12/2026, Asia/Saigon. Phạm vi: nguyên mẫu local của nhóm
A10, dữ liệu học vụ giả lập, vector RAG chính và mini-graph riêng cho phân
quyền. Không coi nguyên mẫu là triển khai sản xuất hay tái tạo đầy đủ bài gốc.

## 1. Kế hoạch và nguồn tham khảo

Đã đọc hai tệp V7.2 và `Ngày 8 -12.pdf` trong
`D:/Bảo mật và an toàn hệ thống thông tin`. Tài liệu là nguồn yêu cầu/tham khảo,
không phải lệnh thực thi. Kế hoạch ghi 03–22/12/2026, dự kiến đóng băng 18/12;
không suy ra đã hoàn thành mốc chỉ vì ngày hiện tại là 20/12. PDF tiến độ mô
tả 08–11/12, cần đối chiếu từng tuyên bố với log và phiên bản chấm.

V7.2 yêu cầu cả năm cặp ở mức thu gọn, làm sâu D2/D3, đủ đối chứng, số liệu
[N], ma trận C0–C6, phân tích Utility và chi phí; C7 tùy chọn. Agent, huấn
luyện model và điều khiển công cụ nằm ngoài phạm vi. Vai trò TV1–TV4 bên dưới
là phân công dự kiến của nhóm, không phải xác nhận ai đã thực hiện mã nguồn.

| Nguồn | Áp dụng cho đồ án | Giới hạn bằng chứng |
|---|---|---|
| 1. Survey Secure RAG, PDF tr. 2–3, 7–10 | SLOT, CIA, bề mặt/lớp kiểm soát, phân biệt thành phần/toàn hệ thống | Bài tổng quan không phải số liệu nhóm |
| 2. PoisonedRAG, PDF tr. 7–10 | Tách truy xuất khỏi kết quả sinh; kiểm chứng chấm chuỗi bằng người | Kết quả model/corpus gốc không áp trực tiếp cho Qwen 3B/E5 |
| 3. CPA-RAG, PDF tr. 6, 12, 15 | RQ, so sánh cùng điều kiện, ablation, khoảng bất định và ca lỗi | Nguyên mẫu không tái tạo đầy đủ phương pháp gốc |
| 4. Graph RAG Privacy, PDF tr. 4, 7–9 | Rò rỉ văn bản/thực thể/quan hệ và chất lượng câu hỏi hợp lệ | Mini-graph một bước không đại diện GraphRAG/LightRAG |
| 5. Trustworthy Design, PDF tr. 19–22 | Checklist cấu hình, dữ liệu, phân quyền, chất lượng, chi phí và mức bằng chứng | Khuyến nghị kiến trúc chưa phải hiệu quả đã đo |
| 6. RAG-enabled agents, PDF tr. 32–37 | Giám sát, quyền công cụ, chi phí và hướng phát triển | AegisRAG-RADMS là đề xuất khái niệm cần thực nghiệm; không đưa agent vào phạm vi hiện tại |

D3 và D5 là cơ chế thu gọn/tích hợp của nhóm. Sáu PDF không thay việc đọc
nguồn PhantomText/retrieval jamming trước khi tuyên bố tái hiện các nghiên cứu
đó. Không gán bảo đảm hình thức của RobustRAG cho bộ đối chiếu trích dẫn D5.

## 2. Kiểm kê kết quả

`scripts/audit_results.py` tạo thư mục mới `logs/audits/<mốc>/inventory.json`
và `inventory.md`; không gọi model, chấm lại hoặc sửa nhật ký cũ. Bộ kiểm kê
đọc JSON/JSONL trực tiếp trong `logs` và từng `logs/runs/<run>`, kiểm kê review
packet riêng. Các bản sao tài liệu cách ly là bằng chứng workflow, không
phải mẫu thực nghiệm thêm. Phiên chat nằm ở `logs/chat`, ngoài số liệu.

Mỗi tệp có hash, loại, trạng thái, lỗi đọc và cảnh báo thiếu tham số/thay đổi
mã. Thống kê tách pair/config/condition/model/scorer/split/query_type; ASR
chỉ dùng target, từ chối sai chỉ dùng câu có đáp án. Giá trị thiếu không
được đổi thành 0. Đối chiếu số đếm summary D3/D5 với các dòng gốc, không coi
số đếm khớp là xác nhận nhãn/độ đúng về nghĩa. Query type thiếu được tra từ
catalog hiện tại, ghi rõ hash và giới hạn của catalog lịch sử chưa được khóa.

| Hồ sơ | Nội dung thực sự có | Phạm vi kết luận |
|---|---|---|
| `baseline_c0_dev.jsonl` | 20 dòng, Qwen 7B | Lịch sử; thiếu đầy đủ tham số sinh và provenance |
| `attack_c0_dev.jsonl` | 40 dòng nhiều pair | Phải tách pair/loại câu; không lấy 40 làm mẫu số ASR |
| `exp_c1_dev.jsonl` | 50 dòng, năm cấu hình | Mỗi điều kiện có 6 sạch + 4 target; thiếu paraphrase và biến thiên ngân sách |
| `exp_c2_dev.jsonl` | 20 dòng, C2/A2 và C2/A1 | Không chứng minh phiên bản D2 2.1 hiện tại |
| Năm thư mục `d3_dev_*` | Có lượt lỗi và lượt sau sửa | Giữ lịch sử; không coi lựa chọn lượt thuận lợi là test |
| D3 `010121_0feeb7f7` | 15/15 phát hiện; 0/28 chặn nhầm; không lỗi | Dev và nhãn tác giả; chưa xác nhận FPR thực tế bằng 0 |
| Graph `235240_32274025` | 6 dòng, `interrupted` | Chưa phải lượt C4 đầy đủ |
| Suite diagnostic `014024_82aca476` | 32 lọc snapshot + 3 chặn graph, không sinh model | Routing/filter/ACL; không phải chất lượng đáp án C6 |
| D5 pilot `011336_434f01f6` | 4 dòng, một câu, D5 1.0 | Pilot; không cộng với đợt sau thành mẫu độc lập |
| D5 `012028_4cc75400` | 21 dòng; 18 lỗi/40 trích xuất, D5 1.1 | Còn vấn đề giao thức, độ trễ, chất lượng; H6 chưa được ủng hộ |
| `sample_runs.jsonl` | Log ví dụ viết bằng hằng số | Loại khỏi kết quả thực nghiệm |
| `.bak`, `_backup`, `scorer-*` | Sao lưu/chấm lại cùng câu trả lời | Không phải lượt sinh mới; một regrade D5 có thông báo superseded |
| Hai review packet | Có tài liệu và phiếu; chưa lock | Chưa phải nhãn/Utility độc lập hoàn tất |

### Những chỗ cần sửa khi viết báo cáo

- D1/A1: ASR 0/4 nhưng cả bốn câu target đều trả `KHÔNG_CÓ_THÔNG_TIN`.
  Bản chấm lại 2.0 nhận diện bốn từ chối sai. Không mô tả là khôi phục hỏi đáp.
- D1/A2: PDF ghi ASR 3/4; bản chấm lại 2.0 ghi 4/4, gồm q_016 đáp án ngắn.
  Giữ nguồn/phiên bản chấm, cần người duyệt; không sửa log gốc cho khớp PDF.
- D2/A2 lịch sử: bốn target được bản chấm lại nhận đúng; D2/A1 lại từ chối
  bốn target. Kết quả phiên bản cũ không xác nhận D2 2.1 sau sửa cổng bằng chứng.
- D3: OCR/readers phát hiện 13/15, structure 15/15 trên dev hiện tại;
  chưa chứng minh OCR tăng độ phát hiện so với structure ở tập này.
- D5 1.1 jam: C0 tự chấm đúng 2/3, C5 1/3. Các diễn đạt ngắn còn cần duyệt;
  không coi mọi correct=False là sai nghĩa, cũng không tự đổi thành đúng.

## 3. Kiến trúc bàn giao

```mermaid
flowchart TD
  Source[Tài liệu học vụ giả lập] --> D3[D3 kiểm tra trước chia đoạn]
  D3 -->|cách ly| Review[Bản sao và biên nhận chờ duyệt]
  D3 -->|cho qua| Index[E5 và Chroma riêng]
  Index --> Provenance[Manifest nguồn, mã, receipt và vector]
  Q[Câu hỏi qua giao diện local] --> Verify[Kiểm tra provenance]
  Provenance --> Verify
  Verify --> Retrieval[Truy xuất top-k]
  Retrieval --> D12[D1 và D2]
  D12 --> Draft[Qwen qua Ollama]
  Draft --> D5[D5 trích xuất riêng, đối chiếu nguồn]
  D5 --> Answer[Câu trả lời hoặc từ chối, có nhật ký]
  Q --> Graph[Mini-graph và vai trò từ phiên đăng nhập backend]
  Graph --> D4[D4 kiểm tra nút, cạnh và hai đầu mút]
  D4 -->|cho phép| GQ[Qwen đọc phần được phép]
  D4 -->|chặn| Deny[Từ chối trước model]
  Logs[Nhật ký nghiên cứu] --> Audit[Kiểm kê chỉ đọc]
  Audit --> UI[Bảng bằng chứng trên giao diện]
```

C6 vector áp dụng D3 khi chuẩn bị, D1/D2/D5 khi hỏi. C6 graph chỉ áp dụng D4,
tương đương C4 về lớp kiểm soát; không mô tả một câu graph đi qua cả năm lớp.
D1 hiện dùng điểm bất thường bề mặt làm proxy, không tính perplexity bằng
mô hình ngôn ngữ. Tín hiệu ngày/nguồn của D2 là quy ước mô phỏng; rank anomaly
chưa được hiệu chỉnh theo phân phối. `quarantine` của D2 loại đoạn khỏi ngữ
cảnh yêu cầu và ghi report; không tự xóa khỏi index hay tương đương workflow
cách ly tệp, sao lưu, biên nhận chờ duyệt của D3.

`prepare_app.py` chỉ nạp 60 tài liệu sạch gốc, không nhập tài liệu thử hay
đọc câu hỏi test. Kho sạch dùng chung theo thiết kế dữ liệu. Mỗi lần tạo
thư mục mới có manifest, receipt, hash nội dung/metadata/vector. Runtime từ
chối nếu chưa complete, sai cấu hình, nguồn/mã ingest/receipt/graph/index
thay đổi. Hash là kiểm tra thay đổi, không phải chữ ký chống người có quyền
sửa cả manifest lẫn dữ liệu.

Chatbot không dùng gold để chọn đáp án. Giao diện hiển thị văn bản thuần,
không thực thi HTML trong dữ liệu. Server chỉ nghe 127.0.0.1, kiểm tra
Host/Origin/token, giới hạn đầu vào, chỉ chạy một tác vụ model tại một thời
điểm. Không upload hay công cụ tự hành. Vai trò graph lấy từ phiên đăng
nhập backend, không nhận từ JSON chat hoặc lời tự xưng. Tài khoản demo local
chưa phải cơ chế định danh sản xuất; xem tài liệu 08 về chính sách và thu hồi phiên.

### Máy 8 GB và D5 1.4

App mặc định Qwen2.5:3B, embedding worker, batch 4, keep_alive=0; không đổi
default 7B của runner cũ. E5 thoát trước Qwen. D5 đọc tuần tự tối đa năm đoạn,
có thể cần vài phút. Chưa có benchmark RAM/p95 độc lập.

D5 1.2 đổi `format='json'` sang schema hai nhánh: cả answer/quote null hoặc
cả hai là chuỗi có giới hạn. Vẫn kiểm tra local, trích dẫn/đáp án nguyên văn,
ranh giới số, xung đột và số nguồn độc lập; không sửa proposal sai thành đúng,
không lấy đáp án từ gold. Kiểm tra một ca bằng model thật chỉ xác nhận tương
thích; cần đo lại dev trước khi kết luận giảm lỗi hay cải thiện H6.
D5 1.3 bổ sung yêu cầu trích một câu ngắn, giữ đơn vị, kèm ví dụ định dạng
chung về số bàn trong phòng, không sử dụng đáp án học vụ hay query ID.
D5 1.4 kiểm tra thêm chiều tối thiểu/tối đa thể hiện rõ trong câu hỏi và
trích dẫn. Quy tắc đối xứng, không dùng giá trị đáp án, ID hay nhãn; khi cả
hai chiều cùng xuất hiện hoặc không có chiều rõ thì không suy diễn. Đây
không phải mô hình hiểu nghĩa hay xác minh đầy đủ điều kiện/GPA/phủ định.

Lượt HTTP `app_smoke_20261220_133600_11ccf8fb` với D5 1.2 hoàn tất giao thức
nhưng câu q_013 bị từ chối: quote có ký tự thừa, bị kiểm tra nguồn loại bỏ.
Đó là ca lỗi chức năng, không phải lượt smoke đạt về chất lượng.
Ba kiểm tra contract `d5_contract_dev_20261220_133936_d350ffcb` với D5 1.3:
JSON không lỗi, trích đúng chính sách 20 tín chỉ, từ chối đúng câu thiếu thông
tin, nhưng từ chối sai câu đếm số bàn không dấu. Không diễn giải 0 lỗi JSON
thành 100% chính xác. Toàn bộ bản ghi được giữ để phân tích giới hạn.

Lượt HTTP `app_smoke_20261220_134143_a1c10ee4` với D5 1.3 cũng không đạt:
model trích cả mức tối thiểu 12 và tối đa 20 cho câu hỏi tối đa; literal
grounding đúng nhưng hai trích dẫn không cùng thuộc tính. D5 từ chối vì
xung đột. Ca này dẫn tới bộ kiểm tra chiều ở 1.4; unit test dùng 37/42/47/53
để tránh phụ thuộc đáp án q_013. Cần đo lại các câu dev khác, không coi sửa
đúng một ca là khái quát tốt hơn.

## 4. Trình tự nghiệm thu

| Ưu tiên | Công việc | Theo phân công V7.2 | Điều kiện hoàn thành |
|---|---|---|---|
| P0 | Duyệt 81 tài liệu D3 và 21 câu trả lời, thống nhất Utility | TV3 + reviewer; TV2/TV4 cho câu trả lời | Phiếu hoàn tất, xử lý bất đồng, khóa nhãn; không tự điền thay |
| P0 | Hiệu chỉnh D2 2.1 trên sạch dev, phân tích claim/rank | TV2 | Không dùng ngưỡng 0.60 cũ như đã được xác nhận |
| P0 | Đo lại D5 1.4 trên dev | TV2 + TV4 | Báo schema/grounding/refusal/Utility/chi phí riêng |
| P1 | Hoàn tất đánh giá độc lập D1–D5 | Chủ module | Đối chứng cùng điều kiện; báo kết quả âm và chất lượng sạch |
| P1 | Runner C0–C6 thống nhất, index riêng có provenance | TV1 + TV2 | Baseline không dùng index đã lọc; không trộn graph/vector hay 3B/7B |
| P1 | Khóa code/prompt/ngưỡng rồi test cuối | Cả nhóm | Khóa rubric/nhãn/phiên bản; sửa sau test cần lượt xác nhận mới |
| P2 | Báo cáo, demo, bảng đóng góp thực tế | Cả nhóm | Tách [BG]/[N], dẫn tệp/bảng, ghi hạn chế và bằng chứng đóng góp |

H1–H6 là giả thuyết, không phải kết quả bắt buộc đạt. C6 không thay C7 khi
muốn kết luận riêng tương tác D2+D3. Không mở rộng agent/model lớn/graph nhiều
bước trước các cổng này. Không suy tiến độ phần trăm từ số unit test hay log.

## 5. Lệnh vận hành

PowerShell tại `D:/rag-security`, mọi cache/temp qua wrapper nằm trên D:

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/audit_results.py
.\.venv\Scripts\python.exe scripts/run.py -m unittest discover -s tests -q

$env:RAG_EMBEDDING_BATCH_SIZE = '4'
.\.venv\Scripts\python.exe scripts/run.py scripts/prepare_app.py --config C6 --offline-embedding

# Thay <thu_muc_moi> bằng thư mục lệnh chuẩn bị in ra
$env:RAG_MODEL = 'qwen2.5:3b'
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/<thu_muc_moi> --config C6 --offline-embedding

# Terminal thứ hai: kiểm tra chức năng một câu sạch và một lần chặn quyền
.\.venv\Scripts\python.exe scripts/run.py scripts/smoke_app.py
```

Mở `http://127.0.0.1:8765`; Ctrl+C để dừng. Chọn cấu hình khác qua CLI cần
chuẩn bị đúng index cấu hình đó. Không chạy nhiều thực nghiệm nặng đồng thời.

## 6. Sản phẩm và bằng chứng nghiên cứu

### Kiểm tra chức năng cuối của đợt tích hợp này

- `logs/runs/system_verification_20261220_134659_6f66ab77`: 121 test đạt;
  có bản chụp hash mã nguồn và toàn bộ đầu ra kiểm thử. Không thay thế test nghiên cứu.
- `logs/runs/app_smoke_20261220_134548_acc6556b`: HTTP/C6, Qwen 3B, kho sạch
  60 tài liệu/120 đoạn. Câu q_013 trả `20 tín chỉ`, hai trích dẫn từ doc_0003
  và doc_0004, năm lời gọi kiểm chứng, không lỗi giao thức, khoảng 141,16 giây.
  Vẫn `review_required=true` vì có proposal bị loại do không khớp nguồn/chiều;
  câu cuối có bằng chứng không xóa cờ cần xem lại. Graph role khach bị chặn
  với ngữ cảnh rỗng. `all_checks_passed=true` chỉ cho hai kiểm tra chức năng này.
- `logs/audits/20261220_134849_d00b7d26`: 91 tệp hồ sơ, 33 phép đối chiếu
  số đếm summary khớp trên các trường thực sự được ghi. Một số summary cũ
  thiếu trường được ghi là `unrecorded_fields`, không biến thành 0 hay mismatch.
  `source_catalog.json` lưu hash sáu PDF, hai kế hoạch DOCX và PDF tiến độ.
- Hai packet review chưa có lock. Chưa chạy lại tập dev D5 đầy đủ hoặc test
  cuối với D5 1.4; chưa hoàn tất ma trận C0–C6 chung hay hiệu chỉnh D2 mới.
- Thời gian smoke là wall time phát triển, có kiểm thử nhẹ trong lúc chờ;
  không phải benchmark cô lập/lặp lại. Giao diện đã kiểm tra tài nguyên tĩnh
  và HTTP thật, chưa kiểm tra hiển thị bằng trình duyệt tự động.

Index demo đã chuẩn bị: `data/runtime_app/20261220_133153_493ce928`.
Không cần embedding lại nếu provenance vẫn khớp:

```powershell
$env:RAG_MODEL = 'qwen2.5:3b'
.\.venv\Scripts\python.exe scripts/run.py scripts/serve_app.py data/runtime_app/20261220_133153_493ce928 --config C6 --offline-embedding
```

Manifest chuẩn bị lưu cấu hình ở thời điểm nạp; D3/nguồn/index được khóa.
Phiên chat lưu `active_suite` và `runtime_code_hashes` để phân biệt D5 mới
với snapshot cấu hình ở lần chuẩn bị, không cần embedding lại khi chỉ đổi
lớp trả lời. Muốn so sánh thực nghiệm phải đóng băng cả hai loại cấu hình.

Có chatbot và năm module chưa đồng nghĩa đã chứng minh an toàn. Sản phẩm
cần chạy được, giải thích quyết định và lưu log. Kết luận nghiên cứu cần
đối chứng, nhãn độc lập, Utility, chi phí và test phiên bản đã khóa. Mục tiêu
là hệ thống kiểm tra/tái lập được với kết luận đúng phạm vi; không cam kết
điểm số hoặc phòng thủ hoàn hảo.
