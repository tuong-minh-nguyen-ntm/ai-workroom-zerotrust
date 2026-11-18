# AI Local Workstation — Agentic OS Workroom (MacBook Pro M4 Pro · 48GB)

Hệ thống AI Workstation local chạy trên **MacBook Pro M4 Pro (48 GB Unified Memory · 512 GB SSD)**, giữ nguyên 100% giao diện HTML hiện tại (`index.html`, `workroom.js`, `bridge-client.js`) cùng các kết nối **Ollama, Codex CLI (read-only), Claude Desktop, Antigravity Desktop, Google AI Studio (Gemini)** và nâng cấp lên nền tảng **FastAPI Modular Monolith (`/api/v1`)**.

## Tính năng chính

- **Giao diện hiện tại được bảo toàn 100%**, bổ sung nút mở **LocalAI Workstation · v1 Console** (`workstation-drawer.js`).
- **5 Model Ollama được bảo toàn nguyên vẹn** (kèm `bge-m3:latest` cho RAG):
  - `qwen3:14b` (9.3 GB · Chat nhanh / Lightweight · 25.2 tok/s)
  - `nemotron-3.5-lightning:latest` (19 GB · Hybrid `nvfp4` · 41.4 tok/s)
  - `gemma3:27b` (17 GB · General / Vision · 13.4 tok/s)
  - `qwen3-coder:30b` (18 GB · MoE Coding · **75.8 tok/s**)
  - `deepseek-r1:32b` (19 GB · Reasoning · 11.3 tok/s)
- **Quản lý Unified Memory 48 GB**: Chính sách tối đa 1 LLM lớn resident tại một thời điểm, hỗ trợ Pin/Load/Unload an toàn, tự động chặn load khi bộ nhớ ở mức Critical.
- **Hybrid RAG Local**: Parse PDF/DOCX/TXT/MD/CSV/XLSX, chia chunk theo cấu trúc, kết hợp FTS5 + `sqlite-vec` (`bge-m3:latest`), trả về trích dẫn nguồn + trang.
- **Coding, Research, Automation Agents**: Sandbox theo workspace được cấp quyền, chặn file nhạy cảm (`.env`, SSH key), yêu cầu phê duyệt (diff approval) trước mọi thao tác ghi file hoặc chạy lệnh test trong allowlist.

## Khởi chạy nhanh

```zsh
./scripts/start.sh
open http://127.0.0.1:4173
```

## Tài liệu chi tiết

- [Báo cáo Audit ban đầu (Phase 0)](docs/INITIAL_AUDIT.md)
- [Kiến trúc hệ thống](docs/ARCHITECTURE.md)
- [Đặc tả REST & SSE API](docs/API.md)
- [Báo cáo Benchmark 5 Model & Memory 48GB](docs/INFERENCE_BENCHMARK.md)
- [Hướng dẫn Vận hành, Backup/Restore & Lấy Google AI Studio API Key](docs/OPERATIONS.md)
