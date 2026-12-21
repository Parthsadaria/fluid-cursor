(function (FluidSite) {
  'use strict';

  const {
    appConfig,
    showToast,
    copyText,
    buildConfigJson,
    saveFile,
    popConfetti,
    fitCanvas,
  } = FluidSite;

  function initBentoDemos(playground) {
    // Alt+Tab demo
    const altTabBtn = document.getElementById('alttab-toggle-btn');
    const altTabBadge = document.getElementById('alttab-mode-badge');
    const altTabDemoCursor = document.getElementById('alttab-demo-cursor');
    let altTabTop = true;

    altTabBtn.addEventListener('click', () => {
      altTabTop = !altTabTop;
      if (altTabTop) {
        altTabBtn.textContent = 'Always on top: ON';
        altTabBtn.className = 'rounded-full bg-figamber text-ink border-2 border-ink px-3.5 py-1.5 text-xs font-bold shadow-stampsm hover:brightness-105 transition active:translate-y-0.5';
        altTabBadge.textContent = 'Cursor stays on top';
        altTabBadge.className = 'text-figmint';
        altTabDemoCursor.style.opacity = '1';
      } else {
        altTabBtn.textContent = 'Always on top: OFF';
        altTabBtn.className = 'rounded-full bg-white text-ink border-2 border-ink px-3.5 py-1.5 text-xs font-bold shadow-stampsm transition active:translate-y-0.5';
        altTabBadge.textContent = 'Hidden behind Alt+Tab';
        altTabBadge.className = 'text-figcoral';
        altTabDemoCursor.style.opacity = '0.08';
      }
    });

    document.querySelectorAll('.alttab-app-card').forEach((card) => {
      card.addEventListener('click', () => {
        document.querySelectorAll('.alttab-app-card').forEach((c) => {
          c.classList.remove('border-figamber');
          c.classList.add('border-transparent');
        });
        card.classList.remove('border-transparent');
        card.classList.add('border-figamber');
      });
    });

    // Safety Net EKG + Instant Recovery Demo
    const crashBtn = document.getElementById('sim-crash-btn');
    const crashLog = document.getElementById('crash-log');
    const watchdogMs = document.getElementById('watchdog-ms');
    const ekgCanvas = document.getElementById('watchdog-ekg-canvas');
    const ekgSamples = new Array(80).fill(0);
    let ekgState = 'alive';
    let crashBusy = false;

    function triggerWatchdogDemo(source = 'kill') {
      if (crashBusy) return;
      crashBusy = true;
      ekgState = 'dead';
      crashBtn.textContent = 'Restoring…';
      watchdogMs.textContent = 'Detected crash';
      watchdogMs.className = 'text-xs font-bold text-figcoral';
      crashLog.innerHTML =
        source === 'panic'
          ? '<span class="text-figamber font-bold">⚡</span> Ctrl+Alt+Q pressed — resetting mouse'
          : '<span class="text-figcoral font-bold">✕</span> App closed unexpectedly — safety helper kicked in';
      setTimeout(() => {
        ekgState = 'recovering';
        watchdogMs.textContent = 'Bringing back…';
        watchdogMs.className = 'text-xs font-bold text-figamber';
        crashLog.innerHTML = '<span class="text-figblue font-bold">↻</span> Restoring your default Windows cursor…';
      }, 320);
      setTimeout(() => {
        ekgState = 'alive';
        watchdogMs.textContent = 'Back in 0.08s ✓';
        watchdogMs.className = 'text-xs font-bold text-figmint';
        crashLog.innerHTML = '<span class="text-figmint font-bold">✓</span> Normal Windows mouse restored safely';
        crashBtn.textContent = 'Test instant recovery';
        crashBusy = false;
      }, 820);
    }

    crashBtn.addEventListener('click', () => triggerWatchdogDemo('kill'));
    const panicRow = document.getElementById('panic-key-row');
    panicRow.addEventListener('click', () => {
      panicRow.querySelectorAll('.keycap').forEach((k) => k.classList.add('pressed'));
      setTimeout(() => panicRow.querySelectorAll('.keycap').forEach((k) => k.classList.remove('pressed')), 320);
      triggerWatchdogDemo('panic');
    });
    window.addEventListener('keydown', (e) => {
      const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      const el = panicRow.querySelector(`[data-key="${k}"]`);
      if (el) el.classList.add('pressed');
    });
    window.addEventListener('keyup', (e) => {
      const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      const el = panicRow.querySelector(`[data-key="${k}"]`);
      if (el) el.classList.remove('pressed');
    });

    // Smart Pause Hover Switcher
    const yieldPill = document.getElementById('yield-status-pill');
    const yieldLabel = document.getElementById('yield-preview-label');
    const YIELD_INFO = {
      fluid: { pill: 'Active', pCls: 'rounded-full bg-figmint text-ink border border-ink px-2.5 py-0.5 text-[11px] font-bold', left: 'Normal browsing', right: 'Fluid ON' },
      custom: { pill: 'Paused', pCls: 'rounded-full bg-figamber text-ink border border-ink px-2.5 py-0.5 text-[11px] font-bold', left: 'Custom app tool', right: 'Stepped aside' },
      game: { pill: 'Hidden', pCls: 'rounded-full bg-ink text-white border border-ink px-2.5 py-0.5 text-[11px] font-bold', left: 'Fullscreen game', right: 'Out of your way' },
    };
    document.querySelectorAll('.yield-zone-btn').forEach((btn) => {
      const activate = () => {
        const info = YIELD_INFO[btn.getAttribute('data-yield')];
        if (!info) return;
        document.querySelectorAll('.yield-zone-btn').forEach((b) => {
          b.className = 'yield-zone-btn rounded-xl bg-white text-ink border-2 border-ink py-2.5 px-1 text-[11px] font-bold transition hover:bg-figamber';
        });
        btn.className = 'yield-zone-btn rounded-xl bg-ink text-white border-2 border-ink py-2.5 px-1 text-[11px] font-bold transition';
        yieldPill.textContent = info.pill;
        yieldPill.className = info.pCls;
        yieldLabel.innerHTML = `<span>${info.left}</span><span class="text-figamber font-bold">${info.right}</span>`;
      };
      btn.addEventListener('mouseenter', activate);
      btn.addEventListener('click', activate);
    });

    // Multi-Screen Slider
    const dpiSlider = document.getElementById('dpi-slider');
    const dpiFluidDart = document.getElementById('dpi-fluid-dart');
    const dpiRawDart = document.getElementById('dpi-raw-dart');
    const dpiRawMm = document.getElementById('dpi-raw-mm');
    const dpiHzPill = document.getElementById('dpi-hz-pill');
    function syncDpi() {
      const dpi = parseInt(dpiSlider.value, 10);
      dpiFluidDart.style.transform = 'scale(1)';
      if (dpi === 96) {
        dpiRawDart.style.transform = 'scale(1)';
        dpiRawMm.textContent = 'Others · Normal';
        dpiHzPill.textContent = '60 Hz';
      } else if (dpi === 144) {
        dpiRawDart.style.transform = 'scale(0.72)';
        dpiRawMm.textContent = 'Others · Small';
        dpiHzPill.textContent = '144 Hz';
      } else {
        dpiRawDart.style.transform = 'scale(0.5)';
        dpiRawMm.textContent = 'Others · Tiny';
        dpiHzPill.textContent = '240 Hz';
      }
    }
    dpiSlider.addEventListener('input', syncDpi);
    syncDpi();

    // Mini Video / Recording Pad
    const demoPadCanvas = document.getElementById('demo-pad-canvas');
    const demoPadHaloBtn = document.getElementById('demo-pad-halo-btn');
    let demoPadHalo = true;
    const demoPadRipples = [];
    const demoPadPos = { x: 110, y: 48 };

    demoPadHaloBtn.addEventListener('click', () => {
      demoPadHalo = !demoPadHalo;
      demoPadHaloBtn.textContent = demoPadHalo ? 'Glow ON' : 'Glow OFF';
      demoPadHaloBtn.className = demoPadHalo
        ? 'rounded-full bg-white border-2 border-ink px-2.5 py-0.5 text-[11px] font-bold shadow-[0_2px_0_0_#0B0B0D]'
        : 'rounded-full bg-ink/15 border-2 border-ink/40 px-2.5 py-0.5 text-[11px] font-bold';
    });
    demoPadCanvas.addEventListener('mousemove', (e) => {
      const r = demoPadCanvas.getBoundingClientRect();
      demoPadPos.x = e.clientX - r.left;
      demoPadPos.y = e.clientY - r.top;
    }, { passive: true });
    demoPadCanvas.addEventListener('mousedown', (e) => {
      const r = demoPadCanvas.getBoundingClientRect();
      const btn = e.button === 2 ? 'right' : 'left';
      if (demoPadRipples.length >= 6) demoPadRipples.shift();
      demoPadRipples.push({ x: e.clientX - r.left, y: e.clientY - r.top, p: 0, btn });
    });
    demoPadCanvas.addEventListener('contextmenu', (e) => e.preventDefault());

    // Taskbar Menu Mockup + Quick Action Chips
    const trayPauseBtn = document.getElementById('tray-sim-pause');
    const trayStateEl = document.getElementById('tray-sim-state');
    const trayThemeBtn = document.getElementById('tray-sim-theme');
    const trayStartupBtn = document.getElementById('tray-sim-startup');
    const trayStartupVal = document.getElementById('tray-sim-startup-val');
    const THEME_ORDER = ['dark', 'light', 'frost', 'accent'];
    let traySimPaused = false;
    let traySimStartup = true;

    trayPauseBtn.addEventListener('click', () => {
      traySimPaused = !traySimPaused;
      trayStateEl.textContent = traySimPaused ? 'Paused' : 'Active';
      trayStateEl.className = traySimPaused ? 'text-figamber font-bold' : 'text-figmint font-bold';
      trayPauseBtn.firstElementChild.textContent = traySimPaused ? 'Resume Fluid Cursor' : 'Pause Fluid Cursor';
    });
    trayThemeBtn.addEventListener('click', () => {
      const next = THEME_ORDER[(THEME_ORDER.indexOf(appConfig.theme) + 1) % THEME_ORDER.length];
      playground.applyTheme(next);
      showToast(`Theme switched to ${next}`, 'blue');
    });
    trayStartupBtn.addEventListener('click', () => {
      traySimStartup = !traySimStartup;
      trayStartupVal.textContent = traySimStartup ? 'ON' : 'OFF';
      trayStartupVal.className = traySimStartup ? 'text-[11px] font-bold text-figmint' : 'text-[11px] font-bold text-zinc-400';
    });

    const cliOutput = document.getElementById('cli-output');
    const QUICK_ACTIONS = {
      liquid: { text: 'Switched to Extra Liquid feel — try flicking your mouse!', fn: () => playground.applyPreset('liquid') },
      frost: { text: 'Switched to Frost glass look — saved automatically.', fn: () => playground.applyTheme('frost') },
      snappy: { text: 'Back to Snappy default feel.', fn: () => playground.applyPreset('snappy') },
      startup: { text: 'Auto-start enabled — ready silently every time Windows boots.', fn: null },
    };
    document.querySelectorAll('.cli-chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        const act = QUICK_ACTIONS[chip.getAttribute('data-cli-cmd')];
        if (!act) return;
        if (act.fn) act.fn();
        cliOutput.innerHTML = `<span class="text-figmint font-bold">✓</span> ${act.text}`;
      });
    });

    const state = {
      ekgCanvas,
      demoPadCanvas,
      ekgVisible: false,
      demoPadVisible: false,
    };

    return {
      state,
      renderEkg(clock) {
        if (!state.ekgVisible || !ekgCanvas) return;
        const { ctx, width, height } = fitCanvas(ekgCanvas);
        ctx.clearRect(0, 0, width, height);
        const phase = clock * 4.5;
        let sample = 0;
        if (ekgState === 'alive') {
          const m = phase % (Math.PI * 2);
          if (m > 0.3 && m < 0.55) sample = -0.88;
          else if (m >= 0.55 && m < 0.8) sample = 0.65;
          else if (m >= 0.8 && m < 1.1) sample = -0.25;
          else sample = Math.sin(phase * 2) * 0.04;
        } else if (ekgState === 'dead') {
          sample = (Math.random() - 0.5) * 0.08;
        } else {
          sample = Math.sin(phase * 14) * 0.72;
        }
        ekgSamples.push(sample);
        if (ekgSamples.length > 80) ekgSamples.shift();

        ctx.beginPath();
        const mid = height * 0.54;
        const amp = height * 0.36;
        for (let i = 0; i < ekgSamples.length; i++) {
          const px = (i / (ekgSamples.length - 1)) * width;
          const py = mid + ekgSamples[i] * amp;
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = ekgState === 'dead' ? '#FF3B6B' : ekgState === 'recovering' ? '#FFD000' : '#00C97E';
        ctx.lineWidth = 2.4;
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';
        ctx.stroke();
      },
      renderDemoPad(dt) {
        if (!state.demoPadVisible || !demoPadCanvas) return;
        const { ctx, width, height } = fitCanvas(demoPadCanvas);
        ctx.clearRect(0, 0, width, height);
        if (demoPadHalo) {
          const g = ctx.createRadialGradient(demoPadPos.x, demoPadPos.y, 2, demoPadPos.x, demoPadPos.y, 32);
          g.addColorStop(0, 'rgba(255, 208, 0, 0.50)');
          g.addColorStop(0.6, 'rgba(255, 208, 0, 0.16)');
          g.addColorStop(1, 'rgba(255, 208, 0, 0)');
          ctx.fillStyle = g;
          ctx.beginPath(); ctx.arc(demoPadPos.x, demoPadPos.y, 32, 0, Math.PI * 2); ctx.fill();
        }
        for (let i = demoPadRipples.length - 1; i >= 0; i--) {
          const r = demoPadRipples[i];
          r.p += dt / 0.42;
          if (r.p >= 1) { demoPadRipples.splice(i, 1); continue; }
          const rad = 5 + 32 * (1 - Math.pow(1 - r.p, 2.2));
          ctx.strokeStyle = r.btn === 'right'
            ? `rgba(13, 153, 255, ${1 - r.p})`
            : `rgba(255, 255, 255, ${1 - r.p})`;
          ctx.lineWidth = 2.4;
          ctx.beginPath(); ctx.arc(r.x, r.y, rad, 0, Math.PI * 2); ctx.stroke();
        }
        ctx.save();
        ctx.translate(demoPadPos.x, demoPadPos.y);
        ctx.scale(0.85, 0.85);
        ctx.beginPath();
        ctx.moveTo(0, 0); ctx.lineTo(11, 10); ctx.lineTo(6.5, 11); ctx.lineTo(3, 16.5); ctx.closePath();
        ctx.fillStyle = '#0B0B0D'; ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2; ctx.lineJoin = 'round';
        ctx.fill(); ctx.stroke();
        ctx.restore();
      },
    };
  }

  function initModalAndFaq() {
    const dlModal = document.getElementById('download-modal');
    function openModal() {
      dlModal.classList.remove('hidden');
      dlModal.classList.add('flex');
      popConfetti();
      if (typeof gsap !== 'undefined') {
        gsap.fromTo('.modal-card', { scale: 0.92, y: 18, opacity: 0 }, { scale: 1, y: 0, opacity: 1, duration: 0.28, ease: 'back.out(1.6)' });
      }
    }
    function closeModal() {
      dlModal.classList.add('hidden');
      dlModal.classList.remove('flex');
    }
    document.querySelectorAll('[data-open-download]').forEach((b) => b.addEventListener('click', openModal));
    document.getElementById('close-download-modal').addEventListener('click', closeModal);
    dlModal.addEventListener('click', (e) => { if (e.target === dlModal) closeModal(); });
    window.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });

    const dlConfigBtn = document.getElementById('modal-dl-config');
    if (dlConfigBtn) {
      dlConfigBtn.addEventListener('click', () => {
        saveFile('config.json', buildConfigJson(), 'application/json');
        showToast('Saved config.json — place next to FluidCursor.exe', 'mint');
      });
    }
    const dlExeBtn = document.getElementById('modal-dl-exe');
    if (dlExeBtn) {
      dlExeBtn.addEventListener('click', () => {
        const tag = (FluidSite.latestRelease && FluidSite.latestRelease.tag) || 'latest';
        showToast(`Downloading Fluid Cursor ${tag}…`, 'blue');
      });
    }
    const copyQuickBtn = document.getElementById('modal-copy-cmd');
    if (copyQuickBtn) {
      copyQuickBtn.addEventListener('click', () =>
        copyText('Ctrl+Alt+Q', 'Copied reset shortcut!')
      );
    }

    document.querySelectorAll('.faq-trigger').forEach((btn) => {
      btn.addEventListener('click', () => {
        const item = btn.closest('.faq-item');
        if (!item) return;
        const nextOpen = item.getAttribute('data-open') !== 'true';
        item.setAttribute('data-open', String(nextOpen));
        btn.setAttribute('aria-expanded', String(nextOpen));
        setTimeout(() => {
          if (typeof ScrollTrigger !== 'undefined') ScrollTrigger.refresh();
        }, 320);
      });
    });
  }

  FluidSite.initBentoDemos = initBentoDemos;
  FluidSite.initModalAndFaq = initModalAndFaq;
})((window.FluidSite = window.FluidSite || {}));
