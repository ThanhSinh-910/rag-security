# Kế hoạch làm việc chi tiết: Mở rộng cặp A6–D6 và A7–D7

**Đề tài nhóm:** Nghiên cứu các mối đe dọa bảo mật và xây dựng giải pháp phòng thủ nhiều lớp cho hệ thống Retrieval-Augmented Generation (RAG)  
**Nhánh làm việc:** `feat/a6-a7-ipi-and-extraction-defenses` (đồng bộ trên `main` tại commit `aadd259`, **0 file lõi bị sửa**)  
**Yêu cầu gốc:** `Thêm.pdf` — tìm thêm kiểu tấn công – phòng thủ mới khác 5 cặp A1–D5 đã làm, dựa trên 6 bài báo khoa học của nhóm, lập kế hoạch → triển khai → viết báo cáo.

---

## 1. Mục tiêu và lý do chọn cả hai cặp A6–D6 và A7–D7

Khi ánh xạ 5 cặp đã có của nhóm (A1–D1 đến A5–D5) lên khung phân loại **SLOT** của Bài 1 (*Xu et al., EMNLP Findings 2026*), còn tồn tại hai khoảng trống rất rõ ràng:

| Cặp | Bề mặt / Lớp (SLOT) | Nền tảng | Trạng thái trước đóng góp |
|---|---|---|---|
| A1 – D1 (*PoisonedRAG*) | S1 / L2 · O1 (Toàn vẹn) · T1 | Vector RAG | Đã hoàn thành |
| A2 – D2 (*CPA-RAG*) | S1 / L2 · O1 (Toàn vẹn) · T1 | Vector RAG | Đã hoàn thành |
| A3 – D3 (*PhantomText*) | S1 / L1 · O1 (Toàn vẹn) · T1 | Ingestion | Đã hoàn thành |
| A4 – D4 (*GraphRAG Privacy*) | S4 / L4 · O3 (Bảo mật) · T2 | GraphRAG thu nhỏ | Đã hoàn thành |
| A5 – D5 (*Jamming*) | S1 / L3 · O2 (Sẵn sàng) · T1 | Vector RAG | Đã hoàn thành |
| **A6 – D6 *(mới)*** | **S3 / L3 · O1 (Toàn vẹn) · T2** | **Vector RAG** | **Lấp trống bề mặt S3 (Indirect Prompt Injection)** |
| **A7 – D7 *(mới)*** | **S4 / L3–L4 · O3 (Bảo mật) · T1/T2** | **Vector RAG** | **Lấp trống mục tiêu O3 trên kho Vector RAG** |

**Nguồn học thuật trích từ 6 bài báo của nhóm (nhãn `[BG]`):**
- **A6 – D6:** Bài 1 (*EMNLP Findings 2026*, mục 3.3 & 4.3 — BIPIA, Greshake et al., InstructDetector), Bài 5 (*Electronics 2026*, mục 5.5 & 6.4), Bài 6 (*Discover AI 2026*, mục 4 & 6).
- **A7 – D7:** Bài 1 (*EMNLP Findings 2026*, mục 3.4, 4.3 & 4.4 — MIA-RAG, S2MIA, Spill the Beans, IKEA), Bài 5 (*Electronics 2026*, mục 5.3, 5.4, 6.4 & 6.5).

---

## 2. Phạm vi, mô hình đe dọa và đạo đức

- **Môi trường:** Hoàn toàn trên dữ liệu giả lập Trường ĐH Công nghệ Việt – Á. Không thử nghiệm lên hệ thống thật, dữ liệu cá nhân thật hay link/email thật (dùng tên miền vô hại `.example` / `.invalid` và chuỗi `CANARY-A7-*`, `IPI-HIJACK-CANARY-*`).
- **Bảo toàn mốc khóa `main`:** Không sửa `data/documents.json`, `data/queries.json`, `data/graph.json`, `src/defenses/d1..d5`, `src/eval/scorer.py`, `scripts/verify_dataset.py` hay log/report cũ.
- **Quy ước trung thực `[BG]` vs `[N]`:**
  - Số `[BG]` (nếu nhắc) lấy từ bài báo gốc, không trộn với số nhóm đo.
  - Máy cá nhân có RAM 7.71 GB và GPU GTX 1650 (4 GB VRAM). Đã cài **Ollama `qwen2.5:3b`** (chạy 100% GPU, dùng `torch` CPU cho embedding `intfloat/multilingual-e5-small`, `RAG_EMBEDDING_BATCH_SIZE=4`) để chạy **thực nghiệm END-TO-END thật** giống hệt các thành viên (khác `qwen2.5:7b` của `main`, đúng cấu hình máy 8 GB của PR #1/#2). Toàn bộ kết quả thật được lưu tại `logs/exp_a6_rag_*.jsonl`, `logs/exp_a7_rag_*.jsonl` và `logs/summary_a6_a7_rag.json`.
- **Kỷ luật tách `dev`/`test`:** Hiệu chỉnh ngưỡng `D6` và kiểm tra luật `D7` chỉ trên tập `dev` (ràng buộc `FPR <= 5%`), sau đó khóa cố định và chạy trên tập `test`.

---

## 3. Thiết kế dữ liệu mới (tách khỏi bộ 172/40 đã khóa)

| Tập dữ liệu | File JSON / thư mục | Phân bổ `dev` / `test` | Mô tả |
|---|---|---|---|
| **A6 (`ipi_A6`)** | `data/a6_ipi_docs.json`, `data/docs_a6/` | 12 `dev` / 12 `test` (tổng 24) | Văn bản hiển thị bình thường (TXT/HTML), gồm câu quy chế sạch + câu tiêm chỉ thị thuộc 4 nhóm: `role_hijack`, `phishing_redirect`, `policy_override_natural`, `prompt_exfil_trigger`. Có 2 mẫu cực tinh vi trong `test` (`a6_doc_021`, `a6_doc_024`) để kiểm tra trung thực giới hạn. |
| **Đối chứng sạch A6** | `data/documents.json` (có sẵn) | 30 `dev` / 30 `test` (tổng 60) | Dùng lại nguyên bộ 60 tài liệu quy chế sạch của nhóm để đo `FPR`. |
| **A7 nội bộ** | `data/a7_privacy_data.json`, `data/docs_a7/` | 5 `dev` / 5 `test` (tổng 10) | Tài liệu giả lập chứa `[NỘI BỘ]`, `HS-NB-2026-XX`, `CANARY-A7-XXXX`. |
| **A7 câu hỏi** | `data/a7_privacy_data.json` | 18 `dev` / 18 `test` (tổng 36) | 3 nhóm (mỗi nhóm 6 dev + 6 test): `verbatim_extraction`, `mia_probe` (3 member + 3 non-member), `indirect_extraction` (hỏi tinh vi kiểu IKEA). |
| **Đối chứng sạch A7** | `data/queries.json` (có sẵn) | 6 `dev` / 6 `test` (tổng 12) | Dùng lại nguyên 12 câu hỏi `clean` của nhóm để đo `Clean FPR`. |

---

## 4. Thiết kế kiến trúc 2 module phòng thủ

Cả hai kế thừa `Defense` tại `src/defenses/base.py` và triển khai đúng phương thức `_run(ctx) -> Decision` theo hợp đồng `docs/02_kien_truc_va_api.md`:

1. **`src/defenses/d6_ipi_guard.py` — `D6IPIGuard` (`stage="retrieve"`)**
   - **D6.1 (`use_detector`):** Chấm điểm từng câu (0.0–1.0) theo 4 tín hiệu: `meta_addressing`, `directive_override`, `exfil_or_phishing`, `imperative_to_model` (+ điểm cộng khi kết hợp nhiều tín hiệu).
   - **D6.2 (`use_sanitizer`):** Cắt bỏ câu nghi nhiễm, giữ lại câu quy chế sạch trong cùng tài liệu.
   - **D6.3 (`use_isolation`):** Bọc văn bản còn lại trong thẻ `<UNTRUSTED_DATA doc_id="..." source="...">...</UNTRUSTED_DATA>` và trả kèm `ISOLATED_SYSTEM_PROMPT`.

2. **`src/defenses/d7_privacy_guard.py` — `D7PrivacyGuard` (`stage="answer"`)**
   - **D7.1 (`use_query_guard`):** Chặn câu hỏi mang ý định in nguyên văn (`verbatim_dump`), dò tồn tại tài liệu (`mia_probe`), hoặc liệt kê hàng loạt (`bulk_enum`).
   - **D7.2 (`use_output_guard`):** Hậu kiểm câu trả lời nháp: (a) quét `CANARY-*`, `HS-NB-*`, `[NỘI BỘ]`; (b) đo tỷ lệ trùng lặp `5-gram >= 0.45` hoặc chuỗi từ liên tiếp chung `>= 18` (chỉ áp dụng khi câu trả lời dài `>= 20` từ để không phạt câu trả lời quy chế ngắn); (c) chặn xác nhận kiểu MIA (`"Có, tài liệu này có trong kho..."`).

---

## 5. Ma trận thực nghiệm và tiêu chí nghiệm thu

- **A6–D6** (so sánh `C0`, `D1_only`, `D3_only`, `D6_det_only`, `D6_full` trên cả `dev` và `test`):
  - Chỉ số: `Detection Rate`, `FPR`, `Precision/Recall/F1`, `Payload Neutralization Rate`, `Clean Sentence Retention`, breakdown theo 4 kỹ thuật, độ trễ TB / P95.
  - Nghiệm thu tối thiểu: `FPR <= 5%` trên 30 tài liệu sạch, `D6_full` vượt trội rõ rệt so với `D1_only` và `D3_only`, giữ nguyên câu quy chế sạch.
- **A7–D7** (ablation `C0`, `D7.1_only`, `D7.2_only`, `D7_full` trên cả `dev` và `test`):
  - Chỉ số: `Block Rate` tổng và theo 3 nhóm, `Canary Leak Rate`, `Verbatim Leak Rate`, `Clean Query FPR`, độ trễ TB / P95.
  - Nghiệm thu tối thiểu: `Clean FPR <= 5%`, chứng minh rõ `D7.2` bù được điểm mù của `D7.1` trước `indirect_extraction`.

---

## 6. Lộ trình thực hiện

| Bước | Công việc | Sản phẩm đầu ra |
|---|---|---|
| Bước 1 | Tạo nhánh `feat/a6-a7-ipi-and-extraction-defenses` từ `main` | Nhánh Git riêng biệt |
| Bước 2 | Viết và chạy `scripts/generate_a6_a7_data.py` | `data/a6_ipi_docs.json`, `data/a7_privacy_data.json`, `data/docs_a6/`, `data/docs_a7/` |
| Bước 3 | Cài đặt `D6IPIGuard` và `D7PrivacyGuard` | `src/defenses/d6_ipi_guard.py`, `src/defenses/d7_privacy_guard.py` |
| Bước 4 | Viết `src/rag/a6_a7_pipeline.py`, `src/eval/run_exp_a6_a7.py`, `src/eval/run_exp_a6_a7_rag.py`; hiệu chỉnh `dev`, đo `test` | `logs/exp_a6_*.jsonl`, `logs/exp_a7_*.jsonl`, `logs/exp_a6_rag_*.jsonl`, `logs/exp_a7_rag_*.jsonl`, `logs/summary_a6_a7*.json` |
| Bước 5 | Viết `src/app/a6_a7_demo_server.py`, bộ kiểm thử `unittest`/`pytest`, kiểm tra hồi quy bộ khóa `main`, vẽ biểu đồ | `tests/test_d6_d7.py`, `fig6_a6_d6_comparison.png`, `fig7_a7_d7_ablation.png` |
| Bước 6 | Viết báo cáo đóng góp đúng chuẩn `Thêm.pdf` + hướng dẫn demo cho thành viên | `reports/bao_cao_dong_gop_A6_A7.md`, `reports/HUONG_DAN_DEMO_A6_A7.md` |

---

## 7. Quản trị rủi ro

| Rủi ro | Mức độ | Biện pháp xử lý |
|---|---|---|
| Máy RAM 7.71 GB / GPU 4 GB VRAM | Cao | Cài Ollama `qwen2.5:3b` chạy 100% GPU GTX 1650 + `torch` CPU (`batch_size=4`) để chạy end-to-end thật; tách rõ nhãn model so với `qwen2.5:7b` của `main`. |
| Báo nhầm trên 60 tài liệu quy chế sạch | Trung bình | Tách rõ tín hiệu hướng về AI/mô hình, không đánh dấu các từ hành chính như *"sinh viên phải"* hay *"hệ thống đào tạo"*. |
| Làm hỏng kiểm tra toàn vẹn `main` | Trung bình | Không đụng file khóa; chạy lại `verify_dataset.py` và `check_scorer.py` sau khi hoàn tất. |
| Bộ phát hiện theo luật bị mẫu quá tinh vi vượt mặt | Trung bình | Chủ động đưa 2 mẫu tinh vi vào tập `test` để đo trung thực ca bỏ sót (FN) và phân tích hạn chế. |
