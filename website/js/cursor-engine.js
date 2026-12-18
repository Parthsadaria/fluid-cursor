(function (FluidSite) {
  'use strict';

  const { THEMES, rgba } = FluidSite;

  const NUM_SAMPLES = 64;
  const CANONICAL_START_ANGLE = (-122 * Math.PI) / 180;
  const NUM_SPINE_NODES = 8;

  const lerpPt = (a, b, t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
  const normalize = (x, y, fb) => {
    const d = Math.hypot(x, y);
    return d < 1e-5 ? fb : [x / d, y / d];
  };

  function signedArea(poly) {
    let a = 0;
    for (let i = 0; i < poly.length; i++) {
      const p1 = poly[i];
      const p2 = poly[(i + 1) % poly.length];
      a += p1.x * p2.y - p2.x * p1.y;
    }
    return 0.5 * a;
  }

  const ensureCW = (poly) => (signedArea(poly) < 0 ? poly.slice().reverse() : poly);

  function rotatePts(pts, deg) {
    const r = (deg * Math.PI) / 180;
    const c = Math.cos(r);
    const s = Math.sin(r);
    return pts.map((p) => ({ x: p.x * c - p.y * s, y: p.x * s + p.y * c }));
  }

  function resampleClosed(poly, num = NUM_SAMPLES, startFrac = 0) {
    const m = poly.length;
    if (m < 3) return Array.from({ length: num }, () => ({ x: 0, y: 0 }));
    const cum = [0];
    let total = 0;
    for (let i = 0; i < m; i++) {
      const p1 = poly[i];
      const p2 = poly[(i + 1) % m];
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
    let cx = 0;
    let cy = 0;
    for (const p of samples) { cx += p.x; cy += p.y; }
    cx /= n;
    cy /= n;
    let bestIdx = 0;
    let bestDiff = Infinity;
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
      const curr = verts[i];
      const prev = verts[(i - 1 + nv) % nv];
      const next = verts[(i + 1) % nv];
      const lenIn = Math.hypot(prev.x - curr.x, prev.y - curr.y);
      const lenOut = Math.hypot(next.x - curr.x, next.y - curr.y);
      if (lenIn < 1e-5 || lenOut < 1e-5 || rList[i] <= 1e-4) {
        poly.push(curr);
        continue;
      }
      const uxIn = (prev.x - curr.x) / lenIn;
      const uyIn = (prev.y - curr.y) / lenIn;
      const uxOut = (next.x - curr.x) / lenOut;
      const uyOut = (next.y - curr.y) / lenOut;
      const dot = Math.max(-0.9999, Math.min(0.9999, uxIn * uxOut + uyIn * uyOut));
      if (dot < -0.998) { poly.push(curr); continue; }
      const ht = 0.5 * Math.acos(dot);
      const tanHt = Math.max(1e-4, Math.tan(ht));
      const sinHt = Math.max(1e-4, Math.sin(ht));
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

  const STATE_BUILDERS = {
    arrow(scale) {
      const u = scale / 9.35;
      const verts = rotatePts(
        [{ x: 62 * u, y: 8 * u }, { x: 261 * u, y: 167 * u }, { x: 144 * u, y: 167 * u }, { x: 72 * u, y: 258 * u }],
        -5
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
    resize_h(s) { return buildResize(s, 0); },
    resize_v(s) { return buildResize(s, 90); },
    resize_nwse(s) { return buildResize(s, 45); },
    resize_nesw(s) { return buildResize(s, -45); },
    wait(s) {
      const r = 8.4 * s;
      return finalizeShape(Array.from({ length: NUM_SAMPLES }, (_, i) => {
        const a = (2 * Math.PI * i) / NUM_SAMPLES;
        return { x: Math.cos(a) * r, y: Math.sin(a) * r };
      }));
    },
    progress(s) { return STATE_BUILDERS.arrow(s); },
  };

  const UNIT_STATES = {};
  Object.keys(STATE_BUILDERS).forEach((k) => { UNIT_STATES[k] = STATE_BUILDERS[k](1.0); });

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

    const k = 9;
    const ratio = effLen / rawLen;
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
      const dx = spine[i].x - spine[i - 1].x;
      const dy = spine[i].y - spine[i - 1].y;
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
      const p0 = pts[(i - 1 + n) % n];
      const p1 = pts[i];
      const p2 = pts[(i + 1) % n];
      const p3 = pts[(i + 2) % n];
      ctx.bezierCurveTo(
        p1.x + (p2.x - p0.x) / 6, p1.y + (p2.y - p0.y) / 6,
        p2.x - (p3.x - p1.x) / 6, p2.y - (p3.y - p1.y) / 6,
        p2.x, p2.y
      );
    }
    ctx.closePath();
  }

  class FluidCursorActor {
    constructor(x = 0, y = 0, scaleMul = 1.0) {
      this.x = x; this.y = y; this.scaleMul = scaleMul;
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
    triggerRipple(button = 'left') {
      if (this.ripples.length >= 4) this.ripples.shift();
      this.ripples.push({ x: this.x, y: this.y, p: 0, button });
    }
    teleport(x, y) {
      this.x = x; this.y = y;
      this.nodes.forEach((n) => { n.x = x; n.y = y; });
      this.history = [{ t: performance.now() / 1000, x, y }];
      this.velX = 0; this.velY = 0; this.morph = 0; this.blur = 0;
    }
    setTarget(x, y) {
      const now = performance.now() / 1000;
      if (x !== this.x || y !== this.y) {
        this.x = x; this.y = y;
        this.lastMoveTime = now;
        this.history.push({ t: now, x, y });
      }
    }
    step(dt, cfg, overrideScale) {
      const now = performance.now() / 1000;
      const cdt = Math.max(0.001, Math.min(0.05, dt));
      while (this.history.length > 2 && now - this.history[0].t > 0.032) this.history.shift();
      let tvx = 0, tvy = 0;
      if (now - this.lastMoveTime <= 0.022 && this.history.length >= 2) {
        const h0 = this.history[0], h1 = this.history[this.history.length - 1];
        const span = Math.max(h1.t - h0.t, 0.005);
        tvx = (h1.x - h0.x) / span; tvy = (h1.y - h0.y) / span;
      }
      const va = 1 - Math.exp(-cdt / (tvx || tvy ? 0.016 : 0.012));
      this.velX += (tvx - this.velX) * va; this.velY += (tvy - this.velY) * va;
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

      const tgtState = this.state === 'grab' && this.leftDown ? 'grabbing' : this.state;
      const tgtPts = UNIT_STATES[tgtState] || UNIT_STATES.arrow;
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
      this.squishVel += ((sqT - this.squish) * 460 - this.squishVel * 28) * cdt;
      this.squish += this.squishVel * cdt;
      this.haloFade += ((cfg.presentation_mode ? 1 : 0) - this.haloFade) * (1 - Math.exp(-cdt / 0.1));
      for (const r of this.ripples) r.p += cdt / 0.34;
      this.ripples = this.ripples.filter((r) => r.p < 1);
      this._effScale = (overrideScale || cfg.cursor_scale) * this.scaleMul;
    }
    draw(ctx, cfg) {
      const s = this._effScale || cfg.cursor_scale * this.scaleMul;
      const pal = THEMES[cfg.theme] || THEMES.dark;
      const dynScale = s * this.squish;
      const localNodes = this.nodes.map((n) => ({ x: n.x - this.x, y: n.y - this.y }));

      if (this.haloFade > 0.02) {
        const hr = 26 * s;
        const g = ctx.createRadialGradient(this.x, this.y, 2, this.x, this.y, hr);
        g.addColorStop(0, `rgba(255, 208, 0, ${0.38 * this.haloFade})`);
        g.addColorStop(0.65, `rgba(255, 208, 0, ${0.15 * this.haloFade})`);
        g.addColorStop(1, 'rgba(255, 208, 0, 0)');
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(this.x, this.y, hr, 0, Math.PI * 2); ctx.fill();
      }

      for (const r of this.ripples) {
        const e = 1 - Math.pow(1 - r.p, 2.2);
        const rad = (5 + 28 * e) * s;
        const col = r.button === 'right' ? pal.rippleRight : pal.rippleLeft;
        const a = col[3] * (1 - r.p);
        if (a > 0.02) {
          if (r.button === 'left') {
            ctx.strokeStyle = `rgba(11, 11, 13, ${a * 0.28})`;
            ctx.lineWidth = 3.6 * s;
            ctx.beginPath(); ctx.arc(r.x, r.y, rad, 0, Math.PI * 2); ctx.stroke();
          }
          ctx.strokeStyle = rgba(col, a);
          ctx.lineWidth = 2.2 * s;
          ctx.beginPath(); ctx.arc(r.x, r.y, rad, 0, Math.PI * 2); ctx.stroke();
        }
      }

      const basePts = this.blended.map((p) => ({ x: p.x * dynScale, y: p.y * dynScale }));
      const m = this.morph * this.morph * (3 - 2 * this.morph);
      const finalPts =
        m <= 0.0005
          ? basePts
          : buildCurvedBlob(localNodes, this.dirX, this.dirY, Math.min(132, 82 * cfg.stretchiness * s), m, dynScale).map((bp, i) => lerpPt(basePts[i], bp, m));

      ctx.save();
      ctx.translate(this.x, this.y);
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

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

      ctx.save();
      ctx.translate(0.6 * s, 1.35 * s);
      traceCatmullRom(ctx, finalPts);
      ctx.fillStyle = rgba(pal.shadow, pal.shadow[3] * 0.7);
      ctx.strokeStyle = rgba(pal.shadow, pal.shadow[3]);
      ctx.lineWidth = 2.8 * s;
      ctx.fill(); ctx.stroke();
      ctx.restore();

      traceCatmullRom(ctx, finalPts);
      ctx.fillStyle = rgba(pal.fill);
      ctx.strokeStyle = rgba(pal.outline, Math.max(0.76, pal.outline[3] - this.blur * 0.08));
      ctx.lineWidth = 2.2 * s;
      ctx.fill(); ctx.stroke();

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

  function fitCanvas(canvas) {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, width: rect.width, height: rect.height };
  }

  FluidSite.lerpPt = lerpPt;
  FluidSite.UNIT_STATES = UNIT_STATES;
  FluidSite.buildCurvedBlob = buildCurvedBlob;
  FluidSite.traceCatmullRom = traceCatmullRom;
  FluidSite.FluidCursorActor = FluidCursorActor;
  FluidSite.fitCanvas = fitCanvas;
})((window.FluidSite = window.FluidSite || {}));
