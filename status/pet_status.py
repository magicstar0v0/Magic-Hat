import math
import time

from PyQt6.QtCore import QTimer

from status.status_manager import StatusManager


class PetStatus:
    """管理桌宠的持久状态、实时行为和自然状态变化。"""

    INTERNAL = {
        "model_info",
        "controller",
        "manager",
        "data",
        "current_behavior",
        "last_behavior",
        "behavior_time",
        "natural_timer",
    }

    def __init__(self, model_info):
        object.__setattr__(self, "model_info", model_info)
        object.__setattr__(self, "controller", None)

        object.__setattr__(
            self,
            "manager",
            StatusManager(
                model_info.get_data_path(),
                model_info.config.get("default_status", {}),
            ),
        )

        object.__setattr__(self, "data", self.manager.load())

        # 实时行为状态
        object.__setattr__(self, "current_behavior", "idle")
        object.__setattr__(self, "last_behavior", None)
        object.__setattr__(self, "behavior_time", 0)

        # 启动时结算离线期间的状态变化
        self.update_natural_status()

        # 在线期间每分钟更新一次
        timer = QTimer()
        timer.setInterval(60_000)
        timer.timeout.connect(self.update_natural_status)
        object.__setattr__(self, "natural_timer", timer)
        timer.start()

    # ==================================================
    # 数值处理
    # ==================================================

    @staticmethod
    def _to_finite_float(value):
        """将数值转换为有限浮点数；非法值返回 None。"""
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return None

        if not math.isfinite(number):
            return None

        return number

    def _normalize_status_value(self, key, value):
        """
        统一处理默认状态中的数值。

        level 暂不应用 0～100 的属性边界；
        其他默认状态数值限制在 0～100。
        返回 None 表示输入无效。
        """
        default_status = self.model_info.config.get(
            "default_status", {}
        )

        if key not in default_status:
            return value

        number = self._to_finite_float(value)
        if number is None:
            return None

        if key == "level":
            # 暂不在这里实现等级上下限或升级规则。
            return value

        number = max(0.0, min(100.0, number))
        return round(number, 2)

    # ==================================================
    # 自动保存
    # ==================================================

    def __setattr__(self, key, value):
        if key in self.INTERNAL:
            object.__setattr__(self, key, value)
            return

        data = self.__dict__.get("data")

        if data is not None and key in data:
            self.set(key, value)
            return

        object.__setattr__(self, key, value)

    def __getattr__(self, key):
        data = self.__dict__.get("data")

        if data is not None and key in data:
            return data[key]

        raise AttributeError(key)

    # ==================================================
    # 自然状态系统
    # ==================================================

    def update_natural_status(self):
        """
        根据距离上次更新的真实时间计算自然状态变化。
        在线与离线使用相同规则，完成后保存状态和时间戳。
        """

        now = time.time()
        previous = self.data.get("last_status_update")

        # 首次运行或旧存档没有时间戳时，只初始化时间戳。
        if previous is None:
            self.data["last_status_update"] = now
            self.save()
            return

        previous = self._to_finite_float(previous)

        if previous is None:
            # 时间戳损坏时重置时间，避免错误结算大量状态变化。
            self.data["last_status_update"] = now
            self.save()
            return

        elapsed_seconds = max(0.0, now - previous)

        settings = self.model_info.config.get(
            "natural_status", {}
        )

        max_hours = self._to_finite_float(
            settings.get("max_offline_hours", 168)
        )

        if max_hours is None:
            max_hours = 168.0

        max_hours = max(0.0, max_hours)
        elapsed_seconds = min(
            elapsed_seconds,
            max_hours * 3600,
        )
        elapsed_minutes = elapsed_seconds / 60.0

        changes = settings.get("changes", {})

        if not isinstance(changes, dict):
            changes = {}

        changed = False

        for key, rule in changes.items():
            # 仅处理已经存在的默认状态字段。
            if key not in self.model_info.config.get(
                "default_status", {}
            ):
                continue

            if key == "level":
                continue

            if isinstance(rule, dict):
                per_minute = rule.get("per_minute", 0)
            elif isinstance(rule, (int, float)):
                per_minute = rule
            else:
                continue

            per_minute = self._to_finite_float(per_minute)
            old_value = self._to_finite_float(
                self.data.get(key)
            )

            if per_minute is None or old_value is None:
                continue

            # 先限制变化速率，避免异常运算结果污染存档。
            delta = per_minute * elapsed_minutes

            if not math.isfinite(delta):
                continue

            new_value = self._normalize_status_value(
                key, old_value + delta
            )

            if new_value is None:
                continue

            if new_value != self.data[key]:
                self.data[key] = new_value
                changed = True

                print(
                    f"Natural status changed: "
                    f"{key} {old_value} -> {new_value}"
                )

        # 无论属性是否变化，都更新结算时间，避免重复结算。
        self.data["last_status_update"] = now
        self.save()

    def stop_natural_updates(self):
        """停止自然状态定时器。"""
        if self.natural_timer.isActive():
            self.natural_timer.stop()

    # ==================================================
    # 控制器绑定与行为同步
    # ==================================================

    def bind_controller(self, controller):
        self.controller = controller

    def update(self):
        if self.controller is None:
            return

        current = self.controller.current_behavior

        if current != self.current_behavior:
            self.last_behavior = self.current_behavior
            self.current_behavior = current
            self.save_runtime()

        if self.controller.behavior_start_time:
            self.behavior_time = (
                self.controller.get_behavior_elapsed()
            )
        else:
            self.behavior_time = 0

    # ==================================================
    # 行为与动作效果
    # ==================================================

    def apply_effects(self, effects):
        """
        统一结算行为或动作效果。

        示例：
            {"energy": -2, "favor": 1}

        只允许修改已存在的状态字段；
        level 暂不参与普通效果结算。
        """

        if not isinstance(effects, dict):
            return

        changed = False

        for key, amount in effects.items():
            if key not in self.model_info.config.get(
                "default_status", {}
            ):
                continue

            if key == "level":
                continue

            old_value = self._to_finite_float(
                self.data.get(key)
            )
            amount = self._to_finite_float(amount)

            if old_value is None or amount is None:
                continue

            new_value = self._normalize_status_value(
                key, old_value + amount
            )

            if new_value is None:
                continue

            if new_value != self.data[key]:
                self.data[key] = new_value
                changed = True

                print(
                    f"Status changed: "
                    f"{key} {old_value} -> {new_value}"
                )

        if changed:
            self.save()

    # ==================================================
    # 数据接口
    # ==================================================

    def get(self, key, default=None):
        return self.data.get(key, default)

    # ==================================================
    # 行为记忆（冷却 / 每日一次 / min_wait）
    # ==================================================

    def get_behavior_memory(self):
        memory = self.data.get("behavior_memory")
        return memory if isinstance(memory, dict) else {}

    def set_behavior_memory(self, memory):
        if not isinstance(memory, dict):
            return
        self.data["behavior_memory"] = memory
        self.save()

    # ==================================================
    # 主动动作记忆（触发冷却）
    # ==================================================

    def get_action_memory(self):
        memory = self.data.get("action_memory")
        return memory if isinstance(memory, dict) else {}

    def set_action_memory(self, memory):
        if not isinstance(memory, dict):
            return
        self.data["action_memory"] = memory
        self.save()

    def set(self, key, value):
        """设置状态；默认状态中的属性使用统一数值规则。"""

        if key not in self.data:
            return False

        normalized = self._normalize_status_value(key, value)

        if normalized is None:
            return False

        if self.data[key] == normalized:
            return True

        self.data[key] = normalized
        self.save()
        return True

    def save(self):
        self.manager.save(self.data)

    def get_all(self):
        result = self.data.copy()
        result.update({
            "behavior": self.current_behavior,
            "last_behavior": self.last_behavior,
            "behavior_time": self.behavior_time,
        })
        return result

    # ==================================================
    # 行为状态接口
    # ==================================================

    def get_current_behavior(self):
        return self.current_behavior

    def get_last_behavior(self):
        return self.last_behavior

    def get_behavior_time(self):
        return self.behavior_time

    def save_runtime(self):
        self.data["last_behavior"] = self.last_behavior
        self.data["behavior_time"] = self.behavior_time
        self.save()