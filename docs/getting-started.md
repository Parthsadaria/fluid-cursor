# Getting Started

Getting Fluid Cursor running takes less than 30 seconds.

## 1. Download & Unzip

1. Go to the **[Latest Release](https://github.com/Parthsadaria/fluid-cursor/releases/latest)**.
2. Download **`FluidCursor-v1.1.0-win64.zip`** (~23 MB).
3. Right-click the `.zip` → **Extract All…** and place the folder somewhere permanent, like `C:\Users\<You>\Documents\FluidCursor`.

> **Tip:** Don't run `FluidCursor.exe` directly from inside the zip preview window — extract the folder first so Windows can load its companion `_internal` folder and save your `config.json`.

## 2. Launch

Double-click **`FluidCursor.exe`**.

If Windows SmartScreen pops up ("Windows protected your PC"), click **More info** → **Run anyway**. This happens because the app is currently unsigned.

Once launched:
- Your mouse immediately switches to the rounded **Dark** Fluid Cursor.
- A tiny dart icon appears in your **System Tray** (near the clock — check the `^` arrow if it's tucked away).

## 3. Basic Controls

| Goal | What to do |
| --- | --- |
| Pause / Resume | **`Ctrl + Alt + P`** or **left-click** the tray icon |
| Open Settings | **Right-click** the tray icon → **Open Settings…** |
| Switch Theme quickly | Right-click tray icon → **Theme** |
| Toggle Spotlight Mode | Right-click tray icon → **Presentation Mode** |
| Run above Start Menu & Alt+Tab | Right-click tray icon → **Enable Above Alt+Tab (Admin)** |
| Start automatically with Windows | Toggle **Start with Windows** in tray menu or Settings |
| Emergency reset | Press **`Ctrl + Alt + Q`** anytime |
| Quit completely | Right-click tray icon → **Quit & Restore Cursor** |

## 4. Updating to a New Version

1. Quit Fluid Cursor from the tray menu.
2. Download and extract the newer zip release.
3. Copy your old `config.json` into the new folder (or skip it if your config is saved in `%APPDATA%\FluidCursor\config.json` — it's picked up automatically).
4. Launch the new `FluidCursor.exe`.

## 5. Uninstalling

1. Turn off **Start with Windows** in the tray menu (if enabled).
2. Click **Quit & Restore Cursor**.
3. Delete the extracted `FluidCursor-v1.1.0` folder.

That's it — nothing is left modifying your system cursors.
