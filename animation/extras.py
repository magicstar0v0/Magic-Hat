"""按帧播放动画配置里的特效与音效。"""


class AnimationExtras:
    """订阅动画的换帧事件，命中配置帧就播放特效/音效。"""

    def __init__(self, pet, model):
        self.pet = pet
        self.model = model
        self.manager = None
        self._installed = False

    # ==================================
    # 安装 / 卸载
    # ==================================

    def install(self, manager):
        if manager is None or self._installed:
            return False

        self.manager = manager

        try:
            manager.add_frame_index_callback(self.on_frame)
        except Exception as exc:
            print("Failed to install animation extras:", exc)
            return False

        self._installed = True
        return True

    def dispose(self):
        if self._installed and self.manager is not None:
            try:
                self.manager.remove_frame_index_callback(self.on_frame)
            except Exception:
                pass

        self._installed = False
        self.manager = None

    # ==================================
    # 换帧
    # ==================================

    def _animation_config(self, animation_name):
        model = getattr(self.pet, "model", None) or self.model

        if model is None:
            return None

        getter = getattr(model, "get_animation", None)

        if not callable(getter):
            return None

        try:
            return getter(animation_name)
        except Exception:
            return None

    def _frame_size(self):
        """当前帧图的尺寸，用来换算特效的 x/y 偏移。"""
        label = getattr(self.pet, "label", None)
        pixmap = None

        if label is not None:
            try:
                pixmap = label.pixmap()
            except Exception:
                pixmap = None

        if pixmap is None or pixmap.isNull():
            return None

        return (pixmap.width(), pixmap.height())

    def on_frame(self, animation_name, index):
        data = self._animation_config(animation_name)

        if not isinstance(data, dict):
            return

        frame_size = self._frame_size()

        for entry in data.get("effects") or []:
            if not isinstance(entry, dict):
                continue

            try:
                frame = int(entry.get("frame", -1))
            except (TypeError, ValueError):
                continue

            if frame != index:
                continue

            try:
                from config.animation_extras import (
                    normalize_effect_entry,
                )
                from ui.effects import play_effect

                spec = normalize_effect_entry(entry)

                if spec is not None:
                    play_effect(self.pet, spec, frame_size)
            except Exception as exc:
                print("Failed to play frame effect:", exc)

        for entry in data.get("sounds") or []:
            if not isinstance(entry, dict):
                continue

            try:
                frame = int(entry.get("frame", -1))
            except (TypeError, ValueError):
                continue

            if frame != index:
                continue

            try:
                from core.sound_player import play_sound

                play_sound(
                    entry.get("file"),
                    entry.get("volume", 1.0),
                )
            except Exception as exc:
                print("Failed to play frame sound:", exc)
