import ctypes
from ctypes import wintypes
import os
import signal
import subprocess
import sys

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

TOKEN_QUERY = 0x0008
TOKEN_DUPLICATE = 0x0002
TOKEN_ASSIGN_PRIMARY = 0x0001
TOKEN_IMPERSONATE = 0x0004
TOKEN_ALL_ACCESS = 0xF01FF

TokenElevation = 20
TokenUIAccess = 26

SecurityAnonymous = 0
SecurityImpersonation = 2
TokenPrimary = 1
TokenImpersonation = 2

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
INFINITE = 0xFFFFFFFF
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


kernel32.GetCurrentProcess.argtypes = []
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
kernel32.GetCurrentProcessId.argtypes = []
kernel32.GetCurrentProcessId.restype = wintypes.DWORD
kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetExitCodeProcess.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

advapi32.OpenProcessToken.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.HANDLE),
]
advapi32.OpenProcessToken.restype = wintypes.BOOL
advapi32.GetTokenInformation.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
advapi32.GetTokenInformation.restype = wintypes.BOOL
advapi32.SetTokenInformation.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    wintypes.LPVOID,
    wintypes.DWORD,
]
advapi32.SetTokenInformation.restype = wintypes.BOOL
advapi32.DuplicateTokenEx.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPVOID,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.POINTER(wintypes.HANDLE),
]
advapi32.DuplicateTokenEx.restype = wintypes.BOOL
advapi32.SetThreadToken.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.HANDLE]
advapi32.SetThreadToken.restype = wintypes.BOOL
advapi32.RevertToSelf.argtypes = []
advapi32.RevertToSelf.restype = wintypes.BOOL
advapi32.CreateProcessAsUserW.argtypes = [
    wintypes.HANDLE,
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    wintypes.LPVOID,
    wintypes.LPVOID,
    wintypes.BOOL,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.LPCWSTR,
    ctypes.POINTER(STARTUPINFOW),
    ctypes.POINTER(PROCESS_INFORMATION),
]
advapi32.CreateProcessAsUserW.restype = wintypes.BOOL

shell32.ShellExecuteW.argtypes = [
    wintypes.HWND,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    ctypes.c_int,
]
shell32.ShellExecuteW.restype = wintypes.HINSTANCE


def _query_token_dword(info_class: int) -> int:
    h_tok = wintypes.HANDLE()
    if not advapi32.OpenProcessToken(
        kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(h_tok)
    ):
        return 0
    try:
        val = wintypes.DWORD(0)
        ret_len = wintypes.DWORD(0)
        if advapi32.GetTokenInformation(
            h_tok, info_class, ctypes.byref(val), ctypes.sizeof(val), ctypes.byref(ret_len)
        ):
            return int(val.value)
        return 0
    finally:
        kernel32.CloseHandle(h_tok)


def is_admin() -> bool:
    return _query_token_dword(TokenElevation) != 0


def has_uiaccess() -> bool:
    return _query_token_dword(TokenUIAccess) != 0


def relaunch_as_admin(extra_args: list[str] | None = None) -> bool:
    """Prompts UAC once to relaunch the app elevated with --uiaccess."""
    base_args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
    args = [a for a in base_args if a != "--_uiaccess-child"]
    if extra_args:
        for a in extra_args:
            if a not in args:
                args.append(a)
    params = subprocess.list2cmdline(args)
    res = shell32.ShellExecuteW(None, "runas", sys.executable, params, os.getcwd(), 1)
    return int(res) > 32


def _find_session_winlogon_pid() -> int | None:
    my_session = wintypes.DWORD(0)
    if not kernel32.ProcessIdToSessionId(
        kernel32.GetCurrentProcessId(), ctypes.byref(my_session)
    ):
        return None

    h_snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not h_snap or h_snap == INVALID_HANDLE_VALUE:
        return None

    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(h_snap, ctypes.byref(entry)):
            return None
        while True:
            if entry.szExeFile.lower() == "winlogon.exe":
                sess = wintypes.DWORD(0)
                if (
                    kernel32.ProcessIdToSessionId(entry.th32ProcessID, ctypes.byref(sess))
                    and sess.value == my_session.value
                ):
                    return int(entry.th32ProcessID)
            if not kernel32.Process32NextW(h_snap, ctypes.byref(entry)):
                break
        return None
    finally:
        kernel32.CloseHandle(h_snap)


def ensure_uiaccess_or_relaunch(background: bool = False) -> bool:
    """
    If running as Admin without TokenUIAccess, stamps TokenUIAccess=1 onto a
    duplicated primary token and relaunches this process into ZBID_UIACCESS.
    If relaunched, this function exits the parent process and never returns.
    Returns True if already in UIAccess mode, False otherwise.
    """
    if has_uiaccess():
        return True
    if "--_uiaccess-child" in sys.argv or not is_admin():
        return False

    winlogon_pid = _find_session_winlogon_pid()
    if not winlogon_pid:
        return False

    h_winlogon = None
    h_sys_tok = wintypes.HANDLE()
    h_imp_tok = wintypes.HANDLE()
    h_self_tok = wintypes.HANDLE()
    h_new_tok = wintypes.HANDLE()
    impersonating = False

    try:
        h_winlogon = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, winlogon_pid
        )
        if not h_winlogon:
            return False

        if not advapi32.OpenProcessToken(
            h_winlogon, TOKEN_DUPLICATE, ctypes.byref(h_sys_tok)
        ):
            return False

        if not advapi32.DuplicateTokenEx(
            h_sys_tok,
            TOKEN_IMPERSONATE | TOKEN_QUERY | TOKEN_ASSIGN_PRIMARY | TOKEN_DUPLICATE,
            None,
            SecurityImpersonation,
            TokenImpersonation,
            ctypes.byref(h_imp_tok),
        ):
            return False

        if not advapi32.SetThreadToken(None, h_imp_tok):
            return False
        impersonating = True

        if not advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(), TOKEN_DUPLICATE, ctypes.byref(h_self_tok)
        ):
            return False

        if not advapi32.DuplicateTokenEx(
            h_self_tok,
            TOKEN_ALL_ACCESS,
            None,
            SecurityAnonymous,
            TokenPrimary,
            ctypes.byref(h_new_tok),
        ):
            return False

        ui_val = wintypes.DWORD(1)
        if not advapi32.SetTokenInformation(
            h_new_tok, TokenUIAccess, ctypes.byref(ui_val), ctypes.sizeof(ui_val)
        ):
            return False

        base_args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        child_args = [sys.executable, *base_args, "--_uiaccess-child"]
        cmdline_buf = ctypes.create_unicode_buffer(subprocess.list2cmdline(child_args))

        si = STARTUPINFOW()
        si.cb = ctypes.sizeof(STARTUPINFOW)
        pi = PROCESS_INFORMATION()

        ok = advapi32.CreateProcessAsUserW(
            h_new_tok,
            None,
            cmdline_buf,
            None,
            None,
            False,
            0,
            None,
            os.getcwd(),
            ctypes.byref(si),
            ctypes.byref(pi),
        )
        if not ok:
            return False

        # Drop SYSTEM impersonation immediately before waiting or exiting
        advapi32.RevertToSelf()
        impersonating = False

        if background:
            kernel32.CloseHandle(pi.hThread)
            kernel32.CloseHandle(pi.hProcess)
            sys.exit(0)

        # Keep the same CMD session attached cleanly until the UIAccess child exits
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        kernel32.WaitForSingleObject(pi.hProcess, INFINITE)
        exit_code = wintypes.DWORD(0)
        kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(exit_code))
        kernel32.CloseHandle(pi.hThread)
        kernel32.CloseHandle(pi.hProcess)
        sys.exit(int(exit_code.value))
    finally:
        if impersonating:
            advapi32.RevertToSelf()
        for h in (h_new_tok, h_self_tok, h_imp_tok, h_sys_tok, h_winlogon):
            if h and getattr(h, "value", h):
                kernel32.CloseHandle(h)
