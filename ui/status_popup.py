"""宠物旁边的状态变化提示：数值增减 + 渐隐。"""

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from config.i18n import tr
from ui import theme


ROW_HEIGHT = 24
PADDING_X = 14
PADDING_Y = 10
HOLD_MS = 900
FADE_MS = 1200
GAP = 6

# 当前还活着的提示，用来把新提示往上叠，避免互相盖住。
_active = []


def format_delta(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "+0"

    text = f"{value:+.2f}".rstrip("0").rstrip(".")

    return text if text not in ("+", "-") else "+0"


def status_label(key):
    label = tr(f"status.{key}")

    return label if label != f"status.{key}" else str(key)


class StatusPopup(QWidget):
    """一个小浮窗，显示「饱腹度 +20」之类的变化，停留后淡出。"""

    def __init__(self, changes, parent=None):
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )

        self.changes = [
            (status_label(key), float(value))
            for key, value in changes
            if value
        ]

        if not self.changes:
            return

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._font = QFont(self.font())
        self._font.setBold(True)

        metrics = QFontMetrics(self._font)
        width = 0

        for label, value in self.changes:
            width = max(
                width,
                metrics.horizontalAdvance(label)
                + metrics.horizontalAdvance(format_delta(value))
                + 28,
            )

        width = max(120, min(320, width + PADDING_X * 2))
        height = (
            ROW_HEIGHT * len(self.changes) + PADDING_Y * 2
        )

        self.setFixedSize(width, height)

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.setEasingCurve(QEasingCurve.Type.InQuad)
        self._fade.finished.connect(self.close)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(HOLD_MS)
        self._hold_timer.timeout.connect(self.fade_out)

    # ==================================
    # 显示
    # ==================================

    def show_near(self, anchor, offset=0):
        """放在桌宠右侧，垂直居中；offset 用于叠多条提示。"""
        position = QPoint(0, 0)

        if anchor is not None:
            try:
                top_left = anchor.mapToGlobal(QPoint(0, 0))
                position = QPoint(
                    top_left.x() + anchor.width() + 12,
                    top_left.y()
                    + anchor.height() // 2
                    - self.height() // 2
                    - offset,
                )
            except Exception:
                position = QPoint(0, 0)

        screen = QApplication.screenAt(position) or QApplication.primaryScreen()

        if screen is not None:
            area = screen.availableGeometry()
            x = max(
                area.left() + 4,
                min(position.x(), area.right() - self.width() - 4),
            )
            y = max(
                area.top() + 4,
                min(position.y(), area.bottom() - self.height() - 4),
            )
            position = QPoint(x, y)

        self.move(position)
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._hold_timer.start(HOLD_MS)

        return self

    def fade_out(self):
        if not self.isVisible():
            self.close()
            return

        self._fade.stop()
        self._fade.start()

    # ==================================
    # 绘制
    # ==================================

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        tokens = theme.colors()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)

        painter.setPen(QPen(QColor(tokens["border_strong"]), 1))
        card = QColor(tokens["surface"])
        card.setAlpha(238)
        painter.setBrush(card)
        painter.drawRoundedRect(rect, 10, 10)

        painter.setFont(self._font)
        metrics = QFontMetrics(self._font)

        y = PADDING_Y + metrics.ascent()

        for label, value in self.changes:
            color = QColor(
                tokens["success"] if value > 0 else tokens["danger"]
            )
            delta = format_delta(value)

            painter.setPen(QColor(tokens["muted"]))
            painter.drawText(
                PADDING_X,
                y,
                label,
            )

            delta_width = metrics.horizontalAdvance(delta)
            painter.setPen(color)
            painter.drawText(
                self.width() - PADDING_X - delta_width,
                y,
                delta,
            )

            y += ROW_HEIGHT

        painter.end()

    def closeEvent(self, event):
        if self in _active:
            _active.remove(self)

        super().closeEvent(event)

    # ==================================
    # 测试辅助
    # ==================================

    def text_lines(self):
        return [
            f"{label} {format_delta(value)}"
            for label, value in self.changes
        ]


def show_status_popup(anchor, changes, user_config=None):
    """按设置显示提示；返回弹出的窗口或 None。"""
    if not changes:
        return None

    if user_config is not None:
        try:
            if not user_config.get("show_status_popup", True):
                return None
        except Exception:
            pass

    popup = StatusPopup(changes)

    if not popup.changes:
        popup.deleteLater()
        return None

    offset = 0

    for other in list(_active):
        if other.isVisible():
            offset += other.height() + GAP

    popup.show_near(anchor, offset)
    _active.append(popup)

    return popup


def active_popups():
    return list(_active)


def close_all():
    for popup in list(_active):
        popup.close()

    _active.clear()
