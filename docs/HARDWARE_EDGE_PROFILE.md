# Hardware & Edge AI Systems Prototyping Profile

> **Candidate:** Minh Nguyễn (`Tuong Minh Nguyen`)  
> **Academic Foundation:** Dual-Degree Engineering Background — **Integrated Circuit (IC) Design** + **Materials Technology**  
> **Core Engineering Focus:** Local-First Autonomous AI Systems, Hardware-Backed Cryptographic Security, Unified-Memory Inference Optimization, and Cross-Device Mesh Networking

---

## 1. Engineering Positioning: Bridging Silicon, Hardware Root-of-Trust & Autonomous AI

Most AI agent prototypes treat security and resource management as purely cloud-side software abstractions. Grounded in a dual engineering background in **Integrated Circuit Design** (hardware roots of trust, memory hierarchy, cryptographic primitives, deterministic state machines) and **Materials Technology** (thermal/power budgets, empirical characterization, reproducible measurement with confidence intervals), my work focuses on **deploying autonomous multi-agent systems directly on constrained local & edge hardware** without sacrificing security or throughput.

---

## 2. Implemented Hardware, Edge & Cross-Device Stack (Verified in Workspace)

### A. Apple Silicon Unified-Memory Local Inference Node (MacBook Pro M4 Pro · 48 GB)
- **Single-Resident Memory Governance (`backend/app/core/model_manager.py`, `memory_manager.py`):** Designed an adaptive `ModelManager` enforcing a 1-large-LLM-resident policy with `MAX_CONCURRENT_GENERATIONS=1`, dynamic KV-cache capping (`num_ctx=8192–16384`), and live macOS `memory_pressure` / `vm.swapusage` telemetry.
- **Measured Efficiency (`benchmarks/cv_metrics.json`, `docs/INFERENCE_BENCHMARK.md`):**
  - `qwen3-coder:30b` (MoE 30.5B / 3.3B active, `Q4_K_M`): **75.8 tok/s**, **280 ms** warm TTFT, `18.04 GB` VRAM.
  - `qwen2.5vl:7b` (Always-Hot Vision/Automation): **51.64 tok/s**, **145.9 ms** TTFT (live probe).
  - `qwen3:14b` (Dense 14.8B, `Q4_K_M`): **25.2 tok/s**, **308 ms** warm TTFT, `9.17 GB` VRAM, **0 MB swap** (~4 GB VRAM saved vs. uncapped context).
  - `gemma3:27b` (**13.4 tok/s**) & `deepseek-r1:32b` (**11.3 tok/s**) swapped cleanly on demand while maintaining **46%–72% free Unified Memory** under Normal pressure.
- **MLX-LM Co-Evaluation:** Configured an isolated Apple Silicon GPU `mlx-lm` (`0.32.2`) environment alongside Ollama Metal to evaluate quantization trade-offs without duplicating 82+ GB of weights on a 512 GB SSD.

### B. Hardware-Backed Asymmetric Security Root-of-Trust (iPhone 16 Pro Max Secure Enclave)
- **Non-Extractable ECDSA P-256 Keys (`AIWorkroomIOS/AIWorkroom/DeviceCryptoAuth.swift`, `backend/app/core/device_auth.py`):** Eliminated spoofable client boolean flags (`biometric_verified: true`) by binding privileged macOS agent actions to hardware keys generated inside the iPhone **Apple Secure Enclave** with `.biometryCurrentSet` (3D Face ID hardware gating).
- **Zero-Trust Cryptographic Handshake:** 8-digit out-of-band pairing ceremony (2-min TTL, 5-attempt lockout) + **atomic single-use 90s SQLite nonces** + canonical `params_sha256` payload binding. Verified at **2.37 ms mean / 2.73 ms P95** server-side verification latency (`100/100` exact match against `cryptography` test vectors).
- **Zero-Latency Screen & Input Bridge (`backend/bin/macos_stream.swift`):** Built native Swift `ScreenCaptureKit` 30 FPS streaming + Frame-0 seeding (`<80 ms`) and `CGEvent` hardware keycode injection for remote macOS supervision over 4G/5G.

### C. Cross-Device Zero-Trust Mesh Networking (Two-Tailnet WireGuard Partitioning)
- **Strict Network Isolation (`backend/app/core/tailscale_manager.py`, `auth_context.py`, `WorkroomHTTP.swift`):** Partitioned cross-device connectivity across dual WireGuard/Tailscale networks (`100.64.0.0/10`, `fd7a:115c:a1e0::/48`) and Bonjour mDNS (`*.local`) with DNS-rebinding `Host`/`Origin` validation:
  - **Private Admin Tailnet + Authenticated Home LAN:** Full hardware-signed admin orchestration, Bearer token auto-refresh, and remote macOS control.
  - **Shared Public Tailnet:** Hard-isolated to non-admin local/cloud chat with **0% OS or admin API surface**.
- **24/7 Self-Healing macOS Supervisor (`scripts/start_workroom_boot.sh`):** Dual-stack `[::]:4173` LaunchAgent with `caffeinate`, Bonjour service advertisement, FD-leak-free SQLite WAL (`_ClosingConnection`), and automated weekly iOS provisioning renewal.

---

## 3. Transferable Hardware & Embedded Systems Competencies
- **IC Design Mindset Applied to AI Systems:** Deterministic state-machine design (Taint Gate & Risk Gate), cryptographic protocol verification (ECDSA P-256, SHA-256 hash chaining), and memory-bandwidth-aware model scheduling.
- **Materials & Experimental Rigor:** Statistical evaluation using **95% Wilson confidence intervals**, controlled 3-baseline ablation studies (`N=400` attacks), and transparent failure reporting on adaptive red-team suites (`20` adversarial cases).
- **Note on External Hardware Prototyping:** While the current software repository focuses on Apple Silicon + Secure Enclave + WireGuard edge orchestration, the same lightweight Python/C++/Swift control-plane patterns extend directly to Linux edge nodes, microcontroller telemetry (ESP32/TinyML), and CAD/hardware-in-the-loop verification workflows.
