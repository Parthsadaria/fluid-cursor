<p align="center">
  <img src="docs/assets/banner.png" alt="Fluid Cursor — a cool, smooth liquid mouse cursor for Windows" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Parthsadaria/fluid-cursor/releases/latest">
    <img src="https://img.shields.io/badge/Download-v1.2.0-0D99FF?style=for-the-badge&logo=windows&logoColor=white" alt="Download v1.2.0" />
  </a>
  <img src="https://img.shields.io/badge/Windows-10%20%26%2011%20(64--bit)-111318?style=for-the-badge" alt="Windows 10 & 11" />
  <img src="https://img.shields.io/badge/License-MIT-00C97E?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Free%20%26%20Open%20Source-FFD000?style=for-the-badge" alt="Free and Open Source" />
</p>

<p align="center">
  <strong>A cool cursor for Windows.</strong><br />
  Soft black arrow when you move slow. Stretchy liquid drop when you flick fast. Snaps right back the moment you stop.
</p>

<p align="center">
  <a href="#download--setup">Download</a> ·
  <a href="#what-it-looks-like">Screenshots</a> ·
  <a href="#whats-inside">Features</a> ·
  <a href="#run-from-source">Run from Source</a> ·
  <a href="#coming-soon">Upcoming</a> ·
  <a href="docs/getting-started.md">Docs</a>
</p>

---

## Why I made it

Windows has had basically the same stiff pointer forever. **Fluid Cursor** swaps it out for a soft, rounded cursor that actually moves like something alive — without getting in the way of games, slowing down your PC, or disappearing if something goes wrong.

- **Free & open source** (MIT License) for Windows 10 & 11 (64-bit)
- **No installer needed** — unzip and double-click `FluidCursor.exe`
- **Easy panic button** — press **`Ctrl + Alt + Q`** anytime to get your normal mouse back instantly
- **Lightweight** — sleeps when your mouse isn't moving

---

## What it looks like

### Smooth liquid morphing
It's one single shape that bends and melts as you speed up — never a choppy image swap.

<p align="center">
  <img src="docs/assets/morph-strip.png" alt="Fluid Cursor morphing smoothly from arrow to liquid drop" width="100%" />
</p>

### 4 built-in themes + Custom color studio

<p align="center">
  <img src="docs/assets/themes.png" alt="Dark, Light, Frost, and Accent cursor themes" width="100%" />
</p>

### All 13 built-in shapes
Links, dragging hands, typing bars, resize arrows, loading spinner, and working arrow + mini spinner — every common Windows pointer gets the same soft rounded look.

<p align="center">
  <img src="docs/assets/shapes.png" alt="All 13 Fluid Cursor shapes" width="100%" />
</p>

### Settings studio (opens only when you want it)
Right-click the tray icon and hit **Open Settings…**. It opens a clean 2-column dark studio with a real interactive liquid sandbox, custom color picker, and update checker — and drops back to **0 extra RAM** when you close it.

<p align="center">
  <img src="docs/assets/settings-preview.png" alt="Fluid Cursor Settings Window preview" width="100%" />
</p>

---

## Download & Setup

1. Grab **`FluidCursor-v1.2.0-win64.zip`** (~23 MB) from **[Releases](https://github.com/Parthsadaria/fluid-cursor/releases/latest)**.
2. **Unzip** it anywhere you like (e.g. `Documents\FluidCursor`).
3. Double-click **`FluidCursor.exe`**.

That's it. You'll see a small dart icon in your Windows system tray.

| Action | How |
| --- | --- |
| **Pause / Resume** | **`Ctrl + Alt + P`** or left-click the tray icon |
| **Open Settings** | Right-click tray icon → **Open Settings…** |
| **Quick Theme / Spotlight** | Right-click tray icon |
| **Start with Windows** | Toggle inside **Settings → Smart** or the tray menu |
| **Emergency Reset** | Press **`Ctrl + Alt + Q`** anywhere |
| **Live Debug Logs** | Run `FluidCursor.exe --console` (or `python run.py --console`) |
| **Quit Cleanly** | Right-click tray icon → **Quit & Restore Cursor** |

> Need more detail? Check **[Getting Started](docs/getting-started.md)** or **[Troubleshooting](docs/troubleshooting.md)**.

---

## What's inside

- **4 Built-in Themes + Custom Color Studio:** `Dark`, `Light`, `Frost`, `Accent`, or pick custom Fill, Outline, Shadow, and Ring colors with opacity & hex
- **Motion Controls:** Quick feel presets (**Snappy**, **Liquid**, **Subtle**) plus sliders for stretch, return speed, melt threshold, size, opacity, and motion blur
- **In-App Update Check:** Gentle check against GitHub Releases (never downloads silently)
- **Spotlight Mode (for screen recordings & demos):** Soft warm glow around your cursor + white left-click ring and blue right-click ring
- **Respects Games & Custom Apps:** Automatically steps aside when a game hides the mouse or an app shows its own custom tool icon
- **Browser Hand Detection:** Can learn Chrome/Edge's dragging hand on sites like Google Maps or Figma so it keeps morphing smoothly instead of switching back
- **Multi-Monitor Friendly:** Keeps cursor size consistent across mixed-DPI screens (Windows Scale or Physical Size mode)
- **Per-App Profiles (`App Rules`):** Give any app or tab title its own temporary profile — e.g. `Still` (zero stretch) in Figma, `Spotlight` in PowerPoint, or `Native` in Valorant
- **First-Run Welcome Screen:** Pick a feel & look on first launch and see the shortcuts in 5 seconds
- **Built for Windows Edge Cases:** Watchdog hang detection, lock/unlock/sleep/RDP/UAC/shutdown transitions, exclusive fullscreen auto-yield, Battery Saver mode, Raw Input wake, and `Restore-Cursor.cmd` in the zip
- **Single-Instance & Diagnostics:** Launching a second time opens Settings instead of restarting; one-click **Diagnostics** copies debug info + rotating log
- **Show Over Start Menu & Alt+Tab:** Optional Admin mode (`Enable (Admin)`) keeps your cursor visible above Taskbar, Start Menu, and Alt+Tab
- **Auto-Saves Everything:** Every change writes straight to `config.json` automatically
- **Safety Helper:** A separate tiny watcher restores your normal Windows mouse immediately if the app is force-closed

---

## Run from Source

Want to tweak it or build the `.exe` yourself?

```powershell
git clone https://github.com/Parthsadaria/fluid-cursor.git
cd fluid-cursor
pip install -r requirements.txt
python run.py
```

Build the Windows `.exe` (requires `pyinstaller`):

```powershell
pip install pyinstaller
python build_exe.py
```

---

## Coming soon

Here's what's planned for future updates — see the full **[Roadmap](docs/roadmap.md)** for details:

| Status | Feature |
| --- | --- |
| 💡 Exploring | **Click sound packs** — optional tiny mechanical / soft pop sounds |
| 💡 Exploring | **Extra cursor styles** — pill dot, minimal ring, retro chunky dart |
| 💡 Exploring | **Portable `.exe` & installer option** — one-click setup with shortcuts |
| 💡 Exploring | **Keystroke bubble overlay** — handy companion for recording tutorials |

Have an idea or want to contribute? Open an issue or PR in **[Issues](https://github.com/Parthsadaria/fluid-cursor/issues)**!

---

## Docs

- **[Getting Started](docs/getting-started.md)** — Install, tray controls, updating, and uninstalling
- **[Features Guide](docs/features.md)** — Plain-English tour of every tab and feature
- **[Config Reference](docs/configuration.md)** — All `config.json` options and defaults
- **[Roadmap](docs/roadmap.md)** — Planned features and ideas
- **[Troubleshooting](docs/troubleshooting.md)** — Fixes for common Windows quirks
- **[Changelog](CHANGELOG.md)** — What changed in each version

---

## License

Open source under the **[MIT License](LICENSE)**.

Built by **[Parth Sadaria](https://github.com/Parthsadaria)**.
