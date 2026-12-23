import gc
import math
import os
import queue
import traceback

import time
from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QCursor, QImage, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import QApplication, QWidget

from .config import CONFIG_PATH, THEMES, CursorConfig
from .cursor_signatures import CursorSignatureMatcher
from .diagnostics import build_diagnostics_report, log_event
from .geometry import closed_catmull_rom_path, closed_catmull_rom_path_xy
from .physics import FluidPhysicsEngine
from .startup import disable_startup, enable_startup, get_startup_status
from .states import list_states
from .uiaccess import has_uiaccess, relaunch_as_admin
from .win32_safety import (
    ZBID_UIACCESS,
    HeartbeatWriter,
    SafeSystemCursorManager,
    apply_click_through_style,
    ensure_window_topmost,
    get_foreground_hwnd,
    get_monitor_dpi_at,
    get_monitor_handle_at,
    get_mouse_buttons,
    get_window_band,
    get_windows_accessibility_prefs,
    hide_window_hard,
    is_battery_saver_on,
    is_exclusive_fullscreen,
    is_higher_band_obstructing,
    is_occluded_by_upper_window,
    is_pause_hotkey_down,
    is_remote_session,
    is_shell_flyout_foreground,
    match_app_rule,
    matches_ignored_window,
    trim_working_set,
)

APP_PROFILE_OVERRIDES: dict[str, dict[str, float | bool]] = {
    "still": {"stretchiness": 0.2, "morph_speed": 2.4, "threshold_speed": 9999.0, "blur_strength": 0.0},
    "snappy": {"stretchiness": 1.0, "morph_speed": 1.15, "threshold_speed": 220.0, "blur_strength": 1.0},
    "liquid": {"stretchiness": 1.65, "morph_speed": 0.85, "threshold_speed": 165.0, "blur_strength": 1.35},
    "subtle": {"stretchiness": 0.65, "morph_speed": 1.3, "threshold_speed": 310.0, "blur_strength": 0.5},
    "spotlight": {"presentation_mode": True},
}


class FluidCursorOverlay(QWidget):
    CANVAS_HALF = 148

    def __init__(
        self,
        config: CursorConfig,
        cursor_mgr: SafeSystemCursorManager,
        cmd_queue: queue.SimpleQueue,
        reply_queue: queue.SimpleQueue | None = None,
    ) -> None:
        super().__init__()
        self.cfg = config
        self._cursor_mgr = cursor_mgr
        self._cmd_queue = cmd_queue
        self._reply_queue = reply_queue
        self._tray = None
        self._settings_win = None
        self._web_settings = None
        self._instance_guard = None
        self._event_listener = None
        self._heartbeat = HeartbeatWriter()

        self._paused = False
        self._system_suspended = False
        self._os_visible = True
        self._yield_custom_cursor = False
        self._yield_native_cursor = False
        self._yield_remote_or_fs = False
        self._active_app_rule: dict[str, str] | None = None
        self._last_fg_hwnd = 0
        self._frame_count = 0
        self._pause_hotkey_was_down = False
        self._battery_saver = is_battery_saver_on()
        self._remote_session = is_remote_session()
        self._a11y_animations, self._a11y_size_mul = get_windows_accessibility_prefs()

        self._sig_matcher = CursorSignatureMatcher()
        self._sig_matcher.refresh_mappings(
            self.cfg.learned_grab_hashes, self.cfg.learned_grabbing_hashes
        )
        self._learn_session: dict | None = None

        self._last_hmonitor = 0
        self._current_dpi_x = 96
        self._current_qt_dpr = 1.0
        self._current_refresh_hz = 120.0
        self._timer_interval_ms = 8
        self._idle_ticks = 0
        self._in_idle_throttle = False
        self._last_hb_t = 0.0
        self._last_policy_t = 0.0
        self._last_fs_t = 0.0
        self._last_power_t = 0.0
        self._last_hotkey_t = 0.0
        self._last_topmost_t = 0.0
        self._last_cursor_swap_t = 0.0
        self._console_logs = False
        self._dbg_last_report_t = 0.0
        self._dbg_last_tick_t = 0.0
        self._dbg_ticks = 0
        self._dbg_paints = 0
        self._dbg_tick_sum = 0.0
        self._dbg_tick_max = 0.0
        self._dbg_paint_sum = 0.0
        self._dbg_paint_max = 0.0
        self._dbg_last_paint_ms = 0.0
        self._dbg_yield_reason = "-"
        self._cached_static_path = None
        self._cached_static_key: tuple | None = None
        self._cached_sprite: QImage | None = None
        self._cached_sprite_key: tuple | None = None
        self._cached_sprite_half = 48
        self._styled_hwnd = 0
        self._last_visual_state = ""
        self._update_info = None
        self._update_checking = False
        self._notified_update_ver = ""

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        size = self.CANVAS_HALF * 2
        self.resize(size, size)

        init_pos = QCursor.pos()
        self.physics = FluidPhysicsEngine(self.cfg, init_pos)

        self._shadow_pen = QPen()
        self._shadow_brush = QColor()
        self._outline_pen = QPen()
        self._outline_color = QColor()
        self._fill_color = QColor()
        self._blur_outline_pen = QPen()
        self._blur_outline_color = QColor()
        self._blur_fill_color = QColor()
        self._ripple_pen = QPen()
        self._ripple_edge_pen = QPen()
        self._spinner_track_pen = QPen()
        self._spinner_track_color = QColor()
        self._spinner_arc_pen = QPen()
        self._spinner_arc_color = QColor()
        self._spinner_badge_fill = QColor()
        self._halo_brush: QBrush | None = None
        self._halo_cache_key: tuple | None = None
        self._halo_radius_px = 0.0

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._autosave)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._safe_tick)

        self._refresh_monitor_dpi(init_pos, force=True, immediate=True)
        self._apply_theme_and_scale()
        # Pre-warm HiDPI static sprite + one curved blob/blur frame so frame 1 & flick 1 don't hitch.
        self._warmup_render_paths()
        self._move_centered(init_pos, verify_alignment=True)

        app = QApplication.instance()
        if app is not None:
            app.screenAdded.connect(lambda _s: self._on_screens_changed())
            app.screenRemoved.connect(lambda _s: self._on_screens_changed())
            app.primaryScreenChanged.connect(lambda _s: self._on_screens_changed())

        self._timer.start(self._timer_interval_ms)

    @property
    def is_paused(self) -> bool:
        return self._paused

    def attach_tray(self, tray) -> None:
        self._tray = tray

    def attach_system_hooks(self, instance_guard=None, event_listener=None) -> None:
        self._instance_guard = instance_guard
        self._event_listener = event_listener

    def _hard_hide_overlay(self) -> None:
        self.hide()
        hide_window_hard(int(self.winId()))

    def wake_from_raw_input(self) -> None:
        if self._paused or self._system_suspended:
            return
        self._idle_ticks = 0
        if self._in_idle_throttle:
            self._in_idle_throttle = False
            self._timer.setTimerType(Qt.TimerType.PreciseTimer)
            self._timer.setInterval(self._active_timer_interval())

    def _active_timer_interval(self) -> int:
        if self._battery_saver:
            return max(16, self._timer_interval_ms)
        return self._timer_interval_ms

    def on_system_suspend(self, reason: str = "") -> None:
        if self._system_suspended:
            return
        self._system_suspended = True
        self._heartbeat.beat(suspended=True)
        self._hard_hide_overlay()
        self._cursor_mgr.restore()
        log_event(f"System suspend ({reason}); cursor restored.")

    def on_system_resume(self, reason: str = "") -> None:
        self._system_suspended = False
        self._remote_session = is_remote_session()
        self._battery_saver = is_battery_saver_on()
        self._heartbeat.beat(suspended=False)
        if not self._paused and not self._remote_session:
            if self._cursor_mgr.hide():
                self._resume_overlay_at(QCursor.pos())
        log_event(f"System resume ({reason}); remote={self._remote_session}.")

    def on_display_change(self) -> None:
        self._refresh_monitor_dpi(QCursor.pos(), force=True, immediate=True)
        self._apply_theme_and_scale()
        self.physics.rebuild_scale()
        log_event("Display change detected; DPI refreshed.")

    def on_setting_change(self) -> None:
        self._a11y_animations, self._a11y_size_mul = get_windows_accessibility_prefs()
        self._apply_theme_and_scale()
        self.physics.rebuild_scale()
        self._notify_settings_ui()

    def on_desktop_switch(self) -> None:
        # UAC / Secure Desktop switch: restore cleanly and schedule safe re-check on return
        if not self._paused:
            self._cursor_mgr.restore()
            self._hard_hide_overlay()
            QTimer.singleShot(450, self._reapply_after_desktop_switch)

    def _reapply_after_desktop_switch(self) -> None:
        if self._paused or self._system_suspended or self._remote_session:
            return
        if not self._yield_native_cursor and not self._yield_custom_cursor and not self._yield_remote_or_fs:
            if self._cursor_mgr.hide():
                self._resume_overlay_at(QCursor.pos())

    def on_session_ending(self, ending: bool) -> None:
        self._heartbeat.beat(suspended=True)
        self._autosave()
        self._hard_hide_overlay()
        self._cursor_mgr.restore()
        log_event(f"Session ending (commit={ending}); cursor restored.")

    def copy_diagnostics(self) -> str:
        report = build_diagnostics_report(self)
        app = QApplication.instance()
        if app is not None:
            app.clipboard().setText(report)
        log_event("Diagnostics report copied to clipboard.")
        return report

    def cleanup_hooks(self) -> None:
        if self._event_listener is not None:
            self._event_listener.detach()
        self._heartbeat.close()

    def _reply(self, kind: str, payload) -> None:
        if self._reply_queue is not None:
            self._reply_queue.put((kind, payload))

    def _autosave(self) -> None:
        self._save_timer.stop()
        self.cfg.save()

    def schedule_autosave(self, delay_ms: int = 150) -> None:
        self._save_timer.start(delay_ms)

    def _notify_settings_ui(self) -> None:
        if self._settings_win is not None:
            try:
                self._settings_win.sync_from_config()
            except Exception:
                pass

    def _effective_scale(self) -> float:
        a11y = self._a11y_size_mul if self.cfg.respect_windows_a11y else 1.0
        return self.cfg.cursor_scale * self.physics.dpi_factor * a11y

    def _on_screens_changed(self) -> None:
        self._refresh_monitor_dpi(QCursor.pos(), force=True)
        self._notify_settings_ui()

    def _move_centered(self, pos: QPoint, verify_alignment: bool = False) -> None:
        target_x = pos.x() - self.CANVAS_HALF
        target_y = pos.y() - self.CANVAS_HALF
        self.move(target_x, target_y)
        if verify_alignment:
            expected_size = self.CANVAS_HALF * 2
            if self.width() != expected_size or self.height() != expected_size:
                self.resize(expected_size, expected_size)
                self.move(target_x, target_y)
            local_tip = self.mapFromGlobal(pos)
            dx = local_tip.x() - self.CANVAS_HALF
            dy = local_tip.y() - self.CANVAS_HALF
            if (dx != 0 or dy != 0) and abs(dx) <= 6 and abs(dy) <= 6:
                self.move(self.x() + dx, self.y() + dy)

    def _warmup_render_paths(self) -> None:
        s = self._effective_scale()
        self._get_static_sprite(s)
        try:
            warm_img = QImage(96, 96, QImage.Format.Format_ARGB32_Premultiplied)
            warm_img.fill(0)
            p = QPainter(warm_img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.translate(48, 48)
            ox, oy, _, _ = self.physics.compute_render_xy()
            path = closed_catmull_rom_path_xy(ox, oy)
            p.setPen(self._blur_outline_pen)
            p.setBrush(self._blur_fill_color)
            p.drawPath(path)
            p.setPen(self._shadow_pen)
            p.setBrush(self._shadow_brush)
            p.drawPath(path)
            p.setPen(self._outline_pen)
            p.setBrush(self._fill_color)
            p.drawPath(path)
            p.end()
        except Exception:
            pass

    def enable_console_logs(self, enabled: bool = True) -> None:
        self._console_logs = bool(enabled)
        now_m = time.monotonic()
        self._dbg_last_report_t = now_m
        self._dbg_last_tick_t = now_m
        if self._console_logs:
            self._dbg_print(
                f"Live console logs ON | dpi={self._current_dpi_x} dpr={self.devicePixelRatioF():.2f} "
                f"hz={self._current_refresh_hz:.0f} theme={self.cfg.theme} scale={self.cfg.cursor_scale:.2f}"
            )

    def _dbg_print(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        try:
            print(f"[{ts}] {msg}", flush=True)
        except Exception:
            pass

    def _refresh_monitor_dpi(
        self, pos: QPoint, force: bool = False, immediate: bool = False, phys_pos: tuple[int, int] | None = None
    ) -> None:
        qpx, qpy = phys_pos if phys_pos is not None else (pos.x(), pos.y())
        h_mon = get_monitor_handle_at(qpx, qpy)
        if not force and h_mon == self._last_hmonitor and h_mon != 0:
            return

        _, dpi_x, _ = get_monitor_dpi_at(qpx, qpy, mode=self.cfg.dpi_mode)
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        qt_dpr = float(screen.devicePixelRatio()) if screen else 1.0
        hz = float(screen.refreshRate()) if (screen and screen.refreshRate() > 20) else 60.0

        if not self.cfg.dpi_scaling:
            target_factor = 1.0
        elif self.cfg.dpi_mode == "raw":
            prim = QApplication.primaryScreen()
            prim_dpr = float(prim.devicePixelRatio()) if prim else 1.0
            prim_pt = prim.geometry().center() if prim else QPoint(0, 0)
            _, prim_raw_x, _ = get_monitor_dpi_at(prim_pt.x(), prim_pt.y(), mode="raw")
            target_factor = (dpi_x / max(prim_raw_x, 48)) / max(qt_dpr / max(prim_dpr, 0.5), 0.5)
        else:
            desired_ratio = dpi_x / 96.0
            target_factor = desired_ratio / max(qt_dpr, 0.5)

        target_factor = max(0.55, min(2.0, target_factor))
        self.physics.set_target_dpi_factor(target_factor, immediate=immediate)

        self._last_hmonitor = h_mon
        self._current_dpi_x = dpi_x
        self._current_qt_dpr = qt_dpr
        self._current_refresh_hz = hz

        new_interval = max(4, min(16, int(round(1000.0 / hz))))
        if new_interval != self._timer_interval_ms:
            self._timer_interval_ms = new_interval
            if self._timer.isActive() and not self._in_idle_throttle:
                self._timer.setInterval(new_interval)

        if force or immediate:
            self._move_centered(pos, verify_alignment=True)
        self._rebuild_halo_cache()
        if self._console_logs:
            self._dbg_print(
                f"DPI -> {dpi_x} (dpr={qt_dpr:.2f}, hz={hz:.0f}, factor={target_factor:.2f}, interval={new_interval}ms)"
            )

    def _rebuild_halo_cache(self) -> None:
        s = self._effective_scale()
        halo_r = min(float(self.CANVAS_HALF - 6), self.cfg.halo_radius * s)
        self._halo_radius_px = halo_r
        hc = self.cfg.halo_color_rgba
        eff_alpha = (hc[3] / 255.0) * self.cfg.halo_opacity
        key = (round(halo_r, 2), round(eff_alpha, 4), hc[0], hc[1], hc[2])
        if key == self._halo_cache_key and self._halo_brush is not None:
            return
        self._halo_cache_key = key
        grad = QRadialGradient(0.0, 0.0, max(1.0, halo_r))
        grad.setColorAt(0.0, QColor(hc[0], hc[1], hc[2], int(round(255 * eff_alpha))))
        grad.setColorAt(0.55, QColor(hc[0], hc[1], hc[2], int(round(145 * eff_alpha))))
        grad.setColorAt(0.85, QColor(hc[0], hc[1], hc[2], int(round(45 * eff_alpha))))
        grad.setColorAt(1.0, QColor(hc[0], hc[1], hc[2], 0))
        self._halo_brush = QBrush(grad)

    def _apply_theme_and_scale(self) -> None:
        s = self._effective_scale()
        palette = self.cfg.active_palette()

        self._fill_color = QColor(*palette["fill"])
        self._base_outline_rgba = palette["outline"]
        self._base_fill_rgba = palette["fill"]
        self._base_shadow_rgba = palette["shadow"]
        self._base_ripple_rgba = palette["ripple"]

        sh = palette["shadow"]
        self._shadow_pen = QPen(
            QColor(*sh),
            2.8 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.FlatCap,
            Qt.PenJoinStyle.BevelJoin,
        )
        self._shadow_brush = QColor(sh[0], sh[1], sh[2], int(sh[3] * 0.7))

        self._outline_color = QColor(*self._base_outline_rgba)
        self._outline_pen = QPen(
            self._outline_color,
            2.15 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        self._blur_outline_color = QColor(*self._base_outline_rgba)
        self._blur_outline_pen = QPen(
            self._blur_outline_color,
            2.4 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.FlatCap,
            Qt.PenJoinStyle.BevelJoin,
        )
        self._blur_fill_color = QColor(*self._base_fill_rgba)
        self._ripple_pen = QPen(
            QColor(*self._base_ripple_rgba),
            2.0 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        self._ripple_edge_pen = QPen(
            QColor(12, 14, 20, 110),
            max(1.0, 1.15 * min(s, 1.5)),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        self._spinner_track_color = QColor(*self._base_outline_rgba)
        self._spinner_track_pen = QPen(
            self._spinner_track_color,
            1.75 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        self._spinner_arc_color = QColor(*self._base_outline_rgba)
        self._spinner_arc_pen = QPen(
            self._spinner_arc_color,
            2.05 * s,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
        self._spinner_badge_fill = QColor(*self._base_fill_rgba)
        self._cached_static_key = None
        self._cached_static_path = None
        self._cached_sprite_key = None
        self._cached_sprite = None
        self._rebuild_halo_cache()

    def _resume_overlay_at(self, pos: QPoint) -> None:
        self.physics.reset_trail(pos)
        self._refresh_monitor_dpi(pos, force=False)
        self._move_centered(pos, verify_alignment=False)
        self.show()
        self.update()

    # -----------------------------------------------------------------------
    # Shared Actions (auto-saved immediately for Settings Window, Tray & CLI)
    # -----------------------------------------------------------------------
    def open_settings(self, tab: str | None = None) -> None:
        from .settings_web import WebSettingsServer

        if self._web_settings is None:
            self._web_settings = WebSettingsServer(self)
        self._web_settings.open(tab=tab)

    def _on_settings_closed(self) -> None:
        self._settings_win = None
        self._web_settings = None
        if self._save_timer.isActive():
            self._autosave()
        QTimer.singleShot(250, self._gc_and_trim)

    def _handle_web_rpc(self, op: str, payload: dict) -> dict:
        if op == "set":
            key = str(payload.get("key") or "")
            val = payload.get("value")
            save = bool(payload.get("save", False))
            if key in ("custom_fill", "custom_outline", "custom_shadow", "custom_ripple"):
                self.set_custom_color(key.replace("custom_", ""), list(val), save_immediately=save)
            elif key in ("left_ripple_rgba", "right_ripple_rgba", "halo_color_rgba"):
                self.set_color_rgba(key, list(val), save_immediately=save)
            elif key in (
                "stretchiness", "morph_speed", "threshold_speed",
                "cursor_scale", "cursor_opacity", "blur_strength",
                "halo_radius", "halo_opacity",
            ):
                self.set_live_param(key, float(val), save_immediately=save)
            elif key == "forced_state":
                self.set_forced_state(str(val))
            elif key in (
                "click_squish", "click_ripple", "auto_state", "auto_hide",
                "smart_custom_cursor", "presentation_mode", "dpi_scaling",
                "learn_browser_grab", "check_updates",
            ):
                self.set_toggle(key, bool(val))
        elif op == "action":
            act = str(payload.get("action") or "")
            val = payload.get("value")
            if act == "theme":
                if val == "custom":
                    self.seed_custom_from_current()
                else:
                    self.set_theme(str(val))
            elif act == "preset":
                self.apply_preset(str(val))
            elif act == "dpi_mode":
                self.set_dpi_scaling(mode=str(val))
            elif act == "startup":
                self.set_startup(str(val))
            elif act == "toggle_pause":
                self.toggle_pause()
            elif act == "learn":
                ws = self._web_settings
                def _on_upd(_status: str, msg: str) -> None:
                    if ws is not None:
                        ws.set_learn_message(msg)
                ok, msg = self.start_signature_learn(str(val), on_update=_on_upd)
                if ws is not None:
                    ws.set_learn_message(msg if not ok else msg)
            elif act == "learn_clear":
                self.clear_learned_signatures()
                if self._web_settings is not None:
                    self._web_settings.set_learn_message("")
            elif act == "ignore_add":
                self.manage_app_rule("add", str(val or ""), "ignore")
            elif act == "ignore_remove":
                self.manage_app_rule("remove", str(val or ""))
            elif act == "rule_add":
                if isinstance(val, dict):
                    self.manage_app_rule("add", str(val.get("pattern") or ""), str(val.get("profile") or "ignore"))
            elif act == "rule_remove":
                self.manage_app_rule("remove", str(val or ""))
            elif act == "rule_cycle":
                self.cycle_app_rule_profile(str(val or ""))
            elif act == "complete_welcome":
                if isinstance(val, dict):
                    self.complete_first_run(val.get("theme"), val.get("preset"))
                else:
                    self.complete_first_run()
            elif act == "uiaccess":
                self.trigger_uiaccess()
            elif act == "open_folder":
                self.open_config_folder()
            elif act == "copy_diagnostics":
                self.copy_diagnostics()
            elif act == "check_update":
                self.check_for_updates(manual=True)
            elif act == "reset":
                self.reset_config()
            elif act == "quit":
                self._cmd_queue.put(("quit", None))
        return self._web_settings.pop_state() if self._web_settings is not None else self.get_status_dict()

    def _gc_and_trim(self) -> None:
        gc.collect()
        trim_working_set()

    def set_live_param(
        self, field_name: str, value: float, save_immediately: bool = False
    ) -> None:
        if not hasattr(self.cfg, field_name):
            return
        setattr(self.cfg, field_name, float(value))
        self.cfg.clamp()
        if field_name == "cursor_scale":
            self._apply_theme_and_scale()
            self.physics.rebuild_scale()
            self.repaint()
        elif field_name in ("halo_radius", "halo_opacity", "cursor_opacity"):
            if field_name in ("halo_radius", "halo_opacity"):
                self._rebuild_halo_cache()
            self.repaint()
        if save_immediately:
            self._autosave()
        else:
            self.schedule_autosave(150)

    def set_theme(self, theme: str) -> None:
        if theme in THEMES or theme == "custom":
            self.cfg.theme = theme
            self._apply_theme_and_scale()
            self._autosave()
            self.repaint()
            self._notify_settings_ui()

    def set_custom_color(
        self, slot: str, rgba: list[int], save_immediately: bool = False
    ) -> None:
        field_map = {
            "fill": "custom_fill_rgba",
            "outline": "custom_outline_rgba",
            "shadow": "custom_shadow_rgba",
            "ripple": "custom_ripple_rgba",
        }
        field_name = field_map.get(slot)
        if not field_name:
            return
        if self.cfg.theme != "custom":
            cur = self.cfg.active_palette()
            self.cfg.custom_fill_rgba = list(cur["fill"])
            self.cfg.custom_outline_rgba = list(cur["outline"])
            self.cfg.custom_shadow_rgba = list(cur["shadow"])
            self.cfg.custom_ripple_rgba = list(cur["ripple"])
            self.cfg.theme = "custom"
        setattr(self.cfg, field_name, list(rgba))
        self.cfg.clamp()
        self._apply_theme_and_scale()
        self.repaint()
        if save_immediately:
            self._autosave()
        else:
            self.schedule_autosave(150)
        self._notify_settings_ui()

    def seed_custom_from_current(self) -> None:
        """Switches to custom theme starting from the currently selected preset colors."""
        if self.cfg.theme != "custom":
            cur = self.cfg.active_palette()
            self.cfg.custom_fill_rgba = list(cur["fill"])
            self.cfg.custom_outline_rgba = list(cur["outline"])
            self.cfg.custom_shadow_rgba = list(cur["shadow"])
            self.cfg.custom_ripple_rgba = list(cur["ripple"])
            self.cfg.theme = "custom"
            self._apply_theme_and_scale()
            self._autosave()
            self.repaint()
            self._notify_settings_ui()

    def check_for_updates(self, manual: bool = False) -> None:
        if self._update_checking:
            return
        self._update_checking = True
        self._notify_settings_ui()
        from .updater import check_updates_async

        def _done(info) -> None:
            self._cmd_queue.put(("update_result", (info, manual)))

        check_updates_async(_done)

    def get_update_info(self):
        return self._update_info

    @property
    def is_checking_updates(self) -> bool:
        return self._update_checking

    def open_settings_tab(self, tab_index: int) -> None:
        tab_names = ("style", "motion", "spotlight", "system", "updates")
        name = tab_names[max(0, min(len(tab_names) - 1, tab_index))]
        self.open_settings(tab=name)

    def open_config_folder(self) -> bool:
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            os.startfile(str(CONFIG_PATH.parent))
            return True
        except Exception:
            return False

    def set_scale(self, scale: float) -> None:
        self.cfg.cursor_scale = scale
        self.cfg.clamp()
        self._apply_theme_and_scale()
        self.physics.rebuild_scale()
        self._autosave()
        self.repaint()
        self._notify_settings_ui()

    def set_forced_state(self, state: str) -> None:
        self.cfg.forced_state = state
        self._autosave()
        self._notify_settings_ui()

    def set_auto_hide(self, enabled: bool) -> None:
        self.cfg.auto_hide = enabled
        self._autosave()
        if (
            not enabled
            and not self._paused
            and not self._yield_native_cursor
            and not self._yield_custom_cursor
        ):
            self._resume_overlay_at(QCursor.pos())
        self._notify_settings_ui()

    def set_presentation_mode(self, enabled: bool) -> None:
        self.cfg.presentation_mode = bool(enabled)
        self._rebuild_halo_cache()
        self._autosave()
        self.repaint()
        self._notify_settings_ui()

    def set_color_rgba(
        self, field_name: str, rgba: list[int], save_immediately: bool = True
    ) -> None:
        if field_name in ("left_ripple_rgba", "right_ripple_rgba", "halo_color_rgba"):
            setattr(self.cfg, field_name, list(rgba))
            self.cfg.clamp()
            if field_name == "halo_color_rgba":
                self._rebuild_halo_cache()
            if save_immediately:
                self._autosave()
            else:
                self.schedule_autosave(150)
            self.repaint()
            self._notify_settings_ui()

    def set_dpi_scaling(
        self, enabled: bool | None = None, mode: str | None = None
    ) -> None:
        if enabled is not None:
            self.cfg.dpi_scaling = bool(enabled)
        if mode is not None and mode in ("effective", "raw"):
            self.cfg.dpi_mode = mode
        self.cfg.clamp()
        self._refresh_monitor_dpi(QCursor.pos(), force=True)
        self._autosave()
        self.repaint()
        self._notify_settings_ui()

    def set_toggle(self, field_name: str, enabled: bool) -> None:
        if field_name == "auto_hide":
            self.set_auto_hide(enabled)
            return
        if field_name == "presentation_mode":
            self.set_presentation_mode(enabled)
            return
        if field_name == "dpi_scaling":
            self.set_dpi_scaling(enabled=enabled)
            return
        if hasattr(self.cfg, field_name):
            setattr(self.cfg, field_name, bool(enabled))
            if field_name == "smart_custom_cursor" and not enabled and self._yield_custom_cursor:
                self._yield_custom_cursor = False
                if not self._paused and not self._yield_native_cursor:
                    self._resume_overlay_at(QCursor.pos())
            self._autosave()
            self._notify_settings_ui()

    def start_signature_learn(
        self, kind: str, on_update=None, reply_on_finish: bool = False
    ) -> tuple[bool, str]:
        if kind not in ("grab", "grabbing"):
            return False, "Usage: learn <grab|grabbing|list|clear>"
        if self._paused:
            return False, "Resume Fluid Cursor before learning browser cursor signatures."

        duration = 3.0 if kind == "grab" else 4.0
        _, _, _, init_h = self._cursor_mgr.poll_os_cursor_ex()
        self._learn_session = {
            "kind": kind,
            "start": time.perf_counter(),
            "duration": duration,
            "last_sec": -1,
            "init_h": init_h,
            "on_update": on_update,
            "reply_on_finish": reply_on_finish,
        }
        msg = (
            f"Hover over a CSS 'grab' hand for {int(duration)}s…"
            if kind == "grab"
            else f"Hover & hold left-click on a draggable canvas for {int(duration)}s…"
        )
        if on_update is not None:
            on_update("progress", msg)
        return True, msg

    def clear_learned_signatures(self) -> str:
        self.cfg.learned_grab_hashes.clear()
        self.cfg.learned_grabbing_hashes.clear()
        self._sig_matcher.refresh_mappings([], [])
        self._autosave()
        self._notify_settings_ui()
        return "Cleared all learned browser grab/grabbing signatures."

    def list_learned_signatures(self) -> str:
        g = self.cfg.learned_grab_hashes
        gb = self.cfg.learned_grabbing_hashes
        if not g and not gb:
            return "No learned browser grab/grabbing signatures yet."
        parts = []
        parts.append(f"grab ({len(g)}): {', '.join(g) if g else 'none'}")
        parts.append(f"grabbing ({len(gb)}): {', '.join(gb) if gb else 'none'}")
        return " | ".join(parts)

    def _finish_learn_session(self, ok: bool, msg: str) -> None:
        sess = self._learn_session
        self._learn_session = None
        if sess is None:
            return
        cb = sess.get("on_update")
        if cb is not None:
            try:
                cb("done" if ok else "error", msg)
            except Exception:
                pass
        if sess.get("reply_on_finish"):
            self._reply("ok" if ok else "warn", msg)
        self._notify_settings_ui()

    def _step_learn_session(
        self, os_visible: bool, is_custom: bool, h_cursor: int, left_down: bool
    ) -> None:
        sess = self._learn_session
        if sess is None:
            return
        now = time.perf_counter()
        elapsed = now - sess["start"]
        remaining = max(0.0, sess["duration"] - elapsed)
        kind = sess["kind"]
        sec_left = math.ceil(remaining)

        if sec_left != sess["last_sec"] and remaining > 0.0:
            sess["last_sec"] = sec_left
            cb = sess.get("on_update")
            if cb is not None:
                hint = (
                    f"Hover over CSS 'grab' area… {sec_left}s"
                    if kind == "grab"
                    else f"Hold left-click on draggable area… {sec_left}s"
                )
                try:
                    cb("progress", hint)
                except Exception:
                    pass

        early_grabbing = (
            kind == "grabbing"
            and elapsed >= 1.2
            and left_down
            and is_custom
            and h_cursor != 0
            and h_cursor != sess["init_h"]
        )
        if remaining > 0.0 and not early_grabbing:
            return

        if not os_visible or h_cursor == 0:
            self._finish_learn_session(
                False,
                "No visible OS cursor was detected at capture time. Keep cursor visible over the browser.",
            )
            return

        if self._cursor_mgr.is_system_cursor_handle(h_cursor) or not is_custom:
            self._finish_learn_session(
                False,
                f"Detected a standard Windows cursor instead of a custom browser {kind} cursor.",
            )
            return

        digest = self._sig_matcher.hash_cursor(h_cursor)
        if digest is None:
            self._finish_learn_session(
                False,
                "Cursor bitmap was blank (cursor: none) or unreadable. Hover over a visible hand cursor.",
            )
            return

        target_list = (
            self.cfg.learned_grab_hashes
            if kind == "grab"
            else self.cfg.learned_grabbing_hashes
        )
        if digest not in target_list:
            target_list.append(digest)
        self._sig_matcher.refresh_mappings(
            self.cfg.learned_grab_hashes, self.cfg.learned_grabbing_hashes
        )
        self._autosave()
        self._finish_learn_session(
            True,
            f"Learned {kind} signature '{digest}' ({len(target_list)} total).",
        )

    def apply_preset(self, preset: str) -> None:
        if preset == "snappy":
            self.cfg.stretchiness = 1.0
            self.cfg.morph_speed = 1.15
            self.cfg.threshold_speed = 220.0
            self.cfg.blur_strength = 1.0
        elif preset == "liquid":
            self.cfg.stretchiness = 1.65
            self.cfg.morph_speed = 0.85
            self.cfg.threshold_speed = 165.0
            self.cfg.blur_strength = 1.35
        elif preset == "subtle":
            self.cfg.stretchiness = 0.65
            self.cfg.morph_speed = 1.3
            self.cfg.threshold_speed = 310.0
            self.cfg.blur_strength = 0.5
        self._autosave()
        self._notify_settings_ui()

    def set_paused(self, paused: bool) -> None:
        if paused and not self._paused:
            self._paused = True
            self._yield_custom_cursor = False
            self._yield_native_cursor = False
            if self._learn_session is not None:
                self._finish_learn_session(False, "Capture cancelled because Fluid Cursor was paused.")
            self.hide()
            self._cursor_mgr.restore()
        elif not paused and self._paused:
            if self._cursor_mgr.hide():
                self._paused = False
                self._resume_overlay_at(QCursor.pos())
        if self._tray is not None:
            self._tray.refresh_icon()
        self._notify_settings_ui()

    def toggle_pause(self) -> bool:
        self.set_paused(not self._paused)
        return self._paused

    def set_startup(self, mode: str) -> tuple[bool, str]:
        if mode == "on":
            self._autosave()
            return enable_startup()
        if mode == "off":
            return disable_startup()
        return True, get_startup_status()

    def trigger_uiaccess(self) -> str:
        band = get_window_band(int(self.winId()))
        if has_uiaccess() and band == ZBID_UIACCESS:
            return "Already running in UIAccess mode (above Alt+Tab)."
        self._autosave()
        self._cursor_mgr.restore()
        if relaunch_as_admin(["--uiaccess"]):
            if self._tray is not None:
                self._tray.hide()
            app = QApplication.instance()
            if app is not None:
                app.quit()
            return ""
        if not self._paused:
            self._cursor_mgr.hide()
        return "Admin elevation cancelled; continuing in standard mode."

    def save_config(self) -> bool:
        return self.cfg.save()

    def reset_config(self) -> None:
        defaults = CursorConfig()
        for field in defaults.__dataclass_fields__:
            val = getattr(defaults, field)
            setattr(self.cfg, field, list(val) if isinstance(val, list) else val)
        self._sig_matcher.refresh_mappings(
            self.cfg.learned_grab_hashes, self.cfg.learned_grabbing_hashes
        )
        self._refresh_monitor_dpi(QCursor.pos(), force=True)
        self._apply_theme_and_scale()
        self.physics.rebuild_scale()
        self._autosave()
        self.repaint()
        self._notify_settings_ui()

    def manage_ignore(self, action: str, pattern: str = "") -> str:
        return self.manage_app_rule(action, pattern, "ignore")

    def manage_app_rule(self, action: str, pattern: str = "", profile: str = "ignore") -> str:
        from .config import APP_PROFILE_NAMES

        pat = pattern.strip().lower()
        prof = profile.strip().lower()
        if prof not in APP_PROFILE_NAMES:
            prof = "ignore"

        if action == "add":
            if not pat:
                return "Usage: ignore add <site-or-app-name>"
            for r in self.cfg.app_rules:
                if r["pattern"] == pat:
                    r["profile"] = prof
                    break
            else:
                self.cfg.app_rules.append({"pattern": pat, "profile": prof})
            self.cfg.clamp()
            self._autosave()
            self._notify_settings_ui()
            return f"Rule saved: {pat} -> {prof} ({len(self.cfg.app_rules)} total)."
        if action == "remove":
            before = len(self.cfg.app_rules)
            self.cfg.app_rules = [r for r in self.cfg.app_rules if r["pattern"] != pat]
            if len(self.cfg.app_rules) != before:
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                return f"Removed rule '{pat}'."
            return f"'{pat}' was not in app rules."
        if action == "clear":
            self.cfg.app_rules.clear()
            self.cfg.clamp()
            self._autosave()
            self._notify_settings_ui()
            return "Cleared all app rules."
        if not self.cfg.app_rules:
            return "No app rules yet. Add one with: ignore add <site-or-app>"
        return "App rules: " + ", ".join(f"{r['pattern']}({r['profile']})" for r in self.cfg.app_rules)

    def cycle_app_rule_profile(self, pattern: str) -> None:
        from .config import APP_PROFILE_NAMES

        pat = pattern.strip().lower()
        for r in self.cfg.app_rules:
            if r["pattern"] == pat:
                idx = APP_PROFILE_NAMES.index(r["profile"]) if r["profile"] in APP_PROFILE_NAMES else 0
                r["profile"] = APP_PROFILE_NAMES[(idx + 1) % len(APP_PROFILE_NAMES)]
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                return

    def complete_first_run(self, theme: str | None = None, preset: str | None = None) -> None:
        if theme and theme in THEMES:
            self.cfg.theme = theme
            self._apply_theme_and_scale()
        if preset in ("snappy", "liquid", "subtle"):
            self.apply_preset(preset)
        self.cfg.first_run_done = True
        self._autosave()
        self.repaint()
        self._notify_settings_ui()

    def get_status_dict(self) -> dict:
        band = get_window_band(int(self.winId()))
        return {
            "paused": self._paused,
            "uiaccess": has_uiaccess() and band == ZBID_UIACCESS,
            "band": band,
            "startup": get_startup_status(),
            "active_state": self.physics.active_state,
            "forced_state": self.cfg.forced_state,
            "theme": self.cfg.theme,
            "stretchiness": self.cfg.stretchiness,
            "morph_speed": self.cfg.morph_speed,
            "threshold_speed": self.cfg.threshold_speed,
            "cursor_scale": self.cfg.cursor_scale,
            "cursor_opacity": self.cfg.cursor_opacity,
            "blur_strength": self.cfg.blur_strength,
            "check_updates": self.cfg.check_updates,
            "latest_version": self._update_info.latest_version if self._update_info else "",
            "has_update": bool(self._update_info and self._update_info.has_update),
            "smart_custom_cursor": self.cfg.smart_custom_cursor,
            "auto_state": self.cfg.auto_state,
            "click_squish": self.cfg.click_squish,
            "click_ripple": self.cfg.click_ripple,
            "auto_hide": self.cfg.auto_hide,
            "presentation_mode": self.cfg.presentation_mode,
            "halo_radius": self.cfg.halo_radius,
            "halo_opacity": self.cfg.halo_opacity,
            "learn_browser_grab": self.cfg.learn_browser_grab,
            "learned_grab_count": len(self.cfg.learned_grab_hashes),
            "learned_grabbing_count": len(self.cfg.learned_grabbing_hashes),
            "dpi_scaling": self.cfg.dpi_scaling,
            "dpi_mode": self.cfg.dpi_mode,
            "monitor_dpi": self._current_dpi_x,
            "qt_dpr": self._current_qt_dpr,
            "dpi_factor": self.physics.dpi_factor,
            "refresh_hz": self._current_refresh_hz,
            "battery_saver": self._battery_saver,
            "remote_session": self._remote_session,
            "yield_fullscreen": self.cfg.yield_fullscreen,
            "respect_windows_a11y": self.cfg.respect_windows_a11y,
            "pause_hotkey": "Ctrl+Alt+P",
            "first_run_done": self.cfg.first_run_done,
            "app_rules": [dict(r) for r in self.cfg.app_rules],
            "active_app_rule": dict(self._active_app_rule) if self._active_app_rule else None,
            "ignore_apps": list(self.cfg.ignore_apps),
            "yielding_custom": self._yield_custom_cursor,
            "config_path": str(CONFIG_PATH),
        }

    # -----------------------------------------------------------------------
    # Qt Lifecycle & Main Loop
    # -----------------------------------------------------------------------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        hwnd = int(self.winId())
        if hwnd != self._styled_hwnd:
            self._styled_hwnd = hwnd
            apply_click_through_style(hwnd)
            ensure_window_topmost(hwnd)

    def _process_commands(self) -> None:
        while True:
            try:
                cmd, val = self._cmd_queue.get_nowait()
            except queue.Empty:
                break

            if cmd == "stretch":
                self.cfg.stretchiness = val
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                self._reply("ok", f"stretch = {self.cfg.stretchiness:g} (saved)")
            elif cmd == "snap":
                self.cfg.morph_speed = val
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                self._reply("ok", f"snap = {self.cfg.morph_speed:g} (saved)")
            elif cmd == "thresh":
                self.cfg.threshold_speed = val
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                self._reply("ok", f"thresh = {self.cfg.threshold_speed:g} px/s (saved)")
            elif cmd == "blur":
                self.cfg.blur_strength = val
                self.cfg.clamp()
                self._autosave()
                self._notify_settings_ui()
                self._reply("ok", f"blur = {self.cfg.blur_strength:g} (saved)")
            elif cmd == "size":
                self.set_scale(val)
                self._reply("ok", f"size = {self.cfg.cursor_scale:g} (saved)")
            elif cmd == "opacity":
                self.set_live_param("cursor_opacity", val, save_immediately=True)
                self._notify_settings_ui()
                self._reply("ok", f"opacity = {int(round(self.cfg.cursor_opacity * 100))}% (saved)")
            elif cmd == "update_result":
                info, manual = val
                self._update_checking = False
                self._update_info = info
                if info.has_update and (manual or info.latest_version != self._notified_update_ver):
                    self._notified_update_ver = info.latest_version
                    if self._tray is not None:
                        from PyQt6.QtWidgets import QSystemTrayIcon

                        self._tray.showMessage(
                            "Fluid Cursor Update",
                            f"v{info.latest_version} is available. Open Settings -> Updates to download.",
                            QSystemTrayIcon.MessageIcon.Information,
                            4500,
                        )
                if manual:
                    if info.error:
                        self._reply("warn", info.error)
                    elif info.has_update:
                        self._reply("ok", f"Update available: v{info.latest_version} -> {info.release_url}")
                    else:
                        self._reply("ok", f"You're up to date (v{info.current_version}).")
                self._notify_settings_ui()
            elif cmd == "check_update":
                self.check_for_updates(manual=True)
                self._reply("info", "Checking GitHub for updates…")
            elif cmd == "theme":
                self.set_theme(val)
                self._reply("ok", f"theme = {val} (saved)")
            elif cmd == "preset":
                self.apply_preset(val)
                self._reply("ok", f"Applied '{val}' preset (saved).")
            elif cmd == "state":
                self.set_forced_state(val)
                self._reply("ok", f"state mode = {val} (saved)")
            elif cmd == "autostate":
                self.set_toggle("auto_state", val)
                self._reply("ok", f"autostate = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "smartcustom":
                self.set_toggle("smart_custom_cursor", val)
                self._reply("ok", f"smartcustom = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "autohide":
                self.set_auto_hide(val)
                self._reply("ok", f"autohide = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "squish":
                self.set_toggle("click_squish", val)
                self._reply("ok", f"squish = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "ripple":
                self.set_toggle("click_ripple", val)
                self._reply("ok", f"ripple = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "present":
                self.set_presentation_mode(val)
                self._reply("ok", f"presentation mode = {'ON' if val else 'OFF'} (saved)")
            elif cmd == "halorad":
                self.set_live_param("halo_radius", val, save_immediately=True)
                self._notify_settings_ui()
                self._reply("ok", f"halo radius = {self.cfg.halo_radius:g} px (saved)")
            elif cmd == "haloalpha":
                self.set_live_param("halo_opacity", val, save_immediately=True)
                self._notify_settings_ui()
                self._reply("ok", f"halo opacity = {self.cfg.halo_opacity:.2f} (saved)")
            elif cmd == "learn":
                sub = val
                if sub == "list":
                    self._reply("info", self.list_learned_signatures())
                elif sub == "clear":
                    self._reply("ok", self.clear_learned_signatures())
                else:
                    ok, msg = self.start_signature_learn(sub, reply_on_finish=True)
                    if not ok:
                        self._reply("warn", msg)
                    else:
                        self._reply("info", msg)
            elif cmd == "dpiscale":
                arg = val
                if arg in ("effective", "raw"):
                    self.set_dpi_scaling(enabled=True, mode=arg)
                    self._reply("ok", f"DPI scaling ON (mode={arg}, saved)")
                else:
                    self.set_dpi_scaling(enabled=bool(arg))
                    self._reply("ok", f"DPI scaling = {'ON' if arg else 'OFF'} (saved)")
            elif cmd == "settings":
                self.open_settings()
                self._reply("ok", "Opened Settings Window.")
            elif cmd == "web_rpc":
                op, payload, done_evt, holder = val
                holder["state"] = self._handle_web_rpc(op, payload)
                done_evt.set()
            elif cmd == "web_closed":
                self._on_settings_closed()
            elif cmd == "ignore":
                action, pat = val
                self._reply("info", self.manage_ignore(action, pat))
            elif cmd == "save":
                ok = self.save_config()
                self._reply(
                    "ok" if ok else "warn",
                    f"Config saved to {CONFIG_PATH}" if ok else "Failed to write config file.",
                )
            elif cmd == "reset":
                self.reset_config()
                self._reply("ok", "Reset to defaults (saved).")
            elif cmd == "startup":
                ok, msg = self.set_startup(val)
                self._reply("ok" if ok else "warn", msg)
            elif cmd == "uiaccess":
                msg = self.trigger_uiaccess()
                if msg:
                    self._reply("warn", msg)
            elif cmd == "pause":
                self.set_paused(True)
                self._reply("warn", "Paused (Windows cursor restored).")
            elif cmd == "resume":
                self.set_paused(False)
                self._reply("ok", "Resumed Fluid Cursor.")
            elif cmd == "toggle":
                now_paused = self.toggle_pause()
                self._reply(
                    "warn" if now_paused else "ok",
                    "Paused (Windows cursor restored)." if now_paused else "Resumed Fluid Cursor.",
                )
            elif cmd == "status":
                self._reply("status", self.get_status_dict())
            elif cmd == "states":
                self._reply("states", list_states())
            elif cmd == "quit":
                if self._save_timer.isActive():
                    self._autosave()
                if self._web_settings is not None:
                    try:
                        self._web_settings.stop()
                    except Exception:
                        pass
                if self._settings_win is not None:
                    try:
                        self._settings_win.hide()
                    except Exception:
                        pass
                if self._tray is not None:
                    self._tray.hide()
                app = QApplication.instance()
                if app is not None:
                    app.quit()

    def _fail_safe_abort(self) -> None:
        self._timer.stop()
        self._cursor_mgr.restore()
        traceback.print_exc()
        if self._tray is not None:
            self._tray.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _safe_tick(self) -> None:
        try:
            t_enter = time.perf_counter()
            now_m = time.monotonic()
            dbg = self._console_logs
            gap_ms = 0.0
            pol_ms = poll_ms = phys_ms = move_ms = 0.0
            self._dbg_last_paint_ms = 0.0
            if dbg:
                gap_ms = (now_m - self._dbg_last_tick_t) * 1000.0 if self._dbg_last_tick_t > 0.0 else 0.0
                self._dbg_last_tick_t = now_m

            if (now_m - self._last_hb_t) >= 0.25:
                self._last_hb_t = now_m
                self._heartbeat.beat(suspended=self._system_suspended or self._paused)
            self._process_commands()

            # Check single-instance "open settings" signal from a second launch
            if self._instance_guard is not None and self._instance_guard.poll_open_settings_signal():
                self.open_settings()

            self._frame_count += 1

            # Separate global Pause/Resume hotkey (Ctrl+Alt+P) — wall-clock throttled (~25 Hz)
            if (now_m - self._last_hotkey_t) >= 0.04:
                self._last_hotkey_t = now_m
                p_down = is_pause_hotkey_down()
                if p_down and not self._pause_hotkey_was_down:
                    self.toggle_pause()
                    log_event(f"Pause hotkey toggled; paused={self._paused}.")
                    if dbg:
                        self._dbg_print(f"Hotkey pause toggled -> paused={self._paused}")
                self._pause_hotkey_was_down = p_down

            if self._paused or self._system_suspended:
                return

            hwnd = int(self.winId())
            pos = QCursor.pos()

            # Battery saver & remote session check (~every 1.5s)
            if (now_m - self._last_power_t) >= 1.5:
                self._last_power_t = now_m
                new_bs = is_battery_saver_on()
                if new_bs != self._battery_saver:
                    self._battery_saver = new_bs
                    if dbg:
                        self._dbg_print(f"battery_saver -> {new_bs}")
                    if not self._in_idle_throttle:
                        self._timer.setInterval(self._active_timer_interval())
                self._remote_session = is_remote_session()

            # 2. Poll OS cursor visibility, standard state, custom HCURSOR, and exact physical coords
            t_p0 = time.perf_counter() if dbg else 0.0
            os_visible, os_state, is_custom, h_cursor = self._cursor_mgr.poll_os_cursor_ex()
            px, py = self._cursor_mgr.last_phys_pos
            if px == 0 and py == 0:
                px, py = pos.x(), pos.y()
            left_down, right_down = get_mouse_buttons()
            if dbg:
                poll_ms = (time.perf_counter() - t_p0) * 1000.0

            # 1. Native-cursor yield (higher-band OS window, taskbar occlusion, fullscreen/RDP)
            if (now_m - self._last_policy_t) >= 0.05:
                t_pol0 = time.perf_counter() if dbg else 0.0
                self._last_policy_t = now_m
                reason = ""
                if self.cfg.yield_fullscreen and (now_m - self._last_fs_t) >= 0.45:
                    self._last_fs_t = now_m
                    fs_yield = self._remote_session or is_exclusive_fullscreen()
                elif not self.cfg.yield_fullscreen:
                    fs_yield = False
                else:
                    fs_yield = self._yield_remote_or_fs
                if fs_yield:
                    reason = "remote" if self._remote_session else "fullscreen"

                obstructed = False
                if not fs_yield:
                    if is_higher_band_obstructing(hwnd, px, py):
                        obstructed = True
                        reason = "higher_band"
                    elif is_shell_flyout_foreground(hwnd):
                        obstructed = True
                        reason = "shell_flyout"
                    elif is_occluded_by_upper_window(hwnd, px, py):
                        ensure_window_topmost(hwnd)
                        if is_occluded_by_upper_window(hwnd, px, py):
                            obstructed = True
                            reason = "occluded"

                matched_rule = (
                    match_app_rule(hwnd, px, py, self.cfg.app_rules)
                    if (not fs_yield and not obstructed and self.cfg.app_rules)
                    else None
                )
                ignored = matched_rule is not None and matched_rule[1] == "ignore"
                if ignored:
                    reason = f"rule:{matched_rule[0]}"
                if matched_rule is not None and matched_rule[1] != "ignore":
                    pat, prof = matched_rule
                    if self._active_app_rule is None or self._active_app_rule["pattern"] != pat or self._active_app_rule["profile"] != prof:
                        self._active_app_rule = {"pattern": pat, "profile": prof}
                        self.physics.set_runtime_override(APP_PROFILE_OVERRIDES.get(prof))
                        if dbg:
                            self._dbg_print(f"app_rule ON: {pat} -> {prof}")
                elif self._active_app_rule is not None:
                    if dbg:
                        self._dbg_print(f"app_rule OFF: {self._active_app_rule['pattern']}")
                    self._active_app_rule = None
                    self.physics.set_runtime_override(None)
                should_yield_native = fs_yield or obstructed or ignored
                self._yield_remote_or_fs = fs_yield
                if dbg:
                    pol_ms = (time.perf_counter() - t_pol0) * 1000.0
                if should_yield_native and not self._yield_native_cursor:
                    self._yield_native_cursor = True
                    self._yield_custom_cursor = False
                    self._last_cursor_swap_t = now_m
                    self._dbg_yield_reason = reason or "native"
                    if dbg:
                        self._dbg_print(f"yield_native ON ({self._dbg_yield_reason}) -> SPI_SETCURSORS")
                    self.hide()
                    self._cursor_mgr.restore()
                    return
                elif not should_yield_native and self._yield_native_cursor and (now_m - self._last_cursor_swap_t) >= 0.16:
                    self._yield_native_cursor = False
                    self._last_cursor_swap_t = now_m
                    self._dbg_yield_reason = "-"
                    if dbg:
                        self._dbg_print("yield_native OFF -> resume custom dart")
                    if self._cursor_mgr.hide():
                        self._resume_overlay_at(pos)

            if self._yield_native_cursor:
                return

            if self._learn_session is not None:
                self._step_learn_session(os_visible, is_custom, h_cursor, left_down)

            # 2b. Check learned browser grab/grabbing bitmap signatures before smart yield
            if is_custom and self.cfg.learn_browser_grab and h_cursor:
                _, mapped_state = self._sig_matcher.classify(h_cursor)
                if mapped_state in ("grab", "grabbing"):
                    os_state = mapped_state
                    is_custom = False

            if self.cfg.auto_hide or self.cfg.yield_fullscreen:
                if not os_visible and self._os_visible:
                    self._os_visible = False
                    self._dbg_yield_reason = "os_hidden"
                    if dbg:
                        self._dbg_print("OS cursor hidden -> hide overlay")
                    self._hard_hide_overlay()
                    return
                elif os_visible and not self._os_visible:
                    self._os_visible = True
                    self._dbg_yield_reason = "-"
                    if dbg:
                        self._dbg_print("OS cursor visible -> resume")
                    if not (self.cfg.smart_custom_cursor and is_custom):
                        self._resume_overlay_at(pos)
                elif not os_visible:
                    return

            # 3. Smart custom-cursor yield
            want_custom_yield = self.cfg.smart_custom_cursor and is_custom
            if want_custom_yield and not self._yield_custom_cursor:
                self._yield_custom_cursor = True
                self._dbg_yield_reason = f"custom:0x{h_cursor:x}"
                if dbg:
                    self._dbg_print(f"yield_custom ON ({self._dbg_yield_reason})")
                self._hard_hide_overlay()
                return
            elif not want_custom_yield and self._yield_custom_cursor:
                self._yield_custom_cursor = False
                self._dbg_yield_reason = "-"
                if dbg:
                    self._dbg_print("yield_custom OFF -> resume")
                self._resume_overlay_at(pos)

            if self._yield_custom_cursor:
                return

            # 4. Monitor DPI check (cheap HMONITOR check when moved or every ~0.25s)
            moved_since = pos != self.physics.last_pos
            if moved_since or (self._frame_count % 20 == 0):
                self._refresh_monitor_dpi(pos, phys_pos=(px, py))

            # 5. Keep overlay topmost across focus changes (gentle wall-clock check)
            fg = get_foreground_hwnd()
            if fg != self._last_fg_hwnd:
                self._last_fg_hwnd = fg
                self._last_topmost_t = now_m
                ensure_window_topmost(hwnd)
            elif (now_m - self._last_topmost_t) >= 1.5:
                self._last_topmost_t = now_m
                ensure_window_topmost(hwnd)

            t_ph0 = time.perf_counter() if dbg else 0.0
            moved, needs_repaint = self.physics.step(
                pos, os_state, left_down, right_down
            )
            if dbg:
                phys_ms = (time.perf_counter() - t_ph0) * 1000.0
            if self.physics.consume_dpi_settled():
                self._apply_theme_and_scale()
            if moved:
                t_m0 = time.perf_counter() if dbg else 0.0
                self._move_centered(pos)
                if dbg:
                    move_ms = (time.perf_counter() - t_m0) * 1000.0
            if needs_repaint:
                self.repaint()

            # Adaptive idle throttle (16 ms when idle, instant wake on move/anim)
            if moved or needs_repaint or self._learn_session is not None:
                self._idle_ticks = 0
                if self._in_idle_throttle:
                    self._in_idle_throttle = False
                    self._timer.setInterval(self._active_timer_interval())
            else:
                self._idle_ticks += 1
                if (
                    not self._in_idle_throttle
                    and self._idle_ticks >= 45
                    and self._timer.interval() < 16
                ):
                    self._in_idle_throttle = True
                    self._timer.setInterval(16)

            if dbg:
                total_ms = (time.perf_counter() - t_enter) * 1000.0
                paint_ms = self._dbg_last_paint_ms
                self._dbg_ticks += 1
                self._dbg_tick_sum += total_ms
                if total_ms > self._dbg_tick_max:
                    self._dbg_tick_max = total_ms
                if needs_repaint:
                    self._dbg_paints += 1
                    self._dbg_paint_sum += paint_ms
                    if paint_ms > self._dbg_paint_max:
                        self._dbg_paint_max = paint_ms
                if total_ms >= 6.5 or (not self._in_idle_throttle and gap_ms >= 18.0):
                    self._dbg_print(
                        f"[SPIKE] tick={total_ms:.2f}ms (pol={pol_ms:.2f} poll={poll_ms:.2f} "
                        f"phys={phys_ms:.2f} move={move_ms:.2f} paint={paint_ms:.2f}) "
                        f"gap={gap_ms:.1f}ms st={self.physics.active_state} morph={self.physics.blob_morph:.2f}"
                    )
                if (now_m - self._dbg_last_report_t) >= 1.0:
                    dt_rep = max(1e-3, now_m - self._dbg_last_report_t)
                    self._dbg_last_report_t = now_m
                    fps = self._dbg_ticks / dt_rep
                    avg_t = self._dbg_tick_sum / max(1, self._dbg_ticks)
                    avg_p = self._dbg_paint_sum / max(1, self._dbg_paints)
                    self._dbg_print(
                        f"fps={fps:5.1f}  tick={avg_t:.2f}ms (max={self._dbg_tick_max:.2f})  "
                        f"paint={avg_p:.2f}ms (max={self._dbg_paint_max:.2f})  paints={self._dbg_paints:3d}  "
                        f"st={self.physics.active_state:11s}  morph={self.physics.blob_morph:.2f}  "
                        f"dpi={self._current_dpi_x}  yield={self._dbg_yield_reason}"
                    )
                    self._dbg_ticks = 0
                    self._dbg_paints = 0
                    self._dbg_tick_sum = 0.0
                    self._dbg_tick_max = 0.0
                    self._dbg_paint_sum = 0.0
                    self._dbg_paint_max = 0.0
        except Exception:
            self._fail_safe_abort()

    def _get_static_sprite(self, s: float) -> QImage:
        phys = self.physics
        st = phys.active_state
        op = self.cfg.cursor_opacity
        dpr = max(1.0, float(self.devicePixelRatioF()))
        key = (
            st,
            round(s, 3),
            round(dpr, 2),
            self.cfg.theme,
            self._base_fill_rgba,
            self._base_outline_rgba,
            self._base_shadow_rgba,
            round(op, 3),
        )
        if key == self._cached_sprite_key and self._cached_sprite is not None:
            return self._cached_sprite

        half = max(36, int(math.ceil(34.0 * s)) + 8)
        self._cached_sprite_half = half
        size = half * 2
        px_size = int(math.ceil(size * dpr))
        img = QImage(px_size, px_size, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)

        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(half, half)
        if op < 0.999:
            p.setOpacity(op)

        bx, by = phys._base_x, phys._base_y
        path = closed_catmull_rom_path_xy(bx, by)
        sh_dx, sh_dy = 0.55 * s, 1.2 * s
        p.translate(sh_dx, sh_dy)
        p.setPen(self._shadow_pen)
        p.setBrush(self._shadow_brush)
        p.drawPath(path)
        p.translate(-sh_dx, -sh_dy)

        self._outline_color.setAlpha(self._base_outline_rgba[3])
        self._outline_pen.setColor(self._outline_color)
        p.setPen(self._outline_pen)
        p.setBrush(self._fill_color)
        p.drawPath(path)
        p.end()

        self._cached_sprite_key = key
        self._cached_sprite = img
        return img

    def paintEvent(self, event) -> None:
        t_paint0 = time.perf_counter() if self._console_logs else 0.0
        try:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.translate(self.CANVAS_HALF, self.CANVAS_HALF)

            s = self._effective_scale()
            phys = self.physics

            # 1. Soft Presentation Mode radial halo (pre-cached QRadialGradient, no save/restore)
            if phys.halo_fade > 0.01 and self._halo_brush is not None and self._halo_radius_px > 1.0:
                painter.setOpacity(phys.halo_fade)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(self._halo_brush)
                painter.drawEllipse(
                    QPointF(0.0, 0.0), self._halo_radius_px, self._halo_radius_px
                )
                painter.setOpacity(1.0)

            # 2. Expanding glassy left/right click ripples (ease-out + tapering stroke)
            if phys.ripples:
                pres = self.cfg.presentation_mode
                max_r = float(self.CANVAS_HALF - 6)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for r in phys.ripples:
                    prog = r.progress
                    eased = 1.0 - (1.0 - prog) ** 2.7
                    base_r = (5.0 + 22.0 * eased) if pres else (4.0 + 19.0 * eased)
                    radius = base_r * s if base_r * s < max_r else max_r
                    cr, cg, cb, ca = r.color_rgba
                    alpha = int(ca * (1.0 - prog))
                    if alpha > 2:
                        luma = 0.299 * cr + 0.587 * cg + 0.114 * cb
                        if luma > 165.0:
                            edge_r = min(float(self.CANVAS_HALF - 4), radius + 1.05 * min(s, 1.5))
                            self._ripple_edge_pen.setColor(
                                QColor(12, 14, 20, int(alpha * 0.45))
                            )
                            painter.setPen(self._ripple_edge_pen)
                            painter.drawEllipse(QPointF(0.0, 0.0), edge_r, edge_r)

                        w_px = ((2.6 - 1.5 * prog) if pres else (2.2 - 1.2 * prog)) * s
                        self._ripple_pen.setWidthF(max(1.0, w_px))
                        self._ripple_pen.setColor(QColor(cr, cg, cb, alpha))
                        painter.setPen(self._ripple_pen)
                        painter.drawEllipse(QPointF(0.0, 0.0), radius, radius)

            # Fast cached sprite blit when shape is settled (still rasterized from exact 64-pt Catmull-Rom!)
            is_static = (
                phys._state_settled
                and phys.blob_morph <= 0.0005
                and phys.blur_amt <= 0.01
                and abs(phys.squish_scale - 1.0) < 1e-4
                and abs(phys.dpi_factor - phys._cache_dpi_factor) < 1e-4
            )
            use_opacity = self.cfg.cursor_opacity < 0.999
            if is_static:
                sprite = self._get_static_sprite(s)
                half = self._cached_sprite_half
                painter.drawImage(-half, -half, sprite)
                if use_opacity:
                    painter.setOpacity(self.cfg.cursor_opacity)
            else:
                ox, oy, ldx, ldy = phys.compute_render_xy()
                path = closed_catmull_rom_path_xy(ox, oy)
                if use_opacity:
                    painter.setOpacity(self.cfg.cursor_opacity)

                blur_amt = phys.blur_amt
                reduce_fx = self.cfg.respect_windows_a11y and not self._a11y_animations
                if blur_amt > 0.04 and not reduce_fx:
                    blur_reach = min(24.0, (11.5 * blur_amt) * s)
                    steps = 2 if self._battery_saver else 3
                    intensity = 1.0 if blur_amt > 1.0 else blur_amt
                    bo_col = self._blur_outline_color
                    bf_col = self._blur_fill_color
                    bo_pen = self._blur_outline_pen

                    # Curved shutter blur hugs the trailing spine nodes instead of a straight ray
                    ref_x = ldx[3]
                    ref_y = ldy[3]
                    ref_len = math.hypot(ref_x, ref_y)
                    if ref_len > 1.5:
                        fb_bx, fb_by = ref_x / ref_len, ref_y / ref_len
                    else:
                        fb_bx, fb_by = -phys.dir_x, -phys.dir_y

                    for step_i in range(steps, 0, -1):
                        frac = step_i / steps
                        alpha = int(round(68.0 * intensity * ((1.0 - frac * 0.72) ** 1.45)))
                        if alpha <= 2:
                            continue
                        ni = min(len(ldx) - 1, step_i * 2 - 1)
                        nx_, ny_ = ldx[ni], ldy[ni]
                        nl = math.hypot(nx_, ny_)
                        if nl > 1.5:
                            dx_g = (nx_ / nl) * blur_reach * frac
                            dy_g = (ny_ / nl) * blur_reach * frac
                        else:
                            dx_g = fb_bx * blur_reach * frac
                            dy_g = fb_by * blur_reach * frac

                        bo_col.setAlpha(alpha)
                        bf_col.setAlpha(alpha)
                        painter.translate(dx_g, dy_g)
                        if step_i == 1:
                            bo_pen.setColor(bo_col)
                            painter.setPen(bo_pen)
                        else:
                            # Soft optical fill-only on distant shutter ghosts (smoother + skips extra QStroker passes)
                            painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(bf_col)
                        painter.drawPath(path)
                        painter.translate(-dx_g, -dy_g)

                sh_dx, sh_dy = 0.55 * s, 1.2 * s
                painter.translate(sh_dx, sh_dy)
                painter.setPen(self._shadow_pen)
                painter.setBrush(self._shadow_brush)
                painter.drawPath(path)
                painter.translate(-sh_dx, -sh_dy)

                or_, og, ob, oa = self._base_outline_rgba
                main_oa = max(180, oa - int(min(32.0, blur_amt * 18.0)))
                if self._outline_color.alpha() != main_oa:
                    self._outline_color.setAlpha(main_oa)
                    self._outline_pen.setColor(self._outline_color)
                painter.setPen(self._outline_pen)
                painter.setBrush(self._fill_color)
                painter.drawPath(path)

            # 5. Crisp rotating spinner overlay for 'wait' and 'progress' states
            st = phys.active_state
            if st in ("wait", "progress") and phys.blob_morph < 0.75:
                fade = max(0.0, 1.0 - phys.blob_morph * 1.4)
                t = time.perf_counter()
                start_deg = -(t * 360.0) % 360.0
                span_deg = -(90.0 + 95.0 * (0.5 + 0.5 * math.sin(t * 3.8)))

                if st == "wait":
                    cx, cy = 0.0, 0.0
                    rad = 4.6 * s * phys.squish_scale
                    arc_w = 2.1 * s
                else:
                    cx, cy = 12.2 * s, 14.8 * s
                    badge_r = 5.1 * s
                    rad = 2.75 * s
                    arc_w = 1.65 * s
                    self._spinner_track_color.setAlpha(int(245 * fade))
                    self._spinner_track_pen.setWidthF(1.5 * s)
                    self._spinner_track_pen.setColor(self._spinner_track_color)
                    self._spinner_badge_fill.setAlpha(int(255 * fade))
                    painter.setPen(self._spinner_track_pen)
                    painter.setBrush(self._spinner_badge_fill)
                    painter.drawEllipse(QPointF(cx, cy), badge_r, badge_r)

                rect = QRectF(cx - rad, cy - rad, rad * 2.0, rad * 2.0)
                self._spinner_track_color.setAlpha(int(55 * fade))
                self._spinner_track_pen.setWidthF(arc_w * 0.85)
                self._spinner_track_pen.setColor(self._spinner_track_color)
                painter.setPen(self._spinner_track_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(rect)

                self._spinner_arc_color.setAlpha(int(255 * fade))
                self._spinner_arc_pen.setWidthF(arc_w)
                self._spinner_arc_pen.setColor(self._spinner_arc_color)
                painter.setPen(self._spinner_arc_pen)
                painter.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

            if use_opacity:
                painter.setOpacity(1.0)
            if self._console_logs:
                self._dbg_last_paint_ms = (time.perf_counter() - t_paint0) * 1000.0

        except Exception:
            self._fail_safe_abort()
