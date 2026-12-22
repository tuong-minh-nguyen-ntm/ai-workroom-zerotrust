# Báo cáo Đóng gói & Hướng dẫn Tải AI Workroom (Chi phí 0đ)

> Combo triển khai: **Tauri v2 (Desktop App)** + **PWA (iOS / Android / Browser)** + **GitHub Releases (Phân phối miễn phí 0đ)**

---

## 1. Các thành phần đã tạo & tích hợp

| Thành phần | Đường dẫn | Chức năng |
| :--- | :--- | :--- |
| **PWA Manifest** | `manifest.json` | Khai báo tên app, chế độ toàn màn hình (`standalone`), màu nền/theme tối, icon 192/512 |
| **Service Worker** | `service-worker.js` | Cache shell cơ bản (`/` & `fonts.css`), **tuyệt đối không cache `/api/*`** để đảm bảo Zero-Trust & dữ liệu mới |
| **Đăng ký PWA** | `index.html` | Gắn `<link rel="manifest">`, meta iOS `apple-mobile-web-app-capable`, đăng ký `service-worker.js` |
| **Sidecar Build Script** | `packaging/build_sidecar.sh` | Đóng gói toàn bộ backend **Python FastAPI** thành 1 binary độc lập bằng **PyInstaller** |
| **Tauri v2 Shell** | `packaging/tauri/src-tauri/` | Vỏ native app siêu nhẹ (~15–25 MB), tự bật backend sidecar trên `127.0.0.1:4173` và tự tắt khi đóng app |
| **GitHub Actions Release** | `.github/workflows/release-desktop.yml` | Tự build `macOS arm64 (.dmg)` + `Windows x64 (.exe)` và đăng thẳng lên **GitHub Releases** miễn phí 0đ |

---

## 2. Hướng dẫn phát hành bản tải về (0đ) qua GitHub Releases

1. Đẩy mã nguồn `01_Workroom/` lên GitHub (repo public để GitHub Actions miễn phí hoàn toàn).
2. Tạo tag phiên bản mới để kích hoạt build tự động:
   ```bash
   git tag v3.1.0
   git push origin v3.1.0
   ```
3. Chờ ~5–8 phút trong tab **Actions** → vào tab **Releases** sẽ có sẵn 2 file cài đặt miễn phí:
   - `AI Workroom_3.1.0_aarch64.dmg` (macOS Apple Silicon)
   - `AI Workroom_3.1.0_x64-setup.exe` (Windows 10/11)

*(Hoặc nếu muốn build cục bộ trên Mac: cài Rust + PyInstaller rồi chạy `bash packaging/build_sidecar.sh`.)*

---

## 3. Hướng dẫn cài đặt & tải về cho người dùng cuối (0đ)

### A. Trên **macOS** (file `.dmg` — không mất \$99 Apple Developer)
1. Tải file `.dmg` từ trang **GitHub Releases**.
2. Kéo **AI Workroom** vào thư mục **Applications**.
3. Lần mở đầu tiên: **chuột phải vào icon → Open** (hoặc chạy `xattr -cr "/Applications/AI Workroom.app"`).

### B. Trên **Windows** (file `.exe`)
1. Tải file `.exe` từ trang **GitHub Releases**.
2. Nếu Windows SmartScreen hiện cảnh báo → bấm **More info → Run anyway** để cài đặt.

### C. Trên **iPhone / iPad (iOS)** & **Android** (PWA — 0đ, không cần App Store)
1. Mở link AI Workroom (qua Tailscale hoặc Cloudflare Tunnel nội bộ) bằng **Safari** (iOS) hoặc **Chrome** (Android).
2. **iOS Safari:** bấm nút **Chia sẻ (Share)** → **Thêm vào Màn hình chính (Add to Home Screen)**.
3. **Android Chrome:** bấm menu **⋮** → **Cài đặt ứng dụng (Install app)**.
4. Biểu tượng **Workroom** sẽ xuất hiện như app native toàn màn hình trên điện thoại!

---

## 4. Lưu ý nhanh
- Cần chuẩn bị sẵn 2 ảnh icon: `assets/icon-192.png` và `assets/icon-512.png` (cho PWA) cùng `packaging/tauri/src-tauri/icons/{icon.icns,icon.ico,128x128.png}` (cho Tauri).
- Nếu máy người dùng muốn chạy AI cục bộ (offline), cần cài thêm **Ollama** và pull model nhẹ (`qwen2.5vl:7b` hoặc `qwen3:14b`).
