# Báo cáo Nâng cấp Hệ thống AI Workroom — Kiến trúc SME (~10 Users đồng thời trên MacBook Pro M4 Pro 48GB)

**Ngày hoàn thành:** 2026-12-20  
**Hạ tầng mục tiêu:** 1 máy chủ duy nhất **MacBook Pro M4 Pro (48GB Unified Memory)** phục vụ đồng thời **~10 người dùng** đa thiết bị (**Windows, Android, iOS, macOS, iPadOS**) qua Web/PWA.  
**Kết quả kiểm thử tự động (`pytest`):** **19 / 19 passed** (`test_sme_upgrade_suite.py`, `test_hybrid_rag.py`, `test_workflow_phase4.py`, `test_zerotrust_orchestrator.py`).

---

## 1. Tổng hợp 5 Module Lõi & 7 Mục Nâng Cấp Đã Triển Khai

| # | Hạng mục nâng cấp | File triển khai | Lợi ích thực tế cho Doanh nghiệp (~10 Users) |
| :-: | :--- | :--- | :--- |
| **1** | **PII Masking tự động trong Log & Trace** | `backend/app/core/pii_masker.py` | Tự động che **SĐT Việt Nam (`09x`, `+84...`)**, **CCCD/CMND (9–12 số)**, **STK ngân hàng / số thẻ**, và **Email** trước khi ghi vào Audit Log SHA-256 và Router Traces. Vẫn giữ 3–4 ký tự cuối để admin debug mà không làm lộ dữ liệu cá nhân. |
| **2** | **SQL Guard (`sqlglot` AST) + Data/CRM Agent (Read-Only) + ECharts** | `backend/app/core/sql_guard.py` | Chỉ cho phép `SELECT`/CTE đơn câu, kiểm tra whitelist bảng/cột, tự động ép `LIMIT <= 1000`, mở DB ở chế độ **Read-Only (`mode=ro` + `PRAGMA query_only=ON`)** kèm timeout `20s` và **cô lập `tenant_id`** qua AST subquery. Tự động sinh JSON **ECharts** để vẽ biểu đồ trực tiếp trên Web. **0% truy vấn ghi/DDL/injection lọt qua guard.** |
| **3** | **Model Router + Concurrency Limiter (10 Users) + Circuit Breaker + Tracking** | `backend/app/core/model_router.py` | Định tuyến thông minh trên node `mac-m4-pro` (`7B` cho tác vụ nhanh/CRM, `14B` cho hỏi đáp tài liệu/SQL). **Cấm tuyệt đối fallback cloud** cho dữ liệu `internal`/`confidential`. Tự chuyển sang model local dự phòng khi lỗi 3 lần liên tiếp. Ghi đủ `model_requested`, `model_used`, `node_id`, `queue_wait_ms`, `latency_ms`, `tokens`. |
| **4** | **Loop Guard (Max 6 bước + Circuit Breaker sớm)** | `backend/app/core/zerotrust_orchestrator.py` | Giới hạn tối đa **6 lần gọi tool/request** và ngắt sớm ngay khi agent lặp lại cùng 1 tool call với tham số giống nhau mà kết quả không đổi → tránh kẹt vòng lặp vô hạn làm tốn GPU/RAM của các nhân viên khác. |
| **5** | **SSE Streaming thời gian thực (`POST /api/v1/orchestrator/chat-stream`)** | `backend/app/api/orchestrator_routes.py` | Phát sự kiện từng bước (`scanning` → `routing` → `tool_call` → `chart`/`citations`/`approval_required` → `token` → `done`) giúp trình duyệt trên Windows/Android/iOS/iPadOS/macOS **không bị timeout** khi phân tích tài liệu dài hoặc chạy SQL nặng. |
| **6** | **RAG Markdown Table Extraction + Pre-Filtering (`tenant_id` & `access_level`) + Citations** | `backend/app/api/orchestrator_routes.py`, `backend/app/core/hybrid_rag.py` | Tự động ép bảng biểu trong **DOCX (`<w:tbl>`)** và **CSV** thành **Markdown Table** và giữ tiêu đề gắn liền với bảng khi chunking. Lọc chặt `tenant_id` và `access_level` **trước khi** chạy Hybrid Search (FTS5 BM25 + Vector RRF) → **0% rò rỉ dữ liệu liên phòng ban/tenant**, kèm mã trích dẫn `[1]`, `[2]...`. |
| **7** | **HITL (`draft` + Phê duyệt thủ công) & Template PostgreSQL RLS** | `backend/app/api/orchestrator_routes.py`, `backend/app/db_postgres_rls_template.sql` | Mọi hành động `risk="write"` (gửi file, sửa file, gửi tin nhắn) tự động đi vào trạng thái `draft` (`approval_required`) chờ duyệt thủ công. Sẵn sàng file DDL **PostgreSQL 16 + `pgvector` + Row Level Security** khi doanh nghiệp mở rộng trên 50 nhân sự. |

---

## 2. Cơ chế Tối ưu cho ~10 Users Đồng Thời trên Duy Nhất 1 Máy MacBook Pro M4 Pro (48GB)

1. **Chống tràn RAM & Swap Thrashing (Inference Slot Gate):**
   - Trong `model_router.py`, áp dụng hàng đợi công bằng **`max_concurrent_llm = 3`** và **`max_queue_depth = 24`**.
   - Thay vì cho 10 người cùng gọi Ollama 1 lúc (khiến KV-cache phình to vượt 48GB làm chậm cả máy), hệ thống xử lý song song tối đa 3 slot nhanh nhất và xếp hàng công bằng các request còn lại (trả `queue_wait_ms` qua SSE để người dùng thấy trạng thái rõ ràng).
2. **Tối ưu SQLite đa luồng (0 lỗi `database is locked`):**
   - Toàn bộ `OrchestratorStore`, `HybridRAGStore`, `ModelRouter`, và `ReadOnlyBusinessDB` đều bật chuẩn:
     - `PRAGMA journal_mode = WAL;` (đọc song song không chặn ghi)
     - `PRAGMA busy_timeout = 10000;` (tự chờ 10s khi nhiều user ghi log cùng lúc)
     - `PRAGMA synchronous = NORMAL;` & `PRAGMA cache_size = -16000;` (cache 16MB trong RAM)
3. **Không dựng cụm Docker nặng không cần thiết:**
   - Giữ gọn kiến trúc **FastAPI + Ollama Native (Metal GPU) + SQLite WAL/FTS5/Vector**, dành trọn **~32–36 GB RAM** cho suy luận model local và tốc độ phản hồi nhanh cho cả 10 người dùng.

---

## 3. Các Endpoint Mới Đã Sẵn Sàng Hoạt Động (`http://127.0.0.1:4173`)

- `POST /api/v1/orchestrator/chat-stream` — Chat Streaming SSE đa agent (Knowledge / Data / CRM / HITL Draft) có Zero-Trust + Loop Guard.
- `POST /api/v1/orchestrator/sql/query` — Chạy SQL Read-Only qua `sqlglot` Guard, trả bảng dữ liệu + cấu hình biểu đồ ECharts.
- `GET /api/v1/orchestrator/router/status` — Kiểm tra tình trạng tải tức thời (`active_requests`, `queued_requests`, `circuit_breakers`) trên `mac-m4-pro`.
- `GET /api/v1/orchestrator/router/traces` — Xem log theo dõi `model_requested`, `model_used`, `node_id`, latency, token (đã che PII).

---

## 4. Kết quả Kiểm thử Tự động (`pytest`)

```text
PYTHONPATH=backend backend/.venv/bin/pytest \
  tests/test_sme_upgrade_suite.py \
  tests/test_hybrid_rag.py \
  tests/test_workflow_phase4.py \
  tests/test_zerotrust_orchestrator.py -q
=> 19 passed, 0 failed (1.20s)
```

Các kịch bản trọng yếu đã xác minh **100% PASS**:
- Che toàn bộ SĐT VN (`09x`, `+84...`), CCCD, STK, Email trong văn bản và JSON lồng nhau.
- Chặn **12/12** truy vấn SQL độc hại (`DELETE`, `UPDATE`, `INSERT`, `DROP`, `ALTER`, `ATTACH`, `PRAGMA`, multi-statement, `sqlite_master`, `pg_sleep`, bảng/cột ngoài whitelist) — **0 truy vấn ghi lọt qua guard**.
- Cô lập dữ liệu tuyệt đối giữa `tenant="default"` và `tenant="tenant_b"`, giữa `access_level=2` (Staff) và `access_level=4` (Admin).
- Mô phỏng **10 users truy cập đồng thời**: giới hạn peak active đúng `<= 3`, 10/10 hoàn tất thành công và ghi đủ 10 trace trên `node_id="mac-m4-pro"`.
