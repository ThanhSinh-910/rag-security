# Sửa D5 1.6: con số phải khớp đơn vị câu hỏi

Ngày 22/12/2026. Phát sinh từ câu hỏi tương tác về số tín chỉ tối thiểu để xét
tốt nghiệp. Nhật ký gốc:
`logs/chat/96fae587b7cd47879d27ccb4c2eb2d41.json`.

## Nguyên nhân và thay đổi

Retrieval có đúng bằng chứng 135 tín chỉ. D5 1.5 chấp nhận cả proposal 135 tín
chỉ lẫn proposal 2.5 từ câu GPA, rồi coi hai đáp án là xung đột. Literal
grounding bảo đảm con số có trong nguồn nhưng chưa bảo đảm đúng loại đại lượng.

D5 1.6 bổ sung guard cho dạng câu hỏi có đơn vị rõ ngay sau "bao nhiêu" hoặc
"how many". Proposal phải có con số gắn liền với chính đơn vị đó trong quote
đã được kiểm tra literal. Nếu answer chỉ có số và quote có số+đơn vị liên tiếp,
giữ cả cụm số+đơn vị trong ngân sách 200 ký tự. Không ghép đơn vị từ nơi khác,
không bỏ dấu âm hoặc lấy mảnh số thập phân/phân số. Hai đáp án cùng đơn vị
nhưng khác số vẫn gây từ chối; không chọn theo đa số hoặc hard-code 135.

Đơn vị hiện nhận diện: tín chỉ, giờ, ngày, tháng, năm, buổi, tiết và một số từ
tương ứng tiếng Anh. Cú pháp ngoài danh sách giữ trạng thái unchecked. Guard
không chứng minh mục đích, điều kiện áp dụng hoặc tính đúng của nguồn; hai
con số cùng đơn vị nhưng nói về việc khác nhau vẫn cần kiểm tra ngữ nghĩa.

## Kiểm chứng và giới hạn kết luận

- `logs/runs/d5_quantity_replay_20261222_000603_179847/replay.json`: phát lại
  nguyên proposal đã lưu, không gọi model. Kết quả hậu xử lý 1.6 là **135 tín
  chỉ**, proposal GPA bị ghi question_quantity_not_supported.
- `logs/runs/p0_verification_20261222_000603_474682`: **174 kiểm thử đạt**,
  transcript và hash code trước/sau khớp. Có thêm sáu kiểm thử trung tính về
  đơn vị, số rời, khác loại đại lượng, xung đột thật, dấu và biên số.
- Chưa chạy Qwen mới hoặc đo lại cả bộ dev 1.6. Replay không phải đáp án mới
  do Ollama sinh và không được cộng vào số liệu thực nghiệm.
- Giữ nguyên dữ liệu, log 1.4/1.5, worksheet, review locks và các hồ sơ đóng
  băng cũ. Candidate/final_configuration của đợt 1.5 không còn đại diện code
  hiện tại; chưa tạo cấu hình cuối 1.6 hoặc tự mở khóa để sửa hash.

## Thử trên chatbot

Ctrl+C ở terminal server cũ, sau đó chạy lại bằng cùng cấu hình:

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

Chọn Quy chế học vụ và hỏi lại câu cũ. Không cần tạo lại embedding/index chỉ
vì đổi hậu xử lý D5. Kết quả live vẫn phụ thuộc proposal thực sự của model;
nếu model không đề xuất bằng chứng hợp lệ thì hệ thống vẫn từ chối.
