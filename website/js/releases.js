(function (FluidSite) {
  'use strict';

  const REPO = 'Parthsadaria/fluid-cursor';
  const API_URL = `https://api.github.com/repos/${REPO}/releases/latest`;
  const FALLBACK_PAGE = `https://github.com/${REPO}/releases/latest`;
  const CACHE_KEY = 'fluid_cursor_latest_release_v1';
  const CACHE_TTL_MS = 10 * 60 * 1000;

  const FALLBACK_RELEASE = {
    version: '1.0.1',
    tag: 'v1.0.1',
    assetName: 'FluidCursor-v1.0.1-win64.zip',
    downloadUrl: FALLBACK_PAGE,
    releaseUrl: FALLBACK_PAGE,
    sizeLabel: '~22 MB',
    publishedAt: '',
  };

  function formatSize(bytes) {
    if (!bytes || bytes <= 0) return '~22 MB';
    const mb = bytes / (1024 * 1024);
    return mb >= 1 ? `${mb.toFixed(1)} MB` : `${Math.round(bytes / 1024)} KB`;
  }

  function applyRelease(info) {
    FluidSite.latestRelease = info;

    document.querySelectorAll('[data-release-version]').forEach((el) => {
      el.textContent = info.tag;
    });
    document.querySelectorAll('[data-release-size]').forEach((el) => {
      el.textContent = info.sizeLabel;
    });
    document.querySelectorAll('[data-release-notes-link]').forEach((el) => {
      el.setAttribute('href', info.releaseUrl);
    });

    const dlBtn = document.getElementById('modal-dl-exe');
    if (dlBtn) {
      dlBtn.setAttribute('href', info.downloadUrl);
      dlBtn.setAttribute('download', info.assetName || '');
      dlBtn.textContent = `Download ${info.tag}`;
    }

    const subtitle = document.getElementById('dl-modal-subtitle');
    if (subtitle) {
      subtitle.textContent = `Windows 10 & 11 • ${info.tag} • Free`;
    }

    const title = document.getElementById('dl-release-title');
    if (title) {
      title.textContent = `Fluid Cursor ${info.tag}`;
    }

    const desc = document.getElementById('dl-release-desc');
    if (desc) {
      desc.textContent = `Fast, low-RAM portable zip (${info.sizeLabel}). Unzip & double-click FluidCursor.exe.`;
    }
  }

  function parseGitHubRelease(data) {
    const tag = String(data.tag_name || '').trim() || FALLBACK_RELEASE.tag;
    const version = tag.replace(/^v/i, '');
    const assets = Array.isArray(data.assets) ? data.assets : [];
    const zipAsset = assets.find((a) => String(a.name || '').toLowerCase().endsWith('.zip'));
    return {
      version,
      tag,
      assetName: zipAsset ? String(zipAsset.name) : '',
      downloadUrl: zipAsset ? String(zipAsset.browser_download_url) : String(data.html_url || FALLBACK_PAGE),
      releaseUrl: String(data.html_url || FALLBACK_PAGE),
      sizeLabel: zipAsset ? formatSize(Number(zipAsset.size)) : '~22 MB',
      publishedAt: String(data.published_at || '').slice(0, 10),
    };
  }

  function initLatestRelease() {
    applyRelease(FALLBACK_RELEASE);

    try {
      const cachedRaw = sessionStorage.getItem(CACHE_KEY);
      if (cachedRaw) {
        const cached = JSON.parse(cachedRaw);
        if (cached && Date.now() - cached.ts < CACHE_TTL_MS && cached.info) {
          applyRelease(cached.info);
          return;
        }
      }
    } catch (err) {}

    fetch(API_URL, { headers: { Accept: 'application/vnd.github+json' } })
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error('HTTP ' + res.status))))
      .then((data) => {
        const info = parseGitHubRelease(data);
        applyRelease(info);
        try {
          sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), info }));
        } catch (err) {}
      })
      .catch(() => {
        // Keep graceful fallback pointing to github.com/.../releases/latest
      });
  }

  FluidSite.latestRelease = FALLBACK_RELEASE;
  FluidSite.initLatestRelease = initLatestRelease;
})((window.FluidSite = window.FluidSite || {}));
