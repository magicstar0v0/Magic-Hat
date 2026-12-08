class ModelSwitcher:
    """负责桌宠模型切换及失败恢复。"""

    def __init__(self, pet_window, model_controller):
        self.pet = pet_window
        self.model_controller = model_controller
        self.switching = False

    def switch(self, model_id):
        if self.switching:
            print("Model switch already in progress.")
            return False

        # 先验证模型，避免无效 ID 关闭当前桌宠。
        info = self.model_controller.get_info_by_id(model_id)

        if info is None:
            print("Model not found:", model_id)
            return False

        if (
            self.pet.model_info is not None
            and self.pet.model_info.id == info.id
        ):
            print("Model already active:", info.name)
            return True

        self.switching = True

        old_model = self.pet.model
        old_info = self.pet.model_info
        old_runtime = self.pet.runtime

        try:
            # 先加载目标模型，失败时不关闭旧模型。
            new_model = self.model_controller.load_model(info.id)

            if new_model is None:
                print("Model loading failed:", info.id)
                return False

            # 关闭旧模型的定时器和动画等资源。
            if old_runtime is not None:
                old_runtime.shutdown()

            try:
                # 创建并启动新模型。
                self.pet.init_pet(new_model, info)

            except Exception as exc:
                print(
                    f"Failed to start model '{info.id}': "
                    f"{type(exc).__name__}: {exc}"
                )

                # 尽可能清理未能启动的新运行时。
                failed_runtime = self.pet.runtime

                if (
                    failed_runtime is not None
                    and failed_runtime is not old_runtime
                ):
                    try:
                        failed_runtime.shutdown()
                    except Exception as cleanup_exc:
                        print(
                            "Failed to clean up new runtime:",
                            cleanup_exc,
                        )

                # 恢复控制器中记录的模型信息。
                self.model_controller.current_info = old_info
                self.model_controller.model = old_model

                # 尝试恢复旧模型。
                if old_model is not None and old_info is not None:
                    try:
                        self.pet.init_pet(old_model, old_info)
                        print("Previous model restored:", old_info.name)
                    except Exception as restore_exc:
                        print(
                            "Failed to restore previous model:",
                            restore_exc,
                        )

                return False

            # 持久化当前模型选择。
            if hasattr(self.pet, "user_config"):
                self.pet.user_config.set(
                    "current_model",
                    info.id,
                )

            print("Switch success:", info.name)
            return True

        finally:
            self.switching = False