(() => {
  'use strict';

  const params = new URLSearchParams(location.search);
  const TOKEN = params.get('token') || '';
  const { FluidSandboxActor, PRESET_THEMES } = window.FluidSandboxEngine;

  const QUICK_SWATCHES = [
    '#FFFFFF', '#0B0C0E', '#1E90FF', '#06B6D4', '#22C55E',
    '#F5BC00', '#F97316', '#EF4444', '#EC4899', '#A855F7',
  ];
  const SHAPE_LABELS = {
    auto: 'Auto', arrow: 'Arrow', pointer: 'Link', grab: 'Grab', grabbing: 'Hold',
    text: 'Text', crosshair: 'Crosshair', not_allowed: 'Blocked', resize_h: 'Resize ↔',
    resize_v: 'Resize ↕', resize_nwse: 'Resize ↘', resize_nesw: 'Resize ↙',
    wait: 'Loading', progress: 'Working',
  };

  let state = null;
  let activeStyleSlot = 'fill';
  let activeSpotSlot = 'halo_color_rgba';
  let dragLock = false;
  let toastTimer = null;

  const $ = (id) => document.getElementById(id);

  function showToast(msg) {
    const t = $('toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove('show'), 2200);
  }

  async function api(path, body = null) {
    try {
      const opts = {
        method: body ? 'POST' : 'GET',
        headers: { 'X-Token': TOKEN, 'Content-Type': 'application/json' },
      };
      if (body) opts.body = JSON.stringify(body);
      const res = await fetch(path, opts);
      if (!res.ok) return null;
      return await res.json();
    } catch {
      return null;
    }
  }

  const sendTimers = {};
  function sendSet(key, value, immediate = false) {
    clearTimeout(sendTimers[key]);
    if (immediate) {
      api('/api/set', { key, value, save: true });
      return;
    }
    sendTimers[key] = setTimeout(() => api('/api/set', { key, value, save: false }), 40);
  }

  function rgbaCss(c) {
    return `rgba(${c[0]},${c[1]},${c[2]},${(c[3] / 255).toFixed(3)})`;
  }

  function setSliderFill(el) {
    const min = Number(el.min), max = Number(el.max), val = Number(el.value);
    const pct = ((val - min) / Math.max(1e-6, max - min)) * 100;
    el.style.setProperty('--pct', `${pct.toFixed(2)}%`);
  }

  // ==================== COLOR PICKER ====================
  function rgbToHsv(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
    let h = 0;
    const s = max === 0 ? 0 : d / max;
    if (d !== 0) {
      if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
      else if (max === g) h = ((b - r) / d + 2) / 6;
      else h = ((r - g) / d + 4) / 6;
    }
    return { h, s, v: max };
  }
  function hsvToRgb(h, s, v) {
    const i = Math.floor(h * 6), f = h * 6 - i;
    const p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
    let r = 0, g = 0, b = 0;
    switch (i % 6) {
      case 0: r = v; g = t; b = p; break;
      case 1: r = q; g = v; b = p; break;
      case 2: r = p; g = v; b = t; break;
      case 3: r = p; g = q; b = v; break;
      case 4: r = t; g = p; b = v; break;
      case 5: r = v; g = p; b = q; break;
    }
    return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
  }
  function rgbHex(r, g, b) {
    return '#' + [r, g, b].map((x) => x.toString(16).padStart(2, '0')).join('').toUpperCase();
  }
  function parseHex(str) {
    const m = String(str).trim().replace(/^#/, '');
    if (!/^[0-9a-fA-F]{6}$/.test(m)) return null;
    return [parseInt(m.slice(0, 2), 16), parseInt(m.slice(2, 4), 16), parseInt(m.slice(4, 6), 16)];
  }

  function createPicker(mount, onChange) {
    let hsv = { h: 0.58, s: 0.8, v: 0.96 };
    let alpha = 1;
    const root = document.createElement('div');
    root.className = 'picker';
    root.innerHTML = `
      <div class="sv-pad"><div class="sv-reticle"></div></div>
      <div class="bar-row"><div class="color-bar hue-bar"><div class="bar-thumb"></div></div></div>
      <div class="bar-row">
        <div class="color-bar alpha-bar"><div class="alpha-fill"></div><div class="bar-thumb"></div></div>
        <span class="alpha-val">100%</span>
      </div>
      <div class="picker-foot">
        <input class="hex-in" maxlength="7" spellcheck="false" />
        <div class="swatches"></div>
      </div>
    `;
    mount.appendChild(root);

    const svPad = root.querySelector('.sv-pad');
    const reticle = root.querySelector('.sv-reticle');
    const hueBar = root.querySelector('.hue-bar');
    const hueThumb = hueBar.querySelector('.bar-thumb');
    const alphaBar = root.querySelector('.alpha-bar');
    const alphaFill = root.querySelector('.alpha-fill');
    const alphaThumb = alphaBar.querySelector('.bar-thumb');
    const alphaVal = root.querySelector('.alpha-val');
    const hexIn = root.querySelector('.hex-in');
    const swWrap = root.querySelector('.swatches');

    QUICK_SWATCHES.forEach((hx) => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'sw'; b.style.background = hx; b.title = hx;
      b.addEventListener('click', () => {
        const rgb = parseHex(hx);
        if (!rgb) return;
        hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
        paint();
        onChange(rgba(), true);
      });
      swWrap.appendChild(b);
    });

    function rgba() {
      const [r, g, b] = hsvToRgb(hsv.h, hsv.s, hsv.v);
      return [r, g, b, Math.round(alpha * 255)];
    }
    function paint() {
      const [r, g, b] = hsvToRgb(hsv.h, hsv.s, hsv.v);
      const [hr, hg, hb] = hsvToRgb(hsv.h, 1, 1);
      svPad.style.background = `rgb(${hr},${hg},${hb})`;
      reticle.style.left = `${(hsv.s * 100).toFixed(2)}%`;
      reticle.style.top = `${((1 - hsv.v) * 100).toFixed(2)}%`;
      hueThumb.style.left = `${(hsv.h * 100).toFixed(2)}%`;
      alphaThumb.style.left = `${(alpha * 100).toFixed(2)}%`;
      alphaFill.style.background = `linear-gradient(to right, rgba(${r},${g},${b},0), rgb(${r},${g},${b}))`;
      alphaVal.textContent = `${Math.round(alpha * 100)}%`;
      if (document.activeElement !== hexIn) hexIn.value = rgbHex(r, g, b);
    }
    function wire(el, fn) {
      let down = false;
      const move = (e) => {
        const rect = el.getBoundingClientRect();
        fn(
          Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width))),
          Math.max(0, Math.min(1, (e.clientY - rect.top) / Math.max(1, rect.height))),
        );
        paint();
        onChange(rgba(), false);
      };
      el.addEventListener('pointerdown', (e) => { down = true; dragLock = true; el.setPointerCapture(e.pointerId); move(e); });
      el.addEventListener('pointermove', (e) => { if (down) move(e); });
      const end = () => { if (!down) return; down = false; dragLock = false; onChange(rgba(), true); };
      el.addEventListener('pointerup', end);
      el.addEventListener('pointercancel', end);
    }
    wire(svPad, (x, y) => { hsv.s = x; hsv.v = 1 - y; });
    wire(hueBar, (x) => { hsv.h = Math.min(0.999, x); });
    wire(alphaBar, (x) => { alpha = x; });
    hexIn.addEventListener('change', () => {
      const rgb = parseHex(hexIn.value);
      if (!rgb) { paint(); return; }
      hsv = rgbToHsv(rgb[0], rgb[1], rgb[2]);
      paint();
      onChange(rgba(), true);
    });
    paint();
    return {
      setRgba(c) {
        const next = rgbToHsv(c[0], c[1], c[2]);
        if (next.s > 0.01) hsv.h = next.h;
        hsv.s = next.s; hsv.v = next.v;
        alpha = c[3] / 255;
        paint();
      },
    };
  }

  const stylePicker = createPicker($('style-picker-mount'), (rgba, save) => {
    if (!state) return;
    state.theme = 'custom';
    state[`custom_${activeStyleSlot}_rgba`] = rgba;
    syncDots(); syncThemes();
    sendSet(`custom_${activeStyleSlot}`, rgba, save);
  });

  const spotPicker = createPicker($('spot-picker-mount'), (rgba, save) => {
    if (!state) return;
    state[activeSpotSlot] = rgba;
    syncSpotDots();
    sendSet(activeSpotSlot, rgba, save);
  });

  // ==================== SHEETS ====================
  const SHEETS = ['shapes-sheet', 'custom-sheet', 'spot-sheet', 'update-sheet', 'welcome-sheet'];
  const openSheet = (id) => SHEETS.forEach((s) => { $(s).hidden = s !== id; });
  const closeSheets = () => SHEETS.forEach((s) => { $(s).hidden = true; });
  ['shapes-sheet', 'custom-sheet', 'spot-sheet', 'update-sheet'].forEach((s) =>
    $(s).addEventListener('click', (e) => { if (e.target === $(s)) closeSheets(); })
  );
  const PROFILE_LABELS = {
    ignore: 'Native', still: 'Still', spotlight: 'Spotlight',
    snappy: 'Snappy', liquid: 'Liquid', subtle: 'Subtle',
  };
  let welcomeTheme = 'dark';
  let welcomePreset = 'snappy';
  $('close-shapes-sheet').addEventListener('click', closeSheets);
  $('close-custom-sheet').addEventListener('click', closeSheets);
  $('close-spot-sheet').addEventListener('click', closeSheets);
  $('close-update-sheet').addEventListener('click', closeSheets);
  window.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeSheets(); });

  // ==================== SYNC UI ====================
  function activePalette() {
    if (state && state.theme === 'custom') {
      return {
        fill: state.custom_fill_rgba,
        outline: state.custom_outline_rgba,
        shadow: state.custom_shadow_rgba,
        ripple: state.custom_ripple_rgba,
      };
    }
    return PRESET_THEMES[state?.theme] || PRESET_THEMES.dark;
  }

  function syncThemes() {
    document.querySelectorAll('#theme-row .theme-card').forEach((b) => {
      b.classList.toggle('active', b.dataset.theme === state.theme);
    });
    const d = $('custom-card-dart');
    if (d) {
      d.setAttribute('fill', rgbaCss(state.custom_fill_rgba));
      d.setAttribute('stroke', rgbaCss(state.custom_outline_rgba));
    }
  }

  function syncDots() {
    const pal = activePalette();
    ['fill', 'outline', 'shadow', 'ripple'].forEach((s) => {
      $(`dot-${s}`).style.background = rgbaCss(pal[s]);
    });
    document.querySelectorAll('#style-slot-row .slot-chip').forEach((c) => {
      c.classList.toggle('active', c.dataset.slot === activeStyleSlot);
    });
    if (!dragLock) stylePicker.setRgba(pal[activeStyleSlot]);
  }

  function syncSpotDots() {
    $('dot-halo').style.background = rgbaCss(state.halo_color_rgba);
    $('dot-left').style.background = rgbaCss(state.left_ripple_rgba);
    $('dot-right').style.background = rgbaCss(state.right_ripple_rgba);
    document.querySelectorAll('#spot-slot-row .slot-chip').forEach((c) => {
      c.classList.toggle('active', c.dataset.spot === activeSpotSlot);
    });
    if (!dragLock) spotPicker.setRgba(state[activeSpotSlot]);
  }

  function syncShapesGrid() {
    const primary = new Set(['auto', 'arrow', 'pointer', 'grab', 'text', 'wait']);
    document.querySelectorAll('#state-strip .state-pill[data-state]').forEach((b) => {
      b.classList.toggle('active', b.dataset.state === state.forced_state);
    });
    $('btn-more-shapes').classList.toggle('active', !primary.has(state.forced_state));

    const grid = $('all-shapes-grid');
    if (grid.childElementCount === 0 && Array.isArray(state.states)) {
      ['auto', ...state.states].forEach((st) => {
        const b = document.createElement('button');
        b.type = 'button'; b.className = 'shape-tile'; b.dataset.state = st;
        b.textContent = SHAPE_LABELS[st] || st;
        b.addEventListener('click', () => {
          state.forced_state = st;
          render();
          sendSet('forced_state', st, true);
          closeSheets();
        });
        grid.appendChild(b);
      });
    }
    grid.querySelectorAll('.shape-tile').forEach((b) => {
      b.classList.toggle('active', b.dataset.state === state.forced_state);
    });
  }

  function render() {
    if (!state) return;

    const hz = Math.round(state.refresh_hz || 60);
    $('status-pill').classList.toggle('paused', !!state.paused);
    $('status-text').textContent = state.paused ? 'Paused' : `Active · ${hz}Hz`;
    $('tg-active').checked = !state.paused;

    syncThemes();
    syncDots();
    syncSpotDots();
    syncShapesGrid();

    document.querySelectorAll('#preset-row .preset-btn').forEach((b) => {
      const k = b.dataset.preset;
      const m =
        (k === 'snappy' && Math.abs(state.stretchiness - 1.0) < 0.05 && Math.abs(state.morph_speed - 1.15) < 0.05) ||
        (k === 'liquid' && Math.abs(state.stretchiness - 1.65) < 0.05 && Math.abs(state.morph_speed - 0.85) < 0.05) ||
        (k === 'subtle' && Math.abs(state.stretchiness - 0.65) < 0.05 && Math.abs(state.morph_speed - 1.3) < 0.05);
      b.classList.toggle('active', m);
    });

    const map = [
      ['sl-stretch', 'val-stretch', state.stretchiness * 100, state.stretchiness.toFixed(2)],
      ['sl-snap', 'val-snap', state.morph_speed * 100, state.morph_speed.toFixed(2)],
      ['sl-thresh', 'val-thresh', state.threshold_speed, `${Math.round(state.threshold_speed)}`],
      ['sl-size', 'val-size', state.cursor_scale * 100, `${state.cursor_scale.toFixed(1)}x`],
      ['sl-opacity', 'val-opacity', state.cursor_opacity * 100, `${Math.round(state.cursor_opacity * 100)}%`],
      ['sl-blur', 'val-blur', state.blur_strength * 100, state.blur_strength.toFixed(2)],
      ['sl-halorad', 'val-halorad', state.halo_radius, `${Math.round(state.halo_radius)}px`],
      ['sl-haloalpha', 'val-haloalpha', state.halo_opacity * 100, `${Math.round(state.halo_opacity * 100)}%`],
    ];
    map.forEach(([id, vid, v, txt]) => {
      const el = $(id); el.value = Math.round(v); setSliderFill(el); $(vid).textContent = txt;
    });

    $('tg-present').checked = !!state.presentation_mode;
    $('btn-spot-opts').hidden = !state.presentation_mode;
    $('tg-smartcustom').checked = !!state.smart_custom_cursor;
    $('tg-dpi').checked = !!state.dpi_scaling;
    $('btn-dpi-mode').textContent = state.dpi_mode === 'raw' ? 'Physical' : 'Scale';
    $('btn-dpi-mode').hidden = !state.dpi_scaling;
    $('tg-learn').checked = !!state.learn_browser_grab;
    $('tg-startup').checked = String(state.startup || '').startsWith('ON');
    $('tg-updates').checked = !!state.check_updates;

    $('qc-squish').classList.toggle('active', !!state.click_squish);
    $('qc-ripple').classList.toggle('active', !!state.click_ripple);
    $('qc-autostate').classList.toggle('active', !!state.auto_state);
    $('qc-autohide').classList.toggle('active', !!state.auto_hide);

    $('dpi-badge').textContent = `${state.monitor_dpi} DPI`;

    const note = $('learn-note');
    if (state.learn_message) { note.hidden = false; note.textContent = state.learn_message; }
    else if (state.learned_grab_count > 0 || state.learned_grabbing_count > 0) {
      note.hidden = false; note.textContent = `${state.learned_grab_count} grab · ${state.learned_grabbing_count} drag learned`;
    } else note.hidden = true;

    // Per-app profile rules
    const activeRule = state.active_app_rule;
    const arBadge = $('active-rule-badge');
    if (activeRule) {
      arBadge.hidden = false;
      arBadge.textContent = `${activeRule.pattern} · ${PROFILE_LABELS[activeRule.profile] || activeRule.profile}`;
    } else {
      arBadge.hidden = true;
    }

    const chips = $('ignore-chips');
    chips.innerHTML = '';
    const rules = Array.isArray(state.app_rules) && state.app_rules.length
      ? state.app_rules
      : (state.ignore_apps || []).map((p) => ({ pattern: p, profile: 'ignore' }));
    rules.forEach((rule) => {
      const wrap = document.createElement('span');
      wrap.className = 'rule-chip';
      const name = document.createElement('span');
      name.textContent = rule.pattern;
      const profBtn = document.createElement('button');
      profBtn.type = 'button';
      profBtn.className = `rule-prof p-${rule.profile}`;
      profBtn.title = 'Click to switch profile';
      profBtn.textContent = PROFILE_LABELS[rule.profile] || rule.profile;
      profBtn.addEventListener('click', async () => {
        const next = await api('/api/action', { action: 'rule_cycle', value: rule.pattern });
        if (next) { state = next; render(); }
      });
      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'rule-del';
      delBtn.title = 'Remove rule';
      delBtn.textContent = '×';
      delBtn.addEventListener('click', async () => {
        const next = await api('/api/action', { action: 'rule_remove', value: rule.pattern });
        if (next) { state = next; render(); }
      });
      wrap.append(name, profBtn, delBtn);
      chips.appendChild(wrap);
    });

    const ua = $('btn-uiaccess');
    ua.textContent = state.uiaccess ? 'Admin ON' : 'Admin Mode';
    ua.disabled = !!state.uiaccess;

    const upd = state.update;
    const checking = !!state.checking_updates;
    const uPill = $('upd-pill'), uBadge = $('upd-badge'), dlBtn = $('btn-dl-update'), notes = $('upd-notes');
    $('btn-check-update').disabled = checking;
    $('btn-check-update').textContent = checking ? 'Checking…' : 'Check Now';
    uBadge.className = 'upd-badge';
    uPill.classList.remove('has-update');
    $('upd-dot').hidden = true;

    if (checking) {
      $('upd-pill-text').textContent = 'Checking…';
      $('upd-sub').textContent = 'Checking GitHub Releases…';
      uBadge.textContent = 'CHECKING';
    } else if (upd && upd.has_update) {
      uPill.classList.add('has-update'); $('upd-dot').hidden = false;
      $('upd-pill-text').textContent = `v${upd.latest_version}`;
      $('upd-title').textContent = `v${upd.latest_version} available`;
      $('upd-sub').textContent = `Installed: v${upd.current_version}${upd.size_label ? ' · ' + upd.size_label : ''}`;
      uBadge.textContent = 'UPDATE'; uBadge.classList.add('update');
      dlBtn.hidden = false; dlBtn.href = upd.release_url;
      notes.hidden = !upd.notes; notes.textContent = upd.notes || '';
    } else if (upd && upd.error) {
      $('upd-pill-text').textContent = `v${state.version}`;
      $('upd-title').textContent = `Fluid Cursor v${state.version}`;
      $('upd-sub').textContent = upd.error;
      uBadge.textContent = 'OFFLINE'; uBadge.classList.add('offline');
      dlBtn.hidden = true; notes.hidden = true;
    } else {
      $('upd-pill-text').textContent = `v${state.version}`;
      $('upd-title').textContent = `Fluid Cursor v${state.version}`;
      $('upd-sub').textContent = upd && upd.published_at ? `Up to date (${upd.published_at})` : 'You are on the latest version';
      uBadge.textContent = upd ? 'LATEST' : 'CURRENT';
      if (upd) uBadge.classList.add('latest');
      dlBtn.hidden = true; notes.hidden = true;
    }

    if (state.open_tab === 'updates') { state.open_tab = null; openSheet('update-sheet'); }
    else if (state.open_tab === 'welcome') { state.open_tab = null; openSheet('welcome-sheet'); }
  }

  // ==================== WIRE EVENTS ====================
  $('tg-active').addEventListener('change', async () => {
    const next = await api('/api/action', { action: 'toggle_pause' });
    if (next) { state = next; render(); }
  });
  $('btn-close').addEventListener('click', () => window.close());
  $('btn-done').addEventListener('click', () => window.close());
  $('upd-pill').addEventListener('click', () => openSheet('update-sheet'));
  $('btn-spot-opts').addEventListener('click', () => openSheet('spot-sheet'));
  $('btn-more-shapes').addEventListener('click', () => openSheet('shapes-sheet'));

  document.querySelectorAll('#theme-row .theme-card').forEach((card) => {
    card.addEventListener('click', async () => {
      const th = card.dataset.theme;
      if (th === 'custom' && state.theme !== 'custom') {
        const pal = activePalette();
        state.custom_fill_rgba = [...pal.fill];
        state.custom_outline_rgba = [...pal.outline];
        state.custom_shadow_rgba = [...pal.shadow];
        state.custom_ripple_rgba = [...pal.ripple];
      }
      state.theme = th; render();
      const next = await api('/api/action', { action: 'theme', value: th });
      if (next) { state = next; render(); }
      if (th === 'custom') openSheet('custom-sheet');
    });
  });

  document.querySelectorAll('#style-slot-row .slot-chip').forEach((c) => c.addEventListener('click', () => { activeStyleSlot = c.dataset.slot; syncDots(); }));
  document.querySelectorAll('#spot-slot-row .slot-chip').forEach((c) => c.addEventListener('click', () => { activeSpotSlot = c.dataset.spot; syncSpotDots(); }));
  document.querySelectorAll('#state-strip .state-pill[data-state]').forEach((b) => {
    b.addEventListener('click', () => {
      state.forced_state = b.dataset.state; render(); sendSet('forced_state', b.dataset.state, true);
    });
  });
  document.querySelectorAll('#preset-row .preset-btn').forEach((b) => {
    b.addEventListener('click', async () => {
      const next = await api('/api/action', { action: 'preset', value: b.dataset.preset });
      if (next) { state = next; render(); }
    });
  });

  function wireSlider(id, vid, key, scale, fmt) {
    const el = $(id);
    el.addEventListener('input', () => {
      const v = Number(el.value) / scale;
      state[key] = v; setSliderFill(el); $(vid).textContent = fmt(v);
      sendSet(key, v, false);
    });
    el.addEventListener('change', () => {
      const v = Number(el.value) / scale;
      state[key] = v; sendSet(key, v, true);
    });
  }
  wireSlider('sl-stretch', 'val-stretch', 'stretchiness', 100, (v) => v.toFixed(2));
  wireSlider('sl-snap', 'val-snap', 'morph_speed', 100, (v) => v.toFixed(2));
  wireSlider('sl-thresh', 'val-thresh', 'threshold_speed', 1, (v) => `${Math.round(v)}`);
  wireSlider('sl-size', 'val-size', 'cursor_scale', 100, (v) => `${v.toFixed(1)}x`);
  wireSlider('sl-opacity', 'val-opacity', 'cursor_opacity', 100, (v) => `${Math.round(v * 100)}%`);
  wireSlider('sl-blur', 'val-blur', 'blur_strength', 100, (v) => v.toFixed(2));
  wireSlider('sl-halorad', 'val-halorad', 'halo_radius', 1, (v) => `${Math.round(v)}px`);
  wireSlider('sl-haloalpha', 'val-haloalpha', 'halo_opacity', 100, (v) => `${Math.round(v * 100)}%`);

  function wireToggle(id, key) {
    $(id).addEventListener('change', (e) => { state[key] = e.target.checked; render(); sendSet(key, e.target.checked, true); });
  }
  wireToggle('tg-present', 'presentation_mode');
  wireToggle('tg-smartcustom', 'smart_custom_cursor');
  wireToggle('tg-dpi', 'dpi_scaling');
  wireToggle('tg-learn', 'learn_browser_grab');
  wireToggle('tg-updates', 'check_updates');

  function wireChip(id, key) {
    $(id).addEventListener('click', () => {
      const nextVal = !state[key];
      state[key] = nextVal; render(); sendSet(key, nextVal, true);
    });
  }
  wireChip('qc-squish', 'click_squish');
  wireChip('qc-ripple', 'click_ripple');
  wireChip('qc-autostate', 'auto_state');
  wireChip('qc-autohide', 'auto_hide');

  $('btn-dpi-mode').addEventListener('click', async () => {
    const nextMode = state.dpi_mode === 'raw' ? 'effective' : 'raw';
    const next = await api('/api/action', { action: 'dpi_mode', value: nextMode });
    if (next) { state = next; render(); }
    showToast(nextMode === 'raw' ? 'DPI: Physical size' : 'DPI: Windows scale');
  });
  $('btn-learn-grab').addEventListener('click', async () => {
    const next = await api('/api/action', { action: 'learn', value: 'grab' });
    if (next) { state = next; render(); }
  });
  $('btn-learn-drag').addEventListener('click', async () => {
    const next = await api('/api/action', { action: 'learn', value: 'grabbing' });
    if (next) { state = next; render(); }
  });
  $('btn-learn-clear').addEventListener('click', async () => {
    const next = await api('/api/action', { action: 'learn_clear' });
    if (next) { state = next; render(); }
    showToast('Cleared learned hands');
  });

  $('btn-ignore-open').addEventListener('click', () => {
    $('btn-ignore-open').hidden = true; $('ignore-form').hidden = false; $('ignore-input').focus();
  });
  $('ignore-input').addEventListener('blur', () => {
    setTimeout(() => {
      const active = document.activeElement;
      if (active && ($('ignore-form').contains(active))) return;
      if (!$('ignore-input').value.trim()) { $('ignore-form').hidden = true; $('btn-ignore-open').hidden = false; }
    }, 180);
  });
  $('ignore-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const val = $('ignore-input').value.trim();
    const profile = $('rule-profile').value || 'ignore';
    $('ignore-input').value = ''; $('ignore-form').hidden = true; $('btn-ignore-open').hidden = false;
    if (!val) return;
    const next = await api('/api/action', { action: 'rule_add', value: { pattern: val, profile } });
    if (next) { state = next; render(); }
  });

  // First-run welcome screen
  document.querySelectorAll('#welcome-presets .w-pill').forEach((b) => {
    b.addEventListener('click', async () => {
      welcomePreset = b.dataset.wpreset;
      document.querySelectorAll('#welcome-presets .w-pill').forEach((x) => x.classList.toggle('active', x === b));
      const next = await api('/api/action', { action: 'preset', value: welcomePreset });
      if (next) { state = next; render(); }
    });
  });
  document.querySelectorAll('#welcome-themes .w-pill').forEach((b) => {
    b.addEventListener('click', async () => {
      welcomeTheme = b.dataset.wtheme;
      document.querySelectorAll('#welcome-themes .w-pill').forEach((x) => x.classList.toggle('active', x === b));
      const next = await api('/api/action', { action: 'theme', value: welcomeTheme });
      if (next) { state = next; render(); }
    });
  });
  $('btn-welcome-start').addEventListener('click', async () => {
    const next = await api('/api/action', {
      action: 'complete_welcome',
      value: { theme: welcomeTheme, preset: welcomePreset },
    });
    if (next) { state = next; }
    closeSheets();
    render();
    showToast('Ready! Right-click tray icon anytime.');
  });

  $('tg-startup').addEventListener('change', async (e) => {
    const next = await api('/api/action', { action: 'startup', value: e.target.checked ? 'on' : 'off' });
    if (next) { state = next; render(); }
    showToast(e.target.checked ? 'Starts with Windows' : 'Startup turned off');
  });
  $('btn-folder').addEventListener('click', () => api('/api/action', { action: 'open_folder' }));
  $('btn-diag').addEventListener('click', async () => {
    await api('/api/action', { action: 'copy_diagnostics' });
    showToast('Diagnostics copied to clipboard');
  });
  $('btn-uiaccess').addEventListener('click', () => { api('/api/action', { action: 'uiaccess' }); showToast('Requesting admin mode…'); });
  $('btn-check-update').addEventListener('click', async () => {
    state.checking_updates = true; render(); await api('/api/action', { action: 'check_update' });
  });
  $('btn-reset').addEventListener('click', async () => {
    const next = await api('/api/action', { action: 'reset' });
    if (next) { state = next; render(); }
    showToast('Defaults restored');
  });

  // ==================== REAL 64-SAMPLE CATMULL-ROM SANDBOX ====================
  const sandbox = $('sandbox');
  const canvas = $('sandbox-canvas');
  const ctx = canvas.getContext('2d');
  const actor = new FluidSandboxActor(180, 110);
  let inside = false;
  let clock = 0;

  sandbox.addEventListener('pointerenter', (e) => {
    inside = true;
    const r = sandbox.getBoundingClientRect();
    actor.setTarget(e.clientX - r.left, e.clientY - r.top);
  });
  sandbox.addEventListener('pointermove', (e) => {
    inside = true;
    const r = sandbox.getBoundingClientRect();
    actor.setTarget(e.clientX - r.left, e.clientY - r.top);
  });
  sandbox.addEventListener('pointerleave', () => { inside = false; actor.leftDown = false; });
  sandbox.addEventListener('pointerdown', (e) => {
    if (!state) return;
    if (e.button === 0) actor.leftDown = true;
    actor.triggerRipple(e.button === 2 ? 'right' : 'left', state);
  });
  window.addEventListener('pointerup', () => { actor.leftDown = false; });
  sandbox.addEventListener('contextmenu', (e) => e.preventDefault());

  let lastTs = performance.now();
  function loop(ts) {
    const dt = Math.min(0.05, Math.max(0.001, (ts - lastTs) / 1000));
    lastTs = ts; clock += dt;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (w > 0 && h > 0 && (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr))) {
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    if (w > 0 && h > 0 && state) {
      if (!inside) {
        // Smooth lively figure-8 swoop so you see the REAL liquid morphing tail immediately
        const x = w * 0.5 + Math.sin(clock * 2.1) * (w * 0.28);
        const y = h * 0.48 + Math.sin(clock * 4.2) * (h * 0.16);
        actor.setTarget(x, y);
      }
      actor.step(dt, state);
      actor.draw(ctx, state);
    }
    requestAnimationFrame(loop);
  }

  // ==================== BOOT (gentle 2.5s sync, zero lag!) ====================
  async function boot() {
    state = await api('/api/state');
    if (state) render();
    requestAnimationFrame(loop);

    setInterval(async () => {
      if (dragLock) return;
      if (document.hidden) {
        api('/api/ping');
        return;
      }
      const fresh = await api('/api/state');
      if (fresh) { state = fresh; render(); }
    }, 2500);
  }

  window.addEventListener('pagehide', () => {
    try { navigator.sendBeacon(`/api/bye?token=${encodeURIComponent(TOKEN)}`); } catch { }
  });

  boot();
})();
// Venom effects. Paste at the very bottom of app.js.
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 1. Selection that pours from one button to the next
  document.body.insertAdjacentHTML('beforeend', '<svg width="0" height="0" style="position:absolute"><filter id="goo"><feGaussianBlur stdDeviation="6"/><feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -10"/></filter></svg>');
  ['preset-row', 'state-strip'].forEach((id) => {
    const box = document.getElementById(id);
    const layer = document.createElement('div');
    layer.className = 'goo';
    layer.innerHTML = '<i></i>'.repeat(5);
    box.prepend(layer);
    const move = () => {
      const a = box.querySelector('button.active');
      layer.hidden = !a;
      if (!a) return;
      const x = a.offsetLeft, y = a.offsetTop, w = a.offsetWidth, h = a.offsetHeight;
      [...layer.children].forEach((d, i) => {
        const s = h * (0.9 - i * 0.12);
        Object.assign(d.style, {
          left: `${i ? x + w / 2 - s / 2 : x}px`, top: `${i ? y + h / 2 - s / 2 : y}px`,
          width: `${i ? s : w}px`, height: `${i ? s : h}px`,
          transitionDelay: calm ? '0s' : `${i ? (i - 1) * 0.06 : 0.07}s`,
        });
      });
    };
    new MutationObserver(move).observe(box, { subtree: true, attributeFilter: ['class'] });
    new ResizeObserver(move).observe(box);
  });

  // 2. Symbiote around the preview that reaches for your pointer
  const box = document.getElementById('sandbox');
  const cv = document.createElement('canvas');
  cv.className = 'venom';
  box.prepend(cv);
  const g = cv.getContext('2d');
  let mouse = null;
  box.addEventListener('pointermove', (e) => {
    const r = box.getBoundingClientRect();
    mouse = { x: e.clientX - r.left, y: e.clientY - r.top };
  });
  box.addEventListener('pointerleave', () => { mouse = null; });

  // [edge position x, y (0..1), inward direction x, y]
  const arms = [[.15, 0, 0, 1], [.6, 0, 0, 1], [1, .25, -1, 0], [1, .7, -1, 0], [.8, 1, 0, -1], [.35, 1, 0, -1], [0, .75, 1, 0], [0, .3, 1, 0]]
    .map(([u, v, nx, ny]) => ({ u, v, nx, ny, x: null, y: 0, vx: 0, vy: 0 }));

  function frame(ts) {
    requestAnimationFrame(frame);
    const w = box.clientWidth, h = box.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
    if (!w || !h) return;
    if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
      cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const t = calm ? 0 : ts / 1000;
    const dots = [];

    // wobbling liquid rim
    const around = 2 * (w + h);
    for (let d = 0, k = 0; d < around; d += 16, k++) {
      const p = d < w ? [d, 0] : d < w + h ? [w, d - w] : d < 2 * w + h ? [2 * w + h - d, h] : [0, around - d];
      dots.push([p[0], p[1], 7 + 4 * Math.sin(t * 1.6 + k * 0.7) + 3 * Math.sin(k * 0.31 - t)]);
    }

    arms.forEach((a, i) => {
      const rx = a.u * w, ry = a.v * h;
      const reach = 34 + 26 * Math.sin(t * 1.3 + i * 2);
      let tx = rx + a.nx * reach + a.ny * Math.sin(t + i) * 22;
      let ty = ry + a.ny * reach + a.nx * Math.cos(t + i) * 22;
      if (mouse) {
        const near = Math.max(0, 1 - Math.hypot(mouse.x - rx, mouse.y - ry) / 280);
        const pull = Math.min(0.85, near * 1.8);
        tx += (mouse.x - tx) * pull; ty += (mouse.y - ty) * pull;
      }
      if (a.x === null) { a.x = tx; a.y = ty; }
      a.vx = (a.vx + (tx - a.x) * 0.05) * 0.8; a.vy = (a.vy + (ty - a.y) * 0.05) * 0.8;
      a.x += a.vx; a.y += a.vy;
      const bend = Math.sin(t * 2.2 + i) * 22;
      const cx = (rx + a.x) / 2 + a.ny * bend, cy = (ry + a.y) / 2 + a.nx * bend;
      for (let n = 0; n <= 36; n++) {
        const s = n / 36, m = 1 - s;
        dots.push([
          m * m * rx + 2 * m * s * cx + s * s * a.x,
          m * m * ry + 2 * m * s * cy + s * s * a.y,
          2.5 + 17 * m * m * m + (n > 32 ? (n - 32) * 0.8 : 0),
        ]);
      }
    });

    // outline pass, then black fill: everything merges into one body
    [[1.4, 'rgba(255,255,255,.75)'], [0, '#000']].forEach(([grow, color]) => {
      g.beginPath();
      dots.forEach(([x, y, r]) => { g.moveTo(x + r + grow, y); g.arc(x, y, r + grow, 0, 7); });
      g.fillStyle = color;
      g.fill();
    });
  }
  requestAnimationFrame(frame);
})();