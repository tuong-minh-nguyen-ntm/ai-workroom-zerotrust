# HR & Recruiter Visual Evidence Pack (`docs/assets/`)

> **Why this matters:** Technical recruiters and non-technical HR screeners spend **10–15 seconds** scanning a GitHub repository. Having 4 crisp, real execution screenshots embedded directly in `README.md` proves your project is live, tested, and production-grade without requiring them to install Python or Ollama.

Create the target folder once:

```bash
mkdir -p docs/assets
```

---

## Screenshot 1 — Automated Verification (`docs/assets/01_pytest_passing.png`)
**What it proves:** Engineering discipline, automated regression coverage, and zero-flakiness (`60/60` passing in ~3 seconds).

1. Open Terminal (dark theme, font size 15–16 pt, clean prompt) and run:
   ```bash
   cd backend
   WORKROOM_TESTING=1 .venv/bin/python -m pytest -v
   ```
2. Scroll to the bottom so the green `60 passed` summary and individual `test_security_v31.py`, `test_shell_policy.py`, `test_grounding.py`, and `test_agent_v31.py` lines are visible.
3. Capture the terminal window (`Cmd + Shift + 4`, then `Space`, click Terminal) and save as:
   `docs/assets/01_pytest_passing.png`

---

## Screenshot 2 — Local Multi-Agent Routing Console (`docs/assets/02_workroom_routing.png`)
**What it proves:** Full-stack UI/UX + real local LLM routing on Apple Silicon (`Ollama Metal`, 48 GB Unified Memory).

1. Ensure the server is running (`./scripts/start.sh`) and open:
   `http://127.0.0.1:4173/`
2. Send a clean coding or system prompt (e.g., *"Summarize active Ollama specialist models and check system health."*).
3. Wait for the routed response to finish so the active model badge (`qwen3-coder:30b` / `qwen2.5vl:7b`) and live response card are both visible.
4. Capture the browser window (`1440×900` or `1920×1080`) and save as:
   `docs/assets/02_workroom_routing.png`

---

## Screenshot 3 — iOS Secure Enclave Face ID Approval Gate (`docs/assets/03_ios_faceid_gate.png`)
**What it proves:** Cross-device hardware-backed Zero-Trust security (Apple Secure Enclave ECDSA P-256 + Face ID).

1. Open **AI Workroom** on iPhone 16 Pro Max (connected via Tailscale or Home LAN).
2. Trigger a privileged action (e.g., **Authorize Antigravity (Face ID)** or a `RED_CRITICAL` shell approval card).
3. Take an iPhone screenshot (`Side Button + Volume Up`) showing the **Zero-Trust Risk Approval** card with the 90-second nonce countdown & **Approve with Face ID** button.
4. AirDrop to Mac and save as:
   `docs/assets/03_ios_faceid_gate.png`
   *(Tip: Crop out personal status-bar notifications or IP addresses if any appear.)*

---

## Screenshot 4 — Euréka 6-Stage Zero-Trust Visual Dashboard (`docs/assets/04_eureka_dashboard.png`)
**What it proves:** Research rigor, statistical benchmarking (`400/400` blocked, 95% Wilson CI), and interactive security telemetry.

1. Open the interactive Zero-Trust dashboard in Chrome:
   `http://127.0.0.1:4173/security-dashboard.html`
2. Click **Màn 6** on the bottom bar so the **3-Baseline Comparison Table** (`0%` vs `25%` vs `100%`), `0.69 ms` gate latency, and SHA-256 audit log feed are cleanly displayed.
3. Capture the full browser viewport and save as:
   `docs/assets/04_eureka_dashboard.png`

---

## Optional: Convert a 15-Second Clip to Lightweight GIF for README / LinkedIn
If you record a short `.mov` clip (using `Cmd + Shift + 5`) of the Face ID approval unlocking a blocked action:

```bash
ffmpeg -i demo_clip.mov -vf "fps=12,scale=960:-1:flags=lanczos" -loop 0 docs/assets/zero_trust_flow.gif
```

Once all 4 PNGs are placed in `docs/assets/`, `README.md` will automatically render them in its **Visual Proof of Execution** grid.
