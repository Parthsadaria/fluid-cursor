# Changelog

All notable updates to **Fluid Cursor**.

## v1.2.0 — Faster Motion, Sharper Sprite & Live Console Logs

### Performance
- **Faster morph math:** rewrote the curved tail and Catmull-Rom path builder in [geometry.py](fluid_cursor/geometry.py) and [physics.py](fluid_cursor/physics.py) using flat float lists and reused buffers instead of creating hundreds of `QPointF` objects per frame (flick CPU math `0.81 ms` → `0.27 ms`)
- **HiDPI cached still cursor:** settled cursor shapes (and the base behind `wait`/`progress` spinners) are drawn once at exact monitor DPI (`dpr`) and reused until shape, size, theme, or opacity changes — fixes the blurry still cursor on 125%+ DPI displays
- **Cheaper motion blur:** cut blur passes from 6 to 3 (`2` on Battery Saver), switched distant ghosts to fill-only, and switched shadow/blur pens to `BevelJoin` (`~3.36 ms` → `~1.39 ms` offline; `0.53–1.20 ms` live at `136–144 FPS`)
- **Skip pointless repaints:** normal slow moves skip repainting when the shape isn't changing, while keeping repaints active during curved flicks so trails never freeze
- **Smoother startup:** removed `trim_working_set()` from the 450 ms startup timer (no more page-fault stutter right as you start moving), pre-warmed the HiDPI sprite and one curved blur draw at startup, added `gc.freeze()`, and set the cursor thread to `THREAD_PRIORITY_ABOVE_NORMAL`

### Feel & Polish
- **Softer curved turns:** replaced the hard angle cap on the tail spine with a soft `tanh` clamp so tight turns bend smoothly
- **Curved blur:** motion blur ghosts now hug the curved tail spine instead of sticking straight out
- **Snappier timing & clicks:** quicker melt-in (`0.032`) and snap-back (`0.042`), livelier click squish spring (`540 / 22`), a subtle ~2% landing settle pop after brisk flicks (tip stays pinned at `(0, 0)`), and smoother tapering click ripples

### Fixes & Tools
- **Fixed `nativeEvent` crash:** moved system transition listening in [system_events.py](fluid_cursor/system_events.py) to a hidden `0×0` helper widget without calling `super().nativeEvent()` on PyQt6 Windows
- **Fixed 125%+ DPI hit detection:** Win32 checks (`is_higher_band_obstructing`, `is_occluded_by_upper_window`, `match_app_rule`, DPI lookup) now use exact physical coords from `CURSORINFO.ptScreenPos` instead of logical Qt coords
- **Taskbar & popup guard:** added `DWMWA_CLOAKED`-aware `is_occluded_by_upper_window()` plus cached window band/metadata TTLs so the cursor yields cleanly instead of vanishing behind the Windows 11 taskbar
- **Added `--console`:** prints live `fps`, `tick`, `paint`, `state`, `morph`, `dpi`, `yield`, and `[SPIKE]` breakdowns in real time (zero overhead when off)

## v1.1.0 — Reliability, System Transitions & QoL

### Safety & Stability
- **Hang detection in watchdog:** 16-byte named shared-memory heartbeat (`Local\FluidCursorHB_<pid>`) — if the UI freezes for >4s (and isn't suspended/paused), the watchdog restores the normal Windows cursor automatically
- **Obeys `CURSOR_SUPPRESSED`:** hides the dart during pen/touch input in addition to `CURSOR_SHOWING` off
- **System transition hooks** ([system_events.py](fluid_cursor/system_events.py)): lock/unlock & RDP (`WTSRegisterSessionNotification`), sleep/resume (`WM_POWERBROADCAST`), display dock/undock (`WM_DISPLAYCHANGE`), Windows theme/pointer-size changes (`WM_SETTINGCHANGE`), UAC secure desktop (`EVENT_SYSTEM_DESKTOPSWITCH`), and logoff/shutdown (`WM_QUERYENDSESSION` / `WM_ENDSESSION`)
- **Fullscreen, RDP & Shell flyout auto-yield:** yields with real `SW_HIDE` on exclusive fullscreen (`SHQueryUserNotificationState`), remote desktop (`SM_REMOTESESSION`), and Start/Search flyouts (`StartMenuExperienceHost.exe`, `SearchHost.exe`, `ShellExperienceHost.exe`)
- **Single-instance named mutex:** launching `FluidCursor.exe` a second time opens Settings instead of killing the running cursor
- **Separate Pause hotkey:** **`Ctrl + Alt + P`** pauses/resumes without quitting (great for screen sharing), distinct from **`Ctrl + Alt + Q`** panic reset
- **`Restore-Cursor.cmd`** generated automatically inside release builds

### Performance & Hardening
- **Raw Input (`WM_INPUT`) wake** with slower 64 ms idle fallback poll (still works over elevated windows)
- **Battery saver mode (`GetSystemPowerStatus`):** cuts blur passes from 6 to 2 and caps at 60 fps when Battery Saver is active
- **Cheaper blur:** skips all blur passes below `0.04` blur intensity
- **Settings bridge hardening:** validates `Host` header against `127.0.0.1:<port>`, focuses an already-open Settings window, and stops the loopback server if the page heartbeat stops for 14s

### Polish & Accessibility
- **First-run Welcome Screen:** pick a starter feel (`Snappy`, `Liquid`, `Subtle`) and theme (`Dark`, `Light`, `Frost`, `Accent`), see **`Ctrl+Alt+Q`** emergency reset, **`Ctrl+Alt+P`** pause hotkey, and where Settings lives (re-open anytime with `--welcome`)
- **Per-App Profiles (`App Rules`):** upgrade the Ignore List so each app or tab title can use a temporary profile (`Native`, `Still` zero-stretch for Figma/Photoshop, `Spotlight` for PowerPoint/OBS, `Snappy`, `Liquid`, or `Subtle`) without overwriting your saved settings. Legacy `ignore_apps` migrates automatically!
- **Diagnostics button & rotating log:** `Diagnostics` link in the Settings footer copies Windows build, monitors, DPI, runtime flags, and the last 25 log lines to the clipboard
- **Respects Windows accessibility settings:** honors reduced animations (`SPI_GETCLIENTAREAANIMATION`) and pointer size (`CursorSize`)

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
