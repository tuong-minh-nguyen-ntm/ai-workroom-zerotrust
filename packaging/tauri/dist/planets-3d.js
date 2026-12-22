/* Interactive Photorealistic 3D Celestial Agents (WebGL · 100% Offline · 60 FPS)
   Each Agent renders a distinct photorealistic 3D planet with day/night terminator,
   sunset atmospheric scattering, Fresnel limb glow, optional 3D rings with planet shadow,
   and a 3D orbital satellite swarm. Drag to turn, scroll to zoom. */
(() => {
  const cv = document.getElementById('particles');
  if (!cv) return;
  const panel = cv.parentElement;
  const agentSelector = document.getElementById('agentView');
  const chips = document.getElementById('agentChips');
  const wordEl = document.getElementById('coreWord');
  const subEl = document.getElementById('coreSub');

  const read = (k, d) => { try { return JSON.parse(localStorage.getItem('agentos:' + k)) ?? d; } catch { return d; } };
  const write = (k, v) => { try { localStorage.setItem('agentos:' + k, JSON.stringify(v)); } catch {} };

  const AGENT_MODES = {
    multi: {
      label: 'MULTI-AGENT',
      sub: 'Saturn · Sequential multi-agent orchestration',
      color: '#9a6bff',
      hue: 260,
      tex: '/assets/planets/saturn.jpg',
      rim: [0.68, 0.48, 1.0],
      sunset: [0.85, 0.62, 0.95],
      ambient: 0.08,
      specular: 0.08,
      spin: 0.14,
      tilt: 0.36,
      ring: { inner: 1.32, outer: 2.32, tint: [0.88, 0.78, 0.96], opacity: 0.88, cassini: true },
      satColor: [0.82, 0.74, 1.0],
      satCount: 2200
    },
    claude: {
      label: 'CLAUDE',
      sub: 'Mars · Neural network · planning',
      color: '#f49a38',
      hue: 30,
      tex: '/assets/planets/mars.jpg',
      rim: [0.98, 0.56, 0.22],
      sunset: [1.0, 0.42, 0.14],
      ambient: 0.07,
      specular: 0.05,
      spin: 0.12,
      tilt: 0.28,
      ring: null,
      satColor: [1.0, 0.80, 0.58],
      satCount: 2100
    },
    codex: {
      label: 'CODEX',
      sub: 'Lunar Command · GPT-6 Astra · Codex mode',
      color: '#f5f5f5',
      hue: 0,
      tex: '/assets/planets/moon.jpg',
      rim: [0.88, 0.90, 0.96],
      sunset: [0.70, 0.74, 0.82],
      ambient: 0.05,
      specular: 0.04,
      spin: 0.09,
      tilt: 0.16,
      ring: null,
      satColor: [0.95, 0.96, 1.0],
      satCount: 2200
    },
    gemini: {
      label: 'GEMINI',
      sub: 'Earth · Google AI Studio · Gemini API',
      color: '#59b9ff',
      hue: 195,
      tex: '/assets/planets/earth_day.jpg',
      nightTex: '/assets/planets/earth_night.png',
      cloudTex: '/assets/planets/earth_clouds.png',
      rim: [0.32, 0.74, 1.0],
      sunset: [1.0, 0.46, 0.22],
      ambient: 0.08,
      specular: 0.45,
      spin: 0.13,
      tilt: 0.28,
      ring: null,
      satColor: [0.85, 0.93, 1.0],
      satCount: 3000
    },
    antigravity: {
      label: 'ANTIGRAVITY',
      sub: 'Neptune · Floating ring · error checking',
      color: '#548cff',
      hue: 215,
      tex: '/assets/planets/neptune.jpg',
      rim: [0.28, 0.58, 1.0],
      sunset: [0.35, 0.68, 1.0],
      ambient: 0.09,
      specular: 0.20,
      spin: 0.16,
      tilt: -0.26,
      ring: { inner: 1.30, outer: 1.86, tint: [0.36, 0.72, 1.0], opacity: 0.92, cassini: false, pitch: 0.36 },
      satColor: [0.68, 0.86, 1.0],
      satCount: 2400
    },
    local: {
      label: 'LOCAL AGENT',
      sub: 'Jupiter · Private local processing on M4 Pro',
      color: '#f2c94c',
      hue: 48,
      tex: '/assets/planets/jupiter.jpg',
      rim: [0.98, 0.80, 0.35],
      sunset: [1.0, 0.60, 0.22],
      ambient: 0.08,
      specular: 0.08,
      spin: 0.18,
      tilt: 0.14,
      ring: null,
      satColor: [1.0, 0.88, 0.58],
      satCount: 2300
    }
  };

  let agentView = read('agentView', 'local');
  if (!AGENT_MODES[agentView]) agentView = 'local';
  if (agentSelector) agentSelector.value = agentView;

  // Minimalist planet stage: no corner hint; crisp white title anchored along the lower rim of the planet
  if (wordEl) {
    wordEl.style.top = 'auto';
    wordEl.style.bottom = '136px';
    wordEl.style.fontSize = 'clamp(20px, 2.2vw, 28px)';
    wordEl.style.letterSpacing = '.28em';
    wordEl.style.color = '#f6f3ec';
  }
  if (subEl) {
    subEl.style.display = 'none';
  }

  function toTitleCase(str) {
    return String(str || '').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
  }

  function drawChips(key) {
    if (!chips) return;
    const order = ['multi', 'claude', 'codex', 'gemini', 'antigravity', 'local'];
    chips.innerHTML = order.map(k => `<button type="button" class="${k === key ? 'on' : ''}" data-pick-agent="${k}" style="color:${AGENT_MODES[k].color}"><i></i><span>${toTitleCase(AGENT_MODES[k].label)}</span></button>`).join('');
  }

  let isWorking = false;
  let spinKick = 0;
  let switchPulse = 0;
  let camYaw = 0.45, camPitch = 0.16, velYaw = 0, velPitch = 0;
  let camDist = 3.62, targetDist = 3.62;

  // Optional static photorealistic backdrop for Gemini (replaces WebGL globe cleanly)
  let geminiHero = panel?.querySelector('#geminiHeroBackdrop');
  if (panel && !geminiHero) {
    geminiHero = document.createElement('img');
    geminiHero.id = 'geminiHeroBackdrop';
    geminiHero.src = '/assets/planets/gemini_earth.jpg';
    geminiHero.alt = 'Gemini Earth';
    geminiHero.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 46%;z-index:1;pointer-events:none;display:none;';
    panel.insertBefore(geminiHero, cv);
  }

  function applyAgentUI(key) {
    const m = AGENT_MODES[key] || AGENT_MODES.local;
    switchPulse = 1.0;
    spinKick = 2.4;
    if (geminiHero) {
      geminiHero.style.display = m.staticHero ? 'block' : 'none';
      cv.style.opacity = m.staticHero ? '0' : '1';
    }
    if (panel) panel.style.setProperty('--core', m.color);
    document.documentElement.style.setProperty('--core', m.color);
    if (wordEl) {
      wordEl.style.color = '#f6f3ec';
      wordEl.textContent = m.label;
      wordEl.classList.remove('swap'); void wordEl.offsetWidth; wordEl.classList.add('swap');
    }
    if (subEl) {
      subEl.style.display = 'none';
      subEl.textContent = '';
    }
    drawChips(key);
  }

  if (chips) {
    chips.addEventListener('click', e => {
      const b = e.target.closest('[data-pick-agent]');
      if (!b || !agentSelector) return;
      agentSelector.value = b.dataset.pickAgent;
      agentSelector.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }
  if (agentSelector) {
    agentSelector.addEventListener('change', () => {
      agentView = AGENT_MODES[agentSelector.value] ? agentSelector.value : 'local';
      write('agentView', agentView);
      applyAgentUI(agentView);
    });
  }

  window.__modelFx = () => { spinKick = 2.6; switchPulse = 0.85; };
  window.addEventListener('agentos:thinking-start', () => { isWorking = true; spinKick = 2.0; switchPulse = 0.7; });
  window.addEventListener('agentos:thinking-stop', () => { isWorking = false; switchPulse = 0.35; });

  // Planet interaction locked: pure ambient 3D orbital animation (no drag, no zoom)
  const drag = null;
  cv.style.cursor = 'default';
  cv.style.pointerEvents = 'none';

  // ================= WebGL Initialization =================
  const gl = cv.getContext('webgl', { antialias: true, alpha: true, powerPreference: 'high-performance' });
  if (!gl) { applyAgentUI(agentView); return; }

  function compileShader(type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      console.error('Shader error:', gl.getShaderInfoLog(s));
    }
    return s;
  }
  function createProgram(vsSrc, fsSrc) {
    const p = gl.createProgram();
    gl.attachShader(p, compileShader(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(p, compileShader(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(p);
    return p;
  }

  // Matrix math helpers (column-major Float32Array)
  function mat4Perspective(fov, aspect, near, far) {
    const f = 1.0 / Math.tan(fov / 2), nf = 1 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, (2 * far * near) * nf, 0
    ]);
  }
  function mat4Mul(a, b) {
    const o = new Float32Array(16);
    for (let i = 0; i < 4; i++) {
      for (let j = 0; j < 4; j++) {
        o[j * 4 + i] = a[i] * b[j * 4] + a[4 + i] * b[j * 4 + 1] + a[8 + i] * b[j * 4 + 2] + a[12 + i] * b[j * 4 + 3];
      }
    }
    return o;
  }
  function mat4Translate(x, y, z) {
    return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
  }
  function mat4RotX(r) {
    const c = Math.cos(r), s = Math.sin(r);
    return new Float32Array([1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]);
  }
  function mat4RotY(r) {
    const c = Math.cos(r), s = Math.sin(r);
    return new Float32Array([c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]);
  }
  function mat4RotZ(r) {
    const c = Math.cos(r), s = Math.sin(r);
    return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  }

  // ---- 1. Planet Surface Shader (Day/Night Terminator + Sunset Scattering + City Lights + Fresnel Rim) ----
  const planetProg = createProgram(`
    attribute vec3 aPos;
    attribute vec2 aUv;
    uniform mat4 uProj;
    uniform mat4 uModelView;
    uniform mat4 uModelRot;
    varying vec2 vUv;
    varying vec3 vNormalView;
    varying vec3 vPosView;
    varying vec3 vWorldNormal;
    void main() {
      vUv = aUv;
      vec4 mv = uModelView * vec4(aPos, 1.0);
      vPosView = mv.xyz;
      vNormalView = normalize((uModelView * vec4(aPos, 0.0)).xyz);
      vWorldNormal = normalize((uModelRot * vec4(aPos, 0.0)).xyz);
      gl_Position = uProj * mv;
    }
  `, `
    precision highp float;
    varying vec2 vUv;
    varying vec3 vNormalView;
    varying vec3 vPosView;
    varying vec3 vWorldNormal;
    uniform sampler2D uDayTex;
    uniform sampler2D uNightTex;
    uniform float uHasNight;
    uniform vec3 uSunDir;
    uniform vec3 uRimColor;
    uniform vec3 uSunsetColor;
    uniform float uAmbient;
    uniform float uSpecular;
    uniform float uBoost;
    void main() {
      vec3 N = normalize(vNormalView);
      vec3 V = normalize(-vPosView);
      vec3 L = normalize(uSunDir);
      float ndotl = dot(N, L);
      float day = smoothstep(-0.14, 0.24, ndotl);
      float diff = max(ndotl, 0.0);

      vec3 dayCol = texture2D(uDayTex, vUv).rgb;
      vec3 lit = dayCol * (uAmbient + diff * 1.18);

      // Specular ocean glint (especially visible on Earth/Gemini)
      if (uSpecular > 0.05) {
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), 34.0) * uSpecular * day;
        float oceanMask = clamp((dayCol.b - max(dayCol.r, dayCol.g) * 0.85) * 4.0, 0.0, 1.0);
        lit += vec3(0.85, 0.93, 1.0) * spec * (0.25 + 0.75 * oceanMask);
      }

      // Warm sunset scattering band right on the day/night terminator
      float terminator = exp(-pow((ndotl + 0.02) * 5.2, 2.0));
      lit += uSunsetColor * terminator * 0.34;

      // Night-side golden city lights for Earth (Gemini)
      if (uHasNight > 0.5) {
        vec3 nightCol = texture2D(uNightTex, vUv).rgb;
        float nightMask = 1.0 - smoothstep(-0.22, 0.08, ndotl);
        lit += nightCol * vec3(1.15, 0.86, 0.52) * nightMask * 1.25;
      }

      // Atmospheric Fresnel limb glow
      float fresnel = pow(1.0 - max(dot(N, V), 0.0), 3.1);
      float sunSide = smoothstep(-0.35, 0.55, ndotl);
      lit += uRimColor * fresnel * (0.38 + 0.72 * sunSide + uBoost * 0.45);

      gl_FragColor = vec4(lit, 1.0);
    }
  `);

  // ---- 2. Volumetric Cloud Shell Shader (Earth / Gemini) ----
  const cloudProg = createProgram(`
    attribute vec3 aPos;
    attribute vec2 aUv;
    uniform mat4 uProj;
    uniform mat4 uModelView;
    varying vec2 vUv;
    varying vec3 vNormalView;
    void main() {
      vUv = aUv;
      vNormalView = normalize((uModelView * vec4(aPos, 0.0)).xyz);
      gl_Position = uProj * uModelView * vec4(aPos * 1.015, 1.0);
    }
  `, `
    precision mediump float;
    varying vec2 vUv;
    varying vec3 vNormalView;
    uniform sampler2D uCloudTex;
    uniform vec3 uSunDir;
    void main() {
      vec4 c = texture2D(uCloudTex, vUv);
      vec4 c2 = texture2D(uCloudTex, vUv * 2.0 + vec2(0.13, -0.07));
      float d1 = max(c.a, (c.r + c.g + c.b) / 3.0);
      float d2 = max(c2.a, (c2.r + c2.g + c2.b) / 3.0);
      // Crisp billowing contrast: keep deep oceans & continents sharp between clouds
      float alpha = smoothstep(0.16, 0.74, mix(d1, d2, 0.28));
      vec3 N = normalize(vNormalView);
      float ndotl = dot(N, normalize(uSunDir));
      float light = smoothstep(-0.14, 0.34, ndotl);
      float fres = pow(1.0 - max(N.z, 0.0), 3.0);
      vec3 shadowTint = vec3(0.16, 0.28, 0.48);
      vec3 litWhite = vec3(1.0, 1.0, 1.0);
      vec3 sunset = vec3(1.0, 0.52, 0.28) * exp(-pow((ndotl + 0.03) * 5.2, 2.0)) * 0.32;
      vec3 col = mix(shadowTint, litWhite, light) * (0.10 + light * 1.05) + sunset + vec3(0.35, 0.72, 1.0) * fres * 0.30;
      gl_FragColor = vec4(col, alpha * 0.94);
    }
  `);

  // ---- 3. Atmospheric Outer Glow Shell Shader ----
  const haloProg = createProgram(`
    attribute vec3 aPos;
    uniform mat4 uProj;
    uniform mat4 uModelView;
    varying vec3 vNormalView;
    varying vec3 vPosView;
    void main() {
      vec4 mv = uModelView * vec4(aPos * 1.12, 1.0);
      vPosView = mv.xyz;
      vNormalView = normalize((uModelView * vec4(aPos, 0.0)).xyz);
      gl_Position = uProj * mv;
    }
  `, `
    precision mediump float;
    varying vec3 vNormalView;
    varying vec3 vPosView;
    uniform vec3 uRimColor;
    uniform vec3 uSunDir;
    uniform float uBoost;
    void main() {
      vec3 N = normalize(vNormalView);
      vec3 V = normalize(-vPosView);
      float edge = pow(max(0.0, 0.68 - dot(N, V)), 2.8);
      float sun = 0.35 + 0.65 * smoothstep(-0.4, 0.6, dot(N, normalize(uSunDir)));
      gl_FragColor = vec4(uRimColor, edge * sun * (0.62 + uBoost * 0.35));
    }
  `);

  // ---- 4. 3D Planetary Ring Shader (Saturn / Neptune with Real Planet Shadow) ----
  const ringProg = createProgram(`
    attribute vec3 aPos;
    uniform mat4 uProj;
    uniform mat4 uModelView;
    varying vec3 vLocal;
    varying vec3 vPosView;
    void main() {
      vLocal = aPos;
      vec4 mv = uModelView * vec4(aPos, 1.0);
      vPosView = mv.xyz;
      gl_Position = uProj * mv;
    }
  `, `
    precision highp float;
    varying vec3 vLocal;
    varying vec3 vPosView;
    uniform float uInner;
    uniform float uOuter;
    uniform vec3 uTint;
    uniform float uOpacity;
    uniform float uCassini;
    uniform vec3 uSunDirLocal;
    void main() {
      float r = length(vLocal.xz);
      float t = (r - uInner) / max(0.001, uOuter - uInner);
      if (t < 0.0 || t > 1.0) discard;

      // Multi-band icy ring structure
      float bands = 0.55 + 0.25 * sin(t * 48.0) + 0.14 * sin(t * 135.0) + 0.08 * cos(t * 240.0);
      float edgeFade = smoothstep(0.0, 0.08, t) * (1.0 - smoothstep(0.88, 1.0, t));
      float gap = 1.0;
      if (uCassini > 0.5) {
        // Cassini division gap
        gap = 1.0 - 0.85 * exp(-pow((t - 0.62) / 0.032, 2.0));
        gap *= 1.0 - 0.45 * exp(-pow((t - 0.24) / 0.018, 2.0));
      } else {
        // Neptune slender crystalline ring arcs
        bands = 0.35 + 0.65 * exp(-pow((t - 0.52) / 0.16, 2.0));
      }

      // Real spherical planet shadow cast onto the ring plane
      vec3 L = normalize(uSunDirLocal);
      float proj = dot(vLocal, L);
      float shadow = 1.0;
      if (proj < 0.0) {
        vec3 perp = vLocal - L * proj;
        shadow = smoothstep(0.94, 1.05, length(perp));
      }

      vec3 col = uTint * bands * (0.14 + 0.92 * shadow);
      gl_FragColor = vec4(col, edgeFade * gap * uOpacity * (0.45 + 0.55 * bands));
    }
  `);

  // ---- 5. 3D Orbital Satellite & Deep-Space Starfield Point Shader ----
  const ptProg = createProgram(`
    attribute vec3 aPos;
    attribute float aSize;
    attribute float aPhase;
    uniform mat4 uProj;
    uniform mat4 uModelView;
    uniform float uTime;
    uniform float uDpr;
    varying float vAlpha;
    void main() {
      vec4 mv = uModelView * vec4(aPos, 1.0);
      gl_Position = uProj * mv;
      float dist = max(0.5, -mv.z);
      gl_PointSize = clamp((aSize * uDpr * 3.8) / dist, 1.0, 4.2);
      float tw = 0.55 + 0.45 * sin(uTime * 2.2 + aPhase);
      vAlpha = tw * smoothstep(-6.5, -1.2, mv.z);
    }
  `, `
    precision mediump float;
    uniform vec3 uColor;
    uniform float uOpacity;
    varying float vAlpha;
    void main() {
      vec2 c = gl_PointCoord - 0.5;
      float d = length(c);
      if (d > 0.5) discard;
      float soft = smoothstep(0.5, 0.08, d);
      gl_FragColor = vec4(uColor, soft * vAlpha * uOpacity);
    }
  `);

  // ================= Geometry Builders =================
  function buildSphere(latBands, lonBands) {
    const pos = [], uvs = [], idx = [];
    for (let lat = 0; lat <= latBands; lat++) {
      const th = (lat * Math.PI) / latBands;
      const sinT = Math.sin(th), cosT = Math.cos(th);
      for (let lon = 0; lon <= lonBands; lon++) {
        const ph = (lon * 2 * Math.PI) / lonBands;
        const x = Math.cos(ph) * sinT;
        const y = cosT;
        const z = Math.sin(ph) * sinT;
        pos.push(x, y, z);
        uvs.push(1.0 - lon / lonBands, lat / latBands);
      }
    }
    for (let lat = 0; lat < latBands; lat++) {
      for (let lon = 0; lon < lonBands; lon++) {
        const a = lat * (lonBands + 1) + lon;
        const b = a + lonBands + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.STATIC_DRAW);
    const ub = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, ub); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(uvs), gl.STATIC_DRAW);
    const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);
    return { pb, ub, ib, count: idx.length };
  }

  function buildRingDisk(inner, outer, segs) {
    const pos = [], idx = [];
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      const c = Math.cos(a), s = Math.sin(a);
      pos.push(c * inner, 0, s * inner, c * outer, 0, s * outer);
      if (i < segs) {
        const k = i * 2;
        idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2);
      }
    }
    const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.STATIC_DRAW);
    const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(idx), gl.STATIC_DRAW);
    return { pb, ib, count: idx.length };
  }

  function buildOrbitalSwarm(count) {
    const pos = new Float32Array(count * 3);
    const size = new Float32Array(count);
    const phase = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      // Dense LEO + MEO orbital shell exactly like satellite catalog globe
      const shell = Math.random() < 0.72 ? (1.07 + Math.pow(Math.random(), 1.8) * 0.16) : (1.22 + Math.random() * 0.28);
      const u = Math.random() * 2 - 1;
      const theta = Math.random() * Math.PI * 2;
      const rxy = Math.sqrt(Math.max(0, 1 - u * u));
      pos[i * 3] = rxy * Math.cos(theta) * shell;
      pos[i * 3 + 1] = u * shell;
      pos[i * 3 + 2] = rxy * Math.sin(theta) * shell;
      size[i] = 0.55 + Math.random() * 1.15;
      phase[i] = Math.random() * 6.283;
    }
    const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    const sb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, sb); gl.bufferData(gl.ARRAY_BUFFER, size, gl.STATIC_DRAW);
    const phb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, phb); gl.bufferData(gl.ARRAY_BUFFER, phase, gl.STATIC_DRAW);
    return { pb, sb, phb, count };
  }

  function buildStarfield(count) {
    const pos = new Float32Array(count * 3);
    const size = new Float32Array(count);
    const phase = new Float32Array(count);
    for (let i = 0; i < count; i++) {
      const r = 6.5 + Math.random() * 4.0;
      const u = Math.random() * 2 - 1;
      const th = Math.random() * Math.PI * 2;
      const rxy = Math.sqrt(Math.max(0, 1 - u * u));
      pos[i * 3] = rxy * Math.cos(th) * r;
      pos[i * 3 + 1] = u * r;
      pos[i * 3 + 2] = rxy * Math.sin(th) * r;
      size[i] = 0.6 + Math.random() * 1.2;
      phase[i] = Math.random() * 6.283;
    }
    const pb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    const sb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, sb); gl.bufferData(gl.ARRAY_BUFFER, size, gl.STATIC_DRAW);
    const phb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, phb); gl.bufferData(gl.ARRAY_BUFFER, phase, gl.STATIC_DRAW);
    return { pb, sb, phb, count };
  }

  const sphere = buildSphere(56, 72);
  const saturnRing = buildRingDisk(1.32, 2.32, 128);
  const neptuneRing = buildRingDisk(1.36, 1.72, 128);
  const swarm = buildOrbitalSwarm(3000);
  const stars = buildStarfield(520);

  // ================= Texture Loader =================
  const texCache = new Map();
  function getTexture(url) {
    if (!url) return null;
    if (texCache.has(url)) return texCache.get(url);
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([24, 28, 36, 255]));
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    };
    img.src = url;
    texCache.set(url, tex);
    return tex;
  }

  // Preload all 8 planet textures so switching agents is instant
  Object.values(AGENT_MODES).forEach(m => {
    getTexture(m.tex);
    if (m.nightTex) getTexture(m.nightTex);
    if (m.cloudTex) getTexture(m.cloudTex);
  });

  // ================= Resize & Render Loop =================
  let dpr = 1, w = 1, h = 1;
  function resize() {
    const r = cv.getBoundingClientRect();
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = Math.max(1, r.width);
    h = Math.max(1, r.height);
    cv.width = Math.round(w * dpr);
    cv.height = Math.round(h * dpr);
    gl.viewport(0, 0, cv.width, cv.height);
  }
  new ResizeObserver(resize).observe(cv);
  resize();
  applyAgentUI(agentView);

  let t = 0, planetRot = 0, cloudRot = 0, swarmRot = 0;

  function render() {
    t += 0.016;
    const m = AGENT_MODES[agentView] || AGENT_MODES.local;
    const speedMul = isWorking ? 2.6 : 1.0;
    planetRot += (m.spin * speedMul + spinKick * 0.45) * 0.016;
    cloudRot += (m.spin * 1.28 * speedMul + spinKick * 0.45) * 0.016;
    swarmRot += (0.075 * speedMul + spinKick * 0.35) * 0.016;
    spinKick *= 0.94;
    switchPulse *= 0.93;

    if (!drag) {
      camYaw += velYaw;
      camPitch = Math.max(-1.15, Math.min(1.15, camPitch + velPitch));
      velYaw *= 0.92;
      velPitch *= 0.92;
    }
    const desiredDist = agentView === 'multi' ? 4.35 : (agentView === 'antigravity' ? 3.85 : (agentView === 'gemini' ? 3.82 : 3.62));
    camDist += (desiredDist - camDist) * 0.12;
    const desiredY = agentView === 'multi' ? 0.22 : (agentView === 'antigravity' ? 0.12 : (agentView === 'gemini' ? 0.14 : 0.04));

    gl.clearColor(0.025, 0.023, 0.021, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);

    const proj = mat4Perspective(0.68, w / h, 0.1, 30.0);
    // Shift planet upward so full rings sit cleanly above the label and prompt composer
    const viewBase = mat4Mul(mat4Translate(0, desiredY, -camDist + switchPulse * 0.14), mat4Mul(mat4RotX(camPitch), mat4RotY(camYaw)));
    const sunDir = [0.76, 0.24, 0.60];

    // 1. Background starfield
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
    gl.depthMask(false);
    gl.useProgram(ptProg);
    gl.uniformMatrix4fv(gl.getUniformLocation(ptProg, 'uProj'), false, proj);
    gl.uniformMatrix4fv(gl.getUniformLocation(ptProg, 'uModelView'), false, mat4Mul(mat4Translate(0, 0, -2.5), mat4Mul(mat4RotX(camPitch * 0.35), mat4RotY(camYaw * 0.35 + t * 0.008))));
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uTime'), t);
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uDpr'), dpr);
    gl.uniform3fv(gl.getUniformLocation(ptProg, 'uColor'), [0.85, 0.88, 0.95]);
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uOpacity'), 0.42);
    const pLocS = gl.getAttribLocation(ptProg, 'aPos');
    const sLocS = gl.getAttribLocation(ptProg, 'aSize');
    const phLocS = gl.getAttribLocation(ptProg, 'aPhase');
    gl.bindBuffer(gl.ARRAY_BUFFER, stars.pb); gl.enableVertexAttribArray(pLocS); gl.vertexAttribPointer(pLocS, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, stars.sb); gl.enableVertexAttribArray(sLocS); gl.vertexAttribPointer(sLocS, 1, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, stars.phb); gl.enableVertexAttribArray(phLocS); gl.vertexAttribPointer(phLocS, 1, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.POINTS, 0, stars.count);

    // 2. Main Planet Sphere
    gl.disable(gl.BLEND);
    gl.depthMask(true);
    const planetRotMat = mat4Mul(mat4RotZ(m.tilt), mat4RotY(planetRot));
    const planetMV = mat4Mul(viewBase, planetRotMat);
    gl.useProgram(planetProg);
    gl.uniformMatrix4fv(gl.getUniformLocation(planetProg, 'uProj'), false, proj);
    gl.uniformMatrix4fv(gl.getUniformLocation(planetProg, 'uModelView'), false, planetMV);
    gl.uniformMatrix4fv(gl.getUniformLocation(planetProg, 'uModelRot'), false, planetRotMat);
    gl.uniform3fv(gl.getUniformLocation(planetProg, 'uSunDir'), sunDir);
    gl.uniform3fv(gl.getUniformLocation(planetProg, 'uRimColor'), m.rim);
    gl.uniform3fv(gl.getUniformLocation(planetProg, 'uSunsetColor'), m.sunset);
    gl.uniform1f(gl.getUniformLocation(planetProg, 'uAmbient'), m.ambient);
    gl.uniform1f(gl.getUniformLocation(planetProg, 'uSpecular'), m.specular);
    gl.uniform1f(gl.getUniformLocation(planetProg, 'uBoost'), (isWorking ? 0.35 : 0.0) + switchPulse * 0.5);
    gl.uniform1f(gl.getUniformLocation(planetProg, 'uHasNight'), m.nightTex ? 1.0 : 0.0);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, getTexture(m.tex));
    gl.uniform1i(gl.getUniformLocation(planetProg, 'uDayTex'), 0);
    if (m.nightTex) {
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, getTexture(m.nightTex));
      gl.uniform1i(gl.getUniformLocation(planetProg, 'uNightTex'), 1);
    }

    const pLoc = gl.getAttribLocation(planetProg, 'aPos');
    const uLoc = gl.getAttribLocation(planetProg, 'aUv');
    gl.bindBuffer(gl.ARRAY_BUFFER, sphere.pb); gl.enableVertexAttribArray(pLoc); gl.vertexAttribPointer(pLoc, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, sphere.ub); gl.enableVertexAttribArray(uLoc); gl.vertexAttribPointer(uLoc, 2, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, sphere.ib);
    gl.drawElements(gl.TRIANGLES, sphere.count, gl.UNSIGNED_SHORT, 0);

    // 3. Volumetric Clouds Layer (Earth / Gemini)
    if (m.cloudTex) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.depthMask(false);
      gl.useProgram(cloudProg);
      const cloudMV = mat4Mul(viewBase, mat4Mul(mat4RotZ(m.tilt), mat4RotY(cloudRot)));
      gl.uniformMatrix4fv(gl.getUniformLocation(cloudProg, 'uProj'), false, proj);
      gl.uniformMatrix4fv(gl.getUniformLocation(cloudProg, 'uModelView'), false, cloudMV);
      gl.uniform3fv(gl.getUniformLocation(cloudProg, 'uSunDir'), sunDir);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, getTexture(m.cloudTex));
      gl.uniform1i(gl.getUniformLocation(cloudProg, 'uCloudTex'), 0);
      const cpLoc = gl.getAttribLocation(cloudProg, 'aPos');
      const cuLoc = gl.getAttribLocation(cloudProg, 'aUv');
      gl.bindBuffer(gl.ARRAY_BUFFER, sphere.pb); gl.enableVertexAttribArray(cpLoc); gl.vertexAttribPointer(cpLoc, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, sphere.ub); gl.enableVertexAttribArray(cuLoc); gl.vertexAttribPointer(cuLoc, 2, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, sphere.ib);
      gl.drawElements(gl.TRIANGLES, sphere.count, gl.UNSIGNED_SHORT, 0);
    }

    // 4. Outer Atmospheric Halo disabled for clean crisp planetary edges (no colored outer border ring)

    // 5. 3D Planetary Rings (Saturn for Multi-Agent, Neptune for Antigravity)
    if (m.ring) {
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.depthMask(false);
      gl.useProgram(ringProg);
      const ringObj = m.ring.cassini ? saturnRing : neptuneRing;
      const ringMV = m.ring.pitch
        ? mat4Mul(viewBase, mat4Mul(mat4RotZ(m.tilt), mat4RotX(m.ring.pitch)))
        : mat4Mul(viewBase, mat4RotZ(m.tilt));
      gl.uniformMatrix4fv(gl.getUniformLocation(ringProg, 'uProj'), false, proj);
      gl.uniformMatrix4fv(gl.getUniformLocation(ringProg, 'uModelView'), false, ringMV);
      gl.uniform1f(gl.getUniformLocation(ringProg, 'uInner'), m.ring.inner);
      gl.uniform1f(gl.getUniformLocation(ringProg, 'uOuter'), m.ring.outer);
      gl.uniform3fv(gl.getUniformLocation(ringProg, 'uTint'), m.ring.tint);
      gl.uniform1f(gl.getUniformLocation(ringProg, 'uOpacity'), m.ring.opacity);
      gl.uniform1f(gl.getUniformLocation(ringProg, 'uCassini'), m.ring.cassini ? 1.0 : 0.0);
      gl.uniform3fv(gl.getUniformLocation(ringProg, 'uSunDirLocal'), sunDir);
      const rpLoc = gl.getAttribLocation(ringProg, 'aPos');
      gl.bindBuffer(gl.ARRAY_BUFFER, ringObj.pb); gl.enableVertexAttribArray(rpLoc); gl.vertexAttribPointer(rpLoc, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ringObj.ib);
      gl.drawElements(gl.TRIANGLES, ringObj.count, gl.UNSIGNED_SHORT, 0);
    }

    // 6. 3D Orbital Satellite & Telemetry Swarm around the Planet
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
    gl.depthMask(false);
    gl.useProgram(ptProg);
    const swarmMV = mat4Mul(viewBase, mat4Mul(mat4RotZ(m.tilt * 0.6), mat4RotY(swarmRot)));
    gl.uniformMatrix4fv(gl.getUniformLocation(ptProg, 'uProj'), false, proj);
    gl.uniformMatrix4fv(gl.getUniformLocation(ptProg, 'uModelView'), false, swarmMV);
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uTime'), t);
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uDpr'), dpr);
    gl.uniform3fv(gl.getUniformLocation(ptProg, 'uColor'), m.satColor);
    gl.uniform1f(gl.getUniformLocation(ptProg, 'uOpacity'), isWorking ? 0.85 : 0.62);
    gl.bindBuffer(gl.ARRAY_BUFFER, swarm.pb); gl.enableVertexAttribArray(pLocS); gl.vertexAttribPointer(pLocS, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, swarm.sb); gl.enableVertexAttribArray(sLocS); gl.vertexAttribPointer(sLocS, 1, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, swarm.phb); gl.enableVertexAttribArray(phLocS); gl.vertexAttribPointer(phLocS, 1, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.POINTS, 0, Math.min(swarm.count, m.satCount));

    gl.depthMask(true);
    requestAnimationFrame(render);
  }

  requestAnimationFrame(render);
})();
