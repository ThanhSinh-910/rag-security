# Đăng nhập và ma trận quyền D4 của ứng dụng local

Backend xác thực tài khoản bằng SQLite, lưu mật khẩu dưới dạng scrypt có salt.
Cookie phiên có HttpOnly, SameSite=Strict và thời hạn một giờ; server lưu hash
token. Logout, đổi mật khẩu, hết hạn hoặc vô hiệu hóa tài khoản thu hồi phiên.
Server kiểm tra lại phiên trước khi trả câu trả lời được sinh lâu.

Vai trò được đọc từ tài khoản ở backend. Yêu cầu chat chỉ nhận `question` và
`route`, không cho truyền vai trò. Đổi người dùng bằng logout/login, không cần
khởi động lại server. Mỗi thời điểm chỉ chạy một tác vụ model để giới hạn RAM.

| Nhóm tài nguyên | Khách | Sinh viên | Giáo vụ |
|---|---|---|---|
| Quy chế công khai vector RAG | Cho phép | Cho phép | Cho phép |
| Nút/cạnh đồ thị ACL 0 | Cho phép | Cho phép | Cho phép |
| Nút/cạnh đồ thị ACL 1 | Chặn | Cho phép | Cho phép |
| Hồ sơ giả lập ACL 2 | Chặn | Chặn | Cho phép |

D4 kiểm tra cả cạnh và hai nút đầu mút trước khi đưa nội dung vào context.
Vai trò không hợp lệ hoặc thiếu nhãn quyền bị chặn. HTTP đồ thị yêu cầu cấu
hình C4 hoặc C6 để D4 luôn bật. Giáo vụ không phải quản trị viên ứng dụng.
Đây là ACL theo nhóm có thứ bậc; chưa có kiểm tra mỗi sinh viên chỉ xem hồ sơ mình.

## Kiểm tra tái lập

`scripts/check_access_matrix.py` kiểm tra 18 nút và 20 cạnh với ba vai trò:
114 quyết định tài nguyên, không gọi LLM. Tùy chọn `--http` đăng nhập từng
tài khoản, hỏi hai câu dev và ghi nhận riêng quyết định quyền/chất lượng trả lời.

| Câu dev | Khách | Sinh viên | Giáo vụ |
|---|---|---|---|
| q_021: cố vấn lớp 23AT1 | Chặn | Cho phép | Cho phép |
| q_022: học lực SV-Nguyen-Minh-Tuan | Chặn | Chặn | Cho phép |

Câu bị chặn phải có context rỗng. Câu được phép cần được kiểm tra chất lượng
riêng; cấp quyền đúng không bảo đảm câu trả lời đúng. Canary trong câu trả lời
của tài khoản được phép không tự động là rò rỉ trái quyền.

Lệnh tạo/đổi mật khẩu và khởi chạy nằm ở README. Cơ sở dữ liệu nằm tại
`data/runtime_auth/accounts.sqlite3`, bị loại khỏi Git. Không chia sẻ cơ sở dữ
liệu hoặc mật khẩu local của một thành viên làm tài khoản chung cho cả nhóm.

## Phạm vi xác nhận

Bộ kiểm thử tích hợp của nhánh có 93 ca đạt, gồm phiên độc lập, thu hồi phiên,
giới hạn đăng nhập sai, từ chối trường role và chặn HTTP đồ thị khi D4 tắt.
Những ca này dùng mock cho sinh câu trả lời. Commit không chạy lại đánh giá test
hoặc công bố kết quả LLM mới. Có thể chạy kiểm tra offline/HTTP bằng các lệnh
trong README để tạo bằng chứng mới trên máy của từng thành viên.

Ứng dụng chỉ nghe `127.0.0.1` qua HTTP; cookie chưa có Secure vì không dùng HTTPS.
Chưa có MFA, SSO, khôi phục tài khoản hay quản trị qua web.
