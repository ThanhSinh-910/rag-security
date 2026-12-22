# Tiếp tục phát triển không bắt buộc review thủ công mới

Theo yêu cầu của người dùng ngày 22/12/2026, các giai đoạn tiếp theo **không
bắt buộc nhờ người review thêm**, không tự tạo phiếu mới nếu không được yêu cầu.
Những phiếu đã tạo có thể giữ trống. Không cần chạy lại model để bỏ bước review.

## Quy trình mặc định

1. Sửa mã và chạy kiểm thử tự động phù hợp: unit/integration, HTTP, ma trận
   quyền, kiểm tra nguồn/hash/schema và hồi quy câu trả lời khi cần.
2. Khi có phép đo model, lưu đầu ra gốc, cấu hình, số lời gọi, điểm tự động và
   các lỗi. Không tự điền điểm Utility hoặc đánh giá của con người.
3. Tạo cấu hình ứng viên với `scripts/freeze_release.py`: phiếu mới chưa điền
   không còn là điều kiện chặn. Transcript kiểm thử phải khớp mã hiện hành;
   snapshot, cấu hình, nguồn và bằng chứng D2 vẫn được kiểm tra như trước.
4. Giữ nguyên các khóa review lịch sử. Nếu một khóa đã có bị sửa/hỏng thì
   vẫn báo lỗi; không xóa hoặc coi nó là đã hợp lệ để tiếp tục.

`--require-all-reviews` chỉ là chế độ nghiêm ngặt tùy chọn, không dùng mặc định
cho tiến độ tiếp theo. Công cụ review vẫn được giữ để đọc hồ sơ lịch sử hoặc
dùng khi nhóm chủ động yêu cầu sau này.

## Cách ghi trong báo cáo

> Các bộ dữ liệu và đầu ra ở giai đoạn trước đã được đánh giá thủ công theo
> hồ sơ lưu trữ. Những phiên bản phát triển tiếp theo được kiểm chứng bằng
> kiểm thử chức năng và chấm tự động trên tập dev; không có đánh giá thủ công
> bổ sung cho đầu ra mới. Điểm Utility thủ công mới không được báo cáo.

Review một lần cung cấp bằng chứng cho đúng bộ đã được xem, không tự chuyển
thành chứng nhận cho mọi phiên bản sau. Do đó giữ nguyên điểm lịch sử và ghi
đầu ra mới là `not_assessed`/`unreviewed`. Trường `pending` trong log cũ chỉ
phản ánh chưa có điểm thủ công, không còn nghĩa là nhóm phải hoàn tất phiếu.

Các cờ `review_required` trong quyết định D5 hoặc giao diện thể hiện bằng
chứng chưa đủ/chưa chắc chắn. Chúng tiếp tục được giữ để hệ thống từ chối
hoặc nêu hạn chế đúng thực tế; không phải yêu cầu bắt buộc thuê/nhờ reviewer
trong quy trình phát triển. Không thay từ chối bằng câu trả lời chưa kiểm chứng.

## Kiểm chứng thay đổi quy trình

- **184 kiểm thử tự động đạt**, gồm bốn ca mới: phiếu trống không chặn,
  không tự có điểm human, chế độ strict tùy chọn vẫn chặn, khóa cũ hỏng vẫn
  bị từ chối. Transcript/hash:
  `logs/runs/p0_verification_20261222_011400_938127`.
- Đã tạo được cấu hình ứng viên mặc định khi hai phiếu mới vẫn 0/8:
  `logs/runs/release_candidate_20261222_011447_950d5322/manifest.json`.
  Bốn khóa lịch sử vẫn hợp lệ. Manifest ghi chính sách mới, trạng thái từng
  phiếu và hash bằng chứng; không giả lập các phiếu mới là đã khóa.
- **0 lời gọi sinh câu trả lời Qwen** trong đợt thay đổi này. Công cụ freeze
  chỉ đọc inventory Ollama local; con số 40 trong kế hoạch là giới hạn dự
  kiến của runner, không phải lệnh chạy thêm. Trạng thái candidate chưa phải
  release cuối; kết quả Qwen 1.6 đã đo trước đó vẫn lưu riêng ở docs 21.

Thay đổi chính sách này không nâng điểm tự động, không biến kết quả chưa đạt
thành đạt, không thay các yêu cầu riêng của giảng viên nếu có. Không cần nhờ
người khác hoàn thành hai phiếu tám câu đang trống để tiếp tục làm dự án.
