(function (FluidSite) {
  'use strict';

  const VERT_SRC = `
    attribute vec2 a_pos;
    void main() {
      gl_Position = vec4(a_pos, 0.0, 1.0);
    }
  `;

  const HERO_FRAG_SRC = `
    precision highp float;

    uniform vec2 u_res;
    uniform float u_time;
    uniform vec2 u_trail[12];
    uniform float u_speed;
    uniform vec2 u_pulsePos;
    uniform float u_pulseTime;

    float smin(float a, float b, float k) {
      float h = clamp(0.5 + 0.5 * (b - a) / max(k, 0.0001), 0.0, 1.0);
      return mix(b, a, h) - k * h * (1.0 - h);
    }

    vec3 prismSpectrum(float t) {
      vec3 c1 = vec3(0.05, 0.60, 1.00);
      vec3 c2 = vec3(0.49, 0.36, 1.00);
      vec3 c3 = vec3(1.00, 0.23, 0.42);
      vec3 c4 = vec3(1.00, 0.82, 0.00);
      vec3 c5 = vec3(0.00, 0.79, 0.49);
      float x = fract(t) * 5.0;
      if (x < 1.0) return mix(c1, c2, smoothstep(0.0, 1.0, x));
      if (x < 2.0) return mix(c2, c3, smoothstep(0.0, 1.0, x - 1.0));
      if (x < 3.0) return mix(c3, c4, smoothstep(0.0, 1.0, x - 2.0));
      if (x < 4.0) return mix(c4, c5, smoothstep(0.0, 1.0, x - 3.0));
      return mix(c5, c1, smoothstep(0.0, 1.0, x - 4.0));
    }

    float hash21(vec2 p) {
      p = fract(p * vec2(123.34, 456.21));
      p += dot(p, p + 45.32);
      return fract(p.x * p.y);
    }

    float liquidField(vec2 p) {
      float t = u_time * 0.56;

      vec2 c1 = vec2(-0.72 + 0.16 * sin(t * 1.15), 0.32 + 0.13 * cos(t * 0.85));
      vec2 c2 = vec2(0.74 + 0.14 * cos(t * 0.92), 0.22 + 0.15 * sin(t * 1.18));
      vec2 c3 = vec2(-0.52 + 0.18 * cos(t * 0.72), -0.34 + 0.12 * sin(t * 1.05));
      vec2 c4 = vec2(0.56 + 0.17 * sin(t * 0.82), -0.33 + 0.14 * cos(t * 0.78));
      vec2 c5 = vec2(0.02 + 0.36 * sin(t * 0.62), -0.48 + 0.06 * cos(t * 1.3));

      float d = length(p - c1) - 0.23;
      d = smin(d, length(p - c2) - 0.22, 0.24);
      d = smin(d, length(p - c3) - 0.20, 0.24);
      d = smin(d, length(p - c4) - 0.21, 0.24);
      d = smin(d, length(p - c5) - 0.15, 0.22);

      float boost = clamp(u_speed * 0.00065, 0.0, 0.11);
      for (int i = 0; i < 12; i++) {
        float fi = float(i) / 11.0;
        float rad = mix(0.125 + boost, 0.026, fi);
        float di = length(p - u_trail[i]) - rad;
        d = smin(d, di, 0.145);
      }
      return d;
    }

    float surfaceHeight(vec2 p) {
      float d = liquidField(p);
      float body = -smoothstep(0.30, -0.34, d) * 0.58;
      float ripple = sin(d * 28.0 - u_time * 1.9) * 0.015 * exp(-max(d, 0.0) * 5.2);

      float pd = length(p - u_pulsePos);
      float waveR = u_pulseTime * 0.92;
      float clickWave = sin((pd - waveR) * 44.0) * exp(-pow((pd - waveR) * 7.5, 2.0)) * exp(-u_pulseTime * 2.1) * 0.065;
      return body + ripple + clickWave;
    }

    float gridPattern(vec2 p, float resY) {
      vec2 cell = abs(fract(p * 11.0 - 0.5) - 0.5) / max(1.15 * 11.0 / max(resY, 1.0), 0.0001);
      return 1.0 - smoothstep(0.0, 1.35, min(cell.x, cell.y));
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / max(u_res, vec2(1.0));
      float aspect = u_res.x / max(u_res.y, 1.0);
      vec2 p = (uv - 0.5) * vec2(aspect, 1.0);

      float e = 2.2 / max(u_res.y, 1.0);
      float hC = surfaceHeight(p);
      float hX = surfaceHeight(p + vec2(e, 0.0));
      float hY = surfaceHeight(p + vec2(0.0, e));
      vec3 N = normalize(vec3(-(hX - hC) / e * 0.062, -(hY - hC) / e * 0.062, 1.0));

      float d = liquidField(p);
      float slope = clamp(length(N.xy) * 2.9, 0.0, 1.0);

      vec2 disp = N.xy * 0.048;
      float gR = gridPattern(p + disp * 1.32, u_res.y);
      float gG = gridPattern(p + disp * 1.00, u_res.y);
      float gB = gridPattern(p + disp * 0.68, u_res.y);
      vec3 gridCol = vec3(1.0) - vec3(gR * 0.14, gG * 0.10, gB * 0.06);

      float fresnel = pow(max(1.0 - clamp(N.z, 0.0, 1.0), 0.0), 1.45);
      vec3 irid = prismSpectrum(atan(N.y, N.x) * 0.15915 + d * 2.1 + u_time * 0.11);

      vec3 L1 = normalize(vec3(0.62, 0.78, 0.52));
      vec3 L2 = normalize(vec3(-0.74, -0.32, 0.58));
      float spec1 = pow(max(dot(reflect(-L1, N), vec3(0.0, 0.0, 1.0)), 0.0), 34.0);
      float spec2 = pow(max(dot(reflect(-L2, N), vec3(0.0, 0.0, 1.0)), 0.0), 18.0);

      float rimBand = smoothstep(0.065, 0.0, abs(d)) * 0.92;
      float insideTint = smoothstep(0.05, -0.20, d);

      vec2 dotCell = fract(p * 42.0) - 0.5;
      float dotMask = smoothstep(0.20 * slope, 0.08 * slope, length(dotCell)) * insideTint * 0.24;

      vec3 col = gridCol;
      col = mix(col, mix(vec3(0.92, 0.95, 1.0), irid, 0.52), insideTint * 0.42);
      col = mix(col, irid, clamp(fresnel * 1.65 + rimBand * 0.52, 0.0, 0.88));
      col = mix(col, vec3(0.08, 0.09, 0.12), dotMask);

      float inkRim = smoothstep(0.011, 0.0, abs(d - 0.002));
      col = mix(col, vec3(0.06, 0.06, 0.09), inkRim * 0.22);
      col += vec3(1.0) * (spec1 * 0.58 + spec2 * 0.24 * slope);

      float centerSafe = smoothstep(0.15, 0.50, length(p * vec2(0.76, 1.42)));
      vec3 purePaper = mix(vec3(1.0), vec3(0.93, 0.935, 0.95), gridPattern(p, u_res.y) * 0.36);
      float cursorProximity = smoothstep(0.32, 0.0, length(p - u_trail[0]));
      float pulseMask = exp(-abs(length(p - u_pulsePos) - u_pulseTime * 0.92) * 8.0) * exp(-u_pulseTime * 1.8);
      float revealMask = clamp(max(max(centerSafe, cursorProximity * 0.95), pulseMask * 0.9), 0.16, 1.0);
      col = mix(purePaper, col, revealMask);

      col += (hash21(gl_FragCoord.xy + fract(u_time)) - 0.5) * 0.012;
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
  `;

  const CTA_FRAG_SRC = `
    precision highp float;

    uniform vec2 u_res;
    uniform float u_time;
    uniform vec2 u_mouse;
    uniform vec2 u_pulsePos;
    uniform float u_pulseTime;

    float hash(vec2 p) {
      return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
    }

    float noise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      vec2 u = f * f * (3.0 - 2.0 * f);
      return mix(
        mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
        mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
        u.y
      );
    }

    float fbm(vec2 p) {
      float v = 0.0;
      float a = 0.5;
      mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
      for (int i = 0; i < 4; i++) {
        v += a * noise(p);
        p = rot * p * 2.04;
        a *= 0.5;
      }
      return v;
    }

    float ferroHeight(vec2 p) {
      float t = u_time * 0.30;
      vec2 q = vec2(fbm(p * 1.45 + vec2(t, -t * 0.4)), fbm(p * 1.45 - vec2(t * 0.6, t) + vec2(3.8, 1.7)));
      vec2 r = vec2(fbm(p * 1.85 + q * 1.55 + vec2(1.7, 9.2)), fbm(p * 1.85 + q * 1.45 + vec2(8.3, 2.8)));
      float h = sin(length(r) * 7.5 + p.x * 2.2 - t * 2.0) * 0.24 + fbm(p * 2.1 + r * 0.9) * 0.76;

      float mDist = length(p - u_mouse);
      float well = sin(mDist * 22.0 - u_time * 4.6) * 0.16 * exp(-mDist * 2.4);

      float pd = length(p - u_pulsePos);
      float wr = u_pulseTime * 1.35;
      float shock = sin((pd - wr) * 32.0) * exp(-pow((pd - wr) * 5.2, 2.0)) * exp(-u_pulseTime * 1.6) * 0.28;
      return h + well + shock;
    }

    vec3 holoPalette(float t) {
      vec3 cBlue = vec3(0.051, 0.600, 1.000);
      vec3 cViolet = vec3(0.486, 0.361, 1.000);
      vec3 cCoral = vec3(1.000, 0.231, 0.420);
      vec3 cAmber = vec3(1.000, 0.816, 0.000);
      vec3 cMint = vec3(0.000, 0.788, 0.494);
      float x = fract(t) * 5.0;
      if (x < 1.0) return mix(cBlue, cViolet, x);
      if (x < 2.0) return mix(cViolet, cCoral, x - 1.0);
      if (x < 3.0) return mix(cCoral, cAmber, x - 2.0);
      if (x < 4.0) return mix(cAmber, cMint, x - 3.0);
      return mix(cMint, cBlue, x - 4.0);
    }

    void main() {
      vec2 uv = gl_FragCoord.xy / max(u_res, vec2(1.0));
      float aspect = u_res.x / max(u_res.y, 1.0);
      vec2 p = (uv - 0.5) * vec2(aspect, 1.0);

      float e = 2.8 / max(u_res.y, 1.0);
      float hC = ferroHeight(p);
      float hX = ferroHeight(p + vec2(e, 0.0));
      float hY = ferroHeight(p + vec2(0.0, e));
      vec3 N = normalize(vec3(-(hX - hC) / e * 0.075, -(hY - hC) / e * 0.075, 1.0));

      float fresnel = pow(max(1.0 - clamp(N.z, 0.0, 1.0), 0.0), 1.65);
      vec3 holo = holoPalette(hC * 0.85 + atan(N.y, N.x) * 0.159 + u_time * 0.09);

      vec3 L1 = normalize(vec3(0.55, 0.72, 0.55));
      vec3 L2 = normalize(vec3(-0.68, -0.45, 0.55));
      float s1 = pow(max(dot(reflect(-L1, N), vec3(0.0, 0.0, 1.0)), 0.0), 36.0);
      float s2 = pow(max(dot(reflect(-L2, N), vec3(0.0, 0.0, 1.0)), 0.0), 18.0);

      vec2 cell = fract(uv * vec2(58.0 * aspect, 58.0)) - 0.5;
      float dots = smoothstep(0.24, 0.10, length(cell)) * 0.12 * (1.0 - fresnel);

      vec3 col = vec3(0.035, 0.038, 0.052) + vec3(dots);
      col += holo * (fresnel * 1.48 + smoothstep(0.72, 0.96, hC) * 0.35);
      col += mix(vec3(1.0), holo, 0.35) * (s1 * 0.72 + s2 * 0.25);

      float mGlow = smoothstep(0.45, 0.0, length(p - u_mouse));
      col += holo * mGlow * 0.28;

      float vig = smoothstep(0.95, 0.12, length(p * vec2(0.72, 1.18)));
      col = mix(col, vec3(0.035, 0.038, 0.052), vig * 0.52);

      col += (hash(gl_FragCoord.xy + fract(u_time)) - 0.5) * 0.015;
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
  `;

  const BENTO_FRAG_SRC = `
    precision highp float;
    uniform vec2 u_res;
    uniform float u_time;
    uniform vec2 u_mouse;

    void main() {
      vec2 uv = gl_FragCoord.xy / max(u_res, vec2(1.0));
      float aspect = u_res.x / max(u_res.y, 1.0);
      vec2 p = (uv - 0.5) * vec2(aspect, 1.0);

      float mDist = length(p - u_mouse);
      float wave1 = sin(p.x * 5.2 - u_time * 1.55 + exp(-mDist * 2.5) * 3.0) * 0.14;
      float wave2 = cos(p.x * 8.4 + u_time * 1.15 - p.y * 4.0) * 0.08;
      float band1 = exp(-pow((p.y - wave1) * 7.5, 2.0));
      float band2 = exp(-pow((p.y + wave2 + 0.12) * 9.0, 2.0));
      float band3 = exp(-pow((p.y - wave2 - 0.16) * 8.5, 2.0));

      vec3 col = vec3(0.043, 0.043, 0.055);
      col += vec3(0.051, 0.600, 1.000) * band1 * 0.62;
      col += vec3(0.486, 0.361, 1.000) * band2 * 0.55;
      col += vec3(0.000, 0.788, 0.494) * band3 * 0.44;
      col += vec3(1.000, 0.231, 0.420) * exp(-mDist * 3.4) * 0.45;

      vec2 cell = fract(uv * vec2(68.0 * aspect, 14.0)) - 0.5;
      float dots = smoothstep(0.20, 0.08, length(cell)) * 0.09;
      col += vec3(dots);

      col = mix(vec3(0.043, 0.043, 0.055), col, smoothstep(-0.2, 0.85, uv.x) * 0.78 + 0.22);
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
    }
  `;

  function compileProgram(gl, vertSrc, fragSrc) {
    const vs = gl.createShader(gl.VERTEX_SHADER);
    gl.shaderSource(vs, vertSrc);
    gl.compileShader(vs);
    if (!gl.getShaderParameter(vs, gl.COMPILE_STATUS)) throw new Error('VS error');
    const fs = gl.createShader(gl.FRAGMENT_SHADER);
    gl.shaderSource(fs, fragSrc);
    gl.compileShader(fs);
    if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) throw new Error('FS error');
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error('Link error');
    return prog;
  }

  function createShaderQuad(canvas, fragSrc) {
    if (!canvas) return null;
    try {
      const gl =
        canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'high-performance' }) ||
        canvas.getContext('experimental-webgl');
      if (!gl) return null;
      const prog = compileProgram(gl, VERT_SRC, fragSrc);
      gl.useProgram(prog);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const aPos = gl.getAttribLocation(prog, 'a_pos');
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
      return { gl, prog };
    } catch (err) {
      return null;
    }
  }

  function resizeGL(canvas, gl) {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
    return { w, h, rect };
  }

  function initShaders() {
    const heroSection = document.getElementById('hero-section');
    const heroShaderCanvas = document.getElementById('hero-shader-canvas');
    const heroGL = createShaderQuad(heroShaderCanvas, HERO_FRAG_SRC);
    const heroTrailArr = new Float32Array(24);
    const heroTrailNodes = Array.from({ length: 12 }, () => ({ x: 0, y: 0 }));
    const heroMouseNorm = { x: 0.12, y: 0.06 };
    const heroPulsePos = { x: 0, y: 0 };
    const state = {
      heroSection,
      heroPointerMoved: false,
      heroShaderVisible: true,
      heroPulseTime: 10.0,
      ctaBox: document.getElementById('cta-shader-box'),
      ctaShaderVisible: false,
      ctaPulseTime: 10.0,
      bentoBanner: document.getElementById('bento-shader-banner'),
      bentoShaderVisible: false,
    };

    if (!heroGL && heroShaderCanvas && heroSection) {
      heroShaderCanvas.style.display = 'none';
      heroSection.classList.add('draft-grid');
    }

    const heroU = heroGL
      ? {
          res: heroGL.gl.getUniformLocation(heroGL.prog, 'u_res'),
          time: heroGL.gl.getUniformLocation(heroGL.prog, 'u_time'),
          trail: heroGL.gl.getUniformLocation(heroGL.prog, 'u_trail'),
          speed: heroGL.gl.getUniformLocation(heroGL.prog, 'u_speed'),
          pulsePos: heroGL.gl.getUniformLocation(heroGL.prog, 'u_pulsePos'),
          pulseTime: heroGL.gl.getUniformLocation(heroGL.prog, 'u_pulseTime'),
        }
      : null;

    const ctaShaderCanvas = document.getElementById('cta-shader-canvas');
    const ctaGL = createShaderQuad(ctaShaderCanvas, CTA_FRAG_SRC);
    const ctaMouse = { x: 0, y: 0 };
    const ctaPulsePos = { x: 0, y: 0 };
    const ctaU = ctaGL
      ? {
          res: ctaGL.gl.getUniformLocation(ctaGL.prog, 'u_res'),
          time: ctaGL.gl.getUniformLocation(ctaGL.prog, 'u_time'),
          mouse: ctaGL.gl.getUniformLocation(ctaGL.prog, 'u_mouse'),
          pulsePos: ctaGL.gl.getUniformLocation(ctaGL.prog, 'u_pulsePos'),
          pulseTime: ctaGL.gl.getUniformLocation(ctaGL.prog, 'u_pulseTime'),
        }
      : null;

    if (state.ctaBox) {
      state.ctaBox.addEventListener('mousemove', (e) => {
        const r = state.ctaBox.getBoundingClientRect();
        const asp = r.width / Math.max(r.height, 1);
        ctaMouse.x = ((e.clientX - r.left) / r.width - 0.5) * asp;
        ctaMouse.y = 0.5 - (e.clientY - r.top) / r.height;
      }, { passive: true });
      state.ctaBox.addEventListener('mousedown', (e) => {
        const r = state.ctaBox.getBoundingClientRect();
        const asp = r.width / Math.max(r.height, 1);
        ctaPulsePos.x = ((e.clientX - r.left) / r.width - 0.5) * asp;
        ctaPulsePos.y = 0.5 - (e.clientY - r.top) / r.height;
        state.ctaPulseTime = 0.0;
      });
    }

    const bentoShaderCanvas = document.getElementById('bento-shader-canvas');
    const bentoGL = createShaderQuad(bentoShaderCanvas, BENTO_FRAG_SRC);
    const bentoMouse = { x: 0, y: 0 };
    const bentoU = bentoGL
      ? {
          res: bentoGL.gl.getUniformLocation(bentoGL.prog, 'u_res'),
          time: bentoGL.gl.getUniformLocation(bentoGL.prog, 'u_time'),
          mouse: bentoGL.gl.getUniformLocation(bentoGL.prog, 'u_mouse'),
        }
      : null;

    if (state.bentoBanner) {
      state.bentoBanner.addEventListener('mousemove', (e) => {
        const r = state.bentoBanner.getBoundingClientRect();
        const asp = r.width / Math.max(r.height, 1);
        bentoMouse.x = ((e.clientX - r.left) / r.width - 0.5) * asp;
        bentoMouse.y = 0.5 - (e.clientY - r.top) / r.height;
      }, { passive: true });
    }

    if (heroSection) {
      heroSection.addEventListener('touchmove', (e) => {
        const t = e.touches[0];
        const hr = heroSection.getBoundingClientRect();
        const asp = hr.width / Math.max(hr.height, 1);
        state.heroPointerMoved = true;
        heroMouseNorm.x = ((t.clientX - hr.left) / hr.width - 0.5) * asp;
        heroMouseNorm.y = 0.5 - (t.clientY - hr.top) / hr.height;
      }, { passive: true });
    }

    return {
      state,
      setHeroPointer(x, y) {
        state.heroPointerMoved = true;
        heroMouseNorm.x = x;
        heroMouseNorm.y = y;
      },
      triggerHeroPulse(x, y) {
        heroPulsePos.x = x;
        heroPulsePos.y = y;
        state.heroPulseTime = 0.0;
      },
      renderHero(dt, clock, cursorSpeed, hasMovedMouse, heroSpeedEl, morphVal) {
        state.heroPulseTime += dt;
        if (!state.heroShaderVisible || !heroGL) return;
        const { w, h } = resizeGL(heroShaderCanvas, heroGL.gl);
        if (!state.heroPointerMoved) {
          heroMouseNorm.x = Math.sin(clock * 0.92) * 0.56;
          heroMouseNorm.y = Math.sin(clock * 1.84) * 0.16;
        }
        heroTrailNodes[0].x += (heroMouseNorm.x - heroTrailNodes[0].x) * (1 - Math.exp(-dt / 0.032));
        heroTrailNodes[0].y += (heroMouseNorm.y - heroTrailNodes[0].y) * (1 - Math.exp(-dt / 0.032));
        for (let i = 1; i < 12; i++) {
          const a = 1 - Math.exp(-dt / (0.022 + i * 0.004));
          heroTrailNodes[i].x += (heroTrailNodes[i - 1].x - heroTrailNodes[i].x) * a;
          heroTrailNodes[i].y += (heroTrailNodes[i - 1].y - heroTrailNodes[i].y) * a;
        }
        for (let i = 0; i < 12; i++) {
          heroTrailArr[i * 2] = heroTrailNodes[i].x;
          heroTrailArr[i * 2 + 1] = heroTrailNodes[i].y;
        }
        heroGL.gl.useProgram(heroGL.prog);
        heroGL.gl.uniform2f(heroU.res, w, h);
        heroGL.gl.uniform1f(heroU.time, clock);
        heroGL.gl.uniform2fv(heroU.trail, heroTrailArr);
        heroGL.gl.uniform1f(heroU.speed, cursorSpeed);
        heroGL.gl.uniform2f(heroU.pulsePos, heroPulsePos.x, heroPulsePos.y);
        heroGL.gl.uniform1f(heroU.pulseTime, state.heroPulseTime);
        heroGL.gl.drawArrays(heroGL.gl.TRIANGLE_STRIP, 0, 4);

        if (heroSpeedEl && hasMovedMouse) {
          heroSpeedEl.textContent = morphVal > 0.45 ? 'Liquid mode!' : cursorSpeed > 90 ? 'Warming up…' : 'Flick fast!';
        }
      },
      renderBento(clock) {
        if (!state.bentoShaderVisible || !bentoGL) return;
        const { w, h } = resizeGL(bentoShaderCanvas, bentoGL.gl);
        bentoGL.gl.useProgram(bentoGL.prog);
        bentoGL.gl.uniform2f(bentoU.res, w, h);
        bentoGL.gl.uniform1f(bentoU.time, clock);
        bentoGL.gl.uniform2f(bentoU.mouse, bentoMouse.x, bentoMouse.y);
        bentoGL.gl.drawArrays(bentoGL.gl.TRIANGLE_STRIP, 0, 4);
      },
      renderCta(dt, clock) {
        state.ctaPulseTime += dt;
        if (!state.ctaShaderVisible || !ctaGL) return;
        const { w, h } = resizeGL(ctaShaderCanvas, ctaGL.gl);
        ctaGL.gl.useProgram(ctaGL.prog);
        ctaGL.gl.uniform2f(ctaU.res, w, h);
        ctaGL.gl.uniform1f(ctaU.time, clock);
        ctaGL.gl.uniform2f(ctaU.mouse, ctaMouse.x, ctaMouse.y);
        ctaGL.gl.uniform2f(ctaU.pulsePos, ctaPulsePos.x, ctaPulsePos.y);
        ctaGL.gl.uniform1f(ctaU.pulseTime, state.ctaPulseTime);
        ctaGL.gl.drawArrays(ctaGL.gl.TRIANGLE_STRIP, 0, 4);
      },
    };
  }

  FluidSite.initShaders = initShaders;
})((window.FluidSite = window.FluidSite || {}));
