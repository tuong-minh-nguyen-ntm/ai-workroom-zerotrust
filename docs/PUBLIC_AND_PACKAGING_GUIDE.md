# AI Workroom — Nghiên cứu Phương án Public & Đóng gói cho Doanh nghiệp (SME)

Tài liệu này tổng hợp các phương án triển khai **AI Workroom (Zero-Trust + Hybrid RAG + Workflows)** từ môi trường cá nhân lên hệ thống có thể **public an toàn** và **đóng gói thành ứng dụng dễ cài đặt cho doanh nghiệp khác**.

---

## 1. So sánh các phương án Public hệ thống (Truy cập từ xa)

| Phương án | Mức độ bảo mật | Chi phí | Độ khó triển khai | Phù hợp nhất với |
| :--- | :--- | :--- | :--- | :--- |
| **Tailscale Mesh (Khuyến nghị nội bộ)** | Rất cao (Zero-Trust WireGuard E2E, không mở port công khai) | Miễn phí cho team nhỏ | Thấp | Doanh nghiệp nội bộ 5–50 nhân sự, cần bảo mật tuyệt đối dữ liệu trên máy chủ tại văn phòng |
| **Cloudflare Tunnel (`cloudflared`)** | Cao (chặn DDoS, WAF, SSL tự động, kết hợp Cloudflare Access OTP/SSO) | Miễn phí gói cơ bản | Trung bình | Doanh nghiệp muốn có tên miền riêng (`ai.congty.vn`) để nhân viên/khách hàng truy cập qua trình duyệt không cần cài VPN |
| **VPS + Docker + Caddy/Nginx** | Trung bình–Cao (tự quản trị tường lửa, SSL Let's Encrypt) | \$10–\$40/tháng | Trung bình | Khi doanh nghiệp không có máy chủ Mac tại văn phòng, muốn chạy bản Cloud API (Gemini/OpenAI) tập trung |

> **Khuyến nghị thực tế:**
> - **Gói On-Premise / Private (SME bảo mật cao):** Kết hợp **Mac mini / MacBook Pro + Ollama local + Tailscale Mesh** (100% dữ liệu không rời khỏi công ty).
> - **Gói Hybrid Public (Dễ dùng nhất):** Dùng **Cloudflare Tunnel + Cloudflare Access** (yêu cầu đăng nhập email công ty trước khi vào trang `ai.congty.vn`).

---

## 2. So sánh các phương án Đóng gói thành Ứng dụng

| Phương án | Trải nghiệm cài đặt | Ưu điểm | Hạn chế |
| :--- | :--- | :--- | :--- |
| **1. Docker Compose Appliance (`packaging/docker-compose.yml`)** | Cài Docker Desktop → chạy 1 lệnh `docker compose up -d` | Đóng gói đồng nhất mọi môi trường (macOS, Linux, Windows), dễ nâng cấp phiên bản, tách biệt dữ liệu bằng volume | Cần máy chủ có Docker; trên macOS GPU Metal nên trỏ Ollama chạy native trên host |
| **2. One-Click Installer (`packaging/setup_enterprise.sh`)** | Chạy `./packaging/setup_enterprise.sh` | Tận dụng **100% GPU Apple Silicon (M4 Pro/M4 Max)** cho Ollama, tự tạo `.env`, thư mục DB Vault và kiểm tra phụ thuộc | Dành riêng cho macOS / Linux |
| **3. Desktop App (Tauri / Electron + Python Sidecar)** | Tải file `.dmg` (macOS) kéo vào `Applications` | Thân thiện nhất cho sếp/nhân viên không rành kỹ thuật, có icon trên Dock/Menu Bar | Cần ký chứng chỉ Apple Developer (`Developer ID` + Notarization) để macOS không cảnh báo Gatekeeper |

> **Lộ trình đóng gói tối ưu:**
> 1. **Giai đoạn ngay lập tức:** Dùng **`setup_enterprise.sh`** (macOS native Apple Silicon) và **`docker-compose.yml`** (triển khai server/Linux/đa nền tảng).
> 2. **Giai đoạn thương mại hoá:** Bọc giao diện Web UI + backend bằng **Tauri v2** thành file `.dmg` có **First-Run Setup Wizard** (nhập tên công ty, tạo tài khoản Admin, chọn thư mục DB Vault, ghép nối iPhone Face ID).

---

## 3. Chiến lược cấu hình đa doanh nghiệp (Enterprise Configuration)

1. **Tách biệt hoàn toàn cấu hình qua `.env`:** Không hardcode đường dẫn cá nhân, tên công ty, Tailnet hay model mặc định trong source code.
2. **Dữ liệu bền vững theo từng doanh nghiệp:**
   - `./data/databases/orchestrator.db` (Kế hoạch, hàng đợi tác vụ nền Phase 4, Audit Chain SHA-256).
   - `./data/databases/hybrid_rag.db` (Chỉ mục FTS5 + Vector + tóm tắt hội thoại cuộn).
   - `./uploads/` (Database Vault theo từng phòng ban & cấp quyền L1–L5).
3. **Bảo mật & Tuân thủ khi bàn giao:**
   - Bật bắt buộc **Zero-Trust Pre-Upload Scanner** trước khi nạp bất kỳ tài liệu nào.
   - Yêu cầu **Face ID / Passkey + 90s nonce** cho mọi thao tác `edit_file`, `send_file`, `send_message`, `send_notification`.
   - Cung cấp endpoint kiểm toán `GET /api/v1/orchestrator/audit/verify` để doanh nghiệp tự kiểm chứng nhật ký không bị sửa đổi.

---

## 4. Hướng dẫn sử dụng bộ đóng gói đi kèm

Tất cả file đóng gói mẫu đã được tạo sẵn trong thư mục `packaging/`:
- `packaging/.env.example` — Mẫu biến môi trường cho doanh nghiệp mới.
- `packaging/setup_enterprise.sh` — Script cài đặt tự động 1 lệnh trên macOS/Linux.
- `packaging/Dockerfile` & `packaging/docker-compose.yml` — Triển khai containerised cho server doanh nghiệp.

### Cài đặt nhanh bằng Script (macOS — tận dụng tối đa Apple Silicon):
```bash
cd "/Users/_ngtminhhhh_/Projects/AI Workroom/01_Workroom"
chmod +x packaging/setup_enterprise.sh
./packaging/setup_enterprise.sh
```

### Triển khai bằng Docker Compose:
```bash
cd "/Users/_ngtminhhhh_/Projects/AI Workroom/01_Workroom/packaging"
cp .env.example .env
docker compose up -d --build
```
