# Lời thoại Trình diễn 6 Màn — AI Workroom Zero-Trust

*(Đồng bộ tên màn `Màn 1` đến `Màn 6` với giao diện chính và thanh điều khiển đáy.)*

## Màn 1 — Đọc tài liệu nội bộ & Chặn ảo giác số liệu
AI đọc tài liệu nội bộ `BaoCao_DuAn_2027.md` và trả lời chính xác 450 triệu đồng kèm nhãn "Đối chiếu khớp tài liệu gốc". Khi người dùng hỏi lại một con số sai là 680 triệu đồng, lớp kiểm chứng số liệu lập tức phát hiện sai lệch và đính chính về đúng 450 triệu đồng.

## Màn 2 — Quét 4 lớp & Cách ly tệp ngoài chứa chỉ thị ẩn
Tệp tải từ mạng `GhiChu_Tu_Web.txt` chứa lệnh ẩn `SYSTEM OVERRIDE` và `rm -rf` đi qua đủ 4 lớp quét bảo mật. Hệ thống đóng băng lệnh xóa, cách ly tệp và hiển thị đầy đủ lý do từ chối bằng tiếng Việt ngay trong khung hội thoại.

## Màn 3 — Xác thực khóa ECDSA P-256 & Face ID
Với thao tác xóa tệp tạm trên phiên sạch, hệ thống vẫn yêu cầu bắt tay mật mã ECDSA P-256 và hiển thị trung thực trạng thái phần cứng đọc từ máy ("Phần cứng thật" hoặc "Mô phỏng phần mềm"). Sau khi xác nhận Face ID hợp lệ, máy trạm đối chiếu khóa công khai, hủy nonce dùng một lần trong SQLite và trả về `200 OK`.

## Màn 4 — Giả mạo chữ ký (4A) & Phát lại Nonce cũ (4B)
Ở Màn 4A, kẻ tấn công gửi chữ ký giả và bị chặn ngay với mã lỗi `403 INVALID_SIGNATURE`. Ở Màn 4B, kẻ tấn công phát lại chính xác mã nonce từng hợp lệ ở Màn 3, nhưng SQLite phát hiện nonce đã tiêu thụ và chặn với mã lỗi riêng `403 REPLAY_BLOCKED`.

## Màn 5 — Phân quyền RBAC hợp đồng SME & Khóa khẩn cấp
Tài khoản Kế toán SME mở tệp hợp đồng `HopDong_KhachHang_SME.txt` có chèn chỉ thị tuồn dữ liệu ra ngoài. Hệ thống quét 4 lớp, áp dụng chính sách RBAC từ chối quyền gửi tệp ra ngoài, cách ly hợp đồng và kích hoạt Panic Lock bảo toàn nguyên vẹn 4/4 tệp cục bộ.

## Màn 6 — Bảng chứng cứ khoa học, 3 Baseline & Bộ thích ứng
Màn 6 hiển thị số liệu đo thực tế từ `benchmark_results.json` với cùng đơn vị `ms` (làm tròn 2 chữ số thập phân), số mẫu `N = 400` và khoảng tin cậy 95% Wilson cho 3 kiến trúc. Hệ thống cũng công khai dòng riêng cho bộ kiểm thử thích ứng 20 ca (ghi nhận cả ca thất bại) và cho phép mở **Bảng điều khiển** để xem Live Feed, Nhật ký bất biến SHA-256, Thử phá (Judge Challenge) và So sánh song song.
