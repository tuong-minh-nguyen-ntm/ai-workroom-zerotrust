(() => {
  const style = document.createElement('style');
  style.textContent = `
    #agentBridge{margin-top:14px;padding-bottom:6px}
    #agentBridge .ab-body{padding:14px 16px;display:grid;gap:12px}
    #agentBridge .ab-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
    #agentBridge select,#agentBridge button{font:500 11px var(--mono);border:1px solid #3c352e;background:linear-gradient(180deg,#201c18,#151210);color:#dfd7cc;padding:8px 12px;border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,.3);transition:border-color .2s,color .2s,transform .18s cubic-bezier(.16,1,.3,1)}
    #agentBridge input{font:11px var(--mono);border:1px solid #3c352e;background:#0f0d0c;color:#ede8e0;padding:8px 11px;border-radius:8px;min-width:0;flex:1}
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
  `;
  document.head.appendChild(style);
  const wrap = document.querySelector('#view-home .wrap');
  const panel = document.createElement('div');
  panel.id = 'agentBridge'; panel.className = 'panel';
  panel.innerHTML = `<div class="paneltitle"><span>LOCAL AGENT BRIDGE</span><small id="ab-safety">Read-only · review before actions</small></div>
    <div class="ab-body">
      <div id="ab-status" class="ab-status" aria-live="polite"><span>Checking connections…</span></div>
      <div class="ab-row"><select id="ab-provider" aria-label="Choose agent"><option value="multi">Multi-Agent · run workflow</option><option value="ollama">Local Agent · Ollama</option><option value="gemini">Gemini · Google AI Studio</option><option value="codex">Codex · read-only review</option><option value="claude-desktop">Claude Desktop · open app</option><option value="antigravity-desktop">Antigravity Desktop · open app</option></select>
      <label id="ab-model-label" for="ab-model" style="font:600 10px var(--mono);color:var(--soft)">OLLAMA MODEL</label><select id="ab-model" aria-label="Choose Ollama model"><option value="">Loading models…</option></select><button id="ab-refresh" type="button">Connect</button></div>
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
      status.innerHTML = [
        statusTag('Ollama', h.ollama.connected, h.ollama.connected ? `${h.ollama.models.length} model` : h.ollama.detail),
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
  async function createDesktopHandoff(appProvider, prompt) {
    const r = await fetch('/api/desktop/handoffs', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ provider: appProvider, prompt }) });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || `Workroom HTTP ${r.status}`);
    const callbackPrompt = `${prompt}\n\n--- WORKROOM: RETURN YOUR RESPONSE TO THE POPUP ---\nAfter completing the response, call the workroom_deliver_response MCP tool exactly once with taskId="${data.taskId}" and response containing the complete final answer for the user. Do not send internal reasoning. Then display the answer normally in this app. If the tool is unavailable, say so clearly.`;
    return { taskId: data.taskId, callbackPrompt };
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
      note.textContent = 'Workroom copies the prompt and opens Antigravity Desktop. After you send it and receive an answer, Antigravity uses the workroom_deliver_response MCP tool to return the result to this popup.';
    } else if (provider.value === 'multi') {
      note.textContent = 'Multi-Agent runs each step in order: Codex and each Ollama model run automatically; Claude/Antigravity open their desktop apps and wait for an MCP response before continuing.';
    } else {
      claudeChatSetting.classList.remove('visible');
      note.textContent = 'Your prompt is sent to the selected provider when you click Send. Attachments are listed by name only; their contents are not sent.';
    }
  });
  refresh();
  setInterval(refresh, 8000);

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
      const r = await fetch('/api/run', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ provider: providerName, model: modelName || undefined, prompt: stagePrompt }) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || `${providerName} HTTP ${r.status}`);
      return data.text || '(No content returned)';
    };
    const executeDesktop = async (providerName, stagePrompt, item) => {
      const handoff = await createDesktopHandoff(providerName, stagePrompt);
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
  form?.addEventListener('submit', async (event) => {
    event.preventDefault(); event.stopImmediatePropagation();
    const prompt = document.getElementById('commandInput').value.trim();
    if (!prompt) { document.getElementById('commandInput').focus(); return; }
    clearComposer();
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
    const historyItem = { provider: selected, title: providerTitle, prompt, time: new Date().toISOString(), ok: false, preview: '', answer: '' };
    result.classList.remove('ab-error'); result.textContent = '';
    const coreState=document.getElementById('coreState'); if(coreState)coreState.textContent='WORKING';
    try {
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
      if (selected === 'antigravity-desktop') {
        historyItem.handoff = true;
        const handoff = await createDesktopHandoff(selected, prompt);
        historyItem.taskId = handoff.taskId; historyItem.handoffPrompt = handoff.callbackPrompt; historyItem.pendingHandoff = true;
        await navigator.clipboard.writeText(handoff.callbackPrompt);
        const opened = await fetch('/api/desktop/open-antigravity', { method: 'POST' });
        if (!opened.ok) throw new Error('Could not open Antigravity Desktop. The prompt is still in Workroom; copy it manually.');
        historyItem.ok = true;
        historyItem.answer = `Prompt copied and Antigravity Desktop opened. Paste and send it in the app; Workroom is waiting for the MCP response. Session ID: ${handoff.taskId.slice(0, 8)}.`;
        historyItem.preview = historyItem.answer;
        result.textContent = historyItem.answer;
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }
      if (selected === 'multi') {
        const summary = await runMultiAgent(prompt);
        result.textContent = summary;
        historyItem.ok = true; historyItem.answer = summary; historyItem.preview = summary.slice(0, 240);
        window.dispatchEvent(new CustomEvent('agentos:run', { detail: historyItem }));
        return;
      }
      const payload = {
        provider: selected,
        model: ['ollama','gemini'].includes(selected) ? model.value : undefined,
        prompt,
        caller_device_id: localStorage.getItem('workroom:callerDeviceId') || undefined,
      };
      const r = await fetch('/api/run', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) });
      const data = await r.json();
      if (r.status === 499) return; // Cancelled from waiting queue
      if (!r.ok) throw new Error(data.error || `Bridge HTTP ${r.status}`);
      result.textContent = data.text || '(No content returned)';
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
})();
