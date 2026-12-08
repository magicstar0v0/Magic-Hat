class ActionController:
    """负责处理玩家动作、动作动画和属性效果。"""

    # click 是内置动作，任何模型都可以触发，即使没有声明 action_effects.click。
    BUILTIN_ACTIONS = {"click"}

    def __init__(
        self,
        pet,
        animation_channel,
        movement_controller,
        pet_controller=None,
        status=None,
    ):
        self.pet = pet
        self.animation = animation_channel
        self.movement = movement_controller

        self.pet_controller = pet_controller
        self.status = status

        self.current_action = None
        self.current_animation_name = None
        self.finished_callback = None
        self.stopped = False

        self.animation.add_finished_callback(
            self.on_animation_finished
        )

    def set_finished_callback(self, callback):
        if self.stopped:
            return

        self.finished_callback = callback

    def is_action_available(self, action_name):
        if not isinstance(action_name, str) or not action_name:
            return False

        if action_name in self.BUILTIN_ACTIONS:
            return True

        model = getattr(self.pet, "model", None)
        checker = getattr(model, "has_action", None)

        if not callable(checker):
            return False

        try:
            return bool(checker(action_name))
        except Exception:
            return False

    def execute(self, action_name):
        if self.stopped:
            return False

        if not self.is_action_available(action_name):
            print("Unknown action:", action_name)
            return False

        return self.play_action(action_name)

    def resolve_action_animation(self, name):
        """动作 id 与动画名可以不同；None 表示这个动作不播放动画。"""
        model = getattr(self.pet, "model", None)
        getter = getattr(model, "get_action_animation", None)

        if callable(getter):
            try:
                animation_name = getter(name)
            except Exception:
                animation_name = None

            if animation_name is None:
                return None

            if isinstance(animation_name, str) and animation_name:
                return animation_name

            return None

        return name

    def has_animation(self, name):
        model = getattr(self.pet, "model", None)

        if model is None:
            return True

        getter = getattr(model, "get_animation", None)

        if not callable(getter):
            return True

        animation_name = self.resolve_action_animation(name)

        if not animation_name:
            return False

        try:
            return getter(animation_name) is not None
        except (TypeError, ValueError, OSError) as exc:
            print(f"检查动作动画失败：{animation_name}，原因：{exc}")
            return False

    def play_action(self, name):
        if self.stopped:
            return False

        # 新动作直接覆盖尚未播完的旧动作，
        # 避免菜单里的 Feed/Drink 在上一个点击动画期间被静默丢弃。
        if self.current_action is not None:
            print("Replace action:", self.current_action, "->", name)
            self.current_action = None
            self.current_animation_name = None

        if self.pet_controller is not None:
            self.pet_controller.interrupt_behavior()
        else:
            self.movement.stop_move()

        self.current_action = name
        self.current_animation_name = self.resolve_action_animation(name)

        if not self.has_animation(name):
            self.finish_action(name)
            return True

        try:
            success = self.animation.force_play(
                self.current_animation_name,
                owner="action",
                # 玩家动作必须是一次性的，即使选中的是循环动画，
                # 也只播一轮，否则动作永远不会结束。
                loop_override=False,
            )

            if not success:
                self.finish_action(name)

        except Exception as exc:
            print(
                f"动作动画播放失败：{name}，原因：{exc}"
            )
            self.finish_action(name)

        return True

    def apply_action_effect(self, action_name):
        if self.status is None:
            return

        model = getattr(self.pet, "model", None)

        if model is None:
            return

        getter = getattr(model, "get_status_effects", None)

        if not callable(getter):
            return

        effects = getter(
            action_name,
            category="action_effects",
        )

        if not isinstance(effects, dict) or not effects:
            return

        before = {}

        try:
            before = dict(self.status.get_all() or {})
        except Exception:
            before = {}

        self.status.apply_effects(effects)
        self._show_status_changes(effects, before)

    def _show_status_changes(self, effects, before):
        """在桌宠旁边弹出数值变化提示（受设置开关控制）。"""
        try:
            after = dict(self.status.get_all() or {})
        except Exception:
            return

        changes = []

        for key, _amount in effects.items():
            if key == "level":
                continue

            old = before.get(key)
            new = after.get(key)

            if (
                isinstance(old, bool)
                or not isinstance(old, (int, float))
                or isinstance(new, bool)
                or not isinstance(new, (int, float))
            ):
                continue

            delta = new - old

            if abs(delta) > 1e-9:
                changes.append((key, delta))

        if not changes:
            return

        try:
            from ui.status_popup import show_status_popup

            show_status_popup(
                self.pet,
                changes,
                getattr(self.pet, "user_config", None),
            )

        except Exception as exc:
            print(
                "Failed to show status popup:",
                type(exc).__name__,
                exc,
            )

    def finish_action(self, action_name):
        if self.stopped:
            return

        if self.current_action != action_name:
            return

        self.current_action = None
        self.current_animation_name = None

        self.apply_action_effect(action_name)

        # 动画层可能已关闭；关闭后不再请求播放。
        if not self.stopped:
            self.animation.play("idle", owner="ai")

        callback = self.finished_callback

        if callback is not None and not self.stopped:
            callback(action_name)

    def on_animation_finished(self, animation, owner):
        if self.stopped or owner != "action":
            return

        if (
            self.current_action is None
            or self.current_animation_name is None
            or animation != self.current_animation_name
        ):
            return

        self.finish_action(self.current_action)

    def stop(self):
        if self.stopped:
            return

        print("Stop ActionController")

        self.stopped = True
        self.current_action = None
        self.current_animation_name = None
        self.finished_callback = None

        self.animation.remove_finished_callback(
            self.on_animation_finished
        )