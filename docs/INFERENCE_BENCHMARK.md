# Báo cáo Benchmark Inference & Unified Memory 48GB (Phase 3)

**Thiết bị đo thực tế:** MacBook Pro · Apple M4 Pro (14-core CPU / 20-core GPU) · Unified Memory 48 GB · SSD 512 GB (trống ~263 GB)  
**Hệ điều hành:** macOS 27.0.1 (Build 26A434, arm64) · Python 3.15.2  
**Thời điểm đo:** 2026-11-18 · Cấu hình đo: `num_ctx=8192`, `num_predict=96`, chỉ **1 LLM lớn resident tại một thời điểm** (unload model trước khi load model kế tiếp).

---

## 1. Kết quả Benchmark thực tế 5 Model Ollama hiện có (`v0.40.16`)

Prompt chuẩn tiếng Việt: *"Giải thích ngắn gọn trong 3 câu về lợi ích của bộ nhớ hợp nhất Unified Memory trên Apple Silicon."*

| Model Tag | Kiến trúc / Params | Quantization | VRAM cấp phát (`size_vram`) | Cold Load (`load_ms`) | Warm TTFT (`prompt_eval`) | Tốc độ sinh (`tokens/s`) | Memory Free % | Swap sau chạy |
|---|---|---|---|---|---|---|---|---|
| `qwen3:14b` | `qwen3` · 14.8B (Dense) | `Q4_K_M` | **9.17 GB** | 2,333 ms | **308 ms** | **25.2 tok/s** | 72% | 0 MB |
| `nemotron-3.5-lightning:latest` | `nemotron_h` · 32.9B (Hybrid) | `nvfp4` | **17.75 GB** | 16,170 ms | 4,304 ms | **41.4 tok/s** | 54% | 2,744 MB |
| `gemma3:27b` | `gemma3` · 27.0B (Dense + CLIP Vision) | `Q4_K_M` | **15.61 GB** | 8,417 ms | 626 ms | **13.4 tok/s** | 53% | 2,664 MB |
| `qwen3-coder:30b` | `qwen3moe` · 30.5B (MoE) | `Q4_K_M` | **18.04 GB** | 9,638 ms | **280 ms** | **75.8 tok/s** | 52% | 2,024 MB |
| `deepseek-r1:32b` | `qwen2` · 32.8B (Dense) | `Q4_K_M` | **19.89 GB** | 9,888 ms | **372 ms** | **11.3 tok/s** | 46% | 1,992 MB |

### Phân tích kỹ thuật từ số đo thật

1. **Hiệu năng đột phá của MoE (`qwen3-coder:30b`)**: Dù có tổng tham số 30.5B (chiếm 18.04 GB VRAM), kiến trúc Mixture-of-Experts (`qwen3moe`) chỉ kích hoạt ~3.3B tham số trên mỗi token nên đạt **75.8 tokens/s** và Warm TTFT chỉ **280 ms** — nhanh gấp ~6 lần model dense 32B.
2. **So sánh `qwen3:14b` vs `nemotron-3.5-lightning:latest` cho vai trò Chat nhanh**:
   - `qwen3:14b` chỉ tốn **9.17 GB VRAM**, thời gian nạp model nhanh gấp 7 lần (2.3s so với 16.2s), độ trễ token đầu tiên (Warm TTFT) chỉ **308 ms** và không gây swap (0 MB).
   - `nemotron-3.5-lightning:latest` có tốc độ sinh token cao hơn (**41.4 tok/s** nhờ hybrid Mamba/Transformer + `nvfp4`) nhưng nặng 32.9B (17.75 GB VRAM) và mất ~4.3s prefill.
   - **Quyết định Role Mapping mặc định**: Đặt `qwen3:14b` làm model mặc định cho `chat` (độ trễ phản hồi tức thì, tiết kiệm RAM) và `lightweight`; người dùng có thể chuyển `chat` sang `nemotron-3.5-lightning:latest` hoặc pin Nemotron khi cần throughput dài.
3. **Quản lý Context & KV Cache**:
   - Khi để mặc định (32k–262k context), `qwen3:14b` chiếm tới 13 GB VRAM. Khi giới hạn `num_ctx=8192..16384` qua `ModelManager`, VRAM giảm xuống còn **9.17 GB**, tiết kiệm gần 4 GB Unified Memory mà vẫn đáp ứng hoàn hảo cho chat và RAG top-5 chunks.
4. **Hành vi Swap khi chuyển đổi liên tiếp 5 model lớn (tổng ~82.3 GB trên đĩa)**:
   - Khi nạp tuần tự các model 18–20 GB, macOS đẩy một phần trang bộ nhớ nền sang swap (~2.0–2.7 GB) nhưng **Memory Free vẫn giữ ở mức 46%–72%** và pressure level ở trạng thái **Normal (level 1)**.
   - Điều này chứng minh quy tắc **`MAX_CONCURRENT_GENERATIONS=1` và tự động unload model lớn cũ trước khi nạp model lớn mới** là bắt buộc để không làm tràn 48 GB Unified Memory.

---

## 2. Khảo sát & Kiểm chứng MLX-LM (Phase 3)

- **Môi trường cô lập:** `~/Library/Application Support/LocalAI/mlx/.venv` (Python 3.15.2).
- **Phiên bản cài đặt thành công:** `mlx 0.32.4`, `mlx-lm 0.32.2`, nhận diện đúng thiết bị `Device(gpu, 0)` trên Apple M4 Pro.
- **Đánh giá tương thích & Quyết định kiến trúc:**
  1. 5 model hiện có của người dùng đang lưu trong `~/.ollama/models` dưới định dạng blob GGUF/manifest riêng của Ollama (`nvfp4` và `Q4_K_M`), **không thể nạp trực tiếp vào MLX-LM nếu không tải bản safetensors 4-bit riêng từ HuggingFace** (sẽ tốn thêm 9–20 GB SSD cho mỗi model bị trùng lặp).
  2. Ollama `0.40.16` trên Apple M4 Pro đã chạy 100% GPU Metal với tốc độ rất cao (`75.8 tok/s` trên `qwen3-coder:30b`, `41.4 tok/s` trên `nemotron-3.5-lightning`), hỗ trợ sẵn tool calling, thinking mode, vision (`gemma3:27b`), và embeddings (`bge-m3:latest`).
  3. **Kết luận:** Giữ **Ollama làm provider mặc định duy nhất trong production** để không nhân đôi dung lượng model trên SSD 512 GB. Môi trường `mlx-lm` đã được cài sẵn trong `~/Library/Application Support/LocalAI/mlx/.venv` và khai báo trạng thái `benchmark_only` trong `/api/v1/health`, sẵn sàng khi người dùng muốn thử nghiệm model MLX chuyên biệt.
