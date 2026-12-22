/* AI Workroom First-Run Onboarding Wizard (Antigravity-style: Connect Ollama -> Pull Models -> Ready) */
(() => {
  const DONE_KEY = 'workroom:ollamaOnboardingDone';
  const STARTER_MODELS = [
    { name: 'qwen2.5vl:7b', tag: 'Recommended · Fast + Vision', size: '~4.7 GB' },
    { name: 'qwen3:14b', tag: 'Deep Reasoning · Local Planner', size: '~9.0 GB' },
    { name: 'bge-m3', tag: 'Hybrid RAG Embeddings', size: '~1.2 GB' },
  ];

  function injectStyles() {
    if (document.getElementById('wrOnbStyles')) return;
    const s = document.createElement('style');
    s.id = 'wrOnbStyles';
    s.textContent = `
      .wr-onb-ov {
        position: fixed; inset: 0; z-index: 1300;
        background: rgba(9, 9, 11, 0.86);
        backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
        display: none; align-items: center; justify-content: center;
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, Inter, sans-serif;
        color: #f4f4f5;
      }
      .wr-onb-ov.open { display: flex; }
      .wr-onb-card {
        width: min(540px, 92vw);
        background: #141417;
        border: 1px solid rgba(255,255,255,0.12);
        border-radius: 20px;
        padding: 26px 28px;
        box-shadow: 0 32px 90px rgba(0,0,0,0.72);
      }
      .wr-onb-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 18px; }
      .wr-onb-title { font: 700 20px/1.2 "Space Grotesk", sans-serif; letter-spacing: -0.02em; }
      .wr-onb-sub { font-size: 13px; color: #a1a1aa; margin-top: 4px; }
      .wr-onb-close {
        border: 0; background: rgba(255,255,255,0.07); color: #a1a1aa;
        width: 28px; height: 28px; border-radius: 9px; cursor: pointer; font-size: 16px;
      }
      .wr-onb-step {
        background: rgba(255,255,255,0.035);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 14px; padding: 14px 16px; margin-bottom: 12px;
      }
      .wr-onb-step-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
      .wr-onb-step-title { font-size: 13.5px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
      .wr-onb-badge {
        font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 999px;
        background: rgba(255,159,10,0.16); color: #ffbe4d;
      }
      .wr-onb-badge.ok { background: rgba(52,209,122,0.16); color: #3ce085; }
      .wr-onb-row {
        display: flex; align-items: center; justify-content: space-between; gap: 10px;
        padding: 9px 11px; border-radius: 10px;
        background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06);
        margin-top: 8px;
      }
      .wr-onb-model-name { font-size: 13px; font-weight: 600; color: #f4f4f5; }
      .wr-onb-model-meta { font-size: 11px; color: #8e8e93; }
      .wr-onb-btn {
        height: 32px; padding: 0 12px; border-radius: 9px;
        border: 1px solid rgba(255,255,255,0.14);
        background: rgba(255,255,255,0.08); color: #f4f4f5;
        font: 600 12px/1 "Plus Jakarta Sans", sans-serif; cursor: pointer;
        text-decoration: none; display: inline-flex; align-items: center; justify-content: center;
      }
      .wr-onb-btn:hover { background: rgba(255,255,255,0.14); }
      .wr-onb-btn.primary {
        background: #b6e878; color: #0b1404; border-color: #b6e878;
      }
      .wr-onb-btn:disabled { opacity: 0.55; cursor: default; }
      .wr-onb-foot {
        display: flex; align-items: center; justify-content: space-between; margin-top: 16px; gap: 12px;
      }
      .wr-onb-status { font-size: 12px; color: #a1a1aa; }
    `;
    document.head.appendChild(s);
  }

  function osDownloadUrl() {
    const ua = (navigator.userAgent || '').toLowerCase();
    if (ua.includes('win')) return { url: 'https://ollama.com/download/windows', label: 'Download Ollama (Windows)' };
    if (ua.includes('linux')) return { url: 'https://ollama.com/download/linux', label: 'Download Ollama (Linux)' };
    return { url: 'https://ollama.com/download/mac', label: 'Download Ollama (macOS)' };
  }

  async function fetchHealth() {
    try {
      const r = await fetch('/api/health', { cache: 'no-store' });
      return r.ok ? await r.json() : null;
    } catch { return null; }
  }

  async function openWizard() {
    injectStyles();
    let ov = document.getElementById('wrOnbOverlay');
    if (!ov) {
      ov = document.createElement('div');
      ov.id = 'wrOnbOverlay';
      ov.className = 'wr-onb-ov';
      document.body.appendChild(ov);
    }

    const dl = osDownloadUrl();
    ov.innerHTML = `
      <div class="wr-onb-card" role="dialog" aria-modal="true" aria-label="AI Workroom Quick Setup">
        <div class="wr-onb-head">
          <div>
            <div class="wr-onb-title">Welcome to AI Workroom</div>
            <div class="wr-onb-sub">Connect Ollama, pull a starter model, and start instantly — zero config.</div>
          </div>
          <button type="button" class="wr-onb-close" id="wrOnbClose" aria-label="Close">×</button>
        </div>

        <div class="wr-onb-step">
          <div class="wr-onb-step-top">
            <div class="wr-onb-step-title">1. Connect Local Ollama Engine</div>
            <span class="wr-onb-badge" id="wrOnbOllamaBadge">Checking…</span>
          </div>
          <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
            <a class="wr-onb-btn" href="${dl.url}" target="_blank" rel="noopener">${dl.label}</a>
            <button type="button" class="wr-onb-btn" id="wrOnbRecheck">↻ Re-check Connection</button>
          </div>
        </div>

        <div class="wr-onb-step">
          <div class="wr-onb-step-top">
            <div class="wr-onb-step-title">2. Download Starter Models</div>
            <span class="wr-onb-badge" id="wrOnbModelCount">0 installed</span>
          </div>
          <div id="wrOnbModelsList"></div>
        </div>

        <div class="wr-onb-foot">
          <span class="wr-onb-status" id="wrOnbStatus">Checking local runtime…</span>
          <button type="button" class="wr-onb-btn primary" id="wrOnbStart">Start AI Workroom →</button>
        </div>
      </div>
    `;

    const badge = ov.querySelector('#wrOnbOllamaBadge');
    const countBadge = ov.querySelector('#wrOnbModelCount');
    const modelsList = ov.querySelector('#wrOnbModelsList');
    const statusEl = ov.querySelector('#wrOnbStatus');

    async function refreshState() {
      const h = await fetchHealth();
      const connected = Boolean(h?.ollama?.connected);
      const installed = Array.isArray(h?.ollama?.models) ? h.ollama.models : [];

      badge.textContent = connected ? '● Connected' : '○ Not Running';
      badge.classList.toggle('ok', connected);
      countBadge.textContent = `${installed.length} installed`;
      countBadge.classList.toggle('ok', installed.length > 0);

      modelsList.innerHTML = STARTER_MODELS.map((m) => {
        const hasIt = installed.some((x) => x === m.name || x.startsWith(`${m.name.split(':')[0]}:`));
        return `
          <div class="wr-onb-row">
            <div>
              <div class="wr-onb-model-name">${m.name}</div>
              <div class="wr-onb-model-meta">${m.tag} · ${m.size}</div>
            </div>
            <button type="button" class="wr-onb-btn ${hasIt ? '' : 'primary'}" data-pull-model="${m.name}" ${hasIt || !connected ? 'disabled' : ''}>
              ${hasIt ? '✓ Ready' : '↓ Pull'}
            </button>
          </div>
        `;
      }).join('');

      modelsList.querySelectorAll('[data-pull-model]').forEach((btn) => {
        btn.onclick = async () => {
          const name = btn.dataset.pullModel;
          btn.disabled = true;
          btn.textContent = 'Pulling…';
          statusEl.textContent = `Downloading ${name} via Ollama… (first run may take a few minutes)`;
          try {
            const r = await fetch('/api/v1/orchestrator/ollama/pull', {
              method: 'POST',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ model: name }),
            });
            const d = await r.json().catch(() => ({}));
            if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);
            statusEl.textContent = `✓ ${name} is ready to use!`;
          } catch (e) {
            statusEl.textContent = `⚠ Pull failed: ${e.message}`;
            btn.disabled = false;
            btn.textContent = 'Retry';
            return;
          }
          await refreshState();
        };
      });

      if (connected && installed.length > 0) {
        statusEl.textContent = 'Ready! Click Start AI Workroom to begin.';
      } else if (connected) {
        statusEl.textContent = 'Ollama connected. Pull at least 1 model to start.';
      } else {
        statusEl.textContent = 'Install or open Ollama, then click Re-check.';
      }
    }

    ov.querySelector('#wrOnbRecheck').onclick = refreshState;
    ov.querySelector('#wrOnbClose').onclick = () => ov.classList.remove('open');
    ov.querySelector('#wrOnbStart').onclick = () => {
      localStorage.setItem(DONE_KEY, '1');
      ov.classList.remove('open');
    };
    ov.classList.add('open');
    await refreshState();
  }

  window.openOllamaWizard = openWizard;

  // Auto-open ONLY when Ollama is disconnected or has zero models on first run
  window.addEventListener('load', () => {
    setTimeout(async () => {
      if (localStorage.getItem(DONE_KEY) === '1') return;
      const h = await fetchHealth();
      const ready = Boolean(h?.ollama?.connected) && Array.isArray(h?.ollama?.models) && h.ollama.models.length > 0;
      if (!ready) openWizard();
    }, 1200);
  });
})();
