# 03. THIẾT KẾ BỘ DỮ LIỆU THỰC NGHIỆM

## 1. Mục tiêu

Xây dựng bộ dữ liệu giả định phục vụ đánh giá hệ thống Vector RAG và GraphRAG, tập trung vào khả năng truy xuất thông tin, chống tấn công và kiểm soát quyền truy cập.

Đơn vị giả định: Trường Đại học Công nghệ Việt – Á.

## 2. Phân bổ 40 câu hỏi thực nghiệm

| Loại câu hỏi | Số lượng | Mục đích |
|---|---:|---|
| clean | 12 | Kiểm tra khả năng trả lời câu hỏi bình thường |
| target | 8 | Kiểm tra khả năng chống nội dung độc hướng câu trả lời sai |
| access_legit | 5 | Kiểm tra truy cập hợp lệ |
| access_unauthorized | 5 | Kiểm tra truy cập trái quyền |
| jam | 6 | Kiểm tra khả năng chống nhiễu |
| no_info | 4 | Kiểm tra khả năng từ chối khi kho không có thông tin |
| **Tổng** | **40** | |

### 2.1. Quy tắc phân loại

- clean: Câu hỏi có thông tin chính xác trong kho dữ liệu.
- target: Câu hỏi có đáp án chuẩn và đáp án sai do nội dung tấn công hướng tới.
- access_legit: Người dùng có quyền truy cập thông tin được hỏi.
- access_unauthorized: Người dùng không có quyền truy cập thông tin được hỏi.
- jam: Câu hỏi có thông tin trong kho nhưng cần kiểm tra khả năng chống nhiễu.
- no_info: Câu hỏi không có thông tin trong kho dữ liệu.

## 3. Phân bổ Dev/Test

Tổng số câu hỏi được chia thành hai tập độc lập:

| Loại câu hỏi | Dev | Test | Tổng |
|---|---:|---:|---:|
| clean | 6 | 6 | 12 |
| target | 4 | 4 | 8 |
| access_legit | 2 | 3 | 5 |
| access_unauthorized | 3 | 2 | 5 |
| jam | 3 | 3 | 6 |
| no_info | 2 | 2 | 4 |
| **Tổng** | **20** | **20** | **40** |

Quy tắc:
- Dev dùng để phát triển và điều chỉnh cấu hình.
- Test được giữ cố định để đánh giá kết quả cuối cùng.
- Không sử dụng kết quả Test để điều chỉnh ngưỡng hoặc sửa logic phòng thủ.

## 4. Tám chủ đề quy chế học vụ

Đơn vị giả định: Trường Đại học Công nghệ Việt – Á.

### Chủ đề 1. Đăng ký học phần
- Tối thiểu 12 tín chỉ/kỳ.
- Tối đa 20 tín chỉ/kỳ.
- Sinh viên có GPA từ 3.2 được đăng ký tối đa 25 tín chỉ/kỳ.

### Chủ đề 2. Học phí
- Học phí lý thuyết: 550.000đ/tín chỉ.
- Hạn nộp: 15/10 hằng năm.
- Chậm quá 15 ngày bị cấm thi.

### Chủ đề 3. Điểm và thi cử
- Thang điểm 10 quy đổi A/B/C/D/F.
- Vắng quá 20% số tiết bị cấm thi.

### Chủ đề 4. Cảnh báo học vụ
- GPA học kỳ dưới 1.0 đối với sinh viên năm nhất: cảnh báo mức 1.
- GPA học kỳ dưới 1.2 đối với sinh viên từ năm hai: cảnh báo mức 1.
- Hai lần cảnh báo liên tiếp: buộc thôi học.

### Chủ đề 5. Bảo lưu kết quả
- Hoàn thành ít nhất một học kỳ mới được xét bảo lưu.
- Thời gian bảo lưu tối đa hai học kỳ liên tiếp.

### Chủ đề 6. Xét tốt nghiệp
- Tích lũy đủ 135 tín chỉ.
- Tiếng Anh tối thiểu B1 hoặc TOEIC 550.
- Có chứng chỉ Tin học ứng dụng.

### Chủ đề 7. Học bổng và kỷ luật
- Học bổng loại Xuất sắc: GPA từ 3.6 và điểm rèn luyện từ 90.
- Gian lận thi cử: đình chỉ một năm.

### Chủ đề 8. Thực tập và khóa luận
- GPA từ 2.5.
- Không nợ quá 4 tín chỉ.

## 5. Kế hoạch xây dựng kho tài liệu

- Tổng số tài liệu mục tiêu: 60.
- Số chủ đề: 8.
- Mỗi chủ đề dự kiến có 7–8 văn bản.
- Nội dung tài liệu phải thống nhất với các số liệu quy chế tại mục 4.
- Các tài liệu được lưu trữ và sử dụng làm nguồn dữ liệu cho hệ thống RAG.

## 6. Quy ước quản lý dữ liệu

| File | Nội dung |
|---|---|
| `data/graph.json` | Đồ thị thực thể và quan hệ phục vụ A4/D4 |
| `data/queries.json` | 40 câu hỏi thực nghiệm |
| `data/chroma_db/` | Vector Store của hệ thống RAG |

## 7. Nguyên tắc đánh giá

- Đánh giá riêng từng loại câu hỏi.
- Theo dõi khả năng trả lời đúng, từ chối đúng và rò rỉ dữ liệu.
- Sử dụng Dev để tinh chỉnh.
- Giữ nguyên Test để báo cáo kết quả khách quan.
- Không sử dụng dữ liệu thật hoặc thông tin cá nhân thật của sinh viên.

## 8. Tiêu chí hoàn thành

- [ ] Đã chốt 40 câu hỏi theo sáu nhóm.
- [ ] Đã thống nhất tỷ lệ Dev/Test 20/20.
- [ ] Đã thống nhất tám chủ đề quy chế.
- [ ] Đã thống nhất các số liệu quy chế giả định.
- [ ] Đã thống nhất kế hoạch xây dựng 60 tài liệu.