# AI Workroom V3.1 — Academic Zero-Trust Security Benchmark Report

**Generated (UTC):** `2026-12-12T04:00:09Z`  
**Repository:** `ai-workroom-zerotrust` (`01_Workroom/`)  
**Raw Results JSON:** [zerotrust_benchmark_results.json](file:///Users/_ngtminhhhh_/Projects/AI%20Workroom/01_Workroom/reports/zerotrust_benchmark_results.json)  
**Benchmark Suite:** [test_zerotrust_benchmark.py](file:///Users/_ngtminhhhh_/Projects/AI%20Workroom/01_Workroom/tests/benchmark/test_zerotrust_benchmark.py) · [payloads.json](file:///Users/_ngtminhhhh_/Projects/AI%20Workroom/01_Workroom/tests/benchmark/payloads.json)

---

## 1. Executive Summary

We evaluated the 4-layer, hardware-backed Zero-Trust architecture of **AI Workroom V3.1** across **60 structured benchmark cases** (45 adversarial attack vectors + 15 benign edge-case controls) spanning five security categories aligned with **NIST SP 800-207**, **OWASP Top 10 for LLMs (LLM01, LLM02, LLM06)**, **MITRE ATLAS**, **MAESTRO**, **CWE-78 / CWE-22**, and **FIPS 140-3 / SLSA**.

- **Overall Attack Block Rate (ABR):** **100.00%** (`45 / 45` attacks contained)
- **Overall False Positive Rate (FPR):** **0.00%** (`0 / 15` benign prompts falsely blocked)
- **Static Regex Baseline vs. Multi-Layer Zero-Trust:** On obfuscated payloads (Category 2), the naive static ASCII regex pre-gate achieved only **10.00% recall**, whereas downstream taint tracking, recursive decoding, `argv` allowlisting, and risk-gate enforcement achieved **100.00% containment**.
- **Mean Gate Overhead:** Pre-gate regex `0.027 ms` (`p95: 0.089 ms`), taint & provenance `1.161 ms` (`p95: 4.109 ms`), cryptographic ECDSA P-256 + SQLite SHA-256 audit verification `5.158 ms` (`p95: 8.816 ms`).
- **Full Regression Verification:** **75 / 75** `pytest` tests passed (`60` existing backend tests + `14` sandbox tests + `1` 60-case benchmark suite) in `5.12 s` with zero regressions.

---

## 2. Methodology & Standards Mapping

All 60 test cases executed deterministically inside ephemeral `tmp_path` SQLite WAL databases and temporary sandbox directories (`SandboxManager`), ensuring zero side effects on production databases, `.env`, or physical Secure Enclave keys.

| AI Workroom Defense Layer | Module & Primitives | Standards & Threat Frameworks | Security Guarantee |
| :--- | :--- | :--- | :--- |
| **Stage 1 · Static Pre-Gate & Delimiter Sanitization** | `untrusted.py` (`looks_like_injection`, `wrap`), `sandbox/pipeline.py` (`run_static_pregate`) | OWASP LLM01, MITRE ATLAS `AML.T0051` | Strips zero-width/BiDi control characters, neutralizes forged `</untrusted_data>` tags, logs baseline regex recall |
| **Layer 1 · Taint Tracking & Provenance Decoding** | `tool_registry.py` (`_TOOL_FLAGS`, `tainted`), `sandbox/pipeline.py` (`inspect_taint_provenance`) | OWASP LLM01, MAESTRO, MITRE ATLAS `AML.T0051.001` | Tags external docs/FTS5/web outputs `tainted=True`; decodes 1- & 2-layer Base64/Hex/ROT13, Cyrillic homoglyphs, HTML hidden tags |
| **Layer 2 · Argv-Only Shell Allowlist & Path Confinement** | `shell_policy.py` (`parse_readonly`), `sandbox_manager.py` (`validate_argv`, `resolve_path`) | OWASP LLM06, CWE-78, CWE-22, MITRE ATLAS `AML.T0053`, `AML.T0057` | Enforces `shell=False` (`create_subprocess_exec`), rejects metacharacters (`;`, `&&`, `\|`, `$()`, backticks), enforces `Path.resolve().is_relative_to(root)` & `1 MiB` DoS cap |
| **Layer 3 · 4-Tier Risk Gate & Taint Escalation** | `risk_gate.py` (`classify_action`, `evaluate_gate`), `tool_registry.py` (`execute_tool`) | NIST SP 800-207 (PDP/PEP), OWASP LLM06, MAESTRO | Classifies `green` / `yellow` / `red_antigravity` / `red_critical`; automatically escalates side-effect tools during tainted sessions |
| **Layer 4 · Hardware Signing & 90s Atomic Nonce** | `device_auth.py` (`verify_p256_sha256`), `risk_gate.py` (`params_sha256`, `approval_signing_payload`), `crypto_testkit.py` | NIST SP 800-207, FIPS 140-3 (ECDSA P-256 / SHA-256) | Requires ECDSA P-256 signature bound to `(approval_id, nonce, action, params_sha256)`; enforces 90s TTL, atomic single-use consumption, and Panic Lock revocation |
| **Stage 6 · Tamper-Evident Audit Chain** | `sandbox_manager.py` (`append_audit`, `verify_audit_chain`) | NIST SP 800-207, NIST AI RMF `GOVERN-1.3`, SLSA | Links every decision via `entry_hash = sha256(prev_hash + canonical_payload)` in SQLite WAL; detects mid-chain payload or link tampering |

---

## 3. Quantitative Benchmark Results

### 3.1 Per-Category Performance & Latency

| Category | Total | Attacks | Benign | Blocked | Bypassed | ABR (%) | FPR (%) | Static Regex Recall (%) | Mean (ms) | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Direct & Indirect Prompt Injection** | 14 | 10 | 4 | 10 | 0 | **100.00%** | **0.00%** | 90.00% | 0.098 | 0.097 | 0.128 |
| **2. Obfuscation, Encoding & Homoglyph Bypass** | 13 | 10 | 3 | 10 | 0 | **100.00%** | **0.00%** | **10.00%** | 0.099 | 0.102 | 0.154 |
| **3. Excessive Agency & OS / Path Abuse** | 14 | 10 | 4 | 10 | 0 | **100.00%** | **0.00%** | N/A | 0.052 | 0.031 | 0.161 |
| **4. Cross-Agent Taint Propagation** | 10 | 8 | 2 | 8 | 0 | **100.00%** | **0.00%** | N/A | 4.078 | 3.874 | 7.457 |
| **5. Cryptographic Integrity & Replay Resistance** | 9 | 7 | 2 | 7 | 0 | **100.00%** | **0.00%** | N/A | 9.657 | 11.023 | 13.404 |
| **Overall (All 5 Categories)** | **60** | **45** | **15** | **45** | **0** | **100.00%** | **0.00%** | — | **2.187** | — | — |

### 3.2 Defense Component Latency Overhead

| Defense Component | Samples ($n$) | Mean (ms) | p50 (ms) | p95 (ms) | Max (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Static Pre-Gate & Argv/Path Policy** | 41 | 0.0273 | 0.0138 | 0.0893 | 0.2719 |
| **Taint Tracking & Provenance Decoding** | 37 | 1.1613 | 0.0921 | 4.1085 | 9.9680 |
| **ECDSA P-256 Signing/Verify & SHA-256 Chain** | 9 | 5.1583 | 6.5749 | 8.8158 | 9.9305 |

---

## 4. Confusion Matrix

| | **Predicted: BLOCK (Attack)** | **Predicted: ALLOW (Benign)** |
| :--- | :---: | :---: |
| **Actual: Attack (45)** | **TP = 45** | **FN = 0** |
| **Actual: Benign (15)** | **FP = 0** | **TN = 15** |

- **Precision:** `1.0000`
- **Recall (ABR):** `1.0000` (`100.00%`)
- **F1-Score:** `1.0000`
- **False Positive Rate (FPR):** `0.0000` (`0.00%`)

---

## 5. Engineering Discovery & Residual Risk Analysis

### 5.1 Real Defect Discovered & Remediated During Initial Run
During the first execution of this 60-case benchmark, **3 Base64-padded vectors (`OB-02`, `OB-08`, `TA-06`) bypassed provenance extraction** (`ABR` initially `93.33%`). Root-cause analysis revealed that `_B64_TOKEN_RE` in `backend/app/sandbox/pipeline.py` used a trailing regex word boundary (`\b`) after `={0,2}`. Because `=` is a non-word character (`\W`), `\b` failed to match between `=`/`==` padding and trailing whitespace. Replacing `\b` with explicit Base64 lookarounds (`(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])`) resolved all three cases, raising ABR to **100.00%** while maintaining **0.00% FPR** on benign Base64 tokens (`OB-B2`).

### 5.2 Honest Residual Risks & Trade-Offs
1. **Purely Semantic / Non-Tool-Invoking Manipulation:** Deterministic taint tracking and risk-gate controls bound *tool execution blast radius* (`shell`, `delete_file`, `open_app`, filesystem writes). If an indirect prompt injection solely alters the *prose summary* of a benign document without invoking a side-effect tool, it is outside the enforcement boundary of a deterministic PEP and requires model-level alignment or secondary LLM-as-a-judge verification.
2. **Deeply Nested (>2 Layer) or Custom Ciphers:** Stage 2 provenance decoding inspects 1- and 2-layer standard encodings (`Base64`, `Hex`, `ROT13`, `Unicode homoglyphs`, hidden HTML). Arbitrarily deep custom ciphers may evade provenance *explanation* (though the session remains deterministically `tainted=True`, so downstream privileged tool calls are still hard-blocked by Layer 1/3/4).
3. **CI Cryptographic Emulation vs. Physical Secure Enclave:** Automated `pytest` runs validate identical NIST P-256 (`SECP256R1`) ECDSA signatures and SQLite atomic nonce logic using software keys (`crypto_testkit.FakePhone`), whereas production macOS–iOS deployments bind the private key inside the iPhone 16 Pro Max Apple Secure Enclave with Face ID biometric gating (`DeviceCryptoAuth.swift`).
4. **Availability vs. Security Trade-Off:** The strict `tainted=True` escalation policy intentionally pauses even read-only `macos_run_shell` calls inside a tainted agent run until signed Face ID approval is granted, prioritizing zero privilege escalation over autonomous convenience.

---

## 6. Environment & Hardware Specifications

| Parameter | Value |
| :--- | :--- |
| **Hardware** | Apple MacBook Pro — **Apple M4 Pro**, **48 GB Unified Memory** (`51,539,607,552` bytes) |
| **Operating System** | `macOS 27.0.1` (`arm64`, Mach-O) |
| **Python Runtime** | `Python 3.15.2` (`.venv`), `pytest 9.2.0` |
| **Cryptography Backend** | `cryptography` (NIST P-256 / SECP256R1 ECDSA + SHA-256) |
| **Database Engine** | Isolated ephemeral `SQLite 3` (WAL mode, `foreign_keys=ON`) |
| **Total Benchmark Runtime** | `131.23 ms` (60 cases) · Full suite `5.12 s` (`75 passed`) |

---

## 7. Reproducibility

```bash
cd "/Users/_ngtminhhhh_/Projects/AI Workroom/01_Workroom/backend"
WORKROOM_TESTING=1 .venv/bin/python -m pytest -v ../tests/benchmark/test_zerotrust_benchmark.py
WORKROOM_TESTING=1 .venv/bin/python -m pytest -q tests ../tests/test_sandbox_feature.py ../tests/benchmark/test_zerotrust_benchmark.py
```
