# Changelog

All notable updates to **Fluid Cursor**.

## v1.0.0 — Initial Release

First public Windows 64-bit release (`FluidCursor-v1.0.0-win64.zip`).

### Highlights
- **Liquid morphing cursor** with 13 smooth rounded shapes (`arrow`, `pointer`, `grab`, `grabbing`, `text`, `crosshair`, `not_allowed`, `resize_h`, `resize_v`, `resize_nwse`, `resize_nesw`, `wait`, `progress`)
- **4 themes:** `Dark`, `Light`, `Frost`, and `Accent`
- **Modern Settings Window** with Windows Acrylic blur, 4 clean tabs (`Style`, `Motion`, `Spotlight`, `Smart`), live shape preview, and presets (`Snappy`, `Liquid`, `Subtle`)
- **Spotlight Mode** for screen recordings with a soft glow and customizable left/right click rings
- **Browser Hand Detection** to capture and recognize custom `grab` / `grabbing` cursors in Chrome and Edge
- **Multi-Monitor DPI Scaling** (`Match Windows Scale` or `Match Physical Size`) with smooth transitions across screens
- **Performance optimizations:** monitor-matched refresh rate (up to 250 FPS cap), idle sleep (0 repaints when still), adaptive idle polling, and RAM trimming after closing Settings
- **Safety net:** separate watchdog helper restores the normal Windows mouse on crash or force-close, plus global **`Ctrl + Alt + Q`** reset hotkey
- **Standalone spinner** for both `Loading` (`wait`) and `Working` (`progress`) states
- **Ignore list, auto-save (`config.json`), Start with Windows, and optional Admin mode** to display above Alt+Tab / Start Menu / Taskbar
