class AnimationChannel:
    """连接动画管理器与行为、动作控制器。"""

    def __init__(self, animation_manager):
        self.manager = animation_manager

        self.current_animation = None
        self.current_owner = None

        self.finished_callbacks = []
        self.cycle_callbacks = []
        self.closed = False

        self.manager.add_finished_callback(
            self.on_animation_finished
        )
        self.manager.add_cycle_callback(
            self.on_animation_cycle
        )

    # =================================
    # 注册与解除监听
    # =================================

    def add_finished_callback(self, callback):
        if self.closed:
            return

        if callback not in self.finished_callbacks:
            self.finished_callbacks.append(callback)

    def remove_finished_callback(self, callback):
        if callback in self.finished_callbacks:
            self.finished_callbacks.remove(callback)

    # =================================
    # 注册一轮结束监听
    # =================================

    def add_cycle_callback(self, callback):
        if self.closed:
            return

        if callback not in self.cycle_callbacks:
            self.cycle_callbacks.append(callback)

    def remove_cycle_callback(self, callback):
        if callback in self.cycle_callbacks:
            self.cycle_callbacks.remove(callback)

    # =================================
    # 普通播放
    # =================================

    def play(self, name, owner="ai"):
        if self.closed:
            return False

        success = self.manager.play(name)

        if not success:
            return False

        self.current_animation = name
        self.current_owner = owner
        return True

    # =================================
    # 强制播放
    # =================================

    def force_play(self, name, owner="action", loop_override=None):
        if self.closed:
            return False

        # 先停止旧动画，再播放新动画。
        self.stop()

        success = self.manager.play(name, loop_override=loop_override)

        if not success:
            return False

        self.current_animation = name
        self.current_owner = owner
        return True

    # =================================
    # 设置方向
    # =================================

    def set_direction(self, direction):
        if self.closed:
            return

        self.manager.set_direction(direction)

    # =================================
    # 停止当前动画
    # =================================

    def stop(self):
        if self.closed:
            return

        self.current_animation = None
        self.current_owner = None

        self.manager.stop()

    # =================================
    # 动画结束
    # =================================

    def on_animation_finished(self, animation_name):
        if self.closed:
            return

        # 必须与当前动画名称一致。
        if animation_name != self.current_animation:
            return

        animation = self.current_animation
        owner = self.current_owner

        self.current_animation = None
        self.current_owner = None

        for callback in tuple(self.finished_callbacks):
            if callback not in self.finished_callbacks:
                continue

            try:
                callback(animation, owner)
            except Exception as exc:
                print(
                    "Animation channel callback failed:",
                    type(exc).__name__,
                    exc,
                )

        print("FINISH:", animation, owner)

    # =================================
    # 一轮播放结束
    # =================================

    def on_animation_cycle(self, animation_name):
        if self.closed:
            return

        # 必须是当前动画；循环播放时不清空 current_animation。
        if animation_name != self.current_animation:
            return

        animation = self.current_animation
        owner = self.current_owner

        for callback in tuple(self.cycle_callbacks):
            if callback not in self.cycle_callbacks:
                continue

            try:
                callback(animation, owner)
            except Exception as exc:
                print(
                    "Animation cycle channel callback failed:",
                    type(exc).__name__,
                    exc,
                )

    # =================================
    # 关闭通道
    # =================================

    def close(self):
        if self.closed:
            return

        # 先停止播放，防止关闭过程中继续产生事件。
        self.stop()

        self.closed = True

        self.manager.remove_finished_callback(
            self.on_animation_finished
        )
        self.manager.remove_cycle_callback(
            self.on_animation_cycle
        )

        self.finished_callbacks.clear()
        self.cycle_callbacks.clear()