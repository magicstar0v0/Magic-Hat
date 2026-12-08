"""把一组帧在 QLabel 里循环播放，供切帧预览使用。"""

from PyQt6.QtCore import QObject, QTimer, Qt


class FramePreviewPlayer(QObject):
    """按固定间隔循环取帧并显示；帧由 provider(index) 提供。"""

    def __init__(self, label, interval=120, parent=None):
        super().__init__(parent)

        self.label = label
        self.interval = max(1, int(interval))
        self.provider = None
        self.count = 0
        self.index = 0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)

    # ==================================
    # 播放控制
    # ==================================

    def play(self, provider, count):
        """开始播放；provider(index) 返回 QPixmap 或 None。"""
        self.stop()

        if not callable(provider) or count <= 0:
            return False

        self.provider = provider
        self.count = int(count)
        self.index = 0
        self._show_current()

        if self.count > 1:
            self.timer.start(self.interval)

        return True

    def stop(self):
        self.timer.stop()
        self.provider = None
        self.count = 0
        self.index = 0

    def is_playing(self):
        return self.timer.isActive()

    def advance(self):
        if self.count <= 0:
            return

        self.index = (self.index + 1) % self.count
        self._show_current()

    # ==================================
    # 显示
    # ==================================

    def _show_current(self):
        if self.provider is None or self.count <= 0:
            return

        try:
            pixmap = self.provider(self.index)
        except Exception:
            return

        self._apply(pixmap)

    def _apply(self, pixmap):
        if pixmap is None or pixmap.isNull():
            return

        size = self.label.size()

        scaled = pixmap.scaled(
            max(1, size.width() - 10),
            max(1, size.height() - 10),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

        self.label.setPixmap(scaled)
