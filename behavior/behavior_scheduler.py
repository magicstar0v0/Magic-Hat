from datetime import datetime, date
import math
import random

class BehaviorScheduler:
    """根据行为条件和桌宠当前属性选择行为。"""

    def __init__(self, model, status=None):
        self.model = model
        self.status = status
    # ==================================================
    # 基础校验工具
    # ==================================================

    @staticmethod

    def is_finite_number(value):
        """判断是否为有限数值，布尔值不视为数值。"""
        if isinstance(value, bool):
            return False
        if not isinstance(value, (int, float)):
            return False
        return math.isfinite(value)

    @staticmethod

    def to_finite_float(value):
        """安全转换为有限浮点数，失败时返回 None。"""
        try:
            result = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(result):
            return None
        return result

    @staticmethod

    def get_behavior_name(behavior):
        """安全获取行为名称。"""
        name = behavior.get("name")
        if not isinstance(name, str) or not name:
            return None
        return name
    # ==================================================
    # 时间
    # ==================================================

    def is_daytime(self):
        hour = datetime.now().hour
        return 6 <= hour < 18
    # ==================================================
    # 硬限制
    # ==================================================

    def can_execute(self, behavior, context):
        """判断行为是否满足全部硬性执行条件。"""
        if not isinstance(behavior, dict):
            return False
        name = self.get_behavior_name(behavior)
        if name is None:
            return False
        day_only = behavior.get("day_only", False)
        night_only = behavior.get("night_only", False)
        once_per_day = behavior.get("once_per_day", False)
        # 限制字段必须使用布尔值。
        if not all(
            isinstance(value, bool)
            for value in (day_only, night_only, once_per_day)
        ):
            return False
        # 同时限制白天和夜间属于冲突配置。
        if day_only and night_only:
            return False
        is_day = self.is_daytime()
        if day_only and not is_day:
            return False
        if night_only and is_day:
            return False
        if not self.check_min_wait(behavior, context):
            return False
        if not self.check_cooldown(behavior, context):
            return False
        if not self.check_once_per_day(behavior, context):
            return False
        if not self.check_status_requirements(behavior):
            return False
        return True

    def check_status_requirements(self, behavior):
        """

        检查属性硬性要求。

        示例：

        "status_requirements": {

            "energy": {"min": 1},

            "hunger": {"max": 80}

        }

        多个条件必须全部满足。

        """
        requirements = behavior.get("status_requirements", {})
        if not isinstance(requirements, dict):
            return False
        for key, limits in requirements.items():
            if self.status is None:
                return False
            if not isinstance(limits, dict):
                return False
            # 不接受未知的限制字段。
            if set(limits) - {"min", "max"}:
                return False
            value = self.status.get(key)
            if not self.is_finite_number(value):
                return False
            minimum = limits.get("min")
            maximum = limits.get("max")
            if (
                minimum is not None
                and not self.is_finite_number(minimum)
            ):
                return False
            if (
                maximum is not None
                and not self.is_finite_number(maximum)
            ):
                return False
            if (
                minimum is not None
                and maximum is not None
                and minimum > maximum
            ):
                return False
            if minimum is not None and value < minimum:
                return False
            if maximum is not None and value > maximum:
                return False
        return True
    # ==================================================
    # 最短等待时间
    # ==================================================

    def check_min_wait(self, behavior, context):
        """

        检查行为是否已满足 min_wait。

        min_wait 从该行为上一次实际结束时开始计算；

        从未执行过时，则从桌宠本次启动时间开始计算。

        """
        min_wait = behavior.get("min_wait")
        name = self.get_behavior_name(behavior)
        if name is None:
            return False
        if min_wait is None:
            return True
        min_wait = self.to_finite_float(min_wait)
        if min_wait is None or min_wait < 0:
            return False
        try:
            last_finished = context.get_last_finished(name)
            if last_finished is None:
                last_finished = context.started_at
        except (AttributeError, TypeError, ValueError):
            return False
        if not isinstance(last_finished, datetime):
            return False
        try:
            elapsed = (datetime.now() - last_finished).total_seconds()
        except (TypeError, ValueError, OverflowError):
            return False
        return self.is_finite_number(elapsed) and elapsed >= min_wait
    # ==================================================
    # 冷却
    # ==================================================

    def check_cooldown(self, behavior, context):
        """检查行为冷却时间是否合法且已经结束。"""
        cooldown = behavior.get("cooldown")
        name = self.get_behavior_name(behavior)
        if name is None:
            return False
        if cooldown is None:
            return True
        cooldown = self.to_finite_float(cooldown)
        # 非法冷却时间直接禁止该行为执行。
        if cooldown is None or cooldown < 0:
            return False
        try:
            last = context.get_last_cooldown(name)
        except (AttributeError, TypeError, ValueError):
            return False
        if last is None:
            return True
        if not isinstance(last, datetime):
            return False
        try:
            elapsed = (datetime.now() - last).total_seconds()
        except (TypeError, ValueError, OverflowError):
            # 例如时区不兼容。
            return False
        if not self.is_finite_number(elapsed):
            return False
        return elapsed >= cooldown
    # ==================================================
    # 一天一次
    # ==================================================

    def check_once_per_day(self, behavior, context):
        """检查行为是否已经在今天执行过。"""
        if not behavior.get("once_per_day", False):
            return True
        name = self.get_behavior_name(behavior)
        if name is None:
            return False
        try:
            record = context.get_daily_record(name)
        except (AttributeError, TypeError, ValueError):
            return False
        if record is None:
            return True
        # 兼容保存为 datetime 或 date 的记录。
        if isinstance(record, datetime):
            record = record.date()
        if not isinstance(record, date):
            return False
        return record != datetime.now().date()
    # ==================================================
    # 权重计算
    # ==================================================

    def calculate_weight(self, behavior, context):
        """计算最终权重：基础权重 × 重复惩罚 × 全部状态倍率。"""
        if not isinstance(behavior, dict):
            return 0
        weight = self.to_finite_float(behavior.get("weight", 0))
        if weight is None or weight <= 0:
            return 0
        name = self.get_behavior_name(behavior)
        if name is None:
            return 0
        # 重复行为惩罚是独立的历史行为因素。
        weight = self.apply_repeat_modifier(name, weight, context)
        if not self.is_finite_number(weight) or weight <= 0:
            return 0
        # 好感度、精力、饥饿等属性统一计算成一个总倍率，再统一相乘。
        multiplier = self.calculate_state_multiplier(behavior, context)
        if not self.is_finite_number(multiplier) or multiplier <= 0:
            return 0
        result = weight * multiplier
        if not self.is_finite_number(result) or result <= 0:
            return 0
        return result
    # ==================================================
    # 重复行为惩罚
    # ==================================================

    def apply_repeat_modifier(self, name, weight, context):
        """连续执行相同行为时降低其权重。"""
        if getattr(context, "last_behavior", None) != name:
            return weight
        repeat_count = getattr(context, "repeat_count", 0)
        if (
            isinstance(repeat_count, bool)
            or not isinstance(repeat_count, int)
            or repeat_count < 0
        ):
            return weight
        if repeat_count >= 1075:
            return 0
        penalty = 0.5 ** repeat_count
        result = int(weight * penalty)
        return max(1, result)
    # ==================================================
    # 统一状态倍率
    # ==================================================

    def calculate_state_multiplier(self, behavior, context):
        """

        计算好感度、精力、饥饿等所有属性倍率的乘积。

        favor 的 min/max 仍表示适用范围；超出范围时该行为权重为 0。

        favor.modifier 与 status_weight_modifiers 中命中的倍率处于同一乘区。

        每个属性的规则仍按列表顺序匹配第一个 value <= max 的规则。

        """
        total_multiplier = 1.0
        # 好感度：范围是适用条件，modifier 是普通倍率。
        favor_rule = behavior.get("favor")
        if favor_rule is not None:
            if not isinstance(favor_rule, dict):
                return 0
            minimum = self.to_finite_float(favor_rule.get("min", 0))
            maximum = self.to_finite_float(favor_rule.get("max", 100))
            favor_multiplier = self.to_finite_float(
                favor_rule.get("modifier", 1)
            )
            favor_value = self.to_finite_float(
                getattr(context, "favor", None)
            )
            if (
                minimum is None
                or maximum is None
                or favor_multiplier is None
                or favor_value is None
                or minimum > maximum
                or favor_multiplier < 0
            ):
                return 0
            if favor_value < minimum or favor_value > maximum:
                return 0
            total_multiplier *= favor_multiplier
        # 其他已持久化属性：energy、hunger，也可扩展其他属性。
        modifiers = behavior.get("status_weight_modifiers", {})
        if not isinstance(modifiers, dict):
            return 0
        if self.status is not None:
            for key, rules in modifiers.items():
                if not isinstance(rules, list):
                    # 保留现有容错：错误的单项配置不影响其他属性。
                    continue
                value = self.to_finite_float(self.status.get(key))
                if value is None:
                    # 属性缺失或损坏时，该属性不提供倍率修正。
                    continue
                for rule in rules:
                    if not isinstance(rule, dict):
                        continue
                    upper_bound = self.to_finite_float(rule.get("max"))
                    multiplier = self.to_finite_float(
                        rule.get("multiplier", 1)
                    )
                    if upper_bound is None or multiplier is None:
                        continue
                    multiplier = max(0.0, multiplier)
                    if value <= upper_bound:
                        total_multiplier *= multiplier
                        if not self.is_finite_number(total_multiplier):
                            return 0
                        break
        return total_multiplier
    # ==================================================
    # 选择行为
    # ==================================================

    def choose_behavior(self, context):
        """从符合条件的行为中进行加权随机选择。"""
        behaviors = []
        weights = []
        behavior_configs = self.model.get_behaviors()
        if not isinstance(behavior_configs, dict):
            return None
        for name, behavior in behavior_configs.items():
            if not isinstance(behavior, dict):
                continue
            data = behavior.copy()
            data["name"] = name
            # 在权重计算前统一过滤无效动画/移动配置，避免运行时才暴露错误。
            validator = getattr(self.model, "is_behavior_valid", None)
            if callable(validator):
                if not validator(name, data, check_feature=True):
                    continue
            else:
                # 兼容尚未升级 ModelLoader 的旧模型对象。
                behavior_type = data.get("type", "animation")
                if behavior_type == "animation":
                    resolver = getattr(self.model, "resolve_behavior_animation", None)
                    animation_name = resolver(name, data) if callable(resolver) else (
                        data.get("animation") if "animation" in data else name
                    )
                    if not isinstance(animation_name, str) or not animation_name:
                        continue
                    if self.model.get_animation(animation_name) is None:
                        continue
                elif behavior_type == "movement":
                    path = data.get("path", {})
                    path_type = path.get("type") if isinstance(path, dict) else None
                    if path_type == "horizontal":
                        resolver = getattr(self.model, "resolve_behavior_animation", None)
                        animation_name = resolver(name, data) if callable(resolver) else (
                            data.get("animation") if "animation" in data else name
                        )
                        if not isinstance(animation_name, str) or self.model.get_animation(animation_name) is None:
                            continue
                        feature = "horizontal"
                    elif path_type in ("random_xy", "random_point"):
                        mapping = data.get("direction_animations", {})
                        directions = (
                            "up", "down", "left", "right",
                            "up_left", "up_right", "down_left", "down_right",
                        )
                        if not isinstance(mapping, dict) or any(
                            not isinstance(mapping.get(direction), str)
                            or self.model.get_animation(mapping.get(direction)) is None
                            for direction in directions
                        ):
                            continue
                        feature = "point"
                    else:
                        continue
                    enabled = getattr(self.model, "is_movement_enabled", None)
                    if callable(enabled) and not enabled(feature):
                        continue
                else:
                    continue
            # 先检查硬限制。
            if not self.can_execute(data, context):
                continue
            # 再计算最终权重。
            weight = self.calculate_weight(data, context)
            if not self.is_finite_number(weight) or weight <= 0:
                continue
            behaviors.append(data)
            weights.append(weight)
        if not behaviors:
            return None
        # 归一化权重，防止多个很大的有限权重相加后溢出。
        max_weight = max(weights)
        if not self.is_finite_number(max_weight) or max_weight <= 0:
            return None
        normalized_weights = [
            weight / max_weight
            for weight in weights
        ]
        try:
            return random.choices(
                behaviors,
                weights=normalized_weights,
                k=1,
            )[0]
        except (ValueError, TypeError, OverflowError):
            # 防止异常权重影响主程序。
            return None
