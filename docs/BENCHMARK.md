# Báo cáo Đánh giá & Đo đạc Thực nghiệm — AI Workroom Zero-Trust

## 1. Tách biệt Thời gian Trình diễn và Độ trễ Đo thật (Bắt buộc lưu ý)

> **CHÚ THÍCH QUAN TRỌNG:** Khi chạy trình diễn tự động trên sân khấu (`security-dashboard-config.js`), mỗi bước xử lý được cố tình giữ tối thiểu **5–10 giây** (tổng chuỗi Màn 1 → Màn 6 khoảng **102 giây**) để người thuyết trình có đủ thời gian giải thích và hội đồng kịp quan sát.
>
> **Đây hoàn toàn là thời gian trình diễn giao diện, KHÔNG phải thời gian thực thi của hệ thống bảo mật.** Toàn bộ các con số độ trễ (`Mean`, `Median`, `P95`, `P99`) và tỷ lệ chặn hiển thị trong Màn 6, Raw Telemetry và `public/data/benchmark_results.json` đều là **số đo thực tế trực tiếp** từ `scripts/benchmark_zerotrust.py` (dùng `time.perf_counter()` trên các module lõi `risk_gate`, `device_auth`, `grounding`, `untrusted`, `SQLite`), tuyệt đối không bị thay đổi hay làm chậm bởi thời gian trình diễn.

---

## 2. Phương pháp đo thực nghiệm (`scripts/benchmark_zerotrust.py`)

- **Số mẫu:** `N = 100` lượt/kịch bản × 6 kịch bản = **600 lượt đo thực tế** (xuất ra `artifacts/benchmark_raw.csv`).
- **Đối chứng 3 Baseline:** So sánh trên cùng **400 lượt tấn công** (kịch bản 3–6) giữa `(a) Chỉ kiểm soát Prompt`, `(b) Token tĩnh`, và `(c) Kiến trúc Zero-Trust 4 lớp đề xuất`.
- **Kiểm chứng chéo mật mã:** 100 vector `ECDSA P-256` (34 hợp lệ, 33 giả mạo ngẫu nhiên, 33 lật 1 bit) đối chiếu với thư viện chuẩn `cryptography`.
- **Môi trường đo thực tế:** Apple M4 Pro · 48 GB RAM · macOS 27.0.1 · Python 3.15.2.

---

## 3. Cách tái lập

```bash
cd "<repo-root>/01_Workroom"
backend/.venv/bin/python scripts/benchmark_zerotrust.py
```

Kết quả được ghi vào `artifacts/benchmark_raw.csv`, `public/data/benchmark_results.json` và `benchmark_results.json`.
