"""Lightweight rotating log and clipboard diagnostics report."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import platform
import sys

from PyQt6.QtCore import QT_VERSION_STR
from PyQt6.QtWidgets import QApplication

from . import __version__
from .config import CONFIG_PATH

MAX_LOG_BYTES = 256 * 1024


def get_log_path() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home()) / "FluidCursor"
    return base / "fluid_cursor.log"


def log_event(message: str) -> None:
    """Appends a timestamped line to a small 256 KB rotating log (never raises)."""
    try:
        path = get_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            bak = path.with_suffix(".log.1")
            bak.unlink(missing_ok=True)
            os.replace(path, bak)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] {message}\n")
    except OSError:
        pass


def _tail_log(max_lines: int = 25) -> str:
    try:
        path = get_log_path()
        if not path.exists():
            return "(no log entries yet)"
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:]) if lines else "(empty)"
    except OSError:
        return "(unreadable)"


def build_diagnostics_report(overlay) -> str:
    from .win32_safety import (
        is_battery_saver_on,
        is_exclusive_fullscreen,
        is_remote_session,
    )

    st = overlay.get_status_dict()
    screens_info: list[str] = []
    app = QApplication.instance()
    if app is not None:
        for idx, scr in enumerate(app.screens()):
            g = scr.geometry()
            screens_info.append(
                f"  - Monitor {idx + 1}: {scr.name()} {g.width()}x{g.height()} "
                f"@ ({g.x()},{g.y()}) dpr={scr.devicePixelRatio():.2f} hz={scr.refreshRate():.1f}"
            )

    lines = [
        f"Fluid Cursor v{__version__} Diagnostics",
        f"Windows: {platform.platform()} (build {sys.getwindowsversion().build})",
        f"Python: {platform.python_version()} | Qt: {QT_VERSION_STR} | Frozen: {bool(getattr(sys, 'frozen', False))}",
        f"Config: {CONFIG_PATH}",
        f"State: paused={st['paused']} uiaccess={st['uiaccess']} band={st['band']} theme={st['theme']}",
        f"Motion: stretch={st['stretchiness']:.2f} snap={st['morph_speed']:.2f} thresh={st['threshold_speed']:.0f} "
        f"size={st['cursor_scale']:.2f} opacity={st['cursor_opacity']:.2f} blur={st['blur_strength']:.2f}",
        f"Flags: auto_state={st['auto_state']} squish={st['click_squish']} ripple={st['click_ripple']} "
        f"auto_hide={st['auto_hide']} present={st['presentation_mode']} dpi={st['dpi_scaling']}/{st['dpi_mode']}",
        f"Runtime: remote={is_remote_session()} fullscreen={is_exclusive_fullscreen()} "
        f"battery_saver={is_battery_saver_on()} dpi_factor={st['dpi_factor']:.2f}",
        f"Monitors ({len(screens_info)}):",
        *screens_info,
        "Recent Log:",
        _tail_log(25),
    ]
    return "\n".join(lines)
