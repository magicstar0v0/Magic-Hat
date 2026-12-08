"""代码绘制的小图标，避免依赖外部图片资源。

所有图标都在 20×20 的网格上设计，再按需要缩放。
"""

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

from ui import theme


_CACHE = {}


def _pen(painter, color, width=1.6):
    pen = painter.pen()
    pen.setColor(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)


def _line(painter, s, x1, y1, x2, y2):
    painter.drawLine(
        QPointF(x1 * s, y1 * s),
        QPointF(x2 * s, y2 * s),
    )


def _polyline(painter, s, points):
    for index in range(len(points) - 1):
        x1, y1 = points[index]
        x2, y2 = points[index + 1]
        _line(painter, s, x1, y1, x2, y2)


def _polygon(painter, s, points):
    polygon = [_to_point(s, x, y) for x, y in points]
    painter.drawPolygon(polygon)


def _to_point(s, x, y):
    from PyQt6.QtCore import QPointF as _Point

    return _Point(x * s, y * s)


def _rounded(painter, s, x, y, w, h, radius=2.5):
    painter.drawRoundedRect(
        QRectF(x * s, y * s, w * s, h * s),
        radius * s,
        radius * s,
    )


def _dot(painter, s, x, y, radius=1.1):
    painter.save()
    painter.setBrush(painter.pen().color())
    painter.drawEllipse(
        QPointF(x * s, y * s),
        radius * s,
        radius * s,
    )
    painter.restore()


# ==================================================
# 各图标的画法
# ==================================================

def _icon_status(painter, s):
    _polyline(
        painter, s,
        [(2, 11), (5, 11), (7, 6), (10, 15), (12, 9), (14, 11), (18, 11)],
    )


def _icon_models(painter, s):
    for y in (6, 10, 14):
        _polygon(
            painter, s,
            [(10, y - 3), (17, y), (10, y + 3), (3, y)],
        )


def _icon_actions(painter, s):
    _polygon(
        painter, s,
        [(11, 2), (6, 11), (10, 11), (9, 18), (15, 9), (11, 9)],
    )


def _icon_tools(painter, s):
    _line(painter, s, 4, 16, 11.5, 8.5)
    painter.drawEllipse(
        QRectF(10.5 * s, 2.5 * s, 7 * s, 7 * s),
    )
    _line(painter, s, 13.5, 4.5, 15.5, 6.5)


def _icon_exit(painter, s):
    painter.drawArc(
        QRectF(4 * s, 3 * s, 12 * s, 12 * s),
        int(-65 * 16),
        int(310 * 16),
    )
    _line(painter, s, 10, 2.5, 10, 9)


def _icon_check(painter, s):
    painter.drawEllipse(QRectF(3 * s, 3 * s, 14 * s, 14 * s))
    _polyline(painter, s, [(6, 10.2), (9, 13), (14, 7)])


def _icon_sparkles(painter, s):
    _polygon(
        painter, s,
        [(8, 3), (9.4, 7), (13, 8.5), (9.4, 10),
         (8, 14), (6.6, 10), (3, 8.5), (6.6, 7)],
    )
    _line(painter, s, 14, 12, 17, 15)
    _line(painter, s, 17, 12, 14, 15)


def _icon_globe(painter, s):
    painter.drawEllipse(QRectF(3 * s, 3 * s, 14 * s, 14 * s))
    painter.drawEllipse(QRectF(3 * s, 7 * s, 14 * s, 6 * s))
    _line(painter, s, 10, 3, 10, 17)


def _icon_folder(painter, s):
    _polyline(
        painter, s,
        [(3, 15), (3, 6), (8, 6), (9.5, 8), (17, 8), (17, 15), (3, 15)],
    )


def _icon_grid(painter, s):
    for x, y in ((3, 3), (11, 3), (3, 11), (11, 11)):
        _rounded(painter, s, x, y, 6, 6, 1.4)


def _icon_sliders(painter, s):
    for y in (6, 10, 14):
        _line(painter, s, 3, y, 17, y)
    _dot(painter, s, 7, 6)
    _dot(painter, s, 13, 10)
    _dot(painter, s, 9, 14)


def _icon_mouse(painter, s):
    _rounded(painter, s, 6, 2, 8, 13, 4)
    _line(painter, s, 10, 5, 10, 2)


def _icon_plus(painter, s):
    _line(painter, s, 10, 4, 10, 16)
    _line(painter, s, 4, 10, 16, 10)


def _icon_upload(painter, s):
    _line(painter, s, 10, 14, 10, 3)
    _polyline(painter, s, [(6, 7), (10, 3), (14, 7)])
    _polyline(painter, s, [(4, 16), (16, 16)])


def _icon_download(painter, s):
    _line(painter, s, 10, 3, 10, 14)
    _polyline(painter, s, [(6, 10), (10, 14), (14, 10)])
    _polyline(painter, s, [(4, 16), (16, 16)])


def _icon_trash(painter, s):
    _line(painter, s, 3, 6, 17, 6)
    _line(painter, s, 8, 3, 12, 3)
    _polyline(painter, s, [(5, 6), (5, 16), (15, 16), (15, 6)])
    _line(painter, s, 8, 9, 8, 13)
    _line(painter, s, 12, 9, 12, 13)


def _icon_refresh(painter, s):
    painter.drawArc(
        QRectF(4 * s, 4 * s, 12 * s, 12 * s),
        int(40 * 16),
        int(280 * 16),
    )
    _polyline(painter, s, [(13, 3.5), (16.5, 6), (13, 8.5)])


def _icon_palette(painter, s):
    painter.drawEllipse(QRectF(3 * s, 3 * s, 14 * s, 14 * s))
    _dot(painter, s, 7.5, 8)
    _dot(painter, s, 12.5, 8)
    _dot(painter, s, 8, 13)


def _icon_image(painter, s):
    _rounded(painter, s, 3, 4, 14, 12, 2)
    _polyline(painter, s, [(5, 13.5), (8.2, 9.5), (10.8, 13), (13, 10.5), (16, 13.5)])
    _dot(painter, s, 6.8, 7)


def _icon_gear(painter, s):
    painter.drawEllipse(QRectF(7 * s, 7 * s, 6 * s, 6 * s))
    for angle_x, angle_y in (
        (10, 2), (10, 18), (2, 10), (18, 10),
        (4.2, 4.2), (15.8, 4.2), (4.2, 15.8), (15.8, 15.8),
    ):
        painter.drawEllipse(
            QPointF(angle_x * s, angle_y * s),
            0.5 * s,
            0.5 * s,
        )
        _line(
            painter, s,
            angle_x + (10 - angle_x) * 0.32,
            angle_y + (10 - angle_y) * 0.32,
            angle_x + (10 - angle_x) * 0.22,
            angle_y + (10 - angle_y) * 0.22,
        )


def _icon_play(painter, s):
    _polygon(painter, s, [(7, 4), (16, 10), (7, 16)])


def _icon_stop(painter, s):
    _rounded(painter, s, 6, 6, 8, 8, 1.2)


def _icon_arrow_left(painter, s):
    _line(painter, s, 16, 10, 4, 10)
    _polyline(painter, s, [(8, 6), (4, 10), (8, 14)])


def _icon_arrow_right(painter, s):
    _line(painter, s, 4, 10, 16, 10)
    _polyline(painter, s, [(12, 6), (16, 10), (12, 14)])


def _icon_info(painter, s):
    painter.drawEllipse(QRectF(3 * s, 3 * s, 14 * s, 14 * s))
    _line(painter, s, 10, 9, 10, 14)
    _dot(painter, s, 10, 6.6)


def _icon_dot(painter, s):
    _dot(painter, s, 10, 10, 2.4)


DRAWERS = {
    "status": _icon_status,
    "models": _icon_models,
    "actions": _icon_actions,
    "tools": _icon_tools,
    "exit": _icon_exit,
    "check": _icon_check,
    "sparkles": _icon_sparkles,
    "globe": _icon_globe,
    "folder": _icon_folder,
    "grid": _icon_grid,
    "sliders": _icon_sliders,
    "mouse": _icon_mouse,
    "plus": _icon_plus,
    "upload": _icon_upload,
    "download": _icon_download,
    "trash": _icon_trash,
    "refresh": _icon_refresh,
    "palette": _icon_palette,
    "image": _icon_image,
    "gear": _icon_gear,
    "play": _icon_play,
    "stop": _icon_stop,
    "arrow_left": _icon_arrow_left,
    "arrow_right": _icon_arrow_right,
    "info": _icon_info,
    "dot": _icon_dot,
}


def _device_ratio():
    screen = QApplication.primaryScreen()

    if screen is None:
        return 1.0

    return float(screen.devicePixelRatio() or 1.0)


def pixmap(name, color=None, size=20, ratio=None):
    """画一个图标 pixmap；name 不存在时返回空 pixmap。"""
    drawer = DRAWERS.get(str(name))

    ratio = float(ratio or _device_ratio())
    hi_size = max(size, int(round(size * ratio)))

    pixmap = QPixmap(hi_size, hi_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(ratio)

    if drawer is None:
        return pixmap

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _pen(painter, color or theme.colors()["text"])
    drawer(painter, hi_size / 20.0)
    painter.end()

    return pixmap


def icon(name, color=None, size=20):
    """返回 QIcon（带缓存）。

    每个图标会预先画好 1x / 1.25x / 1.5x / 1.75x / 2x 几档，
    这样换显示器或调整界面缩放时，Qt 能按当前 DPI 选到清晰的那一档，
    而不是把缓存的旧位图拉大。
    """
    key = (name, color, size)

    if key in _CACHE:
        return _CACHE[key]

    result = QIcon()
    ratios = {1.0, 1.25, 1.5, 1.75, 2.0, round(_device_ratio(), 2)}

    for ratio in sorted(ratios):
        result.addPixmap(pixmap(name, color, size, ratio))

    _CACHE[key] = result
    return result


def clear_cache():
    _CACHE.clear()
