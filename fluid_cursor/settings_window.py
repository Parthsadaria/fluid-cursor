"""On-demand Vercel-style dark Settings Window with offline vector icons & inline color studio."""

from __future__ import annotations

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
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .config import THEMES
from .geometry import closed_catmull_rom_path, lerp_pt
from .icons import draw_icon, make_icon
from .startup import get_startup_status
from .states import build_state_cache, list_states
from .uiaccess import has_uiaccess
from .updater import LATEST_RELEASE_PAGE, format_bytes, open_url
from .win32_safety import ZBID_UIACCESS, get_window_band

# Minimal Vercel-inspired palette
BG_BODY = "#09090B"
BG_HEADER = "#111114"
BG_SURFACE = "#141418"
BG_ACTIVE = "#1F1F26"
BG_HOVER = "#18181D"
BORDER_SUBTLE = "rgba(255, 255, 255, 0.08)"
BORDER_STRONG = "rgba(255, 255, 255, 0.16)"
TEXT_PRIMARY = "#FAFAFA"
TEXT_MUTED = "#8A8A96"
TEXT_DIM = "#5E5E68"
ACCENT_BLUE = "#3B82F6"
ACCENT_GREEN = "#22C55E"
ACCENT_AMBER = "#F59E0B"

STATE_LABELS: dict[str, str] = {
    "auto": "Auto",
    "arrow": "Arrow",
    "pointer": "Pointer",
    "grab": "Grab",
    "grabbing": "Drag",
    "text": "Text",
    "crosshair": "Cross",
    "not_allowed": "Block",
    "resize_h": "↔",
    "resize_v": "↕",
    "resize_nwse": "↘",
    "resize_nesw": "↙",
    "wait": "Load",
    "progress": "Work",
}

QUICK_SWATCHES = [
    "#FFFFFF",
    "#0A0A0C",
    "#3B82F6",
    "#06B6D4",
    "#22C55E",
    "#EAB308",
    "#F97316",
    "#EF4444",
    "#EC4899",
    "#A855F7",
]


def _apply_native_frame(hwnd: int, width: int, height: int, dpr: float = 1.0) -> None:
    """Applies native Win11 rounded corners + shadow (or Win10 rounded clip)."""
    if not hwnd:
        return
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark)
        )
        if sys.getwindowsversion().build >= 22000:
            corner = ctypes.c_int(2)  # DWMWCP_ROUND
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), 33, ctypes.byref(corner), ctypes.sizeof(corner)
            )
            border = ctypes.c_uint32(0x002A2626)  # subtle dark rim
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), 34, ctypes.byref(border), ctypes.sizeof(border)
            )
        else:
            gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            pw = max(1, int(round(width * dpr)))
            ph = max(1, int(round(height * dpr)))
            pr = max(10, int(round(14 * dpr)))
            rgn = gdi32.CreateRoundRectRgn(0, 0, pw + 1, ph + 1, pr, pr)
            if rgn:
                user32.SetWindowRgn(wintypes.HWND(hwnd), rgn, True)
    except Exception:
        pass


def _rgba_to_hex(rgba: list[int] | tuple[int, int, int, int]) -> str:
    return f"#{int(rgba[0]):02X}{int(rgba[1]):02X}{int(rgba[2]):02X}"


def _draw_checkerboard(painter: QPainter, rect: QRectF, cell: float = 5.0) -> None:
    painter.save()
    path = QPainterPath()
    path.addRoundedRect(rect, 5, 5)
    painter.setClipPath(path)
    painter.fillRect(rect, QColor(32, 32, 38))
    c2 = QColor(52, 52, 60)
    y = rect.top()
    row = 0
    while y < rect.bottom():
        x = rect.left() + (cell if row % 2 else 0.0)
        while x < rect.right():
            painter.fillRect(QRectF(x, y, cell, cell), c2)
            x += cell * 2.0
        y += cell
        row += 1
    painter.restore()


# ---------------------------------------------------------------------------
# Compact Custom Widgets
# ---------------------------------------------------------------------------
class IconWidget(QWidget):
    def __init__(self, name: str, size: int = 16, color: str = TEXT_MUTED, parent=None) -> None:
        super().__init__(parent)
        self._name = name
        self._color = color
        self.setFixedSize(size, size)

    def set_icon(self, name: str, color: str | None = None) -> None:
        self._name = name
        if color is not None:
            self._color = color
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        draw_icon(p, self._name, QRectF(0, 0, self.width(), self.height()), self._color, 1.75)


class AnimatedToggle(QAbstractButton):
    def __init__(self, checked: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(36, 20)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _get_pos(self) -> float:
        return self._pos

    def _set_pos(self, v: float) -> None:
        self._pos = v
        self.update()

    thumbPos = pyqtProperty(float, _get_pos, _set_pos)

    def set_checked_silent(self, val: bool) -> None:
        self.blockSignals(True)
        self.setChecked(val)
        self._anim.stop()
        self._pos = 1.0 if val else 0.0
        self.update()
        self.blockSignals(False)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = self._pos
        bg = QColor(
            int(38 + (250 - 38) * t),
            int(38 + (250 - 38) * t),
            int(44 + (250 - 44) * t),
        )
        p.setPen(QPen(QColor(255, 255, 255, int(22 * (1 - t) + 12)), 1.0))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 9.5, 9.5)

        thumb_d = 14.0
        tx = 3.0 + (self.width() - thumb_d - 6.0) * t
        thumb_col = QColor(
            int(215 - 205 * t),
            int(215 - 205 * t),
            int(222 - 210 * t),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(thumb_col)
        p.drawEllipse(QRectF(tx, 3.0, thumb_d, thumb_d))


class NavTabButton(QAbstractButton):
    """Top icon-above-label tab matching the clean dark toolbar aesthetic."""

    def __init__(self, icon_name: str, label: str, parent=None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._icon_name = icon_name
        self._label = label
        self._hovered = False
        self._badge = False
        self.setFixedSize(80, 54)

    def set_badge(self, on: bool) -> None:
        if self._badge != on:
            self._badge = on
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(2, 2, self.width() - 4, self.height() - 4)

        if self.isChecked():
            p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
            p.setBrush(QColor(32, 32, 39))
            p.drawRoundedRect(r, 10, 10)
            fg = "#FAFAFA"
        elif self._hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 11))
            p.drawRoundedRect(r, 10, 10)
            fg = "#D4D4D8"
        else:
            fg = "#8A8A96"

        draw_icon(p, self._icon_name, QRectF(self.width() * 0.5 - 9, 9, 18, 18), fg, 1.7)

        if self._badge:
            p.setPen(QPen(QColor(BG_HEADER), 1.6))
            p.setBrush(QColor(ACCENT_BLUE))
            p.drawEllipse(QPointF(self.width() * 0.5 + 9, 10), 4.0, 4.0)

        font = p.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(11)
        font.setWeight(600 if self.isChecked() else 500)
        p.setFont(font)
        p.setPen(QColor(fg))
        p.drawText(QRectF(0, 30, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self._label)


class ThemeSwatchPill(QAbstractButton):
    """Compact pill card showing a mini rounded cursor over split dark/light surface."""

    def __init__(self, theme_key: str, label: str, parent=None) -> None:
        super().__init__(parent)
        self.theme_key = theme_key
        self._label = label
        self._palette = THEMES.get(theme_key, THEMES["dark"])
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._dart_pts = build_state_cache(0.88)["arrow"]

    def set_palette(self, palette: dict[str, tuple[int, int, int, int]]) -> None:
        self._palette = palette
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)

        p.setPen(
            QPen(
                QColor(255, 255, 255, 210) if self.isChecked() else QColor(255, 255, 255, 28 if self._hovered else 16),
                1.4 if self.isChecked() else 1.0,
            )
        )
        p.setBrush(QColor(26, 26, 32) if self.isChecked() else QColor(18, 18, 22))
        p.drawRoundedRect(r, 10, 10)

        # Mini split swatch at top
        sw = QRectF(8, 7, self.width() - 16, 27)
        clip = QPainterPath()
        clip.addRoundedRect(sw, 6, 6)
        p.save()
        p.setClipPath(clip)
        if self.theme_key == "custom":
            grad = QLinearGradient(sw.topLeft(), sw.bottomRight())
            grad.setColorAt(0.0, QColor("#27272A"))
            grad.setColorAt(0.45, QColor("#18181B"))
            grad.setColorAt(1.0, QColor("#3F3F46"))
            p.fillRect(sw, grad)
        else:
            p.fillRect(QRectF(sw.x(), sw.y(), sw.width() * 0.5, sw.height()), QColor("#16161B"))
            p.fillRect(QRectF(sw.center().x(), sw.y(), sw.width() * 0.5, sw.height()), QColor("#E4E4E7"))

        min_x = min(pt.x() for pt in self._dart_pts)
        max_x = max(pt.x() for pt in self._dart_pts)
        min_y = min(pt.y() for pt in self._dart_pts)
        max_y = max(pt.y() for pt in self._dart_pts)
        p.translate(sw.center().x() - (min_x + max_x) * 0.5, sw.center().y() - (min_y + max_y) * 0.5)
        path = closed_catmull_rom_path(self._dart_pts)
        p.setPen(QPen(QColor(*self._palette["outline"]), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(*self._palette["fill"]))
        p.drawPath(path)
        p.restore()

        font = p.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(11)
        font.setWeight(600 if self.isChecked() else 500)
        p.setFont(font)
        p.setPen(QColor(TEXT_PRIMARY if self.isChecked() else TEXT_MUTED))
        p.drawText(QRectF(0, 36, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self._label)


class ColorChipButton(QAbstractButton):
    """Compact pill button showing color dot (with checkerboard) + short label."""

    def __init__(self, label: str, rgba: list[int], parent=None) -> None:
        super().__init__(parent)
        self._label = label
        self._rgba = list(rgba)
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_rgba(self, rgba: list[int]) -> None:
        self._rgba = [int(c) for c in rgba]
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(
            QPen(
                QColor(255, 255, 255, 190) if self.isChecked() else QColor(255, 255, 255, 34 if self._hovered else 18),
                1.2 if self.isChecked() else 1.0,
            )
        )
        p.setBrush(QColor(30, 30, 38) if self.isChecked() else QColor(20, 20, 25))
        p.drawRoundedRect(r, 8, 8)

        sw = QRectF(9, 8, 18, 18)
        _draw_checkerboard(p, sw, cell=4.5)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
        p.setBrush(QColor(*self._rgba))
        p.drawRoundedRect(sw, 5, 5)

        font = p.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(11)
        font.setWeight(600 if self.isChecked() else 500)
        p.setFont(font)
        p.setPen(QColor(TEXT_PRIMARY if self.isChecked() else "#D4D4D8"))
        p.drawText(QRectF(33, 0, self.width() - 38, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._label)


# ---------------------------------------------------------------------------
# Inline Dark HSV + Opacity Color Studio (Zero Native Dialogs!)
# ---------------------------------------------------------------------------
class _SVPad(QWidget):
    changed = pyqtSignal(float, float)
    released = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._h = 0.6
        self._s = 0.7
        self._v = 0.9
        self._dragging = False
        self.setMinimumHeight(112)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def set_hsv(self, h: float, s: float, v: float) -> None:
        self._h = max(0.0, min(1.0, h))
        self._s = max(0.0, min(1.0, s))
        self._v = max(0.0, min(1.0, v))
        self.update()

    def _pick(self, pos: QPointF) -> None:
        w = max(1.0, float(self.width()))
        h = max(1.0, float(self.height()))
        self._s = max(0.0, min(1.0, pos.x() / w))
        self._v = max(0.0, min(1.0, 1.0 - pos.y() / h))
        self.update()
        self.changed.emit(self._s, self._v)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._pick(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._pick(event.position())

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            self.released.emit()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0, 0, self.width(), self.height())
        clip = QPainterPath()
        clip.addRoundedRect(r, 9, 9)
        p.save()
        p.setClipPath(clip)

        base = QColor.fromHsvF(self._h, 1.0, 1.0)
        p.fillRect(r, base)

        sat_grad = QLinearGradient(0, 0, r.width(), 0)
        sat_grad.setColorAt(0.0, QColor(255, 255, 255, 255))
        sat_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(r, sat_grad)

        val_grad = QLinearGradient(0, 0, 0, r.height())
        val_grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        val_grad.setColorAt(1.0, QColor(0, 0, 0, 255))
        p.fillRect(r, val_grad)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 9, 9)

        cx = max(7.0, min(float(self.width()) - 7.0, self._s * self.width()))
        cy = max(7.0, min(float(self.height()) - 7.0, (1.0 - self._v) * self.height()))
        p.setPen(QPen(QColor(0, 0, 0, 160), 3.0))
        p.drawEllipse(QPointF(cx, cy), 6.0, 6.0)
        p.setPen(QPen(QColor(255, 255, 255, 255), 1.8))
        p.drawEllipse(QPointF(cx, cy), 6.0, 6.0)


class _ColorBar(QWidget):
    changed = pyqtSignal(float)
    released = pyqtSignal()

    def __init__(self, mode: str = "hue", parent=None) -> None:
        super().__init__(parent)
        self._mode = mode
        self._val = 0.5
        self._rgb = (59, 130, 246)
        self._dragging = False
        self.setFixedHeight(16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_value(self, v: float, rgb: tuple[int, int, int] | None = None) -> None:
        self._val = max(0.0, min(1.0, v))
        if rgb is not None:
            self._rgb = rgb
        self.update()

    def _pick(self, x: float) -> None:
        pad = 7.0
        span = max(1.0, self.width() - pad * 2.0)
        self._val = max(0.0, min(1.0, (x - pad) / span))
        self.update()
        self.changed.emit(self._val)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._pick(event.position().x())

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self._pick(event.position().x())

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            self.released.emit()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bar = QRectF(1, 3, self.width() - 2, self.height() - 6)
        clip = QPainterPath()
        clip.addRoundedRect(bar, 5, 5)

        if self._mode == "hue":
            grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
            for i in range(7):
                frac = i / 6.0
                grad.setColorAt(frac, QColor.fromHsvF(min(0.999, frac), 1.0, 1.0))
            p.save()
            p.setClipPath(clip)
            p.fillRect(bar, grad)
            p.restore()
        else:
            _draw_checkerboard(p, bar, cell=4.5)
            r, g, b = self._rgb
            grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
            grad.setColorAt(0.0, QColor(r, g, b, 0))
            grad.setColorAt(1.0, QColor(r, g, b, 255))
            p.save()
            p.setClipPath(clip)
            p.fillRect(bar, grad)
            p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(bar, 5, 5)

        pad = 7.0
        tx = pad + (self.width() - pad * 2.0) * self._val
        p.setPen(QPen(QColor(0, 0, 0, 160), 2.5))
        p.setBrush(QColor("#FAFAFA"))
        p.drawEllipse(QPointF(tx, self.height() * 0.5), 6.0, 6.0)
        p.setPen(QPen(QColor(255, 255, 255), 1.4))
        p.drawEllipse(QPointF(tx, self.height() * 0.5), 6.0, 6.0)


class ColorStudioWidget(QFrame):
    """Sleek inline dark HSV + Opacity + Hex picker shared across Style & Spotlight."""

    colorChanged = pyqtSignal(list, bool)  # (rgba, save_immediately)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("StudioCard")
        self._h = 0.6
        self._s = 0.75
        self._v = 0.95
        self._a = 1.0
        self._updating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        self._sv = _SVPad()
        self._sv.changed.connect(self._on_sv)
        self._sv.released.connect(self._emit_final)
        root.addWidget(self._sv)

        self._hue = _ColorBar("hue")
        self._hue.changed.connect(self._on_hue)
        self._hue.released.connect(self._emit_final)
        root.addWidget(self._hue)

        alpha_row = QHBoxLayout()
        alpha_row.setSpacing(8)
        self._alpha = _ColorBar("alpha")
        self._alpha.changed.connect(self._on_alpha)
        self._alpha.released.connect(self._emit_final)
        alpha_row.addWidget(self._alpha, 1)
        self._alpha_lbl = QLabel("100%")
        self._alpha_lbl.setFixedWidth(36)
        self._alpha_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._alpha_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-family: Consolas; font-size: 11px;")
        alpha_row.addWidget(self._alpha_lbl)
        root.addLayout(alpha_row)

        bottom = QHBoxLayout()
        bottom.setSpacing(5)
        self._hex_edit = QLineEdit("#3B82F6")
        self._hex_edit.setFixedSize(84, 26)
        self._hex_edit.setMaxLength(7)
        self._hex_edit.editingFinished.connect(self._on_hex_entered)
        bottom.addWidget(self._hex_edit)

        sw_wrap = QHBoxLayout()
        sw_wrap.setSpacing(4)
        for hx in QUICK_SWATCHES:
            b = QPushButton()
            b.setFixedSize(18, 18)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(hx)
            b.setStyleSheet(
                f"QPushButton {{ background: {hx}; border: 1px solid rgba(255,255,255,0.22); border-radius: 5px; }}"
                "QPushButton:hover { border: 1.5px solid #FFFFFF; }"
            )
            b.clicked.connect(lambda _c, h=hx: self._apply_quick_hex(h))
            sw_wrap.addWidget(b)
        bottom.addStretch(1)
        bottom.addLayout(sw_wrap)
        root.addLayout(bottom)

    def set_rgba(self, rgba: list[int] | tuple[int, int, int, int]) -> None:
        self._updating = True
        r, g, b, a = [max(0, min(255, int(x))) for x in rgba]
        c = QColor(r, g, b)
        hue = c.hsvHueF()
        if hue >= 0.0:
            self._h = hue
        self._s = c.hsvSaturationF()
        self._v = c.valueF()
        self._a = a / 255.0
        self._sync_ui(r, g, b)
        self._updating = False

    def _current_rgba(self) -> list[int]:
        c = QColor.fromHsvF(self._h, self._s, self._v)
        return [c.red(), c.green(), c.blue(), int(round(self._a * 255.0))]

    def _sync_ui(self, r: int, g: int, b: int) -> None:
        self._sv.set_hsv(self._h, self._s, self._v)
        self._hue.set_value(self._h)
        self._alpha.set_value(self._a, (r, g, b))
        self._alpha_lbl.setText(f"{int(round(self._a * 100))}%")
        self._hex_edit.setText(f"#{r:02X}{g:02X}{b:02X}")

    def _emit_live(self) -> None:
        if self._updating:
            return
        rgba = self._current_rgba()
        self._sync_ui(rgba[0], rgba[1], rgba[2])
        self.colorChanged.emit(rgba, False)

    def _emit_final(self) -> None:
        if self._updating:
            return
        self.colorChanged.emit(self._current_rgba(), True)

    def _on_sv(self, s: float, v: float) -> None:
        self._s = s
        self._v = v
        self._emit_live()

    def _on_hue(self, h: float) -> None:
        self._h = min(0.999, h)
        self._emit_live()

    def _on_alpha(self, a: float) -> None:
        self._a = a
        self._emit_live()

    def _on_hex_entered(self) -> None:
        txt = self._hex_edit.text().strip()
        if not txt.startswith("#"):
            txt = "#" + txt
        c = QColor(txt)
        if not c.isValid():
            rgba = self._current_rgba()
            self._hex_edit.setText(_rgba_to_hex(rgba))
            return
        hue = c.hsvHueF()
        if hue >= 0.0:
            self._h = hue
        self._s = c.hsvSaturationF()
        self._v = c.valueF()
        rgba = self._current_rgba()
        self._sync_ui(rgba[0], rgba[1], rgba[2])
        self.colorChanged.emit(rgba, True)

    def _apply_quick_hex(self, hx: str) -> None:
        c = QColor(hx)
        hue = c.hsvHueF()
        if hue >= 0.0:
            self._h = hue
        self._s = c.hsvSaturationF()
        self._v = c.valueF()
        rgba = self._current_rgba()
        self._sync_ui(rgba[0], rgba[1], rgba[2])
        self.colorChanged.emit(rgba, True)


# ---------------------------------------------------------------------------
# Live Interactive Morph Preview
# ---------------------------------------------------------------------------
class MorphPreviewWidget(QWidget):
    def __init__(self, overlay, parent=None) -> None:
        super().__init__(parent)
        self.overlay = overlay
        self.setFixedHeight(86)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Left or right click to test ripples")

        self._cache = build_state_cache(1.5)
        self._active_state = "arrow"
        self._pts = [QPointF(p) for p in self._cache["arrow"]]
        self._ripples: list[dict] = []
        self._squish = 1.0
        self._squish_vel = 0.0
        self._pressed = False
        self._last_t = time.perf_counter()

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def set_state(self, name: str) -> None:
        if name == "auto":
            name = self.overlay.physics.active_state
        if name in self._cache:
            self._active_state = name

    def trigger_ripple(self, button: str = "left") -> None:
        cfg = self.overlay.cfg
        if cfg.presentation_mode:
            col = list(cfg.left_ripple_rgba if button == "left" else cfg.right_ripple_rgba)
        elif cfg.theme == "custom":
            col = list(cfg.custom_ripple_rgba if button == "left" else cfg.right_ripple_rgba)
        else:
            col = list(cfg.active_palette()["ripple"] if button == "left" else cfg.right_ripple_rgba)
        self._ripples.append({"p": 0.0, "col": col})
        self._squish_vel -= 3.0

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.trigger_ripple("left")
        elif event.button() == Qt.MouseButton.RightButton:
            self.trigger_ripple("right")

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = max(1e-4, min(0.05, now - self._last_t))
        self._last_t = now

        if self.overlay.cfg.forced_state == "auto":
            st = self.overlay.physics.active_state
            if st in self._cache:
                self._active_state = st

        target = self._cache[self._active_state]
        alpha = 1.0 - math.exp(-dt / 0.045)
        for i in range(len(self._pts)):
            self._pts[i] = lerp_pt(self._pts[i], target[i], alpha)

        sq_tgt = 0.86 if self._pressed else 1.0
        self._squish_vel += ((sq_tgt - self._squish) * 260.0 - self._squish_vel * 20.0) * dt
        self._squish = max(0.75, min(1.16, self._squish + self._squish_vel * dt))

        for r in self._ripples:
            r["p"] += dt / 0.48
        self._ripples = [r for r in self._ripples if r["p"] < 1.0]
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1, h - 1)

        clip = QPainterPath()
        clip.addRoundedRect(rect, 11, 11)
        p.save()
        p.setClipPath(clip)

        # Subtle dark/light split backdrop so white & black outlines both pop clearly
        p.fillRect(QRectF(0, 0, w * 0.5, h), QColor("#0F0F13"))
        p.fillRect(QRectF(w * 0.5, 0, w * 0.5, h), QColor("#18181E"))
        p.setPen(QPen(QColor(255, 255, 255, 10), 1.0))
        p.drawLine(QPointF(w * 0.5, 0), QPointF(w * 0.5, h))

        cfg = self.overlay.cfg
        palette = cfg.active_palette()
        cx, cy = w * 0.5, h * 0.5
        p.translate(cx, cy)

        # Spotlight halo preview
        if cfg.presentation_mode:
            hr = min(38.0, cfg.halo_radius * 0.95)
            hc = cfg.halo_color_rgba
            a = (hc[3] / 255.0) * cfg.halo_opacity
            g = QRadialGradient(0, 0, hr)
            g.setColorAt(0.0, QColor(hc[0], hc[1], hc[2], int(255 * a)))
            g.setColorAt(0.65, QColor(hc[0], hc[1], hc[2], int(95 * a)))
            g.setColorAt(1.0, QColor(hc[0], hc[1], hc[2], 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(0, 0), hr, hr)

        for r in self._ripples:
            eased = 1.0 - (1.0 - r["p"]) ** 2.2
            rad = 6.0 + 30.0 * eased
            cr, cg, cb, ca = r["col"]
            p.setPen(QPen(QColor(cr, cg, cb, int(ca * (1.0 - r["p"]))), 2.1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(0, 0), rad, rad)

        min_x = min(pt.x() for pt in self._pts)
        max_x = max(pt.x() for pt in self._pts)
        min_y = min(pt.y() for pt in self._pts)
        max_y = max(pt.y() for pt in self._pts)
        ox = -(min_x + max_x) * 0.5
        oy = -(min_y + max_y) * 0.5

        p.save()
        p.setOpacity(cfg.cursor_opacity)
        p.scale(self._squish, self._squish)
        p.translate(ox, oy)
        path = closed_catmull_rom_path(self._pts)

        sh = palette["shadow"]
        p.save()
        p.translate(0.7, 1.5)
        p.setPen(QPen(QColor(*sh), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(sh[0], sh[1], sh[2], int(sh[3] * 0.65)))
        p.drawPath(path)
        p.restore()

        p.setPen(QPen(QColor(*palette["outline"]), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(QColor(*palette["fill"]))
        p.drawPath(path)

        if self._active_state in ("wait", "progress"):
            t = time.perf_counter()
            start_deg = -(t * 360.0) % 360.0
            span_deg = -(90.0 + 95.0 * (0.5 + 0.5 * math.sin(t * 3.6)))
            or_, og, ob, _ = palette["outline"]
            if self._active_state == "wait":
                scx, scy, srad, sw = 0.0, 0.0, 6.2, 2.4
            else:
                scx, scy, srad, sw = 18.0, 22.0, 4.1, 2.1
                fr, fg, fb, _ = palette["fill"]
                p.setPen(QPen(QColor(or_, og, ob, 240), 1.9))
                p.setBrush(QColor(fr, fg, fb, 255))
                p.drawEllipse(QPointF(scx, scy), 7.5, 7.5)
            sr = QRectF(scx - srad, scy - srad, srad * 2, srad * 2)
            p.setPen(QPen(QColor(or_, og, ob, 55), sw * 0.85))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(sr)
            p.setPen(QPen(QColor(or_, og, ob, 255), sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(sr, int(start_deg * 16), int(span_deg * 16))
        p.restore()

        # Subtle badge text (reset translate so labels sit cleanly in widget corners)
        p.translate(-cx, -cy)
        font = p.font()
        font.setFamily("Segoe UI")
        font.setPixelSize(10)
        p.setFont(font)
        p.setPen(QColor(255, 255, 255, 110))
        p.drawText(QRectF(10, 7, 120, 16), Qt.AlignmentFlag.AlignLeft, STATE_LABELS.get(self._active_state, self._active_state))
        p.drawText(QRectF(w - 110, h - 21, 100, 14), Qt.AlignmentFlag.AlignRight, "Click to test")
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 11, 11)


# ---------------------------------------------------------------------------
# Main Vercel-Style Dark Settings Window
# ---------------------------------------------------------------------------
class SettingsWindow(QWidget):
    WIDTH = 556
    HEIGHT = 612

    def __init__(self, overlay) -> None:
        super().__init__(None)
        self.overlay = overlay
        self._drag_offset: QPoint | None = None
        self._closing = False
        self._syncing = False
        self._in_color_edit = False
        self._active_color_slot = "fill"
        self._active_spot_slot = "halo_color_rgba"

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(self.WIDTH, self.HEIGHT)
        self.setWindowTitle("Fluid Cursor Settings")

        self._style_widgets: dict[str, QWidget] = {}
        self._theme_pills: dict[str, ThemeSwatchPill] = {}
        self._color_chips: dict[str, ColorChipButton] = {}
        self._spot_chips: dict[str, ColorChipButton] = {}
        self._state_btns: dict[str, QPushButton] = {}
        self._preset_btns: dict[str, QPushButton] = {}
        self._dpi_btns: dict[str, QPushButton] = {}
        self._sliders: dict[str, tuple[QSlider, QLabel, float, str]] = {}
        self._toggles: dict[str, AnimatedToggle] = {}
        self._nav_btns: list[NavTabButton] = []

        self._apply_stylesheet()
        self._build_ui()
        self._center_on_screen()
        self.sync_from_config()

        self.setWindowOpacity(0.0)
        self._open_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._open_anim.setDuration(155)
        self._open_anim.setStartValue(0.0)
        self._open_anim.setEndValue(1.0)
        self._open_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._pos_anim = QPropertyAnimation(self, b"pos", self)
        self._pos_anim.setDuration(165)
        start_p = self.pos()
        self._pos_anim.setStartValue(QPoint(start_p.x(), start_p.y() + 10))
        self._pos_anim.setEndValue(start_p)
        self._pos_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._close_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._close_anim.setDuration(115)
        self._close_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self._close_anim.finished.connect(self._finalize_close)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        dpr = float(screen.devicePixelRatio()) if screen else 1.0
        _apply_native_frame(int(self.winId()), self.width(), self.height(), dpr)
        if self.windowOpacity() < 0.05:
            self._open_anim.start()
            self._pos_anim.start()

    def _center_on_screen(self) -> None:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.WIDTH) // 2
            y = geo.y() + (geo.height() - self.HEIGHT) // 2
            self.move(x, y)

    def _apply_stylesheet(self) -> None:
        self.setStyleSheet(f"""
            QWidget {{
                font-family: "Segoe UI";
                color: {TEXT_PRIMARY};
                font-size: 12px;
            }}
            QFrame#Shell {{
                background: {BG_BODY};
                border: 1px solid rgba(255, 255, 255, 0.11);
                border-radius: 14px;
            }}
            QFrame#Header {{
                background: {BG_HEADER};
                border-top-left-radius: 13px;
                border-top-right-radius: 13px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.07);
            }}
            QFrame#Footer {{
                background: #0D0D10;
                border-bottom-left-radius: 13px;
                border-bottom-right-radius: 13px;
                border-top: 1px solid rgba(255, 255, 255, 0.06);
            }}
            QFrame#StudioCard {{
                background: {BG_SURFACE};
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 11px;
            }}
            QFrame#RowDivider {{
                background: rgba(255, 255, 255, 0.06);
                max-height: 1px;
                min-height: 1px;
            }}
            QFrame#Segmented {{
                background: #141418;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 9px;
            }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollArea > QWidget > QWidget {{ background: transparent; }}
            QScrollBar:vertical {{
                background: transparent;
                width: 5px;
                margin: 4px 1px 4px 0px;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 0.14);
                border-radius: 2px;
                min-height: 28px;
            }}
            QScrollBar::handle:vertical:hover {{ background: rgba(255, 255, 255, 0.28); }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QPushButton#GhostBtn {{
                background: #17171C;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 8px;
                color: #E4E4E7;
                padding: 5px 11px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton#GhostBtn:hover {{
                background: #222229;
                border-color: rgba(255, 255, 255, 0.18);
                color: #FFFFFF;
            }}
            QPushButton#GhostBtn:disabled {{
                color: #5E5E68;
                background: #121216;
                border-color: rgba(255, 255, 255, 0.05);
            }}
            QPushButton#PrimaryBtn {{
                background: #FAFAFA;
                border: 1px solid #FAFAFA;
                border-radius: 8px;
                color: #09090B;
                padding: 5px 13px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton#PrimaryBtn:hover {{ background: #E4E4E7; }}
            QPushButton#SegBtn {{
                background: transparent;
                border: none;
                border-radius: 7px;
                color: {TEXT_MUTED};
                padding: 5px 12px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton#SegBtn:hover {{ color: #E4E4E7; }}
            QPushButton#SegBtn:checked {{
                background: #26262F;
                color: #FAFAFA;
            }}
            QPushButton#ChipBtn {{
                background: #141418;
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 7px;
                color: #A1A1AA;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: 500;
            }}
            QPushButton#ChipBtn:hover {{
                background: #1D1D24;
                color: #FAFAFA;
            }}
            QPushButton#ChipBtn:checked {{
                background: #FAFAFA;
                border-color: #FAFAFA;
                color: #09090B;
                font-weight: 600;
            }}
            QPushButton#IconBtn {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
            }}
            QPushButton#IconBtn:hover {{
                background: rgba(255, 255, 255, 0.08);
                border-color: rgba(255, 255, 255, 0.08);
            }}
            QPushButton#IgnorePill {{
                background: #1A1A21;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 11px;
                color: #E4E4E7;
                padding: 3px 9px;
                font-size: 11px;
            }}
            QPushButton#IgnorePill:hover {{
                border-color: #EF4444;
                color: #FCA5A5;
            }}
            QSlider::groove:horizontal {{
                background: rgba(255, 255, 255, 0.11);
                height: 4px;
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: #FAFAFA;
                height: 4px;
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #FAFAFA;
                border: 2px solid #09090B;
                width: 12px;
                height: 12px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            QSlider::handle:horizontal:hover {{
                background: #3B82F6;
            }}
            QLineEdit {{
                background: #0F0F13;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 7px;
                color: #FAFAFA;
                padding: 4px 8px;
                font-family: Consolas;
                font-size: 11px;
            }}
            QLineEdit:focus {{ border-color: rgba(255, 255, 255, 0.34); }}
        """)

    # -----------------------------------------------------------------------
    # Layout Helpers
    # -----------------------------------------------------------------------
    def _make_divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("RowDivider")
        return line

    def _make_row(
        self,
        icon_name: str,
        title: str,
        control: QWidget,
        subtitle: str = "",
        icon_color: str = TEXT_MUTED,
    ) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(2, 9, 2, 9)
        h.setSpacing(11)

        ic = IconWidget(icon_name, 16, icon_color)
        h.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(1)
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 12px; font-weight: 500;")
        text_box.addWidget(lbl)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setStyleSheet(f"color: {TEXT_DIM}; font-size: 10.5px;")
            text_box.addWidget(sub)
        h.addLayout(text_box, 1)
        h.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return w

    def _make_slider_row(
        self,
        field_name: str,
        icon_name: str,
        title: str,
        lo: float,
        hi: float,
        scale_mul: float,
        fmt: str,
    ) -> QWidget:
        wrap = QWidget()
        h = QHBoxLayout(wrap)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)

        sl = QSlider(Qt.Orientation.Horizontal)
        sl.setFixedWidth(156)
        sl.setRange(int(round(lo * scale_mul)), int(round(hi * scale_mul)))
        sl.setCursor(Qt.CursorShape.PointingHandCursor)

        val_lbl = QLabel()
        val_lbl.setFixedWidth(52)
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val_lbl.setStyleSheet(
            f"color: #D4D4D8; font-family: Consolas; font-size: 11px; "
            f"background: #141418; border: 1px solid rgba(255,255,255,0.07); "
            f"border-radius: 6px; padding: 2px 5px;"
        )

        self._sliders[field_name] = (sl, val_lbl, scale_mul, fmt)

        def _on_val(raw: int, fn=field_name, sm=scale_mul, f=fmt, vl=val_lbl) -> None:
            v = raw / sm
            vl.setText(self._fmt_value(v, f))
            if not self._syncing:
                self.overlay.set_live_param(fn, v, save_immediately=False)

        def _on_rel(fn=field_name, sm=scale_mul, s=sl) -> None:
            if not self._syncing:
                self.overlay.set_live_param(fn, s.value() / sm, save_immediately=True)

        sl.valueChanged.connect(_on_val)
        sl.sliderReleased.connect(_on_rel)

        h.addWidget(sl)
        h.addWidget(val_lbl)
        return self._make_row(icon_name, title, wrap)

    @staticmethod
    def _fmt_value(val: float, fmt: str) -> str:
        if fmt == "%":
            return f"{int(round(val * 100))}%"
        return fmt.format(val)

    def _make_toggle_row(
        self, field_name: str, icon_name: str, title: str, subtitle: str = "", on_change=None
    ) -> QWidget:
        tog = AnimatedToggle()
        self._toggles[field_name] = tog
        if on_change is not None:
            tog.toggled.connect(lambda v: (not self._syncing) and on_change(v))
        else:
            tog.toggled.connect(
                lambda v, fn=field_name: (not self._syncing) and self.overlay.set_toggle(fn, v)
            )
        return self._make_row(icon_name, title, tog, subtitle=subtitle)

    def _make_scroll_page(self) -> tuple[QScrollArea, QVBoxLayout]:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(6)
        scroll.setWidget(inner)
        return scroll, lay

    # -----------------------------------------------------------------------
    # Build UI
    # -----------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        shell = QFrame()
        shell.setObjectName("Shell")
        outer.addWidget(shell)

        root = QVBoxLayout(shell)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Top Vercel-Style Toolbar (matches uploaded reference) ----
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(68)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 7, 12, 7)
        hl.setSpacing(4)

        # Brand mark on left (subtle)
        brand = QLabel()
        brand.setFixedSize(26, 26)
        brand.setPixmap(make_icon("pointer", 18, "#FAFAFA", 2.0).pixmap(18, 18))
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.setToolTip(f"Fluid Cursor v{__version__}")
        hl.addWidget(brand)
        hl.addStretch(1)

        tab_defs = [
            ("palette", "Style"),
            ("wind", "Motion"),
            ("sparkle", "Spotlight"),
            ("sliders", "System"),
            ("download", "Updates"),
        ]
        for idx, (icon_n, label) in enumerate(tab_defs):
            btn = NavTabButton(icon_n, label)
            btn.clicked.connect(lambda _c, i=idx: self.switch_tab(i))
            self._nav_btns.append(btn)
            hl.addWidget(btn)

        hl.addStretch(1)

        self._pause_btn = QPushButton()
        self._pause_btn.setObjectName("IconBtn")
        self._pause_btn.setFixedSize(30, 30)
        self._pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_btn.setToolTip("Pause / Resume")
        self._pause_btn.clicked.connect(self.overlay.toggle_pause)
        hl.addWidget(self._pause_btn)

        close_btn = QPushButton()
        close_btn.setObjectName("IconBtn")
        close_btn.setFixedSize(30, 30)
        close_btn.setIcon(make_icon("close", 15, "#A1A1AA", 2.0))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setToolTip("Close")
        close_btn.clicked.connect(self.close)
        hl.addWidget(close_btn)

        root.addWidget(header)

        # ---- Stacked Pages ----
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_style_page())
        self._stack.addWidget(self._build_motion_page())
        self._stack.addWidget(self._build_spotlight_page())
        self._stack.addWidget(self._build_system_page())
        self._stack.addWidget(self._build_updates_page())
        root.addWidget(self._stack, 1)

        # ---- Slim Footer ----
        footer = QFrame()
        footer.setObjectName("Footer")
        footer.setFixedHeight(44)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(20, 0, 16, 0)
        fl.setSpacing(8)

        ver_lbl = QLabel(f"v{__version__}")
        ver_lbl.setStyleSheet(f"color: {TEXT_DIM}; font-family: Consolas; font-size: 11px;")
        fl.addWidget(ver_lbl)

        self._footer_hotkey = QLabel("Reset: Ctrl+Alt+Q")
        self._footer_hotkey.setStyleSheet(f"color: {TEXT_DIM}; font-size: 11px;")
        fl.addWidget(self._footer_hotkey)
        fl.addStretch(1)

        reset_btn = QPushButton("Reset")
        reset_btn.setObjectName("GhostBtn")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self.overlay.reset_config)
        fl.addWidget(reset_btn)

        quit_btn = QPushButton("Quit")
        quit_btn.setObjectName("GhostBtn")
        quit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quit_btn.clicked.connect(self._quit_app)
        fl.addWidget(quit_btn)

        root.addWidget(footer)
        self.switch_tab(0)

    # ---- Page 0: Style (Themes + Inline Custom Color Studio + Opacity + Size + Shapes) ----
    def _build_style_page(self) -> QWidget:
        scroll, lay = self._make_scroll_page()

        self._preview = MorphPreviewWidget(self.overlay)
        lay.addWidget(self._preview)

        # Theme cards row
        th_row = QHBoxLayout()
        th_row.setSpacing(6)
        for key, label in (("dark", "Dark"), ("light", "Light"), ("frost", "Frost"), ("accent", "Accent"), ("custom", "Custom")):
            pill = ThemeSwatchPill(key, label)
            if key == "custom":
                pill.clicked.connect(lambda _c: self._on_select_custom_theme())
            else:
                pill.clicked.connect(lambda _c, k=key: self.overlay.set_theme(k))
            self._theme_pills[key] = pill
            th_row.addWidget(pill)
        lay.addLayout(th_row)

        # Custom Color Slot Selector + Inline Color Studio
        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        for slot, label in (("fill", "Fill"), ("outline", "Outline"), ("shadow", "Shadow"), ("ripple", "Ring")):
            chip = ColorChipButton(label, [255, 255, 255, 255])
            chip.clicked.connect(lambda _c, s=slot: self._select_color_slot(s))
            self._color_chips[slot] = chip
            chip_row.addWidget(chip)
        lay.addLayout(chip_row)

        self._style_studio = ColorStudioWidget()
        self._style_studio.colorChanged.connect(self._on_style_color_changed)
        lay.addWidget(self._style_studio)

        lay.addSpacing(2)
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("cursor_opacity", "sun", "Opacity", 0.25, 1.0, 100.0, "%"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("cursor_scale", "resize", "Size", 0.7, 2.0, 100.0, "{:.2f}×"))
        lay.addWidget(self._make_divider())

        # Compact shapes row
        sh_head = QHBoxLayout()
        sh_head.setContentsMargins(2, 6, 2, 2)
        sh_head.setSpacing(8)
        sh_head.addWidget(IconWidget("pointer", 14, TEXT_MUTED))
        sh_lbl = QLabel("Shape")
        sh_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; font-weight: 600;")
        sh_head.addWidget(sh_lbl)
        sh_head.addStretch(1)
        lay.addLayout(sh_head)

        names = ["auto", *list_states()]
        for start in range(0, len(names), 7):
            row = QHBoxLayout()
            row.setSpacing(5)
            for name in names[start : start + 7]:
                btn = QPushButton(STATE_LABELS.get(name, name))
                btn.setObjectName("ChipBtn")
                btn.setCheckable(True)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(lambda _c, n=name: self._on_pick_state(n))
                self._state_btns[name] = btn
                row.addWidget(btn)
            lay.addLayout(row)

        lay.addStretch(1)
        return scroll

    # ---- Page 1: Motion ----
    def _build_motion_page(self) -> QWidget:
        scroll, lay = self._make_scroll_page()

        # Centered segmented preset control (like the screenshot's Recording | Editing pill)
        seg_wrap = QHBoxLayout()
        seg_wrap.addStretch(1)
        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        for key, label in (("snappy", "Snappy"), ("liquid", "Liquid"), ("subtle", "Subtle")):
            btn = QPushButton(label)
            btn.setObjectName("SegBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c, k=key: self.overlay.apply_preset(k))
            self._preset_btns[key] = btn
            sl.addWidget(btn)
        seg_wrap.addWidget(seg)
        seg_wrap.addStretch(1)
        lay.addLayout(seg_wrap)
        lay.addSpacing(8)

        lay.addWidget(self._make_slider_row("stretchiness", "wind", "Stretch", 0.2, 2.5, 100.0, "{:.2f}×"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("morph_speed", "zap", "Snap Speed", 0.3, 2.5, 100.0, "{:.2f}×"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("threshold_speed", "gauge", "Melt Threshold", 50.0, 700.0, 1.0, "{:.0f} px"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("blur_strength", "blur", "Motion Blur", 0.0, 2.0, 100.0, "{:.2f}×"))
        lay.addWidget(self._make_divider())
        lay.addSpacing(6)

        lay.addWidget(self._make_toggle_row("click_squish", "mouse", "Click Squish"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_toggle_row("click_ripple", "ring", "Click Ring"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_toggle_row("auto_state", "pointer", "Auto Shapes"))
        lay.addStretch(1)
        return scroll

    # ---- Page 2: Spotlight ----
    def _build_spotlight_page(self) -> QWidget:
        scroll, lay = self._make_scroll_page()

        preview_btn = QPushButton("Test Ripple")
        preview_btn.setObjectName("GhostBtn")
        preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        preview_btn.clicked.connect(self._test_spotlight_ripple)

        lay.addWidget(self._make_toggle_row("presentation_mode", "sparkle", "Spotlight Mode", "Glow + L/R click rings"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("halo_radius", "circle", "Glow Size", 10.0, 64.0, 1.0, "{:.0f} px"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_slider_row("halo_opacity", "sun", "Glow Opacity", 0.05, 0.75, 100.0, "%"))
        lay.addWidget(self._make_divider())
        lay.addSpacing(4)

        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        for field_name, label in (
            ("halo_color_rgba", "Glow"),
            ("left_ripple_rgba", "Left Click"),
            ("right_ripple_rgba", "Right Click"),
        ):
            chip = ColorChipButton(label, [255, 255, 255, 255])
            chip.clicked.connect(lambda _c, fn=field_name: self._select_spot_slot(fn))
            self._spot_chips[field_name] = chip
            chip_row.addWidget(chip)
        lay.addLayout(chip_row)

        self._spot_studio = ColorStudioWidget()
        self._spot_studio.colorChanged.connect(self._on_spot_color_changed)
        lay.addWidget(self._spot_studio)

        lay.addSpacing(4)
        lay.addWidget(self._make_row("ring", "Preview Ripples", preview_btn))
        lay.addStretch(1)
        return scroll

    # ---- Page 3: System ----
    def _build_system_page(self) -> QWidget:
        scroll, lay = self._make_scroll_page()

        lay.addWidget(
            self._make_toggle_row(
                "startup",
                "power",
                "Start with Windows",
                on_change=self._on_startup_toggle,
            )
        )
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_toggle_row("auto_hide", "eye_off", "Auto-Hide Fullscreen"))
        lay.addWidget(self._make_divider())
        lay.addWidget(self._make_toggle_row("smart_custom_cursor", "shield", "Yield Custom Cursors"))
        lay.addWidget(self._make_divider())

        # Multi-monitor DPI with inline segmented mode switcher
        dpi_seg = QFrame()
        dpi_seg.setObjectName("Segmented")
        ds = QHBoxLayout(dpi_seg)
        ds.setContentsMargins(2, 2, 2, 2)
        ds.setSpacing(2)
        for mode, label in (("effective", "Scale"), ("raw", "Physical")):
            b = QPushButton(label)
            b.setObjectName("SegBtn")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, m=mode: self.overlay.set_dpi_scaling(mode=m))
            self._dpi_btns[mode] = b
            ds.addWidget(b)
        self._dpi_info = QLabel("96 DPI · 60 Hz")
        self._dpi_info.setContentsMargins(29, 0, 0, 2)
        self._dpi_info.setStyleSheet(f"color: {TEXT_DIM}; font-size: 10.5px;")
        lay.addWidget(self._make_toggle_row("dpi_scaling", "monitor", "Multi-Monitor DPI"))
        lay.addWidget(self._make_row("globe", "DPI Mode", dpi_seg))
        lay.addWidget(self._dpi_info)
        lay.addWidget(self._make_divider())

        # Browser hand detect (compact inline buttons)
        lay.addWidget(self._make_toggle_row("learn_browser_grab", "hand", "Browser Grab Detect"))
        learn_btns = QHBoxLayout()
        learn_btns.setSpacing(6)
        b_grab = QPushButton("Learn Grab")
        b_grab.setObjectName("GhostBtn")
        b_grab.setCursor(Qt.CursorShape.PointingHandCursor)
        b_grab.clicked.connect(lambda: self._start_learn("grab"))
        b_drag = QPushButton("Learn Drag")
        b_drag.setObjectName("GhostBtn")
        b_drag.setCursor(Qt.CursorShape.PointingHandCursor)
        b_drag.clicked.connect(lambda: self._start_learn("grabbing"))
        b_clr = QPushButton()
        b_clr.setObjectName("GhostBtn")
        b_clr.setIcon(make_icon("trash", 13, "#A1A1AA", 1.8))
        b_clr.setFixedWidth(34)
        b_clr.setToolTip("Clear learned hands")
        b_clr.setCursor(Qt.CursorShape.PointingHandCursor)
        b_clr.clicked.connect(self._clear_learn)
        learn_btns.addWidget(b_grab)
        learn_btns.addWidget(b_drag)
        learn_btns.addWidget(b_clr)
        self._learn_status = QLabel("0 grab · 0 drag")
        self._learn_status.setContentsMargins(29, 0, 0, 2)
        self._learn_status.setStyleSheet(f"color: {TEXT_DIM}; font-size: 10.5px;")
        lw = QWidget()
        lw.setLayout(learn_btns)
        learn_btns.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._make_row("mouse", "Capture Hand", lw))
        lay.addWidget(self._learn_status)
        lay.addWidget(self._make_divider())

        # Ignore list (compact)
        ig_in_row = QHBoxLayout()
        ig_in_row.setSpacing(6)
        self._ignore_edit = QLineEdit()
        self._ignore_edit.setPlaceholderText("figma, obs, valorant…")
        self._ignore_edit.setFixedWidth(160)
        self._ignore_edit.returnPressed.connect(self._add_ignore)
        ig_add = QPushButton("Add")
        ig_add.setObjectName("GhostBtn")
        ig_add.setCursor(Qt.CursorShape.PointingHandCursor)
        ig_add.clicked.connect(self._add_ignore)
        ig_in_row.addWidget(self._ignore_edit)
        ig_in_row.addWidget(ig_add)
        ig_w = QWidget()
        ig_in_row.setContentsMargins(0, 0, 0, 0)
        ig_w.setLayout(ig_in_row)
        lay.addWidget(self._make_row("ban", "Ignore List", ig_w))

        self._ignore_chips_lay = QHBoxLayout()
        self._ignore_chips_lay.setSpacing(5)
        self._ignore_chips_lay.setContentsMargins(26, 0, 0, 4)
        lay.addLayout(self._ignore_chips_lay)
        lay.addWidget(self._make_divider())

        # Admin mode & config folder
        self._uiaccess_btn = QPushButton("Enable")
        self._uiaccess_btn.setObjectName("GhostBtn")
        self._uiaccess_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._uiaccess_btn.clicked.connect(self.overlay.trigger_uiaccess)
        lay.addWidget(self._make_row("shield", "Above Alt+Tab", self._uiaccess_btn))
        lay.addWidget(self._make_divider())

        cfg_btn = QPushButton("Open Folder")
        cfg_btn.setObjectName("GhostBtn")
        cfg_btn.setIcon(make_icon("folder", 13, "#D4D4D8", 1.8))
        cfg_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cfg_btn.clicked.connect(self.overlay.open_config_folder)
        lay.addWidget(self._make_row("folder", "Config File", cfg_btn))

        lay.addStretch(1)
        return scroll

    # ---- Page 4: Updates ----
    def _build_updates_page(self) -> QWidget:
        scroll, lay = self._make_scroll_page()

        card = QFrame()
        card.setObjectName("StudioCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 16, 16, 16)
        cl.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        self._upd_icon = IconWidget("download", 20, "#FAFAFA")
        top.addWidget(self._upd_icon)

        meta = QVBoxLayout()
        meta.setSpacing(1)
        self._upd_title = QLabel(f"Fluid Cursor v{__version__}")
        self._upd_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #FAFAFA;")
        self._upd_sub = QLabel("Ready to check GitHub Releases")
        self._upd_sub.setStyleSheet(f"font-size: 11px; color: {TEXT_MUTED};")
        meta.addWidget(self._upd_title)
        meta.addWidget(self._upd_sub)
        top.addLayout(meta, 1)

        self._upd_badge = QLabel("CURRENT")
        self._upd_badge.setStyleSheet(
            "background: #1F1F26; color: #A1A1AA; border: 1px solid rgba(255,255,255,0.09); "
            "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
        )
        top.addWidget(self._upd_badge, 0, Qt.AlignmentFlag.AlignTop)
        cl.addLayout(top)

        self._upd_notes = QLabel("")
        self._upd_notes.setWordWrap(True)
        self._upd_notes.setStyleSheet(
            f"color: #D4D4D8; font-size: 11px; background: #0E0E12; "
            f"border: 1px solid rgba(255,255,255,0.06); border-radius: 8px; padding: 9px;"
        )
        self._upd_notes.hide()
        cl.addWidget(self._upd_notes)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self._check_btn = QPushButton("Check Now")
        self._check_btn.setObjectName("GhostBtn")
        self._check_btn.setIcon(make_icon("refresh", 13, "#E4E4E7", 1.9))
        self._check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._check_btn.clicked.connect(lambda: self.overlay.check_for_updates(manual=True))
        btn_row.addWidget(self._check_btn)

        self._dl_btn = QPushButton("Download Update")
        self._dl_btn.setObjectName("PrimaryBtn")
        self._dl_btn.setIcon(make_icon("external", 13, "#09090B", 2.0))
        self._dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dl_btn.clicked.connect(self._open_update_url)
        self._dl_btn.hide()
        btn_row.addWidget(self._dl_btn)

        btn_row.addStretch(1)
        rel_btn = QPushButton("Releases")
        rel_btn.setObjectName("GhostBtn")
        rel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rel_btn.clicked.connect(lambda: open_url(LATEST_RELEASE_PAGE))
        btn_row.addWidget(rel_btn)
        cl.addLayout(btn_row)

        lay.addWidget(card)
        lay.addSpacing(8)

        lay.addWidget(self._make_toggle_row("check_updates", "refresh", "Auto-Check on Launch"))
        lay.addWidget(self._make_divider())

        hk = QLabel("Ctrl + Alt + Q")
        hk.setStyleSheet(
            "background: #17171C; border: 1px solid rgba(255,255,255,0.12); "
            "border-radius: 6px; padding: 3px 9px; font-family: Consolas; font-size: 11px; color: #FAFAFA;"
        )
        lay.addWidget(self._make_row("keyboard", "Emergency Reset", hk))
        lay.addStretch(1)
        return scroll

    # -----------------------------------------------------------------------
    # Actions & Live Sync
    # -----------------------------------------------------------------------
    def switch_tab(self, index: int) -> None:
        index = max(0, min(len(self._nav_btns) - 1, index))
        self._stack.setCurrentIndex(index)
        for i, b in enumerate(self._nav_btns):
            b.setChecked(i == index)

    def _on_select_custom_theme(self) -> None:
        self.overlay.seed_custom_from_current()
        self._select_color_slot(self._active_color_slot)

    def _select_color_slot(self, slot: str) -> None:
        self._active_color_slot = slot
        for k, chip in self._color_chips.items():
            chip.setChecked(k == slot)
        pal = self.overlay.cfg.active_palette()
        self._style_studio.set_rgba(list(pal[slot]))

    def _on_style_color_changed(self, rgba: list[int], save_now: bool) -> None:
        if self._syncing:
            return
        self._in_color_edit = not save_now
        self.overlay.set_custom_color(self._active_color_slot, rgba, save_immediately=save_now)
        self._in_color_edit = False

    def _select_spot_slot(self, field_name: str) -> None:
        self._active_spot_slot = field_name
        for k, chip in self._spot_chips.items():
            chip.setChecked(k == field_name)
        self._spot_studio.set_rgba(getattr(self.overlay.cfg, field_name))

    def _on_spot_color_changed(self, rgba: list[int], save_now: bool) -> None:
        if self._syncing:
            return
        self._in_color_edit = not save_now
        self.overlay.set_color_rgba(self._active_spot_slot, rgba, save_immediately=save_now)
        self._in_color_edit = False

    def _on_pick_state(self, name: str) -> None:
        self._preview.set_state(name)
        self.overlay.set_forced_state(name)

    def _test_spotlight_ripple(self) -> None:
        self.switch_tab(0)
        self._preview.trigger_ripple("left")
        QTimer.singleShot(210, lambda: self._preview.trigger_ripple("right"))

    def _on_startup_toggle(self, enabled: bool) -> None:
        self.overlay.set_startup("on" if enabled else "off")
        self.sync_from_config()

    def _start_learn(self, kind: str) -> None:
        def _cb(status: str, msg: str) -> None:
            if not self._closing:
                color = ACCENT_GREEN if status == "done" else (ACCENT_AMBER if status == "error" else TEXT_MUTED)
                self._learn_status.setStyleSheet(f"color: {color}; font-size: 10.5px;")
                self._learn_status.setText(msg)

        ok, msg = self.overlay.start_signature_learn(kind, on_update=_cb)
        if not ok:
            _cb("error", msg)

    def _clear_learn(self) -> None:
        self.overlay.clear_learned_signatures()
        self._learn_status.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10.5px;")
        self._learn_status.setText("Cleared.")

    def _add_ignore(self) -> None:
        pat = self._ignore_edit.text().strip()
        if pat:
            self.overlay.manage_ignore("add", pat)
            self._ignore_edit.clear()

    def _remove_ignore(self, pat: str) -> None:
        self.overlay.manage_ignore("remove", pat)

    def _open_update_url(self) -> None:
        info = self.overlay.get_update_info()
        url = info.release_url if info else LATEST_RELEASE_PAGE
        open_url(url)

    def _quit_app(self) -> None:
        self.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def sync_from_config(self) -> None:
        if self._closing:
            return
        self._syncing = True
        cfg = self.overlay.cfg
        st = self.overlay.get_status_dict()

        # Pause icon
        paused = self.overlay.is_paused
        self._pause_btn.setIcon(make_icon("play" if paused else "pause", 15, ACCENT_AMBER if paused else "#A1A1AA", 2.0))
        self._pause_btn.setToolTip("Resume" if paused else "Pause")

        # Themes + color chips
        for k, pill in self._theme_pills.items():
            pill.setChecked(cfg.theme == k)
            if k == "custom":
                pill.set_palette(
                    {
                        "fill": tuple(cfg.custom_fill_rgba),
                        "outline": tuple(cfg.custom_outline_rgba),
                        "shadow": tuple(cfg.custom_shadow_rgba),
                        "ripple": tuple(cfg.custom_ripple_rgba),
                    }
                )

        pal = cfg.active_palette()
        for slot, chip in self._color_chips.items():
            chip.set_rgba(list(pal[slot]))
            chip.setChecked(slot == self._active_color_slot)
        if not self._in_color_edit and not self._style_studio.hasFocus():
            self._style_studio.set_rgba(list(pal[self._active_color_slot]))

        for fn, chip in self._spot_chips.items():
            chip.set_rgba(getattr(cfg, fn))
            chip.setChecked(fn == self._active_spot_slot)
        if not self._in_color_edit and not self._spot_studio.hasFocus():
            self._spot_studio.set_rgba(getattr(cfg, self._active_spot_slot))

        # Sliders
        for fn, (sl, lbl, mul, fmt) in self._sliders.items():
            val = float(getattr(cfg, fn))
            sl.setValue(int(round(val * mul)))
            lbl.setText(self._fmt_value(val, fmt))

        # Toggles
        for fn, tog in self._toggles.items():
            if fn == "startup":
                tog.set_checked_silent(get_startup_status().startswith("ON"))
            else:
                tog.set_checked_silent(bool(getattr(cfg, fn)))

        # State pills
        for name, btn in self._state_btns.items():
            btn.setChecked(cfg.forced_state == name)

        # Preset pills
        for key, btn in self._preset_btns.items():
            if key == "snappy":
                match = abs(cfg.stretchiness - 1.0) < 0.05 and abs(cfg.morph_speed - 1.15) < 0.05
            elif key == "liquid":
                match = abs(cfg.stretchiness - 1.65) < 0.05 and abs(cfg.morph_speed - 0.85) < 0.05
            else:
                match = abs(cfg.stretchiness - 0.65) < 0.05 and abs(cfg.morph_speed - 1.3) < 0.05
            btn.setChecked(match)

        # DPI
        for mode, btn in self._dpi_btns.items():
            btn.setChecked(cfg.dpi_mode == mode)
            btn.setEnabled(cfg.dpi_scaling)
        self._dpi_info.setText(
            f"{st['monitor_dpi']} DPI · Qt {st['qt_dpr']:.2f}× · {st['refresh_hz']:.0f} Hz · Scale {st['dpi_factor']:.2f}×"
        )

        # Learned grab count
        if self.overlay._learn_session is None:
            self._learn_status.setText(
                f"{len(cfg.learned_grab_hashes)} grab · {len(cfg.learned_grabbing_hashes)} drag"
            )

        # Ignore chips
        while self._ignore_chips_lay.count():
            item = self._ignore_chips_lay.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for pat in cfg.ignore_apps[:6]:
            chip = QPushButton(f"{pat}  ×")
            chip.setObjectName("IgnorePill")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _c, p=pat: self._remove_ignore(p))
            self._ignore_chips_lay.addWidget(chip)
        self._ignore_chips_lay.addStretch(1)

        # UIAccess
        in_ua = has_uiaccess() and get_window_band(int(self.overlay.winId())) == ZBID_UIACCESS
        self._uiaccess_btn.setText("Active" if in_ua else "Enable")
        self._uiaccess_btn.setEnabled(not in_ua)

        # Updates
        upd = self.overlay.get_update_info()
        checking = self.overlay.is_checking_updates
        self._check_btn.setEnabled(not checking)
        self._check_btn.setText("Checking…" if checking else "Check Now")
        if checking:
            self._upd_sub.setText("Checking GitHub Releases…")
            self._upd_badge.setText("CHECKING")
        elif upd is None:
            self._upd_sub.setText("Not checked yet")
            self._upd_badge.setText("CURRENT")
            self._dl_btn.hide()
            self._upd_notes.hide()
            self._nav_btns[4].set_badge(False)
        elif upd.error:
            self._upd_sub.setText(upd.error)
            self._upd_badge.setText("OFFLINE")
            self._upd_badge.setStyleSheet(
                "background: #1F1F26; color: #F59E0B; border: 1px solid rgba(245,158,11,0.3); "
                "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
            )
            self._dl_btn.hide()
            self._upd_notes.hide()
            self._nav_btns[4].set_badge(False)
        elif upd.has_update:
            size_txt = f" · {format_bytes(upd.asset_size_bytes)}" if upd.asset_size_bytes else ""
            self._upd_title.setText(f"v{upd.latest_version} available")
            self._upd_sub.setText(f"You have v{upd.current_version}{size_txt}")
            self._upd_badge.setText("UPDATE")
            self._upd_badge.setStyleSheet(
                "background: rgba(59,130,246,0.18); color: #60A5FA; border: 1px solid rgba(59,130,246,0.45); "
                "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
            )
            self._upd_icon.set_icon("download", ACCENT_BLUE)
            self._dl_btn.show()
            if upd.notes:
                self._upd_notes.setText(upd.notes)
                self._upd_notes.show()
            self._nav_btns[4].set_badge(True)
        else:
            self._upd_title.setText(f"Fluid Cursor v{__version__}")
            self._upd_sub.setText(f"Up to date ({upd.published_at})" if upd.published_at else "Up to date")
            self._upd_badge.setText("LATEST")
            self._upd_badge.setStyleSheet(
                "background: rgba(34,197,94,0.14); color: #4ADE80; border: 1px solid rgba(34,197,94,0.35); "
                "border-radius: 6px; padding: 3px 8px; font-size: 10px; font-weight: 700;"
            )
            self._upd_icon.set_icon("check", ACCENT_GREEN)
            self._dl_btn.hide()
            self._upd_notes.hide()
            self._nav_btns[4].set_badge(False)

        self._syncing = False

    # -----------------------------------------------------------------------
    # Dragging & Animated Close (Releases All RAM)
    # -----------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 68:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None

    def closeEvent(self, event) -> None:
        if self._closing:
            super().closeEvent(event)
            return
        event.ignore()
        self._closing = True
        self._preview.stop()
        self._open_anim.stop()
        self._pos_anim.stop()
        self._close_anim.setStartValue(self.windowOpacity())
        self._close_anim.setEndValue(0.0)
        self._close_anim.start()

    def _finalize_close(self) -> None:
        self.overlay._on_settings_closed()
        super().close()
        self.deleteLater()
