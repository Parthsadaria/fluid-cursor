from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .config import THEMES
from .geometry import closed_catmull_rom_path
from .startup import get_startup_status
from .states import build_state_cache, list_states
from .uiaccess import has_uiaccess
from .win32_safety import ZBID_UIACCESS, get_window_band


def _build_tray_icon(paused: bool = False) -> QIcon:
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    pts = build_state_cache(2.15)["arrow"]
    min_x = min(p.x() for p in pts)
    max_x = max(p.x() for p in pts)
    min_y = min(p.y() for p in pts)
    max_y = max(p.y() for p in pts)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5

    painter.translate(size * 0.5 - cx, size * 0.5 - cy)
    path = closed_catmull_rom_path(pts)

    if paused:
        outline = QColor(170, 175, 190, 220)
        fill = QColor(65, 68, 78, 220)
    else:
        outline = QColor(255, 255, 255, 255)
        fill = QColor(14, 14, 18, 255)

    painter.setPen(
        QPen(
            outline,
            5.0,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(fill)
    painter.drawPath(path)

    if paused:
        painter.resetTransform()
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2.0))
        painter.setBrush(QColor(245, 175, 50, 255))
        painter.drawEllipse(size - 22, size - 22, 16, 16)

    painter.end()
    return QIcon(pix)


class FluidCursorTray(QSystemTrayIcon):
    def __init__(self, overlay) -> None:
        super().__init__(overlay)
        self.overlay = overlay
        self._icon_active = _build_tray_icon(paused=False)
        self._icon_paused = _build_tray_icon(paused=True)

        self.setIcon(self._icon_active)
        self.setToolTip("Fluid Cursor (Active) — Click to Pause/Resume")

        self._menu = QMenu()
        self._actions: list[QAction] = []
        self._theme_actions: dict[str, QAction] = {}
        self._state_actions: dict[str, QAction] = {}

        self._build_menu()
        self.setContextMenu(self._menu)

        self._menu.aboutToShow.connect(self._sync_menu_state)
        self.activated.connect(self._on_activated)

    def _add_action(self, menu: QMenu, text: str, checkable: bool = False) -> QAction:
        act = QAction(text, menu)
        act.setCheckable(checkable)
        menu.addAction(act)
        self._actions.append(act)
        return act

    def _build_menu(self) -> None:
        m = self._menu

        self._status_act = self._add_action(m, "Fluid Cursor: Active")
        self._status_act.setEnabled(False)

        self._pause_act = self._add_action(m, "Pause Fluid Cursor (Ctrl+Alt+P)")
        self._pause_act.triggered.connect(self._on_toggle_pause)

        self._settings_act = self._add_action(m, "Open Settings…")
        self._settings_act.triggered.connect(self.overlay.open_settings)
        m.addSeparator()

        self._theme_menu = m.addMenu("Theme")
        self._theme_group = QActionGroup(self._theme_menu)
        self._theme_group.setExclusive(True)
        for name in [*THEMES, "custom"]:
            label = "Custom Colors…" if name == "custom" else name.capitalize()
            act = self._add_action(self._theme_menu, label, checkable=True)
            self._theme_group.addAction(act)
            if name == "custom":
                act.triggered.connect(lambda _chk: (self.overlay.seed_custom_from_current(), self.overlay.open_settings_tab(0)))
            else:
                act.triggered.connect(lambda _chk, n=name: self.overlay.set_theme(n))
            self._theme_actions[name] = act

        self._state_menu = m.addMenu("Cursor State")
        self._state_group = QActionGroup(self._state_menu)
        self._state_group.setExclusive(True)
        for name in ["auto", *list_states()]:
            label = "Auto (Follow Windows)" if name == "auto" else name
            act = self._add_action(self._state_menu, label, checkable=True)
            self._state_group.addAction(act)
            act.triggered.connect(lambda _chk, n=name: self.overlay.set_forced_state(n))
            self._state_actions[name] = act

        self._preset_menu = m.addMenu("Feel Preset")
        p_snappy = self._add_action(self._preset_menu, "Snappy (Default)")
        p_snappy.triggered.connect(lambda: self.overlay.apply_preset("snappy"))
        p_liquid = self._add_action(self._preset_menu, "Liquid & Stretchy")
        p_liquid.triggered.connect(lambda: self.overlay.apply_preset("liquid"))
        p_subtle = self._add_action(self._preset_menu, "Subtle & Minimal")
        p_subtle.triggered.connect(lambda: self.overlay.apply_preset("subtle"))

        self._present_act = self._add_action(
            m, "Presentation Mode", checkable=True
        )
        self._present_act.toggled.connect(self.overlay.set_presentation_mode)

        self._feat_menu = m.addMenu("Smart Features")
        self._smart_custom_act = self._add_action(
            self._feat_menu, "Yield to Custom Website/App Cursors", checkable=True
        )
        self._smart_custom_act.toggled.connect(
            lambda v: self.overlay.set_toggle("smart_custom_cursor", v)
        )
        self._autostate_act = self._add_action(
            self._feat_menu, "Auto-Detect Pointer / Text / Grab", checkable=True
        )
        self._autostate_act.toggled.connect(
            lambda v: self.overlay.set_toggle("auto_state", v)
        )
        self._squish_act = self._add_action(
            self._feat_menu, "Click Squish Physics", checkable=True
        )
        self._squish_act.toggled.connect(
            lambda v: self.overlay.set_toggle("click_squish", v)
        )
        self._ripple_act = self._add_action(
            self._feat_menu, "Click Ripple Ring", checkable=True
        )
        self._ripple_act.toggled.connect(
            lambda v: self.overlay.set_toggle("click_ripple", v)
        )
        self._autohide_act = self._add_action(
            self._feat_menu, "Auto-Hide on Fullscreen Video", checkable=True
        )
        self._autohide_act.toggled.connect(
            lambda v: self.overlay.set_toggle("auto_hide", v)
        )

        m.addSeparator()

        self._uiaccess_act = self._add_action(
            m, "Above Alt+Tab (UIAccess)", checkable=True
        )
        self._uiaccess_act.triggered.connect(self._on_uiaccess)

        self._startup_act = self._add_action(
            m, "Run on Windows Startup", checkable=True
        )
        self._startup_act.triggered.connect(self._on_startup_toggle)

        m.addSeparator()

        self._update_act = self._add_action(m, "Check for Updates…")
        self._update_act.triggered.connect(self._on_check_updates)

        reset_act = self._add_action(m, "Reset Defaults")
        reset_act.triggered.connect(self.overlay.reset_config)

        quit_act = self._add_action(m, "Quit && Restore Cursor")
        quit_act.triggered.connect(self._on_quit)

    def refresh_icon(self) -> None:
        if self.overlay.is_paused:
            self.setIcon(self._icon_paused)
            self.setToolTip("Fluid Cursor (Paused) — Click to Resume")
        else:
            self.setIcon(self._icon_active)
            self.setToolTip("Fluid Cursor (Active) — Click to Pause")

    def _sync_menu_state(self) -> None:
        cfg = self.overlay.cfg
        paused = self.overlay.is_paused

        self._status_act.setText(
            f"Status: {'Paused' if paused else 'Active'} ({self.overlay.physics.active_state})"
        )
        self._pause_act.setText(
            "Resume Fluid Cursor (Ctrl+Alt+P)" if paused else "Pause Fluid Cursor (Ctrl+Alt+P)"
        )

        for name, act in self._theme_actions.items():
            act.setChecked(cfg.theme == name)
        for name, act in self._state_actions.items():
            act.setChecked(cfg.forced_state == name)

        for act, val in (
            (self._present_act, cfg.presentation_mode),
            (self._smart_custom_act, cfg.smart_custom_cursor),
            (self._autostate_act, cfg.auto_state),
            (self._squish_act, cfg.click_squish),
            (self._ripple_act, cfg.click_ripple),
            (self._autohide_act, cfg.auto_hide),
        ):
            act.blockSignals(True)
            act.setChecked(val)
            act.blockSignals(False)

        band = get_window_band(int(self.overlay.winId()))
        in_uiaccess = has_uiaccess() and band == ZBID_UIACCESS
        self._uiaccess_act.blockSignals(True)
        self._uiaccess_act.setChecked(in_uiaccess)
        self._uiaccess_act.setEnabled(not in_uiaccess)
        self._uiaccess_act.setText(
            "Above Alt+Tab (UIAccess Active)"
            if in_uiaccess
            else "Enable Above Alt+Tab (Admin)"
        )
        self._uiaccess_act.blockSignals(False)

        startup_on = get_startup_status().startswith("ON")
        self._startup_act.blockSignals(True)
        self._startup_act.setChecked(startup_on)
        self._startup_act.blockSignals(False)

        upd = self.overlay.get_update_info()
        if upd is not None and upd.has_update:
            self._update_act.setText(f"Update Ready: v{upd.latest_version}…")
        else:
            self._update_act.setText("Check for Updates…")

        self.refresh_icon()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._on_toggle_pause()

    def _on_toggle_pause(self) -> None:
        self.overlay.toggle_pause()
        self.refresh_icon()

    def _on_uiaccess(self) -> None:
        msg = self.overlay.trigger_uiaccess()
        if msg:
            self.showMessage(
                "Fluid Cursor", msg, QSystemTrayIcon.MessageIcon.Information, 2500
            )

    def _on_startup_toggle(self, checked: bool) -> None:
        _ok, msg = self.overlay.set_startup("on" if checked else "off")
        self.showMessage(
            "Fluid Cursor Startup", msg, QSystemTrayIcon.MessageIcon.Information, 3200
        )

    def _on_check_updates(self) -> None:
        self.overlay.open_settings_tab(4)
        self.overlay.check_for_updates(manual=True)

    def _on_quit(self) -> None:
        self.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()
