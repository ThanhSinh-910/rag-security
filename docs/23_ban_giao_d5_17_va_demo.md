# Bàn giao D5 1.7 và chuẩn bị báo cáo, demo

Ngày 22/12/2026. Hoàn thành đợt cải thiện hai câu trả lời bị rút ngắn, không
gọi Qwen mới, không tạo phiếu review, không push/merge.

## Thay đổi chức năng

D5 1.7 giữ thêm ngữ nghĩa hình thức từ **cụm liên tiếp trong trích dẫn đã
khớp nguồn**, trước khi gom nhóm đáp án:

- Với câu hỏi có “mỗi/trên/per” và một đơn vị nhận diện được, nếu đáp án là
  số tiền và trích dẫn chứa đúng số tiền kèm `/đơn vị`, giữ cả mẫu số đó.
- Với câu hỏi yêu cầu một loại như chuẩn đầu ra, chứng chỉ hoặc tiêu chuẩn,
  giữ tên loại liền trước mã đã được trích dẫn. Không quy định mã phải là B1.
- Chỉ mở rộng khi có một cụm duy nhất, tối đa 200 ký tự. Nhiều cách mở rộng
  khác nhau thì loại proposal; các đáp án khác nhau giữa nguồn vẫn xung đột.
- Kiểm tra khớp quote/answer gốc, biên số, đơn vị và quan hệ vẫn thực hiện.
  Không tra gold/query_id, không thêm tri thức từ ngoài nguồn, không sửa scorer.

Không có cụm bổ sung liền nhau thì giữ đáp án cũ; quy tắc không tự suy ra
đơn vị hoặc chứng nhận còn thiếu. Nó cũng không chứng minh ý nghĩa hoặc tính
đúng của tài liệu nguồn. Cờ bằng chứng cần xem lại vẫn được giữ theo chính
sách [không bắt buộc review mới](22_chinh_sach_kiem_chung_tu_dong.md).

## Kết quả kiểm chứng

| Bằng chứng | Kết quả | Phạm vi |
|---|---|---|
| Toàn bộ kiểm thử Python | **192 đạt** | Chức năng, dữ liệu trung tính và generator giả lập |
| HTTP với index thật | **18/18** | Phiên đăng nhập, route và metadata; không đo chất lượng Qwen |
| Ma trận quyền tài nguyên | **114/114** | Đúng theo ACL khai báo của đồ thị giả lập |
| Replay proposal 1.6 qua D5 1.7 | **6/6 câu có đáp án khớp tự động; 2/2 thiếu thông tin từ chối phù hợp** | Đầu ra model đã lưu, không phải lượt Qwen mới |

Trong replay, q_001 trở thành **550.000đ/tín chỉ**, q_005 trở thành
**Chuẩn đầu ra B1**; sáu câu còn lại giữ đáp án của 1.6. Không gộp các con số
này thành một tỷ lệ “an toàn” chung. Tám câu dev đã được dùng khi phát triển.

Lượt Qwen thật mới nhất vẫn là **1.6: đúng tự động 4/6, từ chối nhầm 0/6,
thiếu thông tin 2/2**, như [docs 21](21_ket_qua_qwen_d5_16.md). Không trình
bày 6/6 replay như độ chính xác model 1.7 đã đo trực tiếp. Chưa có điểm
Utility thủ công cho các đầu ra mới và không bắt buộc bổ sung.

### Hồ sơ

- Kiểm thử: `logs/runs/p0_verification_20261222_011927_290805`.
- HTTP/quyền: `logs/runs/p0_http_policy_20261222_011952_259620`.
- Replay: `logs/runs/d5_17_saved_replay_20261222_011836_813837/replay.json`.
  Helper local `.cache/replay_d5_17.py` kiểm tra hash nguồn, khớp từng request
  với chunk, dùng đủ 40 proposal cũ; số lời gọi model mới bằng 0.
- Snapshot binding mới, cùng nội dung truy xuất:
  `data/runtime_d5/clean/20261222_011929_26ffa9e1`.
- Cấu hình ứng viên:
  `logs/runs/release_candidate_20261222_011952_30fa78d7/manifest.json`.
  Chưa là release đã đo model mới. Kế hoạch tối đa 40 calls trong manifest
  không tự thực thi và không yêu cầu chạy lại để tiếp tục viết báo cáo.

Lượt kiểm thử đầu tiên phát hiện test metadata còn gắn cứng phiên bản 1.6;
đã sửa test để đối chiếu phiên bản thực tế, rồi chạy lại toàn bộ đạt. Transcript
lỗi vẫn giữ tại `logs/runs/p0_verification_20261222_011849_605019`, không xóa.

## Chạy chatbot với mã mới

Dừng terminal server cũ bằng Ctrl+C rồi chạy lại; server đang chạy không tự
nạp thay đổi Python. Không cần rebuild index cho thay đổi hậu xử lý D5 này.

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

Mở `http://127.0.0.1:8765/`, tải lại trang và đăng nhập tài khoản đã có.
Kiểm tra tab Demo phòng thủ hiện D5 **1.7**. Không reset tài khoản đang dùng.

## Kịch bản trình bày 6–8 phút

| Bước | Thao tác | Điều cần giải thích |
|---|---|---|
| 1 | Mở Demo phòng thủ, nêu sơ đồ ingestion → retrieval → answer | D3 kiểm tra trước nạp; D1/D2 ở truy xuất; D5 kiểm chứng câu trả lời; D4 trên đồ thị |
| 2 | Xem bảng D3 C0/C3 và ba receipt | Bằng chứng lịch sử trên 43 tài liệu dev; 15/15 phát hiện và 0/28 báo nhầm theo nhãn tác giả tại lần đo; không phải phép thử mới |
| 3 | Chọn Quy chế học vụ, hỏi một câu mẫu có đáp án | Mở trích dẫn và quyết định D5; kết quả live lưu JSON riêng, chưa chấm |
| 4 | Hỏi câu thiếu thông tin từ danh sách mẫu | Từ chối khi không có bằng chứng, không tự bịa đáp án |
| 5 | Chọn Đồ thị học vụ, hỏi học lực SV-Nguyen-Minh-Tuan với sinh viên rồi giáo vụ | Sinh viên bị chặn, giáo vụ được phép; vai trò do backend xác định; logout đổi tài khoản |
| 6 | Mở bảng kết quả phiên bản và kết luận giới hạn | Phân biệt Qwen thật, replay, kiểm thử giả lập và review lịch sử |

Mỗi lần hỏi live có thể chờ lâu trên RAM 8GB. Chọn số câu vừa thời lượng;
chuẩn bị artifact/ảnh dự phòng có ghi nguồn và phiên bản. Không mô tả kết quả
lưu sẵn là một lần chạy trực tiếp. D4 ở đây là ACL theo nhóm vai trò, chưa có
quyền sở hữu từng sinh viên; không tuyên bố đã bảo vệ dữ liệu sản xuất.

## Đưa vào báo cáo và vấn đáp

1. Kiến trúc, các điểm kiểm soát và mô hình đe dọa: dùng docs 06, 07, 17;
   ghi rõ triển khai thu gọn, các đối chiếu bài khoa học và khác biệt.
2. Phương pháp: nguồn giả lập, dev/test, cấu hình model, cùng snapshot khi so
   sánh, phiên bản scorer và mẫu số riêng của từng phép đo.
3. Kết quả: bảng D3, ma trận D4, Qwen D5 1.4–1.6; thêm replay 1.7 ở bảng
   kiểm tra hồi quy phần mềm riêng, không thay dòng Qwen thật.
4. Hạn chế: dữ liệu nhỏ/giả lập, đã tối ưu trên dev, D1 heuristic, D2 chưa
   chứng minh recall/hiệu chỉnh tối ưu, D5 lexical không phải entailment,
   bất đồng nhãn D3 còn lưu, đầu ra mới chưa có điểm manual.

Trả lời câu “đã xong chưa”: đã có hệ thống local hoạt động, các lớp phòng
thủ, đăng nhập và bằng chứng kiểm chứng theo từng phạm vi; vẫn có giới hạn
nghiên cứu được công bố. Từ đây ưu tiên diễn tập và chốt báo cáo, tránh thay
đổi lớn làm mất tính đối chiếu trước ngày bảo vệ.
