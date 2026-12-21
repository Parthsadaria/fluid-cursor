# Roadmap & Upcoming Features

Here's what's planned next for Fluid Cursor. Nothing here is set in stone — ideas and bug reports in **[Issues](https://github.com/Parthsadaria/fluid-cursor/issues)** help shape what gets built first!

## Next Up

- [ ] **Per-App Profiles**
  Automatically switch feel or mode per app — for example, Spotlight Mode when OBS or PowerPoint is active, and Subtle when coding in VS Code.
- [ ] **Quick Global Toggle Hotkey**
  Customizable shortcut to pause/resume or toggle Spotlight Mode mid-recording without touching the tray.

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
