"""窗口背景图案：斜条纹、同心扩散、网格呼吸、波浪、轨道。

每个图案都是 ``painter(rect, phase, accent_rgb)``，phase 用来做缓慢动画。
图案只画在对话框自己身上，内容区域再叠卡片，保证可读性。
"""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPolygonF

from ui import theme


DEFAULT_PATTERN = "stripes"

# 图案 id -> (界面文字 key, 画法)
PATTERNS = {}


def register(pattern_id, label_key, painter):
    PATTERNS[pattern_id] = {
        "id": pattern_id,
        "label_key": label_key,
        "paint": painter,
    }


def pattern_ids():
    return list(PATTERNS)


def label_key(pattern_id):
    entry = PATTERNS.get(pattern_id)
    return entry["label_key"] if entry else ""


def _accent(rgb, alpha):
    color = QColor(theme.rgb_text(rgb))
    color.setAlpha(alpha)
    return color


# ==================================================
# 底色
# ==================================================

def fill_backdrop(painter, rect, rgb):
    tokens = theme.colors()

    painter.fillRect(rect, QColor(tokens["window"]))

    glow = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    color = QColor(theme.rgb_text(rgb))
    color.setAlpha(26)
    glow.setColorAt(0.0, color)
    glow.setColorAt(0.45, QColor(0, 0, 0, 0))
    painter.fillRect(rect, glow)


# ==================================================
# 斜条纹
# ==================================================

def paint_stripes(painter, rect, phase, rgb):
    spacing = 34.0
    width = 13.0
    height = rect.height()

    painter.save()
    painter.setClipRect(rect)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(_accent(rgb, 15))

    x = -height - spacing + (phase % spacing)

    while x < rect.width() + spacing:
        polygon = QPolygonF(
            [
                QPointF(x, rect.bottom()),
                QPointF(x + width, rect.bottom()),
                QPointF(x + width + height, rect.top()),
                QPointF(x + height, rect.top()),
            ]
        )
        painter.drawPolygon(polygon)
        x += spacing

    painter.restore()


# ==================================================
# 同心扩散
# ==================================================

def paint_rings(painter, rect, phase, rgb):
    center = QPointF(
        rect.width() * 0.24,
        rect.height() * 0.22,
    )
    max_radius = max(rect.width(), rect.height()) * 0.95
    spacing = 52.0
    offset = phase * 0.45 % spacing

    painter.save()
    painter.setClipRect(rect)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    pen = QPen()
    pen.setWidthF(1.3)
    painter.setPen(pen)

    radius = offset

    while radius < max_radius:
        ratio = radius / max_radius
        alpha = int(34 * (1.0 - ratio)) + 4
        pen.setColor(_accent(rgb, alpha))
        painter.setPen(pen)
        painter.drawEllipse(center, radius, radius)
        radius += spacing

    painter.restore()


# ==================================================
# 网格呼吸
# ==================================================

def paint_grid(painter, rect, phase, rgb):
    step = 46.0
    offset_x = (phase * 0.35) % step
    offset_y = (phase * 0.22) % step
    width = rect.width()
    height = rect.height()

    painter.save()
    painter.setClipRect(rect)

    pen = QPen(_accent(rgb, 14))
    pen.setWidthF(1.0)
    painter.setPen(pen)

    x = rect.left() + offset_x - step

    while x < rect.right() + step:
        painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        x += step

    y = rect.top() + offset_y - step

    while y < rect.bottom() + step:
        painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
        y += step

    # 交点上闪烁的小方块
    painter.setPen(Qt.PenStyle.NoPen)
    pulse = 0.5 + 0.5 * math.sin(phase * 0.08)

    col = 0
    x = rect.left() + offset_x - step

    while x < rect.right() + step:
        row = 0
        y = rect.top() + offset_y - step

        while y < rect.bottom() + step:
            if (col + row) % 3 == 0:
                alpha = int(18 + 46 * pulse)
                painter.setBrush(_accent(rgb, alpha))
                size = 2.4 + 1.2 * pulse
                painter.drawRoundedRect(
                    QRectF(x - size / 2, y - size / 2, size, size),
                    1.2,
                    1.2,
                )
            y += step
            row += 1

        x += step
        col += 1

    painter.restore()


# ==================================================
# 波浪
# ==================================================

def paint_waves(painter, rect, phase, rgb):
    width = rect.width()
    height = rect.height()

    painter.save()
    painter.setClipRect(rect)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    pen = QPen()
    pen.setWidthF(1.4)
    painter.setPen(pen)

    layers = 4
    step = max(18.0, width / 90.0)

    for index in range(layers):
        base_y = height * (0.18 + 0.18 * index)
        amplitude = 10.0 + index * 4.0
        speed = 0.045 + index * 0.012
        pen.setColor(_accent(rgb, 16 + index * 5))
        painter.setPen(pen)

        points = []
        x = rect.left()

        while x <= rect.right():
            value = math.sin(x * 0.018 + phase * speed + index)
            y = base_y + value * amplitude
            points.append(QPointF(x, y))
            x += step

        if len(points) > 1:
            painter.drawPolyline(QPolygonF(points))

    painter.restore()


# ==================================================
# 轨道
# ==================================================

def paint_orbits(painter, rect, phase, rgb):
    center = QPointF(
        rect.width() * 0.74,
        rect.height() * 0.72,
    )
    base = max(rect.width(), rect.height()) * 0.12

    painter.save()
    painter.setClipRect(rect)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    pen = QPen()
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)

    for index in range(6):
        radius = base + index * 52
        pen.setWidthF(1.4 + index * 0.35)
        pen.setColor(_accent(rgb, 46 - index * 6))
        painter.setPen(pen)

        start = int((phase * (0.9 + index * 0.35) + index * 55) * 16)
        span = int((120 + index * 10) * 16)

        painter.drawArc(
            QRectF(
                center.x() - radius,
                center.y() - radius,
                radius * 2,
                radius * 2,
            ),
            start,
            span,
        )

    painter.restore()


# ==================================================
# 统一入口
# ==================================================

def paint(painter, rect, phase, rgb, pattern_id=None):
    fill_backdrop(painter, rect, rgb)

    entry = PATTERNS.get(pattern_id or theme.current_pattern())

    if entry is not None:
        entry["paint"](painter, rect, phase, rgb)


register("stripes", "appearance.pattern_stripes", paint_stripes)
register("rings", "appearance.pattern_rings", paint_rings)
register("grid", "appearance.pattern_grid", paint_grid)
register("waves", "appearance.pattern_waves", paint_waves)
register("orbits", "appearance.pattern_orbits", paint_orbits)
