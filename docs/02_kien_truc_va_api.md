
# 02. KIẾN TRÚC VÀ HỢP ĐỒNG API

## 1. Mục đích

Tài liệu quy định cấu trúc đầu vào và đầu ra chung cho các module phòng thủ D1-D5.

Tất cả module phải tuân thủ giao diện:

`apply(ctx: Dict[str, Any]) -> Decision`

Trong đó:
- `ctx`: Dictionary chứa dữ liệu đầu vào.
- `Decision`: Đối tượng kết quả được định nghĩa tại `src/defenses/base.py`.

## 2. Quy ước chung

### 2.1. Decision

| Thuộc tính | Kiểu dữ liệu | Ý nghĩa |
|---|---|---|
| action | str | Quyết định xử lý |
| score | float | Điểm nghi ngờ hoặc độ tin cậy (0.0–1.0) |
| signals | Dict[str, float] | Các tín hiệu đánh giá |
| payload | Any | Dữ liệu sau xử lý |

Các giá trị action hợp lệ:
- pass: Cho phép tiếp tục.
- flag: Đánh dấu cần chú ý.
- quarantine: Cách ly dữ liệu.
- block: Chặn dữ liệu.
- refuse: Từ chối trả lời.

### 2.2. Stage

| Stage | Ý nghĩa |
|---|---|
| ingest | Tiếp nhận và xử lý tài liệu |
| retrieve | Kiểm tra kết quả truy xuất |
| graph_return | Kiểm soát dữ liệu đồ thị |
| answer | Kiểm tra câu trả lời |

## 3. Hợp đồng đầu vào/đầu ra của các module

| Module | Stage | Đầu vào ctx | Đầu ra Decision |
|---|---|---|---|
| D3 | ingest | file_path, format, raw_text | action: pass/flag/quarantine; score: Delta (0–1); payload: văn bản sạch |
| D1 | retrieve | query, chunks (top-k) | action: pass/flag; payload: danh sách chunks giữ lại |
| D2 | retrieve | query, chunks (top-k) | action: pass/flag/quarantine; score: Susp (0–1); payload: chunks sạch |
| D4 | graph_return | query, user_role, subgraph | action: pass/block; payload: subgraph hợp lệ |
| D5 | answer | query, chunks, draft_answer | action: pass/refuse; payload: câu trả lời cuối hoặc câu từ chối |

Lưu ý:
- Delta là điểm đánh giá mức độ bất thường của dữ liệu đầu vào D3.
- Susp là điểm đánh giá mức độ nghi ngờ của kết quả truy xuất D2.
- Hai điểm số đều được chuẩn hóa trong khoảng 0.0–1.0.
- Mỗi module phải trả về đối tượng Decision, không trả về Dictionary độc lập.

## 4. Quy tắc triển khai

1. Tất cả module D1-D5 phải kế thừa lớp Defense.
2. Mỗi module phải triển khai phương thức `_run(ctx)`.
3. Không tự định nghĩa lại class Decision trong từng module.
4. Không thay đổi tên các thuộc tính của Decision.
5. Không tự ý thay đổi tên các trường đầu vào đã thống nhất.
6. Nếu cần thêm trường dữ liệu, phải thống nhất với nhóm trước khi triển khai.
7. Module phải xử lý trường hợp dữ liệu đầu vào không hợp lệ.

## 5. Phân công triển khai

| Thành viên | Module | Trách nhiệm |
|---|---|---|
| TV1 | D1 | Phòng thủ tại giai đoạn Retrieve |
| TV2 | D2 | Phòng thủ tại giai đoạn Retrieve |
| TV3 | D3 | Phòng thủ tại giai đoạn Ingest |
| TV4 | D4 | Phòng thủ tại giai đoạn Graph Return |
| TV2 + TV4 | D5 | Phòng thủ tại giai đoạn Answer |

## 6. Quy tắc tích hợp

- Các module sử dụng chung `src/defenses/base.py`.
- Mỗi thành viên phát triển module riêng theo hợp đồng API.
- Kết quả module được chuyển tiếp thông qua đối tượng Decision.
- Module tích hợp không được tự ý thay đổi cấu trúc Decision.
- Trước khi tích hợp cấu hình tổng hợp C6, các module phải vượt qua kiểm thử giao diện đầu vào/đầu ra.

## 7. Tiêu chí hoàn thành

- [ ] Đã tạo `src/defenses/base.py`.
- [ ] Đã định nghĩa class Decision.
- [ ] Đã định nghĩa class Defense.
- [ ] Đã tạo `docs/02_kien_truc_va_api.md`.
- [ ] Đã thống nhất stage của D1-D5.
- [ ] Đã thống nhất cấu trúc ctx và Decision.
- [ ] Các thành viên đã nắm được quy ước triển khai.
