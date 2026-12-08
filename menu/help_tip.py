"""动作编辑器内部的悬停说明气泡。

Qt 自带的 QToolTip 会跟着系统主题走、样式不好控，这里用一个小窗口自己画：
鼠标停 400ms 后在光标侧边弹出标题 + 说明，离开控件/按下鼠标就收起。
"""

from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget


class HelpTip(QWidget):
    """深色圆角说明框，位置自动避开屏幕边缘。"""

    WIDTH = 320

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )

        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(
            "QWidget {"
            "  background: #24262c;"
            "  border: 1px solid #4a4f5a;"
            "  border-radius: 6px;"
            "}"
            "QLabel {"
            "  color: #e6e6e6;"
            "  background: transparent;"
            "  border: none;"
            "}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 10)
        layout.setSpacing(4)

        self.title_label = QLabel()
        self.title_label.setStyleSheet(
            "font-weight: 600; color: #ffffff;"
        )
        self.title_label.setVisible(False)

        self.body_label = QLabel()
        self.body_label.setWordWrap(True)
        self.body_label.setFixedWidth(self.WIDTH - 24)

        layout.addWidget(self.title_label)
        layout.addWidget(self.body_label)

    def show_for(self, title, text, global_pos):
        self.title_label.setText(str(title or ""))
        self.title_label.setVisible(bool(title))

        self.body_label.setText(str(text or ""))

        self.adjustSize()

        screen = (
            QApplication.screenAt(global_pos)
            or QApplication.primaryScreen()
        )

        x = global_pos.x() + 18
        y = global_pos.y() + 18

        if screen is not None:
            area = screen.availableGeometry()

            if x + self.width() > area.right():
                x = global_pos.x() - self.width() - 12

            if y + self.height() > area.bottom():
                y = area.bottom() - self.height() - 4

            x = max(area.left() + 4, x)
            y = max(area.top() + 4, y)

        self.move(x, y)
        self.show()
        self.raise_()

    def hide_tip(self):
        self.hide()


_tip = None


def _help_tip():
    global _tip

    if _tip is None:
        _tip = HelpTip()

    return _tip


class HoverHelp(QObject):
    """给控件挂悬停说明。"""

    def __init__(self, widget, title, text, delay=400):
        super().__init__(widget)

        self.widget = widget
        self.title = title
        self.text = text

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._show)

        widget.installEventFilter(self)

    def _show(self):
        if not self.widget.isVisible():
            return

        try:
            _help_tip().show_for(
                self.title,
                self.text,
                QCursor.pos(),
            )
        except Exception:
            pass

    def _hide(self):
        self.timer.stop()

        if _tip is not None:
            _tip.hide_tip()

    def eventFilter(self, obj, event):
        if obj is not self.widget:
            return False

        event_type = event.type()

        if event_type == QEvent.Type.Enter:
            self.timer.start(400)

        elif event_type in (
            QEvent.Type.Leave,
            QEvent.Type.Hide,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.FocusOut,
            QEvent.Type.WindowDeactivate,
        ):
            self._hide()

        return False


def attach_help(widget, title, text):
    """给控件挂一条说明；返回 HoverHelp，调用方需要保留引用。"""
    if widget is None:
        return None

    return HoverHelp(widget, title, text)


def hide_help():
    if _tip is not None:
        _tip.hide_tip()
