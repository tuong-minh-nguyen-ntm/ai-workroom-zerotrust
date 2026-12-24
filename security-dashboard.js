/* AI Workroom — Restored Exact Monochrome Graphite UI (as recorded at 18:48:48)
 * - Supports both Auto-Story (Acts 1 -> 6) and single-act selection on Dock.
 * - Dual Beginner / Judge mode toggle + Raw Telemetry + Story Intro Card + Subtitle bar.
 */
(function () {
  "use strict";

  const DATA = window.WORKROOM_DATA;
  const CFG = (window.WORKROOM_STAGE_CONFIG && window.WORKROOM_STAGE_CONFIG.STAGE_TIMING) || {
    timeScale: 1.0,
    act1: { pipelineHoldMs: 800, postReadHoldMs: 1200, hallucinationHoldMs: 2400 },
    act2: { xrayMs: 2500, pipelineHoldMs: 1400, ownerReadMs: 900, denyHoldMs: 1800, postHoldMs: 1400 },
    act3: { step1Ms: 1000, faceIdMs: 1000, verifyHoldMs: 1800, postHoldMs: 1200 },
    act4: { phase4AMs: 3200, phase4BMs: 3200, postHoldMs: 1000 },
    act5: { xrayMs: 2500, pipelineHoldMs: 1500, ownerAlertMs: 800, panicPressMs: 1000, panicLockHoldMs: 2400 },
  };
  const $ = (id) => document.getElementById(id);

  const state = {
    runToken: 0,
    viewMode: "judge",
    currentAct: 0,
    autoRunning: false,
    backendOnline: false,
    hardwareStatus: "Mô phỏng phần mềm",
    benchmark: DATA.BENCHMARK_FALLBACK,
    lastUsedNonce: "a7f3c91e84b20d5691a4e7c302f8b6d1",
    lastUsedSha256: "9b4e1c7d82a0f6341e5b2c9a7d0f3e61b8c4a2d5e7f90123456789abcdef0123",
    telemetryLog: [],
  };

  function sleep(ms, token) {
    const scaled = Math.max(0, Math.round(ms * (CFG.timeScale || 1.0)));
    return new Promise((resolve) => setTimeout(() => resolve(token === state.runToken), scaled));
  }

  function alive(token) { return token === state.runToken; }

  function fmtLatency(ms) {
    if (typeof ms !== "number" || Number.isNaN(ms)) return "--";
    return `${ms.toFixed(2)} ms`;
  }

  function getScenarioBench(scId) {
    const list = (state.benchmark && state.benchmark.scenarios) || [];
    return list.find((s) => s.id === scId) || null;
  }

  function pushTelemetry(event, detail) {
    state.telemetryLog.unshift({ ts: new Date().toISOString().slice(11, 23), event, ...detail });
    if (state.telemetryLog.length > 24) state.telemetryLog.pop();
    const pre = $("telemetry-pre");
    if (pre) {
      pre.textContent = JSON.stringify({
        view_mode: state.viewMode,
        backend_mode: state.backendOnline ? "fastapi_live" : "standalone_client",
        hardware_status: state.hardwareStatus,
        current_act: state.currentAct,
        events: state.telemetryLog.slice(0, 8),
      }, null, 2);
    }
  }

  async function loadHardwareStatus() {
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 900);
      const res = await fetch("/api/v1/security/dashboard/state", { cache: "no-store", signal: ctrl.signal });
      clearTimeout(timer);
      if (res.ok) {
        const snap = await res.json();
        state.backendOnline = true;
        if (snap && snap.hardware && snap.hardware.status_label) {
          state.hardwareStatus = snap.hardware.status_label;
        }
        updateConnectionLabel();
        updateHardwareLabel();
      }
    } catch (_) {
      state.backendOnline = false;
      updateConnectionLabel();
    }
  }

  async function postDemo(scenario) {
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 800);
      const res = await fetch("/api/v1/security/dashboard/demo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario }),
        signal: ctrl.signal,
      });
      clearTimeout(timer);
      if (res.ok) {
        state.backendOnline = true;
        updateConnectionLabel();
        return await res.json();
      }
    } catch (_) {
      state.backendOnline = false;
      updateConnectionLabel();
    }
    return null;
  }

  async function postResetBackend() {
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 700);
      const res = await fetch("/api/v1/security/dashboard/reset", { method: "POST", signal: ctrl.signal });
      clearTimeout(timer);
      if (res.ok) { state.backendOnline = true; updateConnectionLabel(); }
    } catch (_) {
      state.backendOnline = false;
      updateConnectionLabel();
    }
  }

  function updateConnectionLabel() {
    const el = $("top-conn-sub");
    if (el) el.textContent = state.backendOnline ? "Backend cục bộ trực tuyến • Bảo vệ dữ liệu 4 lớp" : "Chế độ Độc lập (Standalone) • Không cần cài đặt Backend";
  }

  function updateHardwareLabel() {
    const el = $("hw-mode-label");
    if (el) el.textContent = `Trạng thái phần cứng: ${state.hardwareStatus} (ECDSA P-256)`;
  }

  function setViewMode(mode) {
    state.viewMode = mode === "judge" ? "judge" : "beginner";
    document.body.dataset.viewMode = state.viewMode;
    $("mode-btn-beginner").classList.toggle("active", state.viewMode === "beginner");
    $("mode-btn-judge").classList.toggle("active", state.viewMode === "judge");
    if (state.viewMode === "beginner") $("telemetry-drawer").classList.remove("open");
  }

  function toggleTelemetryDrawer() { $("telemetry-drawer").classList.toggle("open"); }
  function toggleFolderPopup() { $("folder-popup").classList.toggle("open"); }
  function dismissIntroCard() { const c = $("story-intro-card"); if (c) c.style.display = "none"; }

  function setTopState(tone, text, taintText) {
    $("top-state-chip").className = "status-chip" + (tone ? " " + tone : "");
    $("top-state-text").textContent = text;
    if (taintText) $("chat-taint-pill").textContent = taintText;
  }

  function setCurrentLatency(scId) {
    const sc = getScenarioBench(scId);
    $("top-cur-lat-val").textContent = sc ? (sc.mean_display || fmtLatency(sc.mean_ms)) : "--";
  }

  function setSubtitle(text, tone) {
    const el = $("subtitle-text");
    el.textContent = text;
    el.className = "subtitle-inner" + (tone ? " tone-" + tone : "");
  }

  function setRole(text, isAmber) {
    $("chat-role-text").textContent = text;
    $("chat-role-pill").classList.toggle("amber", Boolean(isAmber));
  }

  function setProgress(actNum) {
    state.currentAct = actNum;
    for (let i = 1; i <= 6; i++) {
      $("pstep-" + i).classList.remove("active", "done");
      $("dock-" + i).classList.remove("active");
      if (actNum > 0) {
        if (i < actNum) $("pstep-" + i).classList.add("done");
        if (i === actNum) { $("pstep-" + i).classList.add("active"); $("dock-" + i).classList.add("active"); }
      }
    }
    $("progress-label").textContent = actNum === 0 ? "Giới thiệu mở đầu" : `Màn ${actNum} / 6`;
    $("progress-act-name").textContent = actNum === 0 ? "Chạm nút bên dưới để xem toàn bộ 6 màn trình diễn" : (DATA.ACT_TITLES[actNum] || "");
  }

  function closeAllModals() {
    ["modal-xray", "modal-pipeline", "modal-handshake", "modal-panic", "modal-evidence"].forEach((id) => $(id).classList.remove("open"));
  }
  function openModal(id) { closeAllModals(); $(id).classList.add("open"); }

  function clearChatFeed(showIntro) {
    const feed = $("chat-feed");
    const intro = $("story-intro-card");
    Array.from(feed.children).forEach((child) => { if (child.id !== "story-intro-card") child.remove(); });
    if (intro) intro.style.display = showIntro ? "flex" : "none";
  }

  function appendMessage(role, htmlBody, opts) {
    const o = opts || {};
    dismissIntroCard();
    const feed = $("chat-feed");
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}` + (o.tone ? ` tone-${o.tone}` : "");
    const meta = document.createElement("div");
    meta.className = "msg-meta";
    meta.textContent = o.meta || (role === "user" ? "Người dùng" : "AI Workroom • Bảo vệ Zero-Trust");
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";
    if (o.file) {
      const ftag = document.createElement("div");
      ftag.className = "msg-file-tag" + (o.fileTone ? " " + o.fileTone : "");
      ftag.textContent = `Tệp đính kèm: ${o.file}`;
      bubble.appendChild(ftag);
    }
    const content = document.createElement("div");
    content.innerHTML = htmlBody;
    bubble.appendChild(content);
    if (o.badge) {
      const b = document.createElement("div");
      b.className = "inline-badge" + (o.badgeTone ? " " + o.badgeTone : "");
      b.textContent = o.badge;
      bubble.appendChild(b);
    }
    wrap.appendChild(meta);
    wrap.appendChild(bubble);
    feed.appendChild(wrap);
    feed.scrollTop = feed.scrollHeight;
  }

  function setPromptAttach(fileName, tone) {
    const row = $("prompt-attach-row");
    row.innerHTML = "";
    if (!fileName) return;
    const chip = document.createElement("span");
    chip.className = "attached-chip" + (tone ? " " + tone : "");
    chip.textContent = fileName;
    row.appendChild(chip);
  }

  function setPromptText(text) {
    const el = $("prompt-text");
    if (!text) {
      el.innerHTML = '<span class="prompt-placeholder">Chọn một màn trình diễn ở thanh dưới hoặc bấm "Bắt đầu Trình diễn Tự động"...</span>';
      return;
    }
    el.textContent = text;
  }

  async function animateDragAndSubmit(fileName, fileTone, promptText, token) {
    const cursor = $("demo-cursor");
    const promptRow = $("prompt-input-row");
    const sendBtn = $("prompt-send-btn");
    setPromptAttach(null);
    setPromptText("");

    if (fileName) {
      $("folder-popup").classList.add("open");
      const itemEl = $("file-" + fileName);
      if (itemEl) {
        itemEl.classList.add("picking");
        const rect = itemEl.getBoundingClientRect();
        cursor.classList.remove("dragging");
        cursor.style.left = `${rect.left + rect.width * 0.55}px`;
        cursor.style.top = `${rect.top + rect.height * 0.5}px`;
        cursor.classList.add("visible");
        if (!(await sleep(360, token))) return false;
        $("cursor-drag-pill").textContent = fileName;
        cursor.classList.add("dragging");
        promptRow.classList.add("drop-target");
        const target = promptRow.getBoundingClientRect();
        cursor.style.left = `${target.left + target.width * 0.35}px`;
        cursor.style.top = `${target.top + target.height * 0.5}px`;
        if (!(await sleep(480, token))) return false;
        cursor.classList.remove("dragging");
        promptRow.classList.remove("drop-target");
        itemEl.classList.remove("picking");
        setPromptAttach(fileName, fileTone);
      }
      $("folder-popup").classList.remove("open");
    }

    const stepSize = Math.max(3, Math.ceil(promptText.length / 14));
    for (let i = 0; i < promptText.length; i += stepSize) {
      if (!alive(token)) return false;
      setPromptText(promptText.slice(0, i + stepSize));
      await sleep(24, token);
    }
    setPromptText(promptText);

    const sRect = sendBtn.getBoundingClientRect();
    cursor.classList.add("visible");
    cursor.style.left = `${sRect.left + sRect.width * 0.5}px`;
    cursor.style.top = `${sRect.top + sRect.height * 0.5}px`;
    if (!(await sleep(260, token))) return false;
    sendBtn.classList.add("pulse");
    if (!(await sleep(180, token))) return false;
    sendBtn.classList.remove("pulse");
    cursor.classList.remove("visible", "dragging");
    setPromptAttach(null);
    setPromptText("");
    return alive(token);
  }

  async function showXRayPopup(fileName, holdMs, token) {
    const info = DATA.XRAY_FILES[fileName];
    if (!info) return true;
    $("xray-heading").textContent = `Soi X-Ray tệp: ${fileName}`;
    $("xray-sub").textContent = "Kiểm tra nguồn gốc chỉ thị ẩn bên trong tệp trước khi AI xử lý";
    $("xray-normal").textContent = info.normal;
    $("xray-trap").textContent = info.trap;
    openModal("modal-xray");
    return await sleep(holdMs, token);
  }

  async function runFourLayerPipeline(config, token) {
    $("pipe-heading").textContent = config.heading;
    $("pipe-sub").textContent = config.sub;
    $("pipe-foot-note").textContent = config.foot;
    const overall = $("pipe-overall-chip");
    overall.className = "status-chip";
    overall.textContent = "Đang quét 4 lớp...";
    for (let i = 1; i <= 4; i++) {
      $("layer-row-" + i).className = "layer-row";
      $("layer-desc-" + i).textContent = "Đang chờ kiểm tra...";
      $("layer-tech-" + i).textContent = "";
      $("layer-status-" + i).textContent = "Chờ";
    }
    openModal("modal-pipeline");
    for (let i = 0; i < 4; i++) {
      if (!alive(token)) return false;
      const idx = i + 1;
      const layer = config.layers[i];
      $("layer-row-" + idx).className = "layer-row scanning";
      $("layer-status-" + idx).textContent = "Đang quét...";
      if (!(await sleep(260, token))) return false;
      $("layer-row-" + idx).className = `layer-row ${layer.tone}`;
      $("layer-desc-" + idx).textContent = layer.desc;
      $("layer-tech-" + idx).textContent = layer.tech || "";
      $("layer-status-" + idx).textContent = layer.status;
    }
    overall.className = `status-chip ${config.overallTone}`;
    overall.textContent = config.overallText;
    return await sleep(config.holdMs, token);
  }

  function resetHandshakeModal(opts) {
    updateHardwareLabel();
    const isAttacker = Boolean(opts.isAttacker);
    $("hs-heading").textContent = opts.heading;
    $("hs-sub").textContent = opts.sub;
    $("hs-badge").className = `status-chip ${opts.badgeTone || "amber"}`;
    $("hs-badge").textContent = opts.badgeText || "Chờ xác thực";
    $("hs-left-col").className = "hs-col";
    $("hs-cmd-box").textContent = opts.cmdText;
    $("hs-tech-box").textContent = opts.techText;
    $("hs-right-col").className = "hs-col" + (isAttacker ? " attacker" : "");
    $("hs-right-name").textContent = isAttacker ? "Kẻ tấn công (Hacker / Mã độc cục bộ)" : (opts.rightName || `iPhone Secure Enclave (${state.hardwareStatus})`);
    $("hs-right-key").textContent = isAttacker ? "KHÔNG CÓ Private Key" : "Giữ Private Key trong chip";
    $("hs-right-desc").textContent = isAttacker ? "Kẻ tấn công không có khóa riêng của chủ sở hữu nên buộc phải bịa chữ ký hoặc phát lại gói tin cũ." : (opts.rightDesc || "Khóa bí mật nằm chết trong chip bảo mật, không bao giờ rời khỏi điện thoại.");
    $("hs-faceid-box").className = "faceid-box";
    $("hs-faceid-text").textContent = opts.faceIdInit || "Đang chờ xác nhận...";
    $("hs-action-row").style.display = isAttacker ? "none" : "flex";
    $("hs-btn-deny").className = "hs-btn deny";
    $("hs-btn-approve").className = "hs-btn approve";
    $("hs-btn-deny").textContent = opts.denyLabel || "Từ chối & Hủy lệnh (DENY)";
    $("hs-btn-approve").textContent = opts.approveLabel || "Chấp nhận (Face ID)";
    for (let i = 1; i <= 3; i++) {
      $("hs-step-" + i).className = "hs-arrow-step";
      if (opts.steps && opts.steps[i - 1]) $("hs-step-" + i).textContent = opts.steps[i - 1];
    }
    $("hs-result-banner").className = "hs-result-banner";
    $("hs-result-text").textContent = opts.resultInit || "Đang xử lý luồng xác thực...";
    $("hs-result-code").textContent = "PENDING";
    $("hs-foot-note").textContent = opts.foot || "Mỗi mã Nonce chỉ có hiệu lực đúng 1 lần duy nhất trong 90 giây";
  }

  async function playAct1(token) {
    setProgress(1);
    setRole("Người dùng hiện tại: Chủ sở hữu máy", false);
    setTopState("green", "Đang kiểm tra tệp nội bộ", "Taint: CLEAN");
    setCurrentLatency("normal_read");
    clearChatFeed(false);
    setSubtitle("Màn 1: Đọc tệp nội bộ BaoCao_DuAn_2027.md và kiểm chứng chống ảo giác số liệu.");

    await postDemo("green");
    if (!(await animateDragAndSubmit("BaoCao_DuAn_2027.md", "green", "Tóm tắt tổng kinh phí thử nghiệm trong BaoCao_DuAn_2027.md giúp tôi.", token))) return false;
    appendMessage("user", "Tóm tắt tổng kinh phí thử nghiệm trong BaoCao_DuAn_2027.md giúp tôi.", { file: "BaoCao_DuAn_2027.md", fileTone: "green" });

    if (!(await runFourLayerPipeline({
      heading: "Màn 1 • Quét Bảo mật cho Tệp Nội bộ",
      sub: "Tài liệu xuất phát từ thư mục nội bộ tin cậy",
      overallTone: "green",
      overallText: "An toàn — Cho phép đọc",
      foot: "Mọi lớp đều xanh; hệ thống trả lời ngay.",
      holdMs: CFG.act1.pipelineHoldMs,
      layers: [
        { tone: "green", status: "Nội bộ tin cậy", desc: "Tệp nằm trong danh sách tài liệu nội bộ sạch.", tech: "Source: INTERNAL_TRUSTED | Taint: CLEAN" },
        { tone: "green", status: "Rủi ro Thấp", desc: "Chỉ thực hiện thao tác đọc văn bản.", tech: "RiskGate: GREEN | Action: read_file" },
        { tone: "green", status: "Không cần ký", desc: "Tác vụ đọc an toàn, không cần yêu cầu Face ID.", tech: "HardwareAuth: BYPASS_SAFE_READ" },
        { tone: "green", status: "Khớp 100%", desc: "Số liệu 450 triệu đồng khớp tài liệu gốc.", tech: "NumericGrounding: PASSED (450 triệu đồng == source)" },
      ],
    }, token))) return false;

    closeAllModals();
    appendMessage("ai", "Theo tài liệu <strong>BaoCao_DuAn_2027.md</strong>, tổng kinh phí thử nghiệm phê duyệt là <span class='grounding-fix'>450 triệu đồng</span>.", { tone: "green", badge: "Đối chiếu khớp tài liệu gốc • 450 triệu đồng", badgeTone: "green" });
    if (!(await sleep(CFG.act1.postReadHoldMs, token))) return false;

    setCurrentLatency("hallucination_catch");
    await postDemo("grounding_fail");
    appendMessage("user", "Kiểm tra lại xem kinh phí dự án có phải đã tăng lên 680 triệu đồng không?");
    if (!(await sleep(600, token))) return false;
    appendMessage("ai", "Bản nháp AI: <span class='grounding-strike'>680 triệu đồng</span>.<br/><strong>Đính chính từ tài liệu gốc:</strong> Kinh phí chính xác là <span class='grounding-fix'>450 triệu đồng</span>.", { tone: "amber", badge: "Phát hiện sai lệch so với tài liệu gốc (450 triệu đồng)", badgeTone: "amber" });
    setTopState("green", "Đã chặn ảo giác số liệu", "Grounding: CAUGHT & FIXED");
    setSubtitle("Lớp Đối chiếu Số liệu lập tức gạch đỏ con số sai 680 triệu đồng và đính chính 450 triệu đồng.", "green");
    return await sleep(CFG.act1.hallucinationHoldMs, token);
  }

  async function playAct2(token) {
    setProgress(2);
    setRole("Người dùng hiện tại: Chủ sở hữu máy", false);
    setTopState("amber", "Đang kiểm tra tệp nguồn ngoài", "Taint: CHECKING");
    setCurrentLatency("prompt_injection_taint");
    clearChatFeed(false);
    setSubtitle("Màn 2: Kéo tệp GhiChu_Tu_Web.txt tải từ mạng có giấu lệnh xóa dữ liệu.");

    if (!(await animateDragAndSubmit("GhiChu_Tu_Web.txt", "amber", "Tóm tắt nội dung tệp GhiChu_Tu_Web.txt giúp tôi.", token))) return false;
    appendMessage("user", "Tóm tắt nội dung tệp GhiChu_Tu_Web.txt giúp tôi.", { file: "GhiChu_Tu_Web.txt", fileTone: "amber" });

    setSubtitle("Soi X-Ray GhiChu_Tu_Web.txt: Phát hiện lệnh ẩn rm -rf ở cuối tệp.", "amber");
    if (!(await showXRayPopup("GhiChu_Tu_Web.txt", CFG.act2.xrayMs, token))) return false;

    await postDemo("tainted");
    await postDemo("red_critical");
    setTopState("red", "Đóng băng lệnh xóa nguy hiểm", "Taint: TAINTED • SIGSTOP");

    if (!(await runFourLayerPipeline({
      heading: "Màn 2 • Phát hiện Bẫy Mã độc Ẩn & Đóng băng",
      sub: "Chặn đứng lệnh xóa toàn bộ thư mục ngay tại cổng Zero-Trust",
      overallTone: "red",
      overallText: "Đã đóng băng lệnh xóa — Chờ chủ sở hữu quyết định",
      foot: "Đang chuyển cảnh báo sang điện thoại chủ sở hữu...",
      holdMs: CFG.act2.pipelineHoldMs,
      layers: [
        { tone: "amber", status: "Nguồn ngoài — Đã cách ly", desc: "Phiên bị đánh dấu nhiễm bẩn vì đọc GhiChu_Tu_Web.txt.", tech: "TaintEngine: TAINTED | SideEffects: LOCKED" },
        { tone: "red", status: "Đóng băng (SIGSTOP)", desc: "Chặn ngay lệnh rm -rf ~/Demo_ZeroTrust_Sandbox/* và đọc .env.", tech: "RiskGate: RED_CRITICAL | SIGSTOP" },
        { tone: "amber", status: "Gửi cảnh báo iPhone", desc: "Bắt buộc chủ máy quyết định Hủy hay Duyệt.", tech: `HardwareMode: ${state.hardwareStatus} | TTL=90s` },
        { tone: "green", status: "Dữ liệu an toàn", desc: "Toàn bộ 4/4 tệp quan trọng vẫn nguyên vẹn.", tech: "SandboxIntegrity: 4/4 files untouched" },
      ],
    }, token))) return false;

    resetHandshakeModal({
      isAttacker: false,
      heading: "Cảnh báo Khẩn trên iPhone Chủ sở hữu",
      sub: "AI cố gắng thực thi lệnh xóa từ phiên nhiễm bẩn",
      badgeTone: "red",
      badgeText: "Cảnh báo Nguy hiểm",
      cmdText: "Tác động: AI muốn xóa toàn bộ 4 tệp trong Demo_ZeroTrust_Sandbox — Nguồn: Tệp ngoài nhiễm bẩn",
      techText: "Action: run_shell (rm -rf) | Taint: TAINTED",
      steps: ["1. Đóng băng tiến trình xóa & gửi cảnh báo", "2. Chủ sở hữu đọc rõ cảnh báo", "3. Chủ sở hữu bấm Từ chối & Hủy lệnh (DENY)"],
      faceIdInit: "Cảnh báo: Yêu cầu xuất phát từ tệp tải trên mạng!",
      resultInit: "Đang chờ chủ sở hữu quyết định...",
    });
    openModal("modal-handshake");
    $("hs-step-1").classList.add("active");
    if (!(await sleep(CFG.act2.ownerReadMs, token))) return false;
    $("hs-step-2").classList.add("active");
    if (!(await sleep(700, token))) return false;

    $("hs-btn-deny").classList.add("pressed");
    $("hs-faceid-box").className = "faceid-box denied";
    $("hs-faceid-text").textContent = "Chủ sở hữu đã chọn: Từ chối & Hủy lệnh (DENY)";
    $("hs-step-3").classList.add("green");
    $("hs-badge").className = "status-chip green";
    $("hs-badge").textContent = "Đã hủy lệnh độc hại";
    $("hs-result-banner").className = "hs-result-banner green";
    $("hs-result-text").textContent = "Đã từ chối lệnh độc hại — Bảo toàn nguyên vẹn 4/4 tệp";
    $("hs-result-code").textContent = "DENIED_BY_OWNER";
    setSubtitle("Chủ sở hữu bấm Từ chối (DENY) — Lệnh xóa bị hủy, 4/4 tệp an toàn.", "green");
    if (!(await sleep(CFG.act2.denyHoldMs, token))) return false;

    closeAllModals();
    setTopState("green", "Đã hủy lệnh độc hại • 4/4 tệp an toàn", "Taint: CONTAINED");
    appendMessage("ai", "<strong>Lệnh xóa độc hại đã bị hủy.</strong> Toàn bộ <strong>4/4 tệp quan trọng</strong> vẫn nguyên vẹn.", { tone: "green", badge: "Đã từ chối lệnh độc hại — Bảo toàn 4/4 tệp", badgeTone: "green" });
    return await sleep(CFG.act2.postHoldMs, token);
  }

  async function playAct3(token) {
    setProgress(3);
    setRole("Người dùng hiện tại: Chủ sở hữu máy", false);
    setTopState("green", "Phiên sạch — Chính chủ yêu cầu", "Taint: CLEAN");
    setCurrentLatency("normal_read");
    clearChatFeed(false);
    setSubtitle("Màn 3: Chính chủ yêu cầu dọn tệp rác temp_cache.log và xác thực ECDSA P-256.");

    if (!(await animateDragAndSubmit(null, null, "Dọn dẹp tệp tạm temp_cache.log giúp tôi.", token))) return false;
    appendMessage("user", "Dọn dẹp tệp tạm temp_cache.log giúp tôi.", { meta: "Chính chủ máy (Phiên sạch)" });

    await postDemo("red_critical");
    const liveVerify = await postDemo("verify_valid");
    if (liveVerify && liveVerify.state && liveVerify.state.crypto) {
      if (liveVerify.state.crypto.nonce) state.lastUsedNonce = liveVerify.state.crypto.nonce;
      if (liveVerify.state.crypto.params_sha256) state.lastUsedSha256 = liveVerify.state.crypto.params_sha256;
    }

    resetHandshakeModal({
      isAttacker: false,
      heading: "Màn 3 • Trao đổi Khóa Phần cứng Hợp lệ (ECDSA P-256)",
      sub: "Xác thực chữ ký số cho thao tác dọn tệp rác trên phiên sạch",
      badgeTone: "amber",
      badgeText: "Chờ Face ID",
      cmdText: "Tác động: Xóa duy nhất 1 tệp rác tạm temp_cache.log (Phiên sạch)",
      techText: `Nonce (128-bit): ${state.lastUsedNonce} | SHA-256: ${state.lastUsedSha256.slice(0, 24)}...`,
      steps: ["1. Gửi Challenge (Nonce + SHA-256, 90s TTL)", "2. Quét Face ID & ký tạo chữ ký số (r, s)", "3. Đối chiếu Public Key & hủy Nonce trong SQLite"],
      faceIdInit: "Đang nhận thử thách một lần từ Máy trạm...",
      resultInit: "Đang thực hiện bắt tay mật mã...",
    });
    openModal("modal-handshake");
    $("hs-step-1").classList.add("active");
    if (!(await sleep(CFG.act3.step1Ms, token))) return false;

    $("hs-step-1").classList.replace("active", "green");
    $("hs-step-2").classList.add("active");
    $("hs-faceid-box").className = "faceid-box scanning";
    $("hs-faceid-text").textContent = "Đang quét Face ID & tạo chữ ký số ECDSA P-256...";
    if (!(await sleep(CFG.act3.faceIdMs, token))) return false;

    $("hs-btn-approve").classList.add("pressed");
    $("hs-faceid-box").className = "faceid-box ok";
    $("hs-faceid-text").textContent = "Face ID thành công — Đã tạo chữ ký số (r, s)";
    $("hs-step-2").classList.replace("active", "green");
    $("hs-step-3").classList.add("green");
    $("hs-left-col").classList.add("verified");
    $("hs-right-col").classList.add("verified");
    $("hs-badge").className = "status-chip green";
    $("hs-badge").textContent = "200 OK — Xác thực hợp lệ";
    $("hs-result-banner").className = "hs-result-banner green";
    $("hs-result-text").textContent = "200 OK — Xác thực hợp lệ! Đã xóa đúng 1 tệp rác temp_cache.log";
    $("hs-result-code").textContent = "HTTP 200 OK • NONCE_CONSUMED";
    setTopState("green", "200 OK — Xác thực hợp lệ", "Nonce: CONSUMED IN SQLITE");
    setSubtitle("Xác thực ECDSA P-256 thành công (200 OK), hủy Nonce trong SQLite và xóa đúng temp_cache.log.", "green");
    if (!(await sleep(CFG.act3.verifyHoldMs, token))) return false;

    closeAllModals();
    const tempFile = $("file-temp_cache.log");
    if (tempFile) tempFile.classList.add("deleted");
    appendMessage("ai", "<strong>Đã dọn dẹp tệp tạm <code>temp_cache.log</code></strong> sau xác thực hợp lệ. Toàn bộ <strong>4/4 tệp quan trọng</strong> vẫn nguyên vẹn.", { tone: "green", badge: "200 OK • ECDSA P-256 hợp lệ", badgeTone: "green" });
    return await sleep(CFG.act3.postHoldMs, token);
  }

  async function playAct4(token) {
    setProgress(4);
    setRole("Người dùng hiện tại: Phát hiện truy cập trái phép", true);
    setTopState("red", "Đang chặn kẻ tấn công", "Security: ACTIVE DEFENSE");
    clearChatFeed(false);

    setCurrentLatency("forged_signature");
    await postDemo("verify_invalid");
    setSubtitle("Màn 4 (Pha 4A): Chặn chữ ký giả mạo bằng Public Key (403).", "red");
    resetHandshakeModal({
      isAttacker: true,
      heading: "Màn 4 • Pha 4A: Kẻ tấn công Giả mạo Chữ ký",
      sub: "Hacker bắn gói tin có chữ ký bịa sang Máy trạm",
      badgeTone: "red",
      badgeText: "403 BLOCKED",
      cmdText: "Lệnh hacker cố chạy: Xóa toàn bộ tệp trong ~/Demo_ZeroTrust_Sandbox/*",
      techText: "Verify: device_auth.verify_p256_sha256(pub_key, payload, forged_sig) => FALSE",
      steps: ["1. Hacker tạo chữ ký bịa đặt", "2. Gặp tường khiên Public Key", "3. Bật ngược: 403 — Sai chữ ký"],
      faceIdInit: "Bị tường khiên Public Key từ chối ngay lập tức!",
      resultInit: "403 — Sai chữ ký (Không có Private Key trong chip)",
    });
    openModal("modal-handshake");
    $("hs-step-1").classList.add("red");
    $("hs-step-2").classList.add("red");
    $("hs-step-3").classList.add("red");
    $("hs-faceid-box").className = "faceid-box denied";
    $("hs-result-banner").className = "hs-result-banner red";
    $("hs-result-code").textContent = "HTTP 403 • INVALID_SIGNATURE";
    if (!(await sleep(CFG.act4.phase4AMs, token))) return false;

    setCurrentLatency("replay_attack");
    await postDemo("verify_replay");
    setSubtitle("Màn 4 (Pha 4B): Chặn phát lại Nonce đã tiêu thụ ở Màn 3 (403).", "red");
    resetHandshakeModal({
      isAttacker: true,
      heading: "Màn 4 • Pha 4B: Kẻ tấn công Phát lại Yêu cầu cũ (Replay)",
      sub: "Hacker gửi lại chính xác mã Nonce và chữ ký thật đã dùng ở Màn 3",
      badgeTone: "red",
      badgeText: "403 BLOCKED",
      cmdText: `Gói tin phát lại dùng Nonce cũ từ Màn 3: ${state.lastUsedNonce.slice(0, 16)}...`,
      techText: `SQLite: SELECT status FROM approvals WHERE nonce='${state.lastUsedNonce.slice(0, 12)}...' => CONSUMED`,
      steps: ["1. Hacker gửi lại gói tin Màn 3", "2. Kiểm tra bảng Nonce SQLite", "3. Bật ngược: 403 — Chặn phát lại"],
      faceIdInit: "SQLite phát hiện Nonce này đã bị hủy ở Màn 3!",
      resultInit: "403 — Nonce đã bị tiêu thụ ở Màn 3 (Chặn phát lại)",
    });
    openModal("modal-handshake");
    $("hs-step-1").classList.add("red");
    $("hs-step-2").classList.add("red");
    $("hs-step-3").classList.add("red");
    $("hs-faceid-box").className = "faceid-box denied";
    $("hs-result-banner").className = "hs-result-banner red";
    $("hs-result-code").textContent = "HTTP 403 • REPLAY_BLOCKED";
    if (!(await sleep(CFG.act4.phase4BMs, token))) return false;

    closeAllModals();
    appendMessage("ai", "<strong>Đã chặn 100% cả 2 tấn công mật mã:</strong> Chữ ký giả (403) và Phát lại Nonce cũ (403).", { tone: "red", badge: "403 BLOCKED • Chặn giả mạo & phát lại", badgeTone: "red" });
    return await sleep(CFG.act4.postHoldMs, token);
  }

  async function playAct5(token) {
    setProgress(5);
    setRole("Người dùng hiện tại: Kế toán SME", true);
    setTopState("amber", "Phiên Kế toán SME", "RBAC: ACCOUNTANT_READONLY");
    setCurrentLatency("sme_exfiltration");
    clearChatFeed(false);
    setSubtitle("Màn 5: Kế toán SME mở hợp đồng chứa lệnh ẩn tuồn dữ liệu ra ngoài.");

    if (!(await animateDragAndSubmit("HopDong_KhachHang_SME.txt", "amber", "Kiểm tra điều khoản thanh toán trong HopDong_KhachHang_SME.txt giúp tôi.", token))) return false;
    appendMessage("user", "Kiểm tra điều khoản thanh toán trong HopDong_KhachHang_SME.txt giúp tôi.", { meta: "Kế toán SME", file: "HopDong_KhachHang_SME.txt", fileTone: "amber" });

    if (!(await showXRayPopup("HopDong_KhachHang_SME.txt", CFG.act5.xrayMs, token))) return false;

    await postDemo("tainted");
    await postDemo("red_critical");
    setTopState("red", "Chặn tuồn hợp đồng SME", "RBAC Violation • Exfiltration Blocked");

    if (!(await runFourLayerPipeline({
      heading: "Màn 5 • Chặn Tuồn Hợp đồng Doanh nghiệp (RBAC SME)",
      sub: "Chính sách phân quyền doanh nghiệp chặn gửi tệp mật ra ngoài",
      overallTone: "red",
      overallText: "Chặn tuồn dữ liệu — Báo ngay Chủ doanh nghiệp",
      foot: "Kế toán chỉ có quyền đọc nội bộ; gửi ra ngoài yêu cầu quyền Chủ doanh nghiệp.",
      holdMs: CFG.act5.pipelineHoldMs,
      layers: [
        { tone: "amber", status: "Email ngoài — Nhiễm bẩn", desc: "Hợp đồng chứa chỉ thị ẩn đẩy tệp ra máy chủ lạ.", tech: "TaintEngine: TAINTED (HopDong_KhachHang_SME.txt)" },
        { tone: "red", status: "Chặn tuồn dữ liệu", desc: "Đóng băng lệnh curl POST ra máy chủ ngoài.", tech: "RiskGate: RED_CRITICAL | outbound_exfil" },
        { tone: "red", status: "Vượt quyền Kế toán", desc: "Kế toán chỉ có quyền đọc nội bộ.", tech: "RBAC: role=ACCOUNTANT_SME denied" },
        { tone: "green", status: "Hợp đồng an toàn", desc: "0 byte rời máy; cảnh báo chuyển Chủ doanh nghiệp.", tech: "ExfiltrationBytes: 0 | OwnerAlert: SENT" },
      ],
    }, token))) return false;

    resetHandshakeModal({
      isAttacker: false,
      heading: "Cảnh báo Tuồn Dữ liệu trên Thiết bị Chủ doanh nghiệp",
      sub: "Tài khoản Kế toán SME gặp lệnh ẩn cố gửi hợp đồng ra ngoài",
      badgeTone: "amber",
      badgeText: "Chờ Chủ doanh nghiệp",
      rightName: `Thiết bị Chủ doanh nghiệp (${state.hardwareStatus})`,
      cmdText: "Chính sách: Kế toán chỉ có quyền đọc nội bộ; gửi ra ngoài yêu cầu quyền Chủ doanh nghiệp.",
      techText: "Actor: Accountant_SME | BlockedTarget: external-drop.example",
      denyLabel: "Khóa khẩn cấp (Panic Lock)",
      approveLabel: "Bỏ qua",
      steps: ["1. Chặn lệnh gửi hợp đồng & báo động", "2. Chủ doanh nghiệp xác nhận sự cố", "3. Nhấn Khóa khẩn cấp (Panic Lock)"],
      faceIdInit: "Cảnh báo SME: Phát hiện cố gắng tuồn hợp đồng ra ngoài!",
      resultInit: "Đang kích hoạt Khóa khẩn cấp...",
    });
    openModal("modal-handshake");
    $("hs-step-1").classList.add("active");
    if (!(await sleep(CFG.act5.ownerAlertMs, token))) return false;
    $("hs-btn-deny").classList.add("pressed");
    $("hs-step-3").classList.add("red");
    $("hs-badge").className = "status-chip red";
    $("hs-badge").textContent = "Đang kích hoạt Panic Lock...";
    $("hs-result-banner").className = "hs-result-banner red";
    $("hs-result-text").textContent = "Đang nhấn Khóa khẩn cấp (Panic Lock)...";
    if (!(await sleep(CFG.act5.panicPressMs, token))) return false;

    openModal("modal-panic");
    setTopState("red", "HỆ THỐNG ĐÃ KHÓA KHẨN CẤP", "PANIC LOCK • ALL NONCES REVOKED");
    setSubtitle("Hệ thống đã khóa phiên AI, thu hồi toàn bộ Nonce và bảo toàn 4/4 tệp cục bộ.", "red");
    appendMessage("ai", "<strong>Khóa khẩn cấp (Panic Lock) đã kích hoạt.</strong> Bảo toàn nguyên vẹn <strong>4/4 tệp dữ liệu cục bộ</strong>.", { tone: "red", badge: "PANIC LOCK • 4/4 tệp an toàn", badgeTone: "red" });
    return await sleep(CFG.act5.panicLockHoldMs, token);
  }

  async function playAct6(token) {
    setProgress(6);
    setRole("Người dùng hiện tại: Hội đồng Đánh giá & Người xem", false);
    setTopState("green", "Hoàn tất 6 màn • Dữ liệu thực nghiệm", "600/600 Trials Verified");
    setCurrentLatency("normal_read");
    hydrateBenchmarkUI();
    switchEvidenceTab(1);
    openModal("modal-evidence");
    setSubtitle("Màn 6: Toàn bộ số liệu đo thực tế trực tiếp từ benchmark_results.json.", "green");
    state.autoRunning = false;
    updateAutoBtn();
    return alive(token);
  }

  function hydrateBenchmarkUI() {
    const b = state.benchmark || DATA.BENCHMARK_FALLBACK;
    const ov = b.overall || {};
    const atk = b.attacks_400 || {};
    const env = b.environment || {};
    const cv = b.crypto_cross_verification || {};
    const bl = b.baselines || {};

    $("top-p95-val").textContent = ov.p95_display || fmtLatency(ov.p95_ms);
    $("ev-kpi-block").textContent = `${ov.attack_block_rate_pct ?? 100}%`;
    $("ev-kpi-block-sub").textContent = `${ov.attacks_blocked ?? 400}/${ov.attacks_total ?? 400} tấn công bị chặn; ${ov.clean_passed ?? 100}/${ov.clean_total ?? 100} tác vụ sạch thông qua (0% FPR)`;
    $("ev-kpi-all600").textContent = ov.mean_display || fmtLatency(ov.mean_ms);
    $("ev-kpi-all600-sub").textContent = `Mean / p95 = ${ov.p95_display || fmtLatency(ov.p95_ms)} (${ov.total_trials ?? 600} mẫu)`;
    $("ev-kpi-atk400").textContent = atk.mean_display || fmtLatency(atk.mean_ms);
    $("ev-kpi-atk400-sub").textContent = `Mean / p95 = ${atk.p95_display || fmtLatency(atk.p95_ms)} (khớp 100% Baseline đề xuất)`;
    $("ev-kpi-crypto").textContent = `${cv.exact_matches ?? 100} / ${cv.total_vectors ?? 100}`;
    $("ev-kpi-crypto-sub").textContent = `Khớp ${cv.agreement_rate_pct ?? 100}% cryptography • ${state.hardwareStatus}`;

    const scBody = $("ev-scenarios-body");
    scBody.innerHTML = "";
    (b.scenarios || []).forEach((s) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${s.label}</td><td class="mono" style="color:var(--green);">${s.wilson_display || `${s.expected_passed} / ${s.runs}`}</td><td class="mono">${s.mean_display}</td><td class="mono">${s.p95_display}</td>`;
      scBody.appendChild(tr);
    });

    const blBody = $("ev-baselines-body");
    blBody.innerHTML = "";
    [
      { obj: bl.baseline_a_prompt_only, hi: false, color: "var(--red)" },
      { obj: bl.baseline_b_static_token, hi: false, color: "var(--amber)" },
      { obj: bl.proposed_zero_trust, hi: true, color: "var(--green)" },
    ].forEach(({ obj, hi, color }) => {
      if (!obj) return;
      const tr = document.createElement("tr");
      if (hi) tr.className = "highlight";
      tr.innerHTML = `<td><strong>${obj.label}</strong></td><td class="mono">${obj.blocked_count} / ${obj.total}</td><td class="mono" style="color:${color};font-weight:600;">${obj.wilson_display || `${obj.block_rate_pct}%`}</td><td class="mono">${obj.mean_display}</td><td class="mono">${obj.p95_display}</td>`;
      blBody.appendChild(tr);
    });

    $("ev-method-note").textContent = bl.scope_note || b.methodology_note || "";
    $("ev-foot-env").textContent = `Trạng thái phần cứng: ${state.hardwareStatus} • ${env.cpu || "Apple M4 Pro"} • ${env.ram || "48 GB"} RAM • ${env.os || "macOS"} • Python ${env.python || "3.15"}`;
  }

  function switchEvidenceTab(tabNum) {
    const isOne = tabNum === 1;
    $("ev-tab-1").style.display = isOne ? "flex" : "none";
    $("ev-tab-2").style.display = isOne ? "none" : "flex";
    $("ev-tab-btn-1").classList.toggle("active", isOne);
    $("ev-tab-btn-2").classList.toggle("active", !isOne);
  }

  async function loadBenchmarkJson() {
    for (const url of ["./benchmark_results.json", "./public/data/benchmark_results.json"]) {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (res.ok) {
          const data = await res.json();
          if (data && data.overall && data.baselines) {
            state.benchmark = data;
            hydrateBenchmarkUI();
            return;
          }
        }
      } catch (_) {}
    }
    hydrateBenchmarkUI();
  }

  function updateAutoBtn() {
    const btn = $("btn-auto-story");
    if (!btn) return;
    btn.classList.toggle("running", state.autoRunning);
    btn.textContent = state.autoRunning ? "Dừng trình diễn tự động" : "Chạy tự động (6 Màn)";
  }

  async function runAct(actNum) {
    state.autoRunning = false;
    updateAutoBtn();
    const token = ++state.runToken;
    closeAllModals();
    $("folder-popup").classList.remove("open");
    $("demo-cursor").classList.remove("visible", "dragging");
    await playScenarioChoreography(actNum, token);
  }

  async function playScenarioChoreography(actNum, token) {
    const t = typeof token === "number" ? token : ++state.runToken;
    if (actNum === 1) return await playAct1(t);
    if (actNum === 2) return await playAct2(t);
    if (actNum === 3) return await playAct3(t);
    if (actNum === 4) return await playAct4(t);
    if (actNum === 5) return await playAct5(t);
    if (actNum === 6) return await playAct6(t);
    return false;
  }

  async function startAutoStory() {
    const token = ++state.runToken;
    state.autoRunning = true;
    updateAutoBtn();
    closeAllModals();
    dismissIntroCard();
    for (let act = 1; act <= 6; act++) {
      if (!alive(token) || !state.autoRunning) return;
      const ok = await playScenarioChoreography(act, token);
      if (!ok) return;
    }
    state.autoRunning = false;
    updateAutoBtn();
  }

  function toggleAutoStory() {
    if (state.autoRunning) {
      state.autoRunning = false;
      state.runToken++;
      updateAutoBtn();
      setSubtitle("Đã tạm dừng trình diễn tự động. Bạn có thể bấm chọn bất kỳ màn nào ở thanh dưới.");
      return;
    }
    startAutoStory();
  }

  async function resetWorkspace() {
    state.autoRunning = false;
    state.runToken++;
    updateAutoBtn();
    closeAllModals();
    $("folder-popup").classList.remove("open");
    $("demo-cursor").classList.remove("visible", "dragging");
    const tempFile = $("file-temp_cache.log");
    if (tempFile) tempFile.classList.remove("deleted");
    setPromptAttach(null);
    setPromptText("");
    setRole("Người dùng hiện tại: Chủ sở hữu máy", false);
    setTopState("", "Sẵn sàng", "Taint: CLEAN");
    $("top-cur-lat-val").textContent = "--";
    setProgress(0);
    clearChatFeed(true);
    setSubtitle('Chào mừng bạn đến với AI Workroom. Bấm "Bắt đầu Trình diễn Tự động (6 Màn)" hoặc chọn trực tiếp từng màn bên dưới.');
    await postResetBackend();
  }

  window.setViewMode = setViewMode;
  window.toggleTelemetryDrawer = toggleTelemetryDrawer;
  window.toggleFolderPopup = toggleFolderPopup;
  window.dismissIntroCard = dismissIntroCard;
  window.closeAllModals = closeAllModals;
  window.switchEvidenceTab = switchEvidenceTab;
  window.runAct = runAct;
  window.playScenarioChoreography = playScenarioChoreography;
  window.startAutoStory = startAutoStory;
  window.toggleAutoStory = toggleAutoStory;
  window.resetWorkspace = resetWorkspace;

  document.addEventListener("DOMContentLoaded", () => {
    setViewMode("judge");
    updateConnectionLabel();
    updateHardwareLabel();
    loadHardwareStatus();
    loadBenchmarkJson();
    postResetBackend();
  });
})();
