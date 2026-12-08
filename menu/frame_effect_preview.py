"""动画编辑器里的预览：边播帧图，边播这一帧挂的特效与音效。"""

from PyQt6.QtCore import QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from ui import effects, theme


TICK_MS = 24


class FrameEffectPreview(QWidget):
    """帧图 + 帧特效 + 帧音效的循环预览。"""

    frameChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumSize(240, 240)

        self._frames = []
        self._index = 0
        self._interval = 120
        self._elapsed = 0
        self._effect_specs = []
        self._sound_specs = []
        self._active = []
        self._playing = False
        self._paused = False
        self._sound_player = None
        self._sound_enabled = False

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)

    # ==================================
    # 数据
    # ==================================

    def set_sound_enabled(self, enabled):
        self._sound_enabled = bool(enabled)

    def set_frames(self, frames, interval=120):
        self._frames = [
            frame for frame in frames if frame is not None
        ]

        try:
            self._interval = max(20, int(interval))
        except (TypeError, ValueError):
            self._interval = 120

        self._index = 0
        self._elapsed = 0
        self._active = []
        self.update()

    def set_extras(self, effect_specs, sound_specs):
        self._effect_specs = [
            effects.resolve_spec(spec) | {"frame": int(spec.get("frame", 0))}
            for spec in (effect_specs or [])
            if isinstance(spec, dict)
        ]
        self._sound_specs = [
            dict(spec)
            for spec in (sound_specs or [])
            if isinstance(spec, dict)
        ]
        self.update()

    def frame_count(self):
        return len(self._frames)

    def current_index(self):
        return self._index

    def frame_pixmap(self, index=None):
        if not self._frames:
            return None

        if index is None:
            index = max(0, min(self._index, len(self._frames) - 1))

        return self._frames[max(0, min(int(index), len(self._frames) - 1))]

    def frames(self):
        return list(self._frames)

    def play_single(self, spec):
        """单独播一个特效（编辑器里试播用），不改动播放状态。"""
        if not isinstance(spec, dict):
            return

        resolved = effects.resolve_spec(spec)
        duration = int(
            max(0.2, float(resolved.get("lifetime", 0.8))) * 1000
        )

        self._active.append(
            {"spec": resolved, "elapsed": 0, "duration": duration}
        )

        if not self._playing:
            self._timer.start(TICK_MS)

        self.update()

    # ==================================
    # 播放
    # ==================================

    def play(self):
        if not self._frames:
            return False

        self._playing = True
        self._paused = False
        self._elapsed = 0
        self._active = []
        self._index = -1
        self._timer.start(TICK_MS)
        self._advance_frame(force=True)
        return True

    def stop(self):
        self._playing = False
        self._paused = False
        self._timer.stop()
        self._active = []

    def pause(self):
        if not self._playing:
            return False

        self._paused = True
        self._timer.stop()
        return True

    def resume(self):
        if not self._paused:
            return False

        self._paused = False

        if self._frames:
            self._timer.start(TICK_MS)

        return True

    def seek(self, index):
        """拖时间轴：停在该帧，并把这一帧的特效放出来。"""
        if not self._frames:
            return False

        index = max(0, min(int(index), len(self._frames) - 1))

        self._index = index
        self._active = []
        self._trigger_extras(index)
        self.frameChanged.emit(index)
        self.update()

        return True

    def is_playing(self):
        return self._playing

    def _tick(self):
        if self._playing:
            interval = max(20, self._interval)
            self._elapsed += TICK_MS

            steps = self._elapsed // interval

            if steps > 0:
                self._elapsed -= steps * interval
                self._advance_frame()

        for item in list(self._active):
            item["elapsed"] += TICK_MS

            if item["elapsed"] >= item["duration"]:
                self._active.remove(item)

        self.update()

        if not self._playing and not self._active:
            self._timer.stop()

    def _advance_frame(self, force=False):
        if not self._frames:
            return

        count = len(self._frames)

        if force:
            self._index = 0
        else:
            self._index = (self._index + 1) % count

        self._trigger_extras(self._index)
        self.frameChanged.emit(self._index)

    def _trigger_extras(self, index):
        for spec in self._effect_specs:
            if spec.get("frame") != index:
                continue

            duration = int(
                max(0.2, float(spec.get("lifetime", 0.8))) * 1000
            )
            self._active.append(
                {
                    "spec": spec,
                    "elapsed": 0,
                    "duration": duration,
                }
            )

        for spec in self._sound_specs:
            if spec.get("frame") != index:
                continue

            if not self._sound_enabled:
                continue

            try:
                from core.sound_player import play_sound

                play_sound(
                    spec.get("file"),
                    spec.get("volume", 1.0),
                )
            except Exception:
                pass

    # ==================================
    # 绘制
    # ==================================

    def _image_rect(self):
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -10)

        if not self._frames:
            return rect

        pixmap = self._frames[max(0, min(self._index, len(self._frames) - 1))]
        size = pixmap.size()
        size.scale(
            int(rect.width()),
            int(rect.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
        )

        return QRectF(
            rect.center().x() - size.width() / 2,
            rect.center().y() - size.height() / 2,
            max(1, size.width()),
            max(1, size.height()),
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        tokens = theme.colors()
        back = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        painter.setPen(QPen(QColor(tokens["border"]), 1))
        painter.setBrush(QColor(tokens["surface_alt"]))
        painter.drawRoundedRect(back, 10, 10)

        if not self._frames:
            painter.end()
            return

        image_rect = self._image_rect()
        pixmap = self._frames[min(max(self._index, 0), len(self._frames) - 1)]

        scaled = pixmap.scaled(
            int(image_rect.width()),
            int(image_rect.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawPixmap(
            int(image_rect.left()),
            int(image_rect.top()),
            scaled,
        )

        for item in list(self._active):
            progress = min(
                1.0,
                item["elapsed"] / max(1, item["duration"]),
            )
            effects.draw_effect(
                painter,
                image_rect,
                item["spec"],
                progress,
            )

        if not self._playing:
            painter.setPen(QPen(QColor(tokens["muted"]), 1))
            painter.setBrush(QColor(20, 22, 27, 180))
            painter.drawRoundedRect(image_rect, 8, 8)

        painter.end()
