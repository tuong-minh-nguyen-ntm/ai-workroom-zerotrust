(() => {
  const STORAGE_KEY = "ai_workroom_db_vault_folders_v1";
  const ROLES_KEY = "ai_workroom_db_vault_roles_v1";
  const DEFAULT_ROLES = [
    { id: "role_l4", level: 4, label: "Director / Admin", color: "#ff5f57" },
    { id: "role_l3", level: 3, label: "Manager", color: "#ff9f0a" },
    { id: "role_l2", level: 2, label: "Staff", color: "#28c840" },
    { id: "role_l1", level: 1, label: "Guest / Read-Only", color: "#0a84ff" },
  ];

  function loadRoles() {
    try {
      const raw = localStorage.getItem(ROLES_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length) return parsed;
      }
    } catch {}
    return DEFAULT_ROLES.map((r) => ({ ...r }));
  }

  function saveRoles(rolesList) {
    try {
      localStorage.setItem(ROLES_KEY, JSON.stringify(rolesList));
    } catch {}
  }

  let roles = loadRoles();

  function getRole(roleId) {
    return roles.find((r) => r.id === roleId) || roles[roles.length - 1] || DEFAULT_ROLES[2];
  }

  function loadFolders() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length) return parsed;
      }
    } catch {}
    return [{ name: "Mac_Default", tag: "role_l2" }];
  }

  function saveFolders(folders) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(folders));
    } catch {}
  }

  let folders = loadFolders();
  let activeView = "__recent__"; // "__recent__" or folder name
  let viewMode = "grid"; // "grid" | "list"
  let searchQuery = "";
  let selectedFileKey = null;
  let serverFilesByFolder = {};

  function fmtSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1048576).toFixed(1)} MB`;
  }

  function getExt(name) {
    const parts = (name || "").split(".");
    return parts.length > 1 ? parts.pop().toUpperCase().slice(0, 5) : "FILE";
  }

  function fileIconSvg(name) {
    const ext = getExt(name);
    const badgeColor =
      ext === "DOCX" || ext === "DOC" ? "#2b7cd3" :
      ext === "PDF" ? "#e5484d" :
      ext === "DB" || ext === "SQLIT" ? "#30a46c" :
      ext === "MP4" || ext === "MOV" ? "#8e4ec6" :
      ext === "PNG" || ext === "JPG" ? "#f59e0b" : "#6e6e73";
    return `
      <div class="fnd-doc-icon">
        <svg viewBox="0 0 64 76" width="58" height="68" aria-hidden="true">
          <path d="M8 2h32l16 16v52a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4z" fill="#f5f5f7" stroke="rgba(0,0,0,0.22)" stroke-width="1.2"/>
          <path d="M40 2v12a4 4 0 0 0 4 4h12z" fill="#dcdce0"/>
          <rect x="12" y="24" width="32" height="3" rx="1.5" fill="#c7c7cc"/>
          <rect x="12" y="31" width="38" height="3" rx="1.5" fill="#d1d1d6"/>
          <rect x="12" y="38" width="28" height="3" rx="1.5" fill="#d1d1d6"/>
          <rect x="10" y="50" width="44" height="16" rx="4" fill="${badgeColor}"/>
          <text x="32" y="61" text-anchor="middle" fill="#ffffff" font-family="-apple-system,Inter,sans-serif" font-size="9.5" font-weight="700">${ext}</text>
        </svg>
      </div>`;
  }

  function injectStyles() {
    if (document.getElementById("dbVaultFinderStyles")) return;
    const style = document.createElement("style");
    style.id = "dbVaultFinderStyles";
    style.textContent = `
      .fnd-overlay {
        position: fixed; inset: 0; z-index: 980; background: rgba(0,0,0,0.62);
        display: none; align-items: center; justify-content: center; backdrop-filter: blur(8px);
      }
      .fnd-overlay.open { display: flex; }
      .fnd-window {
        width: min(980px, 94vw); height: min(640px, 86vh);
        background: #1e1e1f; border: 1px solid rgba(255,255,255,0.14);
        border-radius: 14px; overflow: hidden; display: flex; color: #f5f5f7;
        box-shadow: 0 28px 80px rgba(0,0,0,0.72);
        font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, sans-serif;
      }
      .fnd-sidebar {
        width: 218px; flex-shrink: 0; background: rgba(38,38,40,0.94);
        border-right: 1px solid rgba(255,255,255,0.08);
        display: flex; flex-direction: column; padding: 14px 10px; gap: 14px;
        user-select: none; overflow-y: auto;
      }
      .fnd-traffic { display: flex; gap: 8px; padding: 2px 6px 6px; }
      .fnd-dot-win { width: 12px; height: 12px; border-radius: 999px; border: 0; cursor: pointer; }
      .fnd-dot-red { background: #ff5f57; }
      .fnd-dot-yel { background: #febc2e; }
      .fnd-dot-grn { background: #28c840; }
      .fnd-sec-label {
        font-size: 11px; font-weight: 600; color: #8e8e93;
        padding: 0 8px 4px; letter-spacing: 0.01em;
      }
      .fnd-nav-item {
        width: 100%; border: 0; background: transparent; color: #e5e5ea;
        display: flex; align-items: center; gap: 8px; padding: 6px 9px;
        border-radius: 7px; font-size: 13px; cursor: pointer; text-align: left;
      }
      .fnd-nav-item:hover { background: rgba(255,255,255,0.06); }
      .fnd-nav-item.active { background: rgba(255,255,255,0.14); color: #fff; font-weight: 500; }
      .fnd-tag-dot { width: 9px; height: 9px; border-radius: 999px; flex-shrink: 0; }
      .fnd-add-folder-btn {
        width: 100%; border: 1px dashed rgba(255,255,255,0.22); background: rgba(255,255,255,0.04);
        color: #d1d1d6; border-radius: 7px; padding: 6px 9px; font-size: 12px;
        cursor: pointer; margin-top: 4px; text-align: left;
      }
      .fnd-add-folder-btn:hover { border-color: #0a84ff; color: #fff; }
      .fnd-new-folder-form {
        display: none; flex-direction: column; gap: 6px; padding: 8px;
        background: rgba(0,0,0,0.28); border-radius: 8px; border: 1px solid rgba(255,255,255,0.08);
      }
      .fnd-new-folder-form.open { display: flex; }
      .fnd-input, .fnd-select {
        background: #141416; border: 1px solid rgba(255,255,255,0.16); color: #fff;
        border-radius: 6px; padding: 6px 8px; font-size: 12px; outline: none;
      }
      .fnd-main { flex: 1; display: flex; flex-direction: column; min-width: 0; background: #1c1c1e; }
      .fnd-toolbar {
        height: 48px; padding: 0 16px; border-bottom: 1px solid rgba(255,255,255,0.08);
        display: flex; align-items: center; justify-content: space-between; gap: 10px;
        background: #242426;
      }
      .fnd-tb-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
      .fnd-tb-title { font-size: 14px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .fnd-seg {
        display: inline-flex; background: rgba(255,255,255,0.07);
        border: 1px solid rgba(255,255,255,0.1); border-radius: 7px; padding: 2px;
      }
      .fnd-seg button {
        border: 0; background: transparent; color: #aeaeb2; padding: 4px 9px;
        border-radius: 5px; font-size: 12px; cursor: pointer;
      }
      .fnd-seg button.active { background: rgba(255,255,255,0.16); color: #fff; }
      .fnd-tb-right { display: flex; align-items: center; gap: 8px; }
      .fnd-search {
        width: 170px; background: rgba(0,0,0,0.28); border: 1px solid rgba(255,255,255,0.12);
        border-radius: 7px; padding: 5px 9px; color: #fff; font-size: 12px; outline: none;
      }
      .fnd-upload-btn {
        background: #0a84ff; color: #fff; border: 0; border-radius: 7px;
        padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer;
      }
      .fnd-canvas {
        flex: 1; padding: 16px 20px; overflow-y: auto; position: relative;
      }
      .fnd-canvas.dragover {
        outline: 2px dashed #0a84ff; outline-offset: -8px; background: rgba(10,132,255,0.08);
      }
      .fnd-group-head {
        font-size: 12px; font-weight: 600; color: #8e8e93; margin-bottom: 12px;
        padding-bottom: 6px; border-bottom: 1px solid rgba(255,255,255,0.07);
        display: flex; justify-content: space-between;
      }
      .fnd-grid {
        display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr));
        gap: 18px 12px;
      }
      .fnd-card {
        display: flex; flex-direction: column; align-items: center; gap: 6px;
        padding: 10px 6px; border-radius: 9px; cursor: pointer; text-align: center;
        position: relative; transition: background .12s;
      }
      .fnd-card:hover { background: rgba(255,255,255,0.06); }
      .fnd-card.selected { background: rgba(10,132,255,0.28); }
      .fnd-card-name {
        font-size: 11.5px; line-height: 1.3; color: #f5f5f7;
        word-break: break-word; display: -webkit-box; -webkit-line-clamp: 2;
        -webkit-box-orient: vertical; overflow: hidden; max-width: 108px;
      }
      .fnd-card-dl {
        position: absolute; top: 6px; right: 6px; opacity: 0;
        background: rgba(28,28,30,0.9); border: 1px solid rgba(255,255,255,0.18);
        color: #fff; border-radius: 6px; padding: 2px 6px; font-size: 11px;
        text-decoration: none; transition: opacity .12s;
      }
      .fnd-card:hover .fnd-card-dl, .fnd-card.selected .fnd-card-dl { opacity: 1; }
      .fnd-list { display: flex; flex-direction: column; gap: 2px; }
      .fnd-row {
        display: grid; grid-template-columns: 1fr 110px 80px 92px; align-items: center;
        padding: 7px 10px; border-radius: 7px; font-size: 12.5px;
      }
      .fnd-row:nth-child(even) { background: rgba(255,255,255,0.03); }
      .fnd-row:hover { background: rgba(10,132,255,0.18); }
      .fnd-dl-link {
        color: #64d2ff; text-decoration: none; font-size: 12px; font-weight: 500;
        text-align: right;
      }
      .fnd-role-mgr {
        display: none; flex-direction: column; gap: 6px; padding: 8px; margin-top: 6px;
        background: rgba(0,0,0,0.34); border-radius: 8px; border: 1px solid rgba(255,255,255,0.1);
      }
      .fnd-role-mgr.open { display: flex; }
      .fnd-role-item {
        display: flex; align-items: center; gap: 6px; font-size: 11.5px;
        padding: 4px 6px; border-radius: 6px; background: rgba(255,255,255,0.05);
      }
      .fnd-role-act {
        border: 0; background: transparent; color: #aeaeb2; cursor: pointer;
        font-size: 11px; padding: 2px 4px; border-radius: 4px;
      }
      .fnd-role-act:hover { color: #fff; background: rgba(255,255,255,0.12); }
      .fnd-lvl-pill {
        font-size: 9.5px; font-weight: 700; padding: 1px 5px; border-radius: 4px;
        background: rgba(255,255,255,0.1); color: #e5e5ea; flex-shrink: 0;
      }
      .fnd-statusbar {
        height: 30px; padding: 0 14px; border-top: 1px solid rgba(255,255,255,0.08);
        background: #242426; display: flex; align-items: center; justify-content: space-between;
        font-size: 11.5px; color: #98989d;
      }

      /* Shredder Hold-to-Delete Modal */
      .shred-overlay {
        position: fixed; inset: 0; z-index: 1200;
        background: rgba(12, 12, 13, 0.78);
        backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
        display: flex; align-items: center; justify-content: center;
        opacity: 0; pointer-events: none;
        transition: opacity 0.18s ease;
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, Inter, sans-serif;
      }
      .shred-overlay.open { opacity: 1; pointer-events: auto; }
      .shred-stage {
        position: relative;
        width: min(360px, 90vw);
        display: flex; flex-direction: column; align-items: center;
        padding: 12px 0 36px;
        user-select: none; -webkit-user-select: none;
      }
      .shred-card-slot {
        width: 300px;
        height: 82px;
        overflow: hidden;
        position: relative;
        z-index: 1;
        margin-bottom: -6px;
        pointer-events: none;
      }
      .shred-card {
        width: 100%;
        height: 76px;
        background: #262628;
        border: 1px solid rgba(255,255,255,0.06);
        border-radius: 20px;
        padding: 14px 16px;
        display: flex; align-items: center; gap: 14px;
        box-shadow: 0 12px 32px rgba(0,0,0,0.45);
        transform: translateY(0);
        will-change: transform, opacity;
      }
      .shred-thumb {
        width: 48px; height: 48px; border-radius: 13px; flex-shrink: 0;
        background: #3a3a3d;
        display: flex; align-items: center; justify-content: center;
        color: #b0b0b5;
      }
      .shred-meta { flex: 1; min-width: 0; }
      .shred-name {
        font-size: 15px; font-weight: 600; color: #f5f5f7;
        white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        line-height: 1.25;
      }
      .shred-sub {
        font-size: 12.5px; color: #8e8e93; margin-top: 3px;
        white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
      }
      .shred-time {
        font-size: 12px; color: #78787d; flex-shrink: 0;
      }
      .shred-pill-wrap {
        position: relative;
        width: 332px;
        z-index: 3;
      }
      .shred-btn {
        position: relative; z-index: 3;
        width: 100%; height: 64px;
        border: 0; border-radius: 999px;
        background: #ffffff; color: #111111;
        font-family: inherit; font-size: 17px; font-weight: 600;
        letter-spacing: -0.01em;
        display: flex; align-items: center; justify-content: center; gap: 10px;
        cursor: pointer; touch-action: none;
        box-shadow: 0 14px 40px rgba(0,0,0,0.55);
        transition: transform 0.14s ease, background 0.18s ease;
      }
      .shred-btn:active { transform: scale(0.985); }
      .shred-btn:disabled { cursor: default; }
      .shred-btn svg {
        width: 21px; height: 21px; stroke: currentColor; fill: none;
        stroke-width: 2.1; stroke-linecap: round; stroke-linejoin: round;
        flex-shrink: 0;
      }
      .shred-strips {
        position: absolute;
        left: 16px; right: 16px;
        top: 52px;
        height: 90px;
        z-index: 2;
        pointer-events: none;
        display: flex;
        justify-content: space-between;
        gap: 2px;
      }
      .shred-strip {
        flex: 1;
        height: 0px;
        background: linear-gradient(180deg, #2d2d30 0%, #232325 100%);
        border-radius: 0 0 3px 3px;
        opacity: 0;
        transform-origin: top center;
        will-change: transform, height, opacity;
      }
      .shred-hint {
        margin-top: 14px;
        font-size: 11.5px;
        color: rgba(255,255,255,0.42);
        letter-spacing: 0.02em;
      }

      /* Download Vacuum Modal */
      .dlv-overlay {
        position: fixed; inset: 0; z-index: 1210;
        background: rgba(14, 14, 15, 0.80);
        backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
        display: flex; align-items: center; justify-content: center;
        opacity: 0; pointer-events: none;
        transition: opacity 0.18s ease;
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, Inter, sans-serif;
      }
      .dlv-overlay.open { opacity: 1; pointer-events: auto; }
      .dlv-stage {
        display: flex; flex-direction: column; align-items: center; gap: 38px;
        user-select: none; -webkit-user-select: none;
      }
      .dlv-card {
        width: min(310px, 84vw);
        min-height: 196px;
        border-radius: 26px;
        background: #232326;
        border: 1px solid rgba(255,255,255,0.08);
        overflow: hidden;
        display: flex; flex-direction: column; align-items: center; justify-content: center;
        gap: 12px; padding: 20px;
        box-shadow: 0 22px 60px rgba(0,0,0,0.58);
        transform-origin: center bottom;
        will-change: transform, opacity, border-radius;
      }
      .dlv-card.has-img { padding: 0; background: #141416; }
      .dlv-card-img {
        width: 100%; height: 210px; object-fit: cover; display: block;
      }
      .dlv-card-name {
        max-width: 100%; font-size: 14.5px; font-weight: 600; color: #f5f5f7;
        text-align: center; line-height: 1.3;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
        word-break: break-word;
      }
      .dlv-card-sub {
        font-size: 12px; color: #9a9aa0;
      }
      .dlv-btn {
        position: relative;
        width: 60px; height: 60px;
        border-radius: 999px; border: 0;
        background: #2f2f32; color: #f5f5f7;
        display: flex; align-items: center; justify-content: center;
        cursor: pointer;
        box-shadow: 0 10px 28px rgba(0,0,0,0.45);
        transition: transform 0.16s ease, background 0.2s ease;
      }
      .dlv-btn:hover { background: #3a3a3e; transform: scale(1.05); }
      .dlv-btn:active { transform: scale(0.94); }
      .dlv-btn:disabled { cursor: default; transform: none; }
      .dlv-icon {
        position: relative; width: 24px; height: 24px;
      }
      .dlv-icon svg {
        position: absolute; inset: 0; width: 24px; height: 24px;
        fill: none; stroke: currentColor; stroke-width: 2.2;
        stroke-linecap: round; stroke-linejoin: round;
        transition: opacity 0.24s ease, transform 0.3s cubic-bezier(0.22, 1, 0.36, 1);
      }
      .dlv-i-check { opacity: 0; transform: scale(0.45) translateY(4px); stroke-width: 2.5; }
      .dlv-btn.phase-mid .dlv-i-arrow { opacity: 0.72; transform: translateY(-2px) scale(0.9); }
      .dlv-btn.phase-mid .dlv-i-check { opacity: 0.85; transform: scale(0.82) translateY(5px); }
      .dlv-btn.phase-done .dlv-i-arrow { opacity: 0; transform: translateY(8px) scale(0.5); }
      .dlv-btn.phase-done .dlv-i-check { opacity: 1; transform: scale(1) translateY(0); }
    `;
    document.head.appendChild(style);
  }

  function getVisibleFiles() {
    let all = [];
    if (activeView === "__recent__") {
      Object.entries(serverFilesByFolder).forEach(([folderName, files]) => {
        (files || []).forEach((f) => all.push({ ...f, folder: f.folder || folderName }));
      });
      all.sort((a, b) => (b.mtime || 0) - (a.mtime || 0));
    } else {
      all = (serverFilesByFolder[activeView] || []).map((f) => ({ ...f, folder: f.folder || activeView }));
    }
    const q = searchQuery.trim().toLowerCase();
    if (q) all = all.filter((f) => (f.name || "").toLowerCase().includes(q));
    return all;
  }

  function downloadUrl(folder, filename) {
    const qs = new URLSearchParams({ folder, filename });
    const devId = localStorage.getItem("workroom:callerDeviceId");
    if (devId) qs.set("caller_device_id", devId);
    return `/api/v1/macos/uploads/download?${qs.toString()}`;
  }

  let canManageVault = true;
  async function syncVaultMetaFromServer() {
    try {
      const r = await fetch("/api/v1/vault/meta", { cache: "no-store" });
      if (!r.ok) return;
      const meta = await r.json();
      canManageVault = Boolean(meta.can_manage);
      if (Array.isArray(meta.roles) && meta.roles.length) {
        roles = meta.roles.map((x) => ({
          id: x.role_id,
          level: x.level,
          label: x.label,
          color: x.color || "#0a84ff",
        }));
      }
      if (Array.isArray(meta.folders)) {
        folders = meta.folders.map((x) => ({
          name: x.folder_name,
          tag: x.role_id || `role_l${x.access_level || 2}`,
          access_level: x.access_level || 2,
        }));
      }
    } catch {}
  }

  async function refreshUploads() {
    await syncVaultMetaFromServer();
    try {
      const res = await fetch("/api/v1/macos/uploads", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json();
      serverFilesByFolder = {};
      (data.folders || []).forEach((f) => {
        serverFilesByFolder[f.name] = f.files || [];
        if (!folders.some((x) => x.name === f.name)) {
          folders.push({ name: f.name, tag: `role_l${f.access_level || 2}`, access_level: f.access_level || 2 });
        }
      });
      render();
    } catch {}
  }

  function fmtAgeShort(mtime) {
    if (!mtime) return "now";
    const diff = Math.max(0, Math.floor(Date.now() / 1000 - mtime));
    if (diff < 60) return `${diff}s`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h`;
    return `${Math.floor(diff / 86400)}d`;
  }

  function findVaultFileMeta(folderName, filename) {
    const list = serverFilesByFolder[folderName] || [];
    return list.find((f) => f.name === filename) || { name: filename, folder: folderName, size: 0, mtime: 0 };
  }

  async function performVaultDelete(folderName, filename) {
    const statusEl = document.getElementById("fndStatusText");
    try {
      const qs = new URLSearchParams({ folder: folderName, filename });
      const res = await fetch(`/api/v1/macos/uploads?${qs.toString()}`, { method: "DELETE" });
      const data = await res.json();
      if (res.ok && data.ok) {
        if (statusEl) {
          statusEl.style.color = "#34d17a";
          statusEl.textContent = `🗑 Deleted '${filename}' (removed ${data.hybrid_rag?.chunks_deleted ?? 0} RAG vectors).`;
        }
        await refreshUploads();
        return true;
      }
      if (statusEl) {
        statusEl.style.color = "#ff6b6b";
        statusEl.textContent = `⚠ Delete failed: ${data.error || data.detail || `HTTP ${res.status}`}`;
      }
      return false;
    } catch (e) {
      if (statusEl) {
        statusEl.style.color = "#ff6b6b";
        statusEl.textContent = `⚠ Delete error: ${e.message}`;
      }
      return false;
    }
  }

  function deleteVaultFile(folderName, filename) {
    const meta = findVaultFileMeta(folderName, filename);
    const ext = getExt(filename);
    const sizeText = meta.size ? fmtSize(meta.size) : "Vault file";
    const ageText = meta.mtime ? fmtAgeShort(meta.mtime) : folderName;

    let ov = document.getElementById("shredDeleteOverlay");
    if (!ov) {
      ov = document.createElement("div");
      ov.id = "shredDeleteOverlay";
      ov.className = "shred-overlay";
      document.body.appendChild(ov);
    }

    const STRIP_COUNT = 10;
    const stripAngles = [-9, -6, -4, -1.5, 1, 2.5, 4.5, 6, 8, 11];
    const stripsHtml = Array.from({ length: STRIP_COUNT }, () => `<span class="shred-strip"></span>`).join("");

    ov.innerHTML = `
      <div class="shred-stage" role="dialog" aria-modal="true" aria-label="Delete ${filename}">
        <div class="shred-card-slot">
          <div class="shred-card" id="shredCard">
            <div class="shred-thumb" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                <polyline points="14 2 14 8 20 8"/>
                <line x1="8" y1="13" x2="16" y2="13"/>
                <line x1="8" y1="17" x2="13" y2="17"/>
              </svg>
            </div>
            <div class="shred-meta">
              <div class="shred-name"></div>
              <div class="shred-sub"></div>
            </div>
            <div class="shred-time"></div>
          </div>
        </div>
        <div class="shred-pill-wrap">
          <button type="button" class="shred-btn" id="shredBtn">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M3 6h18"/>
              <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>
              <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
              <line x1="10" y1="11" x2="10" y2="17"/>
              <line x1="14" y1="11" x2="14" y2="17"/>
            </svg>
            <span id="shredLabel">Hold to delete</span>
          </button>
          <div class="shred-strips" id="shredStrips">${stripsHtml}</div>
        </div>
        <div class="shred-hint">Hold 1.2s to permanently delete · Click outside or ESC to cancel</div>
      </div>
    `;

    ov.querySelector(".shred-name").textContent = filename;
    ov.querySelector(".shred-sub").textContent = `${ext} · ${sizeText}`;
    ov.querySelector(".shred-time").textContent = ageText;

    const card = ov.querySelector("#shredCard");
    const btn = ov.querySelector("#shredBtn");
    const label = ov.querySelector("#shredLabel");
    const strips = Array.from(ov.querySelectorAll(".shred-strip"));

    let progress = 0; // 0..1
    let holding = false;
    let done = false;
    let closed = false;
    let lastTs = 0;
    let rafId = 0;
    const HOLD_MS = 1150;

    function renderFrame(p, fallExtra = 0) {
      // Card slides down into the pill slot
      card.style.transform = `translateY(${(p * 86).toFixed(2)}px)`;
      card.style.opacity = p >= 0.99 ? "0" : "1";

      // Strips emerge out the bottom of the white pill and splay/drop
      strips.forEach((s, i) => {
        const wave = Math.max(0, Math.min(1, p * 1.15 - (i % 3) * 0.04));
        const h = Math.min(54, wave * 56);
        const dropY = fallExtra * (28 + (i % 4) * 14) + Math.max(0, p - 0.55) * 32;
        const rot = stripAngles[i] * (0.25 + wave * 0.75 + fallExtra * 0.6);
        const op = p < 0.05 ? 0 : Math.max(0, (1 - fallExtra * 1.15) * (0.95));
        s.style.height = `${h.toFixed(1)}px`;
        s.style.opacity = op.toFixed(3);
        s.style.transform = `translateY(${dropY.toFixed(1)}px) rotate(${rot.toFixed(1)}deg)`;
      });
    }

    function cleanup() {
      closed = true;
      if (rafId) cancelAnimationFrame(rafId);
      document.removeEventListener("keydown", onKey);
      ov.classList.remove("open");
    }

    function onKey(e) {
      if (e.key === "Escape" && !done) cleanup();
    }

    function tick(ts) {
      if (closed) return;
      if (!lastTs) lastTs = ts;
      const dt = Math.min(48, ts - lastTs);
      lastTs = ts;

      if (holding && !done) {
        progress = Math.min(1, progress + dt / HOLD_MS);
        renderFrame(progress, 0);
        if (progress >= 1) {
          done = true;
          holding = false;
          btn.disabled = true;
          label.textContent = "Deleted";
          const startFall = ts;
          const deletePromise = performVaultDelete(folderName, filename);
          const fallTick = (t2) => {
            if (closed) return;
            const f = Math.min(1, (t2 - startFall) / 650);
            renderFrame(1, f);
            if (f < 1) {
              rafId = requestAnimationFrame(fallTick);
            } else {
              deletePromise.finally(() => {
                setTimeout(() => { if (!closed) cleanup(); }, 420);
              });
            }
          };
          rafId = requestAnimationFrame(fallTick);
          return;
        }
        rafId = requestAnimationFrame(tick);
      } else if (!done && progress > 0) {
        // Spring rebound if released early
        progress = Math.max(0, progress - dt / 260);
        renderFrame(progress, 0);
        if (progress > 0) {
          rafId = requestAnimationFrame(tick);
        } else {
          label.textContent = "Hold to delete";
          rafId = 0;
        }
      } else {
        rafId = 0;
      }
    }

    function startHold(e) {
      if (done || closed) return;
      if (e.button !== undefined && e.button !== 0) return;
      e.preventDefault();
      holding = true;
      lastTs = 0;
      label.textContent = "Shredding";
      if (!rafId) rafId = requestAnimationFrame(tick);
    }

    function stopHold() {
      if (done || !holding) return;
      holding = false;
      lastTs = 0;
      if (!rafId) rafId = requestAnimationFrame(tick);
    }

    btn.addEventListener("pointerdown", startHold);
    btn.addEventListener("pointerup", stopHold);
    btn.addEventListener("pointerleave", stopHold);
    btn.addEventListener("pointercancel", stopHold);
    ov.onclick = (e) => {
      if (e.target === ov && !done) cleanup();
    };
    document.addEventListener("keydown", onKey);

    renderFrame(0, 0);
    requestAnimationFrame(() => ov.classList.add("open"));
  }

  function openDownloadModal(folderName, filename, dlHref) {
    const meta = findVaultFileMeta(folderName, filename);
    const ext = getExt(filename);
    const sizeText = meta.size ? fmtSize(meta.size) : "Vault file";
    const isImg = ["PNG", "JPG", "JPEG", "WEBP", "GIF"].includes(ext);

    let ov = document.getElementById("dlvOverlay");
    if (!ov) {
      ov = document.createElement("div");
      ov.id = "dlvOverlay";
      ov.className = "dlv-overlay";
      document.body.appendChild(ov);
    }

    ov.innerHTML = `
      <div class="dlv-stage" role="dialog" aria-modal="true" aria-label="Download ${filename}">
        <div class="dlv-card${isImg ? " has-img" : ""}" id="dlvCard">
          ${isImg
            ? `<img class="dlv-card-img" src="${dlHref}" alt="${filename.replace(/"/g, "&quot;")}" />`
            : `${fileIconSvg(filename)}<div class="dlv-card-name"></div><div class="dlv-card-sub"></div>`
          }
        </div>
        <button type="button" class="dlv-btn" id="dlvBtn" aria-label="Download file">
          <span class="dlv-icon">
            <svg class="dlv-i-arrow" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 4v11"/>
              <path d="M7 11l5 5 5-5"/>
              <path d="M5 20h14"/>
            </svg>
            <svg class="dlv-i-check" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M5 12.5l4.5 4.5L19 7.5"/>
            </svg>
          </span>
        </button>
      </div>
    `;

    if (!isImg) {
      ov.querySelector(".dlv-card-name").textContent = filename;
      ov.querySelector(".dlv-card-sub").textContent = `${ext} · ${sizeText}`;
    }

    const card = ov.querySelector("#dlvCard");
    const btn = ov.querySelector("#dlvBtn");
    let started = false;
    let closed = false;

    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener("keydown", onKey);
      ov.classList.remove("open");
    }
    function onKey(e) {
      if (e.key === "Escape") close();
    }

    function triggerDownload() {
      const a = document.createElement("a");
      a.href = dlHref;
      a.download = filename;
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      setTimeout(() => a.remove(), 200);
    }

    btn.onclick = () => {
      if (started) return;
      started = true;
      btn.disabled = true;

      // Smooth suction / funnel into the circular download button
      card.animate(
        [
          { transform: "translateY(0px) scale(1, 1)", opacity: 1, borderRadius: "26px", offset: 0 },
          { transform: "translateY(44px) scale(0.76, 0.92)", opacity: 0.96, borderRadius: "36px", offset: 0.35 },
          { transform: "translateY(148px) scale(0.24, 0.36)", opacity: 0.65, borderRadius: "50%", offset: 0.78 },
          { transform: "translateY(172px) scale(0.04, 0.04)", opacity: 0, borderRadius: "50%", offset: 1 },
        ],
        { duration: 640, easing: "cubic-bezier(0.55, 0.05, 0.68, 0.19)", fill: "forwards" }
      );

      setTimeout(() => btn.classList.add("phase-mid"), 320);
      setTimeout(() => {
        btn.classList.remove("phase-mid");
        btn.classList.add("phase-done");
        triggerDownload();
      }, 640);
      setTimeout(() => close(), 1600);
    };

    ov.onclick = (e) => {
      if (e.target === ov && !started) close();
    };
    document.addEventListener("keydown", onKey);
    requestAnimationFrame(() => ov.classList.add("open"));
  }

  async function uploadFiles(fileList) {
    const statusEl = document.getElementById("fndStatusText");
    const targetFolder = activeView === "__recent__" ? (folders[0]?.name || "Mac_Default") : activeView;
    const folderObj = folders.find((f) => f.name === targetFolder) || { name: targetFolder, tag: "project" };
    const files = Array.from(fileList || []);
    if (!files.length) return;

    for (const file of files) {
      if (statusEl) {
        statusEl.style.color = "#64d2ff";
        statusEl.textContent = `Zero-Trust scanning & uploading '${file.name}' to '${folderObj.name}'...`;
      }
      const fd = new FormData();
      fd.append("file", file);
      const qs = new URLSearchParams({ folder: folderObj.name, tag: folderObj.tag || "" });
      try {
        const res = await fetch(`/api/v1/macos/upload-db?${qs.toString()}`, { method: "POST", body: fd });
        if (res.ok) {
          const info = await res.json();
          const ms = info.security_scan?.latency_ms != null ? ` · Clean scan (${info.security_scan.latency_ms}ms)` : "";
          if (statusEl) {
            statusEl.style.color = "#34d17a";
            statusEl.textContent = `✔ Saved '${file.name}' to ${folderObj.name}${ms}`;
          }
        } else {
          let detailMsg = `HTTP ${res.status}`;
          try {
            const errJson = await res.json();
            const d = errJson?.detail;
            if (d && typeof d === "object" && Array.isArray(d.blocked_reasons)) detailMsg = d.blocked_reasons.join(" | ");
            else if (typeof d === "string") detailMsg = d;
          } catch {}
          if (statusEl) {
            statusEl.style.color = "#ff5f57";
            statusEl.textContent =
              res.status === 403
                ? `🛡️ Zero-Trust BLOCKED '${file.name}': ${detailMsg}`
                : `⚠ Upload error '${file.name}': ${detailMsg}`;
          }
        }
      } catch (err) {
        if (statusEl) {
          statusEl.style.color = "#ff5f57";
          statusEl.textContent = `⚠ Connection error: ${err.message}`;
        }
      }
    }
    await refreshUploads();
  }

  function render() {
    const folderListEl = document.getElementById("fndFolderList");
    const titleEl = document.getElementById("fndToolbarTitle");
    const canvasEl = document.getElementById("fndCanvasInner");
    const countEl = document.getElementById("fndCountText");
    if (!folderListEl || !canvasEl) return;

    const roleSelect = document.getElementById("fndFolderTag");
    if (roleSelect) {
      const prevVal = roleSelect.value;
      const sortedRoles = [...roles].sort((a, b) => b.level - a.level);
      roleSelect.innerHTML = sortedRoles
        .map((r) => `<option value="${r.id}">L${r.level} · ${r.label}</option>`)
        .join("");
      if (sortedRoles.some((r) => r.id === prevVal)) roleSelect.value = prevVal;
    }

    const roleMgrList = document.getElementById("fndRoleMgrList");
    if (roleMgrList) {
      const sortedRoles = [...roles].sort((a, b) => b.level - a.level);
      roleMgrList.innerHTML = sortedRoles
        .map(
          (r) => `
          <div class="fnd-role-item">
            <span class="fnd-tag-dot" style="background:${r.color}"></span>
            <span class="fnd-lvl-pill">L${r.level}</span>
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${r.label}</span>
            <button type="button" class="fnd-role-act" data-edit-role="${r.id}" title="Edit role">✎</button>
            <button type="button" class="fnd-role-act" data-del-role="${r.id}" title="Delete role">✕</button>
          </div>`
        )
        .join("");

      roleMgrList.querySelectorAll("[data-edit-role]").forEach((btn) => {
        btn.onclick = () => {
          const r = roles.find((x) => x.id === btn.dataset.editRole);
          if (!r) return;
          const newLabel = window.prompt("New role name:", r.label);
          if (newLabel === null || !newLabel.trim()) return;
          const newLvlRaw = window.prompt("Clearance level (1 = lowest .. 5 = highest):", String(r.level));
          const parsedLvl = Math.max(1, Math.min(5, parseInt(newLvlRaw || String(r.level), 10) || r.level));
          r.label = newLabel.trim();
          r.level = parsedLvl;
          saveRoles(roles);
          render();
        };
      });

      roleMgrList.querySelectorAll("[data-del-role]").forEach((btn) => {
        btn.onclick = () => {
          if (roles.length <= 1) {
            window.alert("At least one access role must remain.");
            return;
          }
          const delId = btn.dataset.delRole;
          roles = roles.filter((x) => x.id !== delId);
          const fallbackId = roles[0].id;
          folders.forEach((f) => {
            if (f.tag === delId) f.tag = fallbackId;
          });
          saveRoles(roles);
          saveFolders(folders);
          render();
        };
      });
    }

    document.getElementById("fndToggleAddFolder")?.style && (document.getElementById("fndToggleAddFolder").style.display = canManageVault ? "" : "none");
    document.getElementById("fndToggleRoleMgr")?.style && (document.getElementById("fndToggleRoleMgr").style.display = canManageVault ? "" : "none");
    document.getElementById("fndExcelSqlBtn")?.style && (document.getElementById("fndExcelSqlBtn").style.display = canManageVault ? "" : "none");
    document.getElementById("fndReindexRagBtn")?.style && (document.getElementById("fndReindexRagBtn").style.display = canManageVault ? "" : "none");

    document.getElementById("fndRecentNav")?.classList.toggle("active", activeView === "__recent__");
    folderListEl.innerHTML = "";
    folders.forEach((f) => {
      const roleMeta = getRole(f.tag);
      const effLvl = Number.isFinite(Number(f.access_level)) ? Number(f.access_level) : roleMeta.level;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `fnd-nav-item${activeView === f.name ? " active" : ""}`;
      btn.title = `Clearance: L${effLvl} · ${roleMeta.label}`;
      btn.innerHTML = `<span class="fnd-tag-dot" style="background:${roleMeta.color}"></span><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${f.name}</span><span class="fnd-lvl-pill">L${effLvl}</span>`;
      btn.onclick = () => {
        activeView = f.name;
        render();
      };
      folderListEl.appendChild(btn);
    });

    if (titleEl) {
      if (activeView === "__recent__") {
        titleEl.textContent = "Recents · Database Vault";
      } else {
        const activeF = folders.find((x) => x.name === activeView);
        const rm = getRole(activeF?.tag);
        titleEl.textContent = `${activeView}  ·  L${rm.level} ${rm.label}`;
      }
    }
    document.getElementById("fndGridBtn")?.classList.toggle("active", viewMode === "grid");
    document.getElementById("fndListBtn")?.classList.toggle("active", viewMode === "list");

    const files = getVisibleFiles();
    if (countEl) countEl.textContent = `${files.length} item(s) · Drag & drop files to upload (Zero-Trust Scan)`;

    if (!files.length) {
      canvasEl.innerHTML = `
        <div style="text-align:center;padding:70px 20px;color:#8e8e93;">
          <div style="font-size:32px;margin-bottom:8px;">📂</div>
          <div style="font-size:14px;font-weight:600;color:#e5e5ea;margin-bottom:4px;">Folder is empty</div>
          <div style="font-size:12px;">Drag & drop documents (.docx, .pdf, .xlsx, .pptx, .txt...) here or click <b>↑ Upload</b>.</div>
        </div>`;
      return;
    }

    const head = `<div class="fnd-group-head"><span>${activeView === "__recent__" ? "Recent Files" : `Folder: ${activeView}`}</span><span>Zero-Trust Verified · bge-m3 RAG</span></div>`;
    if (viewMode === "grid") {
      canvasEl.innerHTML =
        head +
        `<div class="fnd-grid">${files
          .map((f) => {
            const key = `${f.folder}/${f.name}`;
            const sel = selectedFileKey === key ? " selected" : "";
            const dl = downloadUrl(f.folder, f.name);
            const delBtn = canManageVault
              ? `<button type="button" class="fnd-card-del" data-del-folder="${f.folder.replace(/"/g, "&quot;")}" data-del-name="${f.name.replace(/"/g, "&quot;")}" title="Delete file & RAG vectors" style="position:absolute;top:6px;left:6px;border:1px solid rgba(235,87,87,.35);background:rgba(235,87,87,.18);color:#ff9b93;border-radius:6px;height:22px;padding:0 7px;cursor:pointer;font:600 10.5px/20px var(--sans,sans-serif);letter-spacing:0.01em;">Del</button>`
              : "";
            return `
              <div class="fnd-card${sel}" draggable="true" data-drag-folder="${f.folder.replace(/"/g, "&quot;")}" data-drag-name="${f.name.replace(/"/g, "&quot;")}" data-drag-size="${f.size || 0}" data-key="${key.replace(/"/g, "&quot;")}" title="${f.name} (${fmtSize(f.size)}) — Drag directly to Prompt Bar">
                ${delBtn}
                <a class="fnd-card-dl" href="${dl}" download="${f.name.replace(/"/g, "&quot;")}" title="Download">⬇</a>
                ${fileIconSvg(f.name)}
                <div class="fnd-card-name">${f.name}</div>
              </div>`;
          })
          .join("")}</div>`;
    } else {
      canvasEl.innerHTML =
        head +
        `<div class="fnd-list">${files
          .map((f) => {
            const dl = downloadUrl(f.folder, f.name);
            const delBtn = canManageVault
              ? `<button type="button" class="fnd-card-del" data-del-folder="${f.folder.replace(/"/g, "&quot;")}" data-del-name="${f.name.replace(/"/g, "&quot;")}" style="border:1px solid rgba(235,87,87,.4);background:rgba(235,87,87,.14);color:#ff9b93;border-radius:6px;padding:3px 8px;cursor:pointer;font:600 11px var(--sans,sans-serif);margin-left:6px;">Del</button>`
              : "";
            return `
              <div class="fnd-row" draggable="true" data-drag-folder="${f.folder.replace(/"/g, "&quot;")}" data-drag-name="${f.name.replace(/"/g, "&quot;")}" data-drag-size="${f.size || 0}" title="Drag to Prompt Bar">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">📄 ${f.name}</span>
                <span style="color:#8e8e93;font-size:11.5px;">${f.folder}</span>
                <span style="color:#8e8e93;font-size:11.5px;">${fmtSize(f.size)}</span>
                <span><a class="fnd-dl-link" href="${dl}" download="${f.name.replace(/"/g, "&quot;")}">⬇ Download</a>${delBtn}</span>
              </div>`;
          })
          .join("")}</div>`;
    }

    canvasEl.querySelectorAll(".fnd-card-dl, .fnd-dl-link").forEach((link) => {
      link.onclick = (e) => {
        e.preventDefault();
        e.stopPropagation();
        const card = link.closest("[data-drag-folder]");
        const folder = card?.dataset.dragFolder || "";
        const name = link.getAttribute("download") || card?.dataset.dragName || "file";
        openDownloadModal(folder, name, link.getAttribute("href"));
      };
    });
    canvasEl.querySelectorAll(".fnd-card-del").forEach((btn) => {
      btn.onclick = (e) => {
        e.stopPropagation();
        deleteVaultFile(btn.dataset.delFolder, btn.dataset.delName);
      };
    });
    canvasEl.querySelectorAll(".fnd-card").forEach((card) => {
      card.onclick = (e) => {
        if (e.target.closest("a") || e.target.closest("button")) return;
        selectedFileKey = card.dataset.key;
        render();
      };
    });

    async function attachVaultFileToPrompt(folder, name) {
      const ov = document.querySelector(".fnd-overlay");
      try {
        const resp = await fetch(downloadUrl(folder, name));
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const blob = await resp.blob();
        const fileObj = new File([blob], name, { type: blob.type || "application/octet-stream" });
        const promptFileInput = document.getElementById("fileInput");
        if (promptFileInput && typeof DataTransfer !== "undefined") {
          const dt = new DataTransfer();
          dt.items.add(fileObj);
          promptFileInput.files = dt.files;
          promptFileInput.dispatchEvent(new Event("change", { bubbles: true }));
        }
        if (ov) {
          ov.classList.remove("open", "dragging-out");
          ov.style.opacity = "";
          ov.style.pointerEvents = "";
        }
        document.getElementById("commandInput")?.focus();
      } catch (err) {
        const toastEl = document.getElementById("toast");
        if (toastEl) {
          toastEl.textContent = `Could not attach vault file: ${err.message}`;
          toastEl.classList.add("show");
          setTimeout(() => toastEl.classList.remove("show"), 2600);
        }
      }
    }
    window.__attachVaultFileToPrompt = attachVaultFileToPrompt;

    canvasEl.querySelectorAll(".fnd-card-att").forEach((btn) => {
      btn.onclick = (e) => {
        e.stopPropagation();
        attachVaultFileToPrompt(btn.dataset.attFolder, btn.dataset.attName);
      };
    });

    // Enable dragging documents directly from Database Vault into #promptComposer
    canvasEl.querySelectorAll("[draggable='true'][data-drag-name]").forEach((el) => {
      el.addEventListener("dragstart", (e) => {
        const payload = JSON.stringify({
          folder: el.dataset.dragFolder || "",
          name: el.dataset.dragName || "",
          size: Number(el.dataset.dragSize || 0),
        });
        try {
          e.dataTransfer.setData("application/x-workroom-vault-file", payload);
          e.dataTransfer.setData("text/plain", el.dataset.dragName || "");
          e.dataTransfer.effectAllowed = "copy";
        } catch {}
        // Defer hiding overlay by 1 frame so browser captures drag ghost first, then exposes #promptComposer
        const ov = document.querySelector(".fnd-overlay");
        if (ov) {
          requestAnimationFrame(() => {
            ov.style.transition = "opacity .14s ease";
            ov.style.opacity = "0.08";
            ov.style.pointerEvents = "none";
          });
        }
      });
      el.addEventListener("dragend", () => {
        const ov = document.querySelector(".fnd-overlay");
        if (ov) {
          ov.style.opacity = "";
          ov.style.pointerEvents = "";
        }
      });
    });
  }

  function init() {
    injectStyles();
    const openBtn = document.createElement("button");
    openBtn.type = "button";
    openBtn.id = "dbVaultOpenBtn";
    openBtn.innerHTML = "<span>🗄️</span><span>Database</span>";

    const topRight = document.querySelector("header.top .topright");
    if (topRight) {
      openBtn.style.cssText =
        "height:32px;padding:0 12px;border-radius:8px;border:1px solid rgba(52,209,122,0.55);" +
        "background:rgba(52,209,122,0.14);color:#34d17a;font:600 11px var(--mono,monospace);" +
        "cursor:pointer;display:inline-flex;align-items:center;gap:6px;margin-right:6px;";
      topRight.prepend(openBtn);
    } else {
      document.body.appendChild(openBtn);
    }

    const overlay = document.createElement("div");
    overlay.className = "fnd-overlay";
    overlay.innerHTML = `
      <div class="fnd-window" role="dialog" aria-label="Database Finder">
        <aside class="fnd-sidebar">
          <div class="fnd-traffic">
            <button type="button" class="fnd-dot-win fnd-dot-red" id="fndCloseBtn" title="Close"></button>
            <span class="fnd-dot-win fnd-dot-yel"></span>
            <span class="fnd-dot-win fnd-dot-grn"></span>
          </div>
          <div>
            <button type="button" class="fnd-nav-item active" id="fndRecentNav">🕒 <span>Recents</span></button>
          </div>
          <div>
            <div class="fnd-sec-label">Folders & Clearance</div>
            <div id="fndFolderList"></div>
            <button type="button" class="fnd-add-folder-btn" id="fndToggleAddFolder">+ Add Folder</button>
            <div class="fnd-new-folder-form" id="fndNewFolderForm">
              <input id="fndFolderName" class="fnd-input" placeholder="Folder name..." />
              <select id="fndFolderTag" class="fnd-select"></select>
              <button type="button" class="fnd-upload-btn" id="fndCreateFolderBtn">Create Folder</button>
            </div>
            <button type="button" class="fnd-add-folder-btn" id="fndToggleRoleMgr">⚙ Manage Roles</button>
            <div class="fnd-role-mgr" id="fndRoleMgr">
              <div id="fndRoleMgrList" style="display:flex;flex-direction:column;gap:4px;"></div>
              <input id="fndNewRoleName" class="fnd-input" placeholder="New role name..." />
              <div style="display:flex;gap:5px;">
                <select id="fndNewRoleLevel" class="fnd-select" style="flex:1;">
                  <option value="5">Level L5 (Highest)</option>
                  <option value="4">Level L4</option>
                  <option value="3" selected>Level L3</option>
                  <option value="2">Level L2</option>
                  <option value="1">Level L1 (Basic)</option>
                </select>
                <input id="fndNewRoleColor" type="color" value="#bf5af2" style="width:32px;height:28px;border:0;background:transparent;cursor:pointer;" title="Tag color" />
              </div>
              <button type="button" class="fnd-upload-btn" id="fndAddRoleBtn">+ Add Role</button>
            </div>
          </div>
          <div style="margin-top:auto;">
            <div class="fnd-sec-label">Location</div>
            <div style="font-size:11.5px;color:#8e8e93;padding:4px 8px;">💻 AI Workroom Vault<br><span style="opacity:.7">~/.ai_workroom_uploads</span></div>
          </div>
        </aside>
        <section class="fnd-main">
          <div class="fnd-toolbar">
            <div class="fnd-tb-left">
              <div class="fnd-tb-title" id="fndToolbarTitle">Recents · Database Vault</div>
            </div>
            <div class="fnd-tb-right">
              <div class="fnd-seg">
                <button type="button" id="fndGridBtn" class="active" title="Icons">⊞</button>
                <button type="button" id="fndListBtn" title="List">☰</button>
              </div>
              <input id="fndSearchInput" class="fnd-search" placeholder="🔍 Search files..." />
              <button type="button" class="fnd-upload-btn" id="fndExcelSqlBtn" style="background:#1e3a2f;border:1px solid rgba(52,209,122,.45);color:#8ff0b7;" title="Import Excel/CSV as a real SQL table for Data Agent">📊 Excel→SQL</button>
              <input type="file" id="fndExcelSqlInput" accept=".xlsx,.xlsm,.csv" style="display:none" />
              <button type="button" class="fnd-upload-btn" id="fndReindexRagBtn" style="background:#2c2c2e;border:1px solid rgba(182,232,120,.38);color:#cbe89e;" title="Sync bge-m3 semantic RAG embeddings (1024-dim)">🧠 bge-m3</button>
              <button type="button" class="fnd-upload-btn" id="fndUploadTrigger">↑ Upload</button>
              <input type="file" id="fndFileInput" multiple style="display:none" />
            </div>
          </div>
          <div class="fnd-canvas" id="fndCanvas">
            <div id="fndCanvasInner"></div>
          </div>
          <div class="fnd-statusbar">
            <span id="fndStatusText">Zero-Trust Pre-Upload Scanner · Hybrid RAG bge-m3 (1024-dim) active</span>
            <span id="fndCountText">0 items</span>
          </div>
        </section>
      </div>
    `;
    document.body.appendChild(overlay);

    openBtn.onclick = () => {
      overlay.classList.add("open");
      refreshUploads();
    };
    overlay.querySelector("#fndCloseBtn").onclick = () => overlay.classList.remove("open");
    overlay.onclick = (e) => {
      if (e.target === overlay) overlay.classList.remove("open");
    };
    overlay.querySelector("#fndRecentNav").onclick = () => {
      activeView = "__recent__";
      render();
    };
    const reindexBtn = overlay.querySelector("#fndReindexRagBtn");
    if (reindexBtn) {
      reindexBtn.onclick = async () => {
        const statusEl = document.getElementById("fndStatusText");
        reindexBtn.disabled = true;
        reindexBtn.textContent = "⏳ Syncing...";
        if (statusEl) {
          statusEl.style.color = "#64d2ff";
          statusEl.textContent = "Indexing bge-m3:latest (1024-dim) semantic vectors across the vault...";
        }
        try {
          const resp = await fetch("/api/v1/orchestrator/rag/reindex", { method: "POST" });
          const data = await resp.json();
          if (resp.ok && data.ok) {
            if (statusEl) {
              statusEl.style.color = "#34d17a";
              statusEl.textContent = `✔ Hybrid RAG (${data.embed_model || "bge-m3:latest"}): indexed ${data.upgraded ?? 0} document chunk(s).`;
            }
          } else if (statusEl) {
            statusEl.style.color = "#ff6b6b";
            statusEl.textContent = `⚠ bge-m3 sync error: ${data.error || `HTTP ${resp.status}`}`;
          }
        } catch (err) {
          if (statusEl) {
            statusEl.style.color = "#ff6b6b";
            statusEl.textContent = `⚠ bge-m3 connection error: ${err.message}`;
          }
        } finally {
          reindexBtn.disabled = false;
          reindexBtn.textContent = "🧠 bge-m3";
        }
      };
    }
    overlay.querySelector("#fndGridBtn").onclick = () => {
      viewMode = "grid";
      render();
    };
    overlay.querySelector("#fndListBtn").onclick = () => {
      viewMode = "list";
      render();
    };
    overlay.querySelector("#fndSearchInput").oninput = (e) => {
      searchQuery = e.target.value || "";
      render();
    };
    overlay.querySelector("#fndToggleAddFolder").onclick = () => {
      overlay.querySelector("#fndNewFolderForm").classList.toggle("open");
    };
    overlay.querySelector("#fndToggleRoleMgr").onclick = () => {
      overlay.querySelector("#fndRoleMgr").classList.toggle("open");
    };
    overlay.querySelector("#fndAddRoleBtn").onclick = async () => {
      const nameEl = overlay.querySelector("#fndNewRoleName");
      const lvlEl = overlay.querySelector("#fndNewRoleLevel");
      const colorEl = overlay.querySelector("#fndNewRoleColor");
      const label = (nameEl.value || "").trim();
      if (!label) return;
      const level = Math.max(1, Math.min(5, parseInt(lvlEl.value, 10) || 2));
      const color = colorEl.value || "#bf5af2";
      await fetch("/api/v1/vault/roles", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ label, level, color }),
      }).catch(() => {});
      nameEl.value = "";
      await refreshUploads();
    };
    overlay.querySelector("#fndCreateFolderBtn").onclick = async () => {
      const nameEl = overlay.querySelector("#fndFolderName");
      const tagEl = overlay.querySelector("#fndFolderTag");
      const name = (nameEl.value || "").trim();
      if (!name) return;
      const rObj = roles.find((x) => x.id === tagEl.value);
      await fetch("/api/v1/vault/folders", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ folder_name: name, role_id: tagEl.value || "role_l2", access_level: rObj?.level || 2 }),
      }).catch(() => {});
      activeView = name;
      nameEl.value = "";
      overlay.querySelector("#fndNewFolderForm").classList.remove("open");
      await refreshUploads();
    };

    const excelInput = overlay.querySelector("#fndExcelSqlInput");
    overlay.querySelector("#fndExcelSqlBtn").onclick = () => excelInput?.click();
    if (excelInput) {
      excelInput.onchange = async (e) => {
        const f = e.target.files?.[0];
        excelInput.value = "";
        if (!f) return;
        const statusEl = document.getElementById("fndStatusText");
        if (statusEl) {
          statusEl.style.color = "#64d2ff";
          statusEl.textContent = `Importing '${f.name}' into Data Agent SQL...`;
        }
        const fd = new FormData();
        fd.append("file", f);
        try {
          const r = await fetch("/api/v1/orchestrator/sql/import-excel", { method: "POST", body: fd });
          const d = await r.json();
          if (r.ok && d.ok) {
            if (statusEl) {
              statusEl.style.color = "#34d17a";
              statusEl.textContent = `✔ Created SQL table '${d.table_name}' (${d.row_count} rows · ${d.columns.length} cols).`;
            }
          } else if (statusEl) {
            statusEl.style.color = "#ff6b6b";
            statusEl.textContent = `⚠ Excel→SQL import error: ${d.error || d.detail || `HTTP ${r.status}`}`;
          }
        } catch (err) {
          if (statusEl) {
            statusEl.style.color = "#ff6b6b";
            statusEl.textContent = `⚠ Error: ${err.message}`;
          }
        }
      };
    }

    const fileInput = overlay.querySelector("#fndFileInput");
    overlay.querySelector("#fndUploadTrigger").onclick = () => fileInput.click();
    fileInput.onchange = (e) => {
      uploadFiles(e.target.files);
      fileInput.value = "";
    };

    const canvas = overlay.querySelector("#fndCanvas");
    canvas.ondragover = (e) => {
      e.preventDefault();
      canvas.classList.add("dragover");
    };
    canvas.ondragleave = () => canvas.classList.remove("dragover");
    canvas.ondrop = (e) => {
      e.preventDefault();
      canvas.classList.remove("dragover");
      if (e.dataTransfer?.files?.length) uploadFiles(e.dataTransfer.files);
    };

    // Allow dropping a dragged Database Vault file straight onto #promptComposer
    const composer = document.getElementById("promptComposer");
    if (composer) {
      composer.addEventListener("dragover", (e) => {
        if (e.dataTransfer?.types?.includes("application/x-workroom-vault-file")) {
          e.preventDefault();
          composer.classList.add("drag");
        }
      });
      composer.addEventListener("drop", async (e) => {
        const raw = e.dataTransfer?.getData("application/x-workroom-vault-file");
        if (!raw) return;
        e.preventDefault();
        e.stopPropagation();
        composer.classList.remove("drag");
        try {
          const meta = JSON.parse(raw);
          const resp = await fetch(downloadUrl(meta.folder, meta.name));
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          const blob = await resp.blob();
          const fileObj = new File([blob], meta.name, { type: blob.type || "application/octet-stream" });
          const promptFileInput = document.getElementById("fileInput");
          if (promptFileInput && typeof DataTransfer !== "undefined") {
            const dt = new DataTransfer();
            dt.items.add(fileObj);
            promptFileInput.files = dt.files;
            promptFileInput.dispatchEvent(new Event("change", { bubbles: true }));
          }
          overlay.classList.remove("open");
          overlay.style.opacity = "";
          overlay.style.pointerEvents = "";
          document.getElementById("commandInput")?.focus();
        } catch (err) {
          const toastEl = document.getElementById("toast");
          if (toastEl) {
            toastEl.textContent = `Could not attach vault file: ${err.message}`;
            toastEl.classList.add("show");
            setTimeout(() => toastEl.classList.remove("show"), 2600);
          }
        }
      }, true);
    }

    render();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
