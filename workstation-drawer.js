/* Real-time Telemetry Pill (at LOCAL WORKSPACE position: RAM, Temperature, Used Storage)
   + 3-lines Hamburger Menu (#overflowMenu) replaced with ONLY 2 channels:
     1. Kết nối Tailscale (Tailscale Connection & Manual ON/OFF reserved for MacBook Pro M4 Pro & iPhone 16 Pro Max)
     2. Quản lý người dùng (User & Device Management with strict 2-Admin enforcement)
   Note: The old "LocalAI Workstation · v1 Console" floating button/drawer has been completely removed. */
(() => {
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  let activeCallerId = localStorage.getItem('workroom:callerDeviceId') || 'macbook-pro-m4-pro';
  let lastTsStatus = null;

  // Remove any leftover v1 console elements if present
  document.getElementById('lai-fab')?.remove();
  document.getElementById('lai-drawer')?.remove();

  // Inject styling matching index.html dark/mono/green aesthetic
  const style = document.createElement('style');
  style.textContent = `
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
  // 1. COMPACT REAL-TIME TELEMETRY AT "LOCAL WORKSPACE" (.statuspill)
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
  // 2. REPLACE 3-LINES HAMBURGER MENU (#overflowMenu) WITH 2 NEW CHANNELS:
  //    - Kết nối Tailscale (view-tailscale)
  //    - Quản lý người dùng (view-users)
  // =========================================================================
  const appRoot = document.querySelector('.app');
  const overflowMenu = document.getElementById('overflowMenu');

  // Create the 2 new views inside .app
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
            🔒 <b>Chính sách bảo mật:</b> Quyền Quản trị viên (được phép bật/tắt thủ công Tailscale) được khóa cứng cho <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max (n2dVtrEv6s11CNTRL / 16prm)</b>. Mọi người dùng khác được gán quyền Thành viên.
          </small>
        </div>
        <div class="panel">
          <div class="paneltitle"><span>DANH SÁCH NGƯỜI DÙNG & PHÂN QUYỀN</span><small id="usr-count-label">0 NGƯỜI DÙNG</small></div>
          <div style="padding:12px;overflow-x:auto">
            <table class="ts-table" id="usr-table">
              <thead><tr><th>Người dùng</th><th>Device ID</th><th>Thiết bị</th><th>Quyền hạn</th><th>Quyền Bật/Tắt Tailscale</th><th>Trạng thái truy cập</th><th>Thao tác (Admin)</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    appRoot.appendChild(secUsers);
  }

  function switchCustomView(viewName) {
    document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === 'view-' + viewName));
    document.querySelectorAll('#nav button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    document.querySelectorAll('#overflowMenu button[data-view]').forEach(b => b.classList.toggle('active', b.dataset.view === viewName));
    overflowMenu?.classList.remove('open');
    document.getElementById('menuToggle')?.setAttribute('aria-expanded', 'false');
    refreshTailscaleUI();
  }

  // Replace all old channels in the 3-lines hamburger menu (#overflowMenu) with ONLY the 2 new channels
  function installHamburgerChannels() {
    if (!overflowMenu) return;
    overflowMenu.innerHTML = `
      <button type="button" data-view="tailscale">🌐 Kết nối Tailscale</button>
      <button type="button" data-view="users">👥 Quản lý người dùng</button>
    `;
  }
  installHamburgerChannels();

  // Capture clicks on the 2 new hamburger channels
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

  async function refreshTailscaleUI(noticeText = null, isWarn = false) {
    try {
      const r = await fetch(`/api/v1/tailscale/status?caller_device_id=${encodeURIComponent(activeCallerId)}`, { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      lastTsStatus = d;

      // Populate caller selector so user can test/verify admin vs non-admin device permissions
      const callerSel = document.getElementById('ts-caller-select');
      if (callerSel) {
        callerSel.innerHTML = (d.devices || []).map(dev =>
          `<option value="${esc(dev.id)}" ${dev.id === activeCallerId ? 'selected' : ''}>${esc(dev.display_name)} (${dev.is_admin ? 'ADMIN' : 'USER'})</option>`
        ).join('');
      }

      const isAdmin = !!d.caller?.is_admin;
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
          desc.innerHTML = `Thiết bị <b>${esc(d.caller.display_name)}</b> có quyền <b>Quản trị viên</b>. Bạn được phép Bật hoặc Tắt thủ công Tailscale. (Trạng thái hiện tại: <b>${isRunning ? 'ĐANG BẬT' : 'ĐANG TẮT'}</b>)`;
        } else {
          desc.innerHTML = `<span style="color:#f2ada8">🔒 Thiết bị <b>${esc(d.caller.display_name)}</b> chỉ có quyền <b>Thành viên</b> — Đã khóa nút Bật/Tắt. Chỉ <b>MacBook Pro M4 Pro</b> và <b>iPhone 16 Pro Max</b> mới được bật/tắt thủ công Tailscale.</span>`;
        }
      }

      const nbox = document.getElementById('ts-notice-box');
      if (nbox) {
        const msg = noticeText || d.notice;
        nbox.innerHTML = msg ? `<div class="ts-notice ${isWarn ? 'warn' : ''}">${esc(msg)}</div>` : '';
      }

      // Render connection table
      const connTb = document.querySelector('#ts-conn-table tbody');
      if (connTb) {
        connTb.innerHTML = (d.devices || []).map(dev => `
          <tr>
            <td><b>${esc(dev.display_name)}</b> ${dev.is_self ? '<span class="ts-badge admin">Máy chủ này</span>' : ''}</td>
            <td>${esc(dev.device_model)}</td>
            <td style="font-family:var(--mono,monospace);font-size:11px">${esc((dev.ips || []).join(', ') || dev.hostname)}</td>
            <td><span class="ts-badge ${dev.online ? 'online' : 'offline'}">${dev.online ? '● ONLINE' : '○ OFFLINE'}</span></td>
            <td>
              <span class="ts-badge ${dev.is_admin ? 'admin' : 'member'}">${dev.is_admin ? '★ QUẢN TRỊ VIÊN (Được Bật/Tắt)' : 'THÀNH VIÊN (Chỉ xem)'}</span>
            </td>
          </tr>
        `).join('');
      }

      // Render users management table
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
            <td>${dev.can_toggle_tailscale ? '<span style="color:#cbe89e;font-weight:600">✔ Được phép Bật / Tắt</span>' : '<span style="color:#a49d95">✖ Không có quyền</span>'}</td>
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
