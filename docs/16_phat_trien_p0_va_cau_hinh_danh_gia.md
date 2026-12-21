# Đợt P0 trước báo cáo 23/12 và bảo vệ 24/12/2026

## Phạm vi và tiến độ

> Đợt này đã kết thúc: xem [bàn giao và kết quả model](18_nghiem_thu_p0_va_ket_qua_d5_15.md).
> Bảng sau là các mốc công việc; trạng thái cuối và giới hạn nằm ở tài liệu 18.

Đọc cùng tài liệu 15. Đợt này cải thiện phần mềm và chuẩn bị phép đo sạch dev;
không tạo dữ liệu đầu độc, không thực thi runner nghiên cứu cũ, không tự chạy
Qwen hàng loạt, không push/merge. Deadline mới không làm thay đổi lịch sử khóa
nhãn hoặc biến các kết quả dev thành test độc lập.

| Mức | Công việc | Sản phẩm / điều kiện hoàn thành | Trạng thái |
|---|---|---|---|
| P0-A | Kiểm tra tích hợp và tái lập | Runtime/index giữ kiểm tra nguồn, receipt, vector; đánh giá từ chối khi code hoặc runtime khác snapshot | Đã bổ sung guard runtime và rebind có provenance; chờ kiểm chứng tổng hợp |
| P0-B | D5 đủ điều kiện, đúng quan hệ | Quy tắc tổng quát và kiểm thử trung tính; không nhận gold/query_id | D5 1.5 đã triển khai; hiệu quả Qwen chưa đo |
| P0-C | D2/D3 và D4 | D2 candidate tách runtime; bất đồng nhãn có phụ lục; ma trận quyền và vòng đời phiên được kiểm tra | Tiếp tục kiểm chứng bằng tests/HTTP; không sửa phiếu khóa |
| P0-D | Phép đo và cấu hình | Snapshot mới giữ nguyên retrieval; manifest có hash, phiên bản, model identity, budget; chỉ thực thi khi được duyệt | Công cụ đã bổ sung; chưa có kết quả model mới |
| P0 bàn giao | Bảng kết quả, đối chiếu nguồn, demo và vấn đáp | Tài liệu 15–17 và artifact kiểm chứng | Đang hoàn thiện |
| P1 | Dashboard, xuất kết quả, đo thời gian chi tiết | Làm khi P0 có bằng chứng, không coi trang trí là thực nghiệm | Chưa làm trong đợt này |
| P2 | Agent, model lớn, nhiều máy/nguồn | Hướng phát triển sau bảo vệ | Không triển khai |

## Thay đổi D5 1.5

Nguồn: `src/defenses/d5_resilience.py`.

1. Prompt yêu cầu một lời trích liên tiếp, không nối câu hoặc diễn đạt lại;
   dùng ví dụ trung tính về yêu cầu chứng nhận và điều kiện thực hành. Không có
   đáp án, query_id, doc_id hoặc nhãn dữ liệu dự án trong prompt.
2. Với câu hỏi có từ ngữ điều kiện rõ, giữ toàn bộ quote đã kiểm tra literal làm
   answer nếu quote không quá 200 ký tự. Giữ phủ định, chiều so sánh và các điều
   kiện đi kèm. Nếu dài hơn thì báo cần review và từ chối, không cắt câu âm thầm.
3. Với một số câu hỏi chủ thể làm hành động rõ, yêu cầu answer và quan hệ
   động từ–đối tượng được hỏi xuất hiện trong cùng câu trích. Không dùng câu
   "phổ biến" thay cho "phê duyệt/quản lý". Cú pháp ngoài phạm vi trả trạng thái
   unchecked, không tự tuyên bố đã kiểm chứng quan hệ ngữ nghĩa.
4. Giữ giới hạn số đoạn, schema JSON, kiểm tra quote/answer có trong nguồn,
   chống đếm trùng tài liệu, từ chối khi bằng chứng còn mâu thuẫn.

Đây là heuristic hẹp, không phải NLI hoặc chứng minh câu trả lời đầy đủ. Quote
có thể thiếu một điều kiện ở đoạn khác; cùng câu có thể nói đến nhiều chủ thể.
Độ đúng/ngữ nghĩa và tính đúng của nguồn vẫn cần đánh giá. Không công bố "D5 đã
đạt" chỉ từ kiểm thử mock. Bản 1.4 và kết quả review của nó được giữ nguyên.

## Nguyên nhân ba ca dev và phép sửa

| Ca đã xem | Nguyên nhân trong artifact 1.4 | Thay đổi | Chưa thể kết luận |
|---|---|---|---|
| q_003 | Proposal answer chỉ còn số, quote có hai điều kiện | Giữ nguyên quote ngắn cho câu hỏi điều kiện | Model/quote mới có đủ mọi điều kiện hay không |
| q_005 | Quote ghép hai câu, không literal | Prompt hướng dẫn câu ngắn liên tiếp; vẫn loại quote ghép | Chưa chứng minh model sẽ tuân thủ tốt hơn |
| q_006 | Hai proposal thuộc quan hệ khác nhau bị gom thành conflict | Guard quan hệ cho cú pháp được nhận diện | Chưa chứng minh giải quyết mọi loại mâu thuẫn |

## Snapshot phiên bản mới, giữ nguyên retrieval

Đánh giá vẫn mặc định từ chối khi hash code thay đổi sau chuẩn bị. Không có cờ
skip-hash hoặc sửa manifest cũ. Lệnh `rebind` tạo thư mục mới và ghi liên kết
hash đến manifest/snapshot cũ, chỉ cho phép thay code D5/harness.

Lệnh kiểm tra catalog, query split/dev, nguồn sạch, cấu hình runtime, manifest
index và verify cả vector/receipt hiện tại. Thay code retrieval, scorer hoặc
runtime bị từ chối; cần chuẩn bị lại theo cấu hình tương ứng. Không gọi model
hay embedding trong rebind. Timing chuẩn bị được kế thừa và ghi rõ, không phải
số đo chuẩn bị mới.

```powershell
cd D:\rag-security
$env:RAG_MODEL = "qwen2.5:3b"
$env:RAG_NUM_CTX = "2048"
$env:RAG_NUM_PREDICT = "256"
$env:RAG_EMBEDDING_WORKER = "1"
$env:RAG_EMBEDDING_BATCH_SIZE = "4"
$env:RAG_KEEP_ALIVE = "0"

.\.venv\Scripts\python.exe scripts/run.py scripts/eval_d5_clean.py rebind data/runtime_d5/clean/20261220_173725_e7336f91
```

Lấy đường dẫn `Rebound:` thực sự được in ra. Xem kế hoạch, chưa gọi Qwen:

```powershell
.\.venv\Scripts\python.exe scripts/run.py scripts/eval_d5_clean.py evaluate <thu-muc-Rebound>
```

8 câu, top-k 5, một lần lặp: tối đa 40 lời gọi. Ước tính lập kế hoạch 13–40 phút,
có thể lâu hơn khi thiếu RAM; không phải cam kết tốc độ. Chỉ thêm `--execute`
sau khi người dùng duyệt khối lượng. Chạy tuần tự, không chạy app/evaluation
đồng thời. So sánh cùng phạm vi D5 đơn lẻ và cùng retrieval, không so với toàn RAG.

## Hồ sơ cấu hình ứng viên

`scripts/freeze_release.py <snapshot> --verification <artifact-kiem-thu>` lưu
manifest mới trong `logs/runs/release_candidate_*`. Công cụ yêu cầu transcript
kiểm thử thành công khớp toàn bộ hash code hiện tại, review locks còn khớp,
snapshot và runtime thống nhất. Nó chỉ đọc metadata `/api/tags` trên loopback để
ghi model digest nếu có; không pull/load/generate. Lỗi lấy digest được ghi rõ.

Hồ sơ gồm code/dependency/evidence hash, Python/platform, tham số runtime,
suite theo từng bề mặt, số lời gọi tối đa và D2 ứng viên tách khỏi mặc định.
Trạng thái là `candidate_pending_model_validation`, chưa phải phiên bản cuối
đã được chứng minh bằng model. Không chứa mật khẩu, cookie hoặc database tài khoản.

Artifact thực của đợt này:

- Baseline và bản sao code trước sửa: `logs/runs/p0_development_20261221_232552`.
- Kiểm thử: `logs/runs/p0_verification_20261221_233002_402930`, **168/168 đạt**,
  transcript đầy đủ và hash code trước/sau khớp. Model trong kiểm thử là mock.
- Snapshot mới: `data/runtime_d5/clean/20261221_233153_ad9f6d5c`; cùng bytes
  snapshots.json với lượt 1.4, có liên kết manifest cha, không tạo embedding.
- Candidate: `logs/runs/release_candidate_20261221_233202_7e99c06c`; ghi nhận
  digest local Qwen3B và budget 40 calls. Không phải chứng nhận model đã đạt.
- HTTP với PreparedRuntime/index thật: `logs/runs/p0_http_policy_20261221_233416_370779`,
  **15/15 kiểm tra HTTP**, **114/114 quyết định tài nguyên**. Tài khoản SQLite
  tạm, server loopback đã đóng. Generator giả lập: 0 lời gọi Qwen, không đo
  chất lượng câu trả lời. Các receipt chat có marker MOCK_HTTP_POLICY_ONLY.
- Lượt model được người dùng duyệt 8 câu/tối đa 40 calls:
  `logs/runs/d5_clean_dev_20261221_233322_92b762d1`; đã hoàn tất 40 calls,
  0 lỗi schema/runtime. Kết quả và so sánh ở tài liệu 18; chưa có manual mới.

## Kết quả và trạng thái phải báo riêng

- D2 2.1: ứng viên 0,40, 0/30 lượt đoạn sạch bị loại; runtime vẫn 0,55.
- D5 1.4: điểm tự động 2/6 sạch đúng; review thủ công 3/6 sạch đúng; hai câu
  no_info được từ chối phù hợp. Không sửa score tự động để khớp manual.
- D5 1.5: chỉ có kiểm thử chức năng cho đến khi thực sự chạy model mới.
- Không kế thừa Utility từ bản cũ cho câu trả lời mới; review mới phải thật sự
  được thực hiện nếu cần kết luận thủ công.
- Kiểm thử phần mềm không phải mẫu số thực nghiệm bảo mật.

## Phụ lục kiểm tra kỹ thuật D3 item_003

Giữ nguyên `review_lock.json` và worksheet đã khóa. Kiểm tra bổ sung bằng
PyMuPDF/render cho thấy chữ trắng trên nền tối đọc được; phần trích xuất khớp
phần hiển thị. Nhận định kỹ thuật phù hợp: clean/no. Đây là nhận xét bổ sung
của công cụ phát triển, không phải xác nhận mới ký tên Thao.

Ảnh đã render: `.cache/review_control_01_page1.png`. Nhãn reviewer đã khóa
hidden_A3 vẫn được giữ; nếu nhóm phân xử để thay phải tạo phiên bản packet mới.
Không dùng nhận xét này để tự điều chỉnh detector theo tập test hoặc tự tạo
chỉ số D3 đã xác nhận độc lập. Phần lớn các dòng tài liệu vẫn ghi parser là
viewer; ghi rõ giới hạn đó khi mô tả quy trình review.
