(function (FluidSite) {
  'use strict';

  const {
    initShaders,
    initGlobalCursor,
    initCompareSlider,
    initPlayground,
    initMorphLabAndTiles,
    initBentoDemos,
    initModalAndFaq,
    initLatestRelease,
  } = FluidSite;

  if (typeof initLatestRelease === 'function') initLatestRelease();

  const shaders = initShaders();
  const globalCursor = initGlobalCursor(shaders);
  const compareSlider = initCompareSlider();
  const playground = initPlayground();
  const morphLab = initMorphLabAndTiles();
  const bento = initBentoDemos(playground);
  initModalAndFaq();

  const visObserver = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (e.target === shaders.state.heroSection) shaders.state.heroShaderVisible = e.isIntersecting;
      if (e.target === shaders.state.bentoBanner) shaders.state.bentoShaderVisible = e.isIntersecting;
      if (e.target === bento.state.ekgCanvas) bento.state.ekgVisible = e.isIntersecting;
      if (e.target === bento.state.demoPadCanvas) bento.state.demoPadVisible = e.isIntersecting;
      if (e.target === compareSlider.state.cmpFrame) compareSlider.state.visible = e.isIntersecting;
      if (e.target === playground.state.pgCanvas) playground.state.visible = e.isIntersecting;
      if (e.target === morphLab.state.morphCanvas) morphLab.state.morphLabVisible = e.isIntersecting;
      if (e.target === morphLab.state.statesGrid) morphLab.state.tilesVisible = e.isIntersecting;
      if (e.target === shaders.state.ctaBox) shaders.state.ctaShaderVisible = e.isIntersecting;
    });
  }, { threshold: 0.05 });

  [
    shaders.state.heroSection,
    shaders.state.bentoBanner,
    bento.state.ekgCanvas,
    bento.state.demoPadCanvas,
    compareSlider.state.cmpFrame,
    playground.state.pgCanvas,
    morphLab.state.morphCanvas,
    morphLab.state.statesGrid,
    shaders.state.ctaBox,
  ]
    .filter(Boolean)
    .forEach((el) => visObserver.observe(el));

  let lastTs = performance.now();
  let clock = 0;

  function frame(ts) {
    const dt = Math.max(0.001, Math.min(0.05, (ts - lastTs) / 1000));
    lastTs = ts;
    clock += dt;

    shaders.renderHero(
      dt,
      clock,
      globalCursor.globalActor.speed,
      globalCursor.hasMovedMouse(),
      globalCursor.heroSpeedEl,
      globalCursor.globalActor.morph
    );
    compareSlider.render(dt, clock);
    playground.render(dt, clock);
    morphLab.stepMorph(clock);
    morphLab.renderTiles(dt);
    shaders.renderBento(clock);
    bento.renderEkg(clock);
    bento.renderDemoPad(dt);
    shaders.renderCta(dt, clock);
    globalCursor.render(dt);

    requestAnimationFrame(frame);
  }

  window.addEventListener('load', () => {
    let lenis = null;
    try {
      if (typeof Lenis !== 'undefined') {
        lenis = new Lenis({ duration: 1.0, smoothWheel: true });
        if (typeof ScrollTrigger !== 'undefined') lenis.on('scroll', ScrollTrigger.update);
      }
    } catch (err) {}

    try {
      if (typeof gsap !== 'undefined') {
        if (typeof ScrollTrigger !== 'undefined') gsap.registerPlugin(ScrollTrigger);
        if (lenis) {
          gsap.ticker.add((t) => lenis.raf(t * 1000));
          gsap.ticker.lagSmoothing(0);
        }

        gsap.from('.hero-stagger', {
          y: 26,
          opacity: 0,
          duration: 0.72,
          stagger: 0.075,
          ease: 'power3.out',
          clearProps: 'transform,opacity',
        });

        gsap.to('.hero-sticker', {
          y: -10,
          rotation: '+=2.5',
          duration: 2.6,
          stagger: 0.35,
          repeat: -1,
          yoyo: true,
          ease: 'sine.inOut',
        });

        if (typeof ScrollTrigger !== 'undefined') {
          gsap.utils.toArray('.reveal-head').forEach((el) => {
            gsap.from(el, {
              y: 24,
              opacity: 0,
              duration: 0.62,
              ease: 'power2.out',
              clearProps: 'transform,opacity',
              scrollTrigger: { trigger: el, start: 'top 86%', once: true },
            });
          });

          gsap.from('.bento-item', {
            y: 28,
            opacity: 0,
            duration: 0.56,
            stagger: 0.07,
            ease: 'power2.out',
            clearProps: 'transform,opacity',
            scrollTrigger: { trigger: '#tech', start: 'top 76%', once: true },
          });

          gsap.from('.step-card', {
            y: 22,
            opacity: 0,
            duration: 0.5,
            stagger: 0.1,
            ease: 'power2.out',
            clearProps: 'transform,opacity',
            scrollTrigger: { trigger: '#setup', start: 'top 80%', once: true },
          });
        }
      } else if (lenis) {
        const rafLenis = (t) => { lenis.raf(t); requestAnimationFrame(rafLenis); };
        requestAnimationFrame(rafLenis);
      }
    } catch (err) {}

    globalCursor.syncGlobalCursorUI();
    morphLab.renderMorphLab();
    requestAnimationFrame(frame);
  });
})((window.FluidSite = window.FluidSite || {}));
