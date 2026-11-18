# Kiến trúc Hệ thống AI Local Workstation

## 1. Tổng quan Kiến trúc Modular Monolith

Hệ thống được thiết kế theo mô hình **Modular Monolith** chạy trên một tiến trình **FastAPI (`127.0.0.1:4173`)** duy nhất để tối ưu hóa 48 GB Unified Memory trên MacBook Pro M4 Pro:

```mermaid
flowchart TD
  UI["Frontend HTML hiện tại (index.html + workroom.js + bridge-client.js + workstation-drawer.js)"]
  API["FastAPI Modular Monolith (127.0.0.1:4173)"]
  LEG["Legacy Router (/api/health, /api/run, /api/news, /api/gemini/*, /api/desktop/*)"]
  V1["Workstation API v1 (/api/v1/*)"]
  MM["ModelManager & Auto Router (1 Large LLM Resident Policy)"]
  MEM["MemoryManager (memory_pressure + vm.swapusage + psutil)"]
  Q["GenerationQueue (Concurrent=1, Queued=2)"]
  RAG["RagService (PyMuPDF/docx/openpyxl + FTS5 + sqlite-vec + bge-m3)"]
  AG["AgentService (Coding / Research / Automation + Approval Gate)"]
  OLL["Ollama Engine (127.0.0.1:11434 · 5 LLMs + bge-m3)"]
  DB[("SQLite WAL + FTS5 + sqlite-vec\n~/Library/Application Support/LocalAI/databases/localai.db")]

  UI -->|HTTP REST + SSE| API
  API --> LEG
  API --> V1
  LEG --> Q
  V1 --> Q
  V1 --> MM
  V1 --> MEM
  V1 --> RAG
  V1 --> AG
  MM --> OLL
  RAG --> OLL
  AG --> MM
  AG --> RAG
  V1 --> DB
  RAG --> DB
  AG --> DB
```

## 2. Bảo toàn Giao diện & Tương thích Ngược

- **`index.html`, `workroom.js`, `bridge-client.js` được giữ nguyên trạng 100%**.
- Toàn bộ các tính năng cũ gồm **Ollama local, Codex CLI read-only review, Google AI Studio (Gemini qua macOS Keychain), Claude Desktop & Antigravity Desktop handoff, và MCP Server (`mcp-server.mjs`)** tiếp tục hoạt động trên đúng cổng `127.0.0.1:4173`.
- Các tính năng Workstation mới (Chat SSE streaming + Stop, Model Center, RAG Document Center, Agent Center với Diff Approval, System Dashboard, Settings) có thể gọi qua REST/SSE `/api/v1/*` hoặc mở từ nút **LocalAI Workstation · v1 Console** ở góc trái dưới màn hình.

## 3. Chính sách Quản lý 48 GB Unified Memory

1. **Một LLM lớn resident tại một thời điểm**: Khi chuyển sang model lớn khác, `ModelManager.ensure()` kiểm tra các model đang nạp qua `/api/ps`. Nếu có model lớn khác đang nạp (không phải model embedding `bge-m3`), hệ thống chỉ unload khi model đó không còn active request và không bị ghim (`pinned`).
2. **Bảo vệ trạng thái Critical**: Nếu `memory_manager.state()` báo `critical`, hệ thống từ chối nạp model mới với mã lỗi `503 MEMORY_CRITICAL`.
3. **Giới hạn Concurrency**: `MAX_CONCURRENT_GENERATIONS=1`, `MAX_QUEUED_GENERATIONS=2`, parse tài liệu và tính embedding đều có semaphore riêng.
