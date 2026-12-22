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
    /* Pixel-matched Antigravity Model + Thinking Effort paired popovers */
    #modelMenu.modelmenu {
      min-width: 300px !important;
      max-width: 360px !important;
      padding: 6px !important;
      background: #161618 !important;
      border: 1px solid rgba(255,255,255,0.12) !important;
      border-radius: 14px !important;
      box-shadow: 0 20px 52px rgba(0,0,0,0.72) !important;
      font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, Inter, sans-serif !important;
      backdrop-filter: blur(18px) !important;
    }
    #modelMenu.modelmenu::before {
      content: "Model";
      display: block;
      padding: 7px 10px 6px;
      font-size: 12px;
      font-weight: 500;
      color: #8e8e93;
    }
    #modelMenu.modelmenu button {
      display: flex !important;
      align-items: center !important;
      gap: 9px !important;
      width: 100% !important;
      height: 36px !important;
      padding: 0 10px !important;
      border-radius: 9px !important;
      color: #e4e4e7 !important;
      font: 500 13.5px/1 "Plus Jakarta Sans", -apple-system, sans-serif !important;
      white-space: nowrap !important;
      overflow: hidden !important;
      background: transparent !important;
      transition: background .12s ease, color .12s ease !important;
    }
    #modelMenu.modelmenu button:hover {
      background: rgba(255,255,255,0.08) !important;
      color: #ffffff !important;
      padding-left: 10px !important;
    }
    #modelMenu.modelmenu button span {
      color: #f4f4f5 !important;
      font-weight: 500 !important;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    #modelMenu.modelmenu button small {
      margin-left: 4px !important;
      font: 400 12px/1 "Plus Jakarta Sans", sans-serif !important;
      color: #8e8e93 !important;
      white-space: nowrap !important;
      overflow: hidden;
      text-overflow: ellipsis;
      flex: 1;
      text-align: left;
    }
    #modelMenu.modelmenu button .tick {
      order: 3 !important;
      margin-left: auto !important;
      width: 15px !important;
      height: 15px !important;
      color: #ffffff !important;
      opacity: 0 !important;
      flex-shrink: 0 !important;
    }
    #modelMenu.modelmenu button[aria-checked="true"] .tick {
      opacity: 1 !important;
    }
    #modelMenu.modelmenu button[aria-checked="true"] span {
      color: #ffffff !important;
      font-weight: 600 !important;
    }
    #modelMenu.modelmenu button[aria-checked="false"]::after {
      content: "›";
      order: 4;
      margin-left: auto;
      color: rgba(255,255,255,0.4);
      font-size: 16px;
      line-height: 1;
    }
    #wrThinkPill { display: none !important; }
    .wr-model-effort {
      font-weight: 400;
      color: #8e8e93;
      margin-left: 5px;
      font-size: inherit;
    }
    .wr-think-pill {
      display: none !important;
    }
    .wr-think-pop {
      position: fixed; z-index: 1250;
      width: 214px;
      background: #161618;
      border: 1px solid rgba(255,255,255,0.12);
      border-radius: 14px;
      padding: 6px;
      box-shadow: 0 20px 52px rgba(0,0,0,0.72);
      font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, Inter, sans-serif;
      display: none;
    }
    .wr-think-pop.open { display: block; animation: wrThinkIn .14s cubic-bezier(.22,1,.36,1); }
    @keyframes wrThinkIn { from { opacity: 0; transform: translateY(6px) scale(.97); } to { opacity: 1; transform: none; } }
    .wr-think-head {
      display: flex; align-items: center; justify-content: space-between;
      padding: 7px 10px 6px;
      font-size: 12px; font-weight: 500; color: #8e8e93;
    }
    .wr-think-info {
      width: 15px; height: 15px; border-radius: 999px;
      border: 1px solid rgba(255,255,255,0.28); color: #8e8e93;
      display: inline-flex; align-items: center; justify-content: center;
      font-size: 10px; font-style: normal; cursor: help;
    }
    .wr-think-opt {
      width: 100%; height: 34px; padding: 0 10px;
      border: 0; border-radius: 9px;
      background: transparent; color: #d4d4d8;
      font: 500 13.5px/1 "Plus Jakarta Sans", -apple-system, sans-serif;
      display: flex; align-items: center; justify-content: space-between;
      cursor: pointer; text-align: left;
      transition: background .12s ease, color .12s ease;
    }
    .wr-think-opt:hover { background: rgba(255,255,255,0.07); color: #fff; }
    .wr-think-opt.active { color: #ffffff; font-weight: 600; }
    .wr-think-check { opacity: 0; width: 15px; height: 15px; stroke: #ffffff; fill: none; stroke-width: 2.1; stroke-linecap: round; stroke-linejoin: round; }
    .wr-think-opt.active .wr-think-check { opacity: 1; }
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

  // Antigravity-style Thinking Effort popover (Low / Medium / High / Extra High)
  const EFFORT_LEVELS = [
    { id: 'low', label: 'Low' },
    { id: 'medium', label: 'Medium' },
    { id: 'high', label: 'High' },
    { id: 'xhigh', label: 'Extra High' },
  ];
  const normalizeEffort = (v) => {
    const k = String(v || 'medium').toLowerCase();
    if (k === 'fast') return 'low';
    if (k === 'balanced') return 'medium';
    if (k === 'deep') return 'high';
    return EFFORT_LEVELS.some(x => x.id === k) ? k : 'medium';
  };
  const effortLabel = (id) => (EFFORT_LEVELS.find(x => x.id === id) || EFFORT_LEVELS[1]).label;

  window.__wrThinkingLevel = normalizeEffort(localStorage.getItem('agentos:thinkingLevel') || 'medium');

  let thinkPop = document.getElementById('wrThinkPop');
  if (!thinkPop) {
    thinkPop = document.createElement('div');
    thinkPop.id = 'wrThinkPop';
    thinkPop.className = 'wr-think-pop';
    thinkPop.setAttribute('role', 'menu');
    thinkPop.setAttribute('aria-label', 'Thinking effort');
    thinkPop.innerHTML = `
      ${EFFORT_LEVELS.map(l => `
        <button type="button" class="wr-think-opt" data-effort="${l.id}" role="menuitemradio">
          <span>${l.label}</span>
          <svg class="wr-think-check" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>
        </button>
      `).join('')}
    `;
    document.body.appendChild(thinkPop);
  }

  const syncModelBtnEffort = () => {
    const mb = document.getElementById('modelBtn');
    if (!mb) return;
    let tag = mb.querySelector('#wrModelEffort');
    if (!tag) {
      tag = document.createElement('span');
      tag.id = 'wrModelEffort';
      tag.className = 'wr-model-effort';
      const chev = mb.querySelector('.chev');
      if (chev) mb.insertBefore(tag, chev);
      else mb.appendChild(tag);
    }
    const label = effortLabel(window.__wrThinkingLevel);
    if (tag.textContent !== label) tag.textContent = label;
  };

  function syncThinkPop() {
    const cur = window.__wrThinkingLevel;
    thinkPop.querySelectorAll('.wr-think-opt').forEach(b => {
      const active = b.dataset.effort === cur;
      b.classList.toggle('active', active);
      b.setAttribute('aria-checked', String(active));
    });
    const pill = document.getElementById('wrThinkPill');
    if (pill) pill.textContent = effortLabel(cur);
    syncModelBtnEffort();
  }

  setTimeout(syncModelBtnEffort, 250);
  setTimeout(syncModelBtnEffort, 900);

  window.__setWrThinkingLevel = (lvl) => {
    window.__wrThinkingLevel = normalizeEffort(lvl);
    localStorage.setItem('agentos:thinkingLevel', window.__wrThinkingLevel);
    syncThinkPop();
  };

  thinkPop.querySelectorAll('.wr-think-opt').forEach(b => {
    b.onclick = (e) => {
      e.stopPropagation();
      window.__setWrThinkingLevel(b.dataset.effort);
      thinkPop.classList.remove('open');
    };
  });
  document.addEventListener('click', (e) => {
    if (!thinkPop.classList.contains('open')) return;
    if (e.target.closest('#wrThinkPop') || e.target.closest('#wrThinkPill')) return;
    thinkPop.classList.remove('open');
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') thinkPop.classList.remove('open');
  });

  const mountThinkPill = () => {
    if (document.getElementById('wrThinkPill')) return;
    const anchor = document.getElementById('ctxRingBtn') || document.getElementById('voiceButton');
    if (!anchor || !anchor.parentElement) return;
    const btn = document.createElement('button');
    btn.id = 'wrThinkPill';
    btn.type = 'button';
    btn.className = 'wr-think-pill';
    btn.title = 'Thinking effort';
    btn.textContent = effortLabel(window.__wrThinkingLevel);
    btn.onclick = (e) => {
      e.stopPropagation();
      const willOpen = !thinkPop.classList.contains('open');
      if (willOpen) {
        const r = btn.getBoundingClientRect();
        thinkPop.style.left = `${Math.max(12, Math.min(window.innerWidth - 222, r.left - 40))}px`;
        thinkPop.style.bottom = `${Math.max(12, window.innerHeight - r.top + 8)}px`;
        syncThinkPop();
      }
      thinkPop.classList.toggle('open', willOpen);
    };
    anchor.parentElement.insertBefore(btn, anchor);
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => setTimeout(mountThinkPill, 400));
  } else {
    setTimeout(mountThinkPill, 400);
  }

  // Cascade Thinking Effort panel right beside #modelMenu (top-aligned, Antigravity-style)
  const positionBesideModelMenu = () => {
    const mm = document.getElementById('modelMenu');
    if (!mm || !mm.classList.contains('open')) return;
    const r = mm.getBoundingClientRect();
    const popW = 214;
    const left = (r.right + 8 + popW <= window.innerWidth - 12) ? (r.right + 8) : Math.max(12, r.left - popW - 8);
    thinkPop.style.left = `${left}px`;
    thinkPop.style.top = `${Math.max(12, r.top)}px`;
    thinkPop.style.bottom = 'auto';
    syncThinkPop();
    thinkPop.classList.add('open');
  };

  const attachToModelMenu = () => {
    const mm = document.getElementById('modelMenu');
    if (!mm || mm.dataset.thinkBound === '1') return;
    mm.dataset.thinkBound = '1';

    // Show side panel whenever user hovers a model item inside #modelMenu
    mm.addEventListener('pointerover', (e) => {
      if (e.target.closest('[data-m]')) positionBesideModelMenu();
    });

    // Also auto-show side panel when #modelMenu opens, and close when it closes
    const obs = new MutationObserver(() => {
      if (mm.classList.contains('open')) {
        setTimeout(positionBesideModelMenu, 20);
      } else {
        thinkPop.classList.remove('open');
      }
    });
    obs.observe(mm, { attributes: true, attributeFilter: ['class'] });
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => setTimeout(attachToModelMenu, 300));
  } else {
    setTimeout(attachToModelMenu, 300);
  }
})();
