import ctypes
from ctypes import wintypes
import math
import sys
import time

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QColorDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .config import THEMES
from .geometry import closed_catmull_rom_path, lerp_pt
from .startup import get_startup_status
from .states import build_state_cache, list_states
from .uiaccess import has_uiaccess
from .win32_safety import ZBID_UIACCESS, get_window_band

# Human-friendly labels for cursor states
STATE_LABELS: dict[str, str] = {
    "auto": "Auto",
    "arrow": "Arrow",
    "pointer": "Link Hand",
    "grab": "Open Hand",
    "grabbing": "Dragging",
    "text": "Text Beam",
    "crosshair": "Crosshair",
    "not_allowed": "Blocked",
    "resize_h": "Resize ↔",
    "resize_v": "Resize ↕",
    "resize_nwse": "Resize ↘",
    "resize_nesw": "Resize ↙",
    "wait": "Loading",
    "progress": "Working",
}


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint32),
        ("AnimationId", ctypes.c_int),
    ]


class _WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.POINTER(_ACCENT_POLICY)),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _enable_acrylic_blur(hwnd: int, width: int, height: int, dpr: float = 1.0) -> None:
    """Applies real Windows 10/11 Acrylic background blur + native rounded corners."""
    if not hwnd:
        return
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark)
        )

        win_build = sys.getwindowsversion().build
        if win_build >= 22000:
            # Windows 11 native anti-aliased rounded corners + drop shadow
            corner = ctypes.c_int(2)  # DWMWCP_ROUND
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), 33, ctypes.byref(corner), ctypes.sizeof(corner)
            )
        else:
            # Windows 10 rounded clip region
            gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
            pw = max(1, int(round(width * dpr)))
            ph = max(1, int(round(height * dpr)))
            pr = max(8, int(round(16 * dpr)))
            rgn = gdi32.CreateRoundRectRgn(0, 0, pw + 1, ph + 1, pr, pr)
            if rgn:
                user32.SetWindowRgn(wintypes.HWND(hwnd), rgn, True)

        # ABGR tint: ~52% translucent deep slate (#101218) so desktop blurs cleanly through
        set_comp = getattr(user32, "SetWindowCompositionAttribute", None)
        if set_comp is not None:
            policy = _ACCENT_POLICY(4, 2, 0x85181210, 0)
            data = _WINDOWCOMPOSITIONATTRIBDATA(
                19, ctypes.pointer(policy), ctypes.sizeof(policy)
            )
            set_comp(wintypes.HWND(hwnd), ctypes.byref(data))
    except Exception:
        pass


def _accent_for_theme(theme_name: str) -> QColor:
    if theme_name == "accent":
        return QColor(59, 130, 246)
    return QColor(56, 148, 255)


class AnimatedToggle(QAbstractButton):
    """Smooth animated pill toggle switch with sliding thumb."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(42, 24)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._accent = QColor(56, 148, 255)
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._on_toggled)

    @pyqtProperty(float)
    def thumbPos(self) -> float:
        return self._pos

    @thumbPos.setter
    def thumbPos(self, value: float) -> None:
        self._pos = value
        self.update()

    def set_accent(self, color: QColor) -> None:
        self._accent = color
        self.update()

    def setCheckedImmediate(self, checked: bool) -> None:
        self._anim.stop()
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = self._pos

        off_c = QColor(255, 255, 255, 34)
        on_c = self._accent
        bg = QColor(
            int(off_c.red() + (on_c.red() - off_c.red()) * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue() + (on_c.blue() - off_c.blue()) * t),
            int(46 + 190 * t),
        )
        p.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, 41.0, 23.0), 11.5, 11.5)

        thumb_x = 3.5 + t * 18.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 250))
        p.drawEllipse(QRectF(thumb_x, 3.5, 17.0, 17.0))


class AppDartIcon(QWidget):
    """Renders the rounded dart silhouette dynamically for the window header."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(24, 24)
        pts = build_state_cache(0.92)["arrow"]
        min_x = min(pt.x() for pt in pts)
        max_x = max(pt.x() for pt in pts)
        min_y = min(pt.y() for pt in pts)
        max_y = max(pt.y() for pt in pts)
        self._cx = (min_x + max_x) * 0.5
        self._cy = (min_y + max_y) * 0.5
        self._path = closed_catmull_rom_path(pts)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(self.width() * 0.5 - self._cx, self.height() * 0.5 - self._cy)
        p.setPen(
            QPen(
                QColor(255, 255, 255, 240),
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(QColor(16, 18, 24, 255))
        p.drawPath(self._path)


class ThemeCard(QWidget):
    """Dynamic cursor theme card drawn with split dark/light swatch + Catmull-Rom dart."""

    def __init__(self, theme_name: str, on_select, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme_name = theme_name
        self._on_select = on_select
        self._active = False
        self._hovered = False
        self.setFixedHeight(78)
        self.setMinimumWidth(94)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        pts = build_state_cache(1.18)["arrow"]
        min_x = min(pt.x() for pt in pts)
        max_x = max(pt.x() for pt in pts)
        min_y = min(pt.y() for pt in pts)
        max_y = max(pt.y() for pt in pts)
        self._cx = (min_x + max_x) * 0.5
        self._cy = (min_y + max_y) * 0.5
        self._path = closed_catmull_rom_path(pts)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def enterEvent(self, _event) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hovered = False
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_select(self.theme_name)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        palette = THEMES[self.theme_name]
        accent = _accent_for_theme(self.theme_name)

        card_rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        if self._active:
            p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 42))
            p.setPen(QPen(accent, 1.8))
        elif self._hovered:
            p.setBrush(QColor(255, 255, 255, 24))
            p.setPen(QPen(QColor(255, 255, 255, 65), 1.0))
        else:
            p.setBrush(QColor(255, 255, 255, 12))
            p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.drawRoundedRect(card_rect, 11.0, 11.0)

        sw_rect = QRectF(7.0, 7.0, w - 14.0, h - 29.0)
        clip = QPainterPath()
        clip.addRoundedRect(sw_rect, 7.0, 7.0)
        p.save()
        p.setClipPath(clip)
        p.fillRect(
            QRectF(sw_rect.left(), sw_rect.top(), sw_rect.width() * 0.52, sw_rect.height()),
            QColor(18, 20, 27),
        )
        p.fillRect(
            QRectF(
                sw_rect.left() + sw_rect.width() * 0.52,
                sw_rect.top(),
                sw_rect.width() * 0.48,
                sw_rect.height(),
            ),
            QColor(232, 236, 245),
        )

        p.translate(sw_rect.center().x() - self._cx, sw_rect.center().y() - self._cy)
        p.save()
        p.translate(0.7, 1.3)
        p.setPen(
            QPen(
                QColor(*palette["shadow"]),
                2.6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(
            QColor(
                palette["shadow"][0],
                palette["shadow"][1],
                palette["shadow"][2],
                int(palette["shadow"][3] * 0.7),
            )
        )
        p.drawPath(self._path)
        p.restore()

        p.setPen(
            QPen(
                QColor(*palette["outline"]),
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(QColor(*palette["fill"]))
        p.drawPath(self._path)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(sw_rect, 7.0, 7.0)

        p.setPen(QColor(250, 252, 255) if self._active else QColor(200, 208, 222))
        font = p.font()
        font.setPointSize(9)
        font.setWeight(600 if self._active else 500)
        p.setFont(font)
        p.drawText(
            QRectF(4.0, h - 21.0, w - 8.0, 17.0),
            Qt.AlignmentFlag.AlignCenter,
            self.theme_name.capitalize(),
        )


class MorphPreviewWidget(QWidget):
    """Live morphing cursor preview canvas with click bounce, rings, and spotlight."""

    def __init__(self, overlay, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._overlay = overlay
        self.setFixedHeight(106)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._scale = 1.6
        self._cache = build_state_cache(self._scale)
        self._target_state = "arrow"
        self._cur_pts = [QPointF(p) for p in self._cache["arrow"]]
        self._squish = 1.0
        self._squish_vel = 0.0
        self._ripples: list[tuple[float, tuple[int, int, int, int]]] = []
        self._last_t = time.perf_counter()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def stop(self) -> None:
        self._timer.stop()

    def set_preview_state(self, state_name: str) -> None:
        if state_name == "auto":
            state_name = "arrow"
        if state_name in self._cache:
            self._target_state = state_name

    def trigger_demo_ripple(self, button: str = "left") -> None:
        cfg = self._overlay.cfg
        rgba = cfg.left_ripple_rgba if button == "left" else cfg.right_ripple_rgba
        if len(self._ripples) >= 4:
            self._ripples.pop(0)
        self._ripples.append((0.0, (rgba[0], rgba[1], rgba[2], rgba[3])))
        self._squish_vel = -2.4

    def mousePressEvent(self, event) -> None:
        btn = "right" if event.button() == Qt.MouseButton.RightButton else "left"
        self.trigger_demo_ripple(btn)

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = max(0.002, min(0.05, now - self._last_t))
        self._last_t = now

        tgt = self._cache.get(self._target_state, self._cache["arrow"])
        alpha = 1.0 - math.exp(-dt / 0.036)
        for i in range(len(self._cur_pts)):
            self._cur_pts[i] = lerp_pt(self._cur_pts[i], tgt[i], alpha)

        acc = (1.0 - self._squish) * 420.0 - self._squish_vel * 24.0
        self._squish_vel += acc * dt
        self._squish += self._squish_vel * dt

        if self._ripples:
            self._ripples = [
                (p + dt / 0.28, c) for p, c in self._ripples if p + dt / 0.28 < 1.0
            ]

        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        cfg = self._overlay.cfg
        palette = THEMES.get(cfg.theme, THEMES["dark"])

        bg_grad = QLinearGradient(0, 0, w, h)
        bg_grad.setColorAt(0.0, QColor(14, 17, 24, 140))
        bg_grad.setColorAt(1.0, QColor(28, 33, 46, 140))
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(bg_grad)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 10.0, 10.0)

        min_x = min(pt.x() for pt in self._cur_pts)
        max_x = max(pt.x() for pt in self._cur_pts)
        min_y = min(pt.y() for pt in self._cur_pts)
        max_y = max(pt.y() for pt in self._cur_pts)
        cx = (min_x + max_x) * 0.5
        cy = (min_y + max_y) * 0.5

        p.save()
        p.translate(w * 0.5 - cx, h * 0.5 - cy)

        if cfg.presentation_mode:
            halo_r = min(46.0, cfg.halo_radius * 1.15)
            hc = cfg.halo_color_rgba
            eff_a = (hc[3] / 255.0) * cfg.halo_opacity
            grad = QRadialGradient(cx, cy, max(1.0, halo_r))
            grad.setColorAt(0.0, QColor(hc[0], hc[1], hc[2], int(255 * eff_a)))
            grad.setColorAt(0.6, QColor(hc[0], hc[1], hc[2], int(120 * eff_a)))
            grad.setColorAt(1.0, QColor(hc[0], hc[1], hc[2], 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(grad))
            p.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        for prog, (cr, cg, cb, ca) in self._ripples:
            eased = 1.0 - (1.0 - prog) ** 2.2
            rad = 8.0 + 34.0 * eased
            a = int(ca * (1.0 - prog))
            if a > 2:
                if 0.299 * cr + 0.587 * cg + 0.114 * cb > 165.0:
                    p.setPen(QPen(QColor(12, 14, 20, int(a * 0.45)), 1.3))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawEllipse(QPointF(0.0, 0.0), rad + 1.2, rad + 1.2)
                p.setPen(QPen(QColor(cr, cg, cb, a), 2.2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(0.0, 0.0), rad, rad)

        pts = (
            [
                QPointF(pt.x() * self._squish, pt.y() * self._squish)
                for pt in self._cur_pts
            ]
            if abs(self._squish - 1.0) > 1e-3
            else self._cur_pts
        )
        path = closed_catmull_rom_path(pts)

        p.save()
        p.translate(0.9, 1.8)
        p.setPen(
            QPen(
                QColor(*palette["shadow"]),
                3.5,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(
            QColor(
                palette["shadow"][0],
                palette["shadow"][1],
                palette["shadow"][2],
                int(palette["shadow"][3] * 0.7),
            )
        )
        p.drawPath(path)
        p.restore()

        or_, og, ob, oa = palette["outline"]
        p.setPen(
            QPen(
                QColor(or_, og, ob, oa),
                2.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.setBrush(QColor(*palette["fill"]))
        p.drawPath(path)

        if self._target_state in ("wait", "progress"):
            t = time.perf_counter()
            start_deg = -(t * 360.0) % 360.0
            span_deg = -(90.0 + 95.0 * (0.5 + 0.5 * math.sin(t * 3.6)))
            s = self._scale
            if self._target_state == "wait":
                sx, sy, rad, arc_w = 0.0, 0.0, 4.6 * s * self._squish, 2.1 * s
            else:
                sx, sy, rad, arc_w = 12.2 * s, 14.8 * s, 2.75 * s, 1.65 * s
                p.setPen(QPen(QColor(or_, og, ob, 245), 1.5 * s))
                p.setBrush(QColor(*palette["fill"]))
                p.drawEllipse(QPointF(sx, sy), 5.1 * s, 5.1 * s)
            rect = QRectF(sx - rad, sy - rad, rad * 2.0, rad * 2.0)
            p.setPen(
                QPen(
                    QColor(or_, og, ob, 55),
                    arc_w * 0.85,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(rect)
            p.setPen(
                QPen(
                    QColor(or_, og, ob, 255),
                    arc_w,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                )
            )
            p.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

        p.restore()

        p.setPen(QColor(175, 185, 205, 195))
        font = p.font()
        font.setPointSize(8)
        p.setFont(font)
        p.drawText(
            QRectF(10.0, h - 20.0, w - 20.0, 16.0),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            "Click here to test left / right click effects",
        )


class ColorSwatchButton(QPushButton):
    """Compact rounded color indicator chip opening a QColorDialog."""

    def __init__(
        self, rgba: list[int], title: str, on_pick, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._rgba = list(rgba)
        self._title = title
        self._on_pick = on_pick
        self.setFixedSize(58, 26)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._open_picker)

    def set_rgba(self, rgba: list[int]) -> None:
        self._rgba = list(rgba)
        self.update()

    def _open_picker(self) -> None:
        init_c = QColor(*self._rgba)
        chosen = QColorDialog.getColor(
            init_c,
            self.window(),
            self._title,
            QColorDialog.ColorDialogOption.ShowAlphaChannel,
        )
        if chosen.isValid():
            new_rgba = [chosen.red(), chosen.green(), chosen.blue(), chosen.alpha()]
            self.set_rgba(new_rgba)
            self._on_pick(new_rgba)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(QColor(255, 255, 255, 55), 1.0))
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawRoundedRect(
            QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0), 8.0, 8.0
        )

        p.setPen(QPen(QColor(255, 255, 255, 95), 1.0))
        p.setBrush(QColor(*self._rgba))
        p.drawRoundedRect(
            QRectF(4.0, 4.0, self.width() - 8.0, self.height() - 8.0), 5.0, 5.0
        )


class SettingsWindow(QWidget):
    """On-demand frosted Acrylic settings panel for Fluid Cursor."""

    def __init__(self, overlay) -> None:
        super().__init__(None)
        self._overlay = overlay
        self._closing = False
        self._shown_once = False
        self._drag_offset: QPoint | None = None
        self._syncing = False

        self._slider_rows: dict[str, tuple[QSlider, QLabel, tuple]] = {}
        self._toggle_rows: dict[str, AnimatedToggle] = {}
        self._theme_cards: dict[str, ThemeCard] = {}
        self._state_btns: dict[str, QPushButton] = {}
        self._preset_btns: dict[str, QPushButton] = {}
        self._tab_btns: list[QPushButton] = []

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        self.resize(500, 600)
        self._center_on_active_screen()

        self._build_ui()
        self.sync_from_config()

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._glide_anim = QPropertyAnimation(self, b"pos", self)
        self._glide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        _enable_acrylic_blur(
            int(self.winId()),
            self.width(),
            self.height(),
            float(self.devicePixelRatioF()),
        )
        if not self._shown_once:
            self._shown_once = True
            end_pos = self.pos()
            start_pos = QPoint(end_pos.x(), end_pos.y() + 10)
            self.setWindowOpacity(0.0)
            self.move(start_pos)

            self._fade_anim.stop()
            self._fade_anim.setDuration(160)
            self._fade_anim.setStartValue(0.0)
            self._fade_anim.setEndValue(1.0)

            self._glide_anim.stop()
            self._glide_anim.setDuration(160)
            self._glide_anim.setStartValue(start_pos)
            self._glide_anim.setEndValue(end_pos)

            self._fade_anim.start()
            self._glide_anim.start()

    def _center_on_active_screen(self) -> None:
        screen = (
            QApplication.screenAt(self._overlay.pos()) or QApplication.primaryScreen()
        )
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - self.width() // 2,
                geo.center().y() - self.height() // 2,
            )

    def _build_ui(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                font-family: "Segoe UI", sans-serif;
                color: #F2F5FA;
                font-size: 12px;
            }
            QFrame#Card {
                background: rgba(255, 255, 255, 13);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 12px;
            }
            QFrame#TabTrack {
                background: rgba(0, 0, 0, 58);
                border: 1px solid rgba(255, 255, 255, 22);
                border-radius: 11px;
            }
            QPushButton#TabBtn {
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 6px 8px;
                color: #A4AEC2;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton#TabBtn:hover {
                color: #E2E8F5;
                background: rgba(255, 255, 255, 12);
            }
            QPushButton#TabBtn:checked {
                background: rgba(255, 255, 255, 34);
                color: #FFFFFF;
            }
            QPushButton#PillBtn {
                background: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 8px;
                padding: 5px 11px;
                color: #EDF2FA;
                font-weight: 500;
            }
            QPushButton#PillBtn:hover {
                background: rgba(255, 255, 255, 30);
            }
            QPushButton#PillBtn:checked {
                background: rgba(56, 148, 255, 72);
                border: 1px solid rgba(85, 168, 255, 220);
                color: #FFFFFF;
            }
            QPushButton#PillBtn:disabled {
                color: #6B7385;
                background: rgba(255, 255, 255, 8);
            }
            QPushButton#DangerBtn {
                background: rgba(239, 68, 68, 36);
                border: 1px solid rgba(239, 68, 68, 105);
                border-radius: 8px;
                padding: 5px 12px;
                color: #FECACA;
                font-weight: 600;
            }
            QPushButton#DangerBtn:hover {
                background: rgba(239, 68, 68, 68);
            }
            QPushButton#CloseBtn {
                background: rgba(255, 255, 255, 14);
                border: 1px solid rgba(255, 255, 255, 24);
                border-radius: 13px;
                color: #D2DAE8;
                font-size: 12px;
                font-weight: 600;
                padding-bottom: 1px;
            }
            QPushButton#CloseBtn:hover {
                background: rgba(239, 68, 68, 175);
                border-color: rgba(239, 68, 68, 210);
                color: #FFFFFF;
            }
            QLineEdit {
                background: rgba(0, 0, 0, 50);
                border: 1px solid rgba(255, 255, 255, 32);
                border-radius: 8px;
                padding: 6px 10px;
                color: #F5F7FC;
            }
            QLineEdit:focus {
                border: 1px solid #3894FF;
            }
            QSlider {
                min-height: 22px;
            }
            QSlider::groove:horizontal {
                height: 5px;
                background: rgba(255, 255, 255, 32);
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #3894FF;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
                background: #FFFFFF;
                border: 2px solid #3894FF;
            }
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                width: 5px;
                background: transparent;
                margin: 2px 0;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 45);
                border-radius: 2px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        # Header Bar (draggable)
        self._header = QWidget()
        h_lay = QHBoxLayout(self._header)
        h_lay.setContentsMargins(2, 0, 2, 0)
        h_lay.setSpacing(8)

        h_lay.addWidget(AppDartIcon())
        title_lbl = QLabel("Fluid Cursor")
        title_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #FFFFFF;")
        h_lay.addWidget(title_lbl)

        self._status_badge = QLabel("Running")
        self._status_badge.setStyleSheet(
            "padding: 2px 8px; border-radius: 8px; font-size: 10.5px; font-weight: 600;"
        )
        h_lay.addWidget(self._status_badge)
        h_lay.addStretch(1)

        self._pause_btn = QPushButton("Pause")
        self._pause_btn.setObjectName("PillBtn")
        self._pause_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_btn.clicked.connect(lambda: self._overlay.toggle_pause())
        h_lay.addWidget(self._pause_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("CloseBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        h_lay.addWidget(close_btn)
        outer.addWidget(self._header)

        # Unified Segmented Tab Bar
        tab_track = QFrame()
        tab_track.setObjectName("TabTrack")
        tab_bar = QHBoxLayout(tab_track)
        tab_bar.setContentsMargins(4, 4, 4, 4)
        tab_bar.setSpacing(4)
        for idx, label in enumerate(("Style", "Motion", "Spotlight", "Smart")):
            btn = QPushButton(label)
            btn.setObjectName("TabBtn")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _chk, i=idx: self._switch_tab(i))
            tab_bar.addWidget(btn, 1)
            self._tab_btns.append(btn)
        outer.addWidget(tab_track)

        # Tab Stack
        self._stack = QStackedWidget()
        self._stack.addWidget(self._wrap_scroll(self._build_style_tab()))
        self._stack.addWidget(self._wrap_scroll(self._build_motion_tab()))
        self._stack.addWidget(self._wrap_scroll(self._build_spotlight_tab()))
        self._stack.addWidget(self._wrap_scroll(self._build_smart_tab()))
        outer.addWidget(self._stack, 1)

        # Footer
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 2, 2, 0)
        footer.setSpacing(8)
        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setObjectName("PillBtn")
        reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self._overlay.reset_config)
        footer.addWidget(reset_btn)

        ver_lbl = QLabel(f"v{__version__}")
        ver_lbl.setStyleSheet("color: #7E889B; font-size: 11px;")
        footer.addWidget(ver_lbl)

        footer.addStretch(1)

        quit_btn = QPushButton("Quit Fluid Cursor")
        quit_btn.setObjectName("DangerBtn")
        quit_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.clicked.connect(self._quit_app)
        footer.addWidget(quit_btn)
        outer.addLayout(footer)

        self._switch_tab(0)

    def _wrap_scroll(self, content: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        sa.setWidget(content)
        sa.viewport().setAutoFillBackground(False)
        return sa

    def _make_card(self, title: str = "", subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(13, 11, 13, 11)
        lay.setSpacing(8)
        if title:
            t_lbl = QLabel(title)
            t_lbl.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #FFFFFF;")
            lay.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle)
            s_lbl.setWordWrap(True)
            s_lbl.setStyleSheet("font-size: 11px; color: #9CA6BA;")
            lay.addWidget(s_lbl)
        return card, lay

    def _add_slider_row(
        self,
        parent_lay: QVBoxLayout,
        key: str,
        label: str,
        subtitle: str,
        lo: float,
        hi: float,
        scale_int: int,
        fmt_fn,
    ) -> None:
        block = QVBoxLayout()
        block.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        lbl = QLabel(label)
        lbl.setStyleSheet("font-weight: 600; color: #ECF1FA;")
        top.addWidget(lbl, 1)

        val_lbl = QLabel("")
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val_lbl.setStyleSheet("color: #7DD3FC; font-weight: 600; font-size: 11.5px;")
        top.addWidget(val_lbl)
        block.addLayout(top)

        if subtitle:
            sub = QLabel(subtitle)
            sub.setStyleSheet("color: #96A1B5; font-size: 11px;")
            block.addWidget(sub)

        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        slider.setRange(int(round(lo * scale_int)), int(round(hi * scale_int)))
        slider.valueChanged.connect(
            lambda iv, k=key, sc=scale_int, fn=fmt_fn: self._on_slider_changed(
                k, iv / sc, fn
            )
        )
        slider.sliderReleased.connect(lambda: self._overlay._autosave())
        block.addWidget(slider)

        parent_lay.addLayout(block)
        self._slider_rows[key] = (slider, val_lbl, (scale_int, fmt_fn))

    def _add_toggle_row(
        self, parent_lay: QVBoxLayout, field_name: str, title: str, subtitle: str = ""
    ) -> AnimatedToggle:
        row = QHBoxLayout()
        row.setSpacing(12)
        txt_col = QVBoxLayout()
        txt_col.setSpacing(1)
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("font-weight: 600; color: #EFF3FC;")
        txt_col.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle)
            s_lbl.setWordWrap(True)
            s_lbl.setStyleSheet("color: #96A1B5; font-size: 11px;")
            txt_col.addWidget(s_lbl)
        row.addLayout(txt_col, 1)

        tog = AnimatedToggle()
        tog.toggled.connect(lambda v, f=field_name: self._on_toggle_changed(f, v))
        row.addWidget(tog)
        parent_lay.addLayout(row)
        self._toggle_rows[field_name] = tog
        return tog

    def _build_style_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 4, 2)
        lay.setSpacing(10)

        # Theme Cards
        c1, l1 = self._make_card("Cursor Theme", "Pick a look that stands out on your wallpaper and apps")
        t_row = QHBoxLayout()
        t_row.setSpacing(8)
        for tname in THEMES:
            card = ThemeCard(tname, self._overlay.set_theme)
            self._theme_cards[tname] = card
            t_row.addWidget(card, 1)
        l1.addLayout(t_row)

        self._add_slider_row(
            l1,
            "cursor_scale",
            "Cursor Size",
            "",
            0.7,
            2.0,
            100,
            lambda v: f"{int(round(v * 100))}%",
        )
        lay.addWidget(c1)

        # Live Preview + Shape Picker
        c2, l2 = self._make_card()
        shdr = QHBoxLayout()
        t2 = QLabel("Live Preview & Shapes")
        t2.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #FFFFFF;")
        shdr.addWidget(t2)
        shdr.addStretch(1)
        self._auto_hint_btn = QPushButton("Back to Auto")
        self._auto_hint_btn.setObjectName("PillBtn")
        self._auto_hint_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._auto_hint_btn.setStyleSheet("padding: 3px 9px; font-size: 11px;")
        self._auto_hint_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._auto_hint_btn.clicked.connect(lambda: self._select_state("auto"))
        shdr.addWidget(self._auto_hint_btn)
        l2.addLayout(shdr)

        sub2 = QLabel("Preview any shape below, or leave on Auto to switch with Windows")
        sub2.setStyleSheet("font-size: 11px; color: #9CA6BA;")
        l2.addWidget(sub2)

        self._morph_preview = MorphPreviewWidget(self._overlay)
        l2.addWidget(self._morph_preview)

        states = ["auto", *list_states()]
        cols = 4
        for r_idx in range(0, len(states), cols):
            row_l = QHBoxLayout()
            row_l.setSpacing(6)
            for sname in states[r_idx : r_idx + cols]:
                b = QPushButton(STATE_LABELS.get(sname, sname.capitalize()))
                b.setObjectName("PillBtn")
                b.setCheckable(True)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet("padding: 5px 4px; font-size: 11px;")
                b.clicked.connect(lambda _chk, st=sname: self._select_state(st))
                self._state_btns[sname] = b
                row_l.addWidget(b, 1)
            while row_l.count() < cols:
                row_l.addStretch(1)
            l2.addLayout(row_l)

        lay.addWidget(c2)
        lay.addStretch(1)
        return w

    def _build_motion_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 4, 2)
        lay.setSpacing(10)

        # Feel Presets + Sliders
        c1, l1 = self._make_card()
        hdr = QHBoxLayout()
        t1 = QLabel("Fluid Physics")
        t1.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #FFFFFF;")
        hdr.addWidget(t1)
        hdr.addStretch(1)
        for pname in ("snappy", "liquid", "subtle"):
            pb = QPushButton(pname.capitalize())
            pb.setObjectName("PillBtn")
            pb.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pb.setCursor(Qt.CursorShape.PointingHandCursor)
            pb.setStyleSheet("padding: 3px 10px; font-size: 11px;")
            pb.clicked.connect(lambda _chk, p=pname: self._overlay.apply_preset(p))
            hdr.addWidget(pb)
            self._preset_btns[pname] = pb
        l1.addLayout(hdr)

        sub1 = QLabel("Quickly choose a preset or customize how your cursor stretches")
        sub1.setStyleSheet("font-size: 11px; color: #9CA6BA;")
        l1.addWidget(sub1)

        self._add_slider_row(
            l1,
            "stretchiness",
            "Liquid Stretch",
            "How long the cursor stretches when moving fast",
            0.2,
            2.5,
            100,
            lambda v: f"{v:.2f}x",
        )
        self._add_slider_row(
            l1,
            "morph_speed",
            "Return Speed",
            "How quickly it snaps back to its normal shape",
            0.3,
            2.5,
            100,
            lambda v: f"{v:.2f}x",
        )
        self._add_slider_row(
            l1,
            "threshold_speed",
            "Melt Sensitivity",
            "Lower values turn liquid on gentle moves; higher needs fast flicks",
            50.0,
            700.0,
            1,
            lambda v: f"{v:.0f} px/s",
        )
        self._add_slider_row(
            l1,
            "blur_strength",
            "Speed Blur",
            "Soft motion trail behind fast cursor movements",
            0.0,
            2.0,
            100,
            lambda v: f"{int(round(v * 100))}%",
        )
        lay.addWidget(c1)

        # Click Effects
        c2, l2 = self._make_card("Click Feedback")
        self._add_toggle_row(
            l2,
            "click_squish",
            "Click Bounce",
            "Subtle elastic squeeze when you press the mouse button",
        )
        self._add_toggle_row(
            l2,
            "click_ripple",
            "Click Ring Effect",
            "Show an expanding ring whenever you click",
        )
        lay.addWidget(c2)

        lay.addStretch(1)
        return w

    def _build_spotlight_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 4, 2)
        lay.setSpacing(10)

        c1, l1 = self._make_card(
            "Presentation & Recording Spotlight",
            "Great for screen recordings, tutorials, and live demos",
        )
        self._add_toggle_row(
            l1,
            "presentation_mode",
            "Enable Spotlight Mode",
            "Shows a soft glow around the cursor plus left & right click rings",
        )
        self._add_slider_row(
            l1,
            "halo_radius",
            "Spotlight Size",
            "",
            10.0,
            64.0,
            1,
            lambda v: f"{v:.0f} px",
        )
        self._add_slider_row(
            l1,
            "halo_opacity",
            "Spotlight Brightness",
            "",
            0.05,
            0.75,
            100,
            lambda v: f"{int(round(v * 100))}%",
        )
        lay.addWidget(c1)

        c2, l2 = self._make_card("Ring & Glow Colors")
        cfg = self._overlay.cfg
        self._left_swatch = ColorSwatchButton(
            cfg.left_ripple_rgba,
            "Left-Click Ring Color",
            lambda c: self._overlay.set_color_rgba("left_ripple_rgba", c),
        )
        self._right_swatch = ColorSwatchButton(
            cfg.right_ripple_rgba,
            "Right-Click Ring Color",
            lambda c: self._overlay.set_color_rgba("right_ripple_rgba", c),
        )
        self._halo_swatch = ColorSwatchButton(
            cfg.halo_color_rgba,
            "Spotlight Glow Color",
            lambda c: self._overlay.set_color_rgba("halo_color_rgba", c),
        )

        for title_s, swatch in (
            ("Left-Click Ring (default white)", self._left_swatch),
            ("Right-Click Ring (default blue)", self._right_swatch),
            ("Spotlight Glow Color", self._halo_swatch),
        ):
            r = QHBoxLayout()
            lb = QLabel(title_s)
            r.addWidget(lb, 1)
            r.addWidget(swatch)
            l2.addLayout(r)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        test_l = QPushButton("Test Left Click")
        test_l.setObjectName("PillBtn")
        test_l.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        test_l.setCursor(Qt.CursorShape.PointingHandCursor)
        test_l.clicked.connect(lambda: self._present_preview.trigger_demo_ripple("left"))

        test_r = QPushButton("Test Right Click")
        test_r.setObjectName("PillBtn")
        test_r.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        test_r.setCursor(Qt.CursorShape.PointingHandCursor)
        test_r.clicked.connect(lambda: self._present_preview.trigger_demo_ripple("right"))

        rst_c = QPushButton("Reset Colors")
        rst_c.setObjectName("PillBtn")
        rst_c.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        rst_c.setCursor(Qt.CursorShape.PointingHandCursor)
        rst_c.clicked.connect(self._reset_presentation_colors)

        btn_row.addWidget(test_l)
        btn_row.addWidget(test_r)
        btn_row.addWidget(rst_c)
        l2.addLayout(btn_row)
        lay.addWidget(c2)

        c3, l3 = self._make_card("Spotlight Preview")
        self._present_preview = MorphPreviewWidget(self._overlay)
        l3.addWidget(self._present_preview)
        lay.addWidget(c3)

        lay.addStretch(1)
        return w

    def _build_smart_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 2, 4, 2)
        lay.setSpacing(10)

        # App Behavior
        c1, l1 = self._make_card("Smart Behavior")
        self._add_toggle_row(
            l1,
            "auto_state",
            "Smart Shape Switching",
            "Automatically morph between arrow, link hand, text beam, and resize",
        )
        self._add_toggle_row(
            l1,
            "smart_custom_cursor",
            "Use App's Own Custom Cursor",
            "Temporarily switch back to native cursor in games, Photoshop, etc.",
        )
        self._add_toggle_row(
            l1,
            "auto_hide",
            "Hide During Fullscreen Video",
            "Automatically disappear while watching movies or videos",
        )
        lay.addWidget(c1)

        # Browser Hand Detection
        c2, l2 = self._make_card(
            "Browser Dragging Hand",
            "Teach Fluid Cursor to recognize the hand cursor in Chrome or Edge on sites like Google Maps or Figma",
        )
        self._add_toggle_row(
            l2,
            "learn_browser_grab",
            "Enable Browser Hand Detection",
            "",
        )

        learn_btns = QHBoxLayout()
        learn_btns.setSpacing(6)
        self._learn_grab_btn = QPushButton("Detect Open Hand (3s)")
        self._learn_grab_btn.setObjectName("PillBtn")
        self._learn_grab_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._learn_grab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._learn_grab_btn.clicked.connect(lambda: self._start_learn("grab"))

        self._learn_grabbing_btn = QPushButton("Detect Dragging (4s)")
        self._learn_grabbing_btn.setObjectName("PillBtn")
        self._learn_grabbing_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._learn_grabbing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._learn_grabbing_btn.clicked.connect(lambda: self._start_learn("grabbing"))

        self._learn_clear_btn = QPushButton("Clear")
        self._learn_clear_btn.setObjectName("PillBtn")
        self._learn_clear_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._learn_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._learn_clear_btn.clicked.connect(self._clear_learned)

        learn_btns.addWidget(self._learn_grab_btn, 1)
        learn_btns.addWidget(self._learn_grabbing_btn, 1)
        learn_btns.addWidget(self._learn_clear_btn)
        l2.addLayout(learn_btns)

        self._learn_counts_lbl = QLabel("Saved: 0 open hand, 0 dragging")
        self._learn_counts_lbl.setStyleSheet("color: #B8C4DA; font-size: 11px;")
        l2.addWidget(self._learn_counts_lbl)

        self._learn_status_lbl = QLabel(
            "Click a button above, then hover over a draggable map or canvas."
        )
        self._learn_status_lbl.setWordWrap(True)
        self._learn_status_lbl.setStyleSheet("color: #96A1B5; font-size: 11px;")
        l2.addWidget(self._learn_status_lbl)
        lay.addWidget(c2)

        # Multi-Monitor Display Scaling
        c3, l3 = self._make_card(
            "Multiple Monitors",
            "Keep cursor size consistent when moving between screens",
        )
        self._add_toggle_row(
            l3,
            "dpi_scaling",
            "Auto-Adjust for Each Monitor",
            "",
        )

        mode_row = QHBoxLayout()
        mode_lbl = QLabel("Sizing Mode")
        mode_row.addWidget(mode_lbl, 1)

        self._dpi_eff_btn = QPushButton("Match Windows Scale")
        self._dpi_eff_btn.setObjectName("PillBtn")
        self._dpi_eff_btn.setCheckable(True)
        self._dpi_eff_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._dpi_eff_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dpi_eff_btn.clicked.connect(
            lambda: self._overlay.set_dpi_scaling(mode="effective")
        )

        self._dpi_raw_btn = QPushButton("Match Physical Size")
        self._dpi_raw_btn.setObjectName("PillBtn")
        self._dpi_raw_btn.setCheckable(True)
        self._dpi_raw_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._dpi_raw_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dpi_raw_btn.clicked.connect(
            lambda: self._overlay.set_dpi_scaling(mode="raw")
        )

        mode_row.addWidget(self._dpi_eff_btn)
        mode_row.addWidget(self._dpi_raw_btn)
        l3.addLayout(mode_row)

        self._dpi_readout_lbl = QLabel("")
        self._dpi_readout_lbl.setStyleSheet(
            "background: rgba(0, 0, 0, 45); border-radius: 7px; "
            "padding: 6px 10px; color: #C8D4EA; font-size: 11px;"
        )
        l3.addWidget(self._dpi_readout_lbl)
        lay.addWidget(c3)

        # Windows Integration
        c4, l4 = self._make_card("Windows & Startup")
        ui_row = QHBoxLayout()
        ui_col = QVBoxLayout()
        ui_col.setSpacing(1)
        ui_t = QLabel("Show Over Start Menu & Alt+Tab")
        ui_t.setStyleSheet("font-weight: 600;")
        self._uiaccess_lbl = QLabel("Standard mode")
        self._uiaccess_lbl.setStyleSheet("color: #96A1B5; font-size: 11px;")
        ui_col.addWidget(ui_t)
        ui_col.addWidget(self._uiaccess_lbl)
        ui_row.addLayout(ui_col, 1)
        self._uiaccess_btn = QPushButton("Enable (Admin)")
        self._uiaccess_btn.setObjectName("PillBtn")
        self._uiaccess_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._uiaccess_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._uiaccess_btn.clicked.connect(self._on_uiaccess_clicked)
        ui_row.addWidget(self._uiaccess_btn)
        l4.addLayout(ui_row)

        su_row = QHBoxLayout()
        su_col = QVBoxLayout()
        su_col.setSpacing(1)
        su_t = QLabel("Start with Windows")
        su_t.setStyleSheet("font-weight: 600;")
        self._startup_sub = QLabel("")
        self._startup_sub.setStyleSheet("color: #96A1B5; font-size: 11px;")
        su_col.addWidget(su_t)
        su_col.addWidget(self._startup_sub)
        su_row.addLayout(su_col, 1)
        self._startup_tog = AnimatedToggle()
        self._startup_tog.toggled.connect(self._on_startup_toggled)
        su_row.addWidget(self._startup_tog)
        l4.addLayout(su_row)
        lay.addWidget(c4)

        # Ignored Apps
        c5, l5 = self._make_card(
            "Ignored Apps & Websites",
            "Use the regular Windows cursor in these apps or browser tabs",
        )
        add_row = QHBoxLayout()
        self._ignore_input = QLineEdit()
        self._ignore_input.setPlaceholderText("e.g. figma, photoshop, valorant")
        self._ignore_input.returnPressed.connect(self._add_ignore_pattern)
        add_row.addWidget(self._ignore_input, 1)
        add_btn = QPushButton("Add")
        add_btn.setObjectName("PillBtn")
        add_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._add_ignore_pattern)
        add_row.addWidget(add_btn)
        clr_ig = QPushButton("Clear")
        clr_ig.setObjectName("PillBtn")
        clr_ig.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        clr_ig.setCursor(Qt.CursorShape.PointingHandCursor)
        clr_ig.clicked.connect(lambda: self._overlay.manage_ignore("clear"))
        add_row.addWidget(clr_ig)
        l5.addLayout(add_row)

        self._ignore_chips_host = QWidget()
        self._ignore_chips_lay = QVBoxLayout(self._ignore_chips_host)
        self._ignore_chips_lay.setContentsMargins(0, 2, 0, 0)
        self._ignore_chips_lay.setSpacing(5)
        l5.addWidget(self._ignore_chips_host)
        lay.addWidget(c5)

        lay.addStretch(1)
        return w

    def _switch_tab(self, idx: int) -> None:
        self._stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._tab_btns):
            btn.blockSignals(True)
            btn.setChecked(i == idx)
            btn.blockSignals(False)
        if idx == 3:
            self._refresh_dpi_readout()

    def _on_slider_changed(self, field_name: str, value: float, fmt_fn) -> None:
        if self._syncing:
            return
        _, lbl, _ = self._slider_rows[field_name]
        lbl.setText(fmt_fn(value))
        self._overlay.set_live_param(field_name, value, save_immediately=False)

    def _on_toggle_changed(self, field_name: str, checked: bool) -> None:
        if self._syncing:
            return
        self._overlay.set_toggle(field_name, checked)

    def _select_state(self, state_name: str) -> None:
        self._morph_preview.set_preview_state(state_name)
        self._overlay.set_forced_state(state_name)

    def _reset_presentation_colors(self) -> None:
        self._overlay.set_color_rgba("left_ripple_rgba", [255, 255, 255, 215])
        self._overlay.set_color_rgba("right_ripple_rgba", [56, 148, 255, 230])
        self._overlay.set_color_rgba("halo_color_rgba", [255, 224, 102, 255])

    def _start_learn(self, kind: str) -> None:
        ok, msg = self._overlay.start_signature_learn(
            kind, on_update=self._on_learn_progress
        )
        self._learn_status_lbl.setText(msg)
        self._learn_status_lbl.setStyleSheet(
            f"font-size: 11px; color: {'#7DD3FC' if ok else '#FCA5A5'};"
        )

    def _on_learn_progress(self, status: str, msg: str) -> None:
        if self._closing:
            return
        color = (
            "#7DD3FC"
            if status == "progress"
            else ("#86EFAC" if status == "done" else "#FCA5A5")
        )
        self._learn_status_lbl.setText(msg)
        self._learn_status_lbl.setStyleSheet(f"font-size: 11px; color: {color};")

    def _clear_learned(self) -> None:
        msg = self._overlay.clear_learned_signatures()
        self._learn_status_lbl.setText(msg)
        self._learn_status_lbl.setStyleSheet("font-size: 11px; color: #C5D0E6;")

    def _on_uiaccess_clicked(self) -> None:
        msg = self._overlay.trigger_uiaccess()
        if msg:
            self._uiaccess_lbl.setText(msg)

    def _on_startup_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        _ok, msg = self._overlay.set_startup("on" if checked else "off")
        self._startup_sub.setText(msg)
        self.sync_from_config()

    def _add_ignore_pattern(self) -> None:
        pat = self._ignore_input.text().strip()
        if pat:
            self._overlay.manage_ignore("add", pat)
            self._ignore_input.clear()

    def _rebuild_ignore_chips(self, patterns: list[str]) -> None:
        while self._ignore_chips_lay.count():
            item = self._ignore_chips_lay.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

        if not patterns:
            empty = QLabel("No ignored apps or websites added yet.")
            empty.setStyleSheet("color: #828CA0; font-size: 11px;")
            self._ignore_chips_lay.addWidget(empty)
            return

        row = QHBoxLayout()
        row.setSpacing(6)
        per_row = 0
        for pat in patterns:
            chip = QPushButton(f"{pat}  ×")
            chip.setObjectName("PillBtn")
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.setStyleSheet("padding: 3px 9px; font-size: 11px;")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(
                lambda _chk, p=pat: self._overlay.manage_ignore("remove", p)
            )
            row.addWidget(chip)
            per_row += 1
            if per_row >= 3:
                row.addStretch(1)
                wrap = QWidget()
                wrap.setLayout(row)
                self._ignore_chips_lay.addWidget(wrap)
                row = QHBoxLayout()
                row.setSpacing(6)
                per_row = 0
        if per_row > 0:
            row.addStretch(1)
            wrap = QWidget()
            wrap.setLayout(row)
            self._ignore_chips_lay.addWidget(wrap)

    def _refresh_dpi_readout(self) -> None:
        ov = self._overlay
        win_pct = int(round((ov._current_dpi_x / 96.0) * 100.0))
        self._dpi_readout_lbl.setText(
            f"Active display: {win_pct}% Windows scaling  •  {ov._current_refresh_hz:.0f} Hz refresh rate"
        )

    def _friendly_startup_text(self, raw_status: str) -> str:
        if "Task Scheduler" in raw_status:
            return "Enabled (runs automatically with full overlay support)"
        if "Registry" in raw_status:
            return "Enabled (runs automatically on Windows sign-in)"
        return "Off (start Fluid Cursor manually)"

    def sync_from_config(self) -> None:
        if self._closing:
            return
        self._syncing = True
        try:
            cfg = self._overlay.cfg
            accent = _accent_for_theme(cfg.theme)

            paused = self._overlay.is_paused
            self._status_badge.setText("Paused" if paused else "Running")
            if paused:
                self._status_badge.setStyleSheet(
                    "background: rgba(245, 158, 11, 40); border: 1px solid rgba(245, 158, 11, 130); "
                    "color: #FCD34D; padding: 2px 8px; border-radius: 8px; font-size: 10.5px; font-weight: 600;"
                )
            else:
                self._status_badge.setStyleSheet(
                    "background: rgba(34, 197, 94, 42); border: 1px solid rgba(34, 197, 94, 135); "
                    "color: #86EFAC; padding: 2px 8px; border-radius: 8px; font-size: 10.5px; font-weight: 600;"
                )
            self._pause_btn.setText("Resume" if paused else "Pause")

            for key, (slider, lbl, (sc, fmt_fn)) in self._slider_rows.items():
                val = float(getattr(cfg, key))
                slider.blockSignals(True)
                slider.setValue(int(round(val * sc)))
                slider.blockSignals(False)
                lbl.setText(fmt_fn(val))

            for key, tog in self._toggle_rows.items():
                tog.set_accent(accent)
                tog.setCheckedImmediate(bool(getattr(cfg, key)))

            for name, card in self._theme_cards.items():
                card.set_active(cfg.theme == name)

            for sname, btn in self._state_btns.items():
                btn.blockSignals(True)
                btn.setChecked(cfg.forced_state == sname)
                btn.blockSignals(False)
            self._auto_hint_btn.setVisible(cfg.forced_state != "auto")
            self._morph_preview.set_preview_state(cfg.forced_state)
            self._present_preview.set_preview_state(cfg.forced_state)

            self._left_swatch.set_rgba(cfg.left_ripple_rgba)
            self._right_swatch.set_rgba(cfg.right_ripple_rgba)
            self._halo_swatch.set_rgba(cfg.halo_color_rgba)

            self._learn_counts_lbl.setText(
                f"Saved: {len(cfg.learned_grab_hashes)} open hand, "
                f"{len(cfg.learned_grabbing_hashes)} dragging"
            )

            self._dpi_eff_btn.blockSignals(True)
            self._dpi_raw_btn.blockSignals(True)
            self._dpi_eff_btn.setChecked(cfg.dpi_mode == "effective")
            self._dpi_raw_btn.setChecked(cfg.dpi_mode == "raw")
            self._dpi_eff_btn.blockSignals(False)
            self._dpi_raw_btn.blockSignals(False)
            self._refresh_dpi_readout()

            band = get_window_band(int(self._overlay.winId()))
            ui_on = has_uiaccess() and band == ZBID_UIACCESS
            self._uiaccess_lbl.setText(
                "Active — cursor renders above Start Menu & Alt+Tab"
                if ui_on
                else "Standard mode — click Enable to show above Start Menu"
            )
            self._uiaccess_btn.setText("Enabled" if ui_on else "Enable (Admin)")
            self._uiaccess_btn.setEnabled(not ui_on)

            su_status = get_startup_status()
            self._startup_tog.set_accent(accent)
            self._startup_tog.setCheckedImmediate(su_status.startswith("ON"))
            self._startup_sub.setText(self._friendly_startup_text(su_status))

            self._rebuild_ignore_chips(cfg.ignore_apps)
        finally:
            self._syncing = False

    def _quit_app(self) -> None:
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().y() <= 54
        ):
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, _event) -> None:
        self._drag_offset = None

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Light translucent glass glaze so Windows Acrylic blur shines cleanly through
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        p.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
        p.setBrush(QColor(16, 18, 24, 52))
        p.drawRoundedRect(rect, 8.0, 8.0)

    def closeEvent(self, event) -> None:
        if self._closing:
            self._morph_preview.stop()
            self._present_preview.stop()
            self._overlay._on_settings_closed()
            event.accept()
            return

        self._closing = True
        self._morph_preview.stop()
        self._present_preview.stop()
        if self._overlay._learn_session is not None:
            self._overlay._learn_session["on_update"] = None
        event.ignore()

        self._fade_anim.stop()
        self._fade_anim.setDuration(120)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self._finish_close)
        self._fade_anim.start()

    def _finish_close(self) -> None:
        self.deleteLater()
        super().close()
