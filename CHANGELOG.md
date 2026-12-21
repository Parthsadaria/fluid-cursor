# Changelog

All notable updates to **Fluid Cursor**.

## v1.0.1 — New 2-Column Settings Studio, Custom Colors & Update Check

Windows 64-bit release (`FluidCursor-v1.0.1-win64.zip`).

### What's New
- **Brand-new 2-column Settings Studio** (local HTML/CSS/JS running in Edge `--app` mode):
  - Opens only when you want it — **0 MB extra RAM when closed**, zero extra `.exe` bloat, works offline with crisp inline SVG icons
  - **Real 64-sample Catmull-Rom interactive sandbox** matching the real cursor's curved liquid tail, velocity melt, shutter blur, click squish, ripples, and Presentation glow
  - Clean `Plus Jakarta Sans` + `Inter` + `JetBrains Mono` typography (with instant offline system fallbacks)
  - All 13 shapes (`Auto` + primary strip + `More ▾` sheet), `Snappy` / `Liquid` / `Subtle` presets, `Ignore List`, `Config` folder button, and `Admin Mode` button all in one view
- **Custom Cursor Colors & Opacity:**
  - New **5th `Custom` theme** (built-in `Dark`, `Light`, `Frost`, and `Accent` stay untouched)
  - Built-in dark **Color Studio** (2D color pad, hue bar, opacity bar, `#RRGGBB` input, and quick swatches) for **Fill**, **Outline**, **Shadow**, and **Ring** — only opens when you click `Custom`
  - New master **Opacity** slider (`25%–100%`)
- **In-App Update Checker:**
  - Lightweight background check against GitHub Releases (never auto-downloads silently)
  - Quiet version pill in the Settings header lights up blue when a new version is out, plus tray menu entry & optional `Auto-check on launch` toggle
- **Website Connected to Latest Release:**
  - Download button, version tags, file size, and release notes link pull straight from GitHub Releases (with safe fallback)

### Fixes & Polish
- **Fixed major mouse lag while Settings is open:** `get_startup_status()` was spawning `schtasks.exe` on every status poll on the main thread; it's now cached in memory (`0.017 ms` for 50 calls)
- **Fixed Settings window icon:** now displays the real Fluid Cursor dark rounded dart icon (`favicon.ico` + `favicon.svg`)
- **Cleaner defaults:** `Auto Shapes` and `Click Squish` start **ON**; `Click Ring`, `Auto-Hide`, `Presentation Mode`, and `Browser Grab Learning` start **OFF**

## v1.0.0 — Initial Release

First public Windows 64-bit release (`FluidCursor-v1.0.0-win64.zip`).

### Highlights
- **Liquid morphing cursor** with 13 smooth rounded shapes (`arrow`, `pointer`, `grab`, `grabbing`, `text`, `crosshair`, `not_allowed`, `resize_h`, `resize_v`, `resize_nwse`, `resize_nesw`, `wait`, `progress`)
- **4 themes:** `Dark`, `Light`, `Frost`, and `Accent`
- **Spotlight Mode** for screen recordings with a soft glow and customizable left/right click rings
- **Browser Hand Detection** to capture and recognize custom `grab` / `grabbing` cursors in Chrome and Edge
- **Multi-Monitor DPI Scaling** (`Match Windows Scale` or `Match Physical Size`) with smooth transitions across screens
- **Lightweight:** sleeps when still, trims RAM after closing Settings
- **Safety net:** separate watchdog helper restores the normal Windows mouse on crash or force-close, plus global **`Ctrl + Alt + Q`** reset hotkey
- **Working cursor:** arrow with a small loading spinner badge tucked beside it (`progress`), while `Loading` (`wait`) stays the standalone spinner disc
- **Ignore list, auto-save (`config.json`), Start with Windows, and optional Admin mode** to display above Alt+Tab / Start Menu / Taskbar
