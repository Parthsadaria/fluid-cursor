# Troubleshooting

Quick answers for the most common Windows questions.

## My mouse disappeared or looks stuck
- Press **`Ctrl + Alt + Q`** anytime to immediately restore your normal Windows cursor and close the app.
- Or run `FluidCursor.exe --restore` from Command Prompt / PowerShell.
- Even if Fluid Cursor is force-closed in Task Manager, the background safety helper restores your Windows cursor automatically.

## Windows SmartScreen warns "Windows protected your PC"
Because `v1.0.0` is not code-signed yet, Windows shows a caution popup on first launch. Click **More info** → **Run anyway**. You can verify the download's SHA-256 hash against `checksums.txt` on the release page.

## Cursor hides behind Start Menu, Taskbar, or Alt+Tab
That's a Windows security band rule for normal apps. Right-click the tray icon and choose **Enable Above Alt+Tab (Admin)** (or click **Enable (Admin)** in **Settings → Smart**). Approve the one-time UAC prompt and your cursor will render right on top.

## Fluid Cursor switches back to the normal mouse on a website or app
Two common reasons:
1. The app uses its own custom cursor (like a Photoshop brush, Figma tool, or game crosshair). Fluid Cursor intentionally steps aside so you get the right tool icon.
2. For Chrome/Edge dragging hands (Google Maps, Figma, Trello), open **Settings → Smart → Browser Dragging Hand**, click **Detect Open Hand (3s)** or **Detect Dragging (4s)**, and hover over that area so Fluid Cursor learns it.

## I want the normal cursor in one specific app or game
Open **Settings → Smart → Ignored Apps & Websites** and add part of the app name or window title (for example: `valorant`, `blender`, `photoshop`, or `figma`). It saves automatically.

## Multi-monitor cursor size feels off between 1080p and 4K
Go to **Settings → Smart → Multiple Monitors** and toggle between **Match Windows Scale** (respects each screen's Windows % setting) and **Match Physical Size** (keeps the physical size similar across different resolutions).

## Settings Window looks flat instead of blurred
- Check that **Transparency effects** is turned on in Windows: **Settings → Personalization → Colors → Transparency effects**.
- On Windows 10, blur still works with rounded edges; Windows 11 gives native rounded corners and Acrylic blur automatically.

## Still stuck?
Open a **[Bug Report](https://github.com/Parthsadaria/fluid-cursor/issues/new?template=bug_report.yml)** and mention your Windows version and screen setup.
