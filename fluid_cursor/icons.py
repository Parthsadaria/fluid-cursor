"""Crisp offline monochrome line icons drawn via QPainter (zero external files)."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _stroke(painter: QPainter, color: QColor, width: float = 1.75) -> None:
    pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def draw_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: QColor | str = "#E4E4E7",
    stroke_width: float = 1.75,
) -> None:
    """Draws a named 24x24 vector icon crisply inside rect."""
    c = QColor(color) if isinstance(color, str) else color
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    side = min(rect.width(), rect.height())
    ox = rect.x() + (rect.width() - side) * 0.5
    oy = rect.y() + (rect.height() - side) * 0.5
    painter.translate(ox, oy)
    painter.scale(side / 24.0, side / 24.0)
    _stroke(painter, c, stroke_width)

    if name == "palette":
        painter.drawEllipse(QRectF(3, 3, 18, 18))
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        for px, py in ((9, 8.5), (14.5, 8), (8, 14), (15.5, 13.5)):
            painter.drawEllipse(QPointF(px, py), 1.45, 1.45)

    elif name == "wind":
        p = QPainterPath()
        p.moveTo(3, 8.5)
        p.lineTo(14.5, 8.5)
        p.arcTo(QRectF(12.5, 4.0, 4.5, 4.5), -90, 220)
        p.moveTo(3, 12.5)
        p.lineTo(18.5, 12.5)
        p.arcTo(QRectF(16.0, 12.5, 4.5, 4.5), 90, -210)
        p.moveTo(3, 16.5)
        p.lineTo(11.0, 16.5)
        painter.drawPath(p)

    elif name == "sparkle":
        p = QPainterPath()
        p.moveTo(12, 3)
        p.quadTo(12, 11.2, 20.5, 12)
        p.quadTo(12, 12.8, 12, 21)
        p.quadTo(12, 12.8, 3.5, 12)
        p.quadTo(12, 11.2, 12, 3)
        painter.drawPath(p)

    elif name == "sliders":
        for x, y in ((6, 14), (12, 8), (18, 15)):
            painter.drawLine(QPointF(x, 4), QPointF(x, y - 2.3))
            painter.drawLine(QPointF(x, y + 2.3), QPointF(x, 20))
            painter.drawEllipse(QPointF(x, y), 2.1, 2.1)

    elif name == "download":
        painter.drawLine(QPointF(12, 4), QPointF(12, 14.5))
        p = QPainterPath()
        p.moveTo(7.5, 10.5)
        p.lineTo(12, 15.0)
        p.lineTo(16.5, 10.5)
        painter.drawPath(p)
        p2 = QPainterPath()
        p2.moveTo(4.5, 15.5)
        p2.lineTo(4.5, 18.5)
        p2.quadTo(4.5, 20, 6, 20)
        p2.lineTo(18, 20)
        p2.quadTo(19.5, 20, 19.5, 18.5)
        p2.lineTo(19.5, 15.5)
        painter.drawPath(p2)

    elif name == "droplet":
        p = QPainterPath()
        p.moveTo(12, 3.2)
        p.cubicTo(12, 3.2, 5.5, 10.5, 5.5, 14.6)
        p.arcTo(QRectF(5.5, 8.2, 13.0, 13.0), 180, 180)
        p.cubicTo(18.5, 10.5, 12, 3.2, 12, 3.2)
        painter.drawPath(p)

    elif name == "square":
        painter.drawRoundedRect(QRectF(4.5, 4.5, 15, 15), 4, 4)

    elif name == "circle":
        painter.drawEllipse(QRectF(4.5, 4.5, 15, 15))

    elif name == "ring":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawEllipse(QRectF(8.5, 8.5, 7, 7))

    elif name == "sun":
        painter.drawEllipse(QRectF(8, 8, 8, 8))
        for deg in range(0, 360, 45):
            import math
            r = math.radians(deg)
            painter.drawLine(
                QPointF(12 + math.cos(r) * 6.5, 12 + math.sin(r) * 6.5),
                QPointF(12 + math.cos(r) * 9.0, 12 + math.sin(r) * 9.0),
            )

    elif name == "resize":
        p = QPainterPath()
        p.moveTo(14.5, 4.5)
        p.lineTo(19.5, 4.5)
        p.lineTo(19.5, 9.5)
        p.moveTo(19.5, 4.5)
        p.lineTo(13.5, 10.5)
        p.moveTo(9.5, 19.5)
        p.lineTo(4.5, 19.5)
        p.lineTo(4.5, 14.5)
        p.moveTo(4.5, 19.5)
        p.lineTo(10.5, 13.5)
        painter.drawPath(p)

    elif name == "zap":
        p = QPainterPath()
        p.moveTo(13, 3)
        p.lineTo(5.5, 13.5)
        p.lineTo(11.5, 13.5)
        p.lineTo(10.5, 21)
        p.lineTo(18.5, 10.5)
        p.lineTo(12.5, 10.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "gauge":
        painter.drawArc(QRectF(4, 5, 16, 16), 210 * 16, -240 * 16)
        painter.drawLine(QPointF(12, 13.5), QPointF(16.2, 9.2))
        painter.setBrush(c)
        painter.drawEllipse(QPointF(12, 13.5), 1.4, 1.4)

    elif name == "blur":
        for x, y1, y2 in ((6, 6, 18), (11, 4.5, 19.5), (16, 7.5, 16.5), (20, 10, 14)):
            painter.drawLine(QPointF(x, y1), QPointF(x, y2))

    elif name == "pointer":
        p = QPainterPath()
        p.moveTo(6, 4)
        p.lineTo(18.5, 12)
        p.lineTo(12.5, 13.3)
        p.lineTo(9.2, 19.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "hand":
        p = QPainterPath()
        p.moveTo(8, 11.5)
        p.lineTo(8, 6.2)
        p.moveTo(11, 10.5)
        p.lineTo(11, 4.5)
        p.moveTo(14, 10.5)
        p.lineTo(14, 5.5)
        p.moveTo(17, 12)
        p.lineTo(17, 8)
        p.moveTo(8, 11.5)
        p.lineTo(5.6, 13)
        p.lineTo(8.5, 19.2)
        p.lineTo(15.2, 19.2)
        p.quadTo(17.4, 19, 17, 12)
        painter.drawPath(p)

    elif name == "eye_off":
        p = QPainterPath()
        p.moveTo(3, 12)
        p.quadTo(12, 5, 21, 12)
        p.quadTo(12, 19, 3, 12)
        painter.drawPath(p)
        painter.drawLine(QPointF(4, 4), QPointF(20, 20))

    elif name == "shield":
        p = QPainterPath()
        p.moveTo(12, 3.5)
        p.lineTo(19, 6.3)
        p.lineTo(19, 12.2)
        p.cubicTo(19, 16.5, 15.8, 19.4, 12, 20.8)
        p.cubicTo(8.2, 19.4, 5, 16.5, 5, 12.2)
        p.lineTo(5, 6.3)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "monitor":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 12), 2.5, 2.5)
        painter.drawLine(QPointF(9, 20), QPointF(15, 20))
        painter.drawLine(QPointF(12, 16.5), QPointF(12, 20))

    elif name == "power":
        painter.drawArc(QRectF(5, 5.5, 14, 14), 125 * 16, 290 * 16)
        painter.drawLine(QPointF(12, 3.5), QPointF(12, 11.5))

    elif name == "ban":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))

    elif name == "pause":
        painter.drawLine(QPointF(9, 6), QPointF(9, 18))
        painter.drawLine(QPointF(15, 6), QPointF(15, 18))

    elif name == "play":
        p = QPainterPath()
        p.moveTo(8, 5.5)
        p.lineTo(18, 12)
        p.lineTo(8, 18.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "close":
        painter.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        painter.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))

    elif name == "refresh":
        painter.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 290 * 16)
        p = QPainterPath()
        p.moveTo(15.2, 4.5)
        p.lineTo(19.5, 5.2)
        p.lineTo(18.8, 9.5)
        painter.drawPath(p)

    elif name == "check":
        p = QPainterPath()
        p.moveTo(5.5, 12.5)
        p.lineTo(10, 17)
        p.lineTo(18.5, 7.5)
        painter.drawPath(p)

    elif name == "external":
        p = QPainterPath()
        p.moveTo(13, 5)
        p.lineTo(19, 5)
        p.lineTo(19, 11)
        p.moveTo(19, 5)
        p.lineTo(10.5, 13.5)
        p.moveTo(16, 13.5)
        p.lineTo(16, 18)
        p.quadTo(16, 19.5, 14.5, 19.5)
        p.lineTo(6, 19.5)
        p.quadTo(4.5, 19.5, 4.5, 18)
        p.lineTo(4.5, 9.5)
        p.quadTo(4.5, 8, 6, 8)
        p.lineTo(10.5, 8)
        painter.drawPath(p)

    elif name == "trash":
        painter.drawLine(QPointF(4.5, 7), QPointF(19.5, 7))
        painter.drawLine(QPointF(9.5, 4.5), QPointF(14.5, 4.5))
        painter.drawRoundedRect(QRectF(6.5, 7, 11, 12.5), 2, 2)
        painter.drawLine(QPointF(10.2, 10.5), QPointF(10.2, 16))
        painter.drawLine(QPointF(13.8, 10.5), QPointF(13.8, 16))

    elif name == "plus":
        painter.drawLine(QPointF(12, 5.5), QPointF(12, 18.5))
        painter.drawLine(QPointF(5.5, 12), QPointF(18.5, 12))

    elif name == "folder":
        p = QPainterPath()
        p.moveTo(4, 7.5)
        p.quadTo(4, 6, 5.5, 6)
        p.lineTo(9.5, 6)
        p.lineTo(11.5, 8.2)
        p.lineTo(18.5, 8.2)
        p.quadTo(20, 8.2, 20, 9.7)
        p.lineTo(20, 17.5)
        p.quadTo(20, 19, 18.5, 19)
        p.lineTo(5.5, 19)
        p.quadTo(4, 19, 4, 17.5)
        p.closeSubpath()
        painter.drawPath(p)

    elif name == "keyboard":
        painter.drawRoundedRect(QRectF(3, 6, 18, 12), 2.5, 2.5)
        for px in (7, 10.5, 14, 17):
            painter.drawPoint(QPointF(px, 10))
        painter.drawLine(QPointF(7.5, 14), QPointF(16.5, 14))

    elif name == "mouse":
        painter.drawRoundedRect(QRectF(6.5, 3.5, 11, 17), 5.5, 5.5)
        painter.drawLine(QPointF(12, 7.5), QPointF(12, 11))

    elif name == "globe":
        painter.drawEllipse(QRectF(4, 4, 16, 16))
        painter.drawEllipse(QRectF(8.5, 4, 7, 16))
        painter.drawLine(QPointF(4.2, 12), QPointF(19.8, 12))

    elif name == "cloud":
        p = QPainterPath()
        p.moveTo(7.5, 17.5)
        p.lineTo(16.8, 17.5)
        p.arcTo(QRectF(14.5, 11.5, 6, 6), -90, 180)
        p.arcTo(QRectF(8.2, 6.8, 8.5, 8.5), 10, 165)
        p.arcTo(QRectF(3.5, 10.8, 6.7, 6.7), 90, 180)
        painter.drawPath(p)

    painter.restore()


def make_icon(
    name: str,
    size: int = 18,
    color: str = "#E4E4E7",
    stroke_width: float = 1.75,
) -> QIcon:
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    draw_icon(p, name, QRectF(0, 0, size * 2, size * 2), color=color, stroke_width=stroke_width)
    p.end()
    pix.setDevicePixelRatio(2.0)
    return QIcon(pix)
