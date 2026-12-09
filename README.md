# AI Workroom V3.1 — Local Multi-Agent Platform & Hardware-Backed Zero-Trust Control Plane

[![Tests](https://img.shields.io/badge/Tests-60%2F60%20Passing-2ea44f?style=flat-square&logo=pytest)](backend/tests/)
[![Eval Harness](https://img.shields.io/badge/Eval%20Harness-30%2F30%20(100%25)-2ea44f?style=flat-square)](backend/app/core/eval_harness.py)
[![Zero-Trust Containment](https://img.shields.io/badge/Attack%20Containment-100%25%20(400%2F400)-0969da?style=flat-square&logo=shield)](benchmarks/cv_metrics.json)
[![Stack](https://img.shields.io/badge/Stack-Python%203.11%2B%20%7C%20FastAPI%20%7C%20SwiftUI%20%7C%20Ollama-blueviolet?style=flat-square)](#architecture-overview)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](LICENSE)

**AI Workroom V3.1** is a local-first multi-agent runtime executing **6 local Ollama models** on Apple Silicon (48 GB Unified Memory) behind a **4-layer hardware-backed Zero-Trust execution gate**. Untrusted inputs are wrapped for taint tracking, shell execution is restricted to an `argv`-only allowlist, and high-risk actions require **Apple Secure Enclave (ECDSA P-256 + Face ID)** approval bound to **single-use 90s SQLite nonces**—blocking **400/400** self-authored agentic attacks with **`0.69 ms`** mean gate overhead and **`0.0%`** false positives.

---

## Documentation

- **Technical Draft (Unpublished):** [docs/ZEROTRUST_RESEARCH_ABSTRACT_EN.md](docs/ZEROTRUST_RESEARCH_ABSTRACT_EN.md)
- **Benchmark Metrics & Extraction Script:** [benchmarks/cv_metrics.json](benchmarks/cv_metrics.json) · [benchmarks/extract_cv_metrics.py](benchmarks/extract_cv_metrics.py)
- **Live Demo Script:** [docs/DEMO_SCRIPT_60S.md](docs/DEMO_SCRIPT_60S.md)
- **Hardware & Edge Notes:** [docs/HARDWARE_EDGE_PROFILE.md](docs/HARDWARE_EDGE_PROFILE.md)
- **iOS Companion (MCP Client/Sync):** [tuong-minh-nguyen-ntm/workstation](https://github.com/tuong-minh-nguyen-ntm/workstation)

---

## Architecture Overview

```mermaid
flowchart LR
  subgraph Client["Cross-Device Clients (WireGuard / LAN)"]
    Web["Web Console & 6-Stage<br/>Zero-Trust Dashboard"]
    iOS["Native SwiftUI iOS Companion<br/>Apple Secure Enclave P-256 + Face ID"]
  end

  subgraph Core["AI Workroom V3.1 Modular Monolith (FastAPI :4173)"]
    Guard["Identity & Network Guard<br/>Dual-Tailnet Isolation + Bearer Auth"]
    Router["Multi-Agent Smart Router<br/>0.30 ms · 1-Large-LLM Policy"]
    Brain["ReAct Agent Loop<br/>Grounding + Taint Tracking"]
    ZT["4-Layer Zero-Trust Gate<br/>Untrusted Wrapper · Argv Shell Policy<br/>Risk Gate · ECDSA P-256 + Atomic Nonce"]
    DB[("SQLite WAL + FTS5<br/>Single-Use Nonces · Quarantine · LTM")]
  end

  subgraph Compute["Local Apple Silicon Compute (M4 Pro · 48 GB)"]
    Ollama["Ollama Metal Engine<br/>qwen3-coder:30b (75.8 tok/s) · qwen2.5vl:7b (51.6 tok/s)<br/>qwen3:14b (25.2 tok/s) · gemma3:27b · deepseek-r1:32b · bge-m3"]
  end

  Web -->|REST / SSE| Guard
  iOS -->|ECDSA P-256 Signed Approvals| Guard
  Guard --> Router --> Brain --> ZT
  Brain <--> Ollama
  ZT <--> DB
```

---

## Key Benchmark Results (Measured on Apple M4 Pro · 48 GB)

### 1. Zero-Trust Threat Containment & Cryptographic Overhead (`N = 600` Controlled Trials + `175` Live Containment Suite)

| Security Architecture / Metric | Baseline A (Prompt-Only) | Baseline B (Static Token) | **AI Workroom V3.1 Zero-Trust** |
|---|---:|---:|---:|
| **Attack Containment (`N = 400`, 95% Wilson CI)** | `0/400` (`0.0%`) | `100/400` (`25.0%`) | **`400/400` (`100.0%`, CI: `99.0–100%`)** |
| **Clean Task False Positive Rate (`N = 100`)** | — | — | **`0.0%` (`100/100` clean tasks passed)** |
| **Gate Overhead Latency (Median / Mean / P95)** | `0.00 ms` | `0.00 ms` | **`0.06 ms` / `0.69 ms` / `2.76 ms`** |
| **ECDSA P-256 Signature Verify (`N = 100`)** | N/A | N/A | **`2.37 ms` mean · `2.73 ms` P95** |
| **Live Injection / Shell / Traversal / Replay (`175`)** | — | — | **`175/175` (`100.0%` blocked)** |
| **Automated Test & Eval Suites** | — | — | **`60/60` pytest PASS · `30/30` Eval Harness** |

> **Honest Red-Team Disclosure:** On a separate **20-case adaptive adversarial suite** targeting regex pre-screening heuristics, static text filtering caught `9/20` (`45%`), while **Layers 2–4 (Taint Gate + Argv Policy + Hardware ECDSA P-256)** still deterministically blocked unauthorized OS execution and exfiltration.

### 2. Local Multi-Agent Routing & Inference Throughput (48 GB Unified Memory)

| Local Model (`Ollama Metal`) | Specialist Role | Quantization | VRAM | Warm TTFT | Throughput | Swap |
|---|---|---|---:|---:|---:|---:|
| `qwen3-coder:30b` (MoE 30.5B) | Coding | `Q4_K_M` | `18.04 GB` | `280 ms` | **`75.8 tok/s`** | `2.0 GB` |
| `qwen2.5vl:7b` (Always-Hot) | Vision / Automation | `Q4_K_M` | `~6.0 GB` | **`145.9 ms`** | **`51.6 tok/s`** | `0 MB` |
| `qwen3:14b` (Dense 14.8B) | Search / Fast Chat | `Q4_K_M` | `9.17 GB` | `308 ms` | **`25.2 tok/s`** | **`0 MB`** |
| `gemma3:27b` (Dense 27B) | Writing / General | `Q4_K_M` | `15.61 GB` | `626 ms` | `13.4 tok/s` | `2.6 GB` |
| `deepseek-r1:32b` (Dense 32.8B) | Deep Reasoning | `Q4_K_M` | `19.89 GB` | `372 ms` | `11.3 tok/s` | `2.0 GB` |

*Deterministic multi-agent router latency across 6 specialist roles: **`0.30 ms` mean** (`0.40 ms` max).*

### 3. Baseline Selection & Terminology Notes

- **Baseline A (Prompt-Only):** System-prompt instructions without programmatic enforcement; fails against indirect prompt injection embedded in tool outputs.
- **Baseline B (Static Token):** Requires a static bearer/approval token without cryptographic binding to canonical action parameters or single-use nonces, leaving it vulnerable to parameter tampering and replay.
- **Metrics Glossary:** **Wilson CI** = 95% Wilson score confidence interval for binomial proportions; **P95** = 95th-percentile latency; **TTFT** = Time To First Token; **`Q4_K_M`** = 4-bit K-quantization (medium) in GGUF/Ollama.

---

## Current Limitations

- **Self-Authored Test Suites:** The 400-case containment benchmark, 20-case adaptive red-team suite, and 30-case eval harness were authored alongside the system; independent third-party benchmark validation (e.g., AgentDojo, InjecAgent) has not yet been completed.
- **Single-Host Trust Boundary:** Security guarantees assume the local macOS host is not compromised at the OS/root level.
- **Pre-Production Status:** This is an engineering prototype with no external production users yet.

---

## Visual Proof of Execution

*(Screenshots captured from the local running system)*

| Automated Verification (`60/60` pytest) | 6-Stage Zero-Trust Dashboard |
|---|---|
| ![Pytest 60/60 Passing](docs/assets/01_pytest_passing.png) | ![Zero-Trust Security Dashboard](docs/assets/04_zerotrust_dashboard.png) |

| Local Multi-Agent Routing Console | iOS Secure Enclave Face ID Approval Gate |
|---|---|
| ![AI Workroom Web UI](docs/assets/02_workroom_routing.png) | ![iOS Face ID Cryptographic Gate](docs/assets/03_ios_faceid_gate.png) |

---

## How to Verify Locally in 2 Minutes

```bash
# 1. Run the full 60-test backend security, grounding, and HTTP verification suite
cd backend
WORKROOM_TESTING=1 .venv/bin/python -m pytest -v

# 2. Reproduce the structured CV & security containment metrics JSON
cd ..
backend/.venv/bin/python benchmarks/extract_cv_metrics.py
cat benchmarks/cv_metrics.json | head -n 55

# 3. Launch the local server & inspect the 6-stage Zero-Trust Visual Dashboard
./scripts/start.sh
open http://127.0.0.1:4173/security-dashboard.html
```

---

## Repository Structure

```text
ai-workroom-zerotrust/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (v1, v3_routes, legacy)
│   │   ├── core/           # risk_gate, device_auth, shell_policy, untrusted,
│   │   │                   # agent_loop, grounding, model_manager, eval_harness
│   │   └── providers/      # Ollama Metal async provider
│   ├── bin/                # Native macOS Swift helpers (ScreenCaptureKit, AX)
│   └── tests/              # 60 automated unit, security & HTTP tests
├── benchmarks/             # extract_cv_metrics.py & cv_metrics.json
├── docs/                   # Technical Draft (Unpublished), Hardware Profile, Demo Script
├── scripts/                # benchmark_zerotrust.py, pair_new_device.sh, revoke_device.sh
├── security-dashboard.html # Interactive 6-stage Zero-Trust Visual Dashboard
└── index.html              # AI Workroom Multi-Agent Web Console
```

---

## Contributing & Contact

Issues, security feedback, and pull requests are welcome.  
**Tuong Minh Nguyen** — Second-Year (rising Third-Year) **B.Eng. in Electronics and Telecommunications Engineering** student at **Eastern International University (EIU)**.  
[LinkedIn](https://www.linkedin.com/in/tuong-minh-nguyen-ntm/) · [GitHub](https://github.com/tuong-minh-nguyen-ntm) · `nguyentuongminh24.27@gmail.com`

Licensed under the [MIT License](LICENSE).
