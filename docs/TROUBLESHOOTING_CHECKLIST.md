# AI Workroom — Checklist Kiểm Tra & Xử Lý Lỗi (Troubleshooting)

Khi gặp lỗi trong quá trình vận hành hoặc nâng cấp Backend / Web UI / iOS, hãy kiểm tra theo từng nhóm dưới đây và copy kết quả (mã lỗi HTTP, dòng log, hoặc trạng thái) gửi lại để xử lý chính xác.

---

## 1. Backend FastAPI & Server (`http://127.0.0.1:4173`)
- [ ] **Server có đang chạy không?**
  - Lệnh kiểm tra: `curl -s http://127.0.0.1:4173/api/health`
  - Nếu `Connection refused`: Backend chưa khởi động hoặc bị tắt.
- [ ] **Lỗi `404 Not Found` khi gọi API mới (ví dụ `/api/v1/macos/upload-db`):**
  - Nguyên nhân thường gặp: Tiến trình backend cũ chưa được restart sau khi cập nhật code.
  - Khắc phục: Tắt server cũ và khởi động lại backend.
- [ ] **Kiểm tra cú pháp & test nhanh Backend:**
  - `cd "/Users/_ngtminhhhh_/Projects/AI Workroom/01_Workroom"`
  - `PYTHONPATH=backend backend/.venv/bin/pytest tests/test_sandbox_feature.py -q`

---

## 2. Zero-Trust Scanner, Planner & Risk Gate (`risk_gate.py`)
- [ ] **Prompt hoặc file bị chặn nhầm (False Positive):**
  - Ghi lại: Nội dung prompt/tên file, tầng báo lỗi (`Stage 1`..`Stage 6`), và lý do hiển thị trong log.
- [ ] **Chờ duyệt Face ID (`403` / `RiskApprovalRequired`) bị treo hoặc hết hạn:**
  - Kiểm tra đồng hồ 90s nonce còn hạn không.
  - Kiểm tra Tailscale/LAN giữa Mac và iPhone có thông nhau không.
- [ ] **Lỗi `Unsupported macOS action`:**
  - Ghi lại tên `action` xuất hiện trong `LIVE MACOS EXECUTION OUTPUT` (ví dụ: `send_message`, `edit_file`) để bổ sung vào `_execute_primitive`.

---

## 3. Database Vault & SQLite FTS5 (`~/.ai_workroom_uploads`, `~/.ai_workroom_file_index.db`)
- [ ] **Upload file báo lỗi `400` / `403` / `500`:**
  - Ghi lại: Tên file, dung lượng, mã lỗi HTTP trả về.
- [ ] **Agent báo `Could not find file` dù đã upload:**
  - Kiểm tra file đã nằm trong `~/.ai_workroom_uploads/` chưa: `ls -la ~/.ai_workroom_uploads/`
  - Xoá cache index để ép quét lại: `rm -f ~/.ai_workroom_file_index.db`

---

## 4. Model Router, Ollama, Codex CLI & Antigravity
- [ ] **Ollama local không phản hồi hoặc timeout:**
  - Kiểm tra model đang nạp trong RAM: `ollama ps`
  - Kiểm tra danh sách model: `ollama list`
- [ ] **Codex CLI:**
  - Kiểm tra: `which codex && codex --version`
- [ ] **Gemini API (nếu dùng):**
  - Kiểm tra biến môi trường `GEMINI_API_KEY` đã được nạp vào `.env` hoặc shell chưa (không gửi key thật lên chat).

---

## 5. Giao diện Web (macOS) & iOS App
- [ ] **Web UI không thấy nút mới hoặc giao diện cũ:**
  - Bấm `Cmd + Shift + R` (Hard Reload) để xoá cache trình duyệt.
  - Mở DevTools (`Cmd + Option + I`) -> tab **Console** và **Network**, chụp/copy dòng báo đỏ nếu có.
- [ ] **iOS App không nhận cập nhật UI mới:**
  - Cần Build & Run lại project trong Xcode lên iPhone 16 Pro Max.
