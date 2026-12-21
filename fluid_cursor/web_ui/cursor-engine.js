/* Real 64-sample Catmull-Rom liquid cursor engine for the Settings sandbox. */
(() => {
  'use strict';

  const NUM_SAMPLES = 64;
  const CANONICAL_START_ANGLE = (-122 * Math.PI) / 180;
  const NUM_SPINE_NODES = 8;

  const PRESET_THEMES = {
    dark: { fill: [10, 10, 12, 255], outline: [255, 255, 255, 255], shadow: [0, 0, 0, 52], ripple: [255, 255, 255, 175] },
    light: { fill: [248, 248, 252, 255], outline: [16, 16, 20, 255], shadow: [0, 0, 0, 42], ripple: [18, 18, 24, 150] },
    frost: { fill: [24, 28, 36, 205], outline: [255, 255, 255, 245], shadow: [0, 0, 0, 44], ripple: [210, 230, 255, 175] },
    accent: { fill: [26, 92, 246, 255], outline: [255, 255, 255, 255], shadow: [10, 30, 90, 58], ripple: [90, 175, 255, 190] },
  };

  const rgba = (c, alphaOverride = null) => {
    const a = alphaOverride !== null ? alphaOverride : c[3] / 255;
    return `rgba(${c[0]},${c[1]},${c[2]},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
  };
  const lerpPt = (a, b, t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  const normalize = (x, y, fb) => {
    const d = Math.hypot(x, y);
    return d < 1e-5 ? fb : [x / d, y / d];
  };

  function signedArea(poly) {
    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p1 = poly[i], p2 = poly[(i + 1) % poly.length];
      a += p1.x * p2.y - p2.x * p1.y;
    }
    return 0.5 * a;
  }
  const ensureCW = (poly) => (signedArea(poly) < 0 ? poly.slice().reverse() : poly);

  function rotatePts(pts, deg) {
    const r = (deg * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
    return pts.map((p) => ({ x: p.x * c - p.y * s, y: p.x * s + p.y * c }));
  }

  function resampleClosed(poly, num = NUM_SAMPLES, startFrac = 0) {
    const m = poly.length;
    if (m < 3) return Array.from({ length: num }, () => ({ x: 0, y: 0 }));
    const cum = [0];
    let total = 0;
    for (let i = 0; i < m; i++) {
      const p1 = poly[i], p2 = poly[(i + 1) % m];
      total += Math.hypot(p2.x - p1.x, p2.y - p1.y);
      cum.push(total);
    }
    if (total < 1e-6) return Array.from({ length: num }, () => ({ ...poly[0] }));
    const sf = ((startFrac % 1) + 1) % 1;
    const out = [];
    let seg = 0;
    for (let k = 0; k < num; k++) {
      const target = ((sf + k / num) % 1) * total;
      if (seg >= m || cum[seg] > target) seg = 0;
      while (seg < m - 1 && cum[seg + 1] < target) seg++;
      const lt = Math.max(0, Math.min(1, (target - cum[seg]) / Math.max(cum[seg + 1] - cum[seg], 1e-6)));
      out.push(lerpPt(poly[seg], poly[(seg + 1) % m], lt));
    }
    return out;
  }

  function alignToAngle(samples, targetAngle = CANONICAL_START_ANGLE) {
    const n = samples.length;
    let cx = 0, cy = 0;
    for (const p of samples) { cx += p.x; cy += p.y; }
    cx /= n; cy /= n;
    let bestIdx = 0, bestDiff = Infinity;
    for (let i = 0; i < n; i++) {
      const ang = Math.atan2(samples[i].y - cy, samples[i].x - cx);
      const diff = Math.abs((((ang - targetAngle + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI) - Math.PI);
      if (diff < bestDiff) { bestDiff = diff; bestIdx = i; }
    }
    return samples.slice(bestIdx).concat(samples.slice(0, bestIdx));
  }

  function buildFilleted(verts, radii, arcSteps = 7) {
    const nv = verts.length;
    const rList = Array.isArray(radii) ? radii : verts.map(() => radii);
    const poly = [];
    for (let i = 0; i < nv; i++) {
      const curr = verts[i], prev = verts[(i - 1 + nv) % nv], next = verts[(i + 1) % nv];
      const lenIn = Math.hypot(prev.x - curr.x, prev.y - curr.y);
      const lenOut = Math.hypot(next.x - curr.x, next.y - curr.y);
      if (lenIn < 1e-5 || lenOut < 1e-5 || rList[i] <= 1e-4) { poly.push(curr); continue; }
      const uxIn = (prev.x - curr.x) / lenIn, uyIn = (prev.y - curr.y) / lenIn;
      const uxOut = (next.x - curr.x) / lenOut, uyOut = (next.y - curr.y) / lenOut;
      const dot = Math.max(-0.9999, Math.min(0.9999, uxIn * uxOut + uyIn * uyOut));
      if (dot < -0.998) { poly.push(curr); continue; }
      const ht = 0.5 * Math.acos(dot);
      const tanHt = Math.max(1e-4, Math.tan(ht)), sinHt = Math.max(1e-4, Math.sin(ht));
      const dist = Math.min(rList[i] / tanHt, 0.46 * Math.min(lenIn, lenOut));
      const rEff = dist * tanHt;
      const tIn = { x: curr.x + uxIn * dist, y: curr.y + uyIn * dist };
      const tOut = { x: curr.x + uxOut * dist, y: curr.y + uyOut * dist };
      const [bx, by] = normalize(uxIn + uxOut, uyIn + uyOut, [1, 0]);
      const center = { x: curr.x + bx * (rEff / sinHt), y: curr.y + by * (rEff / sinHt) };
      const aIn = Math.atan2(tIn.y - center.y, tIn.x - center.x);
      const aOut = Math.atan2(tOut.y - center.y, tOut.x - center.x);
      const delta = (((aOut - aIn + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
      for (let s = 0; s <= arcSteps; s++) {
        const a = aIn + delta * (s / arcSteps);
        poly.push({ x: center.x + Math.cos(a) * rEff, y: center.y + Math.sin(a) * rEff });
      }
    }
    return ensureCW(poly);
  }

  const finalizeShape = (poly, pinZero = false) => {
    const res = resampleClosed(ensureCW(poly), NUM_SAMPLES, 0);
    return pinZero ? res : alignToAngle(res, CANONICAL_START_ANGLE);
  };

  function buildResize(s, deg) {
    const v = rotatePts([
      { x: -9.8 * s, y: 0 }, { x: -3.8 * s, y: -5.8 * s }, { x: -3.8 * s, y: -2.3 * s },
      { x: 3.8 * s, y: -2.3 * s }, { x: 3.8 * s, y: -5.8 * s }, { x: 9.8 * s, y: 0 },
      { x: 3.8 * s, y: 5.8 * s }, { x: 3.8 * s, y: 2.3 * s }, { x: -3.8 * s, y: 2.3 * s }, { x: -3.8 * s, y: 5.8 * s },
    ], deg);
    return finalizeShape(buildFilleted(v, [1.9, 1.4, 1.3, 1.3, 1.4, 1.9, 1.4, 1.3, 1.3, 1.4].map((x) => x * s), 6));
  }

  const BUILDERS = {
    arrow(scale) {
      const u = scale / 9.35;
      const verts = rotatePts(
        [{ x: 62 * u, y: 8 * u }, { x: 261 * u, y: 167 * u }, { x: 144 * u, y: 167 * u }, { x: 72 * u, y: 258 * u }],
        -5,
      );
      const poly = buildFilleted(verts, [21 * u, 21 * u, 34 * u, 21 * u], 8);
      const tip = poly[4];
      const re = poly.slice(4).concat(poly.slice(0, 4)).map((p) => ({ x: p.x - tip.x, y: p.y - tip.y }));
      const out = finalizeShape(re, true);
      out[0] = { x: 0, y: 0 };
      return out;
    },
    pointer(s) {
      const v = [
        { x: -2.5 * s, y: 0 }, { x: 2.5 * s, y: 0 }, { x: 2.5 * s, y: 7.2 * s },
        { x: 9.6 * s, y: 8.2 * s }, { x: 8.2 * s, y: 18.6 * s }, { x: -2 * s, y: 18.6 * s },
        { x: -7.8 * s, y: 12 * s }, { x: -4.6 * s, y: 8.8 * s }, { x: -2.5 * s, y: 10.4 * s },
      ];
      return finalizeShape(buildFilleted(v, [2.4, 2.4, 1.6, 3.2, 4.2, 4.0, 2.5, 1.8, 1.4].map((x) => x * s), 7));
    },
    grab(s) {
      const v = [
        { x: -5.6 * s, y: -1 * s }, { x: -5.6 * s, y: -8.8 * s }, { x: -3.2 * s, y: -8.8 * s },
        { x: -2.7 * s, y: -4.4 * s }, { x: -2.2 * s, y: -10.2 * s }, { x: 0.2 * s, y: -10.2 * s },
        { x: 0.7 * s, y: -4.4 * s }, { x: 1.2 * s, y: -9.6 * s }, { x: 3.5 * s, y: -9.6 * s },
        { x: 3.9 * s, y: -4 * s }, { x: 4.4 * s, y: -7.8 * s }, { x: 6.7 * s, y: -7.4 * s },
        { x: 7.4 * s, y: 1.8 * s }, { x: 4.8 * s, y: 8.4 * s }, { x: -3.2 * s, y: 8.4 * s },
        { x: -6 * s, y: 4.8 * s }, { x: -9.8 * s, y: 0.2 * s }, { x: -7.8 * s, y: -2 * s },
      ];
      const r = [0.8, 1.1, 1.1, 0.5, 1.1, 1.1, 0.5, 1.05, 1.05, 0.5, 1.05, 1.05, 2.4, 3.2, 3.2, 2.0, 1.2, 1.2].map((x) => x * s);
      return finalizeShape(buildFilleted(v, r, 6));
    },
    grabbing(s) {
      const v = [
        { x: -5.6 * s, y: -1.6 * s }, { x: -5.4 * s, y: -5.6 * s }, { x: -3.1 * s, y: -5.8 * s },
        { x: -2.7 * s, y: -3.9 * s }, { x: -2.2 * s, y: -6.2 * s }, { x: 0.2 * s, y: -6.2 * s },
        { x: 0.6 * s, y: -3.9 * s }, { x: 1.1 * s, y: -5.9 * s }, { x: 3.4 * s, y: -5.8 * s },
        { x: 3.8 * s, y: -3.7 * s }, { x: 4.2 * s, y: -5 * s }, { x: 6.4 * s, y: -4.6 * s },
        { x: 6.8 * s, y: 2 * s }, { x: 4.4 * s, y: 7 * s }, { x: -3 * s, y: 7 * s },
        { x: -6.8 * s, y: 3.6 * s }, { x: -7.6 * s, y: 0.4 * s }, { x: -6.6 * s, y: -1.4 * s },
      ];
      const r = [0.8, 1.05, 1.05, 0.45, 1.05, 1.05, 0.45, 1.05, 1.05, 0.45, 1.0, 1.0, 2.4, 3.0, 3.0, 1.8, 1.5, 1.1].map((x) => x * s);
      return finalizeShape(buildFilleted(v, r, 6));
    },
    text(s) {
      const v = [
        { x: -5.2 * s, y: -9.2 * s }, { x: 5.2 * s, y: -9.2 * s }, { x: 5.2 * s, y: -5.8 * s },
        { x: 1.9 * s, y: -5.8 * s }, { x: 1.9 * s, y: 5.8 * s }, { x: 5.2 * s, y: 5.8 * s },
        { x: 5.2 * s, y: 9.2 * s }, { x: -5.2 * s, y: 9.2 * s }, { x: -5.2 * s, y: 5.8 * s },
        { x: -1.9 * s, y: 5.8 * s }, { x: -1.9 * s, y: -5.8 * s }, { x: -5.2 * s, y: -5.8 * s },
      ];
      return finalizeShape(buildFilleted(v, 1.5 * s, 6));
    },
    crosshair(s) {
      const a = 8.6 * s, w = 2.4 * s;
      const v = [
        { x: -w, y: -a }, { x: w, y: -a }, { x: w, y: -w }, { x: a, y: -w }, { x: a, y: w }, { x: w, y: w },
        { x: w, y: a }, { x: -w, y: a }, { x: -w, y: w }, { x: -a, y: w }, { x: -a, y: -w }, { x: -w, y: -w },
      ];
      return finalizeShape(buildFilleted(v, [2.2, 2.2, 1.9, 2.2, 2.2, 1.9, 2.2, 2.2, 1.9, 2.2, 2.2, 1.9].map((x) => x * s), 6));
    },
    not_allowed(s) {
      const a = 8.4 * s, w = 2.4 * s;
      const v = rotatePts([
        { x: -w, y: -a }, { x: w, y: -a }, { x: w, y: -w }, { x: a, y: -w }, { x: a, y: w }, { x: w, y: w },
        { x: w, y: a }, { x: -w, y: a }, { x: -w, y: w }, { x: -a, y: w }, { x: -a, y: -w }, { x: -w, y: -w },
      ], 45);
      return finalizeShape(buildFilleted(v, [2.2, 2.2, 1.9, 2.2, 2.2, 1.9, 2.2, 2.2, 1.9, 2.2, 2.2, 1.9].map((x) => x * s), 6));
    },
    resize_h: (s) => buildResize(s, 0),
    resize_v: (s) => buildResize(s, 90),
    resize_nwse: (s) => buildResize(s, 45),
    resize_nesw: (s) => buildResize(s, -45),
    wait(s) {
      const r = 8.4 * s;
      return finalizeShape(Array.from({ length: NUM_SAMPLES }, (_, i) => {
        const a = (2 * Math.PI * i) / NUM_SAMPLES;
        return { x: Math.cos(a) * r, y: Math.sin(a) * r };
      }));
    },
    progress: (s) => BUILDERS.arrow(s),
  };

  const UNIT_STATES = {};
  Object.keys(BUILDERS).forEach((k) => { UNIT_STATES[k] = BUILDERS[k](1.0); });

  function buildSmoothSpine(localNodes, maxLen, blend) {
    if (localNodes.length < 2 || blend <= 1e-4) return [[{ x: 0, y: 0 }], 0];
    const cum = [0];
    let rawLen = 0;
    for (let i = 0; i < localNodes.length - 1; i++) {
      rawLen += Math.hypot(localNodes[i + 1].x - localNodes[i].x, localNodes[i + 1].y - localNodes[i].y);
      cum.push(rawLen);
    }
    if (rawLen < 0.8) return [[{ x: 0, y: 0 }], 0];
    const effLen = maxLen * Math.tanh(rawLen / Math.max(maxLen, 1)) * blend;
    if (effLen < 0.8) return [[{ x: 0, y: 0 }], 0];
    const k = 9, ratio = effLen / rawLen;
    let spine = [{ x: 0, y: 0 }];
    let seg = 0;
    for (let i = 1; i < k; i++) {
      const target = (i / (k - 1)) * rawLen;
      while (seg < localNodes.length - 2 && cum[seg + 1] < target) seg++;
      const lt = Math.max(0, Math.min(1, (target - cum[seg]) / Math.max(cum[seg + 1] - cum[seg], 1e-6)));
      const p = lerpPt(localNodes[seg], localNodes[seg + 1], lt);
      spine.push({ x: p.x * ratio, y: p.y * ratio });
    }
    for (let pass = 0; pass < 2; pass++) {
      const sm = [spine[0]];
      for (let i = 1; i < k - 1; i++) {
        sm.push({
          x: spine[i].x + (0.5 * (spine[i - 1].x + spine[i + 1].x) - spine[i].x) * 0.35,
          y: spine[i].y + (0.5 * (spine[i - 1].y + spine[i + 1].y) - spine[i].y) * 0.35,
        });
      }
      sm.push(spine[k - 1]);
      spine = sm;
    }
    const maxTurn = 0.52;
    const cl = [spine[0], spine[1]];
    let prevAng = Math.atan2(spine[1].y - spine[0].y, spine[1].x - spine[0].x);
    for (let i = 2; i < k; i++) {
      const dx = spine[i].x - spine[i - 1].x, dy = spine[i].y - spine[i - 1].y;
      const sd = Math.hypot(dx, dy);
      if (sd < 1e-5) { cl.push({ ...cl[cl.length - 1] }); continue; }
      let ang = Math.atan2(dy, dx);
      const diff = (((ang - prevAng + Math.PI) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
      if (diff > maxTurn) ang = prevAng + maxTurn;
      else if (diff < -maxTurn) ang = prevAng - maxTurn;
      cl.push({ x: cl[cl.length - 1].x + Math.cos(ang) * sd, y: cl[cl.length - 1].y + Math.sin(ang) * sd });
      prevAng = ang;
    }
    return [cl, effLen];
  }

  function buildCurvedBlob(localNodes, dirX, dirY, maxStretch, blend, scale) {
    const [spine, spineLen] = buildSmoothSpine(localNodes, maxStretch, blend);
    const headR = (6.3 * scale) / Math.sqrt(1 + 0.16 * (spineLen / Math.max(22 * scale, 1)));
    if (spine.length < 2 || spineLen < 1.2) {
      return Array.from({ length: NUM_SAMPLES }, (_, i) => {
        const a = CANONICAL_START_ANGLE + (2 * Math.PI * i) / NUM_SAMPLES;
        return { x: Math.cos(a) * headR, y: Math.sin(a) * headR };
      });
    }
    const k = spine.length;
    const fb = normalize(dirX, dirY, [-0.65, -0.76]);
    const fwds = [];
    for (let i = 0; i < k; i++) {
      if (i === 0) {
        let [fx, fy] = normalize(spine[0].x - spine[1].x, spine[0].y - spine[1].y, fb);
        const w = Math.min(1, spineLen / Math.max(8 * scale, 1));
        [fx, fy] = normalize(fx * w + fb[0] * (1 - w), fy * w + fb[1] * (1 - w), fb);
        fwds.push([fx, fy]);
      } else if (i === k - 1) {
        fwds.push(normalize(spine[k - 2].x - spine[k - 1].x, spine[k - 2].y - spine[k - 1].y, fwds[fwds.length - 1]));
      } else {
        fwds.push(normalize(spine[i - 1].x - spine[i + 1].x, spine[i - 1].y - spine[i + 1].y, fwds[fwds.length - 1]));
      }
    }
    const rights = fwds.map(([fx, fy]) => [-fy, fx]);
    const radii = Array.from({ length: k }, (_, i) => headR * (1 - 0.62 * Math.pow(i / (k - 1), 1.15)));
    const poly = [];
    const [fx0, fy0] = fwds[0], [rx0, ry0] = rights[0], r0 = radii[0];
    for (let s = 0; s <= 5; s++) {
      const a = (0.5 * Math.PI * s) / 5;
      poly.push({ x: spine[0].x + (Math.cos(a) * fx0 + Math.sin(a) * rx0) * r0, y: spine[0].y + (Math.cos(a) * fy0 + Math.sin(a) * ry0) * r0 });
    }
    for (let i = 1; i < k; i++) poly.push({ x: spine[i].x + rights[i][0] * radii[i], y: spine[i].y + rights[i][1] * radii[i] });
    const [bx, by] = [-fwds[k - 1][0], -fwds[k - 1][1]], [rxl, ryl] = rights[k - 1], rl = radii[k - 1];
    for (let s = 1; s < 6; s++) {
      const a = (Math.PI * s) / 6;
      poly.push({ x: spine[k - 1].x + (Math.cos(a) * rxl + Math.sin(a) * bx) * rl, y: spine[k - 1].y + (Math.cos(a) * ryl + Math.sin(a) * by) * rl });
    }
    for (let i = k - 1; i > 0; i--) poly.push({ x: spine[i].x - rights[i][0] * radii[i], y: spine[i].y - rights[i][1] * radii[i] });
    for (let s = 0; s < 5; s++) {
      const a = -0.5 * Math.PI + (0.5 * Math.PI * s) / 5;
      poly.push({ x: spine[0].x + (Math.cos(a) * fx0 + Math.sin(a) * rx0) * r0, y: spine[0].y + (Math.cos(a) * fy0 + Math.sin(a) * ry0) * r0 });
    }
    const phi = Math.atan2(fy0, fx0);
    return resampleClosed(poly, NUM_SAMPLES, (((CANONICAL_START_ANGLE - phi) / (2 * Math.PI)) % 1 + 1) % 1);
  }

  function traceCatmullRom(ctx, pts) {
    const n = pts.length;
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 0; i < n; i++) {
      const p0 = pts[(i - 1 + n) % n], p1 = pts[i], p2 = pts[(i + 1) % n], p3 = pts[(i + 2) % n];
      ctx.bezierCurveTo(
        p1.x + (p2.x - p0.x) / 6, p1.y + (p2.y - p0.y) / 6,
        p2.x - (p3.x - p1.x) / 6, p2.y - (p3.y - p1.y) / 6,
        p2.x, p2.y,
      );
    }
    ctx.closePath();
  }

  function resolvePalette(cfg) {
    if (cfg.theme === 'custom') {
      return {
        fill: cfg.custom_fill_rgba || [16, 18, 24, 255],
        outline: cfg.custom_outline_rgba || [255, 255, 255, 255],
        shadow: cfg.custom_shadow_rgba || [0, 0, 0, 56],
        ripple: cfg.custom_ripple_rgba || [56, 148, 255, 190],
      };
    }
    return PRESET_THEMES[cfg.theme] || PRESET_THEMES.dark;
  }

  class FluidSandboxActor {
    constructor(x = 160, y = 100) {
      this.x = x; this.y = y;
      this.state = 'arrow';
      this.blended = UNIT_STATES.arrow.map((p) => ({ ...p }));
      this.nodes = Array.from({ length: NUM_SPINE_NODES }, () => ({ x, y }));
      this.history = [{ t: performance.now() / 1000, x, y }];
      this.lastMoveTime = performance.now() / 1000;
      this.velX = 0; this.velY = 0;
      this.dirX = -0.65; this.dirY = -0.76;
      this.speed = 0; this.morph = 0; this.blur = 0;
      this.leftDown = false; this.squish = 1; this.squishVel = 0;
      this.ripples = []; this.haloFade = 0;
    }

    triggerRipple(button, cfg) {
      if (this.ripples.length >= 4) this.ripples.shift();
      const pal = resolvePalette(cfg);
      const col = cfg.presentation_mode
        ? (button === 'right' ? cfg.right_ripple_rgba : cfg.left_ripple_rgba)
        : (button === 'right' ? cfg.right_ripple_rgba : pal.ripple);
      this.ripples.push({ x: this.x, y: this.y, p: 0, col });
      this.squishVel -= 3.8;
    }

    setTarget(x, y) {
      const now = performance.now() / 1000;
      if (x !== this.x || y !== this.y) {
        this.x = x; this.y = y;
        this.lastMoveTime = now;
        this.history.push({ t: now, x, y });
      }
    }

    step(dt, cfg) {
      const now = performance.now() / 1000;
      const cdt = Math.max(0.001, Math.min(0.05, dt));
      while (this.history.length > 2 && now - this.history[0].t > 0.032) this.history.shift();
      let tvx = 0, tvy = 0;
      if (now - this.lastMoveTime <= 0.022 && this.history.length >= 2) {
        const h0 = this.history[0], h1 = this.history[this.history.length - 1];
        const span = Math.max(h1.t - h0.t, 0.005);
        tvx = (h1.x - h0.x) / span; tvy = (h1.y - h0.y) / span;
      }
      const va = 1 - Math.exp(-cdt / (tvx || tvy ? 0.015 : 0.011));
      this.velX += (tvx - this.velX) * va;
      this.velY += (tvy - this.velY) * va;
      this.speed = Math.hypot(this.velX, this.velY);
      if (this.speed > 28) { this.dirX = this.velX / this.speed; this.dirY = this.velY / this.speed; }

      this.nodes[0].x = this.x; this.nodes[0].y = this.y;
      let lTau = 0.0046 * (0.45 + 0.55 * cfg.stretchiness);
      if (this.speed < cfg.threshold_speed) lTau /= 1.15 * cfg.morph_speed;
      const la = 1 - Math.exp(-cdt / Math.max(0.0015, lTau));
      for (let i = 1; i < NUM_SPINE_NODES; i++) {
        this.nodes[i].x += (this.nodes[i - 1].x - this.nodes[i].x) * la;
        this.nodes[i].y += (this.nodes[i - 1].y - this.nodes[i].y) * la;
      }

      const reqState = cfg.forced_state && cfg.forced_state !== 'auto' ? cfg.forced_state : 'arrow';
      this.state = reqState === 'grab' && this.leftDown ? 'grabbing' : reqState;
      const tgtPts = UNIT_STATES[this.state] || UNIT_STATES.arrow;
      const sa = 1 - Math.exp(-cdt / (0.036 / cfg.morph_speed));
      for (let i = 0; i < NUM_SAMPLES; i++) {
        this.blended[i].x += (tgtPts[i].x - this.blended[i].x) * sa;
        this.blended[i].y += (tgtPts[i].y - this.blended[i].y) * sa;
      }

      const fullSpeed = cfg.threshold_speed + 820;
      let tm = 0;
      if (this.speed > cfg.threshold_speed) {
        const rt = Math.max(0, Math.min(1, (this.speed - cfg.threshold_speed) / Math.max(fullSpeed - cfg.threshold_speed, 1)));
        tm = rt * rt * (3 - 2 * rt);
      }
      this.morph += (tm - this.morph) * (1 - Math.exp(-cdt / ((tm >= this.morph ? 0.036 : 0.052) / cfg.morph_speed)));
      if (this.morph < 0.001 && tm === 0) this.morph = 0;

      let tb = 0;
      if (cfg.blur_strength > 0.01 && this.speed > cfg.threshold_speed * 0.65) {
        tb = Math.max(0, Math.min(1, (this.speed - cfg.threshold_speed * 0.65) / 1450)) * Math.min(2, cfg.blur_strength);
      }
      this.blur += (tb - this.blur) * (1 - Math.exp(-cdt / (tb >= this.blur ? 0.022 : 0.032)));
      if (this.blur < 0.01 && tb === 0) this.blur = 0;

      const sqT = this.leftDown && cfg.click_squish ? 0.85 : 1;
      this.squishVel += ((sqT - this.squish) * 440 - this.squishVel * 26) * cdt;
      this.squish += this.squishVel * cdt;
      this.haloFade += ((cfg.presentation_mode ? 1 : 0) - this.haloFade) * (1 - Math.exp(-cdt / 0.1));
      for (const r of this.ripples) r.p += cdt / 0.42;
      this.ripples = this.ripples.filter((r) => r.p < 1);
    }

    draw(ctx, cfg) {
      const s = cfg.cursor_scale * 1.18;
      const pal = resolvePalette(cfg);
      const dynScale = s * this.squish;
      const localNodes = this.nodes.map((n) => ({ x: n.x - this.x, y: n.y - this.y }));

      // 1. Halo
      if (this.haloFade > 0.01) {
        const hr = Math.min(72, cfg.halo_radius * s * 1.1);
        const hc = cfg.halo_color_rgba || [255, 224, 102, 255];
        const a = (hc[3] / 255) * cfg.halo_opacity * this.haloFade;
        const g = ctx.createRadialGradient(this.x, this.y, 1, this.x, this.y, hr);
        g.addColorStop(0, `rgba(${hc[0]},${hc[1]},${hc[2]},${a})`);
        g.addColorStop(0.6, `rgba(${hc[0]},${hc[1]},${hc[2]},${a * 0.45})`);
        g.addColorStop(1, `rgba(${hc[0]},${hc[1]},${hc[2]},0)`);
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(this.x, this.y, hr, 0, Math.PI * 2); ctx.fill();
      }

      // 2. Click ripples
      for (const r of this.ripples) {
        const e = 1 - Math.pow(1 - r.p, 2.2);
        const rad = (5 + 26 * e) * s;
        const a = (r.col[3] / 255) * (1 - r.p);
        if (a > 0.015) {
          ctx.strokeStyle = rgba(r.col, a);
          ctx.lineWidth = 2.1 * s;
          ctx.beginPath(); ctx.arc(r.x, r.y, rad, 0, Math.PI * 2); ctx.stroke();
        }
      }

      // 3. Single continuous 64-sample Catmull-Rom morphing shape
      const basePts = this.blended.map((p) => ({ x: p.x * dynScale, y: p.y * dynScale }));
      const m = this.morph * this.morph * (3 - 2 * this.morph);
      const finalPts = m <= 0.0005
        ? basePts
        : buildCurvedBlob(localNodes, this.dirX, this.dirY, Math.min(132, 82 * cfg.stretchiness * s), m, dynScale)
            .map((bp, i) => lerpPt(basePts[i], bp, m));

      ctx.save();
      ctx.globalAlpha = Math.max(0.25, Math.min(1, cfg.cursor_opacity ?? 1));
      ctx.translate(this.x, this.y);
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

      // Directional 6-pass shutter blur
      if (this.blur > 0.015) {
        const reach = Math.min(28, 12.5 * this.blur * s);
        const ref = localNodes[Math.min(3, localNodes.length - 1)];
        const rl = Math.hypot(ref.x, ref.y);
        const bx = rl > 1.5 ? ref.x / rl : -this.dirX;
        const by = rl > 1.5 ? ref.y / rl : -this.dirY;
        const intensity = Math.min(1, this.blur);
        for (let step = 6; step >= 1; step--) {
          const frac = step / 6;
          const a = 0.22 * intensity * Math.pow(1 - frac * 0.78, 1.5);
          if (a < 0.01) continue;
          ctx.save();
          ctx.translate(bx * reach * frac, by * reach * frac);
          traceCatmullRom(ctx, finalPts);
          ctx.fillStyle = rgba(pal.fill, a);
          ctx.strokeStyle = rgba(pal.outline, a);
          ctx.lineWidth = 2.6 * s;
          ctx.fill(); ctx.stroke();
          ctx.restore();
        }
      }

      // Soft drop shadow
      ctx.save();
      ctx.translate(0.6 * s, 1.35 * s);
      traceCatmullRom(ctx, finalPts);
      ctx.fillStyle = rgba(pal.shadow, (pal.shadow[3] / 255) * 0.7);
      ctx.strokeStyle = rgba(pal.shadow);
      ctx.lineWidth = 2.8 * s;
      ctx.fill(); ctx.stroke();
      ctx.restore();

      // Main morphing body
      traceCatmullRom(ctx, finalPts);
      ctx.fillStyle = rgba(pal.fill);
      ctx.strokeStyle = rgba(pal.outline, Math.max(0.76, (pal.outline[3] / 255) - this.blur * 0.08));
      ctx.lineWidth = 2.2 * s;
      ctx.fill(); ctx.stroke();

      // Rotating spinner for wait / progress
      if ((this.state === 'wait' || this.state === 'progress') && this.morph < 0.75) {
        const fade = Math.max(0, 1 - this.morph * 1.4);
        const t = performance.now() / 1000;
        const startRad = t * Math.PI * 2;
        const spanRad = ((90 + 95 * (0.5 + 0.5 * Math.sin(t * 3.6))) * Math.PI) / 180;
        let cx = 0, cy = 0, rad = 4.6 * dynScale, lw = 2.1 * s;
        if (this.state === 'progress') {
          cx = 12.2 * s; cy = 14.8 * s; rad = 2.75 * s; lw = 1.65 * s;
          ctx.beginPath(); ctx.arc(cx, cy, 5.1 * s, 0, Math.PI * 2);
          ctx.fillStyle = rgba(pal.fill, fade);
          ctx.strokeStyle = rgba(pal.outline, fade * 0.95);
          ctx.lineWidth = 1.5 * s;
          ctx.fill(); ctx.stroke();
        }
        ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2);
        ctx.strokeStyle = rgba(pal.outline, 0.24 * fade); ctx.lineWidth = lw * 0.85; ctx.stroke();
        ctx.beginPath(); ctx.arc(cx, cy, rad, startRad, startRad + spanRad);
        ctx.strokeStyle = rgba(pal.outline, fade); ctx.lineWidth = lw; ctx.stroke();
      }
      ctx.restore();
    }
  }

  window.FluidSandboxEngine = { FluidSandboxActor, resolvePalette, PRESET_THEMES };
})();
