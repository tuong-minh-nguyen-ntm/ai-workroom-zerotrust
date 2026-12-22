/* Role-Based Workroom Controller (100% English UI & Code):
   1. Status Indicator: Removes "WORKSPACE · ... OLLAMA 5 MODELS · READY · CODEX REVIEW READY · MCP..." everywhere,
      keeping ONLY green "READY" and orange "WORKING" pushed to the top-right corner.
   2. Agent Lock While Processing: Locks switching to other agents/models while an agent is processing (WORKING).
   3. Pop-up to Split-Screen Expandable Chat:
      - By default, keeps the main screen full-width and displays Agent answers as compact floating pop-ups (3-line preview + '×' close button).
      - Clicking on any pop-up expands it into the side-by-side split-screen conversation window (identical to the original split view),
        with a "Collapse to Pop-up" button to return to full-width pop-up mode anytime.
   4. Live Question Queue at top-right pill: Strictly 1 question processed at a time; additional questions enter the FIFO waiting queue.
   5. Slash '/' Skill Creator in prompt bar + 2 Hamburger menu channels (Tailscale Connection & User Management).
   6. Role Policy: Admin (MacBook Pro M4 Pro & iPhone 16 Pro Max) retains full original capabilities;
      non-admin Tailscale users get the simplified screen (Agent + Prompt bar + Conversation History, Gemini & Local AI only, Automations hidden). */
(() => {
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  let activeCallerId = localStorage.getItem('workroom:callerDeviceId') || 'macbook-pro-m4-pro';
  let currentIsAdmin = true;
  let splitExpanded = false;
  let agentBusy = false;

  document.getElementById('lai-fab')?.remove();
  document.getElementById('lai-drawer')?.remove();
  document.getElementById('telemetryPop')?.remove();
  document.getElementById('queuePop')?.remove();

  // Set default Ollama model to nemotron-3.5-lightning:latest & clean up any cached embedding model (bge-m3) or stale Gemini models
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
    }
    const validGemini = ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3-flash-preview', 'gemini-3.1-flash-lite-preview', 'gemini-flash-lite-latest'];
    const savedGem = localStorage.getItem('agentos:geminiModel') || '';
    if (!validGemini.includes(savedGem)) {
      localStorage.setItem('agentos:geminiModel', validGemini[0]);
      byAgent.gemini = validGemini[0];
    }
    localStorage.setItem('agentos:modelByAgent', JSON.stringify(byAgent));
  } catch {}

  const showToast = msg => {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    setTimeout(() => el.classList.remove('show'), 2300);
  };

  // =========================================================================
  // 1. POP-UP MODE <-> SPLIT-SCREEN CONVERSATION MODE TOGGLE
  // =========================================================================
  const sphere = document.querySelector('.spherepanel');
  const layout = document.querySelector('.workroom-layout');
  const outputPane = document.querySelector('.output-pane');

  // Add a "Collapse to Pop-up" button inside .output-pane > .paneltitle for split-screen mode
  if (outputPane) {
    const ptitle = outputPane.querySelector('.paneltitle');
    if (ptitle && !document.getElementById('collapseSplitBtn')) {
      const rightWrap = document.createElement('div');
      rightWrap.style.cssText = 'display:flex;align-items:center;gap:8px';
      const countEl = document.getElementById('outputCount');
      if (countEl) rightWrap.appendChild(countEl);
      const collapseBtn = document.createElement('button');
      collapseBtn.type = 'button';
      collapseBtn.id = 'collapseSplitBtn';
      collapseBtn.className = 'btn';
      collapseBtn.style.cssText = 'padding:4px 9px;font-size:10px';
      collapseBtn.textContent = '⤡ Collapse to Pop-up';
      collapseBtn.title = 'Return to full-width main screen with floating pop-ups';
      collapseBtn.addEventListener('click', e => {
        e.stopPropagation();
        setSplitScreenMode(false);
      });
      rightWrap.appendChild(collapseBtn);
      ptitle.appendChild(rightWrap);
    }
  }

  function setSplitScreenMode(expanded) {
    splitExpanded = !!expanded;
    document.body.classList.toggle('split-chat-expanded', splitExpanded);
    if (!sphere || !layout || !outputPane) return;
    if (splitExpanded) {
      // Move outputPane back to .workroom-layout as the right-hand side-by-side split column
      if (outputPane.parentElement !== layout) {
        layout.appendChild(outputPane);
      }
      outputPane.hidden = false;
    } else {
      // Move outputPane inside .spherepanel as a floating pop-up container
      if (outputPane.parentElement !== sphere) {
        sphere.appendChild(outputPane);
      }
    }
  }

  // Start in floating pop-up mode inside .spherepanel
  setSplitScreenMode(false);

  // Clicking on any pop-up card (except its '×' close button or 'COPY PROMPT' button) expands into Split-Screen mode!
  outputPane?.addEventListener('click', e => {
    if (e.target.closest('.answer-close') || e.target.closest('.answer-copy') || e.target.closest('#collapseSplitBtn')) {
      return;
    }
    const entry = e.target.closest('.answer-entry');
    if (entry && !splitExpanded) {
      setSplitScreenMode(true);
    }
  });

  // Automatically return to pop-up mode if all answers are closed
  const answerStack = document.getElementById('answerStack');
  if (answerStack) {
    new MutationObserver(() => {
      if (answerStack.children.length === 0 && splitExpanded) {
        setSplitScreenMode(false);
      }
    }).observe(answerStack, { childList: true });
  }

  // =========================================================================
  // 2. LOCK AGENT SWITCHING WHILE PROCESSING (WORKING) & Prevent Stuck Thinking Cards
  // =========================================================================
  const agentViewSelect = document.getElementById('agentView');
  const abProviderSelect = document.getElementById('ab-provider');
  const modelBtn = document.getElementById('modelBtn');
  const wfBtn = document.getElementById('wfBtn');

  function setAgentBusyLock(busy) {
    agentBusy = !!busy;
    document.body.classList.toggle('agent-is-busy', agentBusy);
    if (agentViewSelect) agentViewSelect.disabled = agentBusy;
    if (abProviderSelect) abProviderSelect.disabled = agentBusy;
    if (modelBtn) modelBtn.disabled = agentBusy;
    if (wfBtn) wfBtn.disabled = agentBusy;
  }

  // Block clicks on agent chips / model selector / workflow button while an agent is processing
  document.addEventListener('click', e => {
    if (!agentBusy) return;
    if (e.target.closest('#agentChips button') || e.target.closest('#modelBtn') || e.target.closest('#wfBtn')) {
      e.stopImmediatePropagation();
      e.preventDefault();
      showToast('Agent is currently processing — switching agents is locked until completion.');
    }
  }, true);

  function clearAllThinkingCards() {
    document.querySelectorAll('#outputScroll .thinking-card').forEach(el => el.remove());
  }
  window.addEventListener('agentos:thinking-start', () => {
    setAgentBusyLock(true);
    if (outputPane) outputPane.hidden = false;
    setTimeout(() => {
      const cards = [...document.querySelectorAll('#outputScroll .thinking-card')];
      cards.slice(1).forEach(el => el.remove());
    }, 0);
  });
  window.addEventListener('agentos:thinking-stop', () => {
    setAgentBusyLock(false);
    setTimeout(() => {
      clearAllThinkingCards();
      const stack = document.getElementById('answerStack');
      if (outputPane && (!stack || !stack.children.length)) {
        outputPane.hidden = true;
        if (splitExpanded) setSplitScreenMode(false);
      }
    }, 0);
  });
  window.addEventListener('agentos:run', () => {
    setTimeout(clearAllThinkingCards, 0);
  });

  // =========================================================================
  // 3. LIVE QUESTION WAITING QUEUE PILL & DROPDOWN AT TOP-RIGHT
  // =========================================================================
  const pill = document.querySelector('.topright .statuspill');
  const topright = document.querySelector('.topright');
  let queuePop = null;

  if (pill && topright) {
    pill.classList.remove('telemetry-pill');
    pill.classList.add('queue-pill');
    pill.title = 'Question Processing Queue (Strictly 1 question at a time · Click to view waiting queue)';
    pill.innerHTML = '<i id="qp-dot"></i><span id="qp-label">QUEUE · 0 WAITING</span>';

    queuePop = document.createElement('div');
    queuePop.className = 'queue-pop';
    queuePop.id = 'queuePop';
    queuePop.innerHTML = `
      <div class="queue-pop-head">
        <span>● QUESTION QUEUE (1 AT A TIME)</span>
        <small id="qp-summary">0 WAITING</small>
      </div>
      <div id="qp-list" class="queue-pop-list">
        <div class="queue-empty">No questions waiting in queue.</div>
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

      if (pill) pill.classList.toggle('is-busy', busy);
      const lbl = document.getElementById('qp-label');
      if (lbl) {
        lbl.textContent = active > 0 ? `PROCESSING 1 · ${queued} WAITING` : `QUEUE · ${queued} WAITING`;
      }
      const sum = document.getElementById('qp-summary');
      if (sum) sum.textContent = `${active} ACTIVE · ${queued} WAITING`;

      const listEl = document.getElementById('qp-list');
      if (listEl) {
        const rows = [];
        if (q.processing) {
          rows.push(`
            <div class="queue-item processing">
              <div class="queue-item-top">
                <span class="queue-tag active">● PROCESSING (1/1)</span>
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
                <span class="queue-tag wait">⏳ QUEUED #${w.position}</span>
                <small>${esc(w.provider)}${w.model ? ' · ' + esc(w.model) : ''} · ${w.wait_seconds}s</small>
                <button type="button" class="queue-cancel-btn" data-cancel-qid="${esc(w.id)}" title="Cancel this queued question">×</button>
              </div>
              <div class="queue-item-prompt">${esc(w.prompt)}</div>
            </div>
          `);
        }
        listEl.innerHTML = rows.length ? rows.join('') : '<div class="queue-empty">No questions waiting in queue.</div>';
        listEl.querySelectorAll('[data-cancel-qid]').forEach(btn => {
          btn.onclick = async e => {
            e.stopPropagation();
            const qid = btn.dataset.cancelQid;
            await fetch(`/api/v1/queue/${encodeURIComponent(qid)}`, { method: 'DELETE' });
            refreshQueueStatus();
          };
        });
      }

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

  const origAgentViewHTML = agentViewSelect ? agentViewSelect.innerHTML : '';
  const origAbProviderHTML = abProviderSelect ? abProviderSelect.innerHTML : '';

  // =========================================================================
  // 4. STYLES (POP-UP vs SPLIT-SCREEN, TOP-RIGHT READY/WORKING, AGENT LOCK)
  // =========================================================================
  const style = document.createElement('style');
  style.textContent = `
    /* 1. Delete "AGENT ACTIVITY FIELD" header bar, "● WORKSPACE · ", and "OLLAMA 5 MODELS...";
          Put compact Agent Dropdown Window at top-right corner directly ABOVE the green READY / orange WORKING badge */
    .spherepanel > .paneltitle > span:first-child,
    #connectionSummary,
    .corestatus-prefix {
      display: none !important;
    }
    .spherepanel > .paneltitle {
      position: absolute !important;
      top: 12px !important;
      right: 16px !important;
      left: auto !important;
      min-height: 0 !important;
      padding: 0 !important;
      border: 0 !important;
      background: transparent !important;
      backdrop-filter: none !important;
      z-index: 8 !important;
    }
    #agentChips {
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: flex-end;
    }
    #agentChips button {
      display: none !important;
    }
    #agentChips button.on {
      display: inline-flex !important;
      align-items: center;
      gap: 7px;
      padding: 6px 14px !important;
      border-radius: 999px !important;
      background: rgba(16, 14, 11, 0.88) !important;
      border: 1px solid color-mix(in srgb, var(--core) 68%, rgba(255,255,255,.2)) !important;
      box-shadow: 0 0 18px -2px color-mix(in srgb, var(--core) 42%, transparent), 0 6px 18px rgba(0, 0, 0, 0.5) !important;
      font-size: 11px !important;
      font-weight: 500 !important;
      letter-spacing: .02em !important;
    }
    #agentChips button.on::after {
      content: '▾';
      font-size: 10px;
      margin-left: 3px;
      opacity: 0.78;
    }
    #agentChips.dropdown-open {
      background: rgba(18, 16, 14, 0.96);
      border: 1px solid #3d362e;
      border-radius: 12px;
      padding: 6px;
      gap: 4px;
      box-shadow: 0 18px 42px rgba(0, 0, 0, 0.82);
    }
    #agentChips.dropdown-open button {
      display: inline-flex !important;
      width: 100%;
      justify-content: flex-start;
      border-radius: 8px !important;
      padding: 7px 11px !important;
    }
    #agentChips.dropdown-open button.on::after {
      content: '✓';
      margin-left: auto;
    }
    .spherepanel .corestatus {
      display: none !important;
    }
    #coreState {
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
    #coreState::before {
      content: '';
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #4ade80;
      box-shadow: 0 0 8px #4ade80;
    }
    #coreState.is-working {
      background: rgba(36, 22, 12, 0.92);
      border-color: rgba(251, 146, 60, 0.55);
      color: #fb923c !important;
      box-shadow: 0 0 18px rgba(251, 146, 60, 0.28);
    }
    #coreState.is-working::before {
      background: #fb923c;
      box-shadow: 0 0 10px #fb923c;
      animation: pulse 1s infinite;
    }

    /* 2. Lock agent & model switching while an agent is processing */
    body.agent-is-busy #agentChips button:not(.on),
    body.agent-is-busy #modelBtn,
    body.agent-is-busy #wfBtn,
    body.agent-is-busy #ab-provider,
    body.agent-is-busy #ab-model {
      opacity: 0.42 !important;
      cursor: not-allowed !important;
    }

    /* 3. Floating Pop-up Mode (when body is NOT .split-chat-expanded) */
    body:not(.split-chat-expanded) .workroom-layout,
    body:not(.split-chat-expanded) .workroom-layout:has(.output-pane:not([hidden])) {
      grid-template-columns: minmax(0, 1fr) !important;
    }
    .spherepanel > .output-pane {
      position: absolute !important;
      top: 90px !important;
      right: 16px !important;
      width: min(370px, calc(100% - 32px)) !important;
      height: auto !important;
      max-height: calc(100% - 205px) !important;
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
      max-height: calc(76vh - 210px) !important;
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
      cursor: pointer;
    }
    .spherepanel > .output-pane .answer-entry::after {
      display: none !important;
      content: none !important;
    }
    .spherepanel > .output-pane .answer-entry-head {
      height: 36px !important;
      padding: 0 10px !important;
      gap: 8px;
    }
    .spherepanel > .output-pane .answer-entry-head b {
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
      padding: 0 11px !important;
    }
    .spherepanel > .output-pane .answer-text {
      padding: 10px 12px 4px !important;
      font: 12.5px/1.55 var(--sans, -apple-system, sans-serif) !important;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
      overflow: hidden;
      max-height: 5.8em;
    }

    /* 4. Non-admin Tailscale User Restrictions (ONLY when body.non-admin-user) */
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

    /* 5. Queue Pill, Per-Item History Delete, Slash '/' Skill Creator, Tailscale Views */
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
    .queue-pop-head small { color: #a49d95; font-weight: 500; }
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
    .queue-item-top small { color: #a49d95; font-weight: 400; margin-left: auto; }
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
    .queue-cancel-btn:hover { background: #3d1f1c; color: #fff; border-color: #c95b53; }
    #historyRows .route { display: flex; align-items: center; gap: 10px; position: relative; }
    #historyRows .route .route-copy { flex: 1; min-width: 0; }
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
    #historyRows .route-del:hover { border-color: #c95b53; background: #2d1917; color: #fff; transform: scale(1.05); }
    .slash-actions { border-top: 1px solid #2e2822; margin-top: 4px; padding-top: 4px; display: flex; flex-direction: column; gap: 2px; }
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
    .slash-action-btn:hover { background: rgba(182, 232, 120, 0.16) !important; border-color: #8cae67 !important; color: #fff !important; }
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

  // =========================================================================
  // 5. TOP-RIGHT STATUS BADGE: ONLY "READY" (GREEN) & "WORKING" (ORANGE)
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
  // 6. ROLE-BASED AGENT & BUTTON BEHAVIOR (ADMIN = ORIGINAL, USER = RESTRICTED)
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
      if (localChipSpan && localChipSpan.textContent !== 'LOCAL AI') {
        localChipSpan.textContent = 'LOCAL AI';
      }
      const modelWrap = document.getElementById('modelBtn')?.closest('.model');
      if (modelWrap) modelWrap.hidden = false;
      if (newTaskBtn) {
        newTaskBtn.innerHTML = '＋ &nbsp; New conversation';
        newTaskBtn.title = 'Start a new conversation';
      }
    }
  }

  if (agentChips) {
    new MutationObserver(() => { if (!currentIsAdmin) syncRoleBasedUI(); }).observe(agentChips, { childList: true, subtree: true });
    // Toggle Agent dropdown window when clicking the active agent pill at top-right
    agentChips.addEventListener('click', e => {
      if (agentBusy) return;
      const btn = e.target.closest('button[data-pick-agent]');
      if (!btn) return;
      if (!agentChips.classList.contains('dropdown-open')) {
        e.stopImmediatePropagation();
        e.preventDefault();
        agentChips.classList.add('dropdown-open');
      } else {
        agentChips.classList.remove('dropdown-open');
      }
    }, true);
    document.addEventListener('click', e => {
      if (!agentChips.contains(e.target)) {
        agentChips.classList.remove('dropdown-open');
      }
    });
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
      if (answerStack) answerStack.innerHTML = '';
      if (outputPane) outputPane.hidden = true;
      setSplitScreenMode(false);
      try {
        await fetch('/api/v1/conversations', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ title: 'New conversation' }),
        });
      } catch {}
      cmd?.focus();
      showToast('Started a new conversation');
    }, true);
  }

  // =========================================================================
  // 7. ADD SKILLS VIA "/" IN THE PROMPT BAR (#commandInput / #slashPicker)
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
      <h2>＋ Add New Skill to / Menu</h2>
      <p>Once saved, you can invoke this skill anytime by typing <b>/skill-name</b> in the prompt bar.</p>
      <label for="newSkillName">SKILL NAME (WITHOUT /)</label>
      <input id="newSkillName" maxlength="80" placeholder="e.g., translate, code-review, summarize..." value="${esc(prefillName)}">
      <label for="newSkillPrompt">SKILL INSTRUCTIONS / PROMPT TEMPLATE</label>
      <textarea id="newSkillPrompt" maxlength="12000" placeholder="Enter the prompt template to insert when selecting this /skill..."></textarea>
      <div class="modalactions">
        <button type="button" class="btn" id="cancelNewSkill">CANCEL</button>
        <button type="button" class="btn primary" id="saveNewSkill">SAVE & INSERT SKILL</button>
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
        alert('Please enter both a Skill Name and a Prompt Template.');
        return;
      }
      registerSkillInWorkroom(name, promptText);
      modalBack.classList.remove('show');
      insertSkillIntoPrompt(promptText);
      showToast(`Saved and inserted skill "/${name}"`);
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
          <span>＋ Add New Skill${typed ? ` "/${esc(typed)}"` : '…'}</span>
          <small>Create directly</small>
        </button>
        <button type="button" class="slash-action-btn" data-slash-action="upload">
          <span>📁 Import Skill from file (.md, .txt, .json)</span>
          <small>Choose file</small>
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
  // 8. 3-LINES HAMBURGER MENU (#overflowMenu):
  //    ONLY 2 CHANNELS: "Tailscale Connection" & "User Management"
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
            <h1>Tailscale Connection</h1>
            <p>Manage your private Mesh VPN network. Manual Tailscale ON / OFF control is strictly reserved for <b>MacBook Pro M4 Pro</b> and <b>iPhone 16 Pro Max</b>.</p>
          </div>
          <div class="head-actions">
            <label style="font:11px var(--mono);color:#a49d95;display:flex;align-items:center;gap:6px">
              Preview UI as device:
              <select id="ts-caller-select" class="ts-input"></select>
            </label>
            <button class="btn" id="ts-refresh-btn">Refresh status</button>
          </div>
        </div>
        <div id="ts-notice-box"></div>
        <div class="ts-switch-card">
          <div>
            <div style="font:600 11px var(--mono);color:#cbe89e;letter-spacing:.5px;margin-bottom:4px">MANUAL TAILSCALE CONTROL (ADMIN ONLY)</div>
            <div id="ts-switch-desc" style="font:13px/1.5 var(--sans);color:#d6cec3">Checking Administrator permissions...</div>
          </div>
          <div style="display:flex;gap:10px;align-items:center">
            <button type="button" class="ts-btn" id="ts-btn-on">⚡ Turn ON Tailscale</button>
            <button type="button" class="ts-btn danger" id="ts-btn-off">⏻ Turn OFF Tailscale</button>
          </div>
        </div>
        <div class="ts-grid">
          <div class="panel stat"><div class="statlabel">TAILSCALE STATUS</div><div class="statval" id="ts-st-state">--</div><div class="statfoot" id="ts-st-cli">Checking CLI</div></div>
          <div class="panel stat"><div class="statlabel">TAILSCALE ACCESS URL</div><div class="statval" id="ts-st-ip" style="font-size:16px">--</div><div class="statfoot" id="ts-st-lan">LAN IP: --</div></div>
          <div class="panel stat"><div class="statlabel">ACTIVE DEVICES</div><div class="statval" id="ts-st-online">0</div><div class="statfoot">In Tailscale network</div></div>
          <div class="panel stat"><div class="statlabel">CURRENT ROLE</div><div class="statval" id="ts-st-role" style="font-size:18px">--</div><div class="statfoot" id="ts-st-caller">--</div></div>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DEVICES IN TAILSCALE NETWORK</span><small>ONLY 2 ADMIN DEVICES MAY TOGGLE TAILSCALE</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="ts-conn-table">
              <thead><tr><th>Device / User</th><th>Model / OS</th><th>Tailscale IP / DNS</th><th>Activity Status</th><th>Role & Access</th></tr></thead>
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
            <h1>User Management</h1>
            <p>Manage users connecting via Tailscale. <b>MacBook Pro M4 Pro</b> and <b>iPhone 16 Pro Max</b> retain full original Administrator access; regular users receive the simplified workspace (Gemini + Local AI + Chat History).</p>
          </div>
          <div class="head-actions">
            <button class="btn" id="usr-go-tailscale">→ Go to Tailscale Connection</button>
          </div>
        </div>
        <div class="panel section" style="padding:14px;margin-bottom:14px">
          <div style="font:600 10px var(--mono);color:#cbe89e;letter-spacing:.5px;margin-bottom:10px">ADD OR UPDATE USER / DEVICE</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
            <input id="usr-new-id" class="ts-input" placeholder="Device ID (e.g., nodekey-123)" style="min-width:190px">
            <input id="usr-new-name" class="ts-input" placeholder="User Name (e.g., Minh, Thinh...)" style="min-width:190px">
            <input id="usr-new-model" class="ts-input" placeholder="Device Model (e.g., iPad Pro...)" style="min-width:190px">
            <input id="usr-new-ip" class="ts-input" placeholder="Tailscale IP (optional)" style="min-width:160px">
            <button type="button" class="ts-btn" id="usr-add-btn">＋ Save User</button>
          </div>
          <small style="display:block;margin-top:8px;color:#a49d95;font:11px var(--sans)">
            🔒 <b>Permission Policy:</b> <b>MacBook Pro M4 Pro</b> and <b>iPhone 16 Pro Max</b> hold permanent Administrator rights (full original settings + manual Tailscale toggle). Other Tailscale users only see the Agent stage, Prompt bar (/ skills), and Conversation History with Gemini & Local AI.
          </small>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>USER DIRECTORY & PERMISSIONS</span><small id="usr-count-label">0 USERS</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="usr-table">
              <thead><tr><th>User</th><th>Device ID</th><th>Device</th><th>Role</th><th>Workspace & Permissions</th><th>Status</th><th>Actions (Admin)</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    appRoot.appendChild(secUsers);

    const secConn = document.createElement('section');
    secConn.className = 'view';
    secConn.id = 'view-connectors';
    secConn.innerHTML = `
      <div class="secondary">
        <div class="secondaryhead">
          <div>
            <h1>Connectors &amp; Approvals</h1>
            <p>Google Workspace (Gmail · Calendar) &amp; Browser — Option A Policy: Read-only executes immediately; Write/Send/Create requires Admin approval from iPhone or Web.</p>
          </div>
          <div class="head-actions">
            <button class="btn" id="conn-refresh">Refresh</button>
            <button class="btn primary" id="conn-back-home">← Back to Workspace</button>
          </div>
        </div>

        <div class="panel section" style="padding:16px">
          <div class="paneltitle" style="padding:0 0 12px 0">
            <span>🔐 PENDING APPROVALS (REQUIRE ADMIN CONFIRMATION)</span>
            <small id="conn-pending-count">0 PENDING</small>
          </div>
          <div id="conn-approvals-list" style="display:flex;flex-direction:column;gap:10px;margin-top:10px"></div>
        </div>

        <div class="panel section" style="padding:16px">
          <div class="paneltitle" style="padding:0 0 12px 0">
            <span>🌐 GOOGLE WORKSPACE OAUTH CONNECTION (GMAIL + CALENDAR)</span>
            <small id="conn-google-badge" style="color:#f49a38">NOT CONNECTED</small>
          </div>
          <p id="conn-google-desc" style="font-size:12px;color:#b8b0a6;margin:8px 0 12px">
            Save your Google Cloud Desktop/Web OAuth Client ID &amp; Secret (Redirect URI: <code>http://127.0.0.1:4173/api/v1/connectors/google/callback</code>), then click <b>Connect Google Account</b>.
          </p>
          <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:center">
            <input id="conn-client-id" class="searchbox" placeholder="Google OAuth Client ID">
            <input id="conn-client-secret" class="searchbox" type="password" placeholder="Google OAuth Client Secret">
            <button class="btn primary" id="conn-save-oauth">Save &amp; Connect Google</button>
          </div>
          <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">
            <button class="btn" id="conn-open-oauth">🔑 Sign in with Google</button>
            <button class="btn" id="conn-disconnect-google" style="color:#ff8f87">Disconnect Google</button>
          </div>
        </div>

        <div class="panel section" style="padding:16px">
          <div class="paneltitle" style="padding:0 0 12px 0">
            <span>⚡ QUICK READ (INSTANT) &amp; DRAFT (APPROVAL-GATED)</span>
            <small>OPTION A POLICY</small>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0">
            <button class="btn" id="conn-read-gmail">✉️ Read Unread Gmail</button>
            <button class="btn" id="conn-read-gcal">📅 Check 7-Day Calendar</button>
            <input id="conn-url-input" class="searchbox" placeholder="https://example.com" style="min-width:220px">
            <button class="btn" id="conn-read-url">🌐 Read Web Page</button>
          </div>
          <div id="conn-read-box" style="display:none;position:relative;background:#0c0b09;border:1px solid #3a462b;border-radius:10px;padding:10px 12px;margin:8px 0 14px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
              <span id="conn-read-title" style="font:600 10px var(--mono);color:#b6e878;letter-spacing:.08em">READ OUTPUT</span>
              <button type="button" id="conn-read-close" aria-label="Close output" style="width:24px;height:24px;border:1px solid #3a342e;border-radius:6px;background:#1a1714;color:#d6cfc5;font:700 14px var(--mono);line-height:1;cursor:pointer">×</button>
            </div>
            <pre id="conn-read-output" style="margin:0;font:11px/1.55 var(--mono);color:#cbe89e;max-height:260px;overflow:auto;white-space:pre-wrap"></pre>
          </div>

          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
            <div style="background:#13110e;border:1px solid #2d2722;border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:8px">
              <b style="font:600 11px var(--mono);color:#b6e878">✉️ DRAFT EMAIL (REQUIRES APPROVAL)</b>
              <input id="conn-mail-to" class="searchbox" placeholder="To (recipient@gmail.com)">
              <input id="conn-mail-sub" class="searchbox" placeholder="Subject">
              <textarea id="conn-mail-body" class="searchbox" rows="2" placeholder="Email body..."></textarea>
              <button class="btn primary" id="conn-draft-mail">Create Email Approval Draft</button>
            </div>
            <div style="background:#13110e;border:1px solid #2d2722;border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:8px">
              <b style="font:600 11px var(--mono);color:#b6e878">📅 DRAFT CALENDAR EVENT (REQUIRES APPROVAL)</b>
              <input id="conn-cal-title" class="searchbox" placeholder="Event title (e.g. Team Sync)">
              <input id="conn-cal-start" class="searchbox" placeholder="Start ISO (optional, defaults +1h)">
              <input id="conn-cal-loc" class="searchbox" placeholder="Location / Meet link (optional)">
              <button class="btn primary" id="conn-draft-cal">Create Calendar Approval Draft</button>
            </div>
          </div>
        </div>
      </div>
    `;
    appRoot.appendChild(secConn);

    const secMem = document.createElement('section');
    secMem.className = 'view';
    secMem.id = 'view-memory';
    secMem.innerHTML = `
      <div class="secondary">
        <div class="secondaryhead">
          <div>
            <h1>Anatomy of AI Agent Memory</h1>
            <p>How state, memory, and context work together in production AI agents — Drag to tilt in 3D · Click ①–⑩ to inspect or add memories.</p>
          </div>
          <div class="head-actions">
            <button class="btn" id="mem-refresh">Refresh</button>
            <button class="btn primary" id="mem-back-home">← Back to Workspace</button>
          </div>
        </div>

        <style>
          #mem-stage { position:relative; border-radius:20px; padding:26px 20px 22px; background:radial-gradient(ellipse at 50% 45%, #0c1222 0%, #05070e 78%); border:1px solid rgba(255,255,255,.14); box-shadow:0 24px 64px rgba(0,0,0,.85); perspective:1250px; overflow:hidden; margin-bottom:14px; cursor:grab; user-select:none; }
          #mem-stage:active { cursor:grabbing; }
          #mem-3d-rig { position:relative; transform-style:preserve-3d; transition:transform .08s ease-out; display:grid; grid-template-columns:1fr 250px 1fr; gap:18px; align-items:center; z-index:2; }
          .am-col { display:flex; flex-direction:column; gap:12px; transform-style:preserve-3d; }
          .am-col.left { transform:rotateY(10deg) translateZ(16px); }
          .am-col.right { transform:rotateY(-10deg) translateZ(16px); }
          .am-bottom-row { grid-column:1 / -1; display:flex; justify-content:center; gap:22px; margin-top:6px; transform:rotateX(6deg) translateZ(24px); transform-style:preserve-3d; }
          .am-card { position:relative; display:flex; align-items:center; gap:12px; padding:12px 14px; border-radius:14px; background:linear-gradient(145deg, rgba(14,17,26,.95), rgba(7,9,15,.98)); border:1.6px solid var(--am-col); box-shadow:0 10px 0 -2px color-mix(in srgb, var(--am-col) 36%, #05070c), 0 16px 32px rgba(0,0,0,.65), 0 0 18px color-mix(in srgb, var(--am-col) 22%, transparent); cursor:pointer; transform:translateZ(18px); transition:transform .2s, box-shadow .2s; min-width:255px; }
          .am-card:hover, .am-card.active { transform:translateZ(34px) translateY(-3px); box-shadow:0 14px 0 -2px color-mix(in srgb, var(--am-col) 55%, #05070c), 0 22px 38px rgba(0,0,0,.8), 0 0 26px color-mix(in srgb, var(--am-col) 48%, transparent); }
          .am-ico { width:42px; height:42px; border-radius:11px; display:grid; place-items:center; font-size:20px; background:color-mix(in srgb, var(--am-col) 15%, transparent); color:var(--am-col); flex:0 0 auto; }
          .am-num { width:24px; height:24px; border-radius:50%; border:1.8px solid var(--am-col); color:var(--am-col); display:inline-grid; place-items:center; font:700 11px var(--mono); flex:0 0 auto; background:color-mix(in srgb, var(--am-col) 16%, transparent); }
          .am-hub { width:232px; height:232px; margin:0 auto; border-radius:50%; background:radial-gradient(circle at 38% 32%, #13253d, #060a12 75%); border:2.2px solid rgba(96,218,255,.72); box-shadow:0 14px 0 -2px #0b1c2e, 0 0 42px rgba(56,200,255,.28), inset 0 0 28px rgba(56,200,255,.18); display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; padding:18px; transform:translateZ(36px); cursor:pointer; transition:transform .22s; }
          .am-hub:hover, .am-hub.active { transform:translateZ(52px) scale(1.04); }
          #mem-popup-host { display:none; margin:12px 0; }
          .mp-popup { border-radius:15px; padding:16px; background:linear-gradient(145deg, rgba(12,15,24,.98), rgba(6,8,14,.99)); border:1.6px solid var(--mp-accent, #38bdf8); box-shadow:0 0 28px color-mix(in srgb, var(--mp-accent, #38bdf8) 28%, transparent); }
          .mp-pop-bar { display:flex; align-items:center; justify-content:space-between; gap:10px; margin-bottom:10px; }
          .am-distinction { border:1px dashed rgba(255,255,255,.2); border-radius:14px; padding:14px; background:rgba(8,10,16,.75); margin-top:12px; }
          .am-dist-grid { display:grid; grid-template-columns:repeat(3, 1fr); gap:12px; margin-top:10px; }
          .am-dist-card { border-radius:11px; padding:12px 14px; background:rgba(4,6,10,.8); border:1px solid var(--dc); cursor:pointer; transition:transform .18s; }
          .am-dist-card:hover { transform:translateY(-2px); }
          @media (max-width:960px) { #mem-3d-rig { grid-template-columns:1fr; } .am-col.left,.am-col.right { transform:none; } .am-bottom-row { flex-direction:column; align-items:stretch; } .am-dist-grid { grid-template-columns:1fr; } }
        </style>

        <div id="mem-stage">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;font:700 10px var(--mono);color:#9cc8e8">
            <span>● 3D INTERACTIVE ANATOMY · 10 NUMBERED SECTORS · <span id="mem-count">0 SAVED</span></span>
            <span style="opacity:.7">DRAG BOARD TO ROTATE IN 3D</span>
          </div>

          <div id="mem-3d-rig">
            <div class="am-col left" id="am-col-left"></div>
            <div class="am-hub" data-am-id="hub" id="am-hub-node">
              <div style="font-size:38px;line-height:1;margin-bottom:8px">🧠</div>
              <div style="font:800 21px/1.15 var(--sans);color:#fff;margin-bottom:6px">AI Agent<br>Memory</div>
              <div style="font:11.5px/1.38 var(--sans);color:#9fb0c8">Unified memory fabric that powers reasoning, continuity, and action.</div>
            </div>
            <div class="am-col right" id="am-col-right"></div>
            <div class="am-bottom-row" id="am-row-bottom"></div>
          </div>
        </div>

        <!-- Floating Glass Pop-up Window Host -->
        <div id="mem-popup-host"></div>

        <!-- Core Distinction (STATE · MEMORY · HISTORY) -->
        <div class="am-distinction">
          <div style="text-align:center;font:700 12px var(--mono);color:#dce6f5;letter-spacing:.06em">── Core Distinction ──</div>
          <div class="am-dist-grid">
            <div class="am-dist-card" data-am-id="1" style="--dc:#38bdf866">
              <div style="font:700 13px var(--mono);color:#38bdf8;margin-bottom:4px">🕒 STATE</div>
              <div style="font:12px var(--sans);color:#b8c4d8">What is true now</div>
            </div>
            <div class="am-dist-card" data-am-id="5" style="--dc:#a855f766">
              <div style="font:700 13px var(--mono);color:#a855f7;margin-bottom:4px">🧠 MEMORY</div>
              <div style="font:12px var(--sans);color:#b8c4d8">What should remain useful later</div>
            </div>
            <div class="am-dist-card" data-am-id="2" style="--dc:#22d3ee66">
              <div style="font:700 13px var(--mono);color:#22d3ee;margin-bottom:4px">💬 HISTORY</div>
              <div style="font:12px var(--sans);color:#b8c4d8">What happened before</div>
            </div>
          </div>
        </div>

        <!-- Quote Banner -->
        <div style="margin-top:12px;padding:12px 18px;border-radius:12px;background:rgba(8,10,16,.85);border:1px solid rgba(255,255,255,.12);text-align:center;font:italic 500 13.5px var(--sans);color:#dce4f0">
          <span style="color:#38bdf8;font-size:18px;font-weight:700">“</span>
          An agent does not need to remember everything. It needs <b style="color:#58b8ff">the right state</b> for the next decision.
          <span style="color:#38bdf8;font-size:18px;font-weight:700">”</span>
        </div>
      </div>
    `;
    appRoot.appendChild(secMem);

    const secAg = document.createElement('section');
    secAg.className = 'view';
    secAg.id = 'view-antigravity';
    secAg.innerHTML = `
      <div class="secondary">
        <div class="secondaryhead">
          <div>
            <h1>Antigravity Remote Control</h1>
            <p>Two-way live bridge to Google Antigravity Desktop on MacBook Pro — dispatch autonomous tasks, inspect transcripts &amp; manage sessions.</p>
          </div>
          <div class="head-actions">
            <button class="btn" id="ag-open-mac">🪟 Open Antigravity on Mac</button>
            <button class="btn" id="ag-refresh">Refresh</button>
            <button class="btn primary" id="ag-back-home">← Back to Workspace</button>
          </div>
        </div>

        <div class="panel section" style="padding:16px">
          <div class="paneltitle" style="padding:0 0 12px 0">
            <span>🌌 DISPATCH REMOTE COMMAND TO ANTIGRAVITY</span>
            <small id="ag-conn-badge" style="color:#38dcff">CHECKING...</small>
          </div>
          <div style="display:grid;grid-template-columns:1fr 140px auto auto;gap:8px;align-items:center;margin-top:8px">
            <input id="ag-prompt-input" class="searchbox" placeholder="Command Antigravity (e.g., Run tests, inspect repo, fix bug...)">
            <select id="ag-model-select" class="searchbox">
              <option value="flash">⚡ FLASH</option>
              <option value="pro">🧠 PRO</option>
              <option value="flash_lite">🪶 FLASH LITE</option>
            </select>
            <button class="btn" id="ag-run-bg">🚀 Background</button>
            <button class="btn primary" id="ag-run-wait">▶ Run &amp; Reply</button>
          </div>
          <div id="ag-out-box" style="display:none;margin-top:12px;background:#0a0f18;border:1px solid #2b4a68;border-radius:10px;padding:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
              <b style="font:700 10.5px var(--mono);color:#52e4ff">📡 ANTIGRAVITY OUTPUT</b>
              <button type="button" id="ag-out-close" style="width:24px;height:24px;border:1px solid #35415c;border-radius:6px;background:#101930;color:#fff;font:700 14px var(--mono);cursor:pointer">×</button>
            </div>
            <pre id="ag-out-pre" style="margin:0;font:11.5px/1.55 var(--mono);color:#e4f2ff;white-space:pre-wrap;max-height:300px;overflow:auto"></pre>
          </div>
        </div>

        <div class="panel section" style="padding:16px">
          <div class="paneltitle" style="padding:0 0 12px 0">
            <span>🗂️ ACTIVE &amp; RECENT ANTIGRAVITY SESSIONS</span>
            <small id="ag-sess-count">0 SESSIONS</small>
          </div>
          <div id="ag-sess-list" style="display:flex;flex-direction:column;gap:10px;margin-top:10px"></div>
        </div>
      </div>
    `;
    appRoot.appendChild(secAg);
  }

  function switchCustomView(viewName) {
    if ((viewName === 'automations' || viewName === 'connectors' || viewName === 'memory' || viewName === 'antigravity') && !currentIsAdmin) {
      showToast('This section is restricted to Administrators.');
      viewName = 'home';
    }
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + viewName));
    document.querySelectorAll('#nav button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    document.querySelectorAll('#overflowMenu button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    overflowMenu?.classList.remove('open');
    document.getElementById('menuToggle')?.setAttribute('aria-expanded', 'false');
    refreshTailscaleUI();
    if (viewName === 'connectors') refreshConnectorsUI();
    if (viewName === 'memory') refreshMemoryUI();
    if (viewName === 'antigravity') refreshAntigravityUI();
  }

  function installHamburgerChannels() {
    if (!overflowMenu) return;
    overflowMenu.innerHTML = `
      <button type="button" data-view="tailscale">🌐 Tailscale Connection</button>
      <button type="button" data-view="users">👥 User Management</button>
      ${currentIsAdmin ? '<button type="button" data-view="connectors" id="menu-connectors-btn">🔌 Connectors &amp; Approvals</button>' : ''}
      ${currentIsAdmin ? '<button type="button" data-view="memory" id="menu-memory-btn">🧠 Long-Term Memory</button>' : ''}
    `;
    window.__mountEnterpriseMenuItems?.();
  }
  installHamburgerChannels();

  overflowMenu?.addEventListener('click', e => {
    const btn = e.target.closest('button[data-view]');
    if (!btn) return;
    const v = btn.dataset.view;
    if (v === 'tailscale' || v === 'users' || v === 'connectors' || v === 'memory' || v === 'antigravity') {
      e.stopImmediatePropagation();
      e.preventDefault();
      switchCustomView(v);
    }
  }, true);

  document.getElementById('usr-go-tailscale')?.addEventListener('click', () => switchCustomView('tailscale'));
  document.getElementById('conn-back-home')?.addEventListener('click', () => switchCustomView('home'));
  document.getElementById('conn-refresh')?.addEventListener('click', () => refreshConnectorsUI());
  document.getElementById('mem-back-home')?.addEventListener('click', () => switchCustomView('home'));
  document.getElementById('mem-refresh')?.addEventListener('click', () => refreshMemoryUI());
  document.getElementById('ag-back-home')?.addEventListener('click', () => switchCustomView('home'));
  document.getElementById('ag-refresh')?.addEventListener('click', () => refreshAntigravityUI());
  document.getElementById('ag-out-close')?.addEventListener('click', () => {
    const b = document.getElementById('ag-out-box'); if (b) b.style.display = 'none';
  });
  document.getElementById('ag-open-mac')?.addEventListener('click', async () => {
    await fetch('/api/v1/antigravity/action', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ action: 'open_app', params: {}, caller_device_id: activeCallerId })
    });
    showToast('Opened Antigravity on MacBook Pro');
  });

  async function sendAgDispatch(wait) {
    const inp = document.getElementById('ag-prompt-input');
    const model = document.getElementById('ag-model-select')?.value || 'flash';
    const prompt = inp?.value?.trim() || '';
    if (!prompt) { showToast('Enter a command for Antigravity first'); return; }
    if (inp) inp.value = '';
    const box = document.getElementById('ag-out-box');
    const pre = document.getElementById('ag-out-pre');
    if (box) box.style.display = 'block';
    if (pre) pre.textContent = wait ? 'Dispatching to Antigravity and waiting for agent completion...' : 'Launching background Antigravity session...';
    const r = await fetch('/api/v1/antigravity/action', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ action: 'dispatch', params: { prompt, model, wait, bring_to_front: !wait }, caller_device_id: activeCallerId })
    });
    const d = await r.json();
    if (pre) pre.textContent = r.ok ? (d.output || 'Completed.') : `Error: ${d.error || r.status}`;
    refreshAntigravityUI();
  }
  document.getElementById('ag-run-wait')?.addEventListener('click', () => sendAgDispatch(true));
  document.getElementById('ag-run-bg')?.addEventListener('click', () => sendAgDispatch(false));

  async function refreshAntigravityUI() {
    if (!currentIsAdmin) return;
    try {
      const r = await fetch(`/api/v1/antigravity/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      const badge = document.getElementById('ag-conn-badge');
      if (badge) {
        badge.textContent = d.connected ? `CONNECTED · ${d.ls_address} · ${d.running_count || 0} RUNNING` : 'OFFLINE';
        badge.style.color = d.connected ? '#52e4ff' : '#f49a38';
      }
      const cnt = document.getElementById('ag-sess-count');
      const convs = d.conversations || [];
      if (cnt) cnt.textContent = `${convs.length} SESSIONS`;
      const list = document.getElementById('ag-sess-list');
      if (!list) return;
      if (!convs.length) {
        list.innerHTML = `<div style="color:#8899b8;font:11px var(--mono);padding:8px">${esc(d.error || 'No Antigravity sessions found.')}</div>`;
        return;
      }
      list.innerHTML = convs.map(c => {
        const run = c.run_state === 'RUN_STATE_RUNNING';
        return `
          <div style="border:1px solid ${run ? '#f49a38' : '#2d2722'};background:#12100d;border-radius:10px;padding:12px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
            <div style="min-width:220px;flex:1">
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">
                <span style="width:8px;height:8px;border-radius:50%;background:${run ? '#f49a38' : '#4ade80'}"></span>
                <b style="font:600 13px var(--sans);color:#fff">${esc(c.title)}</b>
                <span class="badge">${run ? 'RUNNING' : 'IDLE'}</span>
              </div>
              ${c.summary && c.summary !== c.title ? `<div style="font:11.5px var(--sans);color:#9ea8b8">${esc(c.summary)}</div>` : ''}
            </div>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn" data-ag-read="${esc(c.id)}" style="color:#52e4ff">📖 Read Output</button>
              <button type="button" class="btn" data-ag-archive="${esc(c.id)}">Archive</button>
            </div>
          </div>
        `;
      }).join('');
      list.querySelectorAll('[data-ag-read]').forEach(btn => {
        btn.addEventListener('click', async () => {
          const box = document.getElementById('ag-out-box');
          const pre = document.getElementById('ag-out-pre');
          if (box) box.style.display = 'block';
          if (pre) pre.textContent = 'Reading transcript...';
          const res = await fetch('/api/v1/antigravity/action', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ action: 'read_output', params: { conversation_id: btn.dataset.agRead }, caller_device_id: activeCallerId })
          });
          const out = await res.json();
          if (pre) pre.textContent = res.ok ? out.output : (out.error || 'Failed');
        });
      });
      list.querySelectorAll('[data-ag-archive]').forEach(btn => {
        btn.addEventListener('click', async () => {
          await fetch('/api/v1/antigravity/action', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ action: 'archive', params: { conversation_id: btn.dataset.agArchive }, caller_device_id: activeCallerId })
          });
          refreshAntigravityUI();
        });
      });
    } catch {}
  }

  let cachedMemories = [];
  let activeMemoryNode = null;
  const MP_META = {
    hub: { num: 'CORE', ico: '🧠', title: 'AI Agent Memory', desc: 'Unified memory fabric that powers reasoning, continuity, and action.', accent: '#60dbff', cat: 'fact', filter: a => a },
    '1': { num: '1', ico: '📈', title: 'Current Task State', desc: 'What is true now', accent: '#38bdf8', cat: 'task_state', filter: a => { const x = a.filter(m => m.category === 'task_state'); return x.length ? x : a; } },
    '2': { num: '2', ico: '💬', title: 'Conversation History', desc: 'Recent turns and actions', accent: '#6366f1', cat: 'history', filter: a => { const x = a.filter(m => m.category === 'history'); return x.length ? x : a; } },
    '3': { num: '3', ico: '📋', title: 'Working Memory', desc: 'Temporary task notes', accent: '#06b6d4', cat: 'working', filter: a => { const x = a.filter(m => m.category === 'working'); return x.length ? x : a; } },
    '4': { num: '4', ico: '💚', title: 'User & Project Preferences', desc: 'Stable soft constraints', accent: '#94e83a', cat: 'preference', filter: a => a.filter(m => ['preference','profile'].includes((m.category || '').toLowerCase())) },
    '5': { num: '5', ico: '🗄️', title: 'Long-Term Memory', desc: 'Useful across sessions', accent: '#a855f7', cat: 'fact', filter: a => a },
    '6': { num: '6', ico: '🔎', title: 'Retrieved Knowledge', desc: 'Loaded when relevant', accent: '#ec4899', cat: 'profile', filter: a => a.filter(m => ['profile','fact'].includes((m.category || '').toLowerCase())) },
    '7': { num: '7', ico: '🌐', title: 'Tool / Environment State', desc: 'External live state', accent: '#f59e0b', cat: 'environment', filter: a => { const x = a.filter(m => m.category === 'environment'); return x.length ? x : a; } },
    '8': { num: '8', ico: '🔖', title: 'Checkpoints', desc: 'Resume long workflows', accent: '#14b8a6', cat: 'project', filter: a => a.filter(m => (m.category || '').toLowerCase() === 'project') },
    '9': { num: '9', ico: '📑', title: 'Summaries / Compaction', desc: 'Shrink old context', accent: '#22c55e', cat: 'summary', filter: a => { const x = a.filter(m => m.category === 'summary'); return x.length ? x : a; } },
    '10':{ num: '10',ico: '🛡️', title: 'Memory Policy', desc: 'Read · Write · Update · Forget · Verify', accent: '#f43f5e', cat: 'policy', filter: a => a }
  };

  function renderMemoryPopup() {
    const host = document.getElementById('mem-popup-host');
    if (!host) return;
    document.querySelectorAll('#view-memory [data-am-id]').forEach(el => {
      el.classList.toggle('active', el.dataset.amId === activeMemoryNode);
    });
    if (!activeMemoryNode || !MP_META[activeMemoryNode]) {
      host.style.display = 'none';
      host.innerHTML = '';
      return;
    }
    const meta = MP_META[activeMemoryNode];
    const items = meta.filter(cachedMemories);
    host.style.display = 'block';
    host.innerHTML = `
      <div class="mp-popup" style="--mp-accent:${meta.accent}">
        <div class="mp-pop-bar">
          <div style="display:flex;align-items:center;gap:10px">
            <span style="background:${meta.accent};color:#000;border-radius:99px;padding:2px 9px;font:800 11px var(--mono)">#${meta.num}</span>
            <b style="font:700 13px var(--mono);color:${meta.accent}">${meta.title.toUpperCase()} (${items.length})</b>
          </div>
          <button type="button" id="mp-close-pop" style="width:26px;height:26px;border-radius:7px;border:1px solid #35415c;background:#101930;color:#fff;font:700 15px var(--mono);cursor:pointer">×</button>
        </div>
        <div style="font:12.5px var(--sans);color:#c2cede;margin-bottom:10px">${meta.desc}</div>
        <div style="display:flex;gap:8px;margin-bottom:12px">
          <input id="mp-pop-input" class="searchbox" style="flex:1" placeholder="Add entry to #${meta.num} ${meta.title}...">
          <button type="button" class="btn primary" id="mp-pop-add" style="background:${meta.accent};color:#000;border-color:${meta.accent}">＋ Save</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${!items.length ? '<div style="color:#8899b8;font:11px var(--mono);padding:8px">No stored entries yet. Add one above — synced across all 6 AI Agents.</div>' : items.map(m => `
            <div style="border:1px solid color-mix(in srgb, ${meta.accent} 38%, transparent);background:rgba(4,9,22,.75);border-radius:10px;padding:10px 12px;display:flex;justify-content:space-between;align-items:flex-start;gap:10px">
              <div>
                <div style="display:flex;gap:7px;align-items:center;margin-bottom:4px">
                  <span style="background:${meta.accent};color:#000;border-radius:9px;padding:1px 7px;font:700 9.5px var(--mono)">${esc((m.category || 'fact').toUpperCase())}</span>
                  ${m.pinned ? `<span style="font:700 9.5px var(--mono);color:${meta.accent}">📌 PINNED</span>` : ''}
                </div>
                <div style="font:12.5px/1.45 var(--sans);color:#eef4ff">${esc(m.content)}</div>
              </div>
              <button type="button" data-del-mem="${esc(m.id)}" style="width:24px;height:24px;border:1px solid #4a2624;border-radius:6px;background:#261312;color:#ff8f87;font:700 14px var(--mono);cursor:pointer">×</button>
            </div>
          `).join('')}
        </div>
      </div>
    `;

    document.getElementById('mp-close-pop')?.addEventListener('click', () => {
      activeMemoryNode = null;
      renderMemoryPopup();
    });
    document.getElementById('mp-pop-add')?.addEventListener('click', async () => {
      const inp = document.getElementById('mp-pop-input');
      const content = inp?.value?.trim() || '';
      if (!content) return;
      const r = await fetch('/api/v1/memory', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ content, category: meta.cat, pinned: true, caller_device_id: activeCallerId })
      });
      if (r.ok) { showToast('Memory saved across all 6 AI Agents'); refreshMemoryUI(); }
    });
    host.querySelectorAll('[data-del-mem]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const res = await fetch(`/api/v1/memory/${encodeURIComponent(btn.dataset.delMem)}?caller_device_id=${encodeURIComponent(activeCallerId)}`, { method: 'DELETE' });
        if (res.ok) { showToast('Memory deleted'); refreshMemoryUI(); }
      });
    });
  }

  // Populate 10 Numbered & Uniquely Colored 3D Cards + Interactive 3D Perspective Drag
  (function initAnatomy3DBoard() {
    const mkCard = id => {
      const m = MP_META[id];
      return `
        <div class="am-card" data-am-id="${id}" style="--am-col:${m.accent}">
          <div class="am-ico">${m.ico}</div>
          <div style="min-width:0;flex:1">
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:3px">
              <span class="am-num">${m.num}</span>
              <b style="font:700 14px/1.2 var(--sans);color:#fff">${m.title}</b>
            </div>
            <div style="font:12px var(--sans);color:${m.accent};padding-left:32px">${m.desc}</div>
          </div>
        </div>
      `;
    };
    const left = document.getElementById('am-col-left');
    const right = document.getElementById('am-col-right');
    const bottom = document.getElementById('am-row-bottom');
    if (left) left.innerHTML = ['1','2','3','4'].map(mkCard).join('');
    if (right) right.innerHTML = ['5','6','7','8'].map(mkCard).join('');
    if (bottom) bottom.innerHTML = ['9','10'].map(mkCard).join('');

    const stage = document.getElementById('mem-stage');
    const rig = document.getElementById('mem-3d-rig');
    let rx = 4, ry = -5, dragging = false, lx = 0, ly = 0, moved = false;
    if (rig) rig.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`;

    stage?.addEventListener('pointerdown', e => {
      dragging = true; moved = false; lx = e.clientX; ly = e.clientY;
    });
    window.addEventListener('pointerup', () => { dragging = false; });
    window.addEventListener('pointermove', e => {
      if (!dragging || !rig) return;
      const dx = e.clientX - lx, dy = e.clientY - ly;
      if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
      lx = e.clientX; ly = e.clientY;
      ry = Math.max(-24, Math.min(24, ry + dx * 0.16));
      rx = Math.max(-18, Math.min(20, rx - dy * 0.14));
      rig.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`;
    });

    document.getElementById('view-memory')?.addEventListener('click', e => {
      if (moved) { moved = false; return; }
      const target = e.target.closest('[data-am-id]');
      if (!target) return;
      const id = target.dataset.amId;
      activeMemoryNode = activeMemoryNode === id ? null : id;
      renderMemoryPopup();
    });
  })();

  async function refreshMemoryUI() {
    if (!currentIsAdmin) return;
    try {
      const r = await fetch(`/api/v1/memory?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      cachedMemories = d.memories || [];
      const cnt = document.getElementById('mem-count');
      if (cnt) cnt.textContent = `${cachedMemories.length} SAVED`;
      renderMemoryPopup();
    } catch {}
  }

  async function refreshConnectorsUI() {
    if (!currentIsAdmin) return;
    try {
      const r = await fetch(`/api/v1/connectors/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      const menuBtn = document.getElementById('menu-connectors-btn');
      if (menuBtn) {
        menuBtn.innerHTML = d.pending_count > 0
          ? `🔌 Connectors &amp; Approvals <span style="background:#f49a38;color:#000;border-radius:9px;padding:1px 6px;font-size:10px;font-weight:700;margin-left:4px">${d.pending_count}</span>`
          : '🔌 Connectors &amp; Approvals';
      }
      const badge = document.getElementById('conn-google-badge');
      const desc = document.getElementById('conn-google-desc');
      if (badge) {
        badge.textContent = d.google_connected ? `CONNECTED · ${d.google_email || 'Google Account'}` : (d.google_configured ? 'CONFIGURED · SIGN IN REQUIRED' : 'NOT CONNECTED');
        badge.style.color = d.google_connected ? '#b6e878' : '#f49a38';
      }
      if (desc && d.google_connected) {
        desc.innerHTML = `Connected as <b>${esc(d.google_email || 'Google Workspace')}</b>. Read actions run immediately; sending emails &amp; creating events require approval on iPhone or Web.`;
      }
      const pCount = document.getElementById('conn-pending-count');
      if (pCount) pCount.textContent = `${d.pending_count} PENDING`;
      const listEl = document.getElementById('conn-approvals-list');
      if (listEl) {
        if (!d.approvals || !d.approvals.length) {
          listEl.innerHTML = '<div style="color:#888;font:11px var(--mono);padding:10px">No pending or recent approval drafts.</div>';
        } else {
          listEl.innerHTML = d.approvals.map(a => `
            <div style="border:1px solid ${a.status === 'pending' ? '#f49a38' : '#2d2722'};background:#12100d;border-radius:10px;padding:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
                <b style="font:600 12px var(--mono);color:${a.status === 'pending' ? '#f49a38' : '#b6e878'}">${esc(a.connector.toUpperCase())} · ${esc(a.title)}</b>
                <span class="badge">${esc(a.status.toUpperCase())}</span>
              </div>
              <pre style="margin:0 0 8px;font:11px/1.45 var(--mono);color:#ddd;white-space:pre-wrap">${esc(a.summary)}</pre>
              ${a.result ? `<div style="font:11px var(--mono);color:#b6e878;margin-bottom:6px">${esc(a.result)}</div>` : ''}
              ${a.status === 'pending' ? `
                <div style="display:flex;gap:8px">
                  <button class="btn primary" data-approve-id="${esc(a.id)}">✅ Approve &amp; Execute</button>
                  <button class="btn" style="color:#ff8f87" data-reject-id="${esc(a.id)}">❌ Reject</button>
                </div>` : ''}
            </div>
          `).join('');
          listEl.querySelectorAll('[data-approve-id]').forEach(btn => {
            btn.addEventListener('click', async () => {
              const res = await fetch(`/api/v1/approvals/${encodeURIComponent(btn.dataset.approveId)}/approve`, {
                method: 'POST', headers: { 'content-type': 'application/json' },
                body: JSON.stringify({ caller_device_id: activeCallerId })
              });
              const out = await res.json();
              showToast(res.ok ? (out.result || 'Approved & executed') : (out.error || 'Approval failed'));
              refreshConnectorsUI();
            });
          });
          listEl.querySelectorAll('[data-reject-id]').forEach(btn => {
            btn.addEventListener('click', async () => {
              const res = await fetch(`/api/v1/approvals/${encodeURIComponent(btn.dataset.rejectId)}/reject`, {
                method: 'POST', headers: { 'content-type': 'application/json' },
                body: JSON.stringify({ caller_device_id: activeCallerId })
              });
              showToast(res.ok ? 'Draft rejected' : 'Could not reject');
              refreshConnectorsUI();
            });
          });
        }
      }
    } catch {}
  }

  document.getElementById('conn-save-oauth')?.addEventListener('click', async () => {
    const cid = document.getElementById('conn-client-id')?.value?.trim();
    const csec = document.getElementById('conn-client-secret')?.value?.trim();
    if (!cid || !csec) { showToast('Enter both Google Client ID and Client Secret'); return; }
    const r = await fetch('/api/v1/connectors/google/config', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ client_id: cid, client_secret: csec, caller_device_id: activeCallerId })
    });
    const d = await r.json();
    if (r.ok && d.auth_url) {
      showToast('Saved OAuth config — opening Google sign-in...');
      window.open(d.auth_url, '_blank');
      refreshConnectorsUI();
    } else showToast(d.error || 'Failed to save Google config');
  });

  document.getElementById('conn-open-oauth')?.addEventListener('click', async () => {
    const r = await fetch(`/api/v1/connectors/google/auth-url?caller_device_id=${encodeURIComponent(activeCallerId)}`);
    const d = await r.json();
    if (r.ok && d.auth_url) window.open(d.auth_url, '_blank');
    else showToast(d.error || 'Configure Google Client ID & Secret first');
  });

  document.getElementById('conn-disconnect-google')?.addEventListener('click', async () => {
    await fetch(`/api/v1/connectors/google/disconnect?caller_device_id=${encodeURIComponent(activeCallerId)}`, { method: 'POST' });
    showToast('Disconnected Google Workspace');
    refreshConnectorsUI();
  });

  document.getElementById('conn-read-close')?.addEventListener('click', () => {
    const box = document.getElementById('conn-read-box');
    const outEl = document.getElementById('conn-read-output');
    if (box) box.style.display = 'none';
    if (outEl) outEl.textContent = '';
  });

  const runRead = async (connector, extra = {}) => {
    const box = document.getElementById('conn-read-box');
    const titleEl = document.getElementById('conn-read-title');
    const outEl = document.getElementById('conn-read-output');
    if (box) box.style.display = 'block';
    if (titleEl) titleEl.textContent = `${connector.toUpperCase()} · READ RESULT`;
    if (outEl) outEl.textContent = `Reading ${connector}...`;
    const r = await fetch('/api/v1/connectors/read', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ connector, caller_device_id: activeCallerId, ...extra })
    });
    const d = await r.json();
    if (outEl) outEl.textContent = r.ok ? d.output : `Error: ${d.error || r.status}`;
  };
  document.getElementById('conn-read-gmail')?.addEventListener('click', () => runRead('gmail', { query: 'is:unread' }));
  document.getElementById('conn-read-gcal')?.addEventListener('click', () => runRead('gcal', { days: 7 }));
  document.getElementById('conn-read-url')?.addEventListener('click', () => {
    const url = document.getElementById('conn-url-input')?.value?.trim() || 'https://news.ycombinator.com';
    runRead('browser', { url });
  });

  document.getElementById('conn-draft-mail')?.addEventListener('click', async () => {
    const to = document.getElementById('conn-mail-to')?.value?.trim() || '';
    const subject = document.getElementById('conn-mail-sub')?.value?.trim() || 'Message from AI Workroom';
    const body = document.getElementById('conn-mail-body')?.value?.trim() || '';
    const r = await fetch('/api/v1/connectors/draft', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ connector: 'gmail', action: 'send_email', payload: { to, subject, body }, caller_device_id: activeCallerId })
    });
    const d = await r.json();
    showToast(r.ok ? 'Email draft added to Approval Queue!' : (d.error || 'Failed'));
    refreshConnectorsUI();
  });

  document.getElementById('conn-draft-cal')?.addEventListener('click', async () => {
    const summary = document.getElementById('conn-cal-title')?.value?.trim() || 'Meeting';
    const start = document.getElementById('conn-cal-start')?.value?.trim() || '';
    const location = document.getElementById('conn-cal-loc')?.value?.trim() || '';
    const r = await fetch('/api/v1/connectors/draft', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ connector: 'gcal', action: 'create_event', payload: { summary, start, location }, caller_device_id: activeCallerId })
    });
    const d = await r.json();
    showToast(r.ok ? 'Calendar draft added to Approval Queue!' : (d.error || 'Failed'));
    refreshConnectorsUI();
  });

  function applyAdminRoleUI(isAdmin) {
    currentIsAdmin = !!isAdmin;
    document.body.classList.toggle('non-admin-user', !currentIsAdmin);
    document.body.classList.toggle('is-admin-user', currentIsAdmin);
    installHamburgerChannels();
    syncRoleBasedUI();
    if (currentIsAdmin) refreshConnectorsUI();
    if (!currentIsAdmin && (document.getElementById('view-automations')?.classList.contains('active') || document.getElementById('view-connectors')?.classList.contains('active') || document.getElementById('view-memory')?.classList.contains('active'))) {
      switchCustomView('home');
    }
  }

  function deviceStatusBadge(dev) {
    if (dev.blocked) {
      return '<span class="ts-badge offline">🔒 SUSPENDED</span>';
    }
    if (dev.online) {
      return '<span class="ts-badge online">● ACTIVE</span>';
    }
    return '<span class="ts-badge offline">○ INACTIVE</span>';
  }

  async function refreshTailscaleUI(noticeText = null, isWarn = false) {
    try {
      const r = await fetch(`/api/v1/tailscale/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();

      const callerSel = document.getElementById('ts-caller-select');
      if (callerSel) {
        callerSel.innerHTML = (d.devices || []).map(dev =>
          `<option value="${esc(dev.id)}" ${dev.id === activeCallerId ? 'selected' : ''}>${esc(dev.display_name)} (${dev.is_admin ? 'ADMIN · Full Access' : 'USER · Restricted UI'})</option>`
        ).join('');
      }

      const isAdmin = !!d.caller?.is_admin;
      applyAdminRoleUI(isAdmin);

      const stState = document.getElementById('ts-st-state');
      if (stState) stState.textContent = d.running ? 'CONNECTED' : 'STOPPED';
      const stCli = document.getElementById('ts-st-cli');
      if (stCli) stCli.textContent = d.cli_available ? `Backend: ${d.backend_state}` : 'Tailscale CLI not installed';
      const stIp = document.getElementById('ts-st-ip');
      if (stIp) stIp.textContent = d.workroom_tailscale_url || d.tailscale_ip || d.lan_ip || '127.0.0.1';
      const stLan = document.getElementById('ts-st-lan');
      if (stLan) stLan.textContent = `Tailscale IP: ${d.tailscale_ip || '--'} · LAN: ${d.lan_ip}`;
      const stOnline = document.getElementById('ts-st-online');
      if (stOnline) stOnline.textContent = `${d.online_count} / ${(d.devices || []).length}`;
      const stRole = document.getElementById('ts-st-role');
      if (stRole) stRole.textContent = isAdmin ? 'ADMINISTRATOR' : 'MEMBER';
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
          desc.innerHTML = `Device <b>${esc(d.caller.display_name)}</b> is an <b>Administrator</b> (100% original host settings enabled). You may manually turn Tailscale ON or OFF. Shareable Tailscale URL: <b>${esc(d.workroom_tailscale_url || 'http://100.64.0.10:4173')}</b>`;
        } else {
          desc.innerHTML = `<span style="color:#f2ada8">🔒 Previewing as regular user (<b>${esc(d.caller.display_name)}</b>): Tailscale toggle is locked, Automations are hidden, and only Gemini & Local AI + Chat History are enabled. (Select <b>MacBook Pro M4 Pro</b> at top-right to return to Administrator mode).</span>`;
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
            <td><b>${esc(dev.display_name)}</b> ${dev.is_self ? '<span class="ts-badge admin">This Host</span>' : ''}</td>
            <td>${esc(dev.device_model)} · ${esc(dev.os)}</td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc((dev.ips || []).join(', '))}${dev.dns_name ? '<br><small style="color:#a49d95">' + esc(dev.dns_name) + '</small>' : ''}</td>
            <td>${deviceStatusBadge(dev)}</td>
            <td>
              <span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ ADMINISTRATOR (Full Access + Tailscale Toggle)' : 'MEMBER (Gemini + Local AI + Chat History)'}</span>
            </td>
          </tr>
        `).join('');
      }

      const usrLbl = document.getElementById('usr-count-label');
      if (usrLbl) usrLbl.textContent = `${(d.devices || []).length} DEVICES · ${d.online_count} ACTIVE`;
      const usrTb = document.querySelector('#usr-table tbody');
      if (usrTb) {
        usrTb.innerHTML = (d.devices || []).map(dev => `
          <tr>
            <td><b>${esc(dev.display_name)}</b></td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc(dev.id)}</td>
            <td>${esc(dev.device_model)}</td>
            <td><span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ ADMINISTRATOR' : 'MEMBER'}</span></td>
            <td>${dev.is_admin ? '<span style="color:#cbe89e;font-weight:600">✔ Full Original Access + Tailscale Toggle</span>' : '<span style="color:#a49d95">Restricted: Gemini & Local AI + History (No Automations)</span>'}</td>
            <td>${deviceStatusBadge(dev)}</td>
            <td>
              ${dev.is_admin
                ? '<span style="color:#9da88d;font-size:11px">Permanent Admin</span>'
                : `<button class="ts-btn" data-toggle-block="${esc(dev.id)}" data-blocked="${dev.blocked}" ${!isAdmin ? 'disabled' : ''}>${dev.blocked ? 'Unblock' : 'Suspend'}</button>
                   <button class="ts-btn danger" data-del-usr="${esc(dev.id)}" ${!isAdmin ? 'disabled' : ''}>Delete</button>`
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
            if (!res.ok) return alert(data.error || 'Could not update user');
            refreshTailscaleUI();
          };
        });

        usrTb.querySelectorAll('[data-del-usr]').forEach(b => {
          b.onclick = async () => {
            const id = b.dataset.delUsr;
            if (!confirm(`Delete user '${id}' from directory?`)) return;
            const res = await fetch(`/api/v1/tailscale/users/${encodeURIComponent(id)}?caller_device_id=${encodeURIComponent(activeCallerId)}`, {
              method: 'DELETE',
            });
            const data = await res.json();
            if (!res.ok) return alert(data.error || 'Could not delete user');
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

  document.getElementById('ts-refresh-btn')?.addEventListener('click', () => refreshTailscaleUI('Refreshed Tailscale status.'));

  async function handleToggle(enabled) {
    try {
      const r = await fetch('/api/v1/tailscale/toggle', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ enabled, caller_device_id: activeCallerId }),
      });
      const d = await r.json();
      if (!r.ok) {
        refreshTailscaleUI(d.error || 'Permission denied', true);
        return;
      }
      refreshTailscaleUI(d.notice || `Tailscale turned ${enabled ? 'ON' : 'OFF'}.`);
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
    if (!id || !name) return alert('Please enter both Device ID and User Name.');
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
    if (!r.ok) return alert(d.error || 'Failed to save user');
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
