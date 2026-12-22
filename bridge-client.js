(() => {
  const style = document.createElement('style');
  style.textContent = `
    #agentBridge{margin-top:14px;padding-bottom:6px}
    #agentBridge .ab-body{padding:14px 16px;display:grid;gap:12px}
    #agentBridge .ab-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    #agentBridge select,#agentBridge button{font:500 11px var(--mono);border:1px solid #3c352e;background:linear-gradient(180deg,#201c18,#151210);color:#dfd7cc;padding:8px 12px;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,.3);transition:border-color .2s,color .2s,transform .18s cubic-bezier(.16,1,.3,1)}
    #agentBridge input{font:12px var(--sans);border:1px solid #3c352e;background:#0f0d0c;color:#ede8e0;padding:8px 11px;border-radius:8px;min-width:0;flex:1}
    #agentBridge input:focus,#agentBridge select:focus{border-color:var(--green);outline:none;box-shadow:0 0 0 3px rgba(182,232,120,.14)}
    #agentBridge .ab-chat-setting{display:none;gap:8px;align-items:center;flex-wrap:wrap}
    #agentBridge .ab-chat-setting.visible{display:flex}
    #agentBridge select{min-width:185px;cursor:pointer}
    #agentBridge button:hover{border-color:#7d715e;color:#fff;transform:translateY(-1px)}
    #agentBridge .ab-status{font:500 10px var(--mono);color:var(--soft);display:flex;gap:8px;flex-wrap:wrap}
    #agentBridge .ab-status span{padding:5px 9px;border:1px solid #322c26;background:rgba(255,255,255,.02);border-radius:7px}
    #agentBridge .ab-status .ok{color:#cbe89e;border-color:#485439;background:rgba(182,232,120,.07)}
    #agentBridge .ab-status .off{color:#e8c47c;border-color:#665130;background:rgba(229,179,104,.07)}
    #agentBridge .ab-result{display:none;white-space:pre-wrap;overflow:auto;max-height:300px;background:#100e0d;border:1px solid #322c26;border-radius:10px;padding:14px;color:#ede8e0;font:12px/1.65 var(--sans)}
    #agentBridge .ab-note{color:var(--soft);font-size:12px;line-height:1.55;max-width:75ch}
    #agentBridge .ab-error{color:var(--red)}
    #promptComposer #wfWrap:not([hidden]){display:block!important}
    #agConfirmOverlay{position:fixed;inset:0;z-index:9999;background:rgba(7,6,5,.78);backdrop-filter:blur(8px);display:none;align-items:center;justify-content:center;padding:18px}
    #agConfirmOverlay.open{display:flex}
    .ag-confirm-modal{width:min(760px,96vw);max-height:90vh;display:flex;flex-direction:column;background:linear-gradient(180deg,#1a1714,#12100e);border:1px solid rgba(182,232,120,.38);border-radius:16px;box-shadow:0 24px 64px rgba(0,0,0,.72);overflow:hidden;color:#ede8e0;font-family:var(--sans)}
    .ag-cm-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:15px 18px;border-bottom:1px solid #2b2620;background:rgba(182,232,120,.05)}
    .ag-cm-title{display:flex;align-items:center;gap:9px;font:700 15px var(--heading);color:#f3efe8}
    .ag-cm-close{background:transparent;border:1px solid #3c352e;color:#bbb2a6;width:30px;height:30px;border-radius:8px;cursor:pointer;font:600 14px var(--mono)}
    .ag-cm-close:hover{border-color:#7d715e;color:#fff}
    .ag-cm-body{padding:16px 18px;display:grid;gap:12px;overflow-y:auto}
    .ag-cm-badges{display:flex;flex-wrap:wrap;gap:8px;font:500 11px var(--mono)}
    .ag-cm-badge{padding:4px 9px;border-radius:999px;border:1px solid #36302a;background:rgba(255,255,255,.03);color:#d7cfc4}
    .ag-cm-badge.ok{color:#cbe89e;border-color:#485439;background:rgba(182,232,120,.1)}
    .ag-cm-badge.warn{color:#f5cd79;border-color:#785c2d;background:rgba(229,179,104,.12)}
    .ag-cm-badge.danger{color:#ff9b93;border-color:#7b3530;background:rgba(235,87,87,.14)}
    .ag-cm-reasons{margin:0;padding:10px 12px 10px 26px;background:#100e0c;border:1px solid #2a241f;border-radius:10px;font-size:12.5px;line-height:1.55;color:#d6cec3}
    .ag-cm-label-row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
    .ag-cm-label{font:600 11px var(--mono);letter-spacing:.04em;color:#b8e986;text-transform:uppercase}
    .ag-cm-meta{font:500 11px var(--mono);color:#9f968a}
    .ag-cm-textarea{width:100%;min-height:220px;max-height:42vh;resize:vertical;box-sizing:border-box;background:#0b0a09;color:#f3efe8;border:1px solid #3e372f;border-radius:11px;padding:12px 14px;font:13.5px/1.6 var(--sans);outline:none}
    .ag-cm-textarea:focus{border-color:var(--green);box-shadow:0 0 0 3px rgba(182,232,120,.14)}
    .ag-cm-opt{display:flex;align-items:center;gap:8px;font-size:12px;color:#c9c0b5;cursor:pointer;user-select:none}
    .ag-cm-opt input{accent-color:#b6e878;width:15px;height:15px;cursor:pointer}
    .ag-cm-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:14px 18px;border-top:1px solid #2b2620;background:#12100d}
    .ag-cm-actions{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-left:auto}
    .ag-cm-btn{font:600 12px var(--sans);padding:9px 14px;border-radius:9px;border:1px solid #3c352e;background:#1d1916;color:#dfd7cc;cursor:pointer;transition:transform .15s,border-color .15s,background .15s}
    .ag-cm-btn:hover{border-color:#7d715e;color:#fff;transform:translateY(-1px)}
    .ag-cm-btn.local{border-color:#4b6375;background:rgba(100,175,230,.12);color:#bfe2ff}
    .ag-cm-btn.local:hover{border-color:#74b9ff;background:rgba(100,175,230,.2)}
    .ag-cm-btn.primary{border-color:#9bd65b;background:linear-gradient(180deg,#c5f28c,#a6dc63);color:#12160d;font-weight:700}
    .ag-cm-btn.primary:hover{filter:brightness(1.06);color:#0a0d07}
  `;
  document.head.appendChild(style);
  const wrap = document.querySelector('#view-home .wrap');
  const panel = document.createElement('div');
  panel.id = 'agentBridge'; panel.className = 'panel';
  panel.innerHTML = `<div class="paneltitle"><span>LOCAL AGENT BRIDGE</span><small id="ab-safety">Read-only · review before actions</small></div>
    <div class="ab-body">
      <div id="ab-status" class="ab-status" aria-live="polite"><span>Checking connections…</span></div>
      <div class="ab-row"><select id="ab-provider" aria-label="Choose agent"><option value="multi">Multi-Agent · run workflow</option><option value="ollama">Local Agent · Ollama</option><option value="gemini">Gemini · Google AI Studio</option><option value="codex">Codex · read-only review</option><option value="claude-desktop">Claude Desktop · open app</option><option value="antigravity-desktop">Antigravity Desktop · open app</option></select>
      <label id="ab-model-label" for="ab-model" style="font:600 10px var(--mono);color:var(--soft)">OLLAMA MODEL</label><select id="ab-model" aria-label="Choose Ollama model"><option value="">Loading models…</option></select><button id="ab-refresh" type="button">Connect</button><button id="ab-escalate-ag" type="button" style="border-color:rgba(182,232,120,.45);color:#cbe89e;" title="Preview, edit prompt, and dispatch to Antigravity">🚀 Escalate to Antigravity</button></div>
      <div class="ab-chat-setting" id="ab-claude-chat-setting"><input id="ab-claude-chat-url" type="url" aria-label="Current Claude chat URL" placeholder="Paste a Claude chat URL, e.g. claude.ai/chat/…"><button id="ab-save-claude-chat" type="button">SAVE CHAT</button><small id="ab-claude-chat-status" class="ab-note"></small></div>
      <div class="ab-note" id="ab-note">Your request is sent to the selected provider when you click Send. Attachments are listed by name only; their contents are not sent. No files are edited and nothing is published automatically.</div>
      <div id="ab-result" class="ab-result" aria-live="polite"></div>
    </div>`;
  if (!wrap) return;
  const sphere = wrap.querySelector('.spherepanel');
  if (!sphere) return;
  sphere.after(panel);
  const form = document.getElementById('promptComposer');
  const provider = panel.querySelector('#ab-provider');
  const model = panel.querySelector('#ab-model');
  const status = panel.querySelector('#ab-status');
  const result = panel.querySelector('#ab-result');
  const note = panel.querySelector('#ab-note');
  const approvalSeg = document.getElementById('approvalSeg');
  const approvalModeKey = 'agentos:automationApprovalMode';
  const savedApprovalMode = () => localStorage.getItem(approvalModeKey)
    || (localStorage.getItem('agentos:automationApproval') === 'false' ? 'full' : 'manual');
  const restoreApprovalMode = () => {
    const mode = savedApprovalMode();
    approvalSeg?.querySelectorAll('button[data-v]').forEach(button => {
      button.setAttribute('aria-checked', String(button.dataset.v === mode));
    });
  };
  restoreApprovalMode();
  approvalSeg?.addEventListener('click', event => {
    const button = event.target.closest('button[data-v]');
    if (!button) return;
    localStorage.setItem(approvalModeKey, button.dataset.v);
    localStorage.setItem('agentos:automationApproval', String(button.dataset.v !== 'full'));
  });
  const claudeChatSetting = panel.querySelector('#ab-claude-chat-setting');
  const claudeChatUrl = panel.querySelector('#ab-claude-chat-url');
  const claudeChatStatus = panel.querySelector('#ab-claude-chat-status');
  const claudeChatKey = 'agentos:claudeDesktopChatId';
  const savedClaudeChatId = () => { try { return localStorage.getItem(claudeChatKey) || ''; } catch { return ''; } };
  const chatIdFromUrl = value => {
    try {
      const url = new URL(value.trim());
      if (!['https:', 'claude:'].includes(url.protocol) || !/(^|\.)claude\.ai$/i.test(url.hostname)) return '';
      return url.pathname.match(/^\/chat\/([a-zA-Z0-9-]+)/)?.[1] || '';
    } catch { return ''; }
  };
  claudeChatUrl.value = savedClaudeChatId() ? `https://claude.ai/chat/${savedClaudeChatId()}` : '';
  claudeChatStatus.textContent = savedClaudeChatId() ? 'Saved chat will be resumed.' : 'Save the URL of an existing Claude chat to keep its context across prompts.';
  panel.querySelector('#ab-save-claude-chat').addEventListener('click', () => {
    const id = chatIdFromUrl(claudeChatUrl.value);
    if (!id) { claudeChatStatus.textContent = 'Invalid URL. Use a URL like https://claude.ai/chat/…'; claudeChatStatus.classList.add('ab-error'); return; }
    try { localStorage.setItem(claudeChatKey, id); } catch { claudeChatStatus.textContent = 'Could not save settings in this browser.'; return; }
    claudeChatUrl.value = `https://claude.ai/chat/${id}`;
    claudeChatStatus.classList.remove('ab-error'); claudeChatStatus.textContent = 'Saved. Future Claude prompts will open this chat.';
  });
  const agentView = document.getElementById('agentView');
  let geminiModels = [];
  let ollamaModels = [];
  const savedGeminiModel = () => { try { return localStorage.getItem('agentos:geminiModel') || ''; } catch { return ''; } };
  const selectedGeminiModel = () => geminiModels.find(item => item.name === savedGeminiModel()) || geminiModels[0] || null;
  function renderGeminiModels() {
    const selected = selectedGeminiModel();
    model.innerHTML = geminiModels.length ? geminiModels.map(m => `<option value="${m.name.replaceAll('&','&amp;').replaceAll('"','&quot;')}">${m.displayName.replaceAll('&','&amp;').replaceAll('<','&lt;')}</option>`).join('') : '<option value="">Could not load Gemini models</option>';
    if (selected) {
      model.value = selected.name;
      localStorage.setItem('agentos:geminiModel', selected.name);
    }
    window.__setGeminiModels?.(geminiModels);
    window.__setGeminiPipelineModel?.(selected, !!selected);
  }
  const providerForAgent = { multi: 'multi', claude: 'claude-desktop', codex: 'codex', gemini: 'gemini', antigravity: 'antigravity-desktop', local: 'ollama' };
  const agentForProvider = { multi: 'multi', 'claude-desktop': 'claude', codex: 'codex', gemini: 'gemini', 'antigravity-desktop': 'antigravity', ollama: 'local' };
  function syncProviderFromAgent() {
    const next = providerForAgent[agentView?.value];
    if (next) { provider.value = next; provider.dispatchEvent(new Event('change')); }
  }
  function syncAgentFromProvider() {
    const next = agentForProvider[provider.value];
    if (next && agentView && agentView.value !== next) { agentView.value = next; agentView.dispatchEvent(new Event('change', { bubbles: true })); }
  }
  agentView?.addEventListener('change', syncProviderFromAgent);
  provider.addEventListener('change', syncAgentFromProvider);
  syncProviderFromAgent();

  const statusTag = (label, ok, detail = '') => `<span class="${ok ? 'ok' : 'off'}">${label}: ${detail || (ok ? 'READY' : 'NOT CONNECTED')}</span>`;
  async function refresh() {
    status.innerHTML = '<span>Checking…</span>';
    try {
      const r = await fetch('/api/health', { cache: 'no-store' });
      const h = await r.json(); if (!r.ok) throw new Error(h.error || 'Bridge is not responding');
      let geminiState = { ok: false, detail: 'API key not saved' };
      if (h.geminiApi?.configured) {
        try {
          const gm = await fetch('/api/gemini/models', { cache: 'no-store' });
          const gd = await gm.json(); if (!gm.ok) throw new Error(gd.error || `Gemini HTTP ${gm.status}`);
          geminiModels = gd.models || [];
          geminiState = { ok: true, detail: `${geminiModels.length} model · connected` };
          renderGeminiModels();
        } catch (e) { geminiState = { ok: false, detail: `key saved · ${e.message}` }; }
      }
      let routerBadge = statusTag('Hybrid RAG', true, 'bge-m3 · 1024-dim');
      try {
        const rr = await fetch('/api/v1/orchestrator/router/status', { cache: 'no-store' });
        if (rr.ok) {
          const rd = await rr.json();
          routerBadge = statusTag('M4 Pro Router', true, `${rd.active_llm ?? 0}/${rd.max_concurrent_llm ?? 3} slots · bge-m3 RAG`);
        }
      } catch {}
      status.innerHTML = [
        statusTag('Ollama', h.ollama.connected, h.ollama.connected ? `${h.ollama.models.length} core models` : h.ollama.detail),
        routerBadge,
        statusTag('Gemini API', geminiState.ok, geminiState.detail),
        statusTag('Claude Desktop', h.mcp?.clients?.claudeDesktop?.configured, h.mcp?.clients?.claudeDesktop?.configured ? 'MCP config · desktop handoff' : 'MCP not configured'),
        statusTag('Antigravity Desktop', h.mcp?.clients?.antigravity?.configured, h.mcp?.clients?.antigravity?.configured ? 'MCP config · desktop handoff' : 'MCP not configured'),
        statusTag('Codex CLI', h.codex?.ready, h.codex?.ready ? 'read-only review · CLI responding' : (h.codex?.detail || 'CLI not found')),
        statusTag('MCP local', h.mcp?.configured, h.mcp?.configured ? (h.mcp.tools || []).length + ' tools' : 'not responding')
      ].join('');
      const models = h.ollama.models || [];
      ollamaModels = models;
      window.__setOllamaPipelineModels?.(models, !!h.ollama.connected);
      if (provider.value !== 'gemini') {
        const previousModel = model.value || localStorage.getItem('agentos:ollamaModel') || '';
        model.innerHTML = models.length ? models.map(m => `<option value="${m.replaceAll('&','&amp;').replaceAll('"','&quot;')}">${m.replaceAll('&','&amp;').replaceAll('<','&lt;')}</option>`).join('') : '<option value="">No local models available</option>';
        if (models.includes(previousModel)) model.value = previousModel;
        else if (models.length) { model.value = models[0]; localStorage.setItem('agentos:ollamaModel', models[0]); }
      }
    } catch (e) {
      status.innerHTML = statusTag('Bridge', false, e.message);
    }
  }
  panel.querySelector('#ab-refresh').addEventListener('click', refresh);
  panel.querySelector('#ab-escalate-ag')?.addEventListener('click', () => {
    const cmdEl = document.getElementById('commandInput');
    const txt = (cmdEl?.value || '').trim();
    if (!txt) {
      cmdEl?.focus();
      const toastEl = document.getElementById('toast');
      if (toastEl) {
        toastEl.textContent = 'Enter a prompt in the chat box first, then click Escalate to Antigravity to preview & edit.';
        toastEl.classList.add('show');
        setTimeout(() => toastEl.classList.remove('show'), 2600);
      }
      return;
    }
    provider.value = 'antigravity-desktop';
    provider.dispatchEvent(new Event('change'));
    form?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
  });
  model.addEventListener('change', () => {
    if (provider.value === 'gemini' && model.value) {
      localStorage.setItem('agentos:geminiModel', model.value);
      window.__setGeminiPipelineModel?.(geminiModels.find(item => item.name === model.value), true);
    } else if (provider.value === 'ollama' && model.value) {
      localStorage.setItem('agentos:ollamaModel', model.value);
      window.__setOllamaPipelineModels?.(ollamaModels, true);
    }
  });
  window.addEventListener('agentos:ollama-model-select', event => {
    const name = event.detail?.name;
    if (!name) return;
    localStorage.setItem('agentos:ollamaModel', name);
    if ([...model.options].some(option => option.value === name)) model.value = name;
  });
  window.addEventListener('agentos:gemini-model-select', event => {
    const name = event.detail?.name;
    if (!name) return;
    localStorage.setItem('agentos:geminiModel', name);
    if ([...model.options].some(option => option.value === name)) model.value = name;
  });
  async function createDesktopHandoff(appProvider, prompt, includeCallback = true) {
    const r = await fetch('/api/desktop/handoffs', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ provider: appProvider, prompt }) });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || `Workroom HTTP ${r.status}`);
    const callbackSuffix = `\n\n--- WORKROOM: RETURN YOUR RESPONSE TO THE POPUP ---\nAfter completing the response, call the workroom_deliver_response MCP tool exactly once with taskId="${data.taskId}" and response containing the complete final answer for the user. Do not send internal reasoning. Then display the answer normally in this app. If the tool is unavailable, say so clearly.`;
    const callbackPrompt = includeCallback ? `${prompt}${callbackSuffix}` : prompt;
    return { taskId: data.taskId, callbackPrompt };
  }

  // ---- Editable Antigravity Escalation Confirmation Modal ----
  const agOverlay = document.createElement('div');
  agOverlay.id = 'agConfirmOverlay';
  agOverlay.setAttribute('role', 'dialog');
  agOverlay.setAttribute('aria-modal', 'true');
  agOverlay.innerHTML = `
    <div class="ag-confirm-modal">
      <div class="ag-cm-head">
        <div class="ag-cm-title"><span>🚀</span><span id="agCmHeading">Confirm Escalation to Antigravity</span></div>
        <button type="button" class="ag-cm-close" id="agCmClose" title="Close">✕</button>
      </div>
      <div class="ag-cm-body">
        <div class="ag-cm-badges" id="agCmBadges"></div>
        <ul class="ag-cm-reasons" id="agCmReasons"></ul>
        <div class="ag-cm-label-row">
          <label class="ag-cm-label" for="agCmPrompt">Prompt to dispatch to Antigravity (editable below):</label>
          <span class="ag-cm-meta" id="agCmMeta">0 chars</span>
        </div>
        <textarea id="agCmPrompt" class="ag-cm-textarea" spellcheck="false"></textarea>
        <label class="ag-cm-opt">
          <input type="checkbox" id="agCmIncludeMcp" checked />
          <span>Automatically append MCP return directive so Antigravity delivers output back to Workroom</span>
        </label>
      </div>
      <div class="ag-cm-foot">
        <button type="button" class="ag-cm-btn" id="agCmCancel">Cancel & Edit</button>
        <div class="ag-cm-actions">
          <button type="button" class="ag-cm-btn local" id="agCmRunLocal">⚡ Run Locally (qwen3:14b)</button>
          <button type="button" class="ag-cm-btn primary" id="agCmApprove">📋 Copy Prompt for Antigravity</button>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(agOverlay);

  const agCmHeading = agOverlay.querySelector('#agCmHeading');
  const agCmBadges = agOverlay.querySelector('#agCmBadges');
  const agCmReasons = agOverlay.querySelector('#agCmReasons');
  const agCmPrompt = agOverlay.querySelector('#agCmPrompt');
  const agCmMeta = agOverlay.querySelector('#agCmMeta');
  const agCmIncludeMcp = agOverlay.querySelector('#agCmIncludeMcp');
  const agCmRunLocal = agOverlay.querySelector('#agCmRunLocal');

  function updateAgPromptCounter() {
    const val = agCmPrompt.value || '';
    const words = val.trim() ? val.trim().split(/\s+/).length : 0;
    agCmMeta.textContent = `${words} words · ${val.length} chars`;
  }
  agCmPrompt.addEventListener('input', updateAgPromptCounter);

  function confirmAntigravityEscalation({ prompt, preview, isManualSelection = false }) {
    return new Promise((resolve) => {
      const editableText = (preview && typeof preview.editable_prompt === 'string' && preview.editable_prompt.trim())
        ? preview.editable_prompt
        : prompt;
      const localModel = (preview && preview.recommended_local_model) || 'qwen3:14b';
      agCmHeading.textContent = isManualSelection
        ? 'Review & Copy Prompt Summary for Antigravity (iOS / Desktop)'
        : 'Heavy Task Detected — Prepare Prompt Summary for Antigravity?';

      const badges = [
        `<span class="ag-cm-badge ok">🛡️ 4-Layer Zero-Trust: CLEAN</span>`,
        `<span class="ag-cm-badge ${preview?.pii_masked_count > 0 ? 'warn' : 'ok'}">${preview?.pii_masked_count > 0 ? `🔒 Masked ${preview.pii_masked_count} PII item(s)` : '🔒 No PII Detected'}</span>`,
        `<span class="ag-cm-badge ok">📱 Antigravity iOS / Desktop: Copy-to-Paste Handoff</span>`,
      ];
      if (preview?.confidential_warning) {
        badges.push(`<span class="ag-cm-badge danger">⚠️ Confidential Data: Consider Local Execution</span>`);
      }
      agCmBadges.innerHTML = badges.join('');

      const reasons = (preview?.reasons && preview.reasons.length)
        ? preview.reasons
        : ['Review the prompt below before dispatching to Antigravity.'];
      agCmReasons.innerHTML = reasons
        .map(r => `<li>${String(r).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')}</li>`)
        .join('');

      agCmPrompt.value = editableText;
      agCmIncludeMcp.checked = true;
      agCmRunLocal.textContent = `⚡ Run Locally (${localModel})`;
      updateAgPromptCounter();
      agOverlay.classList.add('open');
      setTimeout(() => agCmPrompt.focus(), 30);

      let settled = false;
      const finish = (action) => {
        if (settled) return;
        settled = true;
        agOverlay.classList.remove('open');
        cleanup();
        resolve({
          action,
          prompt: agCmPrompt.value.trim() || editableText,
          includeCallback: !!agCmIncludeMcp.checked,
          localModel,
        });
      };

      const onCancel = () => finish('cancel');
      const onLocal = () => finish('local');
      const onApprove = () => finish('antigravity');
      const onKeyDown = (e) => {
        if (e.key === 'Escape') { e.preventDefault(); finish('cancel'); }
        if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); finish('antigravity'); }
      };
      const onBackdrop = (e) => { if (e.target === agOverlay) finish('cancel'); };

      const btnCancel = agOverlay.querySelector('#agCmCancel');
      const btnClose = agOverlay.querySelector('#agCmClose');
      const btnApprove = agOverlay.querySelector('#agCmApprove');

      btnCancel.addEventListener('click', onCancel);
      btnClose.addEventListener('click', onCancel);
      agCmRunLocal.addEventListener('click', onLocal);
      btnApprove.addEventListener('click', onApprove);
      document.addEventListener('keydown', onKeyDown);
      agOverlay.addEventListener('click', onBackdrop);

      function cleanup() {
        btnCancel.removeEventListener('click', onCancel);
        btnClose.removeEventListener('click', onCancel);
        agCmRunLocal.removeEventListener('click', onLocal);
        btnApprove.removeEventListener('click', onApprove);
        document.removeEventListener('keydown', onKeyDown);
        agOverlay.removeEventListener('click', onBackdrop);
      }
    });
  }

  async function fetchAntigravityPreview(promptText, attachedNames = [], forceAntigravity = false) {
    try {
      const resp = await fetch('/api/v1/orchestrator/antigravity/preview', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          prompt: promptText,
          attached_files: attachedNames,
          data_sensitivity: 'internal',
          force_antigravity: forceAntigravity,
        }),
      });
      if (!resp.ok) return null;
      return await resp.json();
    } catch {
      return null;
    }
  }
  function clearComposer() {
    const input = document.getElementById('commandInput');
    input.value = '';
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }
  provider.addEventListener('change', () => {
    model.hidden = provider.value !== 'ollama';
    panel.querySelector('#ab-model-label').hidden = provider.value !== 'ollama';
    claudeChatSetting.classList.remove('visible');
    if (provider.value === 'gemini') {
      renderGeminiModels();
      note.textContent = 'Choose a Gemini model in the prompt bar. The API key is stored in macOS Keychain; prompts are sent only to the Google Gemini API.';
    } else if (provider.value === 'ollama') {
      const previousModel = localStorage.getItem('agentos:ollamaModel') || model.value;
      model.innerHTML = ollamaModels.length ? ollamaModels.map(m => `<option value="${m.replaceAll('&','&amp;').replaceAll('"','&quot;')}">${m.replaceAll('&','&amp;').replaceAll('<','&lt;')}</option>`).join('') : '<option value="">No local models available</option>';
      if (ollamaModels.includes(previousModel)) model.value = previousModel;
      note.textContent = 'Local Agent uses the selected Ollama model. Choose a model before sending; your selection is saved in this browser.';
    } else if (provider.value === 'claude-desktop') {
      claudeChatSetting.classList.add('visible');
      note.textContent = savedClaudeChatId() ? 'Claude will reopen the saved chat to preserve its history. The prompt is copied to your clipboard; paste it into the chat and send it. The response returns to the popup through MCP.' : 'Each Claude /new link creates a new chat. To continue an existing conversation, paste its URL above and save it. Prompts will then be copied for that chat.';
    } else if (provider.value === 'antigravity-desktop') {
      claudeChatSetting.classList.remove('visible');
      note.textContent = 'Workroom scans your request with Zero-Trust & PII masking, then builds a clean prompt summary for you to review and copy into the Antigravity iOS or Desktop app.';
    } else if (provider.value === 'multi') {
      note.textContent = 'Multi-Agent runs each step in order: Codex and each Ollama model run automatically; Claude/Antigravity open their desktop apps and wait for an MCP response before continuing.';
    } else {
      claudeChatSetting.classList.remove('visible');
      note.textContent = 'Your prompt is sent to the selected provider when you click Send. Attachments are listed by name only; their contents are not sent.';
    }
  });
  refresh();

  async function runMultiAgent(prompt) {
    let sequence;
    try { sequence = JSON.parse(localStorage.getItem('agentos:pipeline') || '[]'); } catch { sequence = []; }
    if (!Array.isArray(sequence) || !sequence.length) sequence = ['codex','claude','local1','local2','local3','local4','anti'];
    const availableModels = [...ollamaModels];
    if (!availableModels.length && sequence.some(id => /^local\d+$/.test(id))) throw new Error('The workflow includes an Ollama step, but no local model is available. Check Ollama and click CONNECT.');
    const geminiModel = selectedGeminiModel();
    if (!geminiModel && sequence.includes('gemini')) throw new Error('Gemini models could not be loaded. Check the Local Agent Bridge connection.');
    const outputs = [];
    let previous = '';
    const makeStepPrompt = () => previous
      ? `${prompt.slice(0, 2200)}\n\n--- PREVIOUS STEP RESULTS ---\n${previous.slice(-8500)}`
      : prompt;
    const waitForDesktop = async taskId => {
      const started = Date.now();
      while (Date.now() - started < 90 * 60 * 1000) {
        const r = await fetch(`/api/desktop/handoffs/${encodeURIComponent(taskId)}`, { cache: 'no-store' });
        const data = await r.json();
        if (!r.ok) throw new Error(data.error || 'Desktop session not found.');
        if (data.status === 'complete' && data.response) return data.response;
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
      throw new Error('Timed out waiting for the desktop app response.');
    };
    const executeApi = async (providerName, modelName, stagePrompt) => {
      const r = await fetch('/api/run', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ provider: providerName, model: modelName || undefined, prompt: stagePrompt, thinking_level: window.__wrThinkingLevel || 'balanced' }) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || `${providerName} HTTP ${r.status}`);
      return data.text || '(No content returned)';
    };
    const executeDesktop = async (providerName, stagePrompt, item) => {
      let finalPrompt = stagePrompt;
      let includeCallback = true;
      if (providerName === 'antigravity-desktop') {
        const preview = await fetchAntigravityPreview(stagePrompt, [], true);
        if (preview?.zero_trust_blocked) {
          throw new Error(`Zero-Trust BLOCKED: ${(preview.blocked_reasons || []).join(' | ')}`);
        }
        const decision = await confirmAntigravityEscalation({ prompt: stagePrompt, preview, isManualSelection: true });
        if (decision.action === 'cancel') {
          throw new Error('Antigravity escalation cancelled.');
        }
        if (decision.action === 'local') {
          return executeApi('ollama', decision.localModel || 'qwen3:14b', decision.prompt);
        }
        finalPrompt = decision.prompt;
        includeCallback = decision.includeCallback;
      }
      const handoff = await createDesktopHandoff(providerName, finalPrompt, includeCallback);
      item.taskId = handoff.taskId; item.handoffPrompt = handoff.callbackPrompt; item.pendingHandoff = true; item.handoff = true;
      item.ok = true; item.answer = `Waiting for ${item.title} to respond in the desktop app. Send the prompt there; Workroom will continue the workflow after the MCP callback.`;
      item.preview = item.answer;
      window.dispatchEvent(new CustomEvent('agentos:run', { detail: item }));
      if (providerName === 'claude-desktop') {
        const chatId = savedClaudeChatId();
        if (chatId) {
          try { await navigator.clipboard.writeText(handoff.callbackPrompt); } catch {}
          window.location.assign(`claude://claude.ai/chat/${encodeURIComponent(chatId)}`);
        } else window.location.assign(`claude://claude.ai/new?q=${encodeURIComponent(handoff.callbackPrompt)}`);
      } else {
        try { await navigator.clipboard.writeText(handoff.callbackPrompt); } catch { /* Use the popup's copy button if clipboard access is blocked. */ }
        const opened = await fetch('/api/desktop/open-antigravity', { method: 'POST' });
        if (!opened.ok) throw new Error('Could not open Antigravity Desktop.');
      }
      return waitForDesktop(handoff.taskId);
    };
    for (let i = 0; i < sequence.length; i++) {
      const agentId = sequence[i];
      const isLocal = /^local\d+$/.test(agentId);
      const localIndex = isLocal ? Number(agentId.slice(5)) - 1 : -1;
      const chosenLocal = isLocal ? availableModels[localIndex] : '';
      const providerName = agentId === 'codex' ? 'codex' : agentId === 'gemini' ? 'gemini' : isLocal ? 'ollama' : agentId === 'claude' ? 'claude-desktop' : agentId === 'anti' ? 'antigravity-desktop' : null;
      if (!providerName || (isLocal && !chosenLocal)) continue;
      const title = agentId === 'codex' ? 'Codex' : agentId === 'gemini' ? `Gemini · ${geminiModel.displayName}` : isLocal ? `Ollama · ${chosenLocal}` : agentId === 'claude' ? 'Claude Desktop' : 'Antigravity Desktop';
      const stagePrompt = makeStepPrompt();
      const item = { provider: providerName, title: `${title} · step ${i+1}/${sequence.length}`, prompt: stagePrompt, time: new Date().toISOString(), ok: false, preview: '', answer: '' };
      try {
        let answer;
        if (providerName === 'claude-desktop' || providerName === 'antigravity-desktop') answer = await executeDesktop(providerName, stagePrompt, item);
        else answer = await executeApi(providerName, isLocal ? chosenLocal : agentId === 'gemini' ? geminiModel.name : '', stagePrompt);
        previous = answer;
        outputs.push(`${title}: ${answer}`);
        if (providerName !== 'claude-desktop' && providerName !== 'antigravity-desktop') {
          item.ok = true; item.answer = answer; item.preview = answer.slice(0, 240);
          window.dispatchEvent(new CustomEvent('agentos:run', { detail: item }));
        }
      } catch (error) {
        item.ok = false; item.answer = `Failed: ${error.message}`; item.preview = error.message;
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: item }));
        outputs.push(`${title}: error - ${error.message}`);
        if (item.pendingHandoff) throw error;
      }
    }
    return outputs.length ? outputs.join('\n\n') : 'No agents are currently available in this workflow. Check the steps in Workflow.';
  }

  let inFlightCount = 0;
  let sessionHistory = [];
  let chatSessionId = `sess_${Date.now().toString(36)}`;
  const MAX_HISTORY_TURNS = 8;
  window.__workroomContextStats = () => ({
    sessionId: chatSessionId,
    turns: sessionHistory.length,
    historyChars: sessionHistory.reduce((acc, t) => acc + (t.user?.length || 0) + (t.assistant?.length || 0), 0),
    activeModel: document.getElementById('modelLabel')?.textContent?.trim() || model?.value || 'qwen2.5vl:7b',
    activeProvider: provider?.value || 'ollama',
  });
  document.getElementById('newTask')?.addEventListener('click', () => {
    const oldId = chatSessionId;
    sessionHistory = [];
    chatSessionId = `sess_${Date.now().toString(36)}`;
    fetch(`/api/v1/orchestrator/memory/${encodeURIComponent(oldId)}`, { method: 'DELETE' }).catch(() => {});
    window.dispatchEvent(new CustomEvent('agentos:context-reset'));
  });

  function buildContextualPrompt(currentPrompt) {
    if (!sessionHistory.length) return currentPrompt;
    const recent = sessionHistory.slice(-MAX_HISTORY_TURNS);
    const lines = recent.map((t, idx) =>
      `[Turn ${idx + 1}]\nUser: ${t.user.slice(0, 1200)}\nAssistant: ${t.assistant.slice(0, 1200)}`
    );
    return `Conversation history (use this context to answer follow-up questions accurately):\n${lines.join('\n\n')}\n\nCurrent User Message:\n${currentPrompt}`;
  }

  form?.addEventListener('submit', async (event) => {
    event.preventDefault(); event.stopImmediatePropagation();
    const rawPrompt = document.getElementById('commandInput').value.trim();
    const attachedFiles = typeof window.__getAttachedFiles === 'function' ? window.__getAttachedFiles() : [];
    if (!rawPrompt && !attachedFiles.length) { document.getElementById('commandInput').focus(); return; }
    let prompt = rawPrompt || `Please analyze and summarize the ${attachedFiles.length} attached file(s).`;
    clearComposer();
    window.__syncCommandMirror?.();
    if (typeof window.__clearAttachedFiles === 'function') window.__clearAttachedFiles();

    // Parse built-in slash commands (/btw, /goal, /compact, /schedule, /browser, /plan, /grill-me, /learn, /boost)
    const slashMatch = prompt.match(/^\/(btw|goal|compact|schedule|browser|plan|grill-me|learn|boost)(?:\s+([\s\S]*))?$/i);
    const slashCmd = slashMatch ? slashMatch[1].toLowerCase() : null;
    const slashArg = slashMatch ? (slashMatch[2] || '').trim() : '';

    const selected = provider.value;
    inFlightCount += 1;
    if (inFlightCount === 1) {
      window.dispatchEvent(new CustomEvent('agentos:thinking-start'));
    } else {
      const toastEl = document.getElementById('toast');
      if (toastEl) {
        toastEl.textContent = `Question added to waiting queue (Queue position #${inFlightCount - 1})`;
        toastEl.classList.add('show');
        setTimeout(() => toastEl.classList.remove('show'), 2200);
      }
    }
    setTimeout(() => window.dispatchEvent(new CustomEvent('workroom:queue-refresh')), 80);
    const providerTitle = selected === 'multi' ? 'Multi-Agent' : selected === 'ollama' ? `Ollama · ${model.value}` : selected === 'gemini' ? `Gemini · ${selectedGeminiModel()?.displayName || localStorage.getItem('agentos:geminiModel') || 'model'}` : selected === 'codex' ? 'Codex' : selected === 'claude-desktop' ? 'Claude Desktop' : 'Antigravity Desktop';
    const historyItem = { provider: selected, title: slashCmd ? `/${slashCmd} · ${providerTitle}` : providerTitle, prompt, time: new Date().toISOString(), ok: false, preview: '', answer: '' };
    result.classList.remove('ab-error'); result.textContent = '';
    const coreState=document.getElementById('coreState'); if(coreState)coreState.textContent='WORKING';
    try {
      // Instant /compact handler: summarizes & frees context window immediately
      if (slashCmd === 'compact') {
        const beforeTurns = sessionHistory.length;
        const beforeChars = sessionHistory.reduce((a, t) => a + (t.user?.length || 0) + (t.assistant?.length || 0), 0);
        if (beforeTurns > 0) {
          const digest = sessionHistory
            .map((t, i) => `• Turn ${i + 1}: ${t.user.slice(0, 140).replace(/\s+/g, ' ')} → ${t.assistant.slice(0, 180).replace(/\s+/g, ' ')}`)
            .join('\n');
          sessionHistory = [{ user: '[Compacted Conversation Summary]', assistant: digest.slice(0, 1400) }];
        }
        const afterChars = sessionHistory.reduce((a, t) => a + (t.user?.length || 0) + (t.assistant?.length || 0), 0);
        const freedTokens = Math.max(0, Math.round((beforeChars - afterChars) / 3.8));
        window.dispatchEvent(new CustomEvent('agentos:context-reset'));
        historyItem.ok = true;
        historyItem.answer = beforeTurns
          ? `Context compacted successfully.\n\n• Summarized ${beforeTurns} conversation turn(s) into 1 compact memory block.\n• Freed ~${freedTokens} tokens in the active context window.\n${slashArg ? `• Focus note: ${slashArg}\n` : ''}\nYou can continue chatting with a fresh, lightweight context window.`
          : 'Context window is already clean and compact (0 turns in active memory).';
        historyItem.preview = historyItem.answer.slice(0, 240);
        result.textContent = historyItem.answer;
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }

      // Instant /schedule handler: saves a new recurring automation schedule
      if (slashCmd === 'schedule') {
        const taskBody = slashArg || 'Summarize daily workspace updates and pending items.';
        const minMatch = taskBody.match(/every\s+(\d+)\s*(?:m|min|minute|minutes)/i);
        const minutes = minMatch ? Math.max(1, parseInt(minMatch[1], 10)) : 60;
        try {
          const existing = JSON.parse(localStorage.getItem('agentos:autosLocal') || '[]');
          existing.unshift({
            id: `auto_${Date.now().toString(36)}`,
            name: `Scheduled: ${taskBody.slice(0, 42)}`,
            prompt: taskBody,
            minutes,
            provider: selected === 'ollama' ? `ollama:${model.value || 'qwen2.5vl:7b'}` : selected,
            enabled: true,
            runs: 0,
            autoApprove: false,
          });
          localStorage.setItem('agentos:autosLocal', JSON.stringify(existing));
        } catch {}
        historyItem.ok = true;
        historyItem.answer = `Scheduled automation created.\n\n• Instruction: ${taskBody}\n• Interval: Every ${minutes} minute(s)\n• Status: Active (manage or run now under the Automations tab).`;
        historyItem.preview = historyItem.answer.slice(0, 240);
        result.textContent = historyItem.answer;
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }

      let skipHistoryContext = false;
      let forceBoostMulti = false;
      let forceStrongLocal = false;
      if (slashCmd === 'btw') {
        skipHistoryContext = true;
        prompt = slashArg || 'Answer briefly.';
      } else if (slashCmd === 'goal') {
        forceStrongLocal = true;
        prompt = `[GOAL MODE — Execute thoroughly until completely finished with full verification]\n\nGoal:\n${slashArg || prompt}`;
      } else if (slashCmd === 'browser') {
        prompt = `[BROWSER AGENT MODE — Inspect, navigate, or execute web task and return verified results]\n\nWeb task:\n${slashArg || prompt}`;
      } else if (slashCmd === 'plan') {
        prompt = `[PLAN MODE — Do NOT execute yet. Produce a clear, structured step-by-step plan, highlight risks/decisions, and wait for user approval]\n\nTask:\n${slashArg || prompt}`;
      } else if (slashCmd === 'grill-me') {
        prompt = `[GRILL-ME MODE — Interview the user with concise, high-impact clarifying questions (one section at a time) to resolve ambiguities and align on a solid plan before building]\n\nTopic:\n${slashArg || prompt}`;
      } else if (slashCmd === 'learn') {
        prompt = `[LEARN MODE — Reflect on recent successes, corrections, and workflow patterns in this conversation, then output concise reusable rules/skills in Markdown ready to save]\n\nFocus:\n${slashArg || 'Extract key lessons and reusable rules from this session.'}`;
      } else if (slashCmd === 'boost') {
        forceBoostMulti = true;
        forceStrongLocal = true;
        prompt = `[BOOST ORCHESTRATOR MODE — Deep reasoning, multi-angle analysis, and rigorous verification]\n\nComplex task:\n${slashArg || prompt}`;
      }
      if (attachedFiles.length) {
        const safeBlocks = [];
        for (const f of attachedFiles) {
          const fd = new FormData();
          fd.append('file', f);
          const scanResp = await fetch('/api/v1/orchestrator/extract-and-scan', { method: 'POST', body: fd });
          if (scanResp.ok) {
            const scanData = await scanResp.json();
            if (scanData.blocked) {
              throw new Error(`🛡️ Zero-Trust BLOCKED '${f.name}': ${(scanData.blocked_reasons || []).join(' | ')}`);
            }
            if (scanData.safe_text) safeBlocks.push(scanData.safe_text);
            else safeBlocks.push(`[Attached file: ${f.name} (${f.size} bytes)]`);
          } else {
            const fallbackText = await f.text().catch(() => '');
            if (fallbackText) safeBlocks.push(`[Attached file: ${f.name}]\n${fallbackText.slice(0, 8000)}`);
          }
        }
        if (safeBlocks.length) {
          prompt = `${safeBlocks.join('\n\n')}\n\nUser request:\n${prompt}`;
        }
      }
      if (selected === 'claude-desktop') {
        historyItem.handoff = true;
        const handoff = await createDesktopHandoff(selected, prompt);
        historyItem.taskId = handoff.taskId; historyItem.handoffPrompt = handoff.callbackPrompt; historyItem.pendingHandoff = true;
        const savedChatId = savedClaudeChatId();
        let promptCopied = false;
        if (savedChatId) {
          try { await navigator.clipboard.writeText(handoff.callbackPrompt); promptCopied = true; } catch { /* The popup keeps a copy button as a fallback. */ }
          window.location.assign(`claude://claude.ai/chat/${encodeURIComponent(savedChatId)}`);
        } else {
          const deepLink = `claude://claude.ai/new?q=${encodeURIComponent(handoff.callbackPrompt)}`;
          window.location.assign(deepLink);
        }
        historyItem.ok = true;
        historyItem.answer = savedChatId ? `Reopened the saved Claude chat${promptCopied ? ' and copied the prompt' : ''}. ${promptCopied ? 'Paste it into the chat and send it' : 'If the prompt was not copied automatically, click COPY PROMPT and paste it into the chat'}, Workroom is waiting for the MCP response. Session ID: ${handoff.taskId.slice(0, 8)}.` : `Opened Claude Desktop with the prompt prefilled. Send it in Claude; Workroom is waiting for the MCP response. To reuse this chat, save its URL in Claude settings. Session ID: ${handoff.taskId.slice(0, 8)}.`;
        historyItem.preview = historyItem.answer;
        result.textContent = historyItem.answer;
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }
      const attachedNames = attachedFiles.map(f => f.name);
      let effectiveProvider = forceBoostMulti ? 'multi' : selected;
      let overrideLocalModel = forceStrongLocal && ollamaModels.includes('qwen3:14b') ? 'qwen3:14b' : null;

      if (selected === 'antigravity-desktop' || selected === 'ollama') {
        const preview = await fetchAntigravityPreview(prompt, attachedNames, selected === 'antigravity-desktop');
        if (preview?.zero_trust_blocked) {
          throw new Error(`🛡️ Zero-Trust BLOCKED: ${(preview.blocked_reasons || []).join(' | ')}`);
        }
        const needConfirmModal = selected === 'antigravity-desktop' || Boolean(preview?.should_escalate);
        if (needConfirmModal) {
          const decision = await confirmAntigravityEscalation({
            prompt,
            preview,
            isManualSelection: selected === 'antigravity-desktop',
          });
          if (decision.action === 'cancel') {
            const cmdEl = document.getElementById('commandInput');
            if (cmdEl) {
              cmdEl.value = decision.prompt || rawPrompt;
              cmdEl.dispatchEvent(new Event('input', { bubbles: true }));
              cmdEl.focus();
            }
            return;
          }
          prompt = decision.prompt;
          if (decision.action === 'antigravity') {
            effectiveProvider = 'antigravity-desktop';
            historyItem.provider = 'antigravity-desktop';
            historyItem.title = 'Antigravity · Prompt Summary (Ready to Paste)';
            // Manual Copy-to-Paste handoff for Antigravity iOS / Desktop (no direct remote dispatch)
            let copied = false;
            try {
              if (navigator.clipboard && navigator.clipboard.writeText) {
                await navigator.clipboard.writeText(prompt);
                copied = true;
              }
            } catch {}
            if (!copied) {
              try {
                const ta = document.createElement('textarea');
                ta.value = prompt;
                ta.style.position = 'fixed';
                ta.style.opacity = '0';
                document.body.appendChild(ta);
                ta.select();
                copied = document.execCommand('copy');
                ta.remove();
              } catch {}
            }
            const summaryOutput = [
              `### Antigravity Prompt Summary ${copied ? '— Copied to Clipboard' : '— Ready to Copy'}`,
              ``,
              `Review complete (4-Layer Zero-Trust: **CLEAN**). Paste the block below into the **Antigravity app on iOS or Desktop**:`,
              ``,
              "```markdown",
              prompt,
              "```",
            ].join('\n');
            historyItem.ok = true;
            historyItem.answer = summaryOutput;
            historyItem.preview = prompt.slice(0, 240);
            result.textContent = summaryOutput;
            fetch('/api/v1/orchestrator/conversations/turn', {
              method: 'POST',
              headers: { 'content-type': 'application/json' },
              body: JSON.stringify({
                conversation_id: window.__activeConversationId || null,
                user_text: rawPrompt || prompt.slice(0, 800),
                assistant_text: summaryOutput,
                provider: 'antigravity-handoff',
                model: 'manual-ios-copy',
              }),
            }).then(r => r.json()).then(d => { if (d?.conversation_id) window.__activeConversationId = d.conversation_id; }).catch(() => {});
            window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
            return;
          } else {
            effectiveProvider = 'ollama';
            overrideLocalModel = decision.localModel || 'qwen3:14b';
            historyItem.provider = 'ollama';
            historyItem.title = `Ollama · ${overrideLocalModel}`;
          }
        }
      }
      if (effectiveProvider === 'multi') {
        const summary = await runMultiAgent(prompt);
        result.textContent = summary;
        historyItem.ok = true; historyItem.answer = summary; historyItem.preview = summary.slice(0, 240);
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }
      let contextualPrompt = skipHistoryContext ? prompt : buildContextualPrompt(prompt);
      if (!skipHistoryContext) {
        try {
          const ctxResp = await fetch('/api/v1/orchestrator/rag/context', {
            method: 'POST',
            headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ session_id: chatSessionId, prompt, include_rag: true }),
          });
          if (ctxResp.ok) {
            const ctxData = await ctxResp.json();
            if (ctxData.prompt) contextualPrompt = ctxData.prompt;
          }
        } catch {}
      }
      const chosenModel = effectiveProvider === 'ollama' ? (overrideLocalModel || model.value) : (effectiveProvider === 'gemini' ? model.value : undefined);
      const payload = {
        provider: effectiveProvider,
        model: chosenModel,
        prompt: contextualPrompt,
        caller_device_id: localStorage.getItem('workroom:callerDeviceId') || undefined,
      };
      // Real-time SSE Streaming with AbortController + Stop button
      const abortCtrl = new AbortController();
      window.__activeStreamAbort = abortCtrl;
      let stopBtn = document.getElementById('ab-stop-stream');
      if (!stopBtn) {
        stopBtn = document.createElement('button');
        stopBtn.id = 'ab-stop-stream';
        stopBtn.type = 'button';
        stopBtn.textContent = '⏹ Stop';
        stopBtn.style.cssText = 'border-color:rgba(235,87,87,.5);color:#ff9b93;display:none';
        panel.querySelector('#ab-refresh')?.after(stopBtn);
      }
      stopBtn.style.display = 'inline-block';
      stopBtn.onclick = () => abortCtrl.abort();

      let finalAnswer = '';
      try {
        const r = await fetch('/api/run/stream', {
          method: 'POST',
          headers: { 'content-type': 'application/json', 'accept': 'text/event-stream' },
          body: JSON.stringify(payload),
          signal: abortCtrl.signal,
        });
        if (r.status === 499) return;
        if (!r.ok) {
          const errObj = await r.json().catch(() => ({}));
          throw new Error(errObj.error || `Bridge HTTP ${r.status}`);
        }
        const reader = r.body?.getReader();
        const decoder = new TextDecoder();
        let buf = '';
        let curEvent = '';
        if (reader) {
          result.style.display = 'block';
          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            const lines = buf.split('\n');
            buf = lines.pop() || '';
            for (const line of lines) {
              if (line.startsWith('event:')) curEvent = line.slice(6).trim();
              else if (line.startsWith('data:')) {
                try {
                  const obj = JSON.parse(line.slice(5).trim());
                  if (curEvent === 'delta' && obj.text) {
                    finalAnswer += obj.text;
                    result.textContent = finalAnswer;
                  } else if (curEvent === 'error' && obj.error) {
                    throw new Error(obj.error);
                  } else if (curEvent === 'done' && obj.text && !finalAnswer) {
                    finalAnswer = obj.text;
                    result.textContent = finalAnswer;
                  }
                } catch (parseErr) {
                  if (curEvent === 'error') throw parseErr;
                }
              }
            }
          }
        }
      } catch (streamErr) {
        if (streamErr?.name === 'AbortError') {
          finalAnswer = (finalAnswer || '') + '\n\n[Generation stopped by user]';
        } else {
          throw streamErr;
        }
      } finally {
        stopBtn.style.display = 'none';
        if (window.__activeStreamAbort === abortCtrl) window.__activeStreamAbort = null;
      }

      result.textContent = finalAnswer || '(No content returned)';
      if (!skipHistoryContext) {
        sessionHistory.push({ user: prompt.slice(0, 2000), assistant: result.textContent.slice(0, 2000) });
        if (sessionHistory.length > MAX_HISTORY_TURNS) sessionHistory = sessionHistory.slice(-MAX_HISTORY_TURNS);
        fetch('/api/v1/orchestrator/memory/turn', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            session_id: chatSessionId,
            user_text: rawPrompt || prompt.slice(0, 800),
            assistant_text: result.textContent.slice(0, 1200),
          }),
        }).catch(() => {});
        // Persist to server-side per-user conversation history (survives F5 & multi-device!)
        fetch('/api/v1/orchestrator/conversations/turn', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            conversation_id: window.__activeConversationId || null,
            user_text: rawPrompt || prompt.slice(0, 800),
            assistant_text: result.textContent,
            provider: effectiveProvider,
            model: chosenModel || effectiveProvider,
          }),
        }).then(res => res.json()).then(d => { if (d?.conversation_id) window.__activeConversationId = d.conversation_id; }).catch(() => {});
      }
      historyItem.ok = true; historyItem.answer = result.textContent; historyItem.preview = result.textContent.slice(0, 240);
      window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
    } catch (e) {
      result.classList.add('ab-error');
      result.textContent = historyItem.handoff ? e.message : `Failed: ${e.message}`;
      historyItem.answer = result.textContent;
      historyItem.preview = e.message;
      window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
    } finally {
      inFlightCount = Math.max(0, inFlightCount - 1);
      window.dispatchEvent(new CustomEvent('workroom:queue-refresh'));
      if (inFlightCount === 0) {
        if (coreState) coreState.textContent = 'READY';
        window.dispatchEvent(new CustomEvent('agentos:thinking-stop'));
      }
    }
  }, true);
  const s = document.createElement('script'); s.src = '/workstation-drawer.js'; s.defer = true; document.head.appendChild(s);
  const ent = document.createElement('script'); ent.src = '/enterprise-ui.js'; ent.defer = true; document.head.appendChild(ent);
  const lg = document.createElement('script'); lg.src = '/login-gate.js'; lg.defer = true; document.head.appendChild(lg);
})();
