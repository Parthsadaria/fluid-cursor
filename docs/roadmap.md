# Roadmap & Upcoming Features

Here's what's planned next for Fluid Cursor. Nothing here is set in stone — ideas and bug reports in **[Issues](https://github.com/Parthsadaria/fluid-cursor/issues)** help shape what gets built first!

## Shipped in v1.2.0

- [x] **Faster Morph & Render Pipeline** — flat-float blob/Catmull-Rom math, HiDPI cached still cursor sprite, 3-pass curved blur
- [x] **Smoother Feel** — soft `tanh` tail turns, snappier return, livelier click squish, subtle ~2% landing settle pop, tapering ripples
- [x] **Startup & Scheduling Polish** — pre-warmed sprite/blur, `gc.freeze()`, no early working-set trim, `THREAD_PRIORITY_ABOVE_NORMAL`
- [x] **DPI & Taskbar Fixes** — physical `ptScreenPos` Win32 checks, `DWMWA_CLOAKED` occlusion guard, `nativeEvent` crash fix
- [x] **Live `--console` Logs** — real-time `fps`, `tick`, `paint`, `state`, `yield`, and `[SPIKE]` timing breakdowns

## Shipped in v1.1.0

- [x] **First-Run Welcome Screen** — pick feel + look, see **`Ctrl+Alt+Q`**, **`Ctrl+Alt+P`**, and tray controls
- [x] **Per-App Profiles (`App Rules`)** — `Native`, `Still` (0 stretch), `Spotlight`, `Snappy`, `Liquid`, `Subtle` per app/tab
- [x] **Hang Detection & System Transitions** — shared-memory heartbeat watchdog, lock/unlock/sleep/RDP/display/UAC/logoff hooks
- [x] **Fullscreen, RDP & Shell Flyout Auto-Yield** — hides cleanly with `SW_HIDE`
- [x] **Raw Input Wake & Battery Saver** — wakes instantly on mouse input, caps blur & frame rate on Battery Saver
- [x] **Single-Instance Mutex & `Ctrl+Alt+P` Pause Hotkey** — second launch opens Settings
- [x] **`Restore-Cursor.cmd`, Rotating Log & Diagnostics Button** — easy recovery & bug reports

## Shipped in v1.0.1

- [x] **2-Column Settings Studio** — real 64-sample Catmull-Rom interactive sandbox, offline icons, 0 extra RAM when closed
- [x] **Custom Color Studio & Opacity** — HSV, Hue, Opacity & Hex picker (opens only when `Custom` is selected)
- [x] **In-App Update Check** — gentle background check against GitHub Releases (never auto-downloads)
- [x] **Live Release Link on Website** — always points to the latest GitHub Release
- [x] **Lag Fix & Cleaner Defaults** — cached startup check, `Auto Shapes` & `Click Squish` ON by default

## Exploring

- [ ] **Extra Cursor Styles**
  Optional alternate silhouettes like a minimal dot, thin ring, or retro chunky pointer.
- [ ] **Optional Click Sounds**
  Subtle soft-pop or mechanical click audio packs for screen recordings.
- [ ] **Keystroke Bubble Companion**
  Small clean pill showing shortcuts you press during demos/tutorials.
- [ ] **Signed Installer & Single-File Option**
  One-click setup wizard with Start Menu shortcut and fewer SmartScreen prompts.
- [ ] **Export / Import Shareable Profiles**
  Share your favorite theme + motion feel as a tiny JSON preset file.

## Already Shipped (v1.0.0)

- [x] Continuous 13-shape morphing cursor (`Dark`, `Light`, `Frost`, `Accent`)
- [x] Dark frosted glass Settings Window with live shape preview
- [x] Spotlight / Recording Mode with soft glow + left/right click rings
- [x] Chrome / Edge `grab` & `grabbing` cursor learning
- [x] Multi-monitor DPI scaling (`Match Windows Scale` & `Match Physical Size`)
- [x] Idle sleep & lightweight background polling
- [x] Separate safety watchdog + **`Ctrl + Alt + Q`** emergency reset
- [x] Auto-save `config.json`, ignore list, and `Start with Windows`
