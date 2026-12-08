"""记住桌宠窗口位置，并在显示器变化后把它夹回可见区域。"""

from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtGui import QGuiApplication


def clamp_to_screens(x, y, width, height):
    """把点夹到某个屏幕的可用区域里；没有屏幕时返回 None。"""
    width = max(1, int(width))
    height = max(1, int(height))
    x = int(x)
    y = int(y)

    screens = QGuiApplication.screens()

    if not screens:
        return None

    center = QPoint(x + width // 2, y + height // 2)
    screen = QGuiApplication.screenAt(center)

    if screen is None:
        # 中心点不在任何屏幕上时，找重叠面积最大的那一块。
        target = QRect(x, y, width, height)
        best = None
        best_area = 0

        for item in screens:
            overlap = item.availableGeometry().intersected(target)
            area = overlap.width() * overlap.height()

            if area > best_area:
                best_area = area
                best = item

        screen = best or QGuiApplication.primaryScreen()

    if screen is None:
        return None

    area = screen.availableGeometry()

    return QPoint(
        max(area.left(), min(x, area.right() - width + 1)),
        max(area.top(), min(y, area.bottom() - height + 1)),
    )


def load_position(config):
    """从配置里读 (x, y)；没有或非法返回 None。"""
    if config is None:
        return None

    try:
        x = config.get("pet_x")
        y = config.get("pet_y")
    except Exception:
        return None

    if isinstance(x, bool) or isinstance(y, bool):
        return None

    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
        return None

    return int(x), int(y)


def save_position(config, widget):
    """把窗口左上角存进配置；失败只打日志。"""
    if config is None or widget is None:
        return False

    try:
        config.set_many(
            {
                "pet_x": int(widget.x()),
                "pet_y": int(widget.y()),
            }
        )
        return True

    except Exception as exc:
        print("Failed to save pet position:", exc)
        return False
