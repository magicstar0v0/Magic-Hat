"""右键长按时的转圈指示器。"""

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget


class PressSpinner(QWidget):
    """按住右键时在光标旁边转圈，提示“松手就打开菜单”。"""

    SIZE = 46

    def __init__(self, parent=None):
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )

        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setWindowTitle("Hold")

        self._angle = 0
        self._ready = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    # ==================================
    # 显示
    # ==================================

    def show_at(self, global_pos):
        self._angle = 0
        self._ready = False

        screen = (
            QApplication.screenAt(global_pos)
            or QApplication.primaryScreen()
        )

        x = global_pos.x() + 14
        y = global_pos.y() + 14

        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left(), min(x, area.right() - self.width()))
            y = max(area.top(), min(y, area.bottom() - self.height()))

        self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start(16)

    def set_ready(self, ready=True):
        """长按达到“松手就开菜单”的阈值时，变成转满的圆环。"""
        ready = bool(ready)

        if self._ready == ready and self.isVisible():
            return

        self._ready = ready

        if ready:
            self._timer.stop()
        elif self.isVisible():
            self._timer.start(16)

        self.update()

    def is_ready(self):
        return self._ready

    def hide_spinner(self):
        self._timer.stop()
        self._ready = False
        self.hide()

    def is_spinning(self):
        return self.isVisible() and self._timer.isActive()

    def _tick(self):
        self._angle = (self._angle + 12) % 360
        self.update()

    # ==================================
    # 绘制
    # ==================================

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer = QRectF(1, 1, self.SIZE - 2, self.SIZE - 2)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(18, 18, 18, 190))
        painter.drawEllipse(outer)

        arc_area = QRectF(9, 9, self.SIZE - 18, self.SIZE - 18)
        start = int(self._angle * 16)

        if self._ready:
            # 转满：完整圆环，提示“松手就打开菜单”。
            pen = QPen(QColor(255, 255, 255, 245))
            pen.setWidth(4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawEllipse(arc_area)
            return

        for offset, span, alpha in (
            (0, 110, 235),
            (120, 70, 130),
            (240, 40, 60),
        ):
            pen = QPen(QColor(255, 255, 255, alpha))
            pen.setWidth(4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(
                arc_area,
                start + offset * 16,
                -span * 16,
            )
