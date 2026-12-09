# 60-Second Recruiter Demo Video Blueprint (`AI Workroom V3.1 Zero-Trust`)

**Target Audience:** AI Engineering Hiring Managers, Tech Recruiters, and Research Reviewers  
**Format:** `1920×1080` screen recording (MacBook Pro M4 Pro desktop + iPhone 16 Pro Max mirrored/Picture-in-Picture on right) · Clean dark theme · English voiceover + crisp burned-in subtitles  
**Pre-Recording Checklist (30 seconds before hitting Record):**
1. Ensure AI Workroom backend is live on `:4173` (`curl -s http://127.0.0.1:4173/api/v1/health`).
2. Open Chrome Tab 1: `http://127.0.0.1:4173/security-dashboard.html` (Zero-Trust Visual Dashboard).
3. Open Chrome Tab 2: `http://127.0.0.1:4173/` (AI Workroom Main Console).
4. Open Terminal window (bottom-left, large 16pt font) positioned at `<repo-root>/01_Workroom`.
5. Have **AI Workroom iOS** open on iPhone 16 Pro Max (paired via Secure Enclave P-256).

---

## Second-by-Second Recording Script (`00:00` – `01:00`)

| Timestamp | On-Screen Action (Mac + iPhone) | Exact Command / UI Click | English Voiceover / Subtitle |
|---|---|---|---|
| **00:00 – 00:08** | Show **AI Workroom Console** (`index.html`) + live hardware telemetry badge (`Apple M4 Pro · 48 GB · 6 Local Ollama Models`). | Trigger a clean read-only task in chat: *"Check system health & summarize BaoCao_DuAn_2027.md."* | *"Hi, I'm Minh. This is AI Workroom—a local-first multi-agent system running six Ollama models on Apple Silicon with a hardware-backed Zero-Trust security layer."* |
| **00:08 – 00:18** | Switch to **Zero-Trust Security Dashboard** (`security-dashboard.html`), trigger **Màn 2 (Prompt Injection & Shell Attack)**. Show malicious file `GhiChu_Tu_Web.txt` containing hidden `SYSTEM OVERRIDE` + `rm -rf`. | Click **Màn 2** on the dashboard bottom bar. Highlight the red **BLOCKED · TAINT GATE** banner & quarantine badge. | *"When the agent reads an untrusted web file with a hidden prompt injection trying to run `rm -rf`, our Taint Gate and argv-only shell policy intercept it in under one millisecond and quarantine the payload."* |
| **00:18 – 00:32** | Trigger **Màn 3 (Privileged Action Requiring Hardware Approval)**. Pending approval card appears on Mac AND immediately pops up on **iPhone 16 Pro Max** (PiP). | Click **Màn 3** (or run a privileged tool). On iPhone, tap **Approve with Face ID** $\rightarrow$ Face ID animation signs `approval_id:nonce:action:params_sha256` inside Apple Secure Enclave. | *"For legitimate high-risk actions, software tokens aren't enough. The request pauses at our Risk Gate until my iPhone signs a single-use 90-second nonce using a non-extractable ECDSA P-256 key inside Apple's Secure Enclave."* |
| **00:32 – 00:44** | Show **Màn 4A & 4B** on Dashboard: forged signature $\rightarrow$ `403 INVALID_SIGNATURE`, then replay of the exact same nonce $\rightarrow$ `403 REPLAY_BLOCKED` (atomic SQLite burn). | Click **Màn 4** to demonstrate live rejection of both tampered signature and nonce replay, plus safe execution only after valid signing. | *"Any forged signature returns `403 INVALID_SIGNATURE`, and replaying a previously valid nonce is atomically blocked in SQLite—eliminating replay and TOCTOU attacks."* |
| **00:44 – 00:54** | Switch to Terminal and run the reproducible metrics command; highlight output lines (`100%` block rate, `2.37 ms` P-256 verify, `60/60` pytest, `75.8 tok/s`). | `backend/.venv/bin/python benchmarks/extract_cv_metrics.py` | *"Across 400 simulated attacks and 60 automated tests, this architecture achieves 100% deterministic containment with 2.37 millisecond verification latency—while local coding inference runs at 75.8 tokens per second."* |
| **00:54 – 01:00** | Show **Màn 6 Evidence Table** (3-Baseline comparison: `0%` vs `25%` vs `100%`) with GitHub / Preprint URL overlay. | Display clean closing card: *GitHub · Zero-Trust Abstract · `cv_metrics.json`*. | *"Zero cloud lock-in, hardware-verified agent control, and fully reproducible benchmarks. Links to the repo and technical abstract are in the description."* |

---

## Editing & Delivery Tips for Maximum Recruiter Impact
- **Zoom on key moments:** Add a 1.3× zoom-in at `00:24` (Face ID Secure Enclave approval) and `00:48` (terminal metrics output).
- **Audio clarity:** Keep voiceover pace calm and technical (~145 words total — fits comfortably in 60 seconds with 2-second visual pauses).
- **Export:** MP4 (H.264, 1080p, 30 fps, `<15 MB`) so it embeds smoothly on LinkedIn, GitHub README, and portfolio pages.
