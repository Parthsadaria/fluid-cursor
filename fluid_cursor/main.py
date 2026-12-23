import argparse
import atexit
import ctypes
import gc
import os
from pathlib import Path
import queue
import signal
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from .cli import start_cmd_loop
from .config import THEMES, CursorConfig
from .diagnostics import log_event
from .overlay import FluidCursorOverlay
from .startup import disable_startup, enable_startup, get_startup_status
from .system_events import SystemEventListener
from .tray import FluidCursorTray
from .uiaccess import ensure_uiaccess_or_relaunch, has_uiaccess, is_admin, relaunch_as_admin
from .win32_safety import (
    SafeSystemCursorManager,
    SingleInstanceGuard,
    begin_high_res_timer,
    boost_thread_priority,
    end_high_res_timer,
    restore_system_cursors,
    signal_existing_instance,
    trim_working_set,
)

PID_FILE = Path.home() / ".fluid_cursor.pid"


def _stop_running_instance() -> bool:
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        return False
    if pid == os.getpid():
        return False

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k32.OpenProcess(0x0001, False, pid)
    if not h:
        PID_FILE.unlink(missing_ok=True)
        return False
    try:
        ok = bool(k32.TerminateProcess(h, 0))
    finally:
        k32.CloseHandle(h)
    restore_system_cursors()
    PID_FILE.unlink(missing_ok=True)
    return ok


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Modular crash-safe fluid cursor")
    p.add_argument("--restore", action="store_true", help="Restore Windows cursors and exit")
    p.add_argument("--stop", action="store_true", help="Stop any background Fluid Cursor instance")
    p.add_argument("--uiaccess", action="store_true", help="Elevate to ZBID_UIACCESS (above Alt+Tab)")
    p.add_argument("--background", action="store_true", help="Run silently in tray without CMD prompt")
    p.add_argument("--no-tray", action="store_true", help="Disable Windows system tray icon")
    p.add_argument("--console", action="store_true", help="Show real-time FPS, latency, and yield logs")
    p.add_argument("--welcome", action="store_true", help="Open first-run welcome screen")
    p.add_argument("--startup", choices=["on", "off", "status"], help="Configure Windows startup and exit")
    p.add_argument("--stretch", type=float, help="Tail stretch (0.2-2.5)")
    p.add_argument("--snap", type=float, help="Morph speed (0.3-2.5)")
    p.add_argument("--thresh", type=float, help="Melt speed px/s (50-700)")
    p.add_argument("--size", type=float, help="Cursor scale (0.7-2.0)")
    p.add_argument("--blur", type=float, help="Motion blur (0.0-2.0)")
    p.add_argument("--theme", choices=[*THEMES.keys(), "custom"], help="Color theme")
    p.add_argument("--_uiaccess-child", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--_watchdog", type=int, help=argparse.SUPPRESS)
    return p.parse_args()


def _ensure_console_attached() -> None:
    """Attaches a live console window when launched with --console from pythonw/GUI exe."""
    if sys.stdout is not None:
        try:
            sys.stdout.isatty()
            return
        except Exception:
            pass
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if k32.AllocConsole():
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            sys.stderr = open("CONOUT$", "w", encoding="utf-8", buffering=1)
    except Exception:
        pass


def main() -> None:
    args = parse_args()
    if args.console:
        _ensure_console_attached()

    if args._watchdog is not None:
        from .win32_safety import run_watchdog_loop

        run_watchdog_loop(args._watchdog)
        return

    if args.restore:
        restore_system_cursors()
        print("Windows system cursors restored.")
        return

    if args.stop:
        if _stop_running_instance():
            print("Stopped background Fluid Cursor instance and restored cursors.")
        else:
            restore_system_cursors()
            print("No running Fluid Cursor instance found.")
        return

    if args.startup:
        if args.startup == "on":
            _, msg = enable_startup()
            print(msg)
        elif args.startup == "off":
            _, msg = disable_startup()
            print(msg)
        else:
            print("Startup:", get_startup_status())
        return

    if args.uiaccess or is_admin():
        if not has_uiaccess():
            if is_admin():
                ensure_uiaccess_or_relaunch(background=args.background)
            elif args.uiaccess and not args.background:
                if relaunch_as_admin(["--uiaccess"]):
                    return

    # Single-instance mutex: second normal launch opens Settings instead of killing cursor
    instance_guard = None
    if not args._uiaccess_child and not args.uiaccess:
        instance_guard = SingleInstanceGuard()
        if instance_guard.already_running:
            signal_existing_instance()
            instance_guard.close()
            return
    else:
        _stop_running_instance()

    try:
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    log_event(f"Starting Fluid Cursor (uiaccess={has_uiaccess()}, frozen={bool(getattr(sys, 'frozen', False))}).")

    cfg = CursorConfig.load()
    overrides_applied = False
    if args.stretch is not None:
        cfg.stretchiness = args.stretch
        overrides_applied = True
    if args.snap is not None:
        cfg.morph_speed = args.snap
        overrides_applied = True
    if args.thresh is not None:
        cfg.threshold_speed = args.thresh
        overrides_applied = True
    if args.size is not None:
        cfg.cursor_scale = args.size
        overrides_applied = True
    if args.blur is not None:
        cfg.blur_strength = args.blur
        overrides_applied = True
    if args.theme is not None:
        cfg.theme = args.theme
        overrides_applied = True
    cfg.clamp()
    if overrides_applied:
        cfg.save()

    timer_boosted = begin_high_res_timer()
    boost_thread_priority()
    cursor_mgr = SafeSystemCursorManager()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    tray: FluidCursorTray | None = None
    cmd_queue: queue.SimpleQueue = queue.SimpleQueue()
    reply_queue: queue.SimpleQueue = queue.SimpleQueue()

    overlay = FluidCursorOverlay(cfg, cursor_mgr, cmd_queue, reply_queue)
    event_listener = SystemEventListener(overlay)
    overlay.attach_system_hooks(instance_guard=instance_guard, event_listener=event_listener)

    def _cleanup_all() -> None:
        overlay.cleanup_hooks()
        if instance_guard is not None:
            instance_guard.close()
        if tray is not None:
            try:
                tray.hide()
            except Exception:
                pass
        cursor_mgr.cleanup()
        if PID_FILE.exists():
            try:
                if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    PID_FILE.unlink(missing_ok=True)
            except OSError:
                pass
        if timer_boosted:
            end_high_res_timer()

    def _global_excepthook(exc_type, exc_value, exc_tb) -> None:
        _cleanup_all()
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _global_excepthook
    atexit.register(_cleanup_all)
    app.aboutToQuit.connect(_cleanup_all)
    signal.signal(signal.SIGINT, lambda *_: app.quit())

    if not args.no_tray and QSystemTrayIcon.isSystemTrayAvailable():
        tray = FluidCursorTray(overlay)
        overlay.attach_tray(tray)
        tray.show()

    try:
        if not cursor_mgr.hide():
            if not args.background:
                print("Could not start crash-safety watchdog; aborting safely.")
            return

        overlay.show()
        event_listener.attach(int(overlay.winId()))
        if args.console:
            overlay.enable_console_logs(True)
        # Freeze startup objects so Gen-2 GC stays out of the way WITHOUT trimming active working set
        # (calling trim_working_set() 450ms after launch caused page-fault stutter during early moves).
        QTimer.singleShot(800, gc.freeze)
        if cfg.check_updates:
            QTimer.singleShot(4000, lambda: overlay.check_for_updates(manual=False))
        if args.welcome or not cfg.first_run_done:
            QTimer.singleShot(350, lambda: overlay.open_settings(tab="welcome"))

        interactive = (
            not args.background
            and not args.console
            and sys.stdin is not None
            and hasattr(sys.stdin, "isatty")
            and sys.stdin.isatty()
        )
        if interactive:
            start_cmd_loop(
                cmd_queue,
                reply_queue,
                uiaccess_active=has_uiaccess(),
                tray_active=tray is not None,
            )

        exit_code = app.exec()
    finally:
        _cleanup_all()

    sys.exit(exit_code)
