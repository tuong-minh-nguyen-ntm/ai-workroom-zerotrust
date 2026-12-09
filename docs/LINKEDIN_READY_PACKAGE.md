# LinkedIn Profile & Launch Package (Ready-to-Paste English Copy)

> **Target Roles:** Remote AI Agent / Python Engineering Intern · Bilingual STEM / AI Evaluator & Red-Teamer (EN–VI)  
> **Profile Positioning:** Second-Year (rising Third-Year) **Integrated Circuit Design** undergraduate at **Eastern International University (EIU)** building local-first autonomous AI agents and hardware-backed Zero-Trust security.

---

## 1. LinkedIn Headline *(196 / 220 characters)*

```text
IC Design Student @ EIU (Rising 3rd Year) | AI Agent & Python Systems Engineer (FastAPI · Ollama · Zero-Trust Security) | Bilingual STEM & AI Evaluator (EN/VI) | Building Hardware-Backed Local AI
```

---

## 2. LinkedIn About Section *(Copy-Paste Ready)*

```text
Most AI agent prototypes treat security as a prompt-level afterthought. Coming from an Integrated Circuit Design background at Eastern International University (EIU), I approach autonomous AI from the hardware up—thinking in terms of roots of trust, memory hierarchy, deterministic state machines, and measurable latency.

Over the past year, I architected AI Workroom V3.1—a local-first autonomous multi-agent workstation running 6 local Ollama models on Apple Silicon (48 GB Unified Memory) with a 4-layer hardware-backed Zero-Trust control plane:

• 100% deterministic attack containment (400/400 simulated attacks, 95% Wilson CI: 99.0–100%; 0.0% false positives) vs. 0% (Prompt-Only) and 25% (Static Token) baselines, at 0.69 ms mean gate overhead.
• Hardware-verified Human-in-the-Loop (HITL) approvals using non-extractable ECDSA P-256 keys inside an iPhone's Apple Secure Enclave (Face ID) + atomic single-use 90s SQLite nonces (2.37 ms mean verification).
• Deterministic multi-agent routing (0.30 ms) orchestrating local inference up to 75.8 tok/s (qwen3-coder:30b MoE) and 51.6 tok/s (qwen2.5vl:7b), backed by 60/60 passing pytest tests and a 30/30 automated Eval Harness.
• Transparent red-teaming: openly benchmarked a 20-case adaptive adversarial suite to separate probabilistic text heuristics (45% recall) from deterministic cryptographic/OS containment (100%).

Beyond systems engineering, I focus on bilingual STEM & AI evaluation (Vietnamese Native, English IELTS 6.0–6.5 Academic/Technical, German A1/A2)—building value-based numeric hallucination verifiers, structured JSON rubrics, and reproducible red-teaming suites.

Open to:
→ Remote AI Agent / Python Systems Engineering Internships
→ Bilingual STEM / AI Evaluation & Red-Teaming collaborations

GitHub, 1-page Zero-Trust Research Abstract & reproducible benchmarks are linked in my Featured section below. Let's connect!
```

---

## 3. LinkedIn Education Entry

- **School:** Eastern International University (EIU)
- **Degree:** Bachelor of Engineering (B.Eng.)
- **Field of Study:** Integrated Circuit Design
- **Dates:** `2025 – 2029` *(Second-Year / Rising Third-Year)*
- **Description:**
  ```text
  Dual-focus engineering track bridging Integrated Circuit Design (hardware roots of trust, digital systems, memory hierarchy, cryptographic verification) and Materials Technology (empirical characterization, statistical confidence-interval benchmarking). Independent systems security researcher on Lightweight Hardware-Backed Zero-Trust Architecture for Autonomous Local AI Agents.
  ```

---

## 4. LinkedIn Projects & Experience Entries

### Experience Entry 1
- **Title:** Independent AI Systems Engineer & Security Researcher
- **Company / Organization:** AI Workroom (Open-Source Research & Engineering Project)
- **Location:** Ho Chi Minh City, Vietnam (Remote)
- **Description:**
  ```text
  • Architected AI Workroom V3.1, a local-first FastAPI + SQLite WAL + Ollama multi-agent OS paired with a native SwiftUI iOS Secure Enclave companion over WireGuard/Tailscale.
  • Engineered a 4-layer Zero-Trust defense (untrusted-data taint tracking, argv-only shell allowlist, 3-tier Risk Gate, and ECDSA P-256 Face ID signing with atomic single-use 90s nonces), blocking 400/400 (100%) simulated attacks at 0.69 ms mean overhead (0.0% false positives).
  • Built a deterministic 6-specialist router (0.30 ms) managing 48 GB Unified Memory with a 1-large-LLM-resident policy (75.8 tok/s coding MoE, 25.2 tok/s chat at 0 MB swap).
  • Authored 60 automated pytest unit/security/HTTP tests (60/60 passing), a 30-scenario Eval Harness (30/30), and a 20-case adaptive adversarial red-team suite.
  ```

### Experience Entry 2 *(Optional — for Bilingual AI Evaluator targeting)*
- **Title:** Bilingual STEM & AI Systems Evaluator (Independent Portfolio)
- **Company / Organization:** Self-Directed Evaluation & Red-Teaming
- **Description:**
  ```text
  • Designed deterministic value-based numeric grounding verifiers (catching subtle unit/substring hallucinations such as 10% vs. 100%) and structured JSON evaluation rubrics in Python.
  • Conducted adversarial prompt-injection red-teaming (English & Vietnamese) and documented statistical evaluation results using 95% Wilson confidence intervals and reproducible CLI harnesses.
  ```

### LinkedIn Projects Entries
1. **AI Workroom V3.1 — Autonomous Local Multi-Agent OS & Zero-Trust Control Plane**
   - *Skills:* `Python`, `FastAPI`, `Zero-Trust Security`, `ECDSA`, `Ollama`, `SwiftUI`, `Pytest`, `SQLite`
   - *Summary:* Local-first 6-model multi-agent platform with Apple Secure Enclave P-256 Face ID cryptographic gating (`400/400` attacks blocked, `2.37 ms` verify, `75.8 tok/s` local MoE, `60/60` pytest).
2. **Zero-Trust Security Research — Lightweight Hardware-Backed Zero-Trust Architecture for Local AI Agents**
   - *Skills:* `AI Safety`, `Red Teaming`, `Cryptography`, `Benchmarking`, `Technical Writing`
   - *Summary:* 1-page technical abstract, 600-trial 3-baseline security benchmark, and interactive 6-stage visual dashboard (`security-dashboard.html`).
3. **AgentFlow & Workstation (Swift 6 / SwiftUI)**
   - *Skills:* `Swift`, `SwiftUI`, `SwiftData`, `CoreML`
   - *Summary:* Visual multi-modal iOS AI pipeline playground (Vision, Sound, NLP) and cross-device live telemetry companion synced over WireGuard/Tailscale.

---

## 5. Featured Section Order (Pin These 4 Items)
1. **Link:** GitHub Repository (`AI Workroom V3.1`) — Title: *AI Workroom V3.1 — 100% Zero-Trust Attack Containment & 75.8 tok/s Local Multi-Agent OS*
2. **Media / Link:** 60-Second Unlisted YouTube / Loom Demo Video — Title: *60s Live Demo: Stopping Prompt Injection with iPhone Secure Enclave Face ID*
3. **Document / Link:** 1-Page English Research Abstract (`docs/ZEROTRUST_RESEARCH_ABSTRACT_EN.md` exported as PDF)
4. **Link:** Reproducible Metrics JSON (`benchmarks/cv_metrics.json`)

---

## 6. High-Engagement LinkedIn Launch Post *(Copy-Paste Ready)*

```text
What happens when a local AI agent reads an untrusted web file containing a hidden `rm -rf` prompt injection?

If your only defense is a system prompt or a static API token, the agent executes it.

As a rising 3rd-year Integrated Circuit Design student at Eastern International University (EIU), I wanted to solve agentic privilege escalation the way hardware engineers solve trust: with a non-extractable silicon root of trust and deterministic state gates—not hope.

Today I'm sharing **AI Workroom V3.1** + my **Zero-Trust Research Abstract**:

🛡️ 4-Layer Zero-Trust Defense (Decoupled from the LLM):
1. `<untrusted_data>` isolation + ReAct taint tracking (tainted sessions cannot touch OS tools or pollute long-term memory).
2. `argv`-only read-only shell allowlist (zero `/bin/sh`, blocks metacharacters & path traversal).
3. Hardware-backed HITL approvals: high-risk actions pause until my iPhone 16 Pro Max signs `approval_id:nonce:action:params_sha256` with an ECDSA P-256 key locked inside Apple's Secure Enclave (Face ID).
4. Atomic single-use 90-second SQLite nonces (eliminating replay and TOCTOU attacks).

📊 Real, Reproducible Benchmarks (Apple M4 Pro · 48 GB Unified Memory):
• Attack containment (`N = 400` trials): **100.0% (400/400, 95% Wilson CI: 99.0–100%)** vs. 0% (Prompt-Only) & 25% (Static Token)
• Clean task false positives: **0.0% (100/100)**
• Mean security gate overhead: **0.69 ms** | ECDSA P-256 verify: **2.37 ms**
• Local inference routing: **0.30 ms** across 6 Ollama models — **75.8 tok/s** (`qwen3-coder:30b` MoE) & **51.6 tok/s** (`qwen2.5vl:7b`)
• Verification: **60/60 `pytest`** passing · **30/30** Eval Harness · **20-case adaptive red-team suite** openly reported (45% static regex recall vs. 100% deterministic Layer 2–4 containment)

Every number above can be reproduced locally in 2 minutes with `pytest` and `extract_cv_metrics.py`.

🔗 GitHub Repo & Benchmarks: [paste-github-url]
📄 1-Page Research Abstract: [paste-abstract-url]
🎥 60-Second Live Demo: [paste-demo-url]

I'm currently open to **Remote AI Agent / Python Engineering Internships** and **Bilingual STEM / AI Evaluation** roles. Feedback from security engineers and AI builders is always welcome!

#AIAgents #ZeroTrust #Python #FastAPI #LocalLLM #AISecurity #AppleSilicon #ICDesign #OpenSource
```
