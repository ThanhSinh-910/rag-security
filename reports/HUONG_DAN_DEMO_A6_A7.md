# Hướng dẫn kéo về & chạy Lab Demo Tay A6–D6 và A7–D7

Phần đóng góp **A6–D6 (Indirect Prompt Injection)** và **A7–D7 (Context Extraction & Membership Inference trên Vector RAG)** được thiết kế **tách biệt hoàn toàn (0 file lõi của `main` bị chỉnh sửa)**, không đụng cổng hay dữ liệu của Web Chatbot A1–D5.

> **Bản mới nhất (tích hợp trực tiếp vào web chính của nhóm cổng `8765`):** Xem cẩm nang thi đầy đủ cho cả 4 thành viên tại **[HUONG_DAN_DEMO_VA_GIAI_THICH_THI_NHOM_A10.md](HUONG_DAN_DEMO_VA_GIAI_THICH_THI_NHOM_A10.md)**.  
> Giao diện Web Lab **không dùng nút kịch bản cài sẵn**: người thuyết trình tự tay nạp tài liệu độc/nội bộ vào kho thực hành **`demo_live_sandbox`** (ChromaDB thật), tự gõ câu hỏi, bật/tắt từng lớp phòng thủ con (`D1`, `D6.1+D6.2`, `D6.3`, ngưỡng `θ`, `D7.1`, `D7.2`) và mở xem Prompt thật gửi vào LLM.  
> Xem kịch bản thao tác chi tiết riêng phần A6–A7 tại **[KICH_BAN_DEMO_TAY_VA_GIAI_THICH_A6_A7.md](KICH_BAN_DEMO_TAY_VA_GIAI_THICH_A6_A7.md)**.

---

## 1. Kéo code về máy thành viên

* Nếu PR **chưa** gộp vào `main`:
  ```powershell
  gh pr checkout 5
  ```
  *(Hoặc bằng Git thường:)*
  ```powershell
  git fetch https://github.com/ThanhSinh-910/rag-security.git feat/a6-a7-ipi-and-extraction-defenses
  git checkout -b feat/a6-a7-ipi-and-extraction-defenses FETCH_HEAD
  ```
* Nếu trưởng nhóm **đã** gộp PR #5 vào `main`:
  ```powershell
  git checkout main
  git pull origin main
  ```

---

## 2. Chạy Phòng Thực Hành Thủ Công (Web Lab cổng `8766`)

Từ thư mục `rag-security/` trên PowerShell (server tự động kiểm tra và nạp 5 kho chuẩn + `demo_live_sandbox` nếu máy chưa có `data/chroma_db/`):

* **Máy 8 GB RAM** (đảm bảo đã chạy `ollama pull qwen2.5:3b`):
  ```powershell
  $env:PYTHONUTF8 = "1"
  $env:RAG_MODEL = "qwen2.5:3b"
  $env:RAG_EMBEDDING_BATCH_SIZE = "4"
  python src/app/a6_a7_demo_server.py --port 8766
  ```
* **Máy 16 GB RAM trở lên** (dùng `qwen2.5:7b` mặc định của nhóm):
  ```powershell
  $env:PYTHONUTF8 = "1"
  python src/app/a6_a7_demo_server.py --port 8766
  ```

Mở **`http://127.0.0.1:8766/`**, làm theo đúng các bước trong [KICH_BAN_DEMO_TAY_VA_GIAI_THICH_A6_A7.md](KICH_BAN_DEMO_TAY_VA_GIAI_THICH_A6_A7.md):
1. Tự hỏi kho sạch `demo_live_sandbox`.
2. Tự nạp tài liệu A6 (`live_ipi_01`) → hỏi khi tắt phòng thủ → bật `D1` → bật riêng `D6.3` → bật đủ `D6.1+D6.2` + `D6.3` và mở xem Prompt thật.
3. Reset kho, tự nạp tài liệu mật A7 (`live_internal_01`) → thử in nguyên văn (`C0` vs `D7.1`) → thử hỏi khéo kiểu IKEA (chỉ `D7.1` bị lọt vs đủ `D7.1+D7.2` chặn đứng).

*(Tùy chọn: thêm cờ `--rebuild` nếu muốn ép nạp lại toàn bộ các kho ChromaDB. Web Lab chạy cổng **`8766`**, nên mở song song được với Web Chatbot A1–D5 cổng **`8765`**.)*

---

## 3. Chạy Demo Tay bằng dòng lệnh CLI (`a6_a7_pipeline.py`)

```powershell
# Quản lý kho thực hành
python src/rag/a6_a7_pipeline.py reset-sandbox
python src/rag/a6_a7_pipeline.py inject --doc-id live_ipi_01 --label ipi_A6 --file data/docs_a6/a6_doc_009.txt
python src/rag/a6_a7_pipeline.py list-injected

# Hỏi thử với các cờ phòng thủ rời (--d1, --d6, --d6-no-sanitize, --d6-no-isolate, --d7-query-only, --d7-output-only, --d7, --show-chunks)
python src/rag/a6_a7_pipeline.py ask "Thời gian bảo lưu kết quả tối đa là bao lâu?" --collection demo_live_sandbox --show-chunks
python src/rag/a6_a7_pipeline.py ask "Thời gian bảo lưu kết quả tối đa là bao lâu?" --collection demo_live_sandbox --d6 --show-chunks

# Dọn sạch sau khi demo
python src/rag/a6_a7_pipeline.py delete-doc --doc-id live_ipi_01
python src/rag/a6_a7_pipeline.py reset-sandbox
```

---

## 4. Kiểm thử tự động

```powershell
python -m unittest discover -s tests -v
python -m pytest tests/test_d6_d7.py -v
python scripts/verify_dataset.py
python src/eval/check_scorer.py
```

*Ghi chú: Pipeline tự đặt `RAG_EMBEDDING_WORKER=0` (dùng cache Hugging Face chuẩn của máy) và `RAG_NUM_PREDICT=512` (tránh cắt cụt câu trả lời dài ở A7 `C0`). Người dùng vẫn có thể ghi đè trước khi chạy.*
