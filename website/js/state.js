(function (FluidSite) {
  'use strict';

  const THEMES = {
    dark: {
      fill: [10, 10, 12, 1],
      outline: [255, 255, 255, 1],
      shadow: [0, 0, 0, 0.22],
      rippleLeft: [255, 255, 255, 0.85],
      rippleRight: [13, 153, 255, 0.92],
    },
    light: {
      fill: [248, 248, 252, 1],
      outline: [16, 16, 20, 1],
      shadow: [0, 0, 0, 0.17],
      rippleLeft: [18, 18, 24, 0.72],
      rippleRight: [13, 153, 255, 0.92],
    },
    frost: {
      fill: [24, 28, 36, 0.80],
      outline: [255, 255, 255, 0.96],
      shadow: [0, 0, 0, 0.18],
      rippleLeft: [210, 230, 255, 0.80],
      rippleRight: [13, 153, 255, 0.92],
    },
    accent: {
      fill: [26, 92, 246, 1],
      outline: [255, 255, 255, 1],
      shadow: [10, 30, 90, 0.24],
      rippleLeft: [255, 255, 255, 0.85],
      rippleRight: [255, 208, 0, 0.92],
    },
  };

  const appConfig = {
    stretchiness: 1.0,
    morph_speed: 1.0,
    threshold_speed: 220,
    cursor_scale: 1.08,
    blur_strength: 1.0,
    theme: 'dark',
    click_squish: false,
    click_ripple: false,
    presentation_mode: false,
    global_cursor_enabled: true,
  };

  const rgba = (arr, aOverride) =>
    `rgba(${arr[0]}, ${arr[1]}, ${arr[2]}, ${aOverride !== undefined ? aOverride : arr[3]})`;

  function showToast(msg, tone = 'dark') {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const el = document.createElement('div');
    const cls =
      tone === 'mint' ? 'bg-figmint text-ink border-ink' :
      tone === 'blue' ? 'bg-figblue text-white border-ink' :
      'bg-ink text-white border-white/20';
    el.className = `pointer-events-auto rounded-2xl border-2 px-4 py-2.5 text-xs sm:text-sm font-bold shadow-stampsm transition-all duration-200 opacity-0 translate-y-2 ${cls}`;
    el.textContent = msg;
    stack.appendChild(el);
    requestAnimationFrame(() => el.classList.remove('opacity-0', 'translate-y-2'));
    setTimeout(() => {
      el.classList.add('opacity-0', 'translate-y-2');
      setTimeout(() => el.remove(), 250);
    }, 2400);
  }

  function copyText(str, okMsg = 'Copied!') {
    try {
      const ta = document.createElement('textarea');
      ta.value = str;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      showToast(okMsg, 'mint');
    } catch (err) {
      showToast('Select and copy manually.', 'dark');
    }
  }

  function buildConfigJson() {
    return JSON.stringify(
      {
        stretchiness: Number(appConfig.stretchiness.toFixed(2)),
        morph_speed: Number(appConfig.morph_speed.toFixed(2)),
        threshold_speed: Math.round(appConfig.threshold_speed),
        cursor_scale: Number(appConfig.cursor_scale.toFixed(2)),
        blur_strength: Number(appConfig.blur_strength.toFixed(2)),
        theme: appConfig.theme,
        auto_state: true,
        auto_hide: true,
        smart_custom_cursor: true,
        learn_browser_grab: true,
        click_squish: appConfig.click_squish,
        click_ripple: appConfig.click_ripple,
        presentation_mode: appConfig.presentation_mode,
        halo_radius: 24.0,
        halo_opacity: 0.28,
        dpi_scaling: true,
        dpi_mode: 'effective',
        forced_state: 'auto',
        ignore_apps: [],
      },
      null,
      2
    );
  }

  function saveFile(name, content, type = 'text/plain;charset=utf-8') {
    try {
      const blob = new Blob([content], { type });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      showToast('Download blocked in preview.', 'dark');
    }
  }

  function popConfetti() {
    try {
      if (typeof confetti === 'function') {
        confetti({
          particleCount: 80,
          spread: 72,
          origin: { y: 0.62 },
          colors: ['#0D99FF', '#7C5CFF', '#00C97E', '#FFD000', '#FF3B6B'],
        });
      }
    } catch (err) {}
  }

  FluidSite.THEMES = THEMES;
  FluidSite.appConfig = appConfig;
  FluidSite.rgba = rgba;
  FluidSite.showToast = showToast;
  FluidSite.copyText = copyText;
  FluidSite.buildConfigJson = buildConfigJson;
  FluidSite.saveFile = saveFile;
  FluidSite.popConfetti = popConfetti;
})((window.FluidSite = window.FluidSite || {}));
