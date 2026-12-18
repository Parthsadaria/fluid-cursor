(function (FluidSite) {
  'use strict';

  const {
    THEMES,
    appConfig,
    rgba,
    showToast,
    buildConfigJson,
    saveFile,
    lerpPt,
    UNIT_STATES,
    buildCurvedBlob,
    traceCatmullRom,
    FluidCursorActor,
    fitCanvas,
  } = FluidSite;

  const STATE_META = [
    { id: 'arrow', name: 'Pointer', tag: 'Everyday', offX: -8, offY: -10 },
    { id: 'pointer', name: 'Link Hand', tag: 'Buttons', offX: -2, offY: -12 },
    { id: 'grab', name: 'Open Hand', tag: 'Drag & pan', offX: 0, offY: 0 },
    { id: 'grabbing', name: 'Holding', tag: 'Click & hold', offX: 0, offY: 0 },
    { id: 'text', name: 'Text Bar', tag: 'Typing', offX: 0, offY: 0 },
    { id: 'crosshair', name: 'Precision', tag: 'Selecting', offX: 0, offY: 0 },
    { id: 'not_allowed', name: 'Blocked', tag: 'Unavailable', offX: 0, offY: 0 },
    { id: 'resize_h', name: 'Side Resize', tag: 'Window edge', offX: 0, offY: 0 },
    { id: 'resize_v', name: 'Tall Resize', tag: 'Top & bottom', offX: 0, offY: 0 },
    { id: 'resize_nwse', name: 'Corner ↘', tag: 'Diagonal', offX: 0, offY: 0 },
    { id: 'resize_nesw', name: 'Corner ↗', tag: 'Diagonal', offX: 0, offY: 0 },
    { id: 'wait', name: 'Loading', tag: 'Spinning ring', offX: 0, offY: 0 },
    { id: 'progress', name: 'Working', tag: 'Mini badge', offX: -10, offY: -10 },
  ];

  function drawClassicWindowsArrow(ctx, x, y, scale) {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(0, 19); ctx.lineTo(4.6, 14.8);
    ctx.lineTo(7.8, 22); ctx.lineTo(10.8, 20.6); ctx.lineTo(7.6, 13.5);
    ctx.lineTo(13.5, 13.2); ctx.closePath();
    ctx.fillStyle = '#FFFFFF';
    ctx.strokeStyle = '#0B0B0D';
    ctx.lineWidth = 1.6;
    ctx.lineJoin = 'miter';
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }

  function initGlobalCursor(shaders) {
    const globalCanvas = document.getElementById('fluid-cursor-canvas');
    const globalActor = new FluidCursorActor(window.innerWidth * 0.5, window.innerHeight * 0.4, 1.0);
    const heroSpeedEl = document.getElementById('hero-speed-pill');
    const heroSection = shaders.state.heroSection;
    let hasMovedMouse = false;

    function syncGlobalCursorUI() {
      const active = appConfig.global_cursor_enabled && hasMovedMouse;
      document.body.classList.toggle('fluid-cursor-active', active);
      globalCanvas.style.display = appConfig.global_cursor_enabled ? 'block' : 'none';
      const btn = document.getElementById('nav-cursor-toggle');
      const track = document.getElementById('nav-cursor-track');
      if (btn) btn.setAttribute('aria-pressed', String(appConfig.global_cursor_enabled));
      if (track) track.setAttribute('data-on', String(appConfig.global_cursor_enabled));
    }

    if (window.matchMedia('(pointer: fine)').matches) {
      window.addEventListener('mousemove', (e) => {
        if (!hasMovedMouse) {
          hasMovedMouse = true;
          globalActor.teleport(e.clientX, e.clientY);
          syncGlobalCursorUI();
        } else {
          globalActor.setTarget(e.clientX, e.clientY);
        }

        if (heroSection) {
          const hr = heroSection.getBoundingClientRect();
          if (e.clientY >= hr.top && e.clientY <= hr.bottom) {
            const asp = hr.width / Math.max(hr.height, 1);
            shaders.setHeroPointer(
              ((e.clientX - hr.left) / hr.width - 0.5) * asp,
              0.5 - (e.clientY - hr.top) / hr.height
            );
          }
        }

        const hit = e.target && e.target.closest ? e.target.closest('[data-cursor], a, button') : null;
        globalActor.state = hit ? (hit.getAttribute('data-cursor') || 'pointer') : 'arrow';
      }, { passive: true });

      window.addEventListener('mousedown', (e) => {
        if (heroSection) {
          const hr = heroSection.getBoundingClientRect();
          if (e.clientY >= hr.top && e.clientY <= hr.bottom) {
            const asp = hr.width / Math.max(hr.height, 1);
            shaders.triggerHeroPulse(
              ((e.clientX - hr.left) / hr.width - 0.5) * asp,
              0.5 - (e.clientY - hr.top) / hr.height
            );
          }
        }
        if (!appConfig.global_cursor_enabled) return;
        if (e.button === 0) {
          globalActor.leftDown = true;
          if (appConfig.presentation_mode || appConfig.click_ripple) globalActor.triggerRipple('left');
        } else if (e.button === 2 && (appConfig.presentation_mode || appConfig.click_ripple)) {
          globalActor.triggerRipple('right');
        }
      });
      window.addEventListener('mouseup', (e) => { if (e.button === 0) globalActor.leftDown = false; });
      document.addEventListener('mouseleave', () => { hasMovedMouse = false; syncGlobalCursorUI(); });
    }

    document.getElementById('nav-cursor-toggle').addEventListener('click', () => {
      appConfig.global_cursor_enabled = !appConfig.global_cursor_enabled;
      syncGlobalCursorUI();
      showToast(appConfig.global_cursor_enabled ? 'Fluid cursor ON' : 'Normal cursor restored', 'blue');
    });

    return {
      globalActor,
      heroSpeedEl,
      hasMovedMouse: () => hasMovedMouse,
      syncGlobalCursorUI,
      render(dt) {
        if (appConfig.global_cursor_enabled && hasMovedMouse) {
          const { ctx, width, height } = fitCanvas(globalCanvas);
          ctx.clearRect(0, 0, width, height);
          globalActor.step(dt, appConfig);
          globalActor.draw(ctx, appConfig);
        }
      },
    };
  }

  function initCompareSlider() {
    const cmpFrame = document.getElementById('compare-frame');
    const cmpCanvas = document.getElementById('compare-canvas');
    const cmpDivider = document.getElementById('compare-divider');
    const cmpHandle = document.getElementById('compare-handle');
    const cmpFluidActor = new FluidCursorActor(180, 180, 1.35);
    let cmpSplit = 0.5;
    let cmpDragging = false;
    const state = { cmpFrame, visible: false };

    function setCmpSplit(clientX) {
      const r = cmpFrame.getBoundingClientRect();
      cmpSplit = Math.max(0.08, Math.min(0.92, (clientX - r.left) / Math.max(r.width, 1)));
      cmpDivider.style.left = `${cmpSplit * 100}%`;
    }

    cmpHandle.addEventListener('mousedown', (e) => { e.preventDefault(); cmpDragging = true; });
    cmpHandle.addEventListener('touchstart', () => { cmpDragging = true; }, { passive: true });
    window.addEventListener('mousemove', (e) => { if (cmpDragging) setCmpSplit(e.clientX); }, { passive: true });
    window.addEventListener('touchmove', (e) => { if (cmpDragging && e.touches[0]) setCmpSplit(e.touches[0].clientX); }, { passive: true });
    window.addEventListener('mouseup', () => { cmpDragging = false; });
    window.addEventListener('touchend', () => { cmpDragging = false; });

    return {
      state,
      render(dt, clock) {
        if (!state.visible) return;
        const { ctx, width, height } = fitCanvas(cmpCanvas);
        ctx.clearRect(0, 0, width, height);
        const splitX = width * cmpSplit;
        const rx = Math.min(width * 0.34, 240);
        const ry = Math.min(height * 0.28, 92);
        const px = width * 0.5 + Math.sin(clock * 2.3) * rx;
        const py = height * 0.52 + Math.sin(clock * 4.6) * ry * 0.72;

        ctx.save();
        ctx.beginPath(); ctx.rect(0, 0, splitX, height); ctx.clip();
        ctx.fillStyle = '#F3F3F0';
        ctx.fillRect(0, 0, splitX, height);
        ctx.strokeStyle = 'rgba(11, 11, 13, 0.14)';
        ctx.setLineDash([5, 6]);
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        for (let i = 0; i <= 80; i++) {
          const a = (i / 80) * Math.PI * 2;
          const gx = width * 0.5 + Math.sin(a) * rx;
          const gy = height * 0.52 + Math.sin(a * 2) * ry * 0.72;
          if (i === 0) ctx.moveTo(gx, gy); else ctx.lineTo(gx, gy);
        }
        ctx.stroke();
        ctx.setLineDash([]);
        drawClassicWindowsArrow(ctx, px, py, 1.45);
        ctx.restore();

        ctx.save();
        ctx.beginPath(); ctx.rect(splitX, 0, width - splitX, height); ctx.clip();
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(splitX, 0, width - splitX, height);
        ctx.strokeStyle = 'rgba(13, 153, 255, 0.22)';
        ctx.lineWidth = 2;
        ctx.beginPath();
        for (let i = 0; i <= 80; i++) {
          const a = (i / 80) * Math.PI * 2;
          const gx = width * 0.5 + Math.sin(a) * rx;
          const gy = height * 0.52 + Math.sin(a * 2) * ry * 0.72;
          if (i === 0) ctx.moveTo(gx, gy); else ctx.lineTo(gx, gy);
        }
        ctx.stroke();
        cmpFluidActor.setTarget(px, py);
        cmpFluidActor.step(dt, appConfig);
        cmpFluidActor.draw(ctx, appConfig);
        ctx.restore();
      },
    };
  }

  function initPlayground() {
    const pgCanvas = document.getElementById('playground-canvas');
    const pgMorphBar = document.getElementById('pg-morph-bar');
    const pgMorphPct = document.getElementById('pg-morph-pct');
    const pgSpeedTag = document.getElementById('pg-speed-tag');
    const pgActor = new FluidCursorActor(220, 170, 1.35);
    const state = { pgCanvas, visible: false };
    let pgInside = false;
    let pgDemoPath = 'figure8';

    pgCanvas.addEventListener('mouseenter', (e) => {
      pgInside = true;
      const r = pgCanvas.getBoundingClientRect();
      pgActor.teleport(e.clientX - r.left, e.clientY - r.top);
    });
    pgCanvas.addEventListener('mousemove', (e) => {
      pgInside = true;
      const r = pgCanvas.getBoundingClientRect();
      pgActor.setTarget(e.clientX - r.left, e.clientY - r.top);
    }, { passive: true });
    pgCanvas.addEventListener('mousedown', (e) => {
      if (e.button === 0) {
        pgActor.leftDown = true;
        if (appConfig.presentation_mode || appConfig.click_ripple) pgActor.triggerRipple('left');
      } else if (e.button === 2 && (appConfig.presentation_mode || appConfig.click_ripple)) {
        pgActor.triggerRipple('right');
      }
    });
    pgCanvas.addEventListener('contextmenu', (e) => e.preventDefault());
    window.addEventListener('mouseup', (e) => { if (e.button === 0) pgActor.leftDown = false; });
    pgCanvas.addEventListener('mouseleave', () => { pgInside = false; });
    pgCanvas.addEventListener('touchstart', (e) => {
      pgInside = true;
      const r = pgCanvas.getBoundingClientRect();
      pgActor.teleport(e.touches[0].clientX - r.left, e.touches[0].clientY - r.top);
    }, { passive: true });
    pgCanvas.addEventListener('touchmove', (e) => {
      const r = pgCanvas.getBoundingClientRect();
      pgActor.setTarget(e.touches[0].clientX - r.left, e.touches[0].clientY - r.top);
    }, { passive: true });
    pgCanvas.addEventListener('touchend', () => { pgInside = false; });

    document.querySelectorAll('.demo-path-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        pgDemoPath = btn.getAttribute('data-demo-path');
        document.querySelectorAll('.demo-path-btn').forEach((b) => {
          b.className = 'demo-path-btn rounded-full bg-white border border-ink/20 text-ink hover:bg-zinc-200 px-3 py-1 text-xs font-bold transition';
        });
        btn.className = 'demo-path-btn rounded-full bg-ink text-white px-3 py-1 text-xs font-bold transition';
      });
    });

    const slStretch = document.getElementById('sl-stretch');
    const slSnap = document.getElementById('sl-snap');
    const slThresh = document.getElementById('sl-thresh');
    const slSize = document.getElementById('sl-size');
    const slBlur = document.getElementById('sl-blur');
    const valStretch = document.getElementById('val-stretch');
    const valSnap = document.getElementById('val-snap');
    const valThresh = document.getElementById('val-thresh');
    const valSize = document.getElementById('val-size');
    const valBlur = document.getElementById('val-blur');

    function threshWord(v) {
      if (v < 160) return 'Easy';
      if (v < 300) return 'Medium';
      if (v < 450) return 'Fast';
      return 'Very fast';
    }

    function syncSlidersUI() {
      slStretch.value = appConfig.stretchiness;
      slSnap.value = appConfig.morph_speed;
      slThresh.value = appConfig.threshold_speed;
      slSize.value = appConfig.cursor_scale;
      slBlur.value = appConfig.blur_strength;
      valStretch.textContent = `${appConfig.stretchiness.toFixed(1)}x`;
      valSnap.textContent = `${appConfig.morph_speed.toFixed(1)}x`;
      valThresh.textContent = threshWord(appConfig.threshold_speed);
      valSize.textContent = `${appConfig.cursor_scale.toFixed(1)}x`;
      valBlur.textContent = `${appConfig.blur_strength.toFixed(1)}x`;
    }

    slStretch.addEventListener('input', () => { appConfig.stretchiness = parseFloat(slStretch.value); syncSlidersUI(); });
    slSnap.addEventListener('input', () => { appConfig.morph_speed = parseFloat(slSnap.value); syncSlidersUI(); });
    slThresh.addEventListener('input', () => { appConfig.threshold_speed = parseFloat(slThresh.value); syncSlidersUI(); });
    slSize.addEventListener('input', () => { appConfig.cursor_scale = parseFloat(slSize.value); syncSlidersUI(); });
    slBlur.addEventListener('input', () => { appConfig.blur_strength = parseFloat(slBlur.value); syncSlidersUI(); });

    function applyPreset(name) {
      if (name === 'snappy') {
        appConfig.stretchiness = 1.0; appConfig.morph_speed = 1.15;
        appConfig.threshold_speed = 220; appConfig.blur_strength = 1.0;
      } else if (name === 'liquid') {
        appConfig.stretchiness = 1.7; appConfig.morph_speed = 0.85;
        appConfig.threshold_speed = 150; appConfig.blur_strength = 1.4;
      } else if (name === 'subtle') {
        appConfig.stretchiness = 0.65; appConfig.morph_speed = 1.3;
        appConfig.threshold_speed = 320; appConfig.blur_strength = 0.45;
      }
      syncSlidersUI();
      document.querySelectorAll('.preset-btn').forEach((b) => {
        const active = b.getAttribute('data-preset') === name;
        b.className = active
          ? 'preset-btn rounded-xl bg-white text-ink font-bold text-xs py-2 border border-white transition'
          : 'preset-btn rounded-xl bg-white/10 hover:bg-white/20 text-white font-bold text-xs py-2 border border-white/15 transition';
      });
    }

    document.getElementById('pg-clear-btn').addEventListener('click', () => {
      applyPreset('snappy');
      showToast('Reset to Snappy defaults', 'blue');
    });

    document.querySelectorAll('.preset-btn').forEach((b) =>
      b.addEventListener('click', () => applyPreset(b.getAttribute('data-preset')))
    );

    function applyTheme(theme) {
      if (!THEMES[theme]) return;
      appConfig.theme = theme;
      document.querySelectorAll('.theme-card').forEach((c) => {
        const active = c.getAttribute('data-theme') === theme;
        c.className = active
          ? 'theme-card rounded-xl bg-white/15 border-2 border-figblue p-2 flex flex-col items-center gap-1.5 transition'
          : 'theme-card rounded-xl bg-white/5 hover:bg-white/10 border-2 border-transparent p-2 flex flex-col items-center gap-1.5 transition';
      });
      const trayThemeVal = document.getElementById('tray-sim-theme-val');
      if (trayThemeVal) trayThemeVal.textContent = theme;
    }
    document.querySelectorAll('.theme-card').forEach((c) =>
      c.addEventListener('click', () => applyTheme(c.getAttribute('data-theme')))
    );

    function bindPillToggle(id, prop) {
      const btn = document.getElementById(id);
      if (!btn) return;
      btn.addEventListener('click', () => {
        appConfig[prop] = !appConfig[prop];
        const sw = btn.querySelector('.pill-switch');
        if (sw) sw.setAttribute('data-on', String(appConfig[prop]));
      });
    }
    bindPillToggle('tg-squish', 'click_squish');
    bindPillToggle('tg-ripple', 'click_ripple');
    bindPillToggle('tg-presentation', 'presentation_mode');

    document.getElementById('export-config-btn').addEventListener('click', () => {
      saveFile('config.json', buildConfigJson(), 'application/json');
      showToast('Saved your settings file!', 'mint');
    });

    syncSlidersUI();

    return {
      state,
      applyPreset,
      applyTheme,
      render(dt, clock) {
        if (!state.visible) return;
        const { ctx, width, height } = fitCanvas(pgCanvas);
        ctx.clearRect(0, 0, width, height);
        if (!pgInside) {
          const rx = Math.min(width * 0.30, 175);
          const ry = Math.min(height * 0.25, 112);
          let px, py;
          if (pgDemoPath === 'circle') {
            px = width * 0.5 + Math.cos(clock * 3.15) * rx;
            py = height * 0.48 + Math.sin(clock * 3.15) * ry;
          } else if (pgDemoPath === 'whip') {
            const s = Math.sin(clock * 3.8);
            px = width * 0.5 + Math.sign(s) * Math.pow(Math.abs(s), 0.55) * rx * 1.05;
            py = height * 0.48 + Math.cos(clock * 1.9) * ry * 0.55;
          } else {
            px = width * 0.5 + Math.sin(clock * 2.45) * rx;
            py = height * 0.48 + Math.sin(clock * 4.9) * ry * 0.7;
          }
          pgActor.setTarget(px, py);
        }
        pgActor.step(dt, appConfig);
        pgActor.draw(ctx, appConfig);
        const pct = Math.round(pgActor.morph * 100);
        pgMorphBar.style.width = `${pct}%`;
        pgMorphPct.textContent = `${pct}%`;
        pgSpeedTag.textContent = pct > 60 ? 'Full liquid' : pct > 10 ? 'Melting…' : 'Sharp arrow';
      },
    };
  }

  function initMorphLabAndTiles() {
    const morphCanvas = document.getElementById('morph-lab-canvas');
    const morphScrubber = document.getElementById('morph-scrubber');
    const morphScrubVal = document.getElementById('morph-scrub-val');
    const morphWireBtn = document.getElementById('morph-wireframe-btn');
    const morphAutoBtn = document.getElementById('morph-auto-btn');
    const statesGrid = document.getElementById('states-grid');
    const miniTiles = [];
    const state = { morphCanvas, statesGrid, morphLabVisible: false, tilesVisible: false };
    let morphShowDots = false;
    let morphAuto = true;
    let morphT = 0;

    morphScrubber.addEventListener('input', () => {
      morphAuto = false;
      morphAutoBtn.textContent = 'Auto-play: OFF';
      morphAutoBtn.className = 'rounded-full bg-bone text-ink border-2 border-ink px-4 py-1.5 text-xs font-bold hover:bg-figamber transition';
      morphT = parseInt(morphScrubber.value, 10) / 100;
      morphScrubVal.textContent = `${Math.round(morphT * 100)}%`;
    });

    morphAutoBtn.addEventListener('click', () => {
      morphAuto = !morphAuto;
      morphAutoBtn.textContent = morphAuto ? 'Auto-play: ON' : 'Auto-play: OFF';
      morphAutoBtn.className = morphAuto
        ? 'rounded-full bg-ink text-white border-2 border-ink px-4 py-1.5 text-xs font-bold hover:bg-figblue transition'
        : 'rounded-full bg-bone text-ink border-2 border-ink px-4 py-1.5 text-xs font-bold hover:bg-figamber transition';
    });

    morphWireBtn.addEventListener('click', () => {
      morphShowDots = !morphShowDots;
      morphWireBtn.textContent = morphShowDots ? 'Show outline dots: ON' : 'Show outline dots: OFF';
      morphWireBtn.className = morphShowDots
        ? 'rounded-full bg-figblue text-white border-2 border-ink px-4 py-1.5 text-xs font-bold transition'
        : 'rounded-full bg-bone text-ink border-2 border-ink px-4 py-1.5 text-xs font-bold hover:bg-figamber transition';
    });

    function renderMorphLab() {
      const { ctx, width, height } = fitCanvas(morphCanvas);
      ctx.clearRect(0, 0, width, height);

      const s = Math.min(width, height) * 0.017;
      const m = morphT * morphT * (3 - 2 * morphT);
      const arrowPts = UNIT_STATES.arrow.map((p) => ({ x: p.x * s, y: p.y * s }));
      const fakeSpine = Array.from({ length: 8 }, (_, i) => ({
        x: -i * 18 * m * (s / 4.2),
        y: Math.sin(i * 0.42) * 16 * m * (s / 4.2),
      }));
      const blobPts = buildCurvedBlob(fakeSpine, 1, 0, 128 * (s / 4.2), Math.max(m, 0.01), s);
      const pts = arrowPts.map((ap, i) => lerpPt(ap, blobPts[i], m));
      const pal = THEMES[appConfig.theme] || THEMES.dark;

      ctx.save();
      ctx.translate(width * 0.56, height * 0.46);
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

      ctx.save();
      ctx.translate(2, 4);
      traceCatmullRom(ctx, pts);
      ctx.fillStyle = 'rgba(11, 11, 13, 0.14)';
      ctx.fill();
      ctx.restore();

      traceCatmullRom(ctx, pts);
      ctx.fillStyle = rgba(pal.fill);
      ctx.strokeStyle = rgba(pal.outline);
      ctx.lineWidth = Math.max(2.6, s * 1.15);
      ctx.fill();
      ctx.stroke();

      if (morphShowDots) {
        for (let i = 0; i < pts.length; i += 2) {
          ctx.beginPath();
          ctx.arc(pts[i].x, pts[i].y, i === 0 ? 5.5 : 3.0, 0, Math.PI * 2);
          ctx.fillStyle = i === 0 ? '#FF3B6B' : '#0D99FF';
          ctx.fill();
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 1.4;
          ctx.stroke();
        }
      }
      ctx.restore();
    }

    STATE_META.forEach((st) => {
      const card = document.createElement('div');
      card.setAttribute('data-cursor', st.id);
      card.className =
        'group rounded-2xl border-2 border-ink bg-white hover:bg-figamber/20 shadow-stampsm hover:-translate-y-1 transition p-3.5 flex flex-col items-center gap-2 select-none';

      const box = document.createElement('div');
      box.className = 'relative w-full h-[76px] rounded-xl bg-bone group-hover:bg-white border border-ink/10 overflow-hidden transition';

      const c = document.createElement('canvas');
      c.className = 'absolute inset-0 block w-full h-full';
      box.appendChild(c);

      const label = document.createElement('div');
      label.className = 'text-center';
      label.innerHTML = `<div class="font-display font-bold text-sm leading-tight">${st.name}</div><div class="text-[11px] font-medium text-zinc-500 mt-0.5">${st.tag}</div>`;

      card.appendChild(box);
      card.appendChild(label);
      statesGrid.appendChild(card);

      const actor = new FluidCursorActor(40, 38, 1.0);
      actor.state = st.id;
      actor.blended = (UNIT_STATES[st.id] || UNIT_STATES.arrow).map((p) => ({ ...p }));
      miniTiles.push({ canvas: c, actor, offX: st.offX, offY: st.offY });
    });

    return {
      state,
      renderMorphLab,
      stepMorph(clock) {
        if (!state.morphLabVisible) return;
        if (morphAuto) {
          morphT = 0.5 - 0.5 * Math.cos(clock * 1.45);
          const pct = Math.round(morphT * 100);
          morphScrubber.value = pct;
          morphScrubVal.textContent = `${pct}%`;
        }
        renderMorphLab();
      },
      renderTiles(dt) {
        if (!state.tilesVisible) return;
        const miniCfg = { ...appConfig, presentation_mode: false, blur_strength: 0 };
        for (const item of miniTiles) {
          const { ctx, width, height } = fitCanvas(item.canvas);
          ctx.clearRect(0, 0, width, height);
          const cx = width * 0.5 + item.offX;
          const cy = height * 0.5 + item.offY;
          item.actor.x = cx; item.actor.y = cy;
          item.actor.nodes.forEach((n) => { n.x = cx; n.y = cy; });
          item.actor.step(dt, miniCfg, 1.55);
          item.actor.draw(ctx, miniCfg);
        }
      },
    };
  }

  FluidSite.initGlobalCursor = initGlobalCursor;
  FluidSite.initCompareSlider = initCompareSlider;
  FluidSite.initPlayground = initPlayground;
  FluidSite.initMorphLabAndTiles = initMorphLabAndTiles;
})((window.FluidSite = window.FluidSite || {}));
