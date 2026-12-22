"""Lightweight loopback HTTP bridge that serves the offline HTML/CSS/JS Settings app."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import time
from urllib.parse import parse_qs, urlparse
import webbrowser

from . import __version__
from .states import list_states
from .updater import format_bytes


WINDOW_TITLE = "Fluid Cursor — Settings"
HEARTBEAT_TIMEOUT_S = 14.0


def _focus_existing_settings_window() -> bool:
    """Attempts to bring an already-open Settings window to front instead of spawning a duplicate."""
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        found: list[int] = []
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _enum(hwnd, _lparam) -> bool:
            if not u32.IsWindowVisible(hwnd):
                return True
            ln = u32.GetWindowTextLengthW(hwnd)
            if ln <= 0:
                return True
            buf = ctypes.create_unicode_buffer(ln + 1)
            u32.GetWindowTextW(hwnd, buf, ln + 1)
            if WINDOW_TITLE in buf.value:
                found.append(int(hwnd))
                return False
            return True

        u32.EnumWindows(WNDENUMPROC(_enum), 0)
        if not found:
            return False
        hwnd = wintypes.HWND(found[0])
        u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        u32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _ui_dir() -> Path:
    return Path(__file__).resolve().parent / "web_ui"


def _find_app_browser() -> str | None:
    """Prefers Edge (pre-installed on Win 10/11) then Chrome for crisp --app mode."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if Path(path).is_file():
            return path
    return shutil.which("msedge") or shutil.which("chrome")


class WebSettingsServer:
    """Serves the dark HTML/CSS/JS Settings UI ONLY while open (0 MB background RAM)."""

    def __init__(self, overlay) -> None:
        self.overlay = overlay
        self._token = secrets.token_urlsafe(18)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._pending_tab: str | None = None
        self._learn_msg: str = ""
        self._last_ping = time.monotonic()
        self._ui_root = _ui_dir()
        self._proc: subprocess.Popen | None = None

    @property
    def is_running(self) -> bool:
        return self._running and self._server is not None

    def open(self, tab: str | None = None) -> None:
        if tab:
            self._pending_tab = tab
        if self.is_running:
            if not _focus_existing_settings_window():
                self._launch_window(self._build_url())
            return

        self._last_ping = time.monotonic()
        self._start_server()
        self._launch_window(self._build_url())

    def set_learn_message(self, msg: str) -> None:
        self._learn_msg = msg

    def pop_state(self) -> dict:
        st = self.overlay.get_status_dict()
        cfg = self.overlay.cfg
        upd = self.overlay.get_update_info()
        upd_dict = None
        if upd is not None:
            upd_dict = {
                "current_version": upd.current_version,
                "latest_version": upd.latest_version,
                "has_update": upd.has_update,
                "release_url": upd.release_url,
                "size_label": format_bytes(upd.asset_size_bytes) if upd.asset_size_bytes else "",
                "published_at": upd.published_at,
                "notes": upd.notes,
                "error": upd.error,
            }
        tab = self._pending_tab
        self._pending_tab = None
        return {
            **st,
            "version": __version__,
            "states": list_states(),
            "custom_fill_rgba": list(cfg.custom_fill_rgba),
            "custom_outline_rgba": list(cfg.custom_outline_rgba),
            "custom_shadow_rgba": list(cfg.custom_shadow_rgba),
            "custom_ripple_rgba": list(cfg.custom_ripple_rgba),
            "left_ripple_rgba": list(cfg.left_ripple_rgba),
            "right_ripple_rgba": list(cfg.right_ripple_rgba),
            "halo_color_rgba": list(cfg.halo_color_rgba),
            "checking_updates": self.overlay.is_checking_updates,
            "update": upd_dict,
            "learn_message": self._learn_msg,
            "open_tab": tab,
        }

    def _build_url(self) -> str:
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}/?token={self._token}"

    def _launch_window(self, url: str) -> None:
        exe = _find_app_browser()
        if exe:
            try:
                self._proc = subprocess.Popen(
                    [
                        exe,
                        f"--app={url}",
                        "--window-size=900,645",
                        "--disable-features=msHubApps",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                pass
        webbrowser.open(url)

    def _run_on_main(self, op: str, payload: dict) -> dict:
        done = threading.Event()
        holder: dict[str, dict] = {}
        self.overlay._cmd_queue.put(("web_rpc", (op, payload, done, holder)))
        done.wait(timeout=1.5)
        return holder.get("state") or self.pop_state()

    def _start_server(self) -> None:
        parent = self
        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
            ".png": "image/png",
        }

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args) -> None:
                return

            def _valid_host(self) -> bool:
                host = (self.headers.get("Host") or "").strip().lower()
                if not host:
                    return False
                port = parent._server.server_address[1] if parent._server else 0
                return host in (f"127.0.0.1:{port}", f"localhost:{port}")

            def _authorized(self, query: dict[str, list[str]]) -> bool:
                tok = self.headers.get("X-Token") or (query.get("token", [""])[0])
                return secrets.compare_digest(tok, parent._token)

            def _send_json(self, data: dict, code: int = 200) -> None:
                raw = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                if not self._valid_host():
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                if parsed.path == "/api/ping":
                    if not self._authorized(query):
                        self.send_error(HTTPStatus.FORBIDDEN)
                        return
                    parent._last_ping = time.monotonic()
                    self._send_json({"ok": True})
                    return
                if parsed.path == "/api/state":
                    if not self._authorized(query):
                        self.send_error(HTTPStatus.FORBIDDEN)
                        return
                    parent._last_ping = time.monotonic()
                    self._send_json(parent._run_on_main("state", {}))
                    return

                rel = "index.html" if parsed.path in ("/", "") else parsed.path.lstrip("/")
                target = (parent._ui_root / rel).resolve()
                if not str(target).startswith(str(parent._ui_root.resolve())) or not target.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                body = target.read_bytes()
                ctype = content_types.get(target.suffix.lower(), "application/octet-stream")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                if not self._valid_host():
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                if not self._authorized(query):
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                parent._last_ping = time.monotonic()

                if parsed.path == "/api/bye":
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                    threading.Thread(target=parent.stop_soon, daemon=True).start()
                    return

                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(min(length, 65536)) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception:
                    payload = {}

                if parsed.path == "/api/set":
                    state = parent._run_on_main("set", payload)
                    self._send_json(state)
                elif parsed.path == "/api/action":
                    state = parent._run_on_main("action", payload)
                    self._send_json(state)
                else:
                    self.send_error(HTTPStatus.NOT_FOUND)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._running = True
        self._last_ping = time.monotonic()
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        threading.Thread(target=self._watchdog_loop, daemon=True).start()

    def _watchdog_loop(self) -> None:
        """Stops the loopback server if the page heartbeat stops (e.g. crashed browser)."""
        while self._running:
            time.sleep(2.0)
            if self._running and (time.monotonic() - self._last_ping) > HEARTBEAT_TIMEOUT_S:
                self.stop()
                return

    def stop_soon(self) -> None:
        time.sleep(0.25)
        self.stop()

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        srv = self._server
        self._server = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass
        self.overlay._cmd_queue.put(("web_closed", None))
