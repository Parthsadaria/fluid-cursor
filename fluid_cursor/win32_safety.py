import ctypes
from ctypes import wintypes
import mmap
import os
import struct
import subprocess
import sys
import time
import winreg

# ---------------------------------------------------------------------------
# Win32 API Setup (32-bit & 64-bit safe)
# ---------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
try:
    winmm = ctypes.WinDLL("winmm", use_last_error=True)
except OSError:
    winmm = None
try:
    shcore = ctypes.WinDLL("shcore", use_last_error=True)
except OSError:
    shcore = None
try:
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
except OSError:
    shell32 = None
try:
    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
except OSError:
    dwmapi = None

GW_HWNDPREV = 3
DWMWA_CLOAKED = 14

HCURSOR = wintypes.HANDLE

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOREDRAW = 0x0008
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200

SPI_SETCURSORS = 0x0057
SPI_GETCLIENTAREAANIMATION = 0x1042
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
CURSOR_SHOWING = 0x00000001
CURSOR_SUPPRESSED = 0x00000002
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_P = 0x50
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SM_REMOTESESSION = 0x1000
SW_HIDE = 0
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4
SHELL_FLYOUT_EXES = frozenset(
    {
        "startmenuexperiencehost.exe",
        "searchhost.exe",
        "searchapp.exe",
        "shellexperiencehost.exe",
    }
)
SINGLE_INSTANCE_MUTEX_NAME = "Local\\FluidCursorSingleInstance"
OPEN_SETTINGS_EVENT_NAME = "Local\\FluidCursorOpenSettings"
ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
GA_ROOT = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2
MDT_EFFECTIVE_DPI = 0
MDT_RAW_DPI = 1

# Windows Z-Order Band IDs (visual rank; ZBID_UIACCESS=2 sits above Alt+Tab & Start Menu)
ZBID_DESKTOP = 1
ZBID_UIACCESS = 2
ZBID_VISUAL_RANK: dict[int, int] = {
    0: 0,    # ZBID_DEFAULT
    1: 10,   # ZBID_DESKTOP
    12: 20,  # ZBID_IMMERSIVE_BACKGROUND
    5: 30,   # ZBID_IMMERSIVE_APPCHROME
    6: 40,   # ZBID_IMMERSIVE_MOGO (Start Menu / Taskbar)
    8: 50,   # ZBID_IMMERSIVE_INACTIVEMOBODY
    9: 60,   # ZBID_IMMERSIVE_INACTIVEDOCK
    10: 70,  # ZBID_IMMERSIVE_ACTIVEMOBODY
    11: 80,  # ZBID_IMMERSIVE_ACTIVEDOCK
    7: 90,   # ZBID_IMMERSIVE_EDGY
    4: 100,  # ZBID_IMMERSIVE_NOTIFICATION
    16: 110, # ZBID_SYSTEM_TOOLS (Alt+Tab, Always-on-Top Task Manager)
    17: 120, # ZBID_LOCK
    18: 130, # ZBID_ABOVELOCK_UX
    3: 140,  # ZBID_IMMERSIVE_IHM
    15: 150, # ZBID_GENUINE_WINDOWS
    2: 200,  # ZBID_UIACCESS (Highest!)
}

# Standard Windows system cursors replaced by SetSystemCursor
SYSTEM_CURSOR_STATE_MAP: dict[int, str] = {
    32512: "arrow",        # IDC_ARROW
    32513: "text",         # IDC_IBEAM
    32514: "wait",         # IDC_WAIT
    32515: "crosshair",    # IDC_CROSS
    32516: "arrow",        # IDC_UPARROW
    32642: "resize_nwse",  # IDC_SIZENWSE
    32643: "resize_nesw",  # IDC_SIZENESW
    32644: "resize_h",     # IDC_SIZEWE
    32645: "resize_v",     # IDC_SIZENS
    32646: "grab",         # IDC_SIZEALL
    32648: "not_allowed",  # IDC_NO
    32649: "pointer",      # IDC_HAND
    32650: "progress",     # IDC_APPSTARTING
    32651: "pointer",      # IDC_HELP
    32671: "pointer",      # IDC_PIN (Win10/11)
    32672: "pointer",      # IDC_PERSON (Win10/11)
}


class CURSORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hCursor", HCURSOR),
        ("ptScreenPos", wintypes.POINT),
    ]


user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
user32.LoadCursorW.restype = HCURSOR

user32.CreateCursor.argtypes = [
    wintypes.HINSTANCE,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_void_p,
]
user32.CreateCursor.restype = HCURSOR

user32.SetSystemCursor.argtypes = [HCURSOR, wintypes.DWORD]
user32.SetSystemCursor.restype = wintypes.BOOL

user32.DestroyCursor.argtypes = [HCURSOR]
user32.DestroyCursor.restype = wintypes.BOOL

user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
user32.GetCursorInfo.restype = wintypes.BOOL

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND

user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND

user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND

user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

if dwmapi is not None:
    dwmapi.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT,
    wintypes.UINT,
    wintypes.LPVOID,
    wintypes.UINT,
]
user32.SystemParametersInfoW.restype = wintypes.BOOL

_GetWindowBand = getattr(user32, "GetWindowBand", None)
if _GetWindowBand is not None:
    _GetWindowBand.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _GetWindowBand.restype = wintypes.BOOL

_GetWindowLongPtr = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
_SetWindowLongPtr = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
_GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
_GetWindowLongPtr.restype = ctypes.c_ssize_t
_SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_SetWindowLongPtr.restype = ctypes.c_ssize_t

user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL

PHANDLER_ROUTINE = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
kernel32.SetConsoleCtrlHandler.argtypes = [PHANDLER_ROUTINE, wintypes.BOOL]
kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL

kernel32.GetCurrentProcess.argtypes = []
kernel32.GetCurrentProcess.restype = wintypes.HANDLE

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

kernel32.SetProcessWorkingSetSize.argtypes = [
    wintypes.HANDLE,
    ctypes.c_size_t,
    ctypes.c_size_t,
]
kernel32.SetProcessWorkingSetSize.restype = wintypes.BOOL

kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.TerminateProcess.restype = wintypes.BOOL

user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE

_GetDpiForSystem = getattr(user32, "GetDpiForSystem", None)
if _GetDpiForSystem is not None:
    _GetDpiForSystem.argtypes = []
    _GetDpiForSystem.restype = wintypes.UINT

_GetDpiForMonitor = getattr(shcore, "GetDpiForMonitor", None) if shcore is not None else None
if _GetDpiForMonitor is not None:
    _GetDpiForMonitor.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(wintypes.UINT),
    ]
    _GetDpiForMonitor.restype = ctypes.c_long

class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int

kernel32.GetSystemPowerStatus.argtypes = [ctypes.POINTER(_SYSTEM_POWER_STATUS)]
kernel32.GetSystemPowerStatus.restype = wintypes.BOOL

kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE

kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE

kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE

kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.SetEvent.restype = wintypes.BOOL

_SHQueryUserNotificationState = (
    getattr(shell32, "SHQueryUserNotificationState", None) if shell32 is not None else None
)
if _SHQueryUserNotificationState is not None:
    _SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
    _SHQueryUserNotificationState.restype = ctypes.c_long


def restore_system_cursors() -> None:
    user32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0)


def hide_window_hard(hwnd: int) -> None:
    """Explicitly calls ShowWindow(SW_HIDE) only when visible so DWM stops compositing."""
    if hwnd and user32.IsWindowVisible(hwnd):
        user32.ShowWindow(hwnd, SW_HIDE)


def is_remote_session() -> bool:
    try:
        return user32.GetSystemMetrics(SM_REMOTESESSION) != 0
    except Exception:
        return False


def is_exclusive_fullscreen() -> bool:
    if _SHQueryUserNotificationState is None:
        return False
    state = ctypes.c_int(0)
    try:
        if _SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            return state.value in (QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE)
    except Exception:
        pass
    return False


def is_battery_saver_on() -> bool:
    sps = _SYSTEM_POWER_STATUS()
    try:
        if kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            return sps.SystemStatusFlag == 1
    except Exception:
        pass
    return False


def is_shell_flyout_foreground(overlay_hwnd: int) -> bool:
    """Backup check for Start Menu / Search / Shell flyouts when not in UIAccess."""
    if get_window_band(overlay_hwnd) == ZBID_UIACCESS:
        return False
    fg = user32.GetForegroundWindow()
    if not fg or int(fg) == overlay_hwnd:
        return False
    _, exe = _read_window_title_and_exe(int(fg))
    return exe in SHELL_FLYOUT_EXES


def is_pause_hotkey_down() -> bool:
    return (
        (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0
        and (user32.GetAsyncKeyState(VK_MENU) & 0x8000) != 0
        and (user32.GetAsyncKeyState(VK_P) & 0x8000) != 0
    )


def get_windows_accessibility_prefs() -> tuple[bool, float]:
    """Returns (animations_enabled, pointer_size_multiplier)."""
    animations_on = True
    try:
        val = wintypes.BOOL(True)
        if user32.SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(val), 0
        ):
            animations_on = bool(val.value)
    except Exception:
        pass

    size_mul = 1.0
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility", 0, winreg.KEY_READ
        ) as k:
            raw, _ = winreg.QueryValueEx(k, "CursorSize")
            sz = int(raw)
            if sz > 1:
                size_mul = max(1.0, min(2.0, 1.0 + (sz - 1) * 0.25))
    except OSError:
        pass
    return animations_on, size_mul


class SingleInstanceGuard:
    """Named mutex + event so a second launch opens Settings instead of killing the cursor."""

    def __init__(self) -> None:
        self._mutex = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX_NAME)
        self.already_running = kernel32.GetLastError() == ERROR_ALREADY_EXISTS
        self._open_event = kernel32.CreateEventW(
            None, False, False, OPEN_SETTINGS_EVENT_NAME
        )

    def poll_open_settings_signal(self) -> bool:
        if not self._open_event:
            return False
        return kernel32.WaitForSingleObject(self._open_event, 0) == 0

    def close(self) -> None:
        if self._open_event:
            kernel32.CloseHandle(self._open_event)
            self._open_event = None
        if self._mutex:
            kernel32.CloseHandle(self._mutex)
            self._mutex = None


def signal_existing_instance() -> bool:
    h = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, OPEN_SETTINGS_EVENT_NAME)
    if not h:
        return False
    try:
        return bool(kernel32.SetEvent(h))
    finally:
        kernel32.CloseHandle(h)


class HeartbeatWriter:
    """Zero-disk-I/O 16-byte named shared memory (<dd: unix_time, suspended_flag>)."""

    def __init__(self, pid: int | None = None) -> None:
        self.pid = os.getpid() if pid is None else int(pid)
        self.tag = f"Local\\FluidCursorHB_{self.pid}"
        self._mm: mmap.mmap | None = None
        try:
            self._mm = mmap.mmap(-1, 16, tagname=self.tag, access=mmap.ACCESS_WRITE)
            self.beat(suspended=False)
        except OSError:
            self._mm = None

    def beat(self, suspended: bool = False) -> None:
        if self._mm is None:
            return
        try:
            self._mm.seek(0)
            self._mm.write(struct.pack("<dd", time.time(), 1.0 if suspended else 0.0))
        except Exception:
            pass

    def close(self) -> None:
        if self._mm is not None:
            try:
                self._mm.close()
            except Exception:
                pass
            self._mm = None


def apply_click_through_style(hwnd: int) -> None:
    needed = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    ex_style = _GetWindowLongPtr(hwnd, GWL_EXSTYLE)
    if (ex_style & needed) != needed:
        _SetWindowLongPtr(hwnd, GWL_EXSTYLE, ex_style | needed)


def ensure_window_topmost(hwnd: int) -> None:
    user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOREDRAW | SWP_NOOWNERZORDER,
    )


def get_foreground_hwnd() -> int:
    h = user32.GetForegroundWindow()
    return int(h) if h else 0


_BAND_CACHE: dict[int, tuple[float, int]] = {}
_WIN_META_CACHE: dict[int, tuple[float, str, str]] = {}
_WIN_CACHE_MAX = 64


def get_window_band(hwnd: int) -> int:
    if _GetWindowBand is None or not hwnd:
        return ZBID_DESKTOP
    now = time.monotonic()
    hit = _BAND_CACHE.get(hwnd)
    if hit is not None and (now - hit[0]) < 0.35:
        return hit[1]
    band = wintypes.DWORD(ZBID_DESKTOP)
    val = int(band.value) if _GetWindowBand(hwnd, ctypes.byref(band)) else ZBID_DESKTOP
    if len(_BAND_CACHE) >= _WIN_CACHE_MAX:
        _BAND_CACHE.pop(next(iter(_BAND_CACHE)))
    _BAND_CACHE[hwnd] = (now, val)
    return val


def is_higher_band_obstructing(overlay_hwnd: int, cursor_x: int, cursor_y: int) -> bool:
    """Returns True if Alt+Tab / Start Menu sits in a higher Z-band than our overlay."""
    my_band = get_window_band(overlay_hwnd)
    if my_band == ZBID_UIACCESS:
        return False

    my_rank = ZBID_VISUAL_RANK.get(my_band, 10)

    fg = user32.GetForegroundWindow()
    if fg and int(fg) != overlay_hwnd:
        if ZBID_VISUAL_RANK.get(get_window_band(int(fg)), 10) > my_rank:
            return True

    under = user32.WindowFromPoint(wintypes.POINT(int(cursor_x), int(cursor_y)))
    if under:
        root = user32.GetAncestor(under, GA_ROOT) or under
        if int(root) != overlay_hwnd:
            if ZBID_VISUAL_RANK.get(get_window_band(int(root)), 10) > my_rank:
                return True

    return False


def is_occluded_by_upper_window(overlay_hwnd: int, phys_x: int, phys_y: int) -> bool:
    """
    Returns True if a visible non-cloaked window visually sits ABOVE overlay_hwnd
    and covers physical point (phys_x, phys_y) — e.g. Win11 Taskbar (band=1) or menus.
    """
    if not overlay_hwnd or get_window_band(overlay_hwnd) == ZBID_UIACCESS:
        return False
    rc = wintypes.RECT()
    cloaked = wintypes.DWORD(0)
    cls_buf = ctypes.create_unicode_buffer(64)
    w = user32.GetWindow(wintypes.HWND(overlay_hwnd), GW_HWNDPREV)
    for _ in range(32):
        if not w:
            break
        if user32.IsWindowVisible(w):
            is_cloaked = False
            if dwmapi is not None:
                cloaked.value = 0
                if (
                    dwmapi.DwmGetWindowAttribute(
                        w, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
                    )
                    == 0
                    and cloaked.value != 0
                ):
                    is_cloaked = True
            if not is_cloaked and user32.GetWindowRect(w, ctypes.byref(rc)):
                rw = rc.right - rc.left
                rh = rc.bottom - rc.top
                if rw >= 60 and rh >= 30 and rc.left <= phys_x < rc.right and rc.top <= phys_y < rc.bottom:
                    ex = _GetWindowLongPtr(w, GWL_EXSTYLE)
                    if (ex & WS_EX_TRANSPARENT) != 0:
                        user32.GetClassNameW(w, cls_buf, 64)
                        if cls_buf.value not in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                            w = user32.GetWindow(w, GW_HWNDPREV)
                            continue
                    return True
        w = user32.GetWindow(w, GW_HWNDPREV)
    return False


def _read_window_title_and_exe(hwnd: int) -> tuple[str, str]:
    if not hwnd:
        return "", ""

    now = time.monotonic()
    hit = _WIN_META_CACHE.get(hwnd)
    if hit is not None and (now - hit[0]) < 1.25:
        return hit[1], hit[2]

    title = ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length > 0:
        buf = ctypes.create_unicode_buffer(min(length + 1, 512))
        user32.GetWindowTextW(hwnd, buf, len(buf))
        title = buf.value.lower()

    exe = ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value:
        h_proc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if h_proc:
            try:
                pbuf = ctypes.create_unicode_buffer(260)
                sz = wintypes.DWORD(len(pbuf))
                if kernel32.QueryFullProcessImageNameW(h_proc, 0, pbuf, ctypes.byref(sz)):
                    exe = os.path.basename(pbuf.value).lower()
            finally:
                kernel32.CloseHandle(h_proc)

    if len(_WIN_META_CACHE) >= _WIN_CACHE_MAX:
        _WIN_META_CACHE.pop(next(iter(_WIN_META_CACHE)))
    _WIN_META_CACHE[hwnd] = (now, title, exe)
    return title, exe


def match_app_rule(
    overlay_hwnd: int, cursor_x: int, cursor_y: int, rules: list[dict[str, str]]
) -> tuple[str, str] | None:
    """
    Matches per-app rules against the window under cursor (title + exe).
    Returns (pattern, profile) for the first match, or None.
    """
    if not rules:
        return None

    under = user32.WindowFromPoint(wintypes.POINT(int(cursor_x), int(cursor_y)))
    target_hwnd = 0
    if under:
        root = user32.GetAncestor(under, GA_ROOT) or under
        if int(root) != overlay_hwnd:
            target_hwnd = int(root)
    if not target_hwnd:
        fg = user32.GetForegroundWindow()
        if fg and int(fg) != overlay_hwnd:
            target_hwnd = int(fg)

    if not target_hwnd:
        return None

    title, exe = _read_window_title_and_exe(target_hwnd)
    if not title and not exe:
        return None

    for rule in rules:
        pat = rule.get("pattern", "")
        if pat and (pat in title or pat in exe):
            return pat, rule.get("profile", "ignore")
    return None


def matches_ignored_window(
    overlay_hwnd: int, cursor_x: int, cursor_y: int, patterns: list[str]
) -> bool:
    """Backward-compatible wrapper checking plain ignore patterns."""
    return match_app_rule(
        overlay_hwnd,
        cursor_x,
        cursor_y,
        [{"pattern": p, "profile": "ignore"} for p in patterns],
    ) is not None


def get_mouse_buttons() -> tuple[bool, bool]:
    """Returns (left_down, right_down) via GetAsyncKeyState."""
    return (
        (user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000) != 0,
        (user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000) != 0,
    )


def is_left_button_down() -> bool:
    return get_mouse_buttons()[0]


def get_monitor_handle_at(x: int, y: int) -> int:
    """Returns the HMONITOR (as int) nearest to screen point (x, y)."""
    h_mon = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
    return int(h_mon) if h_mon else 0


def _clamp_dpi(dx: int, dy: int) -> tuple[int, int]:
    return (
        max(48, min(480, int(dx))),
        max(48, min(480, int(dy))),
    )


def get_monitor_dpi(h_monitor: int, mode: str = "effective") -> tuple[int, int]:
    """
    Queries monitor DPI via shcore.GetDpiForMonitor with fallback to GetDpiForSystem / 96.
    In 'raw' mode, falls back to MDT_EFFECTIVE_DPI if raw EDID DPI is missing or invalid.
    """
    if _GetDpiForMonitor is not None and h_monitor:
        dx = wintypes.UINT(0)
        dy = wintypes.UINT(0)
        if mode == "raw":
            hr = _GetDpiForMonitor(
                wintypes.HANDLE(h_monitor),
                MDT_RAW_DPI,
                ctypes.byref(dx),
                ctypes.byref(dy),
            )
            if hr == 0 and 60 <= dx.value <= 400 and 60 <= dy.value <= 400:
                return _clamp_dpi(dx.value, dy.value)

        hr = _GetDpiForMonitor(
            wintypes.HANDLE(h_monitor),
            MDT_EFFECTIVE_DPI,
            ctypes.byref(dx),
            ctypes.byref(dy),
        )
        if hr == 0 and dx.value > 0 and dy.value > 0:
            return _clamp_dpi(dx.value, dy.value)

    if _GetDpiForSystem is not None:
        try:
            sys_dpi = int(_GetDpiForSystem())
            if sys_dpi > 0:
                return _clamp_dpi(sys_dpi, sys_dpi)
        except Exception:
            pass
    return (96, 96)


def get_monitor_dpi_at(x: int, y: int, mode: str = "effective") -> tuple[int, int, int]:
    """Returns (h_monitor_int, dpi_x, dpi_y) safely clamped to [48, 480]."""
    h_mon = get_monitor_handle_at(x, y)
    dx, dy = get_monitor_dpi(h_mon, mode=mode)
    return h_mon, dx, dy


def trim_working_set() -> None:
    try:
        kernel32.SetProcessWorkingSetSize(
            kernel32.GetCurrentProcess(),
            ctypes.c_size_t(-1),
            ctypes.c_size_t(-1),
        )
    except Exception:
        pass


def begin_high_res_timer() -> bool:
    if winmm is None:
        return False
    try:
        winmm.timeBeginPeriod(1)
        return True
    except Exception:
        return False


def end_high_res_timer() -> None:
    if winmm is not None:
        try:
            winmm.timeEndPeriod(1)
        except Exception:
            pass


def boost_thread_priority() -> bool:
    """Gently lifts the cursor UI thread to THREAD_PRIORITY_ABOVE_NORMAL (1) to cut scheduler stalls."""
    try:
        kernel32.GetCurrentThread.argtypes = []
        kernel32.GetCurrentThread.restype = wintypes.HANDLE
        kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
        kernel32.SetThreadPriority.restype = wintypes.BOOL
        return bool(kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 1))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Out-of-Process Low-RAM Crash Watchdog + Global Emergency Hotkey (Ctrl+Alt+Q)
# ---------------------------------------------------------------------------
WATCHDOG_SCRIPT = r"""
import ctypes
from ctypes import wintypes
import mmap
import struct
import sys
import time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)

SYNCHRONIZE = 0x00100000
PROCESS_TERMINATE = 0x0001
WAIT_TIMEOUT = 0x00000102
SPI_SETCURSORS = 0x0057

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_Q = 0x51
HANG_TIMEOUT_S = 4.0

k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.OpenProcess.restype = wintypes.HANDLE
k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
k32.WaitForSingleObject.restype = wintypes.DWORD
k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
k32.TerminateProcess.restype = wintypes.BOOL
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.CloseHandle.restype = wintypes.BOOL
k32.GetCurrentProcess.argtypes = []
k32.GetCurrentProcess.restype = wintypes.HANDLE
k32.SetProcessWorkingSetSize.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
k32.SetProcessWorkingSetSize.restype = wintypes.BOOL

u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
u32.GetAsyncKeyState.restype = ctypes.c_short
u32.SystemParametersInfoW.argtypes = [
    wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT
]
u32.SystemParametersInfoW.restype = wintypes.BOOL

def restore():
    u32.SystemParametersInfoW(SPI_SETCURSORS, 0, None, 0)

def panic_down():
    return (
        (u32.GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0
        and (u32.GetAsyncKeyState(VK_MENU) & 0x8000) != 0
        and (u32.GetAsyncKeyState(VK_Q) & 0x8000) != 0
    )

k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))

pid = int(sys.argv[1])
h_parent = k32.OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE, False, pid)
if not h_parent:
    h_parent = k32.OpenProcess(SYNCHRONIZE, False, pid)

hb = None
try:
    hb = mmap.mmap(-1, 16, tagname=f"Local\\FluidCursorHB_{pid}", access=mmap.ACCESS_READ)
except Exception:
    hb = None
restored_for_hang = False

try:
    if h_parent:
        while True:
            if k32.WaitForSingleObject(h_parent, 80) != WAIT_TIMEOUT:
                break
            if panic_down():
                restore()
                k32.TerminateProcess(h_parent, 0)
                break
            if hb is not None:
                try:
                    hb.seek(0)
                    last_beat, suspended = struct.unpack("<dd", hb.read(16))
                    age = time.time() - last_beat
                    if suspended < 0.5 and last_beat > 0 and age > HANG_TIMEOUT_S:
                        if not restored_for_hang:
                            restore()
                            restored_for_hang = True
                    elif age < 1.5:
                        restored_for_hang = False
                except Exception:
                    pass
    else:
        sys.stdin.read()
finally:
    restore()
    if hb is not None:
        hb.close()
    if h_parent:
        k32.CloseHandle(h_parent)
"""


def run_watchdog_loop(parent_pid: int) -> None:
    """Out-of-process watchdog entrypoint used by frozen PyInstaller builds."""
    SYNCHRONIZE = 0x00100000
    PROCESS_TERMINATE = 0x0001
    WAIT_TIMEOUT = 0x00000102
    VK_CONTROL = 0x11
    VK_MENU = 0x12
    VK_Q = 0x51
    HANG_TIMEOUT_S = 4.0

    def _panic_down() -> bool:
        return (
            (user32.GetAsyncKeyState(VK_CONTROL) & 0x8000) != 0
            and (user32.GetAsyncKeyState(VK_MENU) & 0x8000) != 0
            and (user32.GetAsyncKeyState(VK_Q) & 0x8000) != 0
        )

    trim_working_set()
    h_parent = kernel32.OpenProcess(SYNCHRONIZE | PROCESS_TERMINATE, False, parent_pid)
    if not h_parent:
        h_parent = kernel32.OpenProcess(SYNCHRONIZE, False, parent_pid)

    hb = None
    try:
        hb = mmap.mmap(-1, 16, tagname=f"Local\\FluidCursorHB_{parent_pid}", access=mmap.ACCESS_READ)
    except Exception:
        hb = None
    restored_for_hang = False

    try:
        if h_parent:
            while True:
                if kernel32.WaitForSingleObject(h_parent, 80) != WAIT_TIMEOUT:
                    break
                if _panic_down():
                    restore_system_cursors()
                    kernel32.TerminateProcess(h_parent, 0)
                    break
                if hb is not None:
                    try:
                        hb.seek(0)
                        last_beat, suspended = struct.unpack("<dd", hb.read(16))
                        age = time.time() - last_beat
                        if suspended < 0.5 and last_beat > 0 and age > HANG_TIMEOUT_S:
                            if not restored_for_hang:
                                restore_system_cursors()
                                restored_for_hang = True
                        elif age < 1.5:
                            restored_for_hang = False
                    except Exception:
                        pass
        else:
            sys.stdin.read()
    finally:
        restore_system_cursors()
        if hb is not None:
            hb.close()
        if h_parent:
            kernel32.CloseHandle(h_parent)


class SafeSystemCursorManager:
    """
    5-layer crash-safe Windows cursor manager + smart custom-cursor detector.
    """

    def __init__(self) -> None:
        self._hidden = False
        self._watchdog: subprocess.Popen | None = None
        self._and_mask = (ctypes.c_ubyte * 128)(*([0xFF] * 128))
        self._xor_mask = (ctypes.c_ubyte * 128)(*([0x00] * 128))
        self._handle_to_state: dict[int, str] = {}
        self._cursor_info = CURSORINFO(cbSize=ctypes.sizeof(CURSORINFO))
        self.last_phys_pos: tuple[int, int] = (0, 0)

        self._console_cb = PHANDLER_ROUTINE(self._on_console_event)
        kernel32.SetConsoleCtrlHandler(self._console_cb, True)
        self._record_system_handles()

    def _on_console_event(self, _ctrl_type: int) -> bool:
        restore_system_cursors()
        return False

    def _record_system_handles(self) -> None:
        for cid, state_name in SYSTEM_CURSOR_STATE_MAP.items():
            h = user32.LoadCursorW(None, ctypes.c_void_p(cid))
            if h:
                self._handle_to_state[int(h)] = state_name

    def is_system_cursor_handle(self, h_cursor: int) -> bool:
        return h_cursor in self._handle_to_state

    def poll_os_cursor_ex(self) -> tuple[bool, str, bool, int]:
        """
        Returns (os_cursor_visible, state_name, is_custom_cursor, h_cursor_int).
        is_custom_cursor is True whenever a website/app sets a private non-system HCURSOR
        (e.g. CSS cursor: url(...), Chromium cursor: none blank cursor, Figma/Photoshop tools).
        Also caches physical screen position in self.last_phys_pos at zero extra syscall cost.
        """
        self._cursor_info.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(self._cursor_info)):
            return True, "arrow", False, 0

        self.last_phys_pos = (
            int(self._cursor_info.ptScreenPos.x),
            int(self._cursor_info.ptScreenPos.y),
        )
        visible = (self._cursor_info.flags & CURSOR_SHOWING) != 0
        suppressed = (self._cursor_info.flags & CURSOR_SUPPRESSED) != 0
        h_val = int(self._cursor_info.hCursor) if self._cursor_info.hCursor else 0

        if not visible or suppressed or h_val == 0:
            return False, "arrow", False, h_val

        state = self._handle_to_state.get(h_val)
        if state is None:
            # Non-system HCURSOR -> website or app is displaying a custom cursor
            return True, "arrow", True, h_val
        return True, state, False, h_val

    def poll_os_cursor(self) -> tuple[bool, str, bool]:
        """Returns (os_cursor_visible, state_name, is_custom_cursor)."""
        visible, state, is_custom, _ = self.poll_os_cursor_ex()
        return visible, state, is_custom

    def start_watchdog(self) -> bool:
        if self._watchdog is not None and self._watchdog.poll() is None:
            return True

        if getattr(sys, "frozen", False):
            candidates = [[sys.executable, "--_watchdog", str(os.getpid())]]
        else:
            candidates = [
                [sys.executable, *flags, WATCHDOG_SCRIPT, str(os.getpid())]
                for flags in (["-I", "-S", "-c"], ["-c"])
            ]

        for cmd in candidates:
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                )
                time.sleep(0.03)
                if proc.poll() is None:
                    self._watchdog = proc
                    return True
            except Exception:
                pass
        self._watchdog = None
        return False

    def hide(self) -> bool:
        if self._hidden:
            return True
        if not self.start_watchdog():
            return False

        self._record_system_handles()
        replaced_any = False
        for cid in SYSTEM_CURSOR_STATE_MAP:
            h_cur = user32.CreateCursor(
                None,
                0,
                0,
                32,
                32,
                ctypes.byref(self._and_mask),
                ctypes.byref(self._xor_mask),
            )
            if h_cur:
                if user32.SetSystemCursor(h_cur, cid):
                    replaced_any = True
                else:
                    user32.DestroyCursor(h_cur)

        self._record_system_handles()
        self._hidden = replaced_any
        return replaced_any

    def restore(self) -> None:
        restore_system_cursors()
        self._hidden = False

    def cleanup(self) -> None:
        self.restore()
