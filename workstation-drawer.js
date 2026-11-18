/* Non-destructive LocalAI Workstation Drawer (/api/v1 UI for Chat SSE, Models, RAG Documents, Agents, System Dashboard & Settings).
   Preserves 100% of existing index.html, workroom.js and bridge-client.js behavior. All model/user outputs are escaped (no raw HTML injection). */
(() => {
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  let activeConvId = null;
  let activeReqId = null;
  let abortCtrl = null;

  const css = document.createElement('style');
  css.textContent = `
    #lai-fab { position:fixed; bottom:18px; left:18px; z-index:9998; background:#0f172a; color:#f8fafc; border:1px solid #334155; border-radius:999px; padding:9px 16px; font:600 13px/1.2 -apple-system,BlinkMacSystemFont,sans-serif; cursor:pointer; box-shadow:0 8px 24px rgba(0,0,0,.35); display:flex; align-items:center; gap:8px; }
    #lai-fab:hover { background:#1e293b; }
    #lai-fab .dot { width:8px; height:8px; border-radius:50%; background:#22c55e; }
    #lai-drawer { position:fixed; inset:0; z-index:9999; background:rgba(2,6,23,.65); backdrop-filter:blur(4px); display:none; align-items:center; justify-content:center; font:13px/1.45 -apple-system,BlinkMacSystemFont,sans-serif; color:#e2e8f0; }
    #lai-drawer.open { display:flex; }
    #lai-card { width:min(1160px,95vw); height:min(820px,91vh); background:#0f172a; border:1px solid #334155; border-radius:14px; display:flex; flex-direction:column; overflow:hidden; box-shadow:0 24px 64px rgba(0,0,0,.6); }
    #lai-top { display:flex; align-items:center; justify-content:space-between; padding:12px 18px; background:#020617; border-bottom:1px solid #1e293b; }
    #lai-tabs { display:flex; gap:6px; flex-wrap:wrap; }
    #lai-tabs button { background:#1e293b; color:#cbd5e1; border:1px solid #334155; border-radius:8px; padding:6px 12px; cursor:pointer; font-weight:600; font-size:12px; }
    #lai-tabs button.active { background:#2563eb; color:#fff; border-color:#3b82f6; }
    #lai-body { flex:1; overflow:auto; padding:16px 18px; }
    .lai-pane { display:none; height:100%; }
    .lai-pane.active { display:block; }
    .lai-row { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:10px; }
    .lai-input, .lai-select, .lai-textarea { background:#020617; color:#f8fafc; border:1px solid #334155; border-radius:8px; padding:7px 10px; font:inherit; }
    .lai-textarea { width:100%; min-height:70px; resize:vertical; }
    .lai-btn { background:#2563eb; color:#fff; border:none; border-radius:8px; padding:7px 13px; cursor:pointer; font-weight:600; font-size:12px; }
    .lai-btn.sec { background:#334155; }
    .lai-btn.warn { background:#dc2626; }
    .lai-table { width:100%; border-collapse:collapse; font-size:12px; margin-top:8px; }
    .lai-table th, .lai-table td { border-bottom:1px solid #1e293b; padding:8px; text-align:left; }
    .lai-badge { display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px; background:#1e293b; color:#93c5fd; }
    .lai-badge.ok { background:#064e3b; color:#6ee7b7; }
    .lai-pre { background:#020617; border:1px solid #1e293b; border-radius:8px; padding:10px; white-space:pre-wrap; word-break:break-word; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; max-height:360px; overflow:auto; }
    .lai-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:12px; margin-bottom:14px; }
    .lai-stat { background:#020617; border:1px solid #1e293b; border-radius:10px; padding:12px; }
    .lai-stat h4 { margin:0 0 6px; font-size:11px; text-transform:uppercase; color:#94a3b8; }
    .lai-stat div { font-size:18px; font-weight:700; color:#f8fafc; }
  `;
  document.head.appendChild(css);

  const fab = document.createElement('button');
  fab.id = 'lai-fab';
  fab.innerHTML = '<span class="dot"></span><span>LocalAI Workstation · v1 Console</span>';
  document.body.appendChild(fab);

  const drawer = document.createElement('div');
  drawer.id = 'lai-drawer';
  drawer.innerHTML = `
    <div id="lai-card">
      <div id="lai-top">
        <div id="lai-tabs">
          <button data-tab="chat" class="active">1. Chat SSE & History</button>
          <button data-tab="models">2. Model Center</button>
          <button data-tab="docs">3. Document Center (RAG)</button>
          <button data-tab="agents">4. Agent Center</button>
          <button data-tab="system">5. System Dashboard</button>
          <button data-tab="settings">6. Settings</button>
        </div>
        <button class="lai-btn sec" id="lai-close">Đóng ✕</button>
      </div>
      <div id="lai-body">
        <!-- CHAT PANE -->
        <div class="lai-pane active" id="pane-chat">
          <div class="lai-row">
            <select id="lai-conv-list" class="lai-select" style="min-width:220px"></select>
            <button class="lai-btn sec" id="lai-conv-new">+ Hội thoại mới</button>
            <button class="lai-btn warn" id="lai-conv-del">Xóa hội thoại</button>
            <select id="lai-chat-model" class="lai-select"><option value="auto">Model: Auto Router</option></select>
            <label><input type="checkbox" id="lai-chat-rag"> Dùng RAG</label>
          </div>
          <div id="lai-chat-log" class="lai-pre" style="height:430px;max-height:430px;margin-bottom:10px">Chọn hoặc tạo hội thoại để bắt đầu chat streaming qua FastAPI (/api/v1/chat/completions)...</div>
          <div id="lai-chat-cites" style="font-size:12px;color:#93c5fd;margin-bottom:8px"></div>
          <div class="lai-row">
            <input id="lai-chat-in" class="lai-input" style="flex:1" placeholder="Nhập tin nhắn (Enter để gửi, hỗ trợ SSE streaming & RAG citations)...">
            <button class="lai-btn" id="lai-chat-send">Gửi</button>
            <button class="lai-btn warn" id="lai-chat-stop" disabled>Dừng</button>
          </div>
        </div>
        <!-- MODELS PANE -->
        <div class="lai-pane" id="pane-models">
          <div class="lai-row">
            <button class="lai-btn sec" id="lai-models-refresh">Làm mới trạng thái</button>
            <span id="lai-models-note" style="color:#94a3b8">Chính sách: Tối đa 1 LLM lớn resident tại một thời điểm trên 48GB Unified Memory.</span>
          </div>
          <table class="lai-table" id="lai-models-tbl"><thead><tr><th>Model Tag</th><th>Arch / Quant</th><th>Context (Configured/Max)</th><th>Disk / VRAM</th><th>Roles</th><th>State</th><th>Thao tác</th></tr></thead><tbody></tbody></table>
        </div>
        <!-- DOCS PANE -->
        <div class="lai-pane" id="pane-docs">
          <div class="lai-row">
            <input type="file" id="lai-doc-file" class="lai-input" accept=".pdf,.docx,.txt,.md,.csv,.xlsx">
            <button class="lai-btn" id="lai-doc-up">Upload & Index (bge-m3)</button>
            <input id="lai-doc-q" class="lai-input" style="flex:1" placeholder="Tìm thử hybrid (FTS5 + sqlite-vec)...">
            <button class="lai-btn sec" id="lai-doc-search">Search</button>
          </div>
          <div id="lai-doc-hits" class="lai-pre" style="display:none;margin-bottom:10px"></div>
          <table class="lai-table" id="lai-docs-tbl"><thead><tr><th>Tên file</th><th>Loại / Size</th><th>Trạng thái</th><th>Chunks</th><th>Embedding</th><th>Thao tác</th></tr></thead><tbody></tbody></table>
        </div>
        <!-- AGENTS PANE -->
        <div class="lai-pane" id="pane-agents">
          <div class="lai-row">
            <select id="lai-ag-type" class="lai-select">
              <option value="coding">Coding Agent (Read-only / Diff Approval)</option>
              <option value="research">Research Agent (Local RAG + Knowledge)</option>
              <option value="automation">Automation Agent (Multi-step Workflow)</option>
            </select>
            <select id="lai-ag-action" class="lai-select">
              <option value="analyze">Phân tích / Trả lời</option>
              <option value="list_files">Liệt kê file workspace</option>
              <option value="search_code">Tìm kiếm code</option>
            </select>
            <input id="lai-ag-path" class="lai-input" placeholder="File path hoặc từ khóa tìm kiếm (tùy chọn)">
            <button class="lai-btn" id="lai-ag-run">Chạy Agent</button>
          </div>
          <textarea id="lai-ag-prompt" class="lai-textarea" placeholder="Nhập yêu cầu cho Agent..."></textarea>
          <div id="lai-ag-out" class="lai-pre" style="margin-top:10px;height:420px;max-height:420px">Kết quả và lịch sử task sẽ hiển thị tại đây.</div>
        </div>
        <!-- SYSTEM PANE -->
        <div class="lai-pane" id="pane-system">
          <div class="lai-row">
            <button class="lai-btn sec" id="lai-sys-refresh">Cập nhật Metrics</button>
            <button class="lai-btn sec" id="lai-sys-diag">Xuất Diagnostics (Sanitized)</button>
          </div>
          <div class="lai-grid" id="lai-sys-cards"></div>
          <div id="lai-sys-pre" class="lai-pre"></div>
        </div>
        <!-- SETTINGS PANE -->
        <div class="lai-pane" id="pane-settings">
          <div class="lai-row">
            <button class="lai-btn" id="lai-set-save">Lưu Settings</button>
            <button class="lai-btn warn" id="lai-set-reset">Khôi phục mặc định</button>
          </div>
          <textarea id="lai-set-json" class="lai-textarea" style="height:520px;font-family:ui-monospace,monospace"></textarea>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(drawer);

  const $ = sel => drawer.querySelector(sel);
  fab.onclick = () => { drawer.classList.add('open'); refreshAll(); };
  $('#lai-close').onclick = () => drawer.classList.remove('open');
  drawer.querySelectorAll('#lai-tabs button').forEach(btn => {
    btn.onclick = () => {
      drawer.querySelectorAll('#lai-tabs button').forEach(b => b.classList.remove('active'));
      drawer.querySelectorAll('.lai-pane').forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      $(`#pane-${btn.dataset.tab}`).classList.add('active');
    };
  });

  async function api(path, opts = {}) {
    const r = await fetch(path, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  }

  // ---- Chat & Conversations ----
  async function loadConvs() {
    const d = await api('/api/v1/conversations');
    const sel = $('#lai-conv-list');
    sel.innerHTML = '<option value="">-- Hội thoại mới --</option>' + (d.items || []).map(c => `<option value="${esc(c.id)}">${esc(c.title)}</option>`).join('');
    if (activeConvId) sel.value = activeConvId;
  }
  $('#lai-conv-list').onchange = async e => {
    activeConvId = e.target.value || null;
    if (!activeConvId) { $('#lai-chat-log').textContent = 'Hội thoại mới.'; return; }
    const c = await api(`/api/v1/conversations/${activeConvId}`);
    $('#lai-chat-log').textContent = (c.messages || []).map(m => `[${m.role.toUpperCase()}${m.model ? ' · ' + m.model : ''}]\n${m.content}`).join('\n\n---\n\n');
  };
  $('#lai-conv-new').onclick = () => { activeConvId = null; $('#lai-conv-list').value = ''; $('#lai-chat-log').textContent = 'Hội thoại mới.'; };
  $('#lai-conv-del').onclick = async () => {
    if (!activeConvId || !confirm('Xóa hội thoại này?')) return;
    await api(`/api/v1/conversations/${activeConvId}`, { method: 'DELETE' });
    activeConvId = null;
    await loadConvs();
    $('#lai-chat-log').textContent = 'Đã xóa hội thoại.';
  };

  async function sendChat() {
    const msg = $('#lai-chat-in').value.trim();
    if (!msg) return;
    $('#lai-chat-in').value = '';
    $('#lai-chat-cites').textContent = '';
    const log = $('#lai-chat-log');
    log.textContent += `\n\n[USER]\n${msg}\n\n[ASSISTANT]\n`;
    abortCtrl = new AbortController();
    $('#lai-chat-stop').disabled = false;
    try {
      const r = await fetch('/api/v1/chat/completions', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ conversation_id: activeConvId, message: msg, model: $('#lai-chat-model').value, use_rag: $('#lai-chat-rag').checked, stream: true }),
        signal: abortCtrl.signal
      });
      activeReqId = r.headers.get('x-request-id');
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split('\n\n');
        buf = parts.pop();
        for (const block of parts) {
          const ev = (block.match(/^event:\s*(.+)$/m) || [])[1];
          const dt = (block.match(/^data:\s*(.+)$/m) || [])[1];
          if (!ev || !dt) continue;
          const payload = JSON.parse(dt);
          if (ev === 'message_start') {
            activeConvId = payload.conversation_id;
            log.textContent += `(${payload.model} · ${payload.route_reason})\n`;
          } else if (ev === 'token') {
            log.textContent += payload.text;
            log.scrollTop = log.scrollHeight;
          } else if (ev === 'citations' && payload.items?.length) {
            $('#lai-chat-cites').textContent = 'Nguồn trích dẫn RAG: ' + payload.items.map(c => `[${c.n}] ${c.filename}${c.page ? ' tr.' + c.page : ''}`).join(' · ');
          } else if (ev === 'error') {
            log.textContent += `\n[LỖI: ${payload.message}]`;
          }
        }
      }
      await loadConvs();
    } catch (e) {
      log.textContent += `\n[Đã dừng / Lỗi: ${e.message}]`;
    } finally {
      $('#lai-chat-stop').disabled = true;
      activeReqId = null;
    }
  }
  $('#lai-chat-send').onclick = sendChat;
  $('#lai-chat-in').onkeydown = e => { if (e.key === 'Enter') sendChat(); };
  $('#lai-chat-stop').onclick = async () => {
    if (activeReqId) fetch(`/api/v1/chat/${activeReqId}/cancel`, { method: 'POST' }).catch(() => {});
    abortCtrl?.abort();
  };

  // ---- Models ----
  async function loadModels() {
    const d = await api('/api/v1/models');
    const chatSel = $('#lai-chat-model');
    const cur = chatSel.value || 'auto';
    chatSel.innerHTML = '<option value="auto">Model: Auto Router</option>' + (d.models || []).map(m => `<option value="${esc(m.name)}">${esc(m.name)}</option>`).join('');
    chatSel.value = cur;
    const tb = $('#lai-models-tbl tbody');
    tb.innerHTML = (d.models || []).map(m => {
      const gb = m.size_bytes ? (m.size_bytes / 1e9).toFixed(1) + ' GB' : '-';
      const vram = m.size_vram ? ' / VRAM ' + (m.size_vram / (1024 ** 3)).toFixed(1) + ' GB' : '';
      return `<tr>
        <td><b>${esc(m.name)}</b> ${m.pinned ? '<span class="lai-badge">📌 Pinned</span>' : ''}</td>
        <td>${esc(m.architecture || m.family || '-')} · ${esc(m.quantization || '-')}</td>
        <td>${esc(m.context_limit)} / ${esc(m.context_length || '-')}</td>
        <td>${esc(gb + vram)}</td>
        <td>${(m.roles || []).map(r => `<span class="lai-badge">${esc(r)}</span>`).join(' ') || '-'}</td>
        <td><span class="lai-badge ${m.state === 'loaded' ? 'ok' : ''}">${esc(m.state)}</span></td>
        <td>
          <button class="lai-btn" data-act="load" data-m="${esc(m.name)}">Load</button>
          <button class="lai-btn sec" data-act="unload" data-m="${esc(m.name)}">Unload</button>
          <button class="lai-btn sec" data-act="pin" data-m="${esc(m.name)}">${m.pinned ? 'Unpin' : 'Pin'}</button>
        </td>
      </tr>`;
    }).join('');
    tb.querySelectorAll('button').forEach(b => {
      b.onclick = async () => {
        try {
          await api(`/api/v1/models/${b.dataset.act}`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ model: b.dataset.m }) });
          await loadModels();
        } catch (e) { alert(e.message); }
      };
    });
  }
  $('#lai-models-refresh').onclick = loadModels;

  // ---- Documents (RAG) ----
  async function loadDocs() {
    const d = await api('/api/v1/documents');
    const tb = $('#lai-docs-tbl tbody');
    tb.innerHTML = (d.items || []).map(doc => `<tr>
      <td><b>${esc(doc.filename)}</b></td>
      <td>${esc(doc.mime)} · ${(doc.size_bytes / 1024).toFixed(1)} KB</td>
      <td><span class="lai-badge ${doc.status === 'indexed' ? 'ok' : ''}">${esc(doc.status)}</span> ${doc.error ? esc(doc.error) : ''}</td>
      <td>${esc(doc.chunk_count)}</td>
      <td>${esc(doc.embedding_model || '-')}</td>
      <td>
        <button class="lai-btn sec" data-re="${esc(doc.id)}">Re-index</button>
        <button class="lai-btn warn" data-del="${esc(doc.id)}">Xóa</button>
      </td>
    </tr>`).join('');
    tb.querySelectorAll('[data-re]').forEach(b => b.onclick = async () => { await api(`/api/v1/documents/${b.dataset.re}/reindex`, { method: 'POST' }); loadDocs(); });
    tb.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { if (confirm('Xóa tài liệu này khỏi RAG index?')) { await api(`/api/v1/documents/${b.dataset.del}`, { method: 'DELETE' }); loadDocs(); } });
  }
  $('#lai-doc-up').onclick = async () => {
    const f = $('#lai-doc-file').files[0];
    if (!f) return alert('Chọn một file trước.');
    const fd = new FormData();
    fd.append('file', f);
    try {
      await api('/api/v1/documents?sync=true', { method: 'POST', body: fd });
      $('#lai-doc-file').value = '';
      await loadDocs();
    } catch (e) { alert(e.message); }
  };
  $('#lai-doc-search').onclick = async () => {
    const q = $('#lai-doc-q').value.trim();
    if (!q) return;
    const d = await api('/api/v1/search', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ query: q }) });
    const box = $('#lai-doc-hits');
    box.style.display = 'block';
    box.textContent = (d.items || []).map((h, i) => `[${i + 1}] ${h.filename} (chunk ${h.chunk_index}, score ${h.score}, ${h.match})\n${h.text}`).join('\n\n---\n\n') || 'Không tìm thấy đoạn phù hợp.';
  };

  // ---- Agents ----
  $('#lai-ag-run').onclick = async () => {
    const agent = $('#lai-ag-type').value;
    const action = $('#lai-ag-action').value;
    const pathOrQ = $('#lai-ag-path').value.trim();
    const prompt = $('#lai-ag-prompt').value.trim();
    const out = $('#lai-ag-out');
    out.textContent = `Đang chạy ${agent} agent...`;
    try {
      const payload = { action, prompt };
      if (action === 'search_code') payload.query = pathOrQ || prompt;
      else if (pathOrQ) payload.path = pathOrQ;
      const t = await api(`/api/v1/agents/${agent}/run`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload) });
      out.textContent = `Task ID: ${t.id} · Trạng thái: ${t.status}\nCác bước: ${JSON.stringify(t.steps)}\n\n${t.result || t.error || ''}`;
    } catch (e) { out.textContent = `Lỗi: ${e.message}`; }
  };

  // ---- System Dashboard ----
  async function loadSystem() {
    const m = await api('/api/v1/system/metrics');
    $('#lai-sys-cards').innerHTML = `
      <div class="lai-stat"><h4>Unified Memory (48 GB)</h4><div>Trống ${esc(m.memory?.pressure?.free_percent ?? '-')}% · ${esc(m.memory_state)}</div></div>
      <div class="lai-stat"><h4>Swap Usage</h4><div>${esc(m.memory?.swap?.used_mb ?? 0)} MB</div></div>
      <div class="lai-stat"><h4>CPU Load</h4><div>${esc(m.cpu?.percent)}% (cores: ${esc(m.cpu?.cores)})</div></div>
      <div class="lai-stat"><h4>SSD Free Space</h4><div>${esc(m.storage?.free_gb)} GB / ${esc(m.storage?.total_gb)} GB</div></div>
      <div class="lai-stat"><h4>Model đang Resident</h4><div>${esc((m.resident_models || []).map(x => x.name).join(', ') || 'Không có')}</div></div>
      <div class="lai-stat"><h4>Generation Queue</h4><div>Active ${esc(m.queue?.active)} · Queued ${esc(m.queue?.queued)}</div></div>
    `;
    $('#lai-sys-pre').textContent = JSON.stringify(m, null, 2);
  }
  $('#lai-sys-refresh').onclick = loadSystem;
  $('#lai-sys-diag').onclick = async () => {
    const d = await api('/api/v1/system/diagnostics');
    $('#lai-sys-pre').textContent = JSON.stringify(d, null, 2);
  };

  // ---- Settings ----
  async function loadSettings() {
    const s = await api('/api/v1/settings');
    $('#lai-set-json').value = JSON.stringify(s, null, 2);
  }
  $('#lai-set-save').onclick = async () => {
    try {
      const s = await api('/api/v1/settings', { method: 'PATCH', headers: { 'content-type': 'application/json' }, body: $('#lai-set-json').value });
      $('#lai-set-json').value = JSON.stringify(s, null, 2);
      alert('Đã lưu Settings.');
    } catch (e) { alert(e.message); }
  };
  $('#lai-set-reset').onclick = async () => {
    if (!confirm('Khôi phục toàn bộ Settings về mặc định?')) return;
    const s = await api('/api/v1/settings/reset', { method: 'POST' });
    $('#lai-set-json').value = JSON.stringify(s, null, 2);
  };

  async function refreshAll() {
    await Promise.allSettled([loadConvs(), loadModels(), loadDocs(), loadSystem(), loadSettings()]);
  }
})();
