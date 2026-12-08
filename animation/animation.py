from PyQt6.QtCore import QTimer


class Animation:
    """负责单个动画实例的帧播放和结束通知。"""

    def __init__(
        self,
        label,
        resource,
        interval=300,
        loop=True,
        direction=None,
        finished_callback=None,
    ):
        self.label = label
        self.frames = resource.get_frames(direction)

        self.index = 0
        self.interval = max(1, int(interval))
        self.loop = bool(loop)

        self.finished = False
        self.stopped = False
        self.disposed = False

        self.finished_callback = finished_callback

        # 每完整播放一轮（循环回到第一帧）时触发一次，供行为判断“一轮”结束。
        self.cycle_callback = None

        # 每次换帧时通知外部（窗口尺寸、点击区域随帧同步）。
        self.frame_callback = None

        # 换帧时额外通知帧序号（帧特效 / 帧音效用）。
        self.frame_index_callback = None

        self.timer = QTimer()
        self.timer.timeout.connect(self.next_frame)

        if self.frames:
            self._show_frame(self.frames[0])

    # =================================
    # 显示一帧
    # =================================

    def _show_frame(self, pixmap):
        if self.disposed:
            return

        self.label.setPixmap(pixmap)
        self.label.resize(pixmap.width(), pixmap.height())

        callback = self.frame_callback

        if callback is not None:
            try:
                callback(pixmap)
            except Exception as exc:
                print(
                    "Animation frame callback failed:",
                    type(exc).__name__,
                    exc,
                )

        index_callback = self.frame_index_callback

        if index_callback is not None:
            try:
                index_callback(self.index)
            except Exception as exc:
                print(
                    "Animation frame index callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 开始播放
    # =================================

    def start(self):
        if self.disposed or not self.frames:
            return False

        self.timer.stop()

        self.index = 0
        self.finished = False
        self.stopped = False

        self._show_frame(self.frames[0])

        # 单帧非循环动画也通过定时器正常结束。
        self.timer.start(self.interval)
        return True

    # =================================
    # 下一帧
    # =================================

    def next_frame(self):
        if self.disposed or self.stopped or self.finished:
            return

        if not self.frames:
            self.stop()
            return

        next_index = self.index + 1
        wrapped = False

        if next_index >= len(self.frames):
            if self.loop:
                next_index = 0
                wrapped = True
            else:
                self.finished = True
                self.stop()
                self.emit_finished()
                return

        self.index = next_index
        self._show_frame(self.frames[self.index])

        if wrapped:
            self.emit_cycle()

    # =================================
    # 停止播放
    # =================================

    def stop(self):
        """停止播放，但不触发自然结束回调。"""
        self.stopped = True

        if self.timer.isActive():
            self.timer.stop()

    # =================================
    # 自然结束通知
    # =================================

    def emit_finished(self):
        callback = self.finished_callback

        if callback is not None and not self.disposed:
            callback()

    # =================================
    # 一轮结束通知
    # =================================

    def emit_cycle(self):
        callback = self.cycle_callback

        if callback is not None and not self.disposed:
            try:
                callback()
            except Exception as exc:
                print(
                    "Animation cycle callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 释放实例
    # =================================

    def dispose(self):
        """停止计时器并解除回调引用。"""
        if self.disposed:
            return

        self.stop()
        self.disposed = True
        self.finished_callback = None
        self.cycle_callback = None
        self.frame_callback = None
        self.frame_index_callback = None

        try:
            self.timer.timeout.disconnect(self.next_frame)
        except (TypeError, RuntimeError):
            pass

    def is_finished(self):
        return self.finished