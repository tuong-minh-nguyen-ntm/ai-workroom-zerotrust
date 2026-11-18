# Phase 0 — Báo cáo hiện trạng (chỉ đọc)

Thời điểm: 2026-11-18 21:24 · Chưa có file nào trong dự án bị tạo, sửa hay xóa.

## 1. Hệ thống

| Hạng mục | Thực tế đo được |
|---|---|
| macOS | 27.0.1 (26A434), arm64 |
| Chip / RAM | Apple M4 Pro / 48 GB (51539607552 bytes) |
| SSD | 460 Gi, **còn trống 265 Gi** (đạt mục tiêu giữ 70–100 GB trống) |
| Memory | free 95%, swap 0 MB, không model nào đang load |
| Python | 3.15.2 (Homebrew, `/opt/homebrew/bin/python3`) ⚠️ rất mới, FastAPI/MLX/PyMuPDF có thể chưa có wheel |
| Node | `~/.local/bin/node` |
| Git | có, nhưng **chưa thư mục dự án nào là Git repo** |

## 2. Ollama

- Phiên bản 0.40.16, binary `/usr/local/bin/ollama`, API `127.0.0.1:11434` (chỉ loopback ✅)
- `OLLAMA_HOST` / `OLLAMA_MODELS` không đặt → model store mặc định `~/.ollama/models` (78G)
- Cổng đang mở khác: `*:5000`, `*:7000` (ControlCenter / AirPlay, của macOS, không liên quan)

## 3. Năm model, đều có đúng tag như spec

| Tag | ID | Disk | Arch | Params | Quant | Context | Capabilities |
|---|---|---|---|---|---|---|---|
| `nemotron-3.5-lightning:latest` | 29a422b3cf50 | 19 GB | nemotron_h | 32.9B | **nvfp4** | 262144 | completion, tools, thinking (mặc định bật) |
| `deepseek-r1:32b` | edba8017331d | 19 GB | qwen2 | 32.8B | Q4_K_M | 131072 | completion, tools, thinking |
| `gemma3:27b` | 6be2e2ba6843 | 17 GB | gemma3 | 27.0B | Q4_K_M | 131072 | completion, **vision** (không có tools) |
| `qwen3-coder:30b` | 06c1097efce0 | 18 GB | qwen3moe (MoE) | 30.5B | Q4_K_M | 262144 | completion, tools |
| `qwen3:14b` | bdbd181c33f2 | 9.3 GB | qwen3 | 14.8B | Q4_K_M | 40960 | completion, tools, thinking |

Những điểm ảnh hưởng tới thiết kế:
- Nemotron 32.9B nên không phải model "nhẹ". Nó bật thinking mặc định, nên với vai trò "Chat nhanh" phải tắt thinking hoặc dùng `qwen3:14b`. Cần benchmark trước khi chọn.
- Gemma3 không hỗ trợ tool calling nên không giao cho agent.
- Không đặt context bằng giá trị tối đa (262k). KV cache sẽ vượt ngân sách RAM, cần giới hạn khoảng 8k–32k theo từng model.

## 4. ⚠️ Phát hiện quan trọng: frontend HTML

Workspace hiện tại `~/Projects/AgentFlow` **không có frontend HTML hay backend nào**. Nó chứa một app Swift Playgrounds (`AgentFlow.swiftpm`) và 3 file markdown.

Tìm trên toàn bộ thư mục home thì có các ứng viên:

| Đường dẫn | Mô tả | Khớp spec? |
|---|---|---|
| `~/Project/Workroom/01_Workroom/` | "Agentic OS": `index.html` (653 dòng) + `workroom.js` + `bridge-client.js`, server Node `server.mjs` ở `127.0.0.1:4173`, gọi Ollama qua `/api/run`, có MCP server `agentic-os-local`. Hiện không chạy. README vẫn ghi 4 model cũ. | **Khả năng cao nhất** |
| `~/Project/Aiapp/my_ai_app/` | Streamlit `app.py` (154 KB) + venv Py3.9 + SQLite, `colibri/web` | Không phải HTML thuần |

Cả hai đều **chưa có Git**.

## 5. Luồng hiện tại (nếu là Workroom)

```mermaid
flowchart LR
  B["Browser index.html + workroom.js"] -->|"/api/run, /api/health"| S["server.mjs Node :4173"]
  S --> O["Ollama :11434"]
  S --> G["Gemini API (Keychain)"]
  S --> C["Codex CLI read-only"]
  M["mcp-server.mjs"] --> O
```

## 6. Kế hoạch triển khai đề xuất

| Bước | Việc | Rủi ro |
|---|---|---|
| 0b | `git init` + commit ban đầu cho thư mục frontend được chọn, kèm bản sao tar có timestamp vào `~/Library/Application Support/LocalAI/backups/`. Viết `docs/INITIAL_AUDIT.md` vào repo. | Thấp, chỉ thêm file |
| 1 | Tạo `backend/` FastAPI chạy trong venv riêng, dùng **Python 3.12/3.13 nếu có sẵn trên máy** (không cài Python toàn cục, sẽ hỏi trước). Ollama provider, SSE chat, cancel, SQLite conversations, bind 127.0.0.1. FastAPI phục vụ luôn file HTML hiện có (không sửa giao diện) và chỉ đổi lớp gọi API trong JS. `server.mjs` vẫn được giữ để rollback. | Trung bình |
| 2 | Model registry (5 model, metadata lấy thật từ `/api/show`), role mapping, queue 1+2, memory manager (`memory_pressure`, `vm.swapusage`), load/unload qua `keep_alive` | Trung bình |
| 3 | MLX benchmark trong venv tách riêng. Phải tải model MLX nên cần xác nhận trước. | Cao (tải về) |
| 4–6 | RAG, Agents, Dashboard/ops theo spec | — |

Role mapping ban đầu (có thể sửa): Chat nhanh → `qwen3:14b` (Nemotron chờ benchmark) · Reasoning → `deepseek-r1:32b` · Coding → `qwen3-coder:30b` · General/Vision → `gemma3:27b` · Low-memory → `qwen3:14b`.

## 7. Câu hỏi cần chốt trước khi làm tiếp

1. Frontend HTML "hiện tại" là `~/Project/Workroom/01_Workroom` phải không? Hay là một thư mục khác?
2. Đặt backend mới ở đâu: bên cạnh frontend đó, hay trong `~/Projects/AgentFlow`? (App Swift thì giữ nguyên.)
3. Có giữ các tính năng Gemini/Codex/Desktop handoff của Workroom trong backend mới không, hay chỉ làm Ollama trước?
4. Đồng ý cho `git init` và tạo backup tar (bước 0b) chưa?
