/* Liquid Spring Goo Menu for AI Workroom Web Prompt Bar (`+` button)
   Faithfully implements the DesignBookmark Goo Menu SVG metaball filter + 4-substep spring physics,
   rubber-band drag, velocity squash-and-stretch, and pill toast morph. */
(() => {
  const addBtn = document.getElementById('addAttachment');
  const fileInput = document.getElementById('fileInput');
  const commandInput = document.getElementById('commandInput');
  const voiceButton = document.getElementById('voiceButton');
  if (!addBtn || !fileInput) return;

  // Inject SVG goo filter once
  if (!document.getElementById('workroomGooSvg')) {
    const svgWrap = document.createElement('div');
    svgWrap.id = 'workroomGooSvg';
    svgWrap.innerHTML = `<svg width="0" height="0" style="position:absolute;pointer-events:none" aria-hidden="true">
      <filter id="workroomGooFilter" x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur id="workroomGooBlur" in="SourceGraphic" stdDeviation="9" result="b"/>
        <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -10" result="g"/>
        <feComposite in="SourceGraphic" in2="g" operator="atop"/>
      </filter>
    </svg>`;
    document.body.appendChild(svgWrap);
  }

  // Inject dedicated styles scoped to .wr-goo-*
  const style = document.createElement('style');
  style.textContent = `
    .wr-goo-anchor { position: relative; width: 36px; height: 36px; flex: none; z-index: 24; }
    .wr-goo-stage { position: absolute; left: 18px; top: 18px; width: 0; height: 0; }
    .wr-goo-layer, .wr-goo-ui { position: absolute; left: -180px; top: -190px; width: 360px; height: 260px; pointer-events: none; }
    .wr-goo-layer { filter: url(#workroomGooFilter); }
    .wr-goo-blob { position: absolute; left: 0; top: 0; border-radius: 999px; background: #1e1a16; will-change: transform; }
    .wr-goo-btn {
      position: absolute; left: 0; top: 0; border: 1px solid #322c26; background: transparent; color: #cac2b7;
      display: grid; place-items: center; border-radius: 999px; cursor: pointer;
      pointer-events: auto; outline: none; touch-action: none; padding: 0;
      box-shadow: 0 2px 5px rgba(0,0,0,.3);
      transition: border-color .18s, color .18s, border-radius .24s;
    }
    .wr-goo-btn:hover { border-color: #5c7640; color: #fff; }
    .wr-goo-btn:focus-visible { outline: 2px solid var(--green, #b6e878); outline-offset: 2px; }
    .wr-goo-bub { width: 40px; height: 40px; }
    .wr-goo-bub svg { width: 17px; height: 17px; display: block; }
    .wr-goo-main { height: 36px; border-radius: 11px; overflow: hidden; }
    .wr-goo-main.toasting { border-radius: 999px; border-color: #4d6535; }
    .wr-goo-plus { position: absolute; left: 50%; top: 50%; width: 17px; height: 17px; margin: -8.5px 0 0 -8.5px; display: grid; place-items: center; transition: opacity .2s; }
    .wr-goo-plus svg { width: 17px; height: 17px; display: block; }
    .wr-goo-main.toasting .wr-goo-plus { opacity: 0; }
    .wr-goo-toast {
      display: flex; align-items: center; gap: 6px; white-space: nowrap;
      font: 500 12px var(--sans, Inter, sans-serif); letter-spacing: -.01em; line-height: 1;
      color: #f5f0e8; opacity: 0; filter: blur(4px); transform: translateY(5px);
      transition: opacity .15s, filter .15s, transform .2s;
    }
    .wr-goo-toast svg { width: 15px; height: 15px; flex: none; color: var(--green, #b6e878); }
    .wr-goo-main.toasting .wr-goo-toast {
      opacity: 1; filter: none; transform: none;
      transition: opacity .32s .08s, filter .32s .08s, transform .46s cubic-bezier(.16,1,.3,1) .08s;
    }
    .wr-goo-tip {
      position: absolute; left: 50%; bottom: calc(100% + 9px); transform: translate(-50%, 4px) scale(.9);
      background: #1b1815; color: #f5f0e8; border: 1px solid rgba(255,255,255,.12);
      font: 500 11px var(--sans, Inter, sans-serif); padding: 4px 9px; border-radius: 999px;
      white-space: nowrap; pointer-events: none; opacity: 0;
      transition: opacity .15s, transform .25s cubic-bezier(.34,1.56,.64,1);
    }
    .wr-goo-btn.hover .wr-goo-tip { opacity: 1; transform: translate(-50%, 0) scale(1); }
  `;
  document.head.appendChild(style);

  // Hidden photo-only file input so "Photo" opens image picker and feeds existing attachment pipeline
  const photoInput = document.createElement('input');
  photoInput.type = 'file';
  photoInput.accept = 'image/*';
  photoInput.multiple = true;
  photoInput.hidden = true;
  fileInput.after(photoInput);
  photoInput.addEventListener('change', () => {
    if (!photoInput.files || !photoInput.files.length) return;
    const dt = new DataTransfer();
    [...photoInput.files].forEach(f => dt.items.add(f));
    fileInput.files = dt.files;
    fileInput.dispatchEvent(new Event('change', { bubbles: true }));
    photoInput.value = '';
  });

  // Replace the original + button completely with the Goo Menu anchor
  const anchor = document.createElement('div');
  anchor.className = 'wr-goo-anchor';
  addBtn.parentNode.insertBefore(anchor, addBtn);
  addBtn.remove();

  const stage = document.createElement('div');
  stage.className = 'wr-goo-stage';
  const layer = document.createElement('div');
  layer.className = 'wr-goo-layer';
  const ui = document.createElement('div');
  ui.className = 'wr-goo-ui';
  stage.append(layer, ui);
  anchor.appendChild(stage);

  // Mini spring engine (same math as Goo Menu)
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const S = (x, k = 400, c = 30) => ({ x, v: 0, t: x, k, c });
  const tune = (s, k, c) => { s.k = k; s.c = reduce ? 2 * Math.sqrt(k) : c; };
  const step = (s, dt) => { const a = -s.k * (s.x - s.t) - s.c * s.v; s.v += a * dt; s.x += s.v * dt; };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const svg = (p, sw = 1.9) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;

  const timers = [];
  const after = (sec, fn) => { const t = { t: sec, fn }; timers.push(t); return t; };
  const cancel = t => { const i = timers.indexOf(t); if (i > -1) timers.splice(i, 1); };

  const T = {
    out: [230, 15],
    in: [520, 34],
    release: [300, 12],
    toast: [260, 17],
    radius: 98,
    stagger: 0.045,
    toastSec: 2.1,
  };

  const OX = 180, OY = 190, BS = 40, MS = 36;
  const ACTIONS = [
    [
      'File',
      '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
      'File picker',
      () => fileInput.click(),
    ],
    [
      'Photo',
      '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="m20 15-4.5-4.5L6 19"/>',
      'Photo picker',
      () => photoInput.click(),
    ],
    [
      'Voice',
      '<rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v2.5"/>',
      'Voice toggled',
      () => voiceButton?.click(),
    ],
    [
      'Skills /',
      '<path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/>',
      'Skills ready',
      () => {
        if (!commandInput) return;
        commandInput.focus();
        if (!commandInput.value.startsWith('/')) {
          commandInput.value = '/' + commandInput.value;
        }
        commandInput.dispatchEvent(new Event('input', { bubbles: true }));
      },
    ],
  ];

  // Fan to the LEFT & UP-LEFT outside the prompt bar so nothing covers "Message Agentic OS" or buttons
  const home = [-178, -152, -126, -100].map(d => {
    const a = (d * Math.PI) / 180;
    return { x: Math.cos(a) * T.radius, y: Math.sin(a) * T.radius };
  });

  const mainBlob = document.createElement('div');
  mainBlob.className = 'wr-goo-blob';
  mainBlob.style.height = MS + 'px';
  mainBlob.style.borderRadius = '11px';

  const mainBtn = document.createElement('button');
  mainBtn.type = 'button';
  mainBtn.className = 'wr-goo-btn wr-goo-main';
  mainBtn.setAttribute('aria-label', 'Open quick actions');
  mainBtn.setAttribute('aria-expanded', 'false');
  mainBtn.innerHTML = `<span class="wr-goo-plus">${svg('<path d="M12 5v14M5 12h14"/>', 2.2)}</span><span class="wr-goo-toast"></span>`;

  const plusEl = mainBtn.querySelector('.wr-goo-plus');
  const toastEl = mainBtn.querySelector('.wr-goo-toast');
  const main = { sc: S(1, 520, 16), w: S(MS, 300, 20), rot: S(0, 320, 20) };

  const bubs = ACTIONS.map(([name, pathSvg]) => {
    const blob = document.createElement('div');
    blob.className = 'wr-goo-blob';
    blob.style.width = blob.style.height = BS + 'px';
    layer.appendChild(blob);

    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'wr-goo-btn wr-goo-bub';
    btn.setAttribute('aria-label', name);
    btn.tabIndex = -1;
    btn.innerHTML = svg(pathSvg) + `<span class="wr-goo-tip">${name}</span>`;
    ui.appendChild(btn);
    return { blob, btn, x: S(0), y: S(0), s: S(0.5, 420, 22), pending: null, drag: null };
  });

  layer.appendChild(mainBlob);
  ui.appendChild(mainBtn);

  let open = false;
  let toastTimer = null;
  let clock = 0;

  const sendTo = (b, delay, pos, k, c) => { b.pending = { t: delay, pos, k, c }; };

  function setOpen(v) {
    if (v === open) return;
    open = v;
    mainBtn.setAttribute('aria-expanded', String(v));
    main.rot.t = v ? 135 : 0;
    main.sc.v -= v ? 2.6 : 1.4;
    bubs.forEach((b, i) => {
      b.btn.tabIndex = v ? 0 : -1;
      if (v) {
        sendTo(b, i * T.stagger, home[i], ...T.out);
        b.s.t = 1;
        tune(b.s, 300, 14);
      } else {
        sendTo(b, (bubs.length - 1 - i) * T.stagger * 0.66, { x: 0, y: 0 }, ...T.in);
        b.s.t = 0.5;
        tune(b.s, 420, 30);
        b.btn.classList.remove('hover');
      }
    });
  }

  function showMorphToast(i) {
    const [, pathSvg, label] = ACTIONS[i];
    toastEl.innerHTML = svg(pathSvg) + `<span>${label}</span>`;
    toastEl.style.position = 'absolute';
    const tw = toastEl.scrollWidth;
    toastEl.style.position = '';
    mainBtn.classList.add('toasting');
    mainBlob.style.borderRadius = '999px';
    tune(main.w, ...T.toast);
    main.w.t = Math.max(MS, tw + 26);
    main.sc.v -= 1.8;
    if (toastTimer) cancel(toastTimer);
    toastTimer = after(T.toastSec, endToast);
  }

  function endToast() {
    toastTimer = null;
    mainBtn.classList.remove('toasting');
    mainBlob.style.borderRadius = '11px';
    tune(main.w, 320, 22);
    main.w.t = MS;
    main.sc.v -= 1.3;
  }

  mainBtn.addEventListener('click', e => {
    e.stopPropagation();
    if (toastTimer) { cancel(toastTimer); endToast(); }
    setOpen(!open);
  });

  const band = (r, d = 60) => d * (1 - 1 / (r * 0.55 / d + 1));

  bubs.forEach((b, i) => {
    const btn = b.btn;
    btn.addEventListener('pointerenter', () => {
      if (!open) return;
      btn.classList.add('hover');
      b.s.t = 1.14;
      tune(b.s, 500, 18);
    });
    btn.addEventListener('pointerleave', () => {
      btn.classList.remove('hover');
      if (open && !b.drag) b.s.t = 1;
    });
    btn.addEventListener('pointerdown', e => {
      if (!open) return;
      b.drag = { id: e.pointerId, x0: e.clientX, y0: e.clientY, live: false };
      try { btn.setPointerCapture(e.pointerId); } catch {}
      b.s.t = 0.92;
    });
    btn.addEventListener('pointermove', e => {
      const d = b.drag;
      if (!d || d.id !== e.pointerId) return;
      const dx = e.clientX - d.x0, dy = e.clientY - d.y0, r = Math.hypot(dx, dy);
      if (!d.live && r > 4) { d.live = true; b.s.t = 1.08; btn.classList.remove('hover'); }
      if (!d.live) return;
      const k = band(r) / (r || 1);
      b.pending = null;
      tune(b.x, 900, 50);
      tune(b.y, 900, 50);
      b.x.t = home[i].x + dx * k;
      b.y.t = home[i].y + dy * k;
    });
    const up = e => {
      const d = b.drag;
      if (!d || d.id !== e.pointerId) return;
      b.drag = null;
      if (d.live) {
        tune(b.x, ...T.release);
        tune(b.y, ...T.release);
        b.x.t = home[i].x;
        b.y.t = home[i].y;
        b.s.t = 1;
      } else if (e.type === 'pointerup') {
        b.s.t = 1;
        b.s.v += 3.6;
        // Trigger action synchronously inside user gesture so file/photo pickers open reliably!
        try { ACTIONS[i][3](); } catch {}
        after(0.06, () => setOpen(false));
        after(0.28, () => showMorphToast(i));
      }
    };
    btn.addEventListener('pointerup', up);
    btn.addEventListener('pointercancel', up);
    btn.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        try { ACTIONS[i][3](); } catch {}
        setOpen(false);
        after(0.26, () => showMorphToast(i));
      }
    });
    btn.addEventListener('click', e => e.stopPropagation());
  });

  document.addEventListener('click', e => { if (open && !anchor.contains(e.target)) setOpen(false); });
  window.addEventListener('keydown', e => { if (e.key === 'Escape' && open) setOpen(false); });

  let last = performance.now();
  function tick(now) {
    const dt = Math.min((now - last) / 1000, 1 / 30);
    last = now;
    for (let i = timers.length - 1; i >= 0; i--) {
      if ((timers[i].t -= dt) <= 0) timers.splice(i, 1)[0].fn();
    }
    const sub = 4;
    for (let k = 0; k < sub; k++) {
      const h = dt / sub;
      clock += h;
      bubs.forEach(b => {
        if (b.pending && (b.pending.t -= h) <= 0) {
          const p = b.pending;
          b.pending = null;
          tune(b.x, p.k, p.c);
          tune(b.y, p.k, p.c);
          b.x.t = p.pos.x;
          b.y.t = p.pos.y;
        }
        step(b.x, h);
        step(b.y, h);
        step(b.s, h);
      });
      step(main.sc, h);
      step(main.w, h);
      step(main.rot, h);
    }

    const breathe = !open && !toastTimer ? Math.sin(clock * 2.2) * 0.015 : 0;
    const w = main.w.x;
    const s = main.sc.x + breathe;
    // Grow toast pill to the right from the left edge so it never clips off the prompt bar!
    const leftOffset = OX - MS / 2;
    const mt = `translate(${leftOffset}px, ${OY - MS / 2}px) scale(${s})`;
    mainBlob.style.width = w + 'px';
    mainBlob.style.transformOrigin = `${MS / 2}px ${MS / 2}px`;
    mainBlob.style.transform = mt;
    mainBtn.style.width = w + 'px';
    mainBtn.style.transformOrigin = `${MS / 2}px ${MS / 2}px`;
    mainBtn.style.transform = mt;
    plusEl.style.transform = `rotate(${main.rot.x}deg)`;

    bubs.forEach(b => {
      const x = OX + b.x.x - BS / 2;
      const y = OY + b.y.x - BS / 2;
      const sc = b.s.x;
      const sp = Math.hypot(b.x.v, b.y.v);
      const st = 1 + Math.min(sp / 2600, 0.32);
      const a = Math.atan2(b.y.v, b.x.v);
      b.blob.style.transform = `translate(${x}px, ${y}px) rotate(${a}rad) scale(${sc * st}, ${sc / st})`;
      b.btn.style.transform = `translate(${x}px, ${y}px) scale(${sc})`;
      b.btn.style.opacity = clamp((Math.hypot(b.x.x, b.y.x) - 16) / 36, 0, 1);
      b.btn.style.pointerEvents = open ? 'auto' : 'none';
    });

    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})();
