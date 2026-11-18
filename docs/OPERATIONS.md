# Hướng dẫn Vận hành, Sao lưu, Khôi phục & Cấu hình Google AI Studio API Key

## 1. Khởi động, Dừng, Sao lưu và Chẩn đoán

Từ thư mục gốc dự án `/Users/_ngtminhhhh_/Project/Workroom/01_Workroom`:

```zsh
# 1. Khởi động FastAPI backend (phục vụ luôn giao diện tại http://127.0.0.1:4173)
./scripts/start.sh

# 2. Dừng FastAPI backend an toàn (chỉ dừng đúng PID của app, không chạm tới Ollama)
./scripts/stop.sh

# 3. Sao lưu nóng SQLite database kèm mã kiểm tra SHA-256
./scripts/backup.sh

# 4. Xuất báo cáo chẩn đoán hệ thống (đã lọc bỏ secret và nội dung riêng tư)
./scripts/diagnostics.sh
```

---

## 2. Hướng dẫn Lấy và Cài đặt Google AI Studio (Gemini) API Key An toàn

Giao diện Workroom của bạn đã hỗ trợ sẵn provider **Gemini · Google AI Studio** với cơ chế bảo mật **đọc khóa trực tiếp từ macOS Keychain ở phía backend** (khóa không bao giờ bị lộ ra trình duyệt, `localStorage`, file `.env` hay lịch sử Git).

### Bước 1 — Lấy API Key trên Google AI Studio
1. Mở trình duyệt và truy cập: **https://aistudio.google.com/app/apikey**
2. Đăng nhập bằng tài khoản Google của bạn.
3. Nhấn nút **Create API key** (Tạo khóa API) → chọn project Google Cloud có sẵn hoặc tạo project mới.
4. Sao chép chuỗi API key vừa tạo (bắt đầu bằng `AIza...`).

### Bước 2 — Lưu API Key vào macOS Keychain (Khuyên dùng)

Bạn có thể chạy helper có sẵn của dự án (nhập key ở chế độ ẩn, không lưu lại trong shell history):

```zsh
cd /Users/_ngtminhhhh_/Project/Workroom/01_Workroom
node setup-env.mjs set-gemini-key
```

Hoặc dùng trực tiếp công cụ `security` của macOS (hệ thống sẽ hỏi mật khẩu khóa một cách an toàn):

```zsh
security add-generic-password -U -s AgenticOS.GoogleAIStudio -a workroom -w
```
*(Sau khi nhấn Enter, dán chuỗi `AIza...` vào rồi nhấn Enter lần nữa).*

### Bước 3 — Kiểm tra trạng thái kết nối Gemini
Chạy lệnh kiểm tra:
```zsh
curl -s http://127.0.0.1:4173/api/health | python3 -m json.tool
```
Khi thành công, mục `"geminiApi"` sẽ hiển thị:
```json
"geminiApi": {
  "configured": true,
  "detail": "Key is stored in macOS Keychain"
}
```
Để xóa khóa khỏi Keychain bất cứ lúc nào:
```zsh
node setup-env.mjs clear-gemini-key
```

---

## 3. Quy trình Rollback An toàn

1. **Rollback về server Node cũ (`server.mjs`)**:
   ```zsh
   ./scripts/stop.sh
   ./workroom start
   ```
2. **Rollback code qua Git**:
   - Nhánh `main` giữ nguyên trạng thái ban đầu trước khi nâng cấp (`git checkout main`).
   - Bản sao lưu nén nguyên trạng ban đầu nằm tại:
     `~/Library/Application Support/LocalAI/backups/workroom-phase0-20261118-212513.tar.gz`
3. **Restore SQLite Database**:
   ```zsh
   ./scripts/stop.sh
   cp "~/Library/Application Support/LocalAI/backups/<tên-file-backup>.sqlite" \
      "~/Library/Application Support/LocalAI/databases/localai.db"
   ./scripts/start.sh
   ```
