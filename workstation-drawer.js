/* Role-Based Workroom Controller:
   - FOR ADMIN (MacBook Pro M4 Pro & iPhone 16 Pro Max -> body.is-admin-user):
     Restores 100% of original machine settings & UI (all 6 agents: Multi-Agent, Claude, Codex, Gemini, Antigravity, Local Agent;
     original status line; original "+ New task" button; original "● LOCAL WORKSPACE" badge; all panels below; all tabs),
     PLUS the 3-lines Hamburger menu (Kết nối Tailscale & Quản lý người dùng) and '/' prompt bar skill creation.
   - FOR NON-ADMIN USERS VIA TAILSCALE (body.non-admin-user):
     1. Main screen only shows Prompt Composer, Agent Interface, AND keeps the Conversation History window below ("RECENT ACTIVITY").
     2. Locks and hides Automation features.
     3. Allows adding/using Skills via '/' in the prompt bar.
     4. Restricts agents strictly to GEMINI and AI LOCAL (locks & hides Multi-Agent, Claude, Codex, Antigravity).
     5. Replaces the long center status line with ONLY green "READY" and orange "WORKING" pushed to the top-right corner.
     6. Changes "+ New task" button to "+ New conversation".
   - POP-UP AGENT RESPONSES:
     Keeps the main Agent screen full-width (never splits side-by-side) and displays Agent responses as compact floating pop-ups
     with a short answer snippet and an '×' button to close old pop-ups. */
(() => {
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  let activeCallerId = localStorage.getItem('workroom:callerDeviceId') || 'macbook-pro-m4-pro';
  let currentIsAdmin = true;

  document.getElementById('lai-fab')?.remove();
  document.getElementById('lai-drawer')?.remove();
  document.getElementById('telemetryPop')?.remove();
  document.getElementById('queuePop')?.remove();

  // Replace .statuspill (old RAM/TEMP/SSD spot) with Live Question Waiting Queue indicator & dropdown
  const pill = document.querySelector('.topright .statuspill');
  const topright = document.querySelector('.topright');
  let queuePop = null;

  if (pill && topright) {
    pill.classList.remove('telemetry-pill');
    pill.classList.add('queue-pill');
    pill.title = 'Hàng chờ xử lý câu hỏi (Tối đa 1 câu/lần · Bấm để xem danh sách các câu đang chờ)';
    pill.innerHTML = '<i id="qp-dot"></i><span id="qp-label">HÀNG CHỜ · 0 ĐANG CHỜ</span>';

    queuePop = document.createElement('div');
    queuePop.className = 'queue-pop';
    queuePop.id = 'queuePop';
    queuePop.innerHTML = `
      <div class="queue-pop-head">
        <span>● HÀNG CHỜ CÂU HỎI (1 CÂU / LẦN)</span>
        <small id="qp-summary">0 ĐANG CHỜ</small>
      </div>
      <div id="qp-list" class="queue-pop-list">
        <div class="queue-empty">Hiện không có câu hỏi nào trong phiên chờ.</div>
      </div>
    `;
    topright.appendChild(queuePop);

    pill.addEventListener('click', e => {
      e.stopPropagation();
      queuePop.classList.toggle('open');
      document.getElementById('overflowMenu')?.classList.remove('open');
      refreshQueueStatus();
    });
    document.addEventListener('click', e => {
      if (queuePop && !queuePop.contains(e.target) && !pill.contains(e.target)) {
        queuePop.classList.remove('open');
      }
    });
  }

  let queueTimer = null;
  async function refreshQueueStatus() {
    try {
      const r = await fetch('/api/v1/queue', { cache: 'no-store' });
      if (!r.ok) return;
      const q = await r.json();
      const active = q.active || 0;
      const queued = q.queued || 0;
      const busy = active > 0 || queued > 0;

      if (pill) {
        pill.classList.toggle('is-busy', busy);
      }
      const lbl = document.getElementById('qp-label');
      if (lbl) {
        if (active > 0) {
          lbl.textContent = queued > 0 ? `ĐANG XỬ LÝ 1 · CHỜ ${queued}` : `ĐANG XỬ LÝ 1 · CHỜ 0`;
        } else {
          lbl.textContent = `HÀNG CHỜ · ${queued} ĐANG CHỜ`;
        }
      }
      const sum = document.getElementById('qp-summary');
      if (sum) {
        sum.textContent = `${active} ĐANG CHẠY · ${queued} CHỜ`;
      }

      const listEl = document.getElementById('qp-list');
      if (listEl) {
        const rows = [];
        if (q.processing) {
          rows.push(`
            <div class="queue-item processing">
              <div class="queue-item-top">
                <span class="queue-tag active">● ĐANG XỬ LÝ (1/1)</span>
                <small>${esc(q.processing.provider)}${q.processing.model ? ' · ' + esc(q.processing.model) : ''} · ${q.processing.wait_seconds}s</small>
              </div>
              <div class="queue-item-prompt">${esc(q.processing.prompt)}</div>
            </div>
          `);
        }
        for (const w of (q.waiting || [])) {
          rows.push(`
            <div class="queue-item waiting">
              <div class="queue-item-top">
                <span class="queue-tag wait">⏳ PHIÊN CHỜ #${w.position}</span>
                <small>${esc(w.provider)}${w.model ? ' · ' + esc(w.model) : ''} · chờ ${w.wait_seconds}s</small>
                <button type="button" class="queue-cancel-btn" data-cancel-qid="${esc(w.id)}" title="Huỷ câu hỏi này khỏi hàng chờ">×</button>
              </div>
              <div class="queue-item-prompt">${esc(w.prompt)}</div>
            </div>
          `);
        }
        listEl.innerHTML = rows.length ? rows.join('') : '<div class="queue-empty">Hiện không có câu hỏi nào trong phiên chờ.</div>';
        listEl.querySelectorAll('[data-cancel-qid]').forEach(btn => {
          btn.onclick = async e => {
            e.stopPropagation();
            const qid = btn.dataset.cancelQid;
            await fetch(`/api/v1/queue/${encodeURIComponent(qid)}`, { method: 'DELETE' });
            refreshQueueStatus();
          };
        });
      }

      // Poll faster while busy so user sees live transitions in the queue
      clearTimeout(queueTimer);
      queueTimer = setTimeout(refreshQueueStatus, busy ? 700 : 2500);
    } catch {
      clearTimeout(queueTimer);
      queueTimer = setTimeout(refreshQueueStatus, 2500);
    }
  }
  window.addEventListener('workroom:queue-refresh', refreshQueueStatus);
  window.addEventListener('agentos:thinking-start', () => setTimeout(refreshQueueStatus, 50));
  window.addEventListener('agentos:thinking-stop', () => setTimeout(refreshQueueStatus, 50));
  refreshQueueStatus();

  // Fix 1: Set default Ollama model to nemotron-3.5-lightning:latest & clean up cached embedding model (bge-m3)
  try {
    const DEFAULT_OLLAMA_MODEL = 'nemotron-3.5-lightning:latest';
    const savedOllama = localStorage.getItem('agentos:ollamaModel') || '';
    if (!savedOllama || /bge|embed/i.test(savedOllama) || !localStorage.getItem('workroom:defaultNemotronApplied')) {
      localStorage.setItem('agentos:ollamaModel', DEFAULT_OLLAMA_MODEL);
      localStorage.setItem('workroom:defaultNemotronApplied', '1');
    }
    const byAgent = JSON.parse(localStorage.getItem('agentos:modelByAgent') || '{}');
    if (!byAgent.local || /bge|embed/i.test(byAgent.local) || byAgent.local === 'qwen3:14b') {
      byAgent.local = DEFAULT_OLLAMA_MODEL;
      localStorage.setItem('agentos:modelByAgent', JSON.stringify(byAgent));
    }
    const hist = JSON.parse(localStorage.getItem('agentos:workHistory') || '[]');
    const cleanedHist = hist.filter(x => !String(x?.answer || x?.preview || '').includes('does not support chat'));
    if (cleanedHist.length !== hist.length) {
      localStorage.setItem('agentos:workHistory', JSON.stringify(cleanedHist));
    }
  } catch {}

  // Fix 2: Move .output-pane inside .spherepanel so main screen NEVER splits side-by-side and answers show as floating Pop-ups
  const sphere = document.querySelector('.spherepanel');
  const outputPane = document.querySelector('.output-pane');
  if (sphere && outputPane && outputPane.parentElement !== sphere) {
    sphere.appendChild(outputPane);
  }

  function clearAllThinkingCards() {
    document.querySelectorAll('#outputScroll .thinking-card').forEach(el => el.remove());
  }
  window.addEventListener('agentos:thinking-start', () => {
    if (outputPane) outputPane.hidden = false;
    setTimeout(() => {
      const cards = [...document.querySelectorAll('#outputScroll .thinking-card')];
      cards.slice(1).forEach(el => el.remove());
    }, 0);
  });
  window.addEventListener('agentos:thinking-stop', () => {
    setTimeout(() => {
      clearAllThinkingCards();
      const stack = document.getElementById('answerStack');
      if (outputPane && (!stack || !stack.children.length)) {
        outputPane.hidden = true;
      }
    }, 0);
  });
  window.addEventListener('agentos:run', () => {
    setTimeout(clearAllThinkingCards, 0);
  });

  const agentViewSelect = document.getElementById('agentView');
  const abProviderSelect = document.getElementById('ab-provider');
  const origAgentViewHTML = agentViewSelect ? agentViewSelect.innerHTML : '';
  const origAbProviderHTML = abProviderSelect ? abProviderSelect.innerHTML : '';

  const style = document.createElement('style');
  style.textContent = `
    /* =====================================================================
       1. FLOATING POP-UP AGENT RESPONSES (NO SIDE-BY-SIDE SPLIT WINDOW)
       ===================================================================== */
    .workroom-layout,
    .workroom-layout:has(.output-pane:not([hidden])) {
      grid-template-columns: minmax(0, 1fr) !important;
    }
    .spherepanel > .output-pane {
      position: absolute !important;
      top: 56px !important;
      right: 16px !important;
      width: min(370px, calc(100% - 32px)) !important;
      height: auto !important;
      max-height: calc(100% - 175px) !important;
      z-index: 7 !important;
      background: transparent !important;
      border: 0 !important;
      box-shadow: none !important;
      pointer-events: none !important;
      overflow: visible !important;
    }
    .spherepanel > .output-pane::after,
    .spherepanel > .output-pane > .paneltitle,
    .spherepanel > .output-pane #outputEmpty {
      display: none !important;
    }
    .spherepanel > .output-pane > .output-scroll {
      padding: 0 !important;
      max-height: calc(76vh - 185px) !important;
      overflow-y: auto !important;
      pointer-events: none !important;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .spherepanel > .output-pane .answer-stack {
      display: flex;
      flex-direction: column;
      gap: 10px;
      pointer-events: none;
    }
    .spherepanel > .output-pane .answer-entry,
    .spherepanel > .output-pane .thinking-card {
      pointer-events: auto !important;
      background: rgba(18, 16, 14, 0.93) !important;
      backdrop-filter: blur(16px) !important;
      -webkit-backdrop-filter: blur(16px) !important;
      border: 1px solid color-mix(in srgb, var(--agent-color, #cbe89e) 50%, #3a332c) !important;
      border-radius: 13px !important;
      box-shadow: 0 18px 42px rgba(0, 0, 0, 0.8), inset 0 1px 0 rgba(255, 255, 255, 0.07) !important;
      margin: 0 !important;
    }
    .spherepanel > .output-pane .answer-entry-head {
      height: 34px !important;
      padding: 0 11px !important;
    }
    /* Show a short snippet (3 lines) of the Agent answer inside the pop-up; click text to expand/collapse */
    .spherepanel > .output-pane .answer-text {
      padding: 10px 12px !important;
      font: 12.5px/1.55 var(--sans, -apple-system, sans-serif) !important;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
      overflow: hidden;
      cursor: pointer;
      max-height: 6.2em;
      transition: max-height .2s ease;
    }
    .spherepanel > .output-pane .answer-text.expanded {
      display: block;
      -webkit-line-clamp: unset;
      max-height: 240px;
      overflow-y: auto;
    }

    /* =====================================================================
       2. NON-ADMIN USER RESTRICTIONS (ONLY APPLIED WHEN body.non-admin-user)
       ===================================================================== */
    body.non-admin-user #agentBridge,
    body.non-admin-user #workroomHome > .section:first-child,
    body.non-admin-user #taskBoard,
    body.non-admin-user #taskCount,
    body.non-admin-user #wfWrap {
      display: none !important;
    }
    body.non-admin-user #nav,
    body.non-admin-user #nav button[data-view="automations"],
    body.non-admin-user #view-automations,
    body.non-admin-user #approvalSeg,
    body.non-admin-user #editAutoModal {
      display: none !important;
      pointer-events: none !important;
    }
    body.non-admin-user #agentChips button[data-pick-agent]:not([data-pick-agent="gemini"]):not([data-pick-agent="local"]) {
      display: none !important;
      pointer-events: none !important;
    }
    body.non-admin-user #connectionSummary,
    body.non-admin-user .corestatus-prefix {
      display: none !important;
    }
    body.non-admin-user .spherepanel .corestatus {
      top: 56px !important;
      right: 18px !important;
      left: auto !important;
      width: auto !important;
      justify-content: flex-end !important;
      z-index: 6 !important;
      pointer-events: none;
    }
    body.non-admin-user #coreState {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 12px;
      border-radius: 999px;
      font: 700 10px var(--mono, ui-monospace, monospace);
      letter-spacing: 1.1px;
      text-transform: uppercase;
      background: rgba(18, 28, 16, 0.88);
      border: 1px solid rgba(74, 222, 128, 0.42);
      color: #4ade80 !important;
      box-shadow: 0 0 16px rgba(74, 222, 128, 0.2);
      transition: all .22s ease;
    }
    body.non-admin-user #coreState::before {
      content: '';
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #4ade80;
      box-shadow: 0 0 8px #4ade80;
    }
    body.non-admin-user #coreState.is-working {
      background: rgba(36, 22, 12, 0.92);
      border-color: rgba(251, 146, 60, 0.55);
      color: #fb923c !important;
      box-shadow: 0 0 18px rgba(251, 146, 60, 0.28);
    }
    body.non-admin-user #coreState.is-working::before {
      background: #fb923c;
      box-shadow: 0 0 10px #fb923c;
      animation: pulse 1s infinite;
    }

    /* =====================================================================
       3. SHARED FEATURES (QUEUE PILL, HISTORY DELETE, SLASH '/' SKILL CREATOR, TAILSCALE UI)
       ===================================================================== */
    .statuspill.queue-pill {
      cursor: pointer;
      user-select: none;
      transition: all .2s ease;
    }
    .statuspill.queue-pill:hover {
      border-color: #8cae67;
      color: #fff;
      transform: translateY(-1px);
    }
    .statuspill.queue-pill.is-busy {
      border-color: rgba(251, 146, 60, 0.65) !important;
      color: #fdba74 !important;
      background: rgba(36, 22, 12, 0.92) !important;
    }
    .statuspill.queue-pill.is-busy i {
      background: #fb923c !important;
      box-shadow: 0 0 8px #fb923c !important;
    }
    .queue-pop {
      display: none;
      position: absolute;
      right: 44px;
      top: 46px;
      width: 340px;
      padding: 12px 14px;
      background: #161411;
      border: 1px solid #3d362e;
      border-radius: 13px;
      z-index: 38;
      box-shadow: 0 22px 52px rgba(0, 0, 0, 0.85), inset 0 1px 0 rgba(255, 255, 255, 0.06);
      font: 11px/1.5 var(--sans, -apple-system, sans-serif);
      color: #d6cec3;
    }
    .queue-pop.open {
      display: block;
      animation: menuPop .2s cubic-bezier(.16, 1, .3, 1);
    }
    .queue-pop-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font: 700 10px var(--mono, monospace);
      color: #cbe89e;
      letter-spacing: .5px;
      padding-bottom: 8px;
      border-bottom: 1px solid #2b251f;
      margin-bottom: 8px;
    }
    .queue-pop-head small {
      color: #a49d95;
      font-weight: 500;
    }
    .queue-pop-list {
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-height: 290px;
      overflow-y: auto;
    }
    .queue-empty {
      padding: 12px 6px;
      text-align: center;
      color: #8f877d;
      font: 11px var(--mono, monospace);
    }
    .queue-item {
      padding: 9px 11px;
      border-radius: 9px;
      background: #12100d;
      border: 1px solid #2f2923;
    }
    .queue-item.processing {
      border-color: rgba(74, 222, 128, 0.45);
      background: rgba(20, 29, 17, 0.75);
    }
    .queue-item.waiting {
      border-color: rgba(251, 146, 60, 0.4);
      background: rgba(33, 22, 14, 0.65);
    }
    .queue-item-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-bottom: 4px;
      font: 600 9.5px var(--mono, monospace);
    }
    .queue-item-top small {
      color: #a49d95;
      font-weight: 400;
      margin-left: auto;
    }
    .queue-tag.active { color: #4ade80; }
    .queue-tag.wait { color: #fb923c; }
    .queue-item-prompt {
      color: #ede6dc;
      font-size: 12px;
      line-height: 1.45;
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
      word-break: break-word;
    }
    .queue-cancel-btn {
      width: 20px;
      height: 20px;
      border: 1px solid #4d332f;
      border-radius: 5px;
      background: #261614;
      color: #f2ada8;
      font: 13px/1 sans-serif;
      cursor: pointer;
      display: grid;
      place-items: center;
    }
    .queue-cancel-btn:hover {
      background: #3d1f1c;
      color: #fff;
      border-color: #c95b53;
    }
    #historyRows .route {
      display: flex;
      align-items: center;
      gap: 10px;
      position: relative;
    }
    #historyRows .route .route-copy {
      flex: 1;
      min-width: 0;
    }
    #historyRows .route-del {
      flex: none;
      width: 26px;
      height: 26px;
      border: 1px solid #3c352e;
      border-radius: 7px;
      background: #1a1714;
      color: #a49d95;
      font: 15px/1 var(--sans, -apple-system, sans-serif);
      cursor: pointer;
      display: grid;
      place-items: center;
      transition: all .16s ease;
      margin-left: auto;
    }
    #historyRows .route-del:hover {
      border-color: #c95b53;
      background: #2d1917;
      color: #fff;
      transform: scale(1.05);
    }
    .slash-actions {
      border-top: 1px solid #2e2822;
      margin-top: 4px;
      padding-top: 4px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .slash-action-btn {
      width: 100%;
      background: rgba(182, 232, 120, 0.07) !important;
      border: 1px dashed #4a5a38 !important;
      border-radius: 8px;
      padding: 8px 10px;
      text-align: left;
      color: #cbe89e !important;
      font: 600 11px var(--mono, monospace);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .slash-action-btn:hover {
      background: rgba(182, 232, 120, 0.16) !important;
      border-color: #8cae67 !important;
      color: #fff !important;
    }
    .ts-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:12px; margin-bottom:14px; }
    .ts-badge { display:inline-flex; align-items:center; gap:5px; padding:3px 9px; border-radius:99px; font:600 10px var(--mono, monospace); }
    .ts-badge.admin { background:rgba(182,232,120,.16); color:#cbe89e; border:1px solid #4d6139; }
    .ts-badge.member { background:rgba(255,255,255,.05); color:#a49d95; border:1px solid #38312b; }
    .ts-badge.online { background:rgba(120,232,156,.15); color:#8ef0b0; border:1px solid #2f5e41; }
    .ts-badge.offline { background:rgba(240,120,120,.12); color:#f2ada8; border:1px solid #5e2f2f; }
    .ts-switch-card {
      display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:14px;
      padding:16px 18px; border-radius:12px; background:linear-gradient(155deg,#1b1915,#13110e);
      border:1px solid #3c4831; margin-bottom:14px;
    }
    .ts-table { width:100%; border-collapse:collapse; font:12px/1.5 var(--sans, -apple-system, sans-serif); }
    .ts-table th { text-align:left; padding:10px 12px; font:600 10px var(--mono, monospace); color:#a49d95; border-bottom:1px solid #2e2822; text-transform:uppercase; }
    .ts-table td { padding:11px 12px; border-bottom:1px solid #24201b; color:#e5ddd3; vertical-align:middle; }
    .ts-input { background:#12100d; border:1px solid #38312b; color:#f0e9df; padding:7px 10px; border-radius:8px; font:12px var(--mono, monospace); }
    .ts-btn { border:1px solid #465237; background:#202718; color:#d4f7a2; padding:8px 14px; border-radius:8px; font:600 11px var(--mono, monospace); cursor:pointer; transition:all .18s; }
    .ts-btn:hover:not(:disabled) { border-color:#98c368; color:#fff; background:#2a351e; }
    .ts-btn:disabled { opacity:.42; cursor:not-allowed; }
    .ts-btn.danger { border-color:#613430; background:#2a1715; color:#f5b5b0; }
    .ts-btn.danger:hover:not(:disabled) { border-color:#c95b53; color:#fff; background:#3d1f1c; }
    .ts-notice { padding:10px 13px; border-radius:10px; background:#191c14; border:1px solid #3c4a32; color:#cbe89e; font:12px/1.5 var(--sans, sans-serif); margin-bottom:12px; }
    .ts-notice.warn { background:#231715; border-color:#633632; color:#f5b5b0; }
  `;
  document.head.appendChild(style);

  const showToast = msg => {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    setTimeout(() => el.classList.remove('show'), 2300);
  };

  // =========================================================================
  // 1. WRAP "● WORKSPACE · " IN A SPAN SO IT SHOWS FOR ADMIN & HIDES FOR USER
  // =========================================================================
  const coreState = document.getElementById('coreState');
  if (coreState) {
    const parentSpan = coreState.parentElement;
    if (parentSpan && !parentSpan.querySelector('.corestatus-prefix')) {
      [...parentSpan.childNodes].forEach(node => {
        if (node !== coreState && node.nodeType === Node.TEXT_NODE && node.textContent.trim()) {
          const wrapSpan = document.createElement('span');
          wrapSpan.className = 'corestatus-prefix';
          wrapSpan.textContent = node.textContent;
          parentSpan.replaceChild(wrapSpan, node);
        }
      });
    }
    const syncCoreStateBadge = () => {
      const txt = (coreState.textContent || '').trim().toUpperCase();
      const isWorking = txt === 'WORKING';
      coreState.classList.toggle('is-working', isWorking);
      coreState.classList.toggle('is-ready', !isWorking);
    };
    window.addEventListener('agentos:thinking-start', () => {
      coreState.textContent = 'WORKING';
      syncCoreStateBadge();
    });
    window.addEventListener('agentos:thinking-stop', () => {
      coreState.textContent = 'READY';
      syncCoreStateBadge();
    });
    new MutationObserver(syncCoreStateBadge).observe(coreState, { childList: true, characterData: true, subtree: true });
    syncCoreStateBadge();
  }

  // =========================================================================
  // 2. ROLE-BASED AGENT & BUTTON BEHAVIOR (ADMIN = ORIGINAL, USER = RESTRICTED)
  // =========================================================================
  const agentChips = document.getElementById('agentChips');
  const newTaskBtn = document.getElementById('newTask');

  function syncRoleBasedUI() {
    if (currentIsAdmin) {
      if (abProviderSelect && abProviderSelect.options.length < 6 && origAbProviderHTML) {
        const cur = abProviderSelect.value;
        abProviderSelect.innerHTML = origAbProviderHTML;
        if ([...abProviderSelect.options].some(o => o.value === cur)) abProviderSelect.value = cur;
      }
      if (agentViewSelect && agentViewSelect.options.length < 6 && origAgentViewHTML) {
        const cur = agentViewSelect.value;
        agentViewSelect.innerHTML = origAgentViewHTML;
        if ([...agentViewSelect.options].some(o => o.value === cur)) agentViewSelect.value = cur;
      }
      if (newTaskBtn) {
        newTaskBtn.innerHTML = '＋ &nbsp; New task';
        newTaskBtn.title = 'Create an agent workflow task';
      }
    } else {
      if (abProviderSelect) {
        [...abProviderSelect.options].forEach(opt => {
          if (!['ollama', 'gemini'].includes(opt.value)) opt.remove();
        });
      }
      if (agentViewSelect) {
        [...agentViewSelect.options].forEach(opt => {
          if (!['local', 'gemini'].includes(opt.value)) opt.remove();
        });
        if (!['local', 'gemini'].includes(agentViewSelect.value)) {
          agentViewSelect.value = 'local';
          agentViewSelect.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
      const localChipSpan = agentChips?.querySelector('button[data-pick-agent="local"] span');
      if (localChipSpan && localChipSpan.textContent !== 'AI LOCAL') {
        localChipSpan.textContent = 'AI LOCAL';
      }
      const modelWrap = document.getElementById('modelBtn')?.closest('.model');
      if (modelWrap) modelWrap.hidden = false;
      if (newTaskBtn) {
        newTaskBtn.innerHTML = '＋ &nbsp; New conversation';
        newTaskBtn.title = 'Bắt đầu cuộc hội thoại mới';
      }
    }
  }

  if (agentChips) {
    new MutationObserver(() => { if (!currentIsAdmin) syncRoleBasedUI(); }).observe(agentChips, { childList: true, subtree: true });
  }

  if (newTaskBtn) {
    newTaskBtn.addEventListener('click', async e => {
      if (currentIsAdmin) return;
      e.stopImmediatePropagation();
      e.preventDefault();
      const cmd = document.getElementById('commandInput');
      if (cmd) {
        cmd.value = '';
        cmd.style.height = 'auto';
        cmd.dispatchEvent(new Event('input', { bubbles: true }));
      }
      document.querySelectorAll('#attachList .chip .x').forEach(btn => btn.click());
      const answerStack = document.getElementById('answerStack');
      if (answerStack) answerStack.innerHTML = '';
      if (outputPane) outputPane.hidden = true;
      try {
        await fetch('/api/v1/conversations', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ title: 'New conversation' }),
        });
      } catch {}
      cmd?.focus();
      showToast('Đã mở cuộc hội thoại mới (New conversation)');
    }, true);
  }

  // =========================================================================
  // 3. ADD SKILLS VIA "/" IN THE PROMPT BAR (#commandInput / #slashPicker)
  // =========================================================================
  const commandInput = document.getElementById('commandInput');
  const slashPicker = document.getElementById('slashPicker');
  const skillFileInput = document.getElementById('skillFileInput');
  const modalBack = document.getElementById('modalback');
  const modal = document.getElementById('modal');

  function registerSkillInWorkroom(name, promptText) {
    if (skillFileInput && typeof DataTransfer !== 'undefined') {
      try {
        const dt = new DataTransfer();
        const blob = new Blob([JSON.stringify({ name, prompt: promptText })], { type: 'application/json' });
        dt.items.add(new File([blob], `${name}.json`, { type: 'application/json' }));
        skillFileInput.files = dt.files;
        skillFileInput.dispatchEvent(new Event('change', { bubbles: true }));
        return;
      } catch {}
    }
  }

  function insertSkillIntoPrompt(promptText) {
    if (!commandInput) return;
    const value = commandInput.value;
    const caret = commandInput.selectionStart ?? value.length;
    const before = value.slice(0, caret);
    const match = before.match(/(?:^|\s)\/([^\s/]*)$/);
    const start = match ? caret - match[0].length + (match[0].startsWith(' ') || match[0].startsWith('\n') ? 1 : 0) : 0;
    const insert = promptText + '\n\nContent/request:\n';
    commandInput.value = value.slice(0, start) + insert + value.slice(caret);
    const pos = start + insert.length;
    commandInput.setSelectionRange(pos, pos);
    if (slashPicker) slashPicker.hidden = true;
    commandInput.focus();
    commandInput.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function openAddSkillModal(prefillName = '') {
    if (!modalBack || !modal) return;
    if (slashPicker) slashPicker.hidden = true;
    modal.innerHTML = `
      <h2>＋ Thêm Skill mới vào thanh /</h2>
      <p>Skill sau khi lưu có thể gọi nhanh bất cứ lúc nào bằng cách gõ <b>/tên-skill</b> trên thanh prompt.</p>
      <label for="newSkillName">TÊN SKILL (KHÔNG CẦN DẤU /)</label>
      <input id="newSkillName" maxlength="80" placeholder="VD: dịch-thuật, review-code, tóm-tắt..." value="${esc(prefillName)}">
      <label for="newSkillPrompt">NỘI DUNG CHỈ DẪN / PROMPT CỦA SKILL</label>
      <textarea id="newSkillPrompt" maxlength="12000" placeholder="Nhập prompt mẫu sẽ được chèn khi bạn chọn /skill này..."></textarea>
      <div class="modalactions">
        <button type="button" class="btn" id="cancelNewSkill">HỦY</button>
        <button type="button" class="btn primary" id="saveNewSkill">LƯU & CHÈN SKILL</button>
      </div>
    `;
    modalBack.classList.add('show');
    const nameIn = document.getElementById('newSkillName');
    const promptIn = document.getElementById('newSkillPrompt');
    (prefillName ? promptIn : nameIn)?.focus();

    document.getElementById('cancelNewSkill').onclick = () => modalBack.classList.remove('show');
    document.getElementById('saveNewSkill').onclick = () => {
      const name = (nameIn.value || '').replace(/^\/+/, '').trim();
      const promptText = (promptIn.value || '').trim();
      if (!name || !promptText) {
        alert('Vui lòng nhập đầy đủ Tên Skill và Nội dung Prompt.');
        return;
      }
      registerSkillInWorkroom(name, promptText);
      modalBack.classList.remove('show');
      insertSkillIntoPrompt(promptText);
      showToast(`Đã thêm và chèn Skill "/${name}"`);
    };
  }

  function enhanceSlashPicker() {
    if (!commandInput || !slashPicker) return;
    const value = commandInput.value;
    const caret = commandInput.selectionStart ?? value.length;
    const before = value.slice(0, caret);
    const match = before.match(/(?:^|\s)\/([^\s/]*)$/);
    if (!match) return;
    const typed = match[1].trim();
    if (!slashPicker.querySelector('.slash-actions')) {
      const actions = document.createElement('div');
      actions.className = 'slash-actions';
      actions.innerHTML = `
        <button type="button" class="slash-action-btn" data-slash-action="create">
          <span>＋ Thêm Skill mới${typed ? ` "/${esc(typed)}"` : '…'}</span>
          <small>Tạo trực tiếp</small>
        </button>
        <button type="button" class="slash-action-btn" data-slash-action="upload">
          <span>📁 Thêm Skill từ file (.md, .txt, .json)</span>
          <small>Chọn file</small>
        </button>
      `;
      slashPicker.appendChild(actions);
    }
    slashPicker.hidden = false;
  }

  commandInput?.addEventListener('input', () => setTimeout(enhanceSlashPicker, 0));
  slashPicker?.addEventListener('click', e => {
    const actBtn = e.target.closest('[data-slash-action]');
    if (!actBtn) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    const value = commandInput?.value || '';
    const caret = commandInput?.selectionStart ?? value.length;
    const match = value.slice(0, caret).match(/(?:^|\s)\/([^\s/]*)$/);
    const typed = match ? match[1].trim() : '';
    if (actBtn.dataset.slashAction === 'create') {
      openAddSkillModal(typed);
    } else if (actBtn.dataset.slashAction === 'upload') {
      slashPicker.hidden = true;
      skillFileInput?.click();
    }
  }, true);

  // =========================================================================
  // 4. 3-LINES HAMBURGER MENU (#overflowMenu):
  //    ONLY 2 CHANNELS: "Kết nối Tailscale" & "Quản lý người dùng"
  // =========================================================================
  const appRoot = document.querySelector('.app');
  const overflowMenu = document.getElementById('overflowMenu');

  if (appRoot && !document.getElementById('view-tailscale')) {
    const secTailscale = document.createElement('section');
    secTailscale.className = 'view';
    secTailscale.id = 'view-tailscale';
    secTailscale.innerHTML = `
      <div class="secondary">
        <div class="secondaryhead">
          <div>
            <h1>Kết nối Tailscale</h1>
            <p>Quản lý mạng Mesh VPN nội bộ. Quyền Bật / Tắt thủ công Tailscale chỉ cấp riêng cho <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b>.</p>
          </div>
          <div class="head-actions">
            <label style="font:11px var(--mono);color:#a49d95;display:flex;align-items:center;gap:6px">
              Xem giao diện dưới quyền của:
              <select id="ts-caller-select" class="ts-input"></select>
            </label>
            <button class="btn" id="ts-refresh-btn">Làm mới trạng thái</button>
          </div>
        </div>
        <div id="ts-notice-box"></div>
        <div class="ts-switch-card">
          <div>
            <div style="font:600 11px var(--mono);color:#cbe89e;letter-spacing:.5px;margin-bottom:4px">ĐIỀU KHIỂN TAILSCALE THỦ CÔNG (ADMIN ONLY)</div>
            <div id="ts-switch-desc" style="font:13px/1.5 var(--sans);color:#d6cec3">Đang kiểm tra quyền Quản trị viên...</div>
          </div>
          <div style="display:flex;gap:10px;align-items:center">
            <button type="button" class="ts-btn" id="ts-btn-on">⚡ Bật Tailscale</button>
            <button type="button" class="ts-btn danger" id="ts-btn-off">⏻ Tắt Tailscale</button>
          </div>
        </div>
        <div class="ts-grid">
          <div class="panel stat"><div class="statlabel">TRẠNG THÁI TAILSCALE</div><div class="statval" id="ts-st-state">--</div><div class="statfoot" id="ts-st-cli">Đang kiểm tra CLI</div></div>
          <div class="panel stat"><div class="statlabel">ĐỊA CHỈ TRUY CẬP TAILSCALE</div><div class="statval" id="ts-st-ip" style="font-size:16px">--</div><div class="statfoot" id="ts-st-lan">LAN IP: --</div></div>
          <div class="panel stat"><div class="statlabel">THIẾT BỊ ĐANG HOẠT ĐỘNG</div><div class="statval" id="ts-st-online">0</div><div class="statfoot">Trong mạng Tailscale</div></div>
          <div class="panel stat"><div class="statlabel">VAI TRÒ HIỆN TẠI</div><div class="statval" id="ts-st-role" style="font-size:18px">--</div><div class="statfoot" id="ts-st-caller">--</div></div>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DANH SÁCH THIẾT BỊ TRONG MẠNG TAILSCALE</span><small>CHỈ 2 THIẾT BỊ ADMIN ĐƯỢC BẬT/TẮT TAILSCALE</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="ts-conn-table">
              <thead><tr><th>Thiết bị / Người dùng</th><th>Model / OS</th><th>Tailscale IP / DNS</th><th>Trạng thái hoạt động</th><th>Vai trò & Giao diện</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    appRoot.appendChild(secTailscale);

    const secUsers = document.createElement('section');
    secUsers.className = 'view';
    secUsers.id = 'view-users';
    secUsers.innerHTML = `
      <div class="secondary">
        <div class="secondaryhead">
          <div>
            <h1>Quản lý người dùng</h1>
            <p>Quản lý người dùng truy cập qua Tailscale. Máy <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b> giữ toàn quyền gốc; người dùng thường sẽ dùng giao diện giới hạn (chỉ Gemini + AI Local + Lịch sử hội thoại).</p>
          </div>
          <div class="head-actions">
            <button class="btn" id="usr-go-tailscale">→ Sang trang Kết nối Tailscale</button>
          </div>
        </div>
        <div class="panel section" style="padding:14px;margin-bottom:14px">
          <div style="font:600 10px var(--mono);color:#cbe89e;letter-spacing:.5px;margin-bottom:10px">THÊM HOẶC CẬP NHẬT NGƯỜI DÙNG / THIẾT BỊ</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
            <input id="usr-new-id" class="ts-input" placeholder="Device ID (VD: nodekey-123)" style="min-width:190px">
            <input id="usr-new-name" class="ts-input" placeholder="Tên người dùng (VD: Minh, Thịnh...)" style="min-width:190px">
            <input id="usr-new-model" class="ts-input" placeholder="Thiết bị (VD: iPad Pro, MacBook...)" style="min-width:190px">
            <input id="usr-new-ip" class="ts-input" placeholder="Tailscale IP (tùy chọn)" style="min-width:160px">
            <button type="button" class="ts-btn" id="usr-add-btn">＋ Lưu người dùng</button>
          </div>
          <small style="display:block;margin-top:8px;color:#a49d95;font:11px var(--sans)">
            🔒 <b>Chính sách phân quyền:</b> <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b> có toàn quyền Quản trị viên (đầy đủ cài đặt gốc + bật/tắt Tailscale). Các người dùng khác qua Tailscale chỉ thấy giao diện Agent, thanh Prompt (/ skills), Lịch sử hội thoại và chỉ dùng được Gemini & AI Local.
          </small>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DANH SÁCH NGƯỜI DÙNG & PHÂN QUYỀN</span><small id="usr-count-label">0 NGƯỜI DÙNG</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="usr-table">
              <thead><tr><th>Người dùng</th><th>Device ID</th><th>Thiết bị</th><th>Quyền hạn</th><th>Giao diện & Quyền hạn</th><th>Trạng thái</th><th>Thao tác (Admin)</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    appRoot.appendChild(secUsers);
  }

  function switchCustomView(viewName) {
    if (viewName === 'automations' && !currentIsAdmin) {
      showToast('Tính năng Automation bị khóa với người dùng không phải Quản trị viên');
      viewName = 'home';
    }
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + viewName));
    document.querySelectorAll('#nav button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    document.querySelectorAll('#overflowMenu button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    overflowMenu?.classList.remove('open');
    document.getElementById('menuToggle')?.setAttribute('aria-expanded', 'false');
    refreshTailscaleUI();
  }

  function installHamburgerChannels() {
    if (!overflowMenu) return;
    overflowMenu.innerHTML = `
      <button type="button" data-view="tailscale">🌐 Kết nối Tailscale</button>
      <button type="button" data-view="users">👥 Quản lý người dùng</button>
    `;
  }
  installHamburgerChannels();

  overflowMenu?.addEventListener('click', e => {
    const btn = e.target.closest('button[data-view]');
    if (!btn) return;
    const v = btn.dataset.view;
    if (v === 'tailscale' || v === 'users') {
      e.stopImmediatePropagation();
      e.preventDefault();
      switchCustomView(v);
    }
  }, true);

  document.getElementById('usr-go-tailscale')?.addEventListener('click', () => switchCustomView('tailscale'));

  function applyAdminRoleUI(isAdmin) {
    currentIsAdmin = !!isAdmin;
    document.body.classList.toggle('non-admin-user', !currentIsAdmin);
    document.body.classList.toggle('is-admin-user', currentIsAdmin);
    syncRoleBasedUI();
    if (!currentIsAdmin && document.getElementById('view-automations')?.classList.contains('active')) {
      switchCustomView('home');
    }
  }

  function deviceStatusBadge(dev) {
    if (dev.blocked) {
      return '<span class="ts-badge offline">🔒 ĐÃ TẠM KHÓA</span>';
    }
    if (dev.online) {
      return '<span class="ts-badge online">● ĐANG HOẠT ĐỘNG</span>';
    }
    return '<span class="ts-badge offline">○ KHÔNG HOẠT ĐỘNG</span>';
  }

  async function refreshTailscaleUI(noticeText = null, isWarn = false) {
    try {
      const r = await fetch(`/api/v1/tailscale/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();

      const callerSel = document.getElementById('ts-caller-select');
      if (callerSel) {
        callerSel.innerHTML = (d.devices || []).map(dev =>
          `<option value="${esc(dev.id)}" ${dev.id === activeCallerId ? 'selected' : ''}>${esc(dev.display_name)} (${dev.is_admin ? 'ADMIN · Toàn quyền gốc' : 'USER · Giao diện giới hạn'})</option>`
        ).join('');
      }

      const isAdmin = !!d.caller?.is_admin;
      applyAdminRoleUI(isAdmin);
      const isRunning = !!d.running;

      const stState = document.getElementById('ts-st-state');
      if (stState) stState.textContent = d.running ? 'CONNECTED' : 'STOPPED';
      const stCli = document.getElementById('ts-st-cli');
      if (stCli) stCli.textContent = d.cli_available ? `Backend: ${d.backend_state}` : 'Chưa cài Tailscale CLI';
      const stIp = document.getElementById('ts-st-ip');
      if (stIp) stIp.textContent = d.workroom_tailscale_url || d.tailscale_ip || d.lan_ip || '127.0.0.1';
      const stLan = document.getElementById('ts-st-lan');
      if (stLan) stLan.textContent = `Tailscale IP: ${d.tailscale_ip || '--'} · LAN: ${d.lan_ip}`;
      const stOnline = document.getElementById('ts-st-online');
      if (stOnline) stOnline.textContent = `${d.online_count} / ${(d.devices || []).length}`;
      const stRole = document.getElementById('ts-st-role');
      if (stRole) stRole.textContent = isAdmin ? 'QUẢN TRỊ VIÊN' : 'NGƯỜI DÙNG';
      const stCaller = document.getElementById('ts-st-caller');
      if (stCaller) stCaller.textContent = d.caller?.display_name || '--';

      const btnOn = document.getElementById('ts-btn-on');
      const btnOff = document.getElementById('ts-btn-off');
      const desc = document.getElementById('ts-switch-desc');
      const addBtn = document.getElementById('usr-add-btn');
      if (btnOn && btnOff && desc) {
        btnOn.disabled = !isAdmin;
        btnOff.disabled = !isAdmin;
        if (addBtn) addBtn.disabled = !isAdmin;
        if (isAdmin) {
          desc.innerHTML = `Thiết bị <b>${esc(d.caller.display_name)}</b> là <b>Quản trị viên</b> (giữ 100% cài đặt gốc của máy chủ). Bạn có quyền Bật / Tắt thủ công Tailscale. Địa chỉ chia sẻ cho người dùng trong mạng Tailscale: <b>${esc(d.workroom_tailscale_url || 'http://100.85.233.91:4173')}</b>`;
        } else {
          desc.innerHTML = `<span style="color:#f2ada8">🔒 Đang xem dưới góc nhìn người dùng thường (<b>${esc(d.caller.display_name)}</b>): Đã khóa Bật/Tắt Tailscale, ẩn Automation, chỉ mở Gemini & AI Local + Lịch sử hội thoại. (Chọn lại <b>MacBook Pro M4 Pro</b> ở góc phải trên để về quyền Quản trị viên gốc).</span>`;
        }
      }

      const nbox = document.getElementById('ts-notice-box');
      if (nbox) {
        const msg = noticeText || d.notice;
        nbox.innerHTML = msg ? `<div class="ts-notice ${isWarn ? 'warn' : ''}">${esc(msg)}</div>` : '';
      }

      const connTb = document.querySelector('#ts-conn-table tbody');
      if (connTb) {
        connTb.innerHTML = (d.devices || []).map(dev => `
          <tr>
            <td><b>${esc(dev.display_name)}</b> ${dev.is_self ? '<span class="ts-badge admin">Máy của bạn</span>' : ''}</td>
            <td>${esc(dev.device_model)} · ${esc(dev.os)}</td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc((dev.ips || []).join(', '))}${dev.dns_name ? '<br><small style="color:#a49d95">' + esc(dev.dns_name) + '</small>' : ''}</td>
            <td>${deviceStatusBadge(dev)}</td>
            <td>
              <span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ QUẢN TRỊ VIÊN (Toàn quyền gốc + Bật/Tắt Tailscale)' : 'NGƯỜI DÙNG (Chỉ Gemini + AI Local + Lịch sử)'}</span>
            </td>
          </tr>
        `).join('');
      }

      const usrLbl = document.getElementById('usr-count-label');
      if (usrLbl) usrLbl.textContent = `${(d.devices || []).length} THIẾT BỊ · ${d.online_count} ĐANG HOẠT ĐỘNG`;
      const usrTb = document.querySelector('#usr-table tbody');
      if (usrTb) {
        usrTb.innerHTML = (d.devices || []).map(dev => `
          <tr>
            <td><b>${esc(dev.display_name)}</b></td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc(dev.id)}</td>
            <td>${esc(dev.device_model)}</td>
            <td><span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ QUẢN TRỊ VIÊN' : 'NGƯỜI DÙNG'}</span></td>
            <td>${dev.is_admin ? '<span style="color:#cbe89e;font-weight:600">✔ Đầy đủ cài đặt gốc + Bật/Tắt Tailscale</span>' : '<span style="color:#a49d95">Giới hạn: Gemini & AI Local + Lịch sử (Ẩn Automation)</span>'}</td>
            <td>${deviceStatusBadge(dev)}</td>
            <td>
              ${dev.is_admin
                ? '<span style="color:#9da88d;font-size:11px">Quản trị viên cố định</span>'
                : `<button class="ts-btn" data-toggle-block="${esc(dev.id)}" data-blocked="${dev.blocked}" ${!isAdmin ? 'disabled' : ''}>${dev.blocked ? 'Mở khóa' : 'Tạm khóa'}</button>
                   <button class="ts-btn danger" data-del-usr="${esc(dev.id)}" ${!isAdmin ? 'disabled' : ''}>Xóa</button>`
              }
            </td>
          </tr>
        `).join('');

        usrTb.querySelectorAll('[data-toggle-block]').forEach(b => {
          b.onclick = async () => {
            const id = b.dataset.toggleBlock;
            const nextBlocked = b.dataset.blocked !== 'true';
            const res = await fetch(`/api/v1/tailscale/users/${encodeURIComponent(id)}`, {
              method: 'PATCH',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({ blocked: nextBlocked, caller_device_id: activeCallerId }),
            });
            const data = await res.json();
            if (!res.ok) return alert(data.error || 'Không thể cập nhật');
            refreshTailscaleUI();
          };
        });

        usrTb.querySelectorAll('[data-del-usr]').forEach(b => {
          b.onclick = async () => {
            const id = b.dataset.delUsr;
            if (!confirm(`Xóa người dùng '${id}' khỏi danh sách?`)) return;
            const res = await fetch(`/api/v1/tailscale/users/${encodeURIComponent(id)}?caller_device_id=${encodeURIComponent(activeCallerId)}`, {
              method: 'DELETE',
            });
            const data = await res.json();
            if (!res.ok) return alert(data.error || 'Không thể xóa');
            refreshTailscaleUI();
          };
        });
      }
    } catch {}
  }

  document.getElementById('ts-caller-select')?.addEventListener('change', e => {
    activeCallerId = e.target.value;
    localStorage.setItem('workroom:callerDeviceId', activeCallerId);
    refreshTailscaleUI();
  });

  document.getElementById('ts-refresh-btn')?.addEventListener('click', () => refreshTailscaleUI('Đã làm mới trạng thái Tailscale.'));

  async function handleToggle(enabled) {
    try {
      const r = await fetch('/api/v1/tailscale/toggle', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ enabled, caller_device_id: activeCallerId }),
      });
      const d = await r.json();
      if (!r.ok) {
        refreshTailscaleUI(d.error || 'Không có quyền thực hiện', true);
        return;
      }
      refreshTailscaleUI(d.notice || `Đã ${enabled ? 'BẬT' : 'TẮT'} Tailscale.`);
    } catch (e) {
      refreshTailscaleUI(e.message, true);
    }
  }

  document.getElementById('ts-btn-on')?.addEventListener('click', () => handleToggle(true));
  document.getElementById('ts-btn-off')?.addEventListener('click', () => handleToggle(false));

  document.getElementById('usr-add-btn')?.addEventListener('click', async () => {
    const id = document.getElementById('usr-new-id')?.value.trim();
    const name = document.getElementById('usr-new-name')?.value.trim();
    const model = document.getElementById('usr-new-model')?.value.trim();
    const ip = document.getElementById('usr-new-ip')?.value.trim();
    if (!id || !name) return alert('Vui lòng nhập Device ID và Tên người dùng.');
    const r = await fetch(`/api/v1/tailscale/users/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        display_name: name,
        device_model: model || 'Tailscale Client',
        ips: ip ? [ip] : [],
        caller_device_id: activeCallerId,
      }),
    });
    const d = await r.json();
    if (!r.ok) return alert(d.error || 'Lỗi lưu người dùng');
    document.getElementById('usr-new-id').value = '';
    document.getElementById('usr-new-name').value = '';
    document.getElementById('usr-new-model').value = '';
    document.getElementById('usr-new-ip').value = '';
    refreshTailscaleUI();
  });

  if (['127.0.0.1', 'localhost'].includes(location.hostname)) {
    activeCallerId = 'macbook-pro-m4-pro';
    localStorage.setItem('workroom:callerDeviceId', activeCallerId);
  }
  refreshTailscaleUI();
  setInterval(() => {
    if (document.getElementById('view-tailscale')?.classList.contains('active') ||
        document.getElementById('view-users')?.classList.contains('active')) {
      refreshTailscaleUI();
    }
  }, 5000);
})();
