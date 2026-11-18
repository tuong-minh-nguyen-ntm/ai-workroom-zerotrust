# Tài liệu Đặc tả API (`/api/v1` & Legacy `/api`)

Tất cả endpoint chỉ bind trên `127.0.0.1:4173` và kiểm tra header `Origin` chống CSRF từ trang web bên ngoài.

---

## 1. Health & System

- `GET /api/v1/health` — Kiểm tra trạng thái SQLite, Ollama, trạng thái bộ nhớ (`normal`/`caution`/`critical`) và hàng đợi.
- `GET /api/v1/system/memory` — Thông số Unified Memory 48GB, `memory_pressure`, `vm.swapusage`, và danh sách model đang resident.
- `GET /api/v1/system/storage` — Dung lượng SSD trống và cảnh báo nếu dưới 70 GB.
- `GET /api/v1/system/metrics` — Tổng hợp CPU, RAM, Swap, Disk, Queue, và tốc độ sinh token (`tokens_per_s`, `ttft_ms`) của các request gần nhất.
- `GET /api/v1/system/diagnostics` — Xuất báo cáo chẩn đoán đã loại bỏ toàn bộ secret và nội dung người dùng.

---

## 2. Chat & Conversations

- `POST /api/v1/chat/completions`
  - Payload:
    ```json
    {
      "conversation_id": null,
      "message": "Phân tích đoạn code này",
      "provider": "auto",
      "model": "auto",
      "stream": true,
      "use_rag": true,
      "options": {"temperature": 0.4, "max_tokens": 2048, "think": false}
    }
    ```
  - Khi `stream: true`, trả về SSE với các sự kiện: `message_start`, `citations` (nếu `use_rag: true`), `thinking`, `token`, `message_end`, hoặc `error`.
- `POST /api/v1/chat/{request_id}/cancel` — Hủy luồng sinh token đang chạy và đóng kết nối tới Ollama.
- `GET /api/v1/conversations`, `POST /api/v1/conversations`, `GET /api/v1/conversations/{id}`, `PATCH /api/v1/conversations/{id}`, `DELETE /api/v1/conversations/{id}`.

---

## 3. Models & Role Registry

- `GET /api/v1/models` — Danh sách 5 model chính + `bge-m3:latest` kèm metadata thực tế từ Ollama (`/api/tags` + `/api/show`), trạng thái `loaded`/`unloaded`, VRAM, roles và `context_limit`.
- `GET /api/v1/models/status` — Danh sách model đang nằm trong RAM (`/api/ps`) và số request đang chạy.
- `POST /api/v1/models/load` — Nạp model an toàn (tự unload model lớn khác nếu không bị pin).
- `POST /api/v1/models/unload` — Giải phóng model khỏi RAM (`keep_alive=0`) khi không có active request.
- `POST /api/v1/models/pin` — Ghim hoặc bỏ ghim model (`{"model": "qwen3:14b", "pin": true}`).
- `GET /api/v1/models/roles` & `PATCH /api/v1/models/roles` — Xem và cập nhật ánh xạ vai trò (`chat`, `reasoning`, `coding`, `general`, `lightweight`, `embedding`).

---

## 4. Documents & Hybrid RAG

- `POST /api/v1/documents?sync=true` — Upload multipart file (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.xlsx`, tối đa 50 MB, kiểm tra magic bytes). Tự động parse, chia chunk theo đoạn/heading, tạo vector bằng `bge-m3:latest` và lưu vào SQLite FTS5 + `sqlite-vec`.
- `GET /api/v1/documents`, `GET /api/v1/documents/{id}`, `POST /api/v1/documents/{id}/reindex`, `DELETE /api/v1/documents/{id}` (chuyển file gốc vào `documents/trash` thay vì xóa hủy diệt).
- `POST /api/v1/search` — Tìm kiếm kết hợp Hybrid (Reciprocal Rank Fusion giữa FTS5 keyword search và `sqlite-vec` cosine distance) kèm trích dẫn `citations`.

---

## 5. Agents & Tasks

- `GET /api/v1/agents/tools` — Danh sách tool trong Tool Registry cùng quyền hạn và cờ `confirmation_required`.
- `POST /api/v1/agents/{agent_name}/run` (`coding`, `research`, `automation`)
  - **Coding Agent**: Mặc định chỉ đọc trong `workspaces` được cấp quyền, chặn `.env`/SSH key/credentials. Khi gọi `action: "propose_patch"` hoặc `action: "run_command"`, task chuyển sang trạng thái `awaiting_approval` kèm bản xem trước unified diff.
  - **Research Agent**: Kết hợp RAG local và kiến thức model, hiển thị rõ thông báo đang chạy ở chế độ Local Research khi chưa cấu hình web provider.
  - **Automation Agent**: Chạy workflow nhiều bước, tạm dừng chờ phê duyệt trước bước có side-effect.
- `GET /api/v1/tasks`, `GET /api/v1/tasks/{task_id}`, `POST /api/v1/tasks/{task_id}/cancel`, `POST /api/v1/tasks/{task_id}/approve`.

---

## 6. Settings

- `GET /api/v1/settings`, `PATCH /api/v1/settings`, `POST /api/v1/settings/reset`.
