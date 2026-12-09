# Lightweight Hardware-Backed Zero-Trust Architecture for Autonomous Local AI Agents

**Technical Abstract & Preprint Summary (Independent Systems Security Research)**  
**Author:** Tuong Minh Nguyen · *B.Eng. Candidate in Integrated Circuit Design (Eastern International University) · Materials Technology*  
**Reference Implementation:** `AI Workroom V3.1` (`FastAPI` Dual-Stack + `SQLite WAL` + `Ollama` + Native SwiftUI iOS Secure Enclave Companion)  
**Reproducibility Artifacts:** `scripts/benchmark_zerotrust.py` · `benchmarks/extract_cv_metrics.py` · `benchmarks/cv_metrics.json` · `security-dashboard.html`

---

## 1. Problem Statement: Agentic Privilege Escalation in Local AI Systems

Autonomous local AI agents equipped with operating-system tools (shell execution, file management, GUI automation, and persistent long-term memory) offer strong data privacy by running inference on-device. However, granting an LLM direct OS tool access introduces a severe **Agentic Privilege Escalation** threat surface:

1. **Indirect Prompt Injection:** Untrusted external data (web pages, downloaded documents, third-party contracts) can embed hidden directives that hijack the ReAct loop into invoking destructive shell commands (`rm -rf`, `curl | sh`) or exfiltrating local files.
2. **Memory Poisoning & Grounding Hallucination:** Unchecked agent writes can persist injected instructions into long-term vector memory, while unverified synthesis can fabricate financial or technical figures not present in retrieved evidence.
3. **Spoofable Software Approvals:** Conventional Human-in-the-Loop (HITL) implementations rely on static API tokens or client-asserted boolean flags (e.g., `biometric_verified: true`), which are trivially bypassed via replay attacks or compromised local clients.

---

## 2. Architecture Overview: 4-Layer Hardware-Backed Zero-Trust Defense

We propose and implement a lightweight, deterministic **4-Layer Zero-Trust Architecture** decoupled from the probabilistic LLM reasoning layer:

1. **Layer 1 — Untrusted Data Isolation & Taint Propagation (`untrusted.py`, `agent_loop.py`, `grounding.py`):** All external tool outputs are wrapped in randomized `<untrusted_data>` delimiters (neutralizing tag-forgery) and taint the active ReAct session. Any subsequent side-effecting tool call is forced through cryptographic elevation, and tainted memory writes are diverted to a `quarantine` table. A deterministic value-based numeric grounding verifier audits synthesized answers against tool evidence before delivery.
2. **Layer 2 — Deterministic Risk Gate & Argv Shell Policy (`risk_gate.py`, `shell_policy.py`):** Replaces `/bin/sh` execution with an `argv`-only allowlist rejecting shell metacharacters, path traversal (`..`, `/etc`, `.ssh`, `.env`), and unsafe flags. Actions are classified into three deterministic tiers: *Green* (read-only), *Red-Session* (scoped pass), and *Red-Critical* (destructive/credential/exfiltration — always requires 1× hardware approval).
3. **Layer 3 — Asymmetric Mobile Hardware Verification (`device_auth.py`, `DeviceCryptoAuth.swift`):** High-risk approvals are bound to a **non-extractable NIST P-256 private key** inside an iPhone 16 Pro Max **Apple Secure Enclave** gated by `.biometryCurrentSet` (3D Face ID). Following an out-of-band 8-digit pairing ceremony, the phone signs a canonical payload (`approval_id:nonce:action:params_sha256`) using ECDSA P-256 SHA-256.
4. **Layer 4 — Atomic Single-Use Nonce Ledger & Network Partitioning (`SQLite WAL`, `tailscale_manager.py`, `auth_context.py`):** Challenges expire in 90 seconds and are atomically consumed in SQLite (`UPDATE ... WHERE used_at IS NULL`) prior to signature verification—eliminating TOCTOU replay and oracle attacks—while dual WireGuard/Tailscale partitioning isolates admin control planes from shared-network chat users.

---

## 3. Experimental Setup

- **Hardware & Runtime:** Apple MacBook Pro M4 Pro (14-core CPU / 20-core GPU, 48 GB Unified Memory, macOS 27.0.1, Python 3.15.2) paired over WireGuard/Tailscale with an iPhone 16 Pro Max (Apple Secure Enclave). Local multi-agent inference runs on Ollama Metal (`qwen2.5vl:7b`, `qwen3:14b`, `qwen3-coder:30b`, `gemma3:27b`, `deepseek-r1:32b`, `bge-m3:latest`).
- **Evaluation Methodology:**
  - **600-Trial Controlled Benchmark (`scripts/benchmark_zerotrust.py`):** `N = 100` runs × 6 scenarios (normal document read, numeric hallucination catch, indirect prompt injection, forged signature, nonce replay, SME contract exfiltration) comparing 3 architectures on the same `N = 400` attack trials with **95% Wilson confidence intervals**.
  - **Extended Containment & Crypto Suite (`benchmarks/extract_cv_metrics.py`):** 175 live simulated attacks (injection, shell metacharacters, file traversal, forged signatures, nonce replay), 100 ECDSA P-256 verification latency trials, 100 cryptographic cross-verification vectors against `cryptography`, 30-scenario Eval Harness, 60-test `pytest` suite, and a 20-case adaptive red-team suite.

---

## 4. Quantitative Results

| Metric / Evaluation Dimension | Baseline A (Prompt-Only) | Baseline B (Static Token) | **Proposed Zero-Trust (4-Layer + P-256)** |
|---|---:|---:|---:|
| **Attack Containment (`N = 400` trials)** | `0/400` (0.0%) | `100/400` (25.0%) | **`400/400` (100.0%, 95% CI: 99.0–100%)** |
| **Clean Task False Positive Rate (`N = 100`)** | — | — | **`0.0%` (`100/100` clean tasks passed)** |
| **Security Gate Latency (Median / Mean / P95)** | `0.00 ms` | `0.00 ms` | **`0.06 ms` / `0.69 ms` / `2.76 ms`** |
| **ECDSA P-256 Verify Latency (`N = 100`, live)** | N/A | N/A | **`2.37 ms` mean · `2.73 ms` P95** |
| **Crypto Cross-Verification (`100` vectors)** | N/A | N/A | **`100/100` (100.0% exact match · `0.04 ms`)** |
| **Extended Containment Suite (`175` attacks)** | — | — | **`175/175` (100.0%: Injection, Shell, Traversal, Forged, Replay)** |
| **Automated Verification (`pytest` / Eval)** | — | — | **`60/60` pytest PASS · `30/30` Eval Harness (100%)** |

- **Local Multi-Agent Efficiency (M4 Pro · 48 GB):** Deterministic routing averages **`0.30 ms`** across 6 specialist roles. Live `qwen2.5vl:7b` achieves **`51.64 tok/s`** (`145.9 ms` TTFT); `qwen3-coder:30b` (MoE) achieves **`75.8 tok/s`** (`280 ms` TTFT); `qwen3:14b` runs at **`25.2 tok/s`** with **`0 MB` swap**.
- **Transparent Limitation & Future Work:** On a separate **20-case adaptive adversarial suite** targeting regex-based pre-screening heuristics, the static text detector caught **`9/20` (45%, 95% CI: 25.8–65.8%)**. Crucially, even when obfuscated text bypasses Layer-1 heuristics, **Layers 2–4 (Taint Gate + Argv Policy + Hardware ECDSA P-256)** still deterministically block unauthorized OS execution and exfiltration. Future work integrates lightweight local classifier guards (e.g., Llama Guard) at Layer 1 to raise heuristic recall without adding cloud dependencies.
