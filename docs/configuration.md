# Configuration Reference (`config.json`)

Every change you make in the Settings window, tray menu, or browser hand learner is automatically saved to **`config.json`**.

## Where is `config.json` stored?

1. Right next to `FluidCursor.exe` if that folder is writable (portable mode).
2. Otherwise `%APPDATA%\FluidCursor\config.json` (for read-only folders like `Program Files`).

## Default Example

```json
{
  "stretchiness": 1.0,
  "morph_speed": 1.0,
  "threshold_speed": 220.0,
  "cursor_scale": 1.08,
  "cursor_opacity": 1.0,
  "blur_strength": 1.0,
  "theme": "dark",
  "custom_fill_rgba": [16, 18, 24, 255],
  "custom_outline_rgba": [255, 255, 255, 255],
  "custom_shadow_rgba": [0, 0, 0, 56],
  "custom_ripple_rgba": [56, 148, 255, 180],
  "auto_state": true,
  "auto_hide": false,
  "smart_custom_cursor": true,
  "click_squish": true,
  "click_ripple": false,
  "forced_state": "auto",
  "ignore_apps": [],
  "presentation_mode": false,
  "halo_radius": 24.0,
  "halo_opacity": 0.28,
  "left_ripple_rgba": [255, 255, 255, 215],
  "right_ripple_rgba": [56, 148, 255, 230],
  "halo_color_rgba": [255, 224, 102, 255],
  "learn_browser_grab": false,
  "learned_grab_hashes": [],
  "learned_grabbing_hashes": [],
  "dpi_scaling": true,
  "dpi_mode": "effective",
  "check_updates": true
}
```

## Quick Guide to Fields

| Field | Range / Values | What it does |
| --- | --- | --- |
| `stretchiness` | `0.2` – `2.5` | Trail length when moving fast |
| `morph_speed` | `0.3` – `2.5` | How fast it morphs and snaps back |
| `threshold_speed` | `50` – `700` | Speed (px/s) needed before melting into a drop |
| `cursor_scale` | `0.7` – `2.0` | Overall cursor size |
| `cursor_opacity` | `0.25` – `1.0` | Overall cursor opacity |
| `blur_strength` | `0.0` – `2.0` | Directional motion blur amount |
| `theme` | `dark`, `light`, `frost`, `accent`, `custom` | Color palette |
| `custom_fill_rgba` | `[r, g, b, a]` | Custom theme fill color |
| `custom_outline_rgba` | `[r, g, b, a]` | Custom theme outline color |
| `custom_shadow_rgba` | `[r, g, b, a]` | Custom theme shadow color |
| `custom_ripple_rgba` | `[r, g, b, a]` | Custom theme click-ring color |
| `auto_state` | `true` / `false` | Follow Windows cursor shapes automatically (default `true`) |
| `auto_hide` | `true` / `false` | Hide on fullscreen video / hidden OS cursor (default `false`) |
| `smart_custom_cursor` | `true` / `false` | Step aside for custom app/site cursors |
| `click_squish` | `true` / `false` | Gentle bounce on left-click (default `true`) |
| `click_ripple` | `true` / `false` | Expanding ring on clicks (default `false`) |
| `forced_state` | `auto` or any shape name | Lock to one shape instead of following Windows |
| `ignore_apps` | list of strings | Apps or tab titles where native cursor is used |
| `presentation_mode` | `true` / `false` | Turns on Spotlight glow + left/right click rings |
| `halo_radius` | `10` – `64` | Spotlight glow radius (px) |
| `halo_opacity` | `0.05` – `0.75` | Spotlight glow strength |
| `left_ripple_rgba` | `[r, g, b, a]` | Left-click ring color |
| `right_ripple_rgba` | `[r, g, b, a]` | Right-click ring color |
| `halo_color_rgba` | `[r, g, b, a]` | Spotlight glow tint |
| `learn_browser_grab` | `true` / `false` | Match learned Chrome/Edge dragging hand icons |
| `learned_grab_hashes` | list of hex strings | Saved open-hand cursor signatures |
| `learned_grabbing_hashes` | list of hex strings | Saved grabbing-fist cursor signatures |
| `dpi_scaling` | `true` / `false` | Enable multi-monitor size matching |
| `dpi_mode` | `effective` / `raw` | Match Windows % scale or physical size |
| `check_updates` | `true` / `false` | Silently check GitHub Releases on launch |

*Note:* If you type an out-of-range number, Fluid Cursor safely clamps it back into range on load.
