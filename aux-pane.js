/* AI Workroom Auxiliary Pane — Antigravity-inspired Side Panel
 * Tabs: Queue & Cache | Skills & Rules | Security Trace
 */
(() => {
  if (document.getElementById('wrAuxPane')) return;

  const style = document.createElement('style');
  style.id = 'wrAuxPaneStyles';
  style.textContent = `
    .wr-aux-toggle {
      position: fixed; right: 14px; bottom: 18px; z-index: 910;
      height: 36px; padding: 0 13px; border-radius: 999px;
      border: 1px solid rgba(255,255,255,0.16);
      background: rgba(24,24,27,0.88); color: #f5f5f7;
      backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      font: 600 12px/1 "Plus Jakarta Sans", -apple-system, sans-serif;
      display: inline-flex; align-items: center; gap: 7px; cursor: pointer;
      box-shadow: 0 10px 28px rgba(0,0,0,0.45);
      transition: transform .15s ease, border-color .15s ease, background .15s ease;
    }
    .wr-aux-toggle:hover { transform: translateY(-1px); border-color: rgba(182,232,120,0.55); background: rgba(34,34,38,0.95); }
    .wr-aux-dot { width: 7px; height: 7px; border-radius: 999px; background: #34d17a; box-shadow: 0 0 8px rgba(52,209,122,0.8); }
    .wr-aux-pane {
      position: fixed; top: 0; right: 0; bottom: 0; z-index: 920;
      width: min(370px, 94vw);
      background: rgba(18,18,20,0.96);
      border-left: 1px solid rgba(255,255,255,0.12);
      backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
      display: flex; flex-direction: column;
      transform: translateX(104%);
      transition: transform .22s cubic-bezier(.22,1,.36,1);
      color: #f5f5f7;
      font-family: "Plus Jakarta Sans", -apple-system, sans-serif;
      box-shadow: -20px 0 60px rgba(0,0,0,0.6);
    }
    .wr-aux-pane.open { transform: translateX(0); }
    .wr-aux-head {
      padding: 14px 16px; border-bottom: 1px solid rgba(255,255,255,0.09);
      display: flex; align-items: center; justify-content: space-between;
    }
    .wr-aux-title { font: 700 13.5px/1.2 "Space Grotesk", sans-serif; letter-spacing: 0.02em; }
    .wr-aux-close {
      border: 0; background: rgba(255,255,255,0.08); color: #d1d1d6;
      width: 26px; height: 26px; border-radius: 8px; cursor: pointer; font-size: 15px;
    }
    .wr-aux-tabs {
      display: flex; gap: 6px; padding: 10px 14px;
      border-bottom: 1px solid rgba(255,255,255,0.08);
    }
    .wr-aux-tab {
      flex: 1; height: 30px; border-radius: 9px; border: 1px solid rgba(255,255,255,0.08);
      background: rgba(255,255,255,0.04); color: #a1a1aa;
      font: 600 11.5px/1 "Plus Jakarta Sans", sans-serif; cursor: pointer;
    }
    .wr-aux-tab.active {
      background: rgba(182,232,120,0.16); color: #cbe89e;
      border-color: rgba(182,232,120,0.45);
    }
    .wr-aux-body { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
    .wr-aux-card {
      background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08);
      border-radius: 12px; padding: 12px;
    }
    .wr-aux-card h4 { margin: 0 0 6px; font-size: 12px; font-weight: 700; color: #e4e4e7; }
    .wr-aux-meta { font-size: 11.5px; color: #a1a1aa; line-height: 1.45; }
    .wr-aux-kv { display: flex; justify-content: space-between; font-size: 12px; padding: 3px 0; border-bottom: 1px dashed rgba(255,255,255,0.06); }
    .wr-aux-kv:last-child { border-bottom: 0; }
    .wr-aux-btn {
      margin-top: 8px; height: 30px; padding: 0 11px; border-radius: 8px;
      border: 1px solid rgba(255,255,255,0.14); background: rgba(255,255,255,0.07);
      color: #f5f5f7; font: 600 11.5px/1 "Plus Jakarta Sans", sans-serif; cursor: pointer;
    }
    .wr-aux-btn:hover { background: rgba(255,255,255,0.13); }
    .wr-aux-pill {
      display: inline-block; font-size: 10px; font-weight: 700; padding: 2px 7px;
      border-radius: 999px; background: rgba(52,209,122,0.16); color: #3ce085;
    }
    .wr-think-pill {
      display: inline-flex; align-items: center; gap: 4px;
      height: 28px; padding: 0 9px; border-radius: 999px;
      border: 1px solid rgba(255,255,255,0.14);
      background: rgba(255,255,255,0.06); color: #d4d4d8;
      font: 600 11px/1 "Plus Jakarta Sans", -apple-system, sans-serif;
      cursor: pointer; white-space: nowrap;
    }
    .wr-think-pill:hover { border-color: rgba(182,232,120,0.45); color: #e4f7be; }
  `;
  document.head.appendChild(style);

  const toggleBtn = document.createElement('button');
  toggleBtn.id = 'wrAuxToggle';
  toggleBtn.type = 'button';
  toggleBtn.className = 'wr-aux-toggle';
  toggleBtn.innerHTML = `<span class="wr-aux-dot"></span><span>Aux Pane</span>`;
  document.body.appendChild(toggleBtn);

  const pane = document.createElement('aside');
  pane.id = 'wrAuxPane';
  pane.className = 'wr-aux-pane';
  pane.innerHTML = `
    <div class="wr-aux-head">
      <div class="wr-aux-title">Auxiliary Pane</div>
      <button type="button" class="wr-aux-close" id="wrAuxClose" aria-label="Close">×</button>
    </div>
    <div class="wr-aux-tabs">
      <button type="button" class="wr-aux-tab active" data-tab="queue">Queue & Cache</button>
      <button type="button" class="wr-aux-tab" data-tab="ext">Skills & Rules</button>
      <button type="button" class="wr-aux-tab" data-tab="sec">Security</button>
    </div>
    <div class="wr-aux-body" id="wrAuxBody"></div>
  `;
  document.body.appendChild(pane);

  const bodyEl = pane.querySelector('#wrAuxBody');
  let activeTab = 'queue';

  async function safeJson(url, opts) {
    try {
      const r = await fetch(url, { cache: 'no-store', ...opts });
      return r.ok ? await r.json() : null;
    } catch { return null; }
  }

  async function renderTab() {
    if (activeTab === 'queue') {
      const [cache, health] = await Promise.all([
        safeJson('/api/v1/orchestrator/cache/stats'),
        safeJson('/api/health'),
      ]);
      const q = health?.queue || {};
      bodyEl.innerHTML = `
        <div class="wr-aux-card">
          <h4>Thinking Level</h4>
          <div class="wr-aux-meta">Active: <strong>${(window.__wrThinkingLevel || 'balanced').toUpperCase()}</strong></div>
          <div style="display:flex;gap:6px;margin-top:8px;">
            ${['fast', 'balanced', 'deep'].map(lvl => `
              <button type="button" class="wr-aux-btn" data-set-think="${lvl}" style="margin-top:0;flex:1;${(window.__wrThinkingLevel || 'balanced') === lvl ? 'border-color:rgba(182,232,120,0.6);color:#cbe89e;' : ''}">${lvl}</button>
            `).join('')}
          </div>
        </div>
        <div class="wr-aux-card">
          <h4>Context Cache <span class="wr-aux-pill">${cache ? `${cache.hit_rate}% hit` : 'active'}</span></h4>
          <div class="wr-aux-kv"><span>Entries</span><span>${cache?.entries ?? 0} / ${cache?.max_entries ?? 128}</span></div>
          <div class="wr-aux-kv"><span>Hits / Misses</span><span>${cache?.hits ?? 0} / ${cache?.misses ?? 0}</span></div>
          <div class="wr-aux-kv"><span>Tokens saved</span><span>~${cache?.approx_tokens_saved ?? 0}</span></div>
          <button type="button" class="wr-aux-btn" id="wrAuxClearCache">Clear Cache</button>
        </div>
        <div class="wr-aux-card">
          <h4>Local M4 Pro Queue</h4>
          <div class="wr-aux-kv"><span>Active slots</span><span>${q.active ?? 0}</span></div>
          <div class="wr-aux-kv"><span>Queued</span><span>${q.queued ?? 0}</span></div>
          <div class="wr-aux-kv"><span>Ollama</span><span>${health?.ollama?.ok ? 'Online' : 'Standby'}</span></div>
        </div>
      `;
      bodyEl.querySelectorAll('[data-set-think]').forEach(b => {
        b.onclick = () => {
          window.__setWrThinkingLevel?.(b.dataset.setThink);
          renderTab();
        };
      });
      const cc = bodyEl.querySelector('#wrAuxClearCache');
      if (cc) cc.onclick = async () => { await safeJson('/api/v1/orchestrator/cache/clear', { method: 'POST' }); renderTab(); };
    } else if (activeTab === 'ext') {
      const data = await safeJson('/api/v1/orchestrator/extensions');
      const skills = data?.skills || [];
      const rules = data?.rules || [];
      bodyEl.innerHTML = `
        <div class="wr-aux-card">
          <h4>Active Rules (${rules.length})</h4>
          ${rules.length ? rules.map(r => `<div class="wr-aux-meta" style="margin-bottom:6px;"><strong>${r.name}</strong><br>${r.description || ''}</div>`).join('') : '<div class="wr-aux-meta">No workspace rules loaded.</div>'}
        </div>
        <div class="wr-aux-card">
          <h4>Dynamic Skills (${skills.length})</h4>
          ${skills.length ? skills.map(s => `<div class="wr-aux-meta" style="margin-bottom:8px;"><strong>${s.name}</strong> <code>${s.slash || ''}</code><br>${s.description || ''}</div>`).join('') : '<div class="wr-aux-meta">Add .md files to config/workroom_extensions/skills/.</div>'}
        </div>
        <button type="button" class="wr-aux-btn" id="wrAuxReloadExt">Reload Extensions</button>
      `;
      const rl = bodyEl.querySelector('#wrAuxReloadExt');
      if (rl) rl.onclick = () => renderTab();
    } else {
      bodyEl.innerHTML = `
        <div class="wr-aux-card">
          <h4>Zero-Trust Pre-Gate <span class="wr-aux-pill">UPGRADED</span></h4>
          <div class="wr-aux-meta">NFKC normalization, zero-width stripping, Base64 peek, EN/VI adaptive prompt-injection rules, delimiter forgery block.</div>
        </div>
        <div class="wr-aux-card">
          <h4>Antigravity Handoff Mode</h4>
          <div class="wr-aux-meta">Structured Copy-to-Paste template (<code>Goal · Context · Constraints · Acceptance</code>) for iOS & Desktop — no direct remote hijacking.</div>
        </div>
      `;
    }
  }

  pane.querySelectorAll('.wr-aux-tab').forEach(btn => {
    btn.onclick = () => {
      activeTab = btn.dataset.tab;
      pane.querySelectorAll('.wr-aux-tab').forEach(t => t.classList.toggle('active', t === btn));
      renderTab();
    };
  });
  toggleBtn.onclick = () => { pane.classList.toggle('open'); if (pane.classList.contains('open')) renderTab(); };
  pane.querySelector('#wrAuxClose').onclick = () => pane.classList.remove('open');

  // Inject Thinking Level selector pill into prompt bar
  window.__wrThinkingLevel = localStorage.getItem('agentos:thinkingLevel') || 'balanced';
  window.__setWrThinkingLevel = (lvl) => {
    const valid = ['fast', 'balanced', 'deep'].includes(lvl) ? lvl : 'balanced';
    window.__wrThinkingLevel = valid;
    localStorage.setItem('agentos:thinkingLevel', valid);
    const pill = document.getElementById('wrThinkPill');
    if (pill) pill.textContent = `⚡ ${valid[0].toUpperCase() + valid.slice(1)}`;
  };
  const mountThinkPill = () => {
    if (document.getElementById('wrThinkPill')) return;
    const anchor = document.getElementById('ctxRingBtn') || document.getElementById('voiceButton');
    if (!anchor || !anchor.parentElement) return;
    const btn = document.createElement('button');
    btn.id = 'wrThinkPill';
    btn.type = 'button';
    btn.className = 'wr-think-pill';
    btn.title = 'Cycle thinking depth: Fast / Balanced / Deep';
    const cur = window.__wrThinkingLevel || 'balanced';
    btn.textContent = `⚡ ${cur[0].toUpperCase() + cur.slice(1)}`;
    btn.onclick = () => {
      const order = ['fast', 'balanced', 'deep'];
      const next = order[(order.indexOf(window.__wrThinkingLevel) + 1) % order.length];
      window.__setWrThinkingLevel(next);
    };
    anchor.parentElement.insertBefore(btn, anchor);
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => setTimeout(mountThinkPill, 400));
  } else {
    setTimeout(mountThinkPill, 400);
  }
})();
