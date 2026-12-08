"""应用图标：白色宽檐魔法帽，帽檐带金色星环（矢量绘制）。

运行时给托盘/任务栏用；也可以导出 png / ico 给发布包使用。
"""

import io
import math
import os

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


_CACHE = None

GOLD = QColor("#e6b64c")
GOLD_LIGHT = QColor("#f7d98a")


def _star_path(center, radius, inner=0.44):
    path = QPainterPath()
    cx, cy = center.x(), center.y()

    for index in range(10):
        angle = -90.0 + index * 36.0
        scale = radius if index % 2 == 0 else radius * inner
        point = QPointF(
            cx + scale * math.cos(math.radians(angle)),
            cy + scale * math.sin(math.radians(angle)),
        )

        if index == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)

    path.closeSubpath()
    return path


def _hat_paths(size):
    s = float(size)

    crown = QPainterPath()
    crown.moveTo(QPointF(0.30 * s, 0.60 * s))
    crown.cubicTo(
        QPointF(0.33 * s, 0.47 * s),
        QPointF(0.39 * s, 0.30 * s),
        QPointF(0.47 * s, 0.18 * s),
    )
    crown.cubicTo(
        QPointF(0.53 * s, 0.10 * s),
        QPointF(0.63 * s, 0.08 * s),
        QPointF(0.70 * s, 0.13 * s),
    )
    crown.cubicTo(
        QPointF(0.78 * s, 0.18 * s),
        QPointF(0.76 * s, 0.28 * s),
        QPointF(0.69 * s, 0.33 * s),
    )
    crown.cubicTo(
        QPointF(0.64 * s, 0.37 * s),
        QPointF(0.62 * s, 0.48 * s),
        QPointF(0.66 * s, 0.60 * s),
    )
    crown.closeSubpath()

    brim = QPainterPath()
    brim.addEllipse(
        QRectF(0.05 * s, 0.585 * s, 0.90 * s, 0.20 * s)
    )

    return crown, brim


def _fill_with_light(painter, path, size):
    """左上方自然光：左侧亮白，右侧偏冷灰。"""
    s = float(size)
    gradient = QLinearGradient(
        QPointF(0.16 * s, 0.12 * s),
        QPointF(0.88 * s, 0.86 * s),
    )
    gradient.setColorAt(0.0, QColor("#ffffff"))
    gradient.setColorAt(0.46, QColor("#f4f7fc"))
    gradient.setColorAt(1.0, QColor("#cfdaea"))

    painter.fillPath(path, gradient)


def pixmap(size=256):
    size = max(16, int(size))
    s = float(size)

    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)

    crown, brim = _hat_paths(size)

    # 帽檐下方的柔和阴影
    shadow = QPainterPath()
    shadow.addEllipse(
        QRectF(0.09 * s, 0.68 * s, 0.82 * s, 0.11 * s)
    )
    painter.fillPath(shadow, QColor(20, 32, 52, 46))

    # 帽身
    _fill_with_light(painter, crown, size)

    # 帽身右侧的冷暖过渡，增加体积感
    painter.save()
    painter.setClipPath(crown)
    shade = QLinearGradient(
        QPointF(0.45 * s, 0.18 * s),
        QPointF(0.72 * s, 0.62 * s),
    )
    shade.setColorAt(0.0, QColor(128, 148, 180, 0))
    shade.setColorAt(1.0, QColor(128, 148, 180, 62))
    painter.fillPath(crown, shade)
    painter.restore()

    outline = QPen(QColor(146, 162, 186, 120))
    outline.setWidthF(max(1.0, 0.005 * s))
    painter.setPen(outline)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(crown)
    painter.setPen(Qt.PenStyle.NoPen)

    # 帽檐（亮面）
    _fill_with_light(painter, brim, size)

    # 帽檐下沿的暗面
    painter.save()
    painter.setClipPath(brim)
    painter.fillRect(
        QRectF(0.0, 0.685 * s, s, 0.16 * s),
        QColor(178, 194, 214, 110),
    )
    painter.restore()

    outline.setColor(QColor(146, 162, 186, 150))
    painter.setPen(outline)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(brim)
    painter.setPen(Qt.PenStyle.NoPen)

    # 帽身上的左侧高光
    painter.save()
    painter.setClipPath(crown)
    highlight = QLinearGradient(
        QPointF(0.30 * s, 0.20 * s),
        QPointF(0.52 * s, 0.62 * s),
    )
    highlight.setColorAt(0.0, QColor(255, 255, 255, 150))
    highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillPath(crown, highlight)
    painter.restore()

    # 金色帽带
    painter.save()
    painter.setClipPath(crown)
    painter.setBrush(GOLD)
    painter.drawEllipse(
        QRectF(0.285 * s, 0.535 * s, 0.43 * s, 0.075 * s)
    )
    painter.setBrush(GOLD_LIGHT)
    painter.drawEllipse(
        QRectF(0.30 * s, 0.542 * s, 0.40 * s, 0.020 * s)
    )
    painter.restore()

    # 帽檐边缘的金色星环
    ring = QRectF(0.075 * s, 0.625 * s, 0.85 * s, 0.12 * s)
    pen = QPen(QColor(230, 182, 76, 120))
    pen.setWidthF(max(1.0, 0.008 * s))
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(ring)
    painter.setPen(Qt.PenStyle.NoPen)

    star_radius = max(1.6, 0.028 * s)

    for index in range(14):
        angle = (index / 14.0) * 360.0
        rad = math.radians(angle)
        x = ring.center().x() + ring.width() / 2 * math.cos(rad)
        y = ring.center().y() + ring.height() / 2 * math.sin(rad)
        star = _star_path(QPointF(x, y), star_radius)
        painter.fillPath(star, GOLD)

    # 帽尖的小高光
    painter.setBrush(QColor(255, 255, 255, 120))
    painter.drawEllipse(
        QPointF(0.52 * s, 0.17 * s),
        0.022 * s,
        0.014 * s,
    )

    painter.end()
    return canvas


def app_icon():
    global _CACHE

    if _CACHE is not None:
        return _CACHE

    icon = QIcon()

    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # 发布版带的多尺寸图标（白色线稿魔法帽）。
    ico_path = os.path.join(base, "assets", "app.ico")

    if os.path.isfile(ico_path):
        source = QIcon(ico_path)

        if not source.isNull():
            for size in (16, 24, 32, 48, 64, 128, 256):
                pixmap = source.pixmap(size, size)

                if not pixmap.isNull():
                    icon.addPixmap(pixmap)

            if not icon.isNull():
                _CACHE = icon
                return _CACHE

    # 兼容旧资源：assets/app.png。
    asset = os.path.join(base, "assets", "app.png")

    if os.path.isfile(asset):
        source = QPixmap(asset)

        if not source.isNull():
            for ratio in (1.0, 1.25, 1.5, 1.75, 2.0):
                for size in (16, 24, 32, 48, 64, 128, 256):
                    scaled = source.scaled(
                        int(round(size * ratio)),
                        int(round(size * ratio)),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    scaled.setDevicePixelRatio(ratio)
                    icon.addPixmap(scaled)

            _CACHE = icon
            return _CACHE

    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(pixmap(size))

    _CACHE = icon
    return _CACHE


def save_png(path, size=256):
    path = str(path)
    directory = os.path.dirname(path)

    if directory:
        os.makedirs(directory, exist_ok=True)

    return pixmap(size).save(path, "PNG")


def _pil_image(size):
    from PIL import Image

    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap(size).save(buffer, "PNG")

    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def save_ico(path, sizes=(16, 24, 32, 48, 64, 128, 256)):
    """用 Pillow 写多尺寸 .ico，供 PyInstaller / 快捷方式使用。"""
    path = str(path)
    directory = os.path.dirname(path)

    if directory:
        os.makedirs(directory, exist_ok=True)

    images = [_pil_image(size) for size in sizes]
    largest = images[-1]
    largest.save(
        path,
        format="ICO",
        sizes=[(size, size) for size in sizes],
    )

    return path


if __name__ == "__main__":
    import sys

    from PyQt6.QtWidgets import QApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    _app = QApplication.instance() or QApplication(sys.argv)

    target = sys.argv[1] if len(sys.argv) > 1 else "assets/app.ico"
    save_ico(target)
    save_png(os.path.splitext(target)[0] + ".png")
    print("Saved", target, os.path.getsize(target), "bytes")
