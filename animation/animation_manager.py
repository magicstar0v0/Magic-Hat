from animation.animation import Animation
from animation.animation_cache import AnimationCache
from core.direction import Direction


class AnimationManager:
    """管理动画实例、资源缓存和动画结束监听。"""

    def __init__(self, label, model):
        self.label = label
        self.model = model

        self.cache = AnimationCache()

        self.current = None
        self.current_name = None

        self.direction = Direction.RIGHT
        self.finished_callbacks = []
        self.cycle_callbacks = []
        self.frame_callbacks = []
        self.frame_index_callbacks = []

        self.stopped = False

    # =================================
    # 注册结束监听
    # =================================

    def add_finished_callback(self, callback):
        if callback not in self.finished_callbacks:
            self.finished_callbacks.append(callback)

    def remove_finished_callback(self, callback):
        if callback in self.finished_callbacks:
            self.finished_callbacks.remove(callback)

    # =================================
    # 注册一轮结束监听
    # =================================

    def add_cycle_callback(self, callback):
        if callback not in self.cycle_callbacks:
            self.cycle_callbacks.append(callback)

    def remove_cycle_callback(self, callback):
        if callback in self.cycle_callbacks:
            self.cycle_callbacks.remove(callback)

    # =================================
    # 注册换帧监听
    # =================================

    def add_frame_callback(self, callback):
        if callback not in self.frame_callbacks:
            self.frame_callbacks.append(callback)

    def remove_frame_callback(self, callback):
        if callback in self.frame_callbacks:
            self.frame_callbacks.remove(callback)

    # =================================
    # 注册帧序号监听（帧特效/帧音效）
    # =================================

    def add_frame_index_callback(self, callback):
        if callback not in self.frame_index_callbacks:
            self.frame_index_callbacks.append(callback)

    def remove_frame_index_callback(self, callback):
        if callback in self.frame_index_callbacks:
            self.frame_index_callbacks.remove(callback)

    def on_frame_index(self, animation_name, index, instance=None):
        if self.stopped:
            return

        if instance is not None and self.current is not instance:
            return

        if self.current_name != animation_name:
            return

        for callback in tuple(self.frame_index_callbacks):
            if callback not in self.frame_index_callbacks:
                continue

            try:
                callback(animation_name, index)
            except Exception as exc:
                print(
                    "Animation frame index callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 动画结束
    # =================================

    def on_animation_finished(self, animation_name, instance=None):
        # 旧动画的结束事件不得影响当前动画。
        if instance is not None and self.current is not instance:
            return

        if self.current_name != animation_name:
            return

        self.current = None
        self.current_name = None

        # 使用副本，避免回调执行期间监听列表被修改。
        for callback in tuple(self.finished_callbacks):
            if callback not in self.finished_callbacks:
                continue

            try:
                callback(animation_name)
            except Exception as exc:
                print(
                    "Animation finished callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 一轮播放结束（循环动画回到第一帧）
    # =================================

    def on_animation_cycle(self, animation_name, instance=None):
        if self.stopped:
            return

        if instance is not None and self.current is not instance:
            return

        if self.current_name != animation_name:
            return

        for callback in tuple(self.cycle_callbacks):
            if callback not in self.cycle_callbacks:
                continue

            try:
                callback(animation_name)
            except Exception as exc:
                print(
                    "Animation cycle callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 方向
    # =================================

    def set_direction(self, direction):
        self.direction = direction

    # =================================
    # 停止当前动画
    # =================================

    def _stop_current(self):
        animation = self.current

        self.current = None
        self.current_name = None

        if animation is not None:
            animation.dispose()

    # =================================
    # 播放动画
    # =================================

    def play(self, name, loop_override=None):
        if self.stopped:
            print("AnimationManager has been stopped.")
            return False

        data = self.model.get_animation(name)

        if data is None:
            print("Animation not found:", name)
            return False

        animation_type = data.get("type")

        if animation_type == "gif":
            source = data.get("file")
        elif animation_type == "sequence":
            source = data.get("frames")
        else:
            print("Unsupported animation type:", animation_type)
            return False

        if not source:
            print("Animation source is empty:", name)
            return False

        try:
            resource = self.cache.load(
                name,
                source,
                self.model.get_scale(),
            )

            animation = Animation(
                self.label,
                resource,
                data.get("interval", 300),
                (
                    bool(loop_override)
                    if loop_override is not None
                    else data.get("loop", True)
                ),
                self.direction,
                finished_callback=None,
            )

            # 闭包绑定具体动画实例。
            # 旧实例即使发出结束通知，也无法结束新实例。
            def on_finished(instance=animation, animation_name=name):
                self.on_animation_finished(
                    animation_name,
                    instance,
                )

            animation.finished_callback = on_finished

            def on_cycle(instance=animation, animation_name=name):
                self.on_animation_cycle(
                    animation_name,
                    instance,
                )

            animation.cycle_callback = on_cycle
            animation.frame_callback = self.on_frame_pixmap

            def on_frame_index(
                index,
                instance=animation,
                animation_name=name,
            ):
                self.on_frame_index(
                    animation_name,
                    index,
                    instance,
                )

            animation.frame_index_callback = on_frame_index

        except Exception as exc:
            print(
                f"Failed to prepare animation '{name}': "
                f"{type(exc).__name__}: {exc}"
            )
            return False

        # 新动画准备成功后，再替换旧动画。
        self._stop_current()

        self.current = animation
        self.current_name = name

        if not animation.start():
            self.current = None
            self.current_name = None
            animation.dispose()
            return False

        return True

    # =================================
    # 换帧通知
    # =================================

    def on_frame_pixmap(self, pixmap):
        if self.stopped:
            return

        for callback in tuple(self.frame_callbacks):
            if callback not in self.frame_callbacks:
                continue

            try:
                callback(pixmap)
            except Exception as exc:
                print(
                    "Animation frame callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 停止
    # =================================

    def stop(self):
        """停止当前动画，保留监听，以便区分停止与销毁。"""
        self._stop_current()

    # =================================
    # 完整销毁
    # =================================

    def dispose(self):
        if self.stopped:
            return

        self.stopped = True
        self._stop_current()
        self.finished_callbacks.clear()
        self.cycle_callbacks.clear()
        self.frame_callbacks.clear()
        self.frame_index_callbacks.clear()

        self.label = None
        self.model = None
        self.cache = None

    def get_current_name(self):
        return self.current_name