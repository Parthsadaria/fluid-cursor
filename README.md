<p align="center">
  <img src="docs/assets/banner.png" alt="Fluid Cursor — a cool, smooth liquid mouse cursor for Windows" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Parthsadaria/fluid-cursor/releases/latest">
    <img src="https://img.shields.io/badge/Download-v1.0.0-0D99FF?style=for-the-badge&logo=windows&logoColor=white" alt="Download v1.0.0" />
  </a>
  <img src="https://img.shields.io/badge/Windows-10%20%26%2011%20(64--bit)-111318?style=for-the-badge" alt="Windows 10 & 11" />
  <img src="https://img.shields.io/badge/Target%20FPS-Matches%20Screen%20Hz-00C97E?style=for-the-badge" alt="Matches Screen Hz" />
  <img src="https://img.shields.io/badge/Price-Free-FFD000?style=for-the-badge" alt="Free" />
</p>

<p align="center">
  <strong>A cool cursor for Windows.</strong><br />
  Soft black arrow when you move slow. Stretchy liquid drop when you flick fast. Snaps right back the moment you stop.
</p>

<p align="center">
  <a href="#download--setup">Download</a> ·
  <a href="#what-it-looks-like">Screenshots</a> ·
  <a href="#whats-inside">Features</a> ·
  <a href="#performance">FPS &amp; Performance</a> ·
  <a href="#coming-soon">Upcoming</a> ·
  <a href="docs/getting-started.md">Docs</a>
</p>

---

## Why I made it

Windows has had basically the same stiff pointer forever. **Fluid Cursor** swaps it out for a soft, rounded cursor that actually moves like something alive — without getting in the way of games, slowing down your PC, or disappearing if something goes wrong.

- **Free** to download and use on Windows 10 & 11 (64-bit)
- **No installer needed** — unzip and double-click `FluidCursor.exe`
- **Easy panic button** — press **`Ctrl + Alt + Q`** anytime to get your normal mouse back instantly
- **Closed source** — this repo hosts the releases, website, and docs

---

## What it looks like

### Smooth liquid morphing
It's one single shape that bends and melts as you speed up — never a choppy image swap.

<p align="center">
  <img src="docs/assets/morph-strip.png" alt="Fluid Cursor morphing smoothly from arrow to liquid drop" width="100%" />
</p>

### 4 themes that work on dark and light screens

<p align="center">
  <img src="docs/assets/themes.png" alt="Dark, Light, Frost, and Accent cursor themes" width="100%" />
</p>

### All 13 built-in shapes
Links, dragging hands, typing bars, resize arrows, loading spinners — every common Windows pointer gets the same soft rounded look.

<p align="center">
  <img src="docs/assets/shapes.png" alt="All 13 Fluid Cursor shapes" width="100%" />
</p>

### Settings window (opens only when you want it)
Right-click the tray icon and hit **Open Settings…**. It uses real Windows frosted glass blur, plain English controls, and drops its memory right back down when you close it.

<p align="center">
  <img src="docs/assets/settings-preview.png" alt="Fluid Cursor Settings Window preview" width="100%" />
</p>

---

## Download & Setup

1. Grab **`FluidCursor-v1.0.0-win64.zip`** (~22 MB) from **[Releases](https://github.com/Parthsadaria/fluid-cursor/releases/latest)**.
2. **Unzip** it anywhere you like (e.g. `Documents\FluidCursor`).
3. Double-click **`FluidCursor.exe`**.

That's it. You'll see a small dart icon in your Windows system tray.

| Action | How |
| --- | --- |
| **Pause / Resume** | Left-click the tray icon |
| **Open Settings** | Right-click tray icon → **Open Settings…** |
| **Quick Theme / Spotlight** | Right-click tray icon |
| **Start with Windows** | Toggle inside **Settings → Smart** or the tray menu |
| **Emergency Reset** | Press **`Ctrl + Alt + Q`** anywhere |
| **Quit Cleanly** | Right-click tray icon → **Quit & Restore Cursor** |

> Need more detail? Check **[Getting Started](docs/getting-started.md)** or **[Troubleshooting](docs/troubleshooting.md)**.

---

## What's inside

- **4 Themes:** `Dark`, `Light`, `Frost`, and `Accent` — previewed live over dark and light backgrounds
- **Motion Controls:** Quick feel presets (**Snappy**, **Liquid**, **Subtle**) plus sliders for stretch, return speed, melt sensitivity, size, and speed blur
- **Spotlight Mode (for screen recordings & demos):** Soft warm glow around your cursor + white left-click ring and blue right-click ring
- **Respects Games & Custom Apps:** Automatically steps aside when a game hides the mouse or an app shows its own custom tool icon
- **Browser Hand Detection:** Can learn Chrome/Edge's dragging hand on sites like Google Maps or Figma so it keeps morphing smoothly instead of switching back
- **Multi-Monitor Friendly:** Keeps cursor size consistent across mixed-DPI screens (Windows Scale or Physical Size mode)
- **Ignore List:** Add any app name or browser tab title (like `photoshop`, `valorant`, `figma`) to use the regular Windows cursor there
- **Show Over Start Menu & Alt+Tab:** Optional Admin mode (`Enable (Admin)`) keeps your cursor visible above Taskbar, Start Menu, and Alt+Tab
- **Auto-Saves Everything:** Every change writes straight to `config.json` automatically
- **Safety Helper:** A separate tiny watcher restores your normal Windows mouse immediately if the app is force-closed

---

## Performance

The overlay matches your monitor's refresh rate automatically (`16 ms` at 60 Hz, `8 ms` at 120 Hz, `7 ms` at 144 Hz, capped at `4 ms` / 250 FPS). When your mouse sits still, it draws **0 frames** and eases polling to 60 Hz until you move again.

<p align="center">
  <img src="docs/assets/benchmark.png" alt="Measured frame cost on 144 Hz display" width="100%" />
</p>

| Monitor | Target Rate | Behavior |
| --- | --- | --- |
| 60 Hz | ~62.5 FPS | Full refresh rate |
| 120 Hz | ~125 FPS | Full refresh rate |
| 144 Hz | ~142.9 FPS | Tested on `B156HAN15.H` (1.70 ms slow / 4.93 ms heavy flick) |
| 240 Hz+ | 250 FPS cap | Full silky responsiveness |
| Stationary / Idle | **0 repaints** | Drops polling to 60 Hz after ~0.35 s, wakes on first move |

*Bundle size:* **~22 MB zipped** (~55 MB unzipped).

---

## Coming soon

Here's what's planned for future updates — see the full **[Roadmap](docs/roadmap.md)** for details:

| Status | Feature |
| --- | --- |
| 🔜 Next | **Custom color themes** — pick your own fill, outline, and glow colors |
| 🔜 Next | **In-app update check** — gentle notice when a new version drops |
| 🔜 Next | **Per-app presets** — e.g. Spotlight on OBS, Subtle on VS Code |
| 💡 Exploring | **Click sound packs** — optional tiny mechanical / soft pop sounds |
| 💡 Exploring | **Extra cursor styles** — pill dot, minimal ring, retro chunky dart |
| 💡 Exploring | **Portable `.exe` & installer option** — one-click setup with shortcuts |
| 💡 Exploring | **Keystroke bubble overlay** — handy companion for recording tutorials |

Have an idea? Drop it in **[Issues](https://github.com/Parthsadaria/fluid-cursor/issues)**!

---

## Docs

- **[Getting Started](docs/getting-started.md)** — Install, tray controls, updating, and uninstalling
- **[Features Guide](docs/features.md)** — Plain-English tour of every tab and feature
- **[Config Reference](docs/configuration.md)** — All `config.json` options and defaults
- **[Roadmap](docs/roadmap.md)** — Planned features and ideas
- **[Troubleshooting](docs/troubleshooting.md)** — Fixes for common Windows quirks
- **[Changelog](CHANGELOG.md)** — What changed in each version

---

## License & Notes

Fluid Cursor is **freeware (closed source)** — free to download and use personally on Windows 10 & 11. Please don't redistribute modified binaries without permission.

Built by **[Parth Sadaria](https://github.com/Parthsadaria)**.
