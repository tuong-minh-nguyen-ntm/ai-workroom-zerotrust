/* Enterprise Team UI:
 * 1. Team Auth & Role Switcher (Owner / Manager / Staff L1-L5)
 * 2. CEO / Manager Observability Dashboard (Users CRUD, Usage, Knowledge Gaps, Router & Workflow Jobs)
 * 3. Server-Persisted Per-User Conversation History Sidebar (Survives F5 & Multi-Device)
 * 4. Universal Multi-Format Export Toolbar (DOCX, Excel XLSX, PowerPoint PPTX, JPEG, Markdown)
 */
(() => {
  const style = document.createElement("style");
  style.textContent = `
    .ent-top-btn{
      border:1px solid rgba(255,255,255,.15);background:rgba(255,255,255,.04);color:#e4ded5;
      font:600 11px var(--mono);padding:6px 10px;border-radius:9px;cursor:pointer;
      display:inline-flex;align-items:center;gap:6px;transition:border-color .15s,background .15s;
    }
    .ent-top-btn:hover{border-color:rgba(182,232,120,.55);background:rgba(182,232,120,.1);color:#fff}
    .ent-top-btn.ceo{border-color:rgba(255,159,10,.45);color:#ffd28a}
    .ent-overlay{
      position:fixed;inset:0;z-index:9995;background:rgba(6,5,5,.76);backdrop-filter:blur(8px);
      display:none;align-items:center;justify-content:center;padding:18px;
    }
    .ent-overlay.open{display:flex}
    .ent-modal{
      width:min(880px,96vw);max-height:88vh;display:flex;flex-direction:column;
      background:#151311;border:1px solid #352f29;border-radius:16px;overflow:hidden;
      color:#ece7df;font-family:var(--sans);box-shadow:0 24px 64px rgba(0,0,0,.72);
    }
    .ent-m-head{
      display:flex;align-items:center;justify-content:space-between;padding:14px 18px;
      border-bottom:1px solid #2b2620;background:rgba(182,232,120,.05);
    }
    .ent-m-title{font:700 14px var(--sans);display:flex;align-items:center;gap:8px}
    .ent-m-close{background:transparent;border:1px solid #3c352e;color:#bbb2a6;width:30px;height:30px;border-radius:8px;cursor:pointer}
    .ent-m-close:hover{color:#fff;border-color:#7d715e}
    .ent-m-body{padding:16px 18px;overflow-y:auto;display:grid;gap:14px}
    .ent-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}
    .ent-kpi{background:#0f0d0c;border:1px solid #2b2620;border-radius:11px;padding:12px}
    .ent-kpi-val{font:700 20px var(--mono);color:#cbe89e;margin-top:4px}
    .ent-kpi-lbl{font:600 10px var(--mono);color:#9c9388;text-transform:uppercase}
    .ent-table{width:100%;border-collapse:collapse;font-size:12px}
    .ent-table th,.ent-table td{padding:8px 10px;border-bottom:1px solid #25201b;text-align:left}
    .ent-table th{font:600 10.5px var(--mono);color:#a79e92;text-transform:uppercase}
    .ent-input,.ent-select{
      background:#0e0c0b;border:1px solid #3c352e;color:#fff;border-radius:8px;
      padding:8px 10px;font-size:12px;outline:none;
    }
    .ent-input:focus,.ent-select:focus{border-color:#b6e878}
    .ent-btn{
      background:#1e1b18;border:1px solid #3e372f;color:#e8e2d9;border-radius:8px;
      padding:7px 12px;font:600 11.5px var(--sans);cursor:pointer;
    }
    .ent-btn.primary{background:#b6e878;border-color:#a2d962;color:#11150c;font-weight:700}
    .ent-btn.danger{background:rgba(235,87,87,.14);border-color:rgba(235,87,87,.45);color:#ff9b93}
    .ent-drawer{
      position:fixed;top:0;left:0;bottom:0;width:min(340px,90vw);z-index:9996;
      background:#13110f;border-right:1px solid #2d2721;box-shadow:18px 0 48px rgba(0,0,0,.65);
      transform:translateX(-105%);transition:transform .22s cubic-bezier(.16,1,.3,1);
      display:flex;flex-direction:column;color:#ece7df;
    }
    .ent-drawer.open{transform:translateX(0)}
    .ent-hist-item{
      padding:10px 12px;border:1px solid #26211c;background:#191613;border-radius:10px;
      cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px;
    }
    .ent-hist-item:hover{border-color:rgba(182,232,120,.45)}
    .ent-export-bar{
      display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:10px;
      padding-top:9px;border-top:1px solid rgba(255,255,255,.08);
    }
    .ent-exp-btn{
      font:600 10.5px var(--mono);padding:4px 8px;border-radius:7px;cursor:pointer;
      border:1px solid #3c352e;background:rgba(255,255,255,.04);color:#dfd7cc;
    }
    .ent-exp-btn:hover{border-color:#b6e878;color:#cbe89e;background:rgba(182,232,120,.1)}
    /* Context Window Ring & Popover */
    .ctx-wrap{position:relative;display:inline-flex;align-items:center;flex:none}
    .ctx-ring-btn{
      width:36px;height:36px;display:grid;place-items:center;border:1px solid #322c26;border-radius:11px;
      background:linear-gradient(180deg,#1c1815,#14110f);cursor:pointer;padding:0;position:relative;
      box-shadow:0 2px 5px rgba(0,0,0,.3);transition:border-color .18s,background .18s,transform .18s;
    }
    .ctx-ring-btn:hover{background:#26211c;border-color:#5c7640;transform:translateY(-1.5px)}
    .ctx-ring-btn.state-warn{border-color:rgba(245,185,66,.55)}
    .ctx-ring-btn.state-crit{border-color:rgba(255,90,95,.75);box-shadow:0 0 14px rgba(255,90,95,.32)}
    .ctx-ring-svg{width:20px;height:20px;transform:rotate(-90deg)}
    .ctx-ring-track{fill:none;stroke:rgba(255,255,255,.16);stroke-width:2.6}
    .ctx-ring-arc{fill:none;stroke:#3ce085;stroke-width:2.6;stroke-linecap:round;transition:stroke-dashoffset .32s cubic-bezier(.16,1,.3,1),stroke .25s ease}
    .ctx-overflow-pill{
      display:none;position:absolute;bottom:calc(100% + 8px);right:0;white-space:nowrap;z-index:45;
      background:rgba(46,16,18,.96);border:1px solid rgba(255,90,95,.72);color:#ffb3b6;
      padding:5px 10px;border-radius:9px;font:600 11px var(--sans);box-shadow:0 10px 28px rgba(0,0,0,.65);
      pointer-events:auto;cursor:pointer;animation:ctxPopIn .2s ease-out;
    }
    .ctx-overflow-pill.show{display:inline-flex;align-items:center;gap:6px}
    .ctx-popover{
      display:none;position:fixed;width:min(336px,92vw);max-height:calc(100vh - 24px);overflow-y:auto;z-index:9995;
      background:#131315;border:1px solid rgba(255,255,255,.14);border-radius:16px;color:#f2f0ec;
      box-shadow:0 24px 64px rgba(0,0,0,.86);font-family:var(--sans);
      animation:ctxPopIn .2s cubic-bezier(.16,1,.3,1);
    }
    .ctx-popover.open{display:block}
    @keyframes ctxPopIn{from{opacity:0;transform:translateY(6px) scale(.97)}to{opacity:1;transform:none}}
    .ctx-sec{padding:14px 16px}
    .ctx-sec + .ctx-sec{border-top:1px solid rgba(255,255,255,.09)}
    .ctx-sec-label{font-size:12px;font-weight:500;color:#8e8d93;margin-bottom:8px}
    .ctx-top-row{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin-bottom:9px}
    .ctx-pct{font-size:14px;font-weight:600;color:#fff}
    .ctx-tok{font-size:12.5px;color:#8e8d93;font-variant-numeric:tabular-nums}
    .ctx-bar{height:6px;border-radius:999px;background:rgba(255,255,255,.1);overflow:hidden;display:flex;margin-bottom:12px}
    .ctx-bar-sys{height:100%;background:#c7c6cc;transition:width .3s ease}
    .ctx-bar-conv{height:100%;background:#3ce085;transition:width .3s ease,background .25s ease}
    .ctx-list{display:grid;gap:7px}
    .ctx-row{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:13px;color:#e6e4e0}
    .ctx-row-l{display:flex;align-items:center;gap:9px;min-width:0}
    .ctx-dot{width:8px;height:8px;border-radius:50%;flex:none}
    .ctx-dot.sys{background:#c7c6cc}
    .ctx-dot.conv{background:#3ce085}
    .ctx-dot.free{background:transparent;border:1.5px solid #6b6a70}
    .ctx-val{font-variant-numeric:tabular-nums;color:#f2f0ec;font-weight:500}
    .ctx-alert{
      display:none;margin-top:11px;padding:9px 11px;border-radius:10px;
      background:rgba(255,90,95,.12);border:1px solid rgba(255,90,95,.48);color:#ffb3b6;
      font-size:11.5px;line-height:1.45;align-items:center;justify-content:space-between;gap:8px;
    }
    .ctx-alert.show{display:flex}
    .ctx-alert button{
      flex:none;padding:4px 9px;border-radius:7px;border:1px solid rgba(255,90,95,.55);
      background:rgba(255,90,95,.2);color:#fff;font:600 11px var(--sans);cursor:pointer;
    }
    .ctx-alert button:hover{background:rgba(255,90,95,.36)}
    .ctx-u-group{margin-top:10px}
    .ctx-u-group:first-of-type{margin-top:4px}
    .ctx-u-title{font-size:13px;font-weight:600;color:#fff;margin-bottom:7px}
    .ctx-u-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:4px 0}
    .ctx-u-meta{display:flex;flex-direction:column;gap:1px}
    .ctx-u-name{font-size:12.5px;color:#9d9ca2}
    .ctx-u-sub{font-size:11px;color:#6f6e75}
    .ctx-u-right{display:flex;align-items:center;gap:8px;font-size:12.5px;font-weight:500;color:#d6d5da;font-variant-numeric:tabular-nums}
    .ctx-mini-ring{width:16px;height:16px;transform:rotate(-90deg);flex:none}
    .ctx-mini-ring circle.t{fill:none;stroke:rgba(255,255,255,.16);stroke-width:2.6}
    .ctx-mini-ring circle.a{fill:none;stroke:#3ce085;stroke-width:2.6;stroke-linecap:round}
  `;
  document.head.appendChild(style);

  let currentUser = { username: "owner", display_name: "Owner", role: "owner", access_level: 5, is_manager: true, is_owner: true };

  // Global export helper usable by any output card (DOCX, XLSX, PPTX, JPEG, MD)
  window.exportWorkroomAnswer = async function (fmt, title, content) {
    const cleanContent = String(content || "").trim();
    if (!cleanContent) return;
    try {
      const resp = await fetch("/api/v1/orchestrator/export", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ format: fmt, title: title || "AI_Workroom_Report", content: cleanContent }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        window.alert(`Unable to export ${fmt.toUpperCase()} file: ${err.error || err.detail || resp.status}`);
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const ext = fmt === "excel" ? "xlsx" : fmt === "powerpoint" ? "pptx" : fmt === "markdown" ? "md" : fmt;
      a.href = url;
      a.download = `${(title || "AI_Workroom_Export").replace(/[^\w\u00C0-\u1EF9\-]+/g, "_").slice(0, 40)}.${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
    } catch (e) {
      window.alert(`Export error: ${e.message}`);
    }
  };

  window.createWorkroomExportBar = function (title, content) {
    const bar = document.createElement("div");
    bar.className = "ent-export-bar";
    if (typeof window.createSpringCopyButton === "function") {
      bar.appendChild(
        window.createSpringCopyButton(() => content, {
          label: "Copy",
          copiedLabel: "Copied",
          compact: true,
          ariaLabel: "Copy response",
        })
      );
    }
    const lbl = document.createElement("span");
    lbl.style.cssText = "font:600 10px var(--mono);color:#9c9388;margin:0 2px 0 4px;";
    lbl.textContent = "EXPORT:";
    bar.appendChild(lbl);
    [
      { fmt: "docx", label: "📄 Word (.docx)" },
      { fmt: "xlsx", label: "📊 Excel (.xlsx)" },
      { fmt: "pptx", label: "📽 PPTX" },
      { fmt: "jpeg", label: "🖼 JPEG" },
      { fmt: "md", label: "📝 Markdown" },
    ].forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ent-exp-btn";
      btn.textContent = item.label;
      btn.onclick = (e) => {
        e.stopPropagation();
        window.exportWorkroomAnswer(item.fmt, title, content);
      };
      bar.appendChild(btn);
    });
    return bar;
  };

  // Inject export bar automatically whenever a new answer card appears in #ab-result or #agentOutput
  function attachExportObserver() {
    const injectIntoResult = () => {
      const resEl = document.getElementById("ab-result");
      if (resEl && resEl.textContent.trim().length > 10) {
        let holder = document.getElementById("ab-export-holder");
        if (!holder) {
          holder = document.createElement("div");
          holder.id = "ab-export-holder";
          resEl.after(holder);
        }
        holder.innerHTML = "";
        holder.appendChild(window.createWorkroomExportBar("AI_Workroom_Result", resEl.textContent));
      }
    };
    window.addEventListener("agentos:run", (ev) => {
      const det = ev.detail || {};
      if (det.answer) {
        setTimeout(() => {
          injectIntoResult();
          document.querySelectorAll(".ans-card, .output-card, .split-card").forEach((card) => {
            if (!card.querySelector(".ent-export-bar")) {
              card.appendChild(window.createWorkroomExportBar(det.title || "AI_Workroom", det.answer));
            }
          });
        }, 120);
      }
    });
  }

  async function initEnterpriseControls() {
    // 1. History Button (inside #overflowMenu 3-line hamburger menu)
    const histBtn = document.createElement("button");
    histBtn.type = "button";
    histBtn.id = "entHistoryBtn";
    histBtn.innerHTML = "🕘 Conversation History";

    // 2. CEO Dashboard Button (shown for Owner/Manager inside #overflowMenu)
    const ceoBtn = document.createElement("button");
    ceoBtn.type = "button";
    ceoBtn.id = "entCeoDashBtn";
    ceoBtn.style.color = "#ffd28a";
    ceoBtn.innerHTML = "📊 CEO Dashboard";

    // 3. Account / Login Button (hidden from hamburger menu; shown as role badge under header)
    const acctBtn = document.createElement("button");
    acctBtn.type = "button";
    acctBtn.id = "entAccountBtn";
    acctBtn.style.display = "none";
    acctBtn.innerHTML = "👤 Owner · L5";

    let roleBadge = document.getElementById("wrUserRoleBadge");
    if (!roleBadge) {
      roleBadge = document.createElement("button");
      roleBadge.type = "button";
      roleBadge.id = "wrUserRoleBadge";
      roleBadge.title = "Current user role & clearance level";
      roleBadge.style.cssText =
        "position:fixed;top:62px;right:18px;z-index:5;display:inline-flex;align-items:center;gap:6px;" +
        "padding:4px 10px;border-radius:999px;border:1px solid rgba(255,255,255,.12);" +
        "background:rgba(18,18,20,.78);backdrop-filter:blur(10px);color:#d4d4d8;" +
        "font:500 11.5px/1 'Plus Jakarta Sans',-apple-system,sans-serif;cursor:default;pointer-events:none;";
      roleBadge.innerHTML = `<span style="width:7px;height:7px;border-radius:999px;background:#34d17a;box-shadow:0 0 6px #34d17a"></span><span>Owner · L5</span>`;
      document.body.appendChild(roleBadge);
    }

    const divider = document.createElement("div");
    divider.id = "entMenuDivider";
    divider.style.cssText = "height:1px;background:#2f2923;margin:4px 6px;";

    function closeOverflowMenu() {
      const m = document.getElementById("overflowMenu");
      if (m) m.classList.remove("open");
      document.getElementById("menuToggle")?.setAttribute("aria-expanded", "false");
    }

    function mountIntoHamburger() {
      const menu = document.getElementById("overflowMenu");
      if (!menu) return;
      if (!menu.contains(divider)) menu.appendChild(divider);
      if (!menu.contains(histBtn)) menu.appendChild(histBtn);
      if (!menu.contains(ceoBtn)) menu.appendChild(ceoBtn);
      if (!menu.contains(acctBtn)) menu.appendChild(acctBtn);
    }
    window.__mountEnterpriseMenuItems = mountIntoHamburger;
    mountIntoHamburger();

    // ---- History Sidebar Drawer ----
    const drawer = document.createElement("aside");
    drawer.id = "entHistoryDrawer";
    drawer.className = "ent-drawer";
    drawer.innerHTML = `
      <div class="ent-m-head">
        <div class="ent-m-title">🕘 Conversation History (Server)</div>
        <button type="button" class="ent-m-close" id="entHistClose">✕</button>
      </div>
      <div style="padding:12px;display:flex;gap:8px;border-bottom:1px solid #25201b">
        <input id="entHistSearch" class="ent-input" style="flex:1" placeholder="Search past conversations..." />
        <button type="button" class="ent-btn primary" id="entHistNew">+ New</button>
      </div>
      <div id="entHistList" style="padding:12px;overflow-y:auto;display:grid;gap:8px;align-content:start;flex:1"></div>
    `;
    document.body.appendChild(drawer);

    async function loadHistoryList(q = "") {
      const listEl = drawer.querySelector("#entHistList");
      listEl.innerHTML = `<div style="color:#9c9388;font-size:12px">Loading history...</div>`;
      try {
        const qs = q ? `?q=${encodeURIComponent(q)}` : "";
        const r = await fetch(`/api/v1/orchestrator/conversations${qs}`, { cache: "no-store" });
        const d = await r.json();
        const items = d.conversations || [];
        if (!items.length) {
          listEl.innerHTML = `<div style="color:#8b8378;font-size:12px">No saved conversations for this account yet.</div>`;
          return;
        }
        listEl.innerHTML = "";
        items.forEach((c) => {
          const row = document.createElement("div");
          row.className = "ent-hist-item";
          row.innerHTML = `
            <div style="min-width:0;flex:1">
              <div style="font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${String(c.title || "Chat Session").replaceAll("<", "&lt;")}</div>
              <div style="font:10px var(--mono);color:#948b80;margin-top:2px">${(c.updated_at || "").slice(0, 16).replace("T", " ")}</div>
            </div>
            <button type="button" class="ent-btn danger" style="padding:3px 7px;font-size:10px" data-del="${c.id}">✕</button>
          `;
          row.onclick = async (e) => {
            if (e.target.closest("[data-del]")) {
              e.stopPropagation();
              await fetch(`/api/v1/orchestrator/conversations/${encodeURIComponent(c.id)}`, { method: "DELETE" });
              loadHistoryList(drawer.querySelector("#entHistSearch").value);
              return;
            }
            const gr = await fetch(`/api/v1/orchestrator/conversations/${encodeURIComponent(c.id)}`);
            if (!gr.ok) return;
            const conv = await gr.json();
            window.__activeConversationId = conv.id;
            const msgs = conv.messages || [];
            const lastAssistant = [...msgs].reverse().find((m) => m.role === "assistant");
            const lastUser = [...msgs].reverse().find((m) => m.role === "user");
            if (lastAssistant) {
              window.dispatchEvent(
                new CustomEvent("agentos:run", {
                  detail: {
                    provider: lastAssistant.provider || "ollama",
                    title: `🕘 ${conv.title}`,
                    prompt: lastUser?.content || "",
                    answer: lastAssistant.content,
                    preview: lastAssistant.content.slice(0, 240),
                    time: lastAssistant.created_at,
                    ok: true,
                  },
                })
              );
            }
            drawer.classList.remove("open");
          };
          listEl.appendChild(row);
        });
      } catch (e) {
        listEl.innerHTML = `<div style="color:#ff9b93;font-size:12px">Failed to load history: ${e.message}</div>`;
      }
    }

    histBtn.onclick = () => {
      closeOverflowMenu();
      drawer.classList.add("open");
      loadHistoryList();
    };
    drawer.querySelector("#entHistClose").onclick = () => drawer.classList.remove("open");
    drawer.querySelector("#entHistSearch").oninput = (e) => loadHistoryList(e.target.value);
    drawer.querySelector("#entHistNew").onclick = () => {
      window.__activeConversationId = null;
      document.getElementById("newTask")?.click();
      drawer.classList.remove("open");
    };

    // ---- Team Login Modal ----
    const loginOverlay = document.createElement("div");
    loginOverlay.id = "entLoginOverlay";
    loginOverlay.className = "ent-overlay";
    loginOverlay.innerHTML = `
      <div class="ent-modal" style="width:min(440px,94vw)">
        <div class="ent-m-head">
          <div class="ent-m-title">🔐 Department Account (RBAC L1–L5)</div>
          <button type="button" class="ent-m-close" id="entLoginClose">✕</button>
        </div>
        <div class="ent-m-body">
          <div id="entCurrentUserBox" style="background:#0f0d0c;border:1px solid #2b2620;border-radius:10px;padding:11px;font-size:12.5px"></div>
          <form id="entLoginForm" style="display:grid;gap:10px">
            <input id="entLoginUser" class="ent-input" placeholder="Username (e.g. admin or staff1)" autocomplete="username" required />
            <input id="entLoginPass" class="ent-input" type="password" placeholder="Password" autocomplete="current-password" required />
            <div id="entLoginErr" style="color:#ff9b93;font-size:12px;display:none"></div>
            <div style="display:flex;gap:8px;justify-content:flex-end">
              <button type="button" class="ent-btn danger" id="entLogoutBtn">Sign Out</button>
              <button type="submit" class="ent-btn primary">Sign In</button>
            </div>
          </form>
        </div>
      </div>
    `;
    document.body.appendChild(loginOverlay);

    // ---- CEO / Manager Dashboard Modal ----
    const ceoOverlay = document.createElement("div");
    ceoOverlay.id = "entCeoOverlay";
    ceoOverlay.className = "ent-overlay";
    ceoOverlay.innerHTML = `
      <div class="ent-modal">
        <div class="ent-m-head">
          <div class="ent-m-title">📊 Department Governance Dashboard (CEO & Manager)</div>
          <button type="button" class="ent-m-close" id="entCeoClose">✕</button>
        </div>
        <div class="ent-m-body" id="entCeoBody">Loading data...</div>
      </div>
    `;
    document.body.appendChild(ceoOverlay);

    async function refreshMe() {
      try {
        const r = await fetch("/api/v1/team/me", { cache: "no-store" });
        if (r.ok) {
          const d = await r.json();
          if (d.user) currentUser = d.user;
        }
      } catch {}
      const roleTag = currentUser.role === "owner" ? "Owner" : currentUser.role === "manager" ? "Manager" : "Staff";
      const badgeText = `${currentUser.display_name || currentUser.username || roleTag} · L${currentUser.access_level}`;
      acctBtn.textContent = `👤 ${badgeText}`;
      acctBtn.style.display = "none";
      if (roleBadge) {
        roleBadge.innerHTML = `<span style="width:7px;height:7px;border-radius:999px;background:#34d17a;box-shadow:0 0 6px #34d17a"></span><span>${badgeText}</span>`;
      }
      ceoBtn.style.display = currentUser.is_manager || currentUser.is_owner ? "block" : "none";
      mountIntoHamburger();
      const box = loginOverlay.querySelector("#entCurrentUserBox");
      if (box) {
        box.innerHTML = `Signed in as: <b>${currentUser.display_name}</b> (<code>${currentUser.username}</code>) · Role: <b>${roleTag}</b> · Clearance: <b>L${currentUser.access_level}</b>`;
      }
    }

    acctBtn.onclick = () => {
      closeOverflowMenu();
      if (typeof window.openWorkroomLoginGate === "function") {
        window.openWorkroomLoginGate(1);
        return;
      }
      refreshMe();
      loginOverlay.classList.add("open");
    };
    loginOverlay.querySelector("#entLoginClose").onclick = () => loginOverlay.classList.remove("open");
    loginOverlay.onclick = (e) => { if (e.target === loginOverlay) loginOverlay.classList.remove("open"); };
    function purgeBrowserActivityCache() {
      try {
        ["agentos:recent", "agentos:history", "agentos:runs", "agentos:tasks"].forEach((k) => localStorage.removeItem(k));
        window.__activeConversationId = null;
        const resEl = document.getElementById("ab-result");
        if (resEl) resEl.textContent = "";
        const expHolder = document.getElementById("ab-export-holder");
        if (expHolder) expHolder.innerHTML = "";
      } catch {}
    }

    loginOverlay.querySelector("#entLogoutBtn").onclick = async () => {
      await fetch("/api/v1/team/logout", { method: "POST" });
      purgeBrowserActivityCache();
      loginOverlay.classList.remove("open");
      await refreshMe();
      window.location.reload();
    };
    loginOverlay.querySelector("#entLoginForm").onsubmit = async (e) => {
      e.preventDefault();
      const errEl = loginOverlay.querySelector("#entLoginErr");
      errEl.style.display = "none";
      const username = loginOverlay.querySelector("#entLoginUser").value.trim();
      const password = loginOverlay.querySelector("#entLoginPass").value;
      const r = await fetch("/api/v1/team/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        errEl.textContent = d.error || d.detail || "Sign in failed.";
        errEl.style.display = "block";
        return;
      }
      purgeBrowserActivityCache();
      loginOverlay.querySelector("#entLoginPass").value = "";
      loginOverlay.classList.remove("open");
      await refreshMe();
      window.location.reload();
    };

    async function renderCeoDashboard() {
      const body = ceoOverlay.querySelector("#entCeoBody");
      body.innerHTML = `<div style="color:#9c9388">Loading CEO report...</div>`;
      const [r, otpResp] = await Promise.all([
        fetch("/api/v1/team/dashboard", { cache: "no-store" }),
        fetch("/api/v1/team/otp/list", { cache: "no-store" }).catch(() => null),
      ]);
      if (!r.ok) {
        body.innerHTML = `<div style="color:#ff9b93">Access denied to CEO Dashboard (HTTP ${r.status}).</div>`;
        return;
      }
      const d = await r.json();
      const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
      const otpData = (otpResp && otpResp.ok) ? await otpResp.json().catch(() => ({ codes: [] })) : { codes: [] };
      const otpListHtml = (otpData.codes || []).length
        ? (otpData.codes || []).map(c => {
            const isLive = !!c.active_session;
            const isExpired = !!c.expired;
            const badge = isLive
              ? `<span style="color:#4ade80;font-size:10.5px;font-weight:700">● ONLINE</span>`
              : isExpired
                ? `<span style="color:#8b8378;font-size:10.5px">EXPIRED</span>`
                : `<span style="color:#ffd28a;font-size:10.5px">⏳ READY</span>`;
            const copyPayload = `Username: ${c.otp_username || "-"}\nPassword: ${c.otp_password || "-"}`;
            const actionLabel = isLive ? "Lock & Disconnect" : (isExpired ? "Delete" : "Lock & Delete");
            return `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:7px 10px;background:#181512;border:1px solid ${isLive ? "#22543d" : "#2e2923"};opacity:${isExpired ? ".65" : "1"};border-radius:8px;font:600 11.5px var(--mono);">
              <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
                ${badge}
                <span style="color:#d6cec3">User: <b style="color:#fff">${esc(c.otp_username || "-")}</b></span>
                <span style="color:#d6cec3">Pass: <b style="color:#ffd28a">${esc(c.otp_password || "-")}</b></span>
              </div>
              <div style="display:flex;align-items:center;gap:6px">
                ${isExpired ? "" : `<button type="button" class="ent-btn" data-copy-otp="${esc(copyPayload)}" style="padding:2px 8px;font-size:10.5px">Copy</button>`}
                <button type="button" class="ent-btn" data-revoke-otp="${esc(c.code)}" style="padding:2px 8px;font-size:10.5px;border-color:#5a2424;color:#ff8f8f">${actionLabel}</button>
              </div>
            </div>`;
          }).join("")
        : `<div style="color:#8b8378;font-size:11.5px">No active temporary accounts. Click "+ Generate Temp Login" to auto-create a random username &amp; password.</div>`;

      const usersHtml = (d.users || [])
        .map(
          (u) => {
            const dot = u.online
              ? `<span title="Online now" style="display:inline-block;width:8px;height:8px;border-radius:999px;background:#34d17a;box-shadow:0 0 6px #34d17a;margin-right:6px;vertical-align:middle"></span>`
              : `<span title="Offline" style="display:inline-block;width:8px;height:8px;border-radius:999px;background:#444;margin-right:6px;vertical-align:middle"></span>`;
            const pwDisplay = u.ceo_password
              ? `<code style="color:#ffd28a;font-size:11px">${String(u.ceo_password).replaceAll("<", "&lt;")}</code>`
              : `<span style="color:#777;font-size:10.5px">(hashed)</span>`;
            const delBtn = (!u.active && u.role !== "owner")
              ? `<button type="button" class="ent-btn danger" data-del-uid="${u.user_id}" data-del-name="${u.username}" style="padding:4px 8px;font-size:10.5px;margin-left:5px">Delete</button>`
              : "";
            return `
          <tr>
            <td>${dot}<b>${u.username}</b><br><span style="color:#9b9286;font-size:11px">${u.display_name}</span></td>
            <td>${pwDisplay}</td>
            <td>${u.role.toUpperCase()}</td>
            <td>L${u.access_level}</td>
            <td>${u.can_use_antigravity ? "✓ Yes" : "—"}</td>
            <td>${u.active ? '<span style="color:#8ff0b7">Active</span>' : '<span style="color:#ff9b93">Locked</span>'}</td>
            <td>
              <button type="button" class="ent-btn ${u.active ? "danger" : "primary"}" data-toggle-uid="${u.user_id}" data-next-active="${u.active ? "0" : "1"}" style="padding:4px 8px;font-size:10.5px">
                ${u.active ? "Lock" : "Unlock"}
              </button>${delBtn}
            </td>
          </tr>`;
          }
        )
        .join("");

      const gapsHtml = (d.knowledge_gaps || []).length
        ? (d.knowledge_gaps || [])
            .map((g) => `<li style="margin:3px 0"><code>${g.username}</code>: ${String(g.query_preview).replaceAll("<", "&lt;")}</li>`)
            .join("")
        : `<li style="color:#8b8378">No unanswered internal knowledge queries recorded yet.</li>`;

      body.innerHTML = `
        <div class="ent-kpis">
          <div class="ent-kpi"><div class="ent-kpi-lbl">Active Members</div><div class="ent-kpi-val">${d.active_users}/${d.total_users}</div></div>
          <div class="ent-kpi"><div class="ent-kpi-lbl">Total AI Requests</div><div class="ent-kpi-val">${d.total_requests}</div></div>
          <div class="ent-kpi"><div class="ent-kpi-lbl">Zero-Trust Blocked</div><div class="ent-kpi-val" style="color:#ff9b93">${d.zero_trust_blocked}</div></div>
          <div class="ent-kpi"><div class="ent-kpi-lbl">Avg Latency (ms)</div><div class="ent-kpi-val">${d.avg_latency_ms}</div></div>
          <div class="ent-kpi"><div class="ent-kpi-lbl">M4 Pro Slots</div><div class="ent-kpi-val">${d.router?.active_llm ?? 0}/${d.router?.max_concurrent_llm ?? 3}</div></div>
        </div>

        <div style="background:#0f0d0c;border:1px solid #2b2620;border-radius:12px;padding:12px">
          <div style="font:700 12px var(--mono);color:#cbe89e;margin-bottom:8px">+ CREATE NEW TEAM MEMBER (5–10 SEATS)</div>
          <form id="entAddUserForm" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;align-items:center">
            <input name="username" class="ent-input" placeholder="username (e.g. alex_sales)" required />
            <input name="display_name" class="ent-input" placeholder="Full name" required />
            <input name="password" type="password" class="ent-input" placeholder="Password (6+ chars, letters & numbers)" minlength="6" required />
            <select name="role" class="ent-select">
              <option value="staff">Staff</option>
              <option value="manager">Manager</option>
            </select>
            <select name="access_level" class="ent-select">
              <option value="1">Level L1 (General)</option>
              <option value="2" selected>Level L2 (Staff)</option>
              <option value="3">Level L3 (Manager)</option>
              <option value="4">Level L4 (Department Head)</option>
            </select>
            <label style="font-size:11.5px;display:flex;align-items:center;gap:6px"><input type="checkbox" name="can_use_antigravity" /> Allow Antigravity</label>
            <button type="submit" class="ent-btn primary">+ Create Account</button>
          </form>
        </div>

        <div style="background:#0f0d0c;border:1px solid #2b2620;border-radius:12px;padding:12px">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;flex-wrap:wrap">
            <div style="font:700 12px var(--mono);color:#8ff0b7">🔑 TEMPORARY ACCESS (AUTO USERNAME &amp; PASSWORD · REVOCABLE)</div>
            <div style="display:flex;align-items:center;gap:6px">
              <select id="entOtpTtlSelect" style="background:#181512;border:1px solid #2e2923;border-radius:7px;padding:4px 8px;color:#fff;font-size:11.5px;outline:none">
                <option value="15" selected>15 min</option>
                <option value="30">30 min</option>
                <option value="60">1 hour</option>
                <option value="120">2 hours</option>
              </select>
              <button type="button" class="ent-btn" id="entClearOldOtpBtn" style="padding:4px 10px;font-size:11px;border-color:#5a2424;color:#ff8f8f">Clear Old</button>
              <button type="button" class="ent-btn primary" id="entGenOtpBtn" style="padding:4px 10px;font-size:11px">+ Generate Temp Login</button>
            </div>
          </div>
          <div id="entOtpStatus" style="font-size:11.5px;color:#8ff0b7;margin-bottom:6px;display:none"></div>
          <div style="display:grid;gap:6px">${otpListHtml}</div>
        </div>

        <div>
          <div style="font:700 12px var(--mono);color:#e4ded5;margin-bottom:6px">TEAM ACCOUNTS & CLEARANCE LEVELS (CEO VIEW)</div>
          <table class="ent-table">
            <thead><tr><th>Member</th><th>Password</th><th>Role</th><th>Level</th><th>Antigravity</th><th>Status</th><th>Action</th></tr></thead>
            <tbody>${usersHtml}</tbody>
          </table>
        </div>

        <div style="background:#0f0d0c;border:1px solid #2b2620;border-radius:12px;padding:12px">
          <div style="font:700 12px var(--mono);color:#ffd28a;margin-bottom:6px">KNOWLEDGE GAPS (UNMATCHED INTERNAL QUERIES)</div>
          <ul style="margin:0;padding-left:18px;font-size:12px;color:#d6cec3">${gapsHtml}</ul>
        </div>
      `;

      body.querySelector("#entAddUserForm").onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const resp = await fetch("/api/v1/team/users", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            username: fd.get("username"),
            display_name: fd.get("display_name"),
            password: fd.get("password"),
            role: fd.get("role"),
            access_level: parseInt(fd.get("access_level"), 10),
            can_use_antigravity: fd.get("can_use_antigravity") === "on",
          }),
        });
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          window.alert(err.error || err.detail || "Unable to create account.");
          return;
        }
        renderCeoDashboard();
      };

      body.querySelectorAll("[data-toggle-uid]").forEach((btn) => {
        btn.onclick = async () => {
          await fetch(`/api/v1/team/users/${encodeURIComponent(btn.dataset.toggleUid)}`, {
            method: "PATCH",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ active: btn.dataset.nextActive === "1" }),
          });
          renderCeoDashboard();
        };
      });

      body.querySelectorAll("[data-del-uid]").forEach((btn) => {
        btn.onclick = async () => {
          if (!window.confirm(`Permanently delete locked account '${btn.dataset.delName}'?`)) return;
          const resp = await fetch(`/api/v1/team/users/${encodeURIComponent(btn.dataset.delUid)}`, { method: "DELETE" });
          if (!resp.ok) {
            const err = await resp.json().catch(() => ({}));
            window.alert(err.detail || err.error || "Unable to delete user.");
            return;
          }
          renderCeoDashboard();
        };
      });

      const genOtpBtn = body.querySelector("#entGenOtpBtn");
      if (genOtpBtn) {
        genOtpBtn.onclick = async () => {
          const ttlSel = body.querySelector("#entOtpTtlSelect");
          const statusEl = body.querySelector("#entOtpStatus");
          const ttlMinutes = parseInt(ttlSel ? ttlSel.value : "15", 10) || 15;
          genOtpBtn.disabled = true;
          try {
            const resp = await fetch("/api/v1/team/otp/generate", {
              method: "POST",
              headers: { "content-type": "application/json" },
              body: JSON.stringify({ username: "admin", ttl_minutes: ttlMinutes }),
            });
            const out = await resp.json().catch(() => ({}));
            if (resp.ok && out.otp_username) {
              const clipText = `Username: ${out.otp_username}\nPassword: ${out.otp_password}`;
              try { await navigator.clipboard.writeText(clipText); } catch {}
              await renderCeoDashboard();
              const st = body.querySelector("#entOtpStatus");
              if (st) {
                st.style.display = "block";
                st.textContent = `✓ Created & copied (${ttlMinutes}m) — User: ${out.otp_username} · Pass: ${out.otp_password}`;
              }
            } else if (statusEl) {
              statusEl.style.display = "block";
              statusEl.style.color = "#ff8f8f";
              statusEl.textContent = out.detail || out.error || "Unable to generate temporary login.";
            }
          } finally {
            genOtpBtn.disabled = false;
          }
        };
      }

      body.querySelectorAll("[data-copy-otp]").forEach((btn) => {
        btn.onclick = async () => {
          try { await navigator.clipboard.writeText(btn.dataset.copyOtp); } catch {}
          btn.textContent = "Copied!";
          setTimeout(() => (btn.textContent = "Copy"), 1200);
        };
      });

      const clearOldBtn = body.querySelector("#entClearOldOtpBtn");
      if (clearOldBtn) {
        clearOldBtn.onclick = async () => {
          clearOldBtn.disabled = true;
          try {
            await fetch("/api/v1/team/otp/clear-old", { method: "POST" });
          } finally {
            renderCeoDashboard();
          }
        };
      }

      body.querySelectorAll("[data-revoke-otp]").forEach((btn) => {
        btn.onclick = async () => {
          btn.disabled = true;
          await fetch("/api/v1/team/otp/revoke", {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ code: btn.dataset.revokeOtp }),
          });
          renderCeoDashboard();
        };
      });
    }

    ceoBtn.onclick = () => {
      closeOverflowMenu();
      ceoOverlay.classList.add("open");
      renderCeoDashboard();
    };
    ceoOverlay.querySelector("#entCeoClose").onclick = () => ceoOverlay.classList.remove("open");
    ceoOverlay.onclick = (e) => { if (e.target === ceoOverlay) ceoOverlay.classList.remove("open"); };

    await refreshMe();
    attachExportObserver();
    initContextWindowWidget();
  }

  function initContextWindowWidget() {
    const ptools = document.querySelector("#promptComposer .ptools");
    if (!ptools || document.getElementById("ctxRingWrap")) return;

    const wrap = document.createElement("div");
    wrap.id = "ctxRingWrap";
    wrap.className = "ctx-wrap";

    const r = 7.6;
    const circ = 2 * Math.PI * r;
    const miniR = 5.8;
    const miniCirc = 2 * Math.PI * miniR;

    wrap.innerHTML = `
      <div class="ctx-overflow-pill" id="ctxOverflowPill" role="alert">⚠️ Context nearly full · Click to inspect</div>
      <button type="button" class="ctx-ring-btn" id="ctxRingBtn" aria-label="Context Window & Usage" aria-expanded="false" title="Context Window & Usage">
        <svg class="ctx-ring-svg" viewBox="0 0 20 20" aria-hidden="true">
          <circle class="ctx-ring-track" cx="10" cy="10" r="${r}"></circle>
          <circle class="ctx-ring-arc" id="ctxRingArc" cx="10" cy="10" r="${r}" stroke-dasharray="${circ.toFixed(2)}" stroke-dashoffset="${circ.toFixed(2)}"></circle>
        </svg>
      </button>
      <div class="ctx-popover" id="ctxPopover" role="dialog" aria-label="Context Window & System Usage">
        <div class="ctx-sec">
          <div class="ctx-sec-label">Context Window</div>
          <div class="ctx-top-row">
            <span class="ctx-pct" id="ctxPctLabel">0% used</span>
            <span class="ctx-tok" id="ctxTokLabel">0 of 32K tokens</span>
          </div>
          <div class="ctx-bar">
            <div class="ctx-bar-sys" id="ctxBarSys" style="width:0%"></div>
            <div class="ctx-bar-conv" id="ctxBarConv" style="width:0%"></div>
          </div>
          <div class="ctx-list">
            <div class="ctx-row"><span class="ctx-row-l"><i class="ctx-dot sys"></i><span>Instructions and tools</span></span><span class="ctx-val" id="ctxSysVal">0</span></div>
            <div class="ctx-row"><span class="ctx-row-l"><i class="ctx-dot conv" id="ctxConvDot"></i><span>Conversation</span></span><span class="ctx-val" id="ctxConvVal">0</span></div>
            <div class="ctx-row"><span class="ctx-row-l"><i class="ctx-dot free"></i><span>Free</span></span><span class="ctx-val" id="ctxFreeVal">32K</span></div>
          </div>
          <div class="ctx-alert" id="ctxCritAlert">
            <span>⚠️ Context overflow risk — older context may be truncated.</span>
            <button type="button" id="ctxResetChatBtn">New Chat</button>
          </div>
        </div>
        <div class="ctx-sec">
          <div class="ctx-sec-label">Usage</div>
          <div class="ctx-u-group">
            <div class="ctx-u-title">Local M4 Pro Engine (Ollama)</div>
            <div class="ctx-u-row">
              <div class="ctx-u-meta"><span class="ctx-u-name">Active LLM slots</span><span class="ctx-u-sub" id="ctxSlotSub">mac-m4-pro · 3 parallel slots</span></div>
              <div class="ctx-u-right"><span id="ctxSlotVal">100% free</span><svg class="ctx-mini-ring" viewBox="0 0 16 16"><circle class="t" cx="8" cy="8" r="${miniR}"/><circle class="a" id="ctxSlotArc" cx="8" cy="8" r="${miniR}" stroke-dasharray="${miniCirc.toFixed(2)}" stroke-dashoffset="0"/></svg></div>
            </div>
            <div class="ctx-u-row">
              <div class="ctx-u-meta"><span class="ctx-u-name">Queue capacity</span><span class="ctx-u-sub" id="ctxQueueSub">0 queued requests</span></div>
              <div class="ctx-u-right"><span id="ctxQueueVal">100% free</span><svg class="ctx-mini-ring" viewBox="0 0 16 16"><circle class="t" cx="8" cy="8" r="${miniR}"/><circle class="a" id="ctxQueueArc" cx="8" cy="8" r="${miniR}" stroke-dasharray="${miniCirc.toFixed(2)}" stroke-dashoffset="0"/></svg></div>
            </div>
          </div>
          <div class="ctx-u-group">
            <div class="ctx-u-title">Cloud & Security Bridge</div>
            <div class="ctx-u-row">
              <div class="ctx-u-meta"><span class="ctx-u-name">Gemini & Antigravity</span><span class="ctx-u-sub" id="ctxCloudSub">Checking connectors...</span></div>
              <div class="ctx-u-right"><span id="ctxCloudVal">Ready</span><svg class="ctx-mini-ring" viewBox="0 0 16 16"><circle class="t" cx="8" cy="8" r="${miniR}"/><circle class="a" id="ctxCloudArc" cx="8" cy="8" r="${miniR}" stroke-dasharray="${miniCirc.toFixed(2)}" stroke-dashoffset="0"/></svg></div>
            </div>
            <div class="ctx-u-row">
              <div class="ctx-u-meta"><span class="ctx-u-name">Zero-Trust 4-Layer Guard</span><span class="ctx-u-sub" id="ctxZtSub">Hybrid RAG bge-m3 active</span></div>
              <div class="ctx-u-right"><span id="ctxZtVal">L5</span><svg class="ctx-mini-ring" viewBox="0 0 16 16"><circle class="t" cx="8" cy="8" r="${miniR}"/><circle class="a" id="ctxZtArc" cx="8" cy="8" r="${miniR}" stroke-dasharray="${miniCirc.toFixed(2)}" stroke-dashoffset="0"/></svg></div>
            </div>
          </div>
        </div>
      </div>
    `;

    const voiceBtn = document.getElementById("voiceButton");
    if (voiceBtn && voiceBtn.parentElement === ptools) {
      ptools.insertBefore(wrap, voiceBtn);
    } else {
      ptools.appendChild(wrap);
    }

    const ringBtn = wrap.querySelector("#ctxRingBtn");
    const ringArc = wrap.querySelector("#ctxRingArc");
    const popover = wrap.querySelector("#ctxPopover");
    const overflowPill = wrap.querySelector("#ctxOverflowPill");
    const critAlert = popover.querySelector("#ctxCritAlert");
    document.body.appendChild(popover);

    function positionPopover() {
      const rect = ringBtn.getBoundingClientRect();
      const popW = Math.min(336, window.innerWidth - 24);
      const left = Math.max(12, Math.min(window.innerWidth - popW - 12, rect.right - popW));
      const popH = popover.offsetHeight || 420;
      const top = Math.max(12, rect.top - popH - 12);
      popover.style.left = `${left}px`;
      popover.style.top = `${top}px`;
    }

    const fmtTok = (n) => {
      if (n >= 1000000) return `${(n / 1000000).toFixed(n % 1000000 === 0 ? 0 : 1)}M`;
      if (n >= 1000) return `${Math.round(n / 1000)}K`;
      return String(Math.max(0, Math.round(n)));
    };

    function getModelContextLimit(modelName, providerName) {
      const m = String(modelName || "").toLowerCase();
      const p = String(providerName || "").toLowerCase();
      if (p === "gemini" || m.includes("gemini")) return 1000000;
      if (p === "claude-desktop" || p === "antigravity-desktop" || m.includes("claude") || m.includes("antigravity")) return 200000;
      if (p === "codex" || m.includes("codex") || m.includes("gpt")) return 128000;
      if (m.includes("qwen3:14b")) return 40000;
      return 32000;
    }

    function setMiniRing(el, pctLeft, color) {
      if (!el) return;
      const clamped = Math.max(0, Math.min(100, pctLeft));
      el.style.strokeDashoffset = (miniCirc * (1 - clamped / 100)).toFixed(2);
      el.style.stroke = color;
    }

    function updateContextMetrics() {
      const stats = typeof window.__workroomContextStats === "function"
        ? window.__workroomContextStats()
        : { turns: 0, historyChars: 0, activeModel: "qwen2.5vl:7b", activeProvider: "ollama" };
      const draftText = document.getElementById("commandInput")?.value || "";
      const attachCount = document.querySelectorAll("#attachList .chip").length;

      const limit = getModelContextLimit(stats.activeModel, stats.activeProvider);
      const sysTokens = 1800 + attachCount * 2400;
      const convTokens = Math.ceil(((stats.historyChars || 0) + draftText.length) / 3.8);
      const usedTokens = Math.min(limit, sysTokens + convTokens);
      const freeTokens = Math.max(0, limit - usedTokens);
      const pctUsed = Math.min(100, Math.round((usedTokens / limit) * 100));

      let color = "#3ce085";
      ringBtn.classList.remove("state-warn", "state-crit");
      if (pctUsed >= 85) {
        color = "#ff5a5f";
        ringBtn.classList.add("state-crit");
      } else if (pctUsed >= 65) {
        color = "#f5b942";
        ringBtn.classList.add("state-warn");
      }

      const visualPct = Math.max(4, pctUsed);
      ringArc.style.stroke = color;
      ringArc.style.strokeDashoffset = (circ * (1 - visualPct / 100)).toFixed(2);

      const pctEl = popover.querySelector("#ctxPctLabel");
      pctEl.textContent = `${pctUsed}% used`;
      pctEl.style.color = pctUsed >= 65 ? color : "#fff";
      popover.querySelector("#ctxTokLabel").textContent = `${fmtTok(usedTokens)} of ${fmtTok(limit)} tokens`;

      const sysPct = Math.min(100, (sysTokens / limit) * 100);
      const convPct = Math.min(100 - sysPct, (convTokens / limit) * 100);
      popover.querySelector("#ctxBarSys").style.width = `${sysPct.toFixed(1)}%`;
      const convBar = popover.querySelector("#ctxBarConv");
      convBar.style.width = `${convPct.toFixed(1)}%`;
      convBar.style.background = color;
      popover.querySelector("#ctxConvDot").style.background = color;

      popover.querySelector("#ctxSysVal").textContent = fmtTok(sysTokens);
      popover.querySelector("#ctxConvVal").textContent = fmtTok(convTokens);
      popover.querySelector("#ctxFreeVal").textContent = fmtTok(freeTokens);

      const isCrit = pctUsed >= 85;
      critAlert.classList.toggle("show", isCrit);
      overflowPill.textContent = `⚠️ Context ${pctUsed}% full — nearly overflowing`;
      overflowPill.classList.toggle("show", isCrit && !popover.classList.contains("open"));
      ringBtn.title = `Context Window: ${pctUsed}% used (${fmtTok(usedTokens)} / ${fmtTok(limit)})`;
    }

    async function refreshEngineUsage() {
      try {
        const [rRouter, rHealth] = await Promise.all([
          fetch("/api/v1/orchestrator/router/status", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
          fetch("/api/health", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
        ]);
        if (rRouter) {
          const maxLlm = rRouter.max_concurrent_llm || 3;
          const actLlm = rRouter.active_requests || 0;
          const slotFreePct = Math.round(((maxLlm - actLlm) / maxLlm) * 100);
          const slotColor = slotFreePct <= 20 ? "#ff5a5f" : slotFreePct <= 50 ? "#f5b942" : "#3ce085";
          popover.querySelector("#ctxSlotVal").textContent = `${slotFreePct}% free`;
          popover.querySelector("#ctxSlotVal").style.color = slotColor;
          popover.querySelector("#ctxSlotSub").textContent = `${rRouter.node_id || "mac-m4-pro"} · ${actLlm}/${maxLlm} active`;
          setMiniRing(popover.querySelector("#ctxSlotArc"), slotFreePct, slotColor);

          const maxQ = rRouter.max_queue_depth || 24;
          const curQ = rRouter.queued_requests || 0;
          const qFreePct = Math.round(((maxQ - curQ) / maxQ) * 100);
          const qColor = qFreePct <= 20 ? "#ff5a5f" : qFreePct <= 50 ? "#f5b942" : "#3ce085";
          popover.querySelector("#ctxQueueVal").textContent = `${qFreePct}% free`;
          popover.querySelector("#ctxQueueVal").style.color = qColor;
          popover.querySelector("#ctxQueueSub").textContent = `${curQ} queued of ${maxQ}`;
          setMiniRing(popover.querySelector("#ctxQueueArc"), qFreePct, qColor);
        }
        if (rHealth) {
          const gemOk = !!rHealth.geminiApi?.configured;
          const agOk = !!rHealth.mcp?.clients?.antigravityDesktop?.configured || !!rHealth.codex?.ready;
          const cloudPct = gemOk && agOk ? 100 : gemOk || agOk ? 60 : 0;
          const cloudColor = cloudPct === 100 ? "#3ce085" : cloudPct > 0 ? "#f5b942" : "#ff5a5f";
          popover.querySelector("#ctxCloudVal").textContent = gemOk ? "Connected" : "Local only";
          popover.querySelector("#ctxCloudVal").style.color = cloudColor;
          popover.querySelector("#ctxCloudSub").textContent = `Gemini: ${gemOk ? "API Key" : "Off"} · MCP: ${rHealth.mcp?.configured ? "Active" : "Off"}`;
          setMiniRing(popover.querySelector("#ctxCloudArc"), Math.max(15, cloudPct), cloudColor);
        }
        const lvl = currentUser?.access_level ?? 5;
        popover.querySelector("#ctxZtVal").textContent = `Active · L${lvl}`;
        popover.querySelector("#ctxZtVal").style.color = "#3ce085";
        setMiniRing(popover.querySelector("#ctxZtArc"), 100, "#3ce085");
      } catch {}
    }

    const togglePopover = (force) => {
      const next = typeof force === "boolean" ? force : !popover.classList.contains("open");
      popover.classList.toggle("open", next);
      ringBtn.setAttribute("aria-expanded", String(next));
      if (next) {
        overflowPill.classList.remove("show");
        updateContextMetrics();
        positionPopover();
        refreshEngineUsage();
      } else {
        updateContextMetrics();
      }
    };
    window.addEventListener("resize", () => { if (popover.classList.contains("open")) positionPopover(); });
    window.addEventListener("scroll", () => { if (popover.classList.contains("open")) positionPopover(); }, true);

    ringBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      togglePopover();
    });
    overflowPill.addEventListener("click", (e) => {
      e.stopPropagation();
      togglePopover(true);
    });
    popover.addEventListener("click", (e) => e.stopPropagation());
    popover.querySelector("#ctxResetChatBtn").addEventListener("click", () => {
      document.getElementById("newTask")?.click();
      togglePopover(false);
    });
    document.addEventListener("click", () => {
      if (popover.classList.contains("open")) togglePopover(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && popover.classList.contains("open")) togglePopover(false);
    });

    let draftTimer = null;
    document.getElementById("commandInput")?.addEventListener("input", () => {
      clearTimeout(draftTimer);
      draftTimer = setTimeout(updateContextMetrics, 120);
    });
    window.addEventListener("agentos:run", () => setTimeout(() => { updateContextMetrics(); refreshEngineUsage(); }, 150));
    window.addEventListener("agentos:context-reset", () => setTimeout(updateContextMetrics, 60));
    document.getElementById("modelMenu")?.addEventListener("click", () => setTimeout(updateContextMetrics, 80));
    document.getElementById("agentChips")?.addEventListener("click", () => setTimeout(updateContextMetrics, 80));

    const attachList = document.getElementById("attachList");
    if (attachList) {
      new MutationObserver(updateContextMetrics).observe(attachList, { childList: true });
    }

    window.__refreshWorkroomContextRing = updateContextMetrics;
    updateContextMetrics();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initEnterpriseControls);
  } else {
    initEnterpriseControls();
  }
})();
