"""动态几何背景 + 以它为底的对话框。

具体图案在 ``ui/patterns.py`` 里注册（斜条纹、同心扩散、网格、波浪、轨道），
对话框自己画背景，内容区域再叠卡片。
"""

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QDialog

from ui import patterns, theme


PHASE_STEP = 0.7
TIMER_INTERVAL = 50


def paint_backdrop(painter, rect, phase, accent_rgb, pattern_id=None):
    """画底色 + 用户选择的背景图案。"""
    patterns.paint(
        painter,
        rect,
        phase,
        accent_rgb,
        pattern_id or theme.current_pattern(),
    )


class StripeDialog(QDialog):
    """带动态背景的对话框基类。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._phase = 0.0
        self._animate = True
        self._screen_fitted = False

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            False,
        )

        self._stripe_timer = QTimer(self)
        self._stripe_timer.setInterval(TIMER_INTERVAL)
        self._stripe_timer.timeout.connect(self._advance)

    # ==================================
    # 动画
    # ==================================

    def _advance(self):
        self._phase += PHASE_STEP
        self.update()

    def set_animated(self, animated):
        self._animate = bool(animated)

        if self._animate and self.isVisible():
            self._stripe_timer.start()
        else:
            self._stripe_timer.stop()

        self.update()

    def showEvent(self, event):
        super().showEvent(event)

        layout = self.layout()

        if layout is not None:
            margins = layout.contentsMargins()

            if margins.left() < 16 or margins.top() < 16:
                layout.setContentsMargins(16, 16, 16, 16)

        # 第一次打开时按当前屏幕收一下尺寸/位置，避免在高缩放或小屏上
        # 窗口比可用区域还大。
        self._fit_to_screen()

        if self._animate:
            self._stripe_timer.start(TIMER_INTERVAL)

    def _fit_to_screen(self):
        if self._screen_fitted:
            return

        self._screen_fitted = True

        from ui.screen_fit import fit_to_screen

        fit_to_screen(self)

    def hideEvent(self, event):
        self._stripe_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._stripe_timer.stop()
        super().closeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        paint_backdrop(
            painter,
            QRectF(self.rect()),
            self._phase,
            theme.current_accent(),
        )

        painter.end()

        super().paintEvent(event)
