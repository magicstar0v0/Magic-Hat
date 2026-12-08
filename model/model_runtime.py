class ModelRuntime:
    """管理单个桌宠模型的完整运行时生命周期。"""

    def __init__(self, pet, model_info, model):
        self.pet = pet
        self.model_info = model_info
        self.model = model

        self.animation_manager = None
        self.animation_channel = None
        self.animation_extras = None
        self.movement = None
        self.pet_controller = None
        self.action_controller = None
        self.status = None

        self.started = False
        self.closed = False

    # =================================
    # 启动
    # =================================

    def start(self):
        if self.started:
            print("Model runtime already started.")
            return

        if self.closed:
            raise RuntimeError(
                "Cannot restart a closed ModelRuntime."
            )

        from animation.animation_manager import AnimationManager
        from animation.animation_channel import AnimationChannel

        from controller.movement_controller import MovementController
        from controller.pet_controller import PetController
        from controller.action_controller import ActionController

        from status.pet_status import PetStatus

        print("Start model:", self.model_info.name)

        try:
            self.status = PetStatus(self.model_info)

            self.animation_manager = AnimationManager(
                self.pet.label,
                self.model,
            )

            self.animation_channel = AnimationChannel(
                self.animation_manager
            )

            from animation.extras import AnimationExtras

            self.animation_extras = AnimationExtras(
                self.pet,
                self.model,
            )
            self.animation_extras.install(self.animation_manager)

            self.movement = MovementController(self.pet)

            self.pet_controller = PetController(
                self.pet,
                self.animation_channel,
                self.movement,
                self.status,
            )

            self.status.bind_controller(self.pet_controller)

            self.action_controller = ActionController(
                self.pet,
                self.animation_channel,
                self.movement,
                pet_controller=self.pet_controller,
                status=self.status,
            )

            self.action_controller.set_finished_callback(
                self.pet.on_action_finished
            )

            if not self.animation_channel.play(
                "idle",
                owner="ai",
            ):
                raise RuntimeError(
                    "Failed to start the initial idle animation."
                )

            self.started = True

        except Exception:
            self.shutdown()
            raise

    # =================================
    # 安全清理工具
    # =================================

    @staticmethod
    def _safe_cleanup(label, callback):
        try:
            callback()
        except Exception as exc:
            print(
                f"{label} failed: "
                f"{type(exc).__name__}: {exc}"
            )

    # =================================
    # 关闭
    # =================================

    def shutdown(self):
        if self.closed:
            return

        model_name = getattr(
            self.model_info,
            "name",
            "Unknown",
        )

        # 防止重复进入关闭流程。
        self.closed = True

        print("Shutdown:", model_name)

        # 结算最后一段自然状态变化。
        self._safe_cleanup(
            "Update natural status",
            lambda: (
                self.status.update_natural_status()
                if self.status else None
            ),
        )

        self._safe_cleanup(
            "Stop natural status timer",
            lambda: (
                self.status.stop_natural_updates()
                if self.status else None
            ),
        )

        # 保存数据。
        self._safe_cleanup(
            "Save model status",
            self.save,
        )

        # 停止控制器并解除各自的动画结束监听。
        self._safe_cleanup(
            "Stop ActionController",
            lambda: (
                self.action_controller.stop()
                if self.action_controller else None
            ),
        )

        self._safe_cleanup(
            "Stop PetController",
            lambda: (
                self.pet_controller.stop()
                if self.pet_controller else None
            ),
        )

        # 关闭动画通道之前先卸掉帧特效/音效监听。
        self._safe_cleanup(
            "Dispose AnimationExtras",
            lambda: (
                self.animation_extras.dispose()
                if self.animation_extras else None
            ),
        )

        # 关闭通道，解除通道与管理器之间的监听关系。
        self._safe_cleanup(
            "Close AnimationChannel",
            lambda: (
                self.animation_channel.close()
                if self.animation_channel else None
            ),
        )

        # 最后销毁动画管理器及其当前动画。
        self._safe_cleanup(
            "Dispose AnimationManager",
            lambda: (
                self.animation_manager.dispose()
                if self.animation_manager else None
            ),
        )

        self.clear()

        print("Model unloaded:", model_name)

    # =================================
    # 保存
    # =================================

    def save(self):
        if self.model_info is not None:
            print("Save model:", self.model_info.name)

        if self.status:
            self.status.save()

    # =================================
    # 清理引用
    # =================================

    def clear(self):
        self.animation_manager = None
        self.animation_channel = None
        self.animation_extras = None
        self.movement = None
        self.pet_controller = None
        self.action_controller = None
        self.status = None

        self.model = None
        self.model_info = None

        self.started = False