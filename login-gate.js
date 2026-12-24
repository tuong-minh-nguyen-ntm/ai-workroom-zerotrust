(() => {
  if (document.getElementById('wrLoginGate')) return;

  const style = document.createElement('style');
  style.textContent = `
    #wrLoginGate {
      position: fixed; inset: 0; z-index: 10050; display: none;
      background: #050507; color: #f4f2ee; overflow: hidden;
      font-family: var(--sans, 'Plus Jakarta Sans', -apple-system, sans-serif);
      -webkit-font-smoothing: antialiased;
    }
    #wrLoginGate.open { display: block; opacity: 1; }
    @keyframes wrGateFade { from { opacity: 0; } to { opacity: 1; } }
    #wrGateStars { position: absolute; inset: 0; width: 100%; height: 100%; z-index: 0; pointer-events: none; }
    .wr-gate-vig {
      position: absolute; inset: 0; z-index: 1; pointer-events: none;
      background: radial-gradient(ellipse 68% 58% at 50% 50%, rgba(18,16,22,.16) 0%, rgba(5,5,7,.74) 68%, #040406 100%);
    }
    .wr-gate-hud {
      position: absolute; z-index: 5; font: 500 10px/1.5 var(--mono, monospace);
      letter-spacing: .16em; color: rgba(244,242,238,.36); text-transform: uppercase; pointer-events: none;
    }
    .wr-gate-hud strong { color: rgba(244,242,238,.72); font-weight: 600; display: block; letter-spacing: .2em; }
    .wr-gate-tl { top: 24px; left: 28px; }
    .wr-gate-br { bottom: 24px; right: 28px; text-align: right; }
    .wr-gate-close {
      position: absolute; top: 22px; right: 26px; z-index: 15;
      border: 1px solid rgba(255,255,255,.18); background: rgba(255,255,255,.04); color: rgba(244,242,238,.78);
      padding: 6px 12px; font: 600 10px var(--mono, monospace); letter-spacing: .14em; text-transform: uppercase;
      cursor: pointer; transition: background .18s, color .18s, border-color .18s;
    }
    .wr-gate-close:hover { background: rgba(255,255,255,.14); color: #fff; border-color: rgba(255,255,255,.4); }
    .wr-gate-line {
      position: absolute; bottom: 28px; left: 50%; transform: translateX(-50%); z-index: 5;
      width: min(300px, 44vw); height: 1px; background: rgba(255,255,255,.14); overflow: hidden;
    }
    .wr-gate-line i { display: block; height: 100%; width: 25%; background: #f4f2ee; transition: width .55s cubic-bezier(.16,1,.3,1); }
    .wr-gate-stage { position: absolute; inset: 0; z-index: 10; display: grid; place-items: center; padding: 24px; }
    .wr-gate-scene {
      position: absolute; display: flex; flex-direction: column; align-items: center; text-align: center;
      width: min(440px, 92vw); opacity: 0; pointer-events: none;
      transform: translateY(14px) scale(.985);
      transition: opacity .5s cubic-bezier(.16,1,.3,1), transform .6s cubic-bezier(.16,1,.3,1);
    }
    .wr-gate-scene.active { opacity: 1; visibility: visible; pointer-events: auto; transform: none; }
    .wr-gate-scene:not(.active), .wr-gate-scene:not(.active) * { visibility: hidden; pointer-events: none !important; }
    .wr-gate-mark { width: 42px; height: 42px; margin-bottom: 14px; }
    .wr-gate-word {
      font: 600 13px var(--heading, 'Space Grotesk', sans-serif);
      letter-spacing: .42em; text-transform: uppercase; color: #f4f2ee; padding-left: .42em;
    }
    .wr-gate-sub { margin-top: 8px; font: 500 9.5px var(--mono, monospace); letter-spacing: .24em; color: rgba(244,242,238,.36); text-transform: uppercase; }
    .wr-gate-title {
      font: 600 clamp(22px, 3vw, 28px) var(--heading, 'Space Grotesk', sans-serif);
      letter-spacing: .24em; text-transform: uppercase; color: #f4f2ee; padding-left: .24em; margin: 0;
    }
    .wr-gate-desc { margin: 10px 0 0; font: 400 11px var(--mono, monospace); letter-spacing: .16em; color: rgba(244,242,238,.6); text-transform: uppercase; }
    .wr-gate-ghost {
      margin-top: 28px; padding: 12px 26px; background: rgba(255,255,255,.02);
      border: 1px solid rgba(255,255,255,.28); color: #f4f2ee;
      font: 600 11px var(--mono, monospace); letter-spacing: .2em; text-transform: uppercase;
      cursor: pointer; transition: background .2s, color .2s, border-color .2s, transform .2s;
    }
    .wr-gate-ghost:hover { background: #f4f2ee; color: #050507; border-color: #f4f2ee; transform: translateY(-1px); }
    .wr-gate-form { width: min(340px, 100%); margin-top: 26px; display: grid; gap: 12px; text-align: left; }
    .wr-gate-field label {
      display: block; font: 500 9.5px var(--mono, monospace); letter-spacing: .18em;
      color: rgba(244,242,238,.42); text-transform: uppercase; margin-bottom: 6px;
    }
    .wr-gate-pw-wrap { position: relative; display: flex; align-items: center; }
    .wr-gate-field input {
      width: 100%; padding: 11px 42px 11px 12px; background: rgba(255,255,255,.04);
      border: 1px solid rgba(255,255,255,.18); color: #f4f2ee; caret-color: #f4f2ee;
      font: 400 13.5px -apple-system, BlinkMacSystemFont, var(--sans, 'Plus Jakarta Sans', sans-serif);
      outline: none; pointer-events: auto; user-select: text; -webkit-user-select: text;
      transition: border-color .2s, background .2s;
    }
    .wr-gate-field input:focus { border-color: rgba(255,255,255,.62); background: rgba(255,255,255,.08); }
    .wr-gate-eye {
      position: absolute; right: 8px; top: 50%; transform: translateY(-50%);
      border: 0; background: transparent; color: rgba(244,242,238,.55); cursor: pointer;
      font: 500 10px var(--mono, monospace); letter-spacing: .06em; padding: 4px 6px;
    }
    .wr-gate-eye:hover { color: #fff; }
    .wr-gate-err { font: 500 11.5px var(--sans, sans-serif); color: #ff6b6b; text-align: center; min-height: 16px; }
    .wr-gate-solid {
      width: 100%; padding: 12px 18px; background: #f4f2ee; color: #060608; border: 1px solid #f4f2ee;
      font: 700 11px var(--mono, monospace); letter-spacing: .2em; text-transform: uppercase;
      cursor: pointer; transition: opacity .2s, transform .18s;
      position: relative; z-index: 25; pointer-events: auto;
    }
    .wr-gate-solid:hover { opacity: .92; transform: translateY(-1px); }
    .wr-gate-solid:disabled { opacity: .6; cursor: wait; }
    .wr-gate-logout {
      margin-top: 4px; width: 100%; padding: 9px 14px; background: transparent;
      border: 1px solid rgba(255,107,107,.35); color: #ff9b93;
      font: 600 10.5px var(--mono, monospace); letter-spacing: .16em; text-transform: uppercase;
      cursor: pointer; transition: background .18s, color .18s;
    }
    .wr-gate-logout:hover { background: rgba(255,107,107,.16); color: #fff; }
    .wr-gate-kicker {
      font: 500 11px var(--mono, monospace); letter-spacing: .34em; color: rgba(244,242,238,.62);
      text-transform: uppercase; padding-left: .34em; margin-bottom: 14px;
    }
    .wr-gate-pill {
      display: inline-block; padding: 10px 28px; background: #f4f2ee; color: #050507;
      font: 700 clamp(18px, 2.8vw, 24px) var(--heading, 'Space Grotesk', sans-serif);
      letter-spacing: .28em; text-transform: uppercase; padding-left: calc(28px + .28em);
    }
    .wr-gate-meta {
      margin-top: 22px; font: 500 10px var(--mono, monospace); letter-spacing: .18em;
      color: rgba(244,242,238,.45); text-transform: uppercase;
    }
  `;
  document.head.appendChild(style);

  const gate = document.createElement('div');
  gate.id = 'wrLoginGate';
  gate.setAttribute('role', 'dialog');
  gate.setAttribute('aria-modal', 'true');
  gate.setAttribute('aria-label', 'AI Workroom Sign In');
  gate.innerHTML = `
    <canvas id="wrGateStars" aria-hidden="true"></canvas>
    <div class="wr-gate-vig" aria-hidden="true"></div>
    <div class="wr-gate-hud wr-gate-tl"><strong>AI WORKROOM</strong></div>
    <button type="button" class="wr-gate-close" id="wrGateClose" title="Close">ESC</button>
    <div class="wr-gate-hud wr-gate-br" id="wrGateStep">STAGE 01 / 04</div>
    <div class="wr-gate-line"><i id="wrGateBar"></i></div>

    <div class="wr-gate-stage">
      <section class="wr-gate-scene active" data-scene="1">
        <svg class="wr-gate-mark" viewBox="0 0 48 48" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="wrAgGrad" x1="8" y1="40" x2="40" y2="8" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#3b82f6"/>
              <stop offset="50%" stop-color="#b6e878"/>
              <stop offset="100%" stop-color="#f59e0b"/>
            </linearGradient>
          </defs>
          <path d="M12 36L24 10L36 36" stroke="url(#wrAgGrad)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="24" cy="28" r="2.6" fill="#f4f2ee"/>
        </svg>
        <div class="wr-gate-word">AI Workroom</div>
        <div class="wr-gate-sub">Initializing Session…</div>
      </section>

      <section class="wr-gate-scene" data-scene="2">
        <h1 class="wr-gate-title">Access Required</h1>
        <p class="wr-gate-desc">Sign in to continue</p>
        <button type="button" class="wr-gate-ghost" id="wrGateEnter">Enter / Sign In</button>
      </section>

      <section class="wr-gate-scene" data-scene="3">
        <h1 class="wr-gate-title">Identity Verification</h1>
        <p class="wr-gate-desc">Enter your credentials</p>
        <form class="wr-gate-form" id="wrGateForm" autocomplete="off">
          <div class="wr-gate-field">
            <label for="wrGateUser">Username</label>
            <input id="wrGateUser" placeholder="Enter username" autocomplete="username" required>
          </div>
          <div class="wr-gate-field">
            <label for="wrGatePass">Password</label>
            <div class="wr-gate-pw-wrap">
              <input id="wrGatePass" type="password" placeholder="Enter password" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" required>
              <button type="button" class="wr-gate-eye" id="wrGateEye" aria-label="Show password">SHOW</button>
            </div>
          </div>
          <div class="wr-gate-err" id="wrGateErr"></div>
          <button type="submit" class="wr-gate-solid" id="wrGateSubmit">Sign In</button>
          <button type="button" class="wr-gate-logout" id="wrGateLogout">Sign Out Current Session</button>
        </form>
      </section>

      <section class="wr-gate-scene" data-scene="4">
        <div class="wr-gate-kicker">Welcome To</div>
        <div class="wr-gate-pill">AI Workroom</div>
        <svg class="wr-gate-mark" style="margin-top:22px;margin-bottom:0" viewBox="0 0 48 48" fill="none" aria-hidden="true">
          <path d="M12 36L24 10L36 36" stroke="url(#wrAgGrad)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="24" cy="28" r="2.6" fill="#f4f2ee"/>
        </svg>
        <div class="wr-gate-meta" id="wrGateWelcomeMeta">ACCESS GRANTED</div>
      </section>
    </div>
  `;
  document.body.appendChild(gate);

  // Demand-driven starfield (0% CPU while closed)
  const cv = gate.querySelector('#wrGateStars');
  const ctx = cv.getContext('2d');
  let rafId = 0, W = 0, H = 0, stars = [];
  function resizeStars() {
    W = cv.width = window.innerWidth * devicePixelRatio;
    H = cv.height = window.innerHeight * devicePixelRatio;
    stars = Array.from({ length: 130 }, () => ({
      x: Math.random() * W,
      y: Math.random() * H,
      r: (Math.random() * 1.4 + 0.35) * devicePixelRatio,
      a: Math.random() * 0.55 + 0.15,
      s: (Math.random() * 0.14 + 0.03) * devicePixelRatio,
    }));
  }
  function drawStars() {
    if (!gate.classList.contains('open')) { rafId = 0; return; }
    ctx.clearRect(0, 0, W, H);
    for (const st of stars) {
      st.y -= st.s;
      if (st.y < 0) { st.y = H; st.x = Math.random() * W; }
      ctx.fillStyle = `rgba(244,242,238,${st.a})`;
      ctx.beginPath();
      ctx.arc(st.x, st.y, st.r, 0, Math.PI * 2);
      ctx.fill();
    }
    rafId = requestAnimationFrame(drawStars);
  }
  window.addEventListener('resize', () => { if (gate.classList.contains('open')) resizeStars(); });

  let introTimer = null;
  let isMandatory = false;
  function goScene(step) {
    clearTimeout(introTimer);
    gate.querySelectorAll('.wr-gate-scene').forEach(el => {
      el.classList.toggle('active', Number(el.dataset.scene) === step);
    });
    gate.querySelector('#wrGateStep').textContent = `STAGE 0${step} / 04`;
    gate.querySelector('#wrGateBar').style.width = `${step * 25}%`;
    if (step === 1) introTimer = setTimeout(() => goScene(2), 1100);
    if (step === 3) setTimeout(() => gate.querySelector('#wrGateUser')?.focus(), 120);
  }

  function closeGate() {
    if (isMandatory) return;
    clearTimeout(introTimer);
    gate.classList.remove('open');
    document.documentElement.classList.remove('wr-auth-pending');
  }

  window.openWorkroomLoginGate = function (startStep = 1, mandatory = false) {
    isMandatory = !!mandatory;
    gate.querySelector('#wrGateClose').style.display = isMandatory ? 'none' : '';
    gate.querySelector('#wrGateLogout').style.display = isMandatory ? 'none' : '';
    gate.querySelector('#wrGateErr').textContent = '';
    gate.classList.add('open');
    resizeStars();
    if (!rafId) rafId = requestAnimationFrame(drawStars);
    goScene(startStep);
  };

  gate.querySelector('#wrGateClose').onclick = closeGate;
  gate.querySelector('#wrGateEnter').onclick = () => goScene(3);
  gate.querySelector('#wrGateEye').onclick = (e) => {
    const inp = gate.querySelector('#wrGatePass');
    const showing = inp.type === 'text';
    inp.type = showing ? 'password' : 'text';
    e.currentTarget.textContent = showing ? 'SHOW' : 'HIDE';
    inp.focus();
  };
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && gate.classList.contains('open') && !isMandatory) closeGate();
  });

  // Persistent login for regular accounts (username+password); session-only for One-Time Codes (OTP)
  const hasPersistent = (() => {
    try { return localStorage.getItem('wr:persistentSession') === '1'; } catch { return false; }
  })();
  const hasTabSession = (() => {
    try { return sessionStorage.getItem('wr:sessionActive') === '1'; } catch { return false; }
  })();
  if (!hasPersistent && !hasTabSession) {
    window.openWorkroomLoginGate(1, true);
    fetch('/api/v1/team/logout', { method: 'POST' }).catch(() => {});
  } else {
    fetch('/api/v1/team/me', { cache: 'no-store' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        const hasRealSession = Boolean(d && d.authenticated && d.user && d.user.zone === 'team_session');
        if (!hasRealSession) {
          try {
            localStorage.removeItem('wr:persistentSession');
            sessionStorage.removeItem('wr:sessionActive');
          } catch {}
          window.openWorkroomLoginGate(1, true);
        } else {
          document.documentElement.classList.remove('wr-auth-pending');
        }
      })
      .catch(() => {
        window.openWorkroomLoginGate(1, true);
      });
  }

  gate.querySelector('#wrGateLogout').onclick = async () => {
    await fetch('/api/v1/team/logout', { method: 'POST' }).catch(() => {});
    try {
      localStorage.removeItem('wr:persistentSession');
      sessionStorage.removeItem('wr:sessionActive');
      ['agentos:recent', 'agentos:history', 'agentos:runs', 'agentos:tasks'].forEach(k => localStorage.removeItem(k));
    } catch {}
    window.location.reload();
  };

  // Add inline One-Time Code (OTP) login inside the login form (no window.prompt — works in Tauri WebView)
  const formEl = gate.querySelector('#wrGateForm');
  if (formEl && !gate.querySelector('#wrGateOtpBtn')) {
    const otpBtn = document.createElement('button');
    otpBtn.type = 'button';
    otpBtn.id = 'wrGateOtpBtn';
    otpBtn.className = 'wr-gate-ghost';
    otpBtn.style.marginTop = '8px';
    otpBtn.style.width = '100%';
    otpBtn.textContent = 'Sign In with One-Time Code';

    const otpRow = document.createElement('div');
    otpRow.id = 'wrGateOtpRow';
    otpRow.style.cssText = 'display:none;margin-top:8px;gap:6px;align-items:center;';
    otpRow.innerHTML = `
      <input id="wrGateOtpInput" type="text" placeholder="WR-A1B2C3" autocomplete="one-time-code"
        style="flex:1;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.18);border-radius:10px;padding:9px 12px;color:#fff;font-size:13px;letter-spacing:.08em;text-transform:uppercase;outline:none" />
      <button type="button" id="wrGateOtpSubmit" class="wr-gate-btn" style="padding:9px 14px;font-size:12px;white-space:nowrap">Verify</button>
    `;

    otpBtn.onclick = () => {
      const visible = otpRow.style.display === 'flex';
      otpRow.style.display = visible ? 'none' : 'flex';
      if (!visible) {
        const inp = otpRow.querySelector('#wrGateOtpInput');
        if (inp) setTimeout(() => inp.focus(), 40);
      }
    };

    const submitOtp = async () => {
      const inp = otpRow.querySelector('#wrGateOtpInput');
      const code = (inp ? inp.value : '').trim();
      const errEl = gate.querySelector('#wrGateErr');
      if (!code) {
        errEl.textContent = 'Please enter your one-time code (e.g. WR-A1B2C3).';
        return;
      }
      errEl.textContent = '';
      try {
        const r = await fetch('/api/v1/team/otp/login', {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ code }),
        });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) {
          errEl.textContent = d.detail || d.error || 'Invalid or expired one-time code.';
          return;
        }
        try { sessionStorage.setItem('wr:sessionActive', '1'); } catch {}
        gate.querySelector('#wrGateWelcomeMeta').textContent = `${(d.user?.display_name || d.user?.username || 'USER').toUpperCase()} · OTP VERIFIED`;
        goScene(4);
        setTimeout(() => window.location.reload(), 1000);
      } catch (err) {
        errEl.textContent = err.message || 'Connection error.';
      }
    };

    otpRow.querySelector('#wrGateOtpSubmit').onclick = submitOtp;
    otpRow.querySelector('#wrGateOtpInput').addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') { ev.preventDefault(); submitOtp(); }
    });

    formEl.appendChild(otpBtn);
    formEl.appendChild(otpRow);
  }

  // Ensure Sign In button always triggers reliably
  const submitBtn = gate.querySelector('#wrGateSubmit');
  if (submitBtn) {
    submitBtn.style.pointerEvents = 'auto';
    submitBtn.onclick = (ev) => {
      if (submitBtn.type !== 'submit') {
        ev.preventDefault();
        gate.querySelector('#wrGateForm')?.requestSubmit?.();
      }
    };
  }
  gate.querySelector('#wrGateForm').onsubmit = async e => {
    e.preventDefault();
    const errEl = gate.querySelector('#wrGateErr');
    const btn = gate.querySelector('#wrGateSubmit');
    errEl.textContent = '';
    btn.disabled = true;
    btn.textContent = 'Verifying…';
    const username = gate.querySelector('#wrGateUser').value.trim();
    const password = gate.querySelector('#wrGatePass').value;
    try {
      const r = await fetch('/api/v1/team/login', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ username, password }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        errEl.textContent = d.error || d.detail || 'Invalid username or password.';
        return;
      }
      try {
        localStorage.setItem('wr:persistentSession', '1');
        sessionStorage.setItem('wr:sessionActive', '1');
        ['agentos:recent', 'agentos:history', 'agentos:runs', 'agentos:tasks'].forEach(k => localStorage.removeItem(k));
      } catch {}
      const userObj = d.user || {};
      gate.querySelector('#wrGateWelcomeMeta').textContent =
        `${(userObj.display_name || username).toUpperCase()} · ACCESS GRANTED`;
      gate.querySelector('#wrGatePass').value = '';
      goScene(4);
      setTimeout(() => window.location.reload(), 1250);
    } catch (err) {
      errEl.textContent = err.message || 'Connection error.';
    } finally {
      btn.disabled = false;
      btn.textContent = 'Sign In';
    }
  };
})();
