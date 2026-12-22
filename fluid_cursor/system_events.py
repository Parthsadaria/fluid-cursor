"""Native Win32 system transition & Raw Input listener integrated into Qt's event loop."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from PyQt6.QtCore import QAbstractNativeEventFilter

user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
except OSError:
    wtsapi32 = None

WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_SETTINGCHANGE = 0x001A
WM_DISPLAYCHANGE = 0x007E
WM_INPUT = 0x00FF
WM_POWERBROADCAST = 0x0218
WM_WTSSESSION_CHANGE = 0x02B1

PBT_APMSUSPEND = 0x0004
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012

WTS_CONSOLE_CONNECT = 0x1
WTS_CONSOLE_DISCONNECT = 0x2
WTS_REMOTE_CONNECT = 0x3
WTS_REMOTE_DISCONNECT = 0x4
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8

NOTIFY_FOR_THIS_SESSION = 0
EVENT_SYSTEM_DESKTOPSWITCH = 0x0020
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

RIDEV_INPUTSINK = 0x00000100
HID_USAGE_PAGE_GENERIC = 0x01
HID_USAGE_GENERIC_MOUSE = 0x02


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


WINEVENTPROC = ctypes.WINFUNCTYPE(
    None,
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.HWND,
    wintypes.LONG,
    wintypes.LONG,
    wintypes.DWORD,
    wintypes.DWORD,
)

user32.RegisterRawInputDevices.argtypes = [
    ctypes.POINTER(_RAWINPUTDEVICE),
    wintypes.UINT,
    wintypes.UINT,
]
user32.RegisterRawInputDevices.restype = wintypes.BOOL

user32.SetWinEventHook.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HMODULE,
    WINEVENTPROC,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
]
user32.SetWinEventHook.restype = wintypes.HANDLE

user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.UnhookWinEvent.restype = wintypes.BOOL

if wtsapi32 is not None:
    wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
    wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
    wtsapi32.WTSUnRegisterSessionNotification.argtypes = [wintypes.HWND]
    wtsapi32.WTSUnRegisterSessionNotification.restype = wintypes.BOOL


class SystemEventListener(QAbstractNativeEventFilter):
    """Receives WTS, power, display, theme, logoff, UAC desktop switch, and Raw Input events."""

    def __init__(self, overlay) -> None:
        super().__init__()
        self.overlay = overlay
        self._hwnd = 0
        self._wts_registered = False
        self._raw_registered = False
        self._winevent_hook = None
        self._winevent_cb = WINEVENTPROC(self._on_desktop_switch)

    @property
    def raw_input_active(self) -> bool:
        return self._raw_registered

    def attach(self, hwnd: int) -> None:
        if not hwnd or hwnd == self._hwnd:
            return
        self.detach()
        self._hwnd = int(hwnd)

        if wtsapi32 is not None:
            try:
                self._wts_registered = bool(
                    wtsapi32.WTSRegisterSessionNotification(
                        wintypes.HWND(self._hwnd), NOTIFY_FOR_THIS_SESSION
                    )
                )
            except Exception:
                self._wts_registered = False

        try:
            rid = _RAWINPUTDEVICE(
                HID_USAGE_PAGE_GENERIC,
                HID_USAGE_GENERIC_MOUSE,
                RIDEV_INPUTSINK,
                wintypes.HWND(self._hwnd),
            )
            self._raw_registered = bool(
                user32.RegisterRawInputDevices(
                    ctypes.byref(rid), 1, ctypes.sizeof(_RAWINPUTDEVICE)
                )
            )
        except Exception:
            self._raw_registered = False

        try:
            self._winevent_hook = user32.SetWinEventHook(
                EVENT_SYSTEM_DESKTOPSWITCH,
                EVENT_SYSTEM_DESKTOPSWITCH,
                None,
                self._winevent_cb,
                0,
                0,
                WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS,
            )
        except Exception:
            self._winevent_hook = None

    def detach(self) -> None:
        if self._winevent_hook:
            try:
                user32.UnhookWinEvent(self._winevent_hook)
            except Exception:
                pass
            self._winevent_hook = None

        if self._wts_registered and self._hwnd and wtsapi32 is not None:
            try:
                wtsapi32.WTSUnRegisterSessionNotification(wintypes.HWND(self._hwnd))
            except Exception:
                pass
        self._wts_registered = False
        self._raw_registered = False
        self._hwnd = 0

    def _on_desktop_switch(
        self, _hook, _event, _hwnd, _id_obj, _id_child, _thread, _time
    ) -> None:
        self.overlay.on_desktop_switch()

    def nativeEventFilter(self, event_type, message):
        if event_type not in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            return False, 0
        try:
            msg_ptr = int(message)
            if not msg_ptr:
                return False, 0
            msg = ctypes.cast(msg_ptr, ctypes.POINTER(_MSG)).contents
        except Exception:
            return False, 0

        m = msg.message
        wp = int(msg.wParam)

        if m == WM_INPUT:
            self.overlay.wake_from_raw_input()
        elif m in (WM_QUERYENDSESSION, WM_ENDSESSION):
            self.overlay.on_session_ending(m == WM_ENDSESSION and bool(wp))
        elif m == WM_WTSSESSION_CHANGE:
            if wp in (WTS_SESSION_LOCK, WTS_REMOTE_DISCONNECT, WTS_CONSOLE_DISCONNECT):
                self.overlay.on_system_suspend(f"wts:{wp}")
            elif wp in (WTS_SESSION_UNLOCK, WTS_REMOTE_CONNECT, WTS_CONSOLE_CONNECT):
                self.overlay.on_system_resume(f"wts:{wp}")
        elif m == WM_POWERBROADCAST:
            if wp == PBT_APMSUSPEND:
                self.overlay.on_system_suspend("power_suspend")
            elif wp in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
                self.overlay.on_system_resume("power_resume")
        elif m == WM_DISPLAYCHANGE:
            self.overlay.on_display_change()
        elif m == WM_SETTINGCHANGE:
            self.overlay.on_setting_change()

        return False, 0
