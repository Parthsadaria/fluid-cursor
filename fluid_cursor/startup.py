from pathlib import Path
import subprocess
import sys
import winreg

from .uiaccess import is_admin

TASK_NAME = "FluidCursorStartup"
REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_NAME = "FluidCursor"
CREATE_NO_WINDOW = 0x08000000


def _resolve_pythonw() -> Path:
    exe = Path(sys.executable)
    pw = exe.with_name("pythonw.exe")
    return pw if pw.exists() else exe


def _resolve_entry_script() -> Path:
    return Path(sys.argv[0]).resolve()


def _task_exists() -> bool:
    res = subprocess.run(
        ["schtasks", "/Query", "/TN", TASK_NAME],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )
    return res.returncode == 0


def _reg_exists() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, REG_NAME)
            return True
    except OSError:
        return False


def _remove_reg() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, REG_NAME)
    except OSError:
        pass


def _remove_task() -> bool:
    res = subprocess.run(
        ["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW,
    )
    return res.returncode == 0


def get_startup_status() -> str:
    has_task = _task_exists()
    has_reg = _reg_exists()
    if has_task:
        return "ON (Task Scheduler - silent UIAccess above Alt+Tab)"
    if has_reg:
        return "ON (User Registry - standard mode)"
    return "OFF"


def _build_startup_command(extra_args: str) -> str:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        return f'"{exe}" {extra_args}'
    pythonw = _resolve_pythonw()
    script = _resolve_entry_script()
    return f'"{pythonw}" "{script}" {extra_args}'


def enable_startup() -> tuple[bool, str]:
    if is_admin():
        cmd = _build_startup_command("--background --uiaccess")
        res = subprocess.run(
            [
                "schtasks",
                "/Create",
                "/TN",
                TASK_NAME,
                "/SC",
                "ONLOGON",
                "/RL",
                "HIGHEST",
                "/TR",
                cmd,
                "/F",
            ],
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0:
            _remove_reg()
            return (
                True,
                "Startup ON via Task Scheduler (silent UIAccess on logon - works above Alt+Tab).",
            )

    # Standard per-user startup (no Admin required)
    cmd = _build_startup_command("--background")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, REG_NAME, 0, winreg.REG_SZ, cmd)
        return (
            True,
            "Startup ON via Registry (standard mode). For silent above-Alt+Tab boot, run 'uiaccess' then 'startup on'.",
        )
    except OSError as exc:
        return False, f"Failed to enable startup: {exc}"


def disable_startup() -> tuple[bool, str]:
    _remove_reg()
    had_task = _task_exists()
    if had_task:
        if not _remove_task():
            return (
                False,
                "Removed Registry entry, but deleting the elevated Task Scheduler entry requires Admin (type 'uiaccess' then 'startup off').",
            )
    return True, "Startup OFF (removed from Windows logon)."
