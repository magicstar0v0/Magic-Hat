"""把第一次打开的窗口收进当前屏幕的可用区域。

界面缩放后，逻辑尺寸可能比物理屏幕还大；对话框在 showEvent 里调用一次，
超过屏幕就按比例缩小并居中，没超过就只把位置夹回可见区域。
"""

from PyQt6.QtWidgets import QApplication

_FIT_FLAG = "_screen_fitted_once"


def fit_to_screen(widget, max_width=0.94, max_height=0.90):
    if widget is None or getattr(widget, _FIT_FLAG, False):
        return False

    screen = (
        QApplication.screenAt(widget.frameGeometry().center())
        or widget.screen()
        or QApplication.primaryScreen()
    )

    if screen is None:
        return False

    setattr(widget, _FIT_FLAG, True)

    area = screen.availableGeometry()
    limit_width = max(320, int(area.width() * max_width))
    limit_height = max(240, int(area.height() * max_height))

    width = min(widget.width(), limit_width)
    height = min(widget.height(), limit_height)
    resized = width < widget.width() or height < widget.height()

    if width < widget.minimumWidth():
        widget.setMinimumWidth(max(1, width))

    if height < widget.minimumHeight():
        widget.setMinimumHeight(max(1, height))

    if resized:
        widget.resize(width, height)
        widget.move(
            area.center().x() - widget.width() // 2,
            area.center().y() - widget.height() // 2,
        )
        return True

    x = min(
        max(widget.x(), area.left()),
        area.right() - widget.width() + 1,
    )
    y = min(
        max(widget.y(), area.top()),
        area.bottom() - widget.height() + 1,
    )
    widget.move(x, y)

    return False
