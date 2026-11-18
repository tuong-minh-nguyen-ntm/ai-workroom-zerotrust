/* Workroom Customization & Security Enforcement:
   1. Clean Main Screen: Only Prompt Composer (#promptComposer) and Agent Interface (.spherepanel + .output-pane).
   2. Status Indicator: Removed "WORKSPACE · ... OLLAMA 6 MODELS ..."; keeps ONLY green "READY" and orange "WORKING" pushed to top-right corner.
   3. "New task" button replaced with "＋ New conversation" (starts a fresh conversation & resets Agent output stage).
   4. Only GEMINI and AI LOCAL are available; Claude, Codex, Antigravity, and Multi-Agent are locked and hidden.
   5. Slash '/' in prompt bar (#commandInput) allows both selecting existing skills AND adding new skills directly (+ Thêm Skill mới / 📁 Tải từ file).
   6. Automations are locked and hidden for users without Administrator role.
   7. Real-time Telemetry Pill (RAM, Temp °C, Used SSD) at LOCAL WORKSPACE + 2 Hamburger channels (Kết nối Tailscale & Quản lý người dùng). */
(() => {
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  let activeCallerId = localStorage.getItem('workroom:callerDeviceId') || 'macbook-pro-m4-pro';
  let currentIsAdmin = true;

  // Remove any old v1 console drawer
  document.getElementById('lai-fab')?.remove();
  document.getElementById('lai-drawer')?.remove();

  // =========================================================================
  // CSS ENFORCEMENT
  // =========================================================================
  const style = document.createElement('style');
  style.textContent = `
    /* 1. Main screen: ONLY show Agent Interface (.workroom-layout / .spherepanel / .output-pane) and Prompt Bar (#promptComposer) */
    #agentBridge, #workroomHome, #taskBoard, #taskCount, #wfWrap {
      display: none !important;
    }
    /* Hide Skills & Research tabs from top nav since Skills live inside '/' prompt bar */
    #nav button[data-view="skills"],
    #nav button[data-view="research"] {
      display: none !important;
    }
    /* Lock & hide Automation features for non-admin users */
    body.non-admin-user #nav,
    body.non-admin-user #nav button[data-view="automations"],
    body.non-admin-user #view-automations,
    body.non-admin-user #approvalSeg,
    body.non-admin-user #editAutoModal {
      display: none !important;
      pointer-events: none !important;
    }

    /* 2. Lock & hide all agents except GEMINI and AI LOCAL */
    #agentChips button[data-pick-agent]:not([data-pick-agent="gemini"]):not([data-pick-agent="local"]) {
      display: none !important;
      pointer-events: none !important;
    }

    /* 3. Status indicator: ONLY "READY" (green) or "WORKING" (orange) at top-right corner of Agent panel */
    #connectionSummary {
      display: none !important;
    }
    .spherepanel .corestatus {
      top: 56px !important;
      right: 18px !important;
      left: auto !important;
      width: auto !important;
      justify-content: flex-end !important;
      z-index: 6 !important;
      pointer-events: none;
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

    /* 4. Slash '/' Skill Creator & Actions inside #slashPicker */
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

    /* 5. Real-time Telemetry Pill at LOCAL WORKSPACE */
    .statuspill.telemetry-pill {
      display:flex; align-items:center; gap:9px; padding:5px 12px; cursor:pointer; user-select:none;
      border:1px solid #3c4a32; background:rgba(20,26,16,.92); border-radius:99px;
      font:600 10px var(--mono, ui-monospace, monospace); color:#cbe89e; letter-spacing:.35px;
      box-shadow:inset 0 1px 0 rgba(255,255,255,.06), 0 4px 14px rgba(0,0,0,.35);
      transition:border-color .2s, transform .18s, box-shadow .2s;
    }
    .statuspill.telemetry-pill:hover { border-color:#8cae67; transform:translateY(-1px); color:#fff; }
    .telemetry-seg { display:inline-flex; align-items:center; gap:5px; white-space:nowrap; }
    .telemetry-seg b { color:#9da88d; font-weight:500; }
    .telemetry-seg span { color:#e7f8c8; font-weight:700; }
    .telemetry-sep { width:1px; height:11px; background:#35402c; display:inline-block; }
    .telemetry-pop {
      display:none; position:absolute; right:44px; top:46px; width:300px; padding:12px 14px;
      background:#161411; border:1px solid #3d362e; border-radius:12px; z-index:35;
      box-shadow:0 20px 48px rgba(0,0,0,.8), inset 0 1px 0 rgba(255,255,255,.06);
      font:11px/1.55 var(--mono, ui-monospace, monospace); color:#d6cec3;
    }
    .telemetry-pop.open { display:block; animation:menuPop .2s cubic-bezier(.16,1,.3,1); }
    .telemetry-pop-title { font-weight:700; color:#cbe89e; font-size:10px; letter-spacing:.6px; margin-bottom:8px; display:flex; justify-content:space-between; }
    .telemetry-pop-row { display:flex; justify-content:space-between; padding:4px 0; border-bottom:1px solid #26211c; }
    .telemetry-pop-row:last-child { border-bottom:0; }

    /* 6. Tailscale & User Management Views */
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
  // 1. TOP-RIGHT STATUS: ONLY "READY" (GREEN) & "WORKING" (ORANGE)
  // =========================================================================
  const coreState = document.getElementById('coreState');
  if (coreState) {
    // Strip "● WORKSPACE · " sibling text nodes inside parent span
    const parentSpan = coreState.parentElement;
    if (parentSpan) {
      [...parentSpan.childNodes].forEach(node => {
        if (node !== coreState) node.remove();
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
  // 2. RESTRICT AGENTS TO ONLY "GEMINI" AND "AI LOCAL"
  // =========================================================================
  const agentViewSelect = document.getElementById('agentView');
  const abProviderSelect = document.getElementById('ab-provider');
  const agentChips = document.getElementById('agentChips');

  function enforceAllowedAgents() {
    // Clean #ab-provider options to only ollama & gemini
    if (abProviderSelect) {
      [...abProviderSelect.options].forEach(opt => {
        if (!['ollama', 'gemini'].includes(opt.value)) opt.remove();
      });
    }
    // Clean #agentView options to only local & gemini
    if (agentViewSelect) {
      [...agentViewSelect.options].forEach(opt => {
        if (!['local', 'gemini'].includes(opt.value)) opt.remove();
      });
      if (!['local', 'gemini'].includes(agentViewSelect.value)) {
        agentViewSelect.value = 'local';
        try { localStorage.setItem('agentos:agentView', JSON.stringify('local')); } catch {}
        agentViewSelect.dispatchEvent(new Event('change', { bubbles: true }));
      }
    }
    // Relabel chip "LOCAL AGENT" -> "AI LOCAL"
    const localChipSpan = agentChips?.querySelector('button[data-pick-agent="local"] span');
    if (localChipSpan && localChipSpan.textContent !== 'AI LOCAL') {
      localChipSpan.textContent = 'AI LOCAL';
    }
    const coreWord = document.getElementById('coreWord');
    if (coreWord && coreWord.textContent === 'LOCAL AGENT') {
      coreWord.textContent = 'AI LOCAL';
    }
    // Ensure model selector button is always shown for Gemini & AI Local
    const modelWrap = document.getElementById('modelBtn')?.closest('.model');
    if (modelWrap) modelWrap.hidden = false;
  }

  if (agentChips) {
    new MutationObserver(enforceAllowedAgents).observe(agentChips, { childList: true, subtree: true });
  }
  enforceAllowedAgents();
  setTimeout(enforceAllowedAgents, 150);

  // =========================================================================
  // 3. REPLACE "New task" WITH "＋ New conversation"
  // =========================================================================
  const newTaskBtn = document.getElementById('newTask');
  if (newTaskBtn) {
    newTaskBtn.innerHTML = '＋ &nbsp; New conversation';
    newTaskBtn.setAttribute('aria-label', 'Start a new conversation');
    newTaskBtn.title = 'Bắt đầu cuộc hội thoại mới';
    newTaskBtn.addEventListener('click', async e => {
      e.stopImmediatePropagation();
      e.preventDefault();
      // 1. Clear prompt input & attachments
      const cmd = document.getElementById('commandInput');
      if (cmd) {
        cmd.value = '';
        cmd.style.height = 'auto';
        cmd.dispatchEvent(new Event('input', { bubbles: true }));
      }
      document.querySelectorAll('#attachList .chip .x').forEach(btn => btn.click());
      // 2. Clear current Agent output pane to start a clean conversation view
      const answerStack = document.getElementById('answerStack');
      const outputPane = document.querySelector('.output-pane');
      const outputEmpty = document.getElementById('outputEmpty');
      const outputCount = document.getElementById('outputCount');
      if (answerStack) answerStack.innerHTML = '';
      if (outputEmpty) outputEmpty.hidden = false;
      if (outputCount) outputCount.textContent = 'READY';
      if (outputPane) outputPane.hidden = true;
      // 3. Create a new conversation session in backend SQLite
      try {
        const r = await fetch('/api/v1/conversations', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ title: 'New conversation' }),
        });
        if (r.ok) {
          const conv = await r.json();
          localStorage.setItem('workroom:activeConversationId', conv.id);
        }
      } catch {}
      cmd?.focus();
      showToast('Đã mở cuộc hội thoại mới (New conversation)');
    }, true);
  }

  // =========================================================================
  // 4. ADD SKILLS VIA "/" IN THE PROMPT BAR (#commandInput / #slashPicker)
  // =========================================================================
  const commandInput = document.getElementById('commandInput');
  const slashPicker = document.getElementById('slashPicker');
  const skillFileInput = document.getElementById('skillFileInput');
  const modalBack = document.getElementById('modalback');
  const modal = document.getElementById('modal');

  function readLocalSkills() {
    try {
      return JSON.parse(localStorage.getItem('agentos:skillsLocal')) || [
        { id: 'summarize', name: 'Summarize and extract actions', prompt: 'Summarize the content below as: 1) key points, 2) action items, 3) open questions. Clearly identify any inferences.' },
        { id: 'compare', name: 'Compare options', prompt: 'Compare the options by goals, pros and cons, cost, and risks. End with a reasoned recommendation.' },
        { id: 'research', name: 'Quick research', prompt: 'Research the topic below. Distinguish known facts from assumptions, list questions to verify, and provide a concise conclusion.' },
      ];
    } catch {
      return [];
    }
  }

  function registerSkillInWorkroom(name, promptText) {
    // Sync into workroom.js internal closure via synthetic JSON file drop on #skillFileInput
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
    // Fallback direct localStorage write
    const list = readLocalSkills();
    const existing = list.find(s => s.name.toLowerCase() === name.toLowerCase());
    if (existing) existing.prompt = promptText;
    else list.push({ id: crypto.randomUUID(), name, prompt: promptText, source: 'local' });
    localStorage.setItem('agentos:skillsLocal', JSON.stringify(list));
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
    // Append the "+ Thêm Skill mới" & "📁 Tải Skill từ file" action footer inside #slashPicker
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
  // 5. COMPACT REAL-TIME TELEMETRY AT "LOCAL WORKSPACE" (.statuspill)
  // =========================================================================
  const pill = document.querySelector('.topright .statuspill');
  const topright = document.querySelector('.topright');
  let pop = null;

  if (pill && topright) {
    pill.classList.add('telemetry-pill');
    pill.title = 'Số liệu hệ thống thời gian thực (Bấm để xem chi tiết RAM, Nhiệt độ chip M4 Pro, Dung lượng SSD)';
    pill.innerHTML = `
      <i></i>
      <span class="telemetry-seg"><b>RAM</b><span id="tp-ram">--/--GB</span></span>
      <span class="telemetry-sep"></span>
      <span class="telemetry-seg"><b>TEMP</b><span id="tp-temp">--.-°C</span></span>
      <span class="telemetry-sep"></span>
      <span class="telemetry-seg"><b>SSD</b><span id="tp-ssd">--/--GB</span></span>
    `;

    pop = document.createElement('div');
    pop.className = 'telemetry-pop';
    pop.id = 'telemetryPop';
    pop.innerHTML = `
      <div class="telemetry-pop-title"><span>● M4 PRO · REAL-TIME TELEMETRY</span><span id="tp-state">NORMAL</span></div>
      <div class="telemetry-pop-row"><span>RAM đã dùng / Tổng</span><b id="tp-ram-detail">--</b></div>
      <div class="telemetry-pop-row"><span>Nhiệt độ SoC (TB / Đỉnh)</span><b id="tp-temp-detail">--</b></div>
      <div class="telemetry-pop-row"><span>Dung lượng SSD đã dùng</span><b id="tp-ssd-detail">--</b></div>
      <div class="telemetry-pop-row"><span>Dung lượng SSD còn trống</span><b id="tp-ssd-free">--</b></div>
      <div class="telemetry-pop-row"><span>Swap / CPU Load</span><b id="tp-swap-cpu">--</b></div>
      <div class="telemetry-pop-row"><span>Model trong VRAM</span><b id="tp-model">Không có</b></div>
    `;
    topright.appendChild(pop);

    pill.addEventListener('click', e => {
      e.stopPropagation();
      pop.classList.toggle('open');
      document.getElementById('overflowMenu')?.classList.remove('open');
    });
    document.addEventListener('click', e => {
      if (pop && !pop.contains(e.target) && !pill.contains(e.target)) {
        pop.classList.remove('open');
      }
    });
  }

  async function refreshTelemetry() {
    try {
      const r = await fetch('/api/v1/system/metrics', { cache: 'no-store' });
      if (!r.ok) return;
      const m = await r.json();
      const ramUsed = m.memory?.used_gb ?? 0;
      const ramTot = m.memory?.total_gb ?? 48;
      const ramPct = m.memory?.used_percent ?? 0;
      const tempC = m.temperature?.celsius;
      const tempMax = m.temperature?.max_celsius;
      const ssdUsed = m.storage?.used_gb ?? 0;
      const ssdTot = m.storage?.total_gb ?? 460;
      const ssdFree = m.storage?.free_gb ?? 0;
      const ssdPct = m.storage?.used_percent ?? 0;

      const elRam = document.getElementById('tp-ram');
      const elTemp = document.getElementById('tp-temp');
      const elSsd = document.getElementById('tp-ssd');
      if (elRam) elRam.textContent = `${ramUsed}/${ramTot}GB (${ramPct}%)`;
      if (elTemp) elTemp.textContent = tempC != null ? `${tempC}°C` : 'N/A';
      if (elSsd) elSsd.textContent = `${ssdUsed}/${ssdTot}GB`;

      const elState = document.getElementById('tp-state');
      if (elState) elState.textContent = String(m.memory_state || 'normal').toUpperCase();
      const elRamDet = document.getElementById('tp-ram-detail');
      if (elRamDet) elRamDet.textContent = `${ramUsed} GB / ${ramTot} GB (${ramPct}%)`;
      const elTempDet = document.getElementById('tp-temp-detail');
      if (elTempDet) elTempDet.textContent = tempC != null ? `${tempC}°C (Max ${tempMax}°C · ${m.temperature?.sensors} cảm biến)` : 'N/A';
      const elSsdDet = document.getElementById('tp-ssd-detail');
      if (elSsdDet) elSsdDet.textContent = `${ssdUsed} GB / ${ssdTot} GB (${ssdPct}%)`;
      const elSsdFree = document.getElementById('tp-ssd-free');
      if (elSsdFree) elSsdFree.textContent = `${ssdFree} GB trống`;
      const elSwapCpu = document.getElementById('tp-swap-cpu');
      if (elSwapCpu) elSwapCpu.textContent = `Swap ${m.memory?.swap?.used_mb ?? 0}MB · CPU ${m.cpu?.percent ?? 0}%`;
      const elModel = document.getElementById('tp-model');
      if (elModel) elModel.textContent = (m.resident_models || []).map(x => x.name).join(', ') || 'Không có';
    } catch {}
  }

  refreshTelemetry();
  setInterval(refreshTelemetry, 2500);

  // =========================================================================
  // 6. 3-LINES HAMBURGER MENU (#overflowMenu):
  //    ONLY 2 CHANNELS: "Kết nối Tailscale" & "Quản lý người dùng"
  //    + LOCK & HIDE AUTOMATIONS FOR NON-ADMINS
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
            <p>Quản lý mạng Mesh VPN nội bộ. Quyền Bật / Tắt thủ công Tailscale và tính năng Automation chỉ cấp riêng cho <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b>.</p>
          </div>
          <div class="head-actions">
            <label style="font:11px var(--mono);color:#a49d95;display:flex;align-items:center;gap:6px">
              Thiết bị đang thao tác:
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
          <div class="panel stat"><div class="statlabel">ĐỊA CHỈ IP</div><div class="statval" id="ts-st-ip" style="font-size:18px">--</div><div class="statfoot" id="ts-st-lan">LAN IP: --</div></div>
          <div class="panel stat"><div class="statlabel">THIẾT BỊ TRỰC TUYẾN</div><div class="statval" id="ts-st-online">0</div><div class="statfoot">Trong mạng Tailscale</div></div>
          <div class="panel stat"><div class="statlabel">QUYỀN THIẾT BỊ HIỆN TẠI</div><div class="statval" id="ts-st-role" style="font-size:18px">--</div><div class="statfoot" id="ts-st-caller">--</div></div>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DANH SÁCH KẾT NỐI TRONG MẠNG TAILSCALE</span><small>CHỈ 2 THIẾT BỊ ADMIN ĐƯỢC ĐIỀU KHIỂN</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="ts-conn-table">
              <thead><tr><th>Thiết bị / Người dùng</th><th>Model</th><th>Địa chỉ IP / Hostname</th><th>Trạng thái</th><th>Vai trò & Quyền Bật/Tắt</th></tr></thead>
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
            <p>Quản lý danh sách người dùng và phân quyền truy cập Tailscale. Chỉ <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b> giữ quyền Quản trị viên (Admin).</p>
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
            🔒 <b>Chính sách bảo mật:</b> Quyền Quản trị viên (được phép bật/tắt thủ công Tailscale và dùng Automation) được khóa cứng cho <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max (n2dVtrEv6s11CNTRL / 16prm)</b>.
          </small>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DANH SÁCH NGƯỜI DÙNG & PHÂN QUYỀN</span><small id="usr-count-label">0 NGƯỜI DÙNG</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="usr-table">
              <thead><tr><th>Người dùng</th><th>Device ID</th><th>Thiết bị</th><th>Quyền hạn</th><th>Quyền Bật/Tắt & Automation</th><th>Trạng thái truy cập</th><th>Thao tác (Admin)</th></tr></thead>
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
    if (!currentIsAdmin && document.getElementById('view-automations')?.classList.contains('active')) {
      switchCustomView('home');
    }
  }

  async function refreshTailscaleUI(noticeText = null, isWarn = false) {
    try {
      const r = await fetch(`/api/v1/tailscale/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();

      const callerSel = document.getElementById('ts-caller-select');
      if (callerSel) {
        callerSel.innerHTML = (d.devices || []).map(dev =>
          `<option value="${esc(dev.id)}" ${dev.id === activeCallerId ? 'selected' : ''}>${esc(dev.display_name)} (${dev.is_admin ? 'ADMIN' : 'USER'})</option>`
        ).join('');
      }

      const isAdmin = !!d.caller?.is_admin;
      applyAdminRoleUI(isAdmin);
      const isRunning = !!d.running || !!d.manual_state;

      const stState = document.getElementById('ts-st-state');
      if (stState) stState.textContent = d.running ? 'CONNECTED' : (d.manual_state ? 'MANUAL ON' : 'STOPPED');
      const stCli = document.getElementById('ts-st-cli');
      if (stCli) stCli.textContent = d.cli_available ? `Backend: ${d.backend_state}` : 'Chưa cài Tailscale CLI (Lưu trạng thái điều khiển)';
      const stIp = document.getElementById('ts-st-ip');
      if (stIp) stIp.textContent = d.tailscale_ip || d.lan_ip || '127.0.0.1';
      const stLan = document.getElementById('ts-st-lan');
      if (stLan) stLan.textContent = `LAN IP: ${d.lan_ip}`;
      const stOnline = document.getElementById('ts-st-online');
      if (stOnline) stOnline.textContent = `${d.online_count} / ${(d.devices || []).length}`;
      const stRole = document.getElementById('ts-st-role');
      if (stRole) stRole.textContent = isAdmin ? 'QUẢN TRỊ VIÊN' : 'THÀNH VIÊN';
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
          desc.innerHTML = `Thiết bị <b>${esc(d.caller.display_name)}</b> có quyền <b>Quản trị viên</b>. Bạn được phép Bật hoặc Tắt thủ công Tailscale và sử dụng Automation. (Trạng thái hiện tại: <b>${isRunning ? 'ĐANG BẬT' : 'ĐANG TẮT'}</b>)`;
        } else {
          desc.innerHTML = `<span style="color:#f2ada8">🔒 Thiết bị <b>${esc(d.caller.display_name)}</b> không có vai trò Quản trị viên — Đã khóa nút Bật/Tắt Tailscale và ẩn tính năng Automation. Chỉ <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b> có quyền Quản trị viên.</span>`;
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
            <td><b>${esc(dev.display_name)}</b> ${dev.is_self ? '<span class="ts-badge admin">Máy chủ này</span>' : ''}</td>
            <td>${esc(dev.device_model)}</td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc((dev.ips || []).join(', ') || dev.hostname)}</td>
            <td><span class="ts-badge ${dev.online ? 'online' : 'offline'}">${dev.online ? '● ONLINE' : '○ OFFLINE'}</span></td>
            <td>
              <span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ QUẢN TRỊ VIÊN (Được Bật/Tắt)' : 'THÀNH VIÊN (Đã khóa Bật/Tắt & Automation)'}</span>
            </td>
          </tr>
        `).join('');
      }

      const usrLbl = document.getElementById('usr-count-label');
      if (usrLbl) usrLbl.textContent = `${(d.devices || []).length} THIẾT BỊ · 2 QUẢN TRỊ VIÊN CỐ ĐỊNH`;
      const usrTb = document.querySelector('#usr-table tbody');
      if (usrTb) {
        usrTb.innerHTML = (d.devices || []).map(dev => `
          <tr>
            <td><b>${esc(dev.display_name)}</b></td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc(dev.id)}</td>
            <td>${esc(dev.device_model)}</td>
            <td><span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ QUẢN TRỊ VIÊN' : 'THÀNH VIÊN'}</span></td>
            <td>${dev.can_toggle_tailscale ? '<span style="color:#cbe89e;font-weight:600">✔ Toàn quyền (Tailscale & Automation)</span>' : '<span style="color:#a49d95">✖ Đã khóa & ẩn</span>'}</td>
            <td><span class="ts-badge ${dev.blocked ? 'offline' : 'online'}">${dev.blocked ? 'ĐÃ KHÓA' : 'HOẠT ĐỘNG'}</span></td>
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

  refreshTailscaleUI();
})();
