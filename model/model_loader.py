import json
import math
import os
import warnings

from config import animation_extras

class ModelLoader:
    """负责加载桌宠模型配置，并检查配置的基本合法性。"""
    DICT_SECTIONS = (
        "animations",
        "behaviors",
        "action_effects",
        "default_status",
        "natural_status",
    )
    NON_NEGATIVE_FIELDS = (
        "weight",
        "min_wait",
        "cooldown",
        "duration",
    )

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.data = None
        self.validation_warnings = []
        self.user_actions = {}
        self.user_animations = {}
        self.load()
    # ==================================================
    # 配置加载
    # ==================================================

    def load(self):
        """读取配置，并执行基础结构和规则校验。"""
        file_path = os.path.join(self.path, "model.json")
        if not os.path.isdir(self.path):
            raise FileNotFoundError(
                f"模型目录不存在：{self.path}"
            )
        if not os.path.isfile(file_path):
            raise FileNotFoundError(
                f"找不到模型配置文件：{file_path}"
            )
        try:
            with open(file_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"模型配置文件 JSON 格式错误："
                f"第 {exc.lineno} 行，第 {exc.colno} 列："
                f"{exc.msg}"
            ) from exc
        if not isinstance(data, dict):
            raise ValueError(
                "model.json 的最外层必须是 JSON 对象。"
            )
        # 先检查配置结构，结构错误属于致命错误。
        for section in self.DICT_SECTIONS:
            if section not in data:
                continue
            if not isinstance(data[section], dict):
                raise ValueError(
                    f"model.json 中的 {section} 必须是对象。"
                )
        self.data = data
        self.validation_warnings = []
        # 结构加载完成后，检查具体配置。
        self._validate_metadata()
        self._validate_scale()
        self._validate_default_status()
        self._validate_movement_features()
        self._validate_behaviors()
        self._validate_animations()
        self._validate_action_effects()
        self._validate_action_labels()
        self._validate_action_animations()
        self._validate_natural_status()
        for message in self.validation_warnings:
            warnings.warn(
                message,
                UserWarning,
                stacklevel=2,
            )
    # ==================================================
    # 校验辅助方法
    # ==================================================

    def _warn(self, message):
        """记录配置问题，供调试和外部界面查看。"""
        self.validation_warnings.append(message)

    @staticmethod

    def _is_finite_number(value):
        """判断值是否为有限数值；布尔值不视为数值。"""
        if isinstance(value, bool):
            return False
        if not isinstance(value, (int, float)):
            return False
        return math.isfinite(value)

    @staticmethod

    def _is_non_negative_number(value):
        return (
            ModelLoader._is_finite_number(value)
            and value >= 0
        )

    def _validate_metadata(self):
        """基础字段必须是字符串；类型错误会让选择窗口/菜单无法显示。"""
        for field in ("id", "name", "preview"):
            if field not in self.data:
                continue
            value = self.data.get(field)
            if not isinstance(value, str) or not value.strip():
                self._warn(
                    f"配置项 {field} 必须是非空字符串，当前值：{value!r}"
                )

    def _status_names(self):
        default = self.data.get("default_status", {})
        return default if isinstance(default, dict) else {}

    def _validate_default_status(self):
        default = self.data.get("default_status")
        if default is None:
            return
        if not isinstance(default, dict):
            return
        for key, value in default.items():
            if not self._is_finite_number(value):
                self._warn(
                    f"default_status.{key} 必须是有限数值，"
                    f"当前值：{value!r}"
                )

    def _validate_status_effects(self, owner, item):
        effects = item.get("status_effects")
        if effects is None:
            return
        if not isinstance(effects, dict):
            self._warn(f"{owner} 的 status_effects 必须是对象。")
            return
        default = self._status_names()
        for status_name, value in effects.items():
            if status_name not in default:
                self._warn(
                    f"{owner} 的状态效果 {status_name} "
                    "不在 default_status 中，将被忽略。"
                )
            if not self._is_finite_number(value):
                self._warn(
                    f"{owner} 的状态效果 {status_name} "
                    f"必须是有限数值，当前值：{value!r}"
                )

    def _validate_scale(self):
        scale = self.data.get("scale", 1)
        if (
            not self._is_finite_number(scale)
            or scale <= 0
        ):
            self._warn(
                "配置项 scale 必须是大于 0 的有限数值，"
                "当前值无效。"
            )

    def _validate_movement_features(self):
        """校验移动能力开关；未配置时兼容旧模型，默认启用。"""
        features = self.data.get("movement_features", {})
        if not isinstance(features, dict):
            self._warn("movement_features 必须是对象；将按默认启用处理。")
            return
        for name in ("horizontal", "point"):
            if name in features and not isinstance(features[name], bool):
                self._warn(
                    f"movement_features.{name} 必须是布尔值；将按默认启用处理。"
                )
    # ==================================================
    # 行为配置校验
    # ==================================================

    def _validate_behaviors(self):
        behaviors = self.data.get("behaviors", {})
        for name, behavior in behaviors.items():
            if not isinstance(behavior, dict):
                self._warn(
                    f"行为 {name} 的配置必须是对象，"
                    "该行为可能无法正常执行。"
                )
                continue
            for field in self.NON_NEGATIVE_FIELDS:
                if field not in behavior:
                    continue
                value = behavior[field]
                if not self._is_non_negative_number(value):
                    self._warn(
                        f"行为 {name} 的 {field} "
                        f"必须是非负有限数值，当前值：{value!r}"
                    )
            for flag in ("day_only", "night_only", "once_per_day"):
                if flag in behavior and not isinstance(behavior[flag], bool):
                    self._warn(
                        f"行为 {name} 的 {flag} 必须是布尔值，"
                        f"当前值：{behavior[flag]!r}；该行为会被禁用。"
                    )
            self._validate_status_effects(
                f"行为 {name}",
                behavior,
            )
            behavior_type = behavior.get("type", "animation")
            if behavior_type == "movement":
                self._validate_movement_behavior(name, behavior)
            elif behavior_type == "animation":
                self._validate_animation_behavior(name, behavior)
            else:
                self._warn(
                    f"行为 {name} 的 type={behavior_type!r} 不受支持；"
                    "可用值：animation、movement。"
                )
            self._validate_status_requirements(
                name,
                behavior,
            )
            self._validate_favor(name, behavior)
            self._validate_status_weight_modifiers(
                name,
                behavior,
            )

    def _validate_animation_behavior(self, name, behavior):
        """普通动画行为使用统一的显式绑定/同名回退规则。"""
        self._validate_animation_binding(name, behavior, category="动画行为")

    def _validate_animation_binding(self, name, behavior, category):
        """显式 animation 优先；仅在字段完全缺省时才回退到行为同名动画。"""
        if "animation" in behavior:
            animation_name = behavior.get("animation")
            source = "显式指定的"
        else:
            animation_name = name
            source = "按行为名称自动匹配的"
        animations = self.data.get("animations", {})
        if not isinstance(animation_name, str) or not animation_name:
            self._warn(
                f"{category} {name} 的 animation 必须是非空动画名称；"
                "显式配置无效时不会回退到同名动画。"
            )
        elif not isinstance(animations, dict) or not isinstance(animations.get(animation_name), dict):
            self._warn(
                f"{category} {name}{source}动画 {animation_name!r} 不存在于 animations。"
            )

    def resolve_behavior_animation(self, behavior_name, behavior=None):
        """解析普通动画/水平移动行为动画；无效或资源缺失时返回 None。"""
        if behavior is None:
            behavior = self.get_behavior(behavior_name)
        if not isinstance(behavior, dict):
            return None
        behavior_type = behavior.get("type", "animation")
        if behavior_type == "movement":
            path = behavior.get("path")
            if not isinstance(path, dict) or path.get("type") != "horizontal":
                return None
        elif behavior_type != "animation":
            return None
        animation_name = behavior.get("animation") if "animation" in behavior else behavior_name
        if not isinstance(animation_name, str) or not animation_name:
            return None
        if self.get_animation(animation_name) is None:
            return None
        return animation_name

    def is_behavior_valid(self, behavior_name, behavior=None, check_feature=True):
        """判断行为的动画资源、移动路径及移动开关是否可用。"""
        if behavior is None:
            behavior = self.get_behavior(behavior_name)
        if not isinstance(behavior, dict):
            return False
        behavior_type = behavior.get("type", "animation")
        if behavior_type == "animation":
            # duration 写成字符串会在运行时比较时抛异常；直接判该行为无效。
            duration = behavior.get("duration")
            if duration is not None and not self._is_non_negative_number(duration):
                return False
            return self.resolve_behavior_animation(behavior_name, behavior) is not None
        if behavior_type != "movement":
            return False
        path = behavior.get("path")
        if not isinstance(path, dict):
            return False
        speed = behavior.get("speed", 3)
        if not self._is_finite_number(speed) or speed <= 0:
            return False
        path_type = path.get("type")
        if path_type == "horizontal":
            if check_feature and not self.is_movement_enabled("horizontal"):
                return False
            minimum = path.get("distance_min", 200)
            maximum = path.get("distance_max", 600)
            if (
                not self._is_finite_number(minimum) or minimum <= 0
                or not self._is_finite_number(maximum) or maximum < minimum
            ):
                return False
            weights = path.get("direction_weights", {"left": 65, "right": 35})
            if not isinstance(weights, dict):
                return False
            left = weights.get("left", 65)
            right = weights.get("right", 35)
            if (
                not self._is_finite_number(left) or left < 0
                or not self._is_finite_number(right) or right < 0
                or left + right <= 0
            ):
                return False
            return self.resolve_behavior_animation(behavior_name, behavior) is not None
        if path_type not in ("random_xy", "random_point"):
            return False
        if check_feature and not self.is_movement_enabled("point"):
            return False
        area = path.get("area")
        if not isinstance(area, dict):
            return False
        for key in ("x", "y", "width", "height"):
            value = area.get(key)
            if not self._is_finite_number(value) or not 0 <= value <= 1:
                return False
        if area["x"] + area["width"] > 1 or area["y"] + area["height"] > 1:
            return False
        radius = path.get("radius")
        if not self._is_finite_number(radius) or radius <= 0:
            return False
        if path_type == "random_point":
            points = path.get("points")
            if not isinstance(points, list) or not points:
                return False
            for point in points:
                if not isinstance(point, dict):
                    return False
                x, y = point.get("x"), point.get("y")
                if (
                    not self._is_finite_number(x) or not 0 <= x <= 1
                    or not self._is_finite_number(y) or not 0 <= y <= 1
                ):
                    return False
        mapping = behavior.get("direction_animations")
        if not isinstance(mapping, dict):
            return False
        for direction in ("up", "down", "left", "right", "up_left", "up_right", "down_left", "down_right"):
            animation_name = mapping.get(direction)
            if not isinstance(animation_name, str) or not animation_name:
                return False
            if self.get_animation(animation_name) is None:
                return False
        return True

    def _validate_movement_behavior(self, name, behavior):
        """按 path.type 校验移动行为，不再根据行为名称推断移动类型。"""
        speed = behavior.get("speed", 3)
        if not self._is_finite_number(speed) or speed <= 0:
            self._warn(f"移动行为 {name} 的 speed 必须是大于 0 的有限数值。")
        path = behavior.get("path")
        if not isinstance(path, dict):
            self._warn(f"移动行为 {name} 的 path 必须是对象。")
            return
        path_type = path.get("type")
        if path_type == "horizontal":
            minimum = path.get("distance_min", 200)
            maximum = path.get("distance_max", 600)
            if not self._is_finite_number(minimum) or minimum <= 0:
                self._warn(f"移动行为 {name} 的 path.distance_min 必须是大于 0 的有限数值。")
            if not self._is_finite_number(maximum) or maximum <= 0:
                self._warn(f"移动行为 {name} 的 path.distance_max 必须是大于 0 的有限数值。")
            elif self._is_finite_number(minimum) and maximum < minimum:
                self._warn(f"移动行为 {name} 的 path.distance_max 不应小于 distance_min。")
            weights = path.get("direction_weights", {"left": 65, "right": 35})
            if not isinstance(weights, dict):
                self._warn(f"移动行为 {name} 的 path.direction_weights 必须是对象。")
            else:
                for direction in ("left", "right"):
                    if direction in weights and (
                        not self._is_finite_number(weights[direction])
                        or weights[direction] < 0
                    ):
                        self._warn(
                            f"移动行为 {name} 的 path.direction_weights.{direction} "
                            "必须是非负有限数值。"
                        )
                if all(k in weights for k in ("left", "right")) and weights["left"] + weights["right"] <= 0:
                    self._warn(f"移动行为 {name} 的 path.direction_weights 左右权重不能同时为 0。")
            self._validate_animation_binding(name, behavior, category="水平移动行为")
        elif path_type in ("random_xy", "random_point"):
            area = path.get("area")
            if not isinstance(area, dict):
                self._warn(f"移动行为 {name} 的 path.area 必须是对象。")
            else:
                for key in ("x", "y", "width", "height"):
                    value = area.get(key)
                    if not self._is_finite_number(value) or not 0 <= value <= 1:
                        self._warn(
                            f"移动行为 {name} 的 path.area.{key} 必须是 0 到 1 之间的有限数值。"
                        )
                if all(self._is_finite_number(area.get(k)) for k in ("x", "y", "width", "height")):
                    if area["x"] + area["width"] > 1 or area["y"] + area["height"] > 1:
                        self._warn(f"移动行为 {name} 的 path.area 超出屏幕比例边界。")
            radius = path.get("radius")
            if not self._is_finite_number(radius) or radius <= 0:
                self._warn(f"移动行为 {name} 的 path.radius 必须是大于 0 的有限数值。")
            if path_type == "random_point":
                points = path.get("points")
                if not isinstance(points, list) or not points:
                    self._warn(
                        f"移动行为 {name} 使用 random_point 时，path.points 必须是非空列表。"
                    )
                else:
                    for point in points:
                        if (
                            not isinstance(point, dict)
                            or not self._is_finite_number(point.get("x"))
                            or not self._is_finite_number(point.get("y"))
                            or not 0 <= point["x"] <= 1
                            or not 0 <= point["y"] <= 1
                        ):
                            self._warn(
                                f"移动行为 {name} 的 path.points 每项必须包含 0 到 1 之间的 x、y 比例。"
                            )
                            break
            mapping = behavior.get("direction_animations")
            required_directions = (
                "up", "down", "left", "right",
                "up_left", "up_right", "down_left", "down_right",
            )
            if not isinstance(mapping, dict):
                self._warn(f"移动行为 {name} 的 direction_animations 必须是对象。")
            else:
                animations = self.data.get("animations", {})
                for direction in required_directions:
                    animation_name = mapping.get(direction)
                    if not isinstance(animation_name, str) or not animation_name:
                        self._warn(
                            f"移动行为 {name} 的 direction_animations 缺少有效的 {direction} 动画名称。"
                        )
                    elif not isinstance(animations, dict) or not isinstance(animations.get(animation_name), dict):
                        self._warn(
                            f"移动行为 {name} 的 {direction} 动画 {animation_name!r} 不存在于 animations。"
                        )
        else:
            self._warn(
                f"移动行为 {name} 的 path.type={path_type!r} 不受支持；"
                "可用值：horizontal、random_xy、random_point。"
            )

    def _validate_status_requirements(self, name, behavior):
        requirements = behavior.get("status_requirements", {})
        if not isinstance(requirements, dict):
            self._warn(
                f"行为 {name} 的 status_requirements 必须是对象。"
            )
            return
        for status_name, limits in requirements.items():
            if status_name not in self._status_names():
                self._warn(
                    f"行为 {name} 的状态要求 {status_name} "
                    "不在 default_status 中；该行为将永久无法满足条件。"
                )
            if not isinstance(limits, dict):
                self._warn(
                    f"行为 {name} 的状态要求 "
                    f"{status_name} 必须是对象。"
                )
                continue
            unknown_fields = set(limits) - {"min", "max"}
            if unknown_fields:
                self._warn(
                    f"行为 {name} 的状态要求 {status_name} "
                    f"包含未知字段：{sorted(unknown_fields)}"
                )
            minimum = limits.get("min")
            maximum = limits.get("max")
            if (
                minimum is not None
                and not self._is_finite_number(minimum)
            ):
                self._warn(
                    f"行为 {name} 的状态要求 {status_name}.min "
                    "必须是有限数值。"
                )
                continue
            if (
                maximum is not None
                and not self._is_finite_number(maximum)
            ):
                self._warn(
                    f"行为 {name} 的状态要求 {status_name}.max "
                    "必须是有限数值。"
                )
                continue
            if (
                minimum is not None
                and maximum is not None
                and minimum > maximum
            ):
                self._warn(
                    f"行为 {name} 的状态要求 {status_name} "
                    "存在冲突：min 大于 max。"
                )

    def _validate_favor(self, name, behavior):
        favor = behavior.get("favor")
        if favor is None:
            return
        if not isinstance(favor, dict):
            self._warn(
                f"行为 {name} 的 favor 必须是对象。"
            )
            return
        for field in ("min", "max", "modifier"):
            if field not in favor:
                continue
            value = favor[field]
            if not self._is_finite_number(value):
                self._warn(
                    f"行为 {name} 的 favor.{field} "
                    "必须是有限数值。"
                )
        minimum = favor.get("min", 0)
        maximum = favor.get("max", 100)
        if (
            self._is_finite_number(minimum)
            and self._is_finite_number(maximum)
            and minimum > maximum
        ):
            self._warn(
                f"行为 {name} 的 favor 配置存在冲突："
                "min 大于 max。"
            )

    def _validate_status_weight_modifiers(
        self,
        name,
        behavior,
    ):
        modifiers = behavior.get(
            "status_weight_modifiers",
            {},
        )
        if not isinstance(modifiers, dict):
            self._warn(
                f"行为 {name} 的 status_weight_modifiers "
                "必须是对象。"
            )
            return
        for status_name, rules in modifiers.items():
            if status_name not in self._status_names():
                self._warn(
                    f"行为 {name} 的状态权重规则 {status_name} "
                    "不在 default_status 中；该规则不会生效。"
                )
            if not isinstance(rules, list):
                self._warn(
                    f"行为 {name} 的状态权重规则 "
                    f"{status_name} 必须是列表。"
                )
                continue
            previous_max = None
            for index, rule in enumerate(rules):
                if not isinstance(rule, dict):
                    self._warn(
                        f"行为 {name} 的状态权重规则 "
                        f"{status_name}[{index}] 必须是对象。"
                    )
                    continue
                maximum = rule.get("max")
                multiplier = rule.get("multiplier", 1)
                if not self._is_finite_number(maximum):
                    self._warn(
                        f"行为 {name} 的状态权重规则 "
                        f"{status_name}[{index}].max "
                        "必须是有限数值。"
                    )
                    continue
                if not self._is_finite_number(multiplier):
                    self._warn(
                        f"行为 {name} 的状态权重规则 "
                        f"{status_name}[{index}].multiplier "
                        "必须是有限数值。"
                    )
                    continue
                if multiplier < 0:
                    self._warn(
                        f"行为 {name} 的状态权重规则 "
                        f"{status_name}[{index}] "
                        "倍率为负数，将导致不合理的权重。"
                    )
                if (
                    previous_max is not None
                    and maximum < previous_max
                ):
                    self._warn(
                        f"行为 {name} 的状态权重规则 "
                        f"{status_name} 的 max 没有按升序排列。"
                        "当前调度器按列表顺序匹配，"
                        "请确认规则顺序符合预期。"
                    )
                previous_max = maximum
    # ==================================================
    # 动画配置校验
    # ==================================================

    def _validate_animations(self):
        animations = self.data.get("animations", {})
        for name, animation in animations.items():
            if not isinstance(animation, dict):
                self._warn(
                    f"动画 {name} 的配置必须是对象。"
                )
                continue
            animation_type = animation.get("type")
            if animation_type not in ("gif", "sequence"):
                self._warn(
                    f"动画 {name} 的 type 无效："
                    f"{animation_type!r}。"
                    "目前仅支持 gif 和 sequence。"
                )
                continue
            interval = animation.get("interval", 300)
            if (
                not self._is_non_negative_number(interval)
                or interval <= 0
            ):
                self._warn(
                    f"动画 {name} 的 interval "
                    "必须是大于 0 的有限数值。"
                )
            if "loop" in animation and not isinstance(
                animation["loop"],
                bool,
            ):
                self._warn(
                    f"动画 {name} 的 loop 必须是布尔值。"
                )
            if animation_type == "gif":
                file_name = animation.get("file")
                if not isinstance(file_name, str) or not file_name:
                    self._warn(
                        f"GIF 动画 {name} 缺少有效的 file 字段。"
                    )
                    continue
                file_path = os.path.join(self.path, file_name)
                if not os.path.isfile(file_path):
                    self._warn(
                        f"动画 {name} 的文件不存在：{file_path}"
                    )
            elif animation_type == "sequence":
                frames = animation.get("frames")
                if (
                    not isinstance(frames, list)
                    or not frames
                ):
                    self._warn(
                        f"序列动画 {name} 的 frames "
                        "必须是非空列表。"
                    )
                    continue
                for index, frame in enumerate(frames):
                    if not isinstance(frame, str) or not frame:
                        self._warn(
                            f"序列动画 {name} 的第 {index + 1} "
                            "帧路径无效。"
                        )
                        continue
                    frame_path = os.path.join(
                        self.path,
                        frame,
                    )
                    if not os.path.isfile(frame_path):
                        self._warn(
                            f"动画 {name} 的第 {index + 1} "
                            f"帧文件不存在：{frame_path}"
                        )
    # ==================================================
    # 动作效果与自然状态配置校验
    # ==================================================

    def _validate_action_effects(self):
        action_effects = self.data.get("action_effects", {})
        for action_name, action in action_effects.items():
            if not isinstance(action, dict):
                self._warn(
                    f"玩家动作 {action_name} 的配置必须是对象。"
                )
                continue
            effects = action.get("status_effects", {})
            if not isinstance(effects, dict):
                self._warn(
                    f"玩家动作 {action_name} 的 "
                    "status_effects 必须是对象。"
                )
                continue
            for status_name, value in effects.items():
                if status_name not in self._status_names():
                    self._warn(
                        f"玩家动作 {action_name} 的状态效果 "
                        f"{status_name} 不在 default_status 中，将被忽略。"
                    )
                if not self._is_finite_number(value):
                    self._warn(
                        f"玩家动作 {action_name} 的状态效果 "
                        f"{status_name} 必须是有限数值。"
                    )

    def _validate_action_labels(self):
        labels = self.data.get("action_labels")
        if labels is None:
            return
        if not isinstance(labels, dict):
            self._warn("action_labels 必须是对象。")
            return
        actions = self.get_actions()
        for action_name, label in labels.items():
            if action_name not in actions:
                self._warn(
                    f"action_labels 里的 {action_name!r} 不是已声明的动作，"
                    "该标签不会生效。"
                )
            if not isinstance(label, str) or not label.strip():
                self._warn(
                    f"动作 {action_name} 的标签必须是非空字符串，"
                    f"当前值：{label!r}"
                )

    def _validate_action_animations(self):
        section = self.data.get("action_animations")
        if section is None:
            return
        if not isinstance(section, dict):
            self._warn("action_animations 必须是对象。")
            return

        actions = self.get_model_actions()
        animations = self.data.get("animations", {})

        for action_name, animation_name in section.items():
            if action_name not in actions and action_name != "click":
                self._warn(
                    f"action_animations 里的 {action_name!r} 不是已声明的动作，"
                    "该映射不会生效。"
                )
            if animation_name is None:
                # 显式表示“这个动作不播放动画”。
                continue
            if not isinstance(animation_name, str) or not animation_name:
                self._warn(
                    f"动作 {action_name} 的动画映射必须是非空动画名称或 null。"
                )
            elif (
                not isinstance(animations, dict)
                or not isinstance(animations.get(animation_name), dict)
            ):
                self._warn(
                    f"动作 {action_name} 映射的动画 "
                    f"{animation_name!r} 不存在于 animations。"
                )

    def _validate_natural_status(self):
        config = self.data.get("natural_status", {})
        if not isinstance(config, dict):
            return
        max_hours = config.get("max_offline_hours")
        if max_hours is not None and (
            not self._is_non_negative_number(max_hours)
        ):
            self._warn(
                "natural_status.max_offline_hours "
                "必须是非负有限数值。"
            )
        changes = config.get("changes", {})
        if not isinstance(changes, dict):
            self._warn(
                "natural_status.changes 必须是对象。"
            )
            return
        for status_name, change in changes.items():
            if status_name not in self._status_names():
                self._warn(
                    f"自然状态变化 {status_name} 不在 default_status 中，"
                    "将被忽略。"
                )
            if not isinstance(change, dict):
                self._warn(
                    f"自然状态变化 {status_name} 必须是对象。"
                )
                continue
            if "per_minute" not in change:
                continue
            value = change["per_minute"]
            if not self._is_finite_number(value):
                self._warn(
                    f"自然状态变化 {status_name}.per_minute "
                    "必须是有限数值。"
                )
    # ==================================================
    # 基础信息
    # ==================================================

    def get_name(self):
        return self.data.get("name", "Unknown")

    def get_scale(self):
        return self.data.get("scale", 1)
    # ==================================================
    # 行为
    # ==================================================

    def get_behavior(self, name):
        behaviors = self.data.get("behaviors", {})
        behavior = behaviors.get(name)
        if not isinstance(behavior, dict):
            return None
        return behavior

    def get_behaviors(self):
        behaviors = self.data.get("behaviors", {})
        if not isinstance(behaviors, dict):
            return {}
        return behaviors

    def get_movement_features(self):
        """缺少开关或开关值非法时默认 True；行为配置仍然是必需条件。"""
        features = self.data.get("movement_features", {})
        if not isinstance(features, dict):
            features = {}
        return {
            name: features.get(name) if isinstance(features.get(name), bool) else True
            for name in ("horizontal", "point")
        }

    def is_movement_enabled(self, name):
        if name not in ("horizontal", "point"):
            return False
        return self.get_movement_features()[name]
    # ==================================================
    # 状态效果
    # ==================================================

    def get_status_effects(
        self,
        name,
        category="behaviors",
    ):
        """

        获取行为或玩家动作对应的状态效果。

        behaviors:

            AI 行为，例如 walk、sleep。

        action_effects:

            玩家动作，例如 click、feed、drink。

        """
        effects = self.data.get(category, {})
        if not isinstance(effects, dict):
            return {}
        item = effects.get(name, {})
        if not isinstance(item, dict):
            return {}

        if category == "action_effects":
            user_action = self.user_actions.get(name)
            if isinstance(user_action, dict):
                overlay = user_action.get("status_effects")
                return dict(overlay) if isinstance(overlay, dict) else {}

        result = item.get("status_effects", {})
        if not isinstance(result, dict):
            return {}
        return result

    # ==================================================
    # 玩家动作库
    # ==================================================

    def get_model_actions(self):
        """模型文件里声明的动作，不含用户 overlay。"""
        effects = self.data.get("action_effects", {})
        found = {}

        if isinstance(effects, dict):
            for name, value in effects.items():
                if isinstance(name, str) and name and isinstance(value, dict):
                    found[name] = value

        return found

    def set_user_actions(self, actions):
        """附加用户层动作；click 与模型既有动作不能被覆盖。"""
        cleaned = {}

        if not isinstance(actions, dict):
            self.user_actions = {}
            return

        model_actions = self.get_model_actions()

        for name, action in actions.items():
            if not isinstance(name, str) or not name.strip():
                continue

            name = name.strip()
            if name == "click" or name in model_actions:
                continue

            if not isinstance(action, dict):
                continue

            label = action.get("label")
            animation = action.get("animation")
            effects = action.get("status_effects")
            kind = action.get("kind", "click")
            trigger = action.get("trigger")

            if kind not in ("click", "proactive"):
                kind = "click"

            cleaned[name] = {
                "label": (
                    label.strip()
                    if isinstance(label, str) and label.strip()
                    else None
                ),
                "animation": (
                    animation.strip()
                    if isinstance(animation, str) and animation.strip()
                    else None
                ),
                "status_effects": (
                    dict(effects) if isinstance(effects, dict) else {}
                ),
                "kind": kind,
                "trigger": (
                    dict(trigger) if isinstance(trigger, dict) else {}
                ),
            }

        self.user_actions = cleaned

    def get_actions(self):
        """返回可用的玩家动作；click 永远存在。"""
        found = self.get_model_actions()

        # click 固定为内置动作，即使模型没有声明 action_effects.click。
        actions = {"click": found.get("click", {})}
        for name, value in found.items():
            if name != "click":
                actions[name] = value

        for name, value in self.user_actions.items():
            if name != "click" and name not in actions:
                actions[name] = value

        return actions

    def has_action(self, name):
        if not isinstance(name, str) or not name:
            return False
        return name in self.get_actions()

    def get_action_label(self, name):
        user_action = self.user_actions.get(name)
        if isinstance(user_action, dict):
            label = user_action.get("label")
            if isinstance(label, str) and label.strip():
                return label.strip()

        labels = self.data.get("action_labels", {})
        if isinstance(labels, dict):
            label = labels.get(name)
            if isinstance(label, str) and label.strip():
                return label.strip()

        defaults = {
            "click": "Click",
            "feed": "Feed",
            "drink": "Drink",
        }
        return defaults.get(name, str(name))

    def get_action_animation(self, name):
        """动作实际播放的动画名；None 表示这个动作不播放动画。"""
        user_action = self.user_actions.get(name)
        if isinstance(user_action, dict):
            animation = user_action.get("animation")
            if isinstance(animation, str) and animation.strip():
                return animation.strip()
            return None

        section = self.data.get("action_animations")
        if isinstance(section, dict) and name in section:
            animation = section.get(name)
            if isinstance(animation, str) and animation.strip():
                return animation.strip()
            return None

        return name

    def get_action_kind(self, name):
        if name == "click":
            return "click"

        action = self.get_actions().get(name)
        if not isinstance(action, dict):
            return "click"

        kind = action.get("kind", "click")
        return kind if kind in ("click", "proactive") else "click"

    def get_action_trigger(self, name):
        action = self.get_actions().get(name)
        if not isinstance(action, dict):
            return {}
        trigger = action.get("trigger")
        return dict(trigger) if isinstance(trigger, dict) else {}

    # ==================================================
    # 用户层动画
    # ==================================================

    def set_user_animations(self, animations):
        """附加用户层动画；路径必须是绝对路径。"""
        if not isinstance(animations, dict):
            self.user_animations = {}
            return

        cleaned = {}
        for name, animation in animations.items():
            if not isinstance(name, str) or not name.strip():
                continue
            if not isinstance(animation, dict):
                continue
            cleaned[name.strip()] = dict(animation)

        self.user_animations = cleaned

    def get_animation_names(self):
        names = []

        animations = self.data.get("animations", {})
        if isinstance(animations, dict):
            names.extend(animations.keys())

        for name in self.user_animations:
            if name not in names:
                names.append(name)

        return names

    def _normalize_user_animation(self, animation):
        if not isinstance(animation, dict):
            return None

        animation_type = animation.get("type")
        if animation_type not in ("gif", "sequence"):
            return None

        interval = animation.get("interval", 300)
        if (
            not self._is_non_negative_number(interval)
            or interval <= 0
        ):
            return None

        loop = animation.get("loop", True)
        if not isinstance(loop, bool):
            return None

        result = {
            "type": animation_type,
            "interval": interval,
            "loop": loop,
        }

        if animation_type == "gif":
            file_path = animation.get("file")
            if not isinstance(file_path, str) or not file_path:
                return None
            if not os.path.isabs(file_path) or not os.path.isfile(file_path):
                return None
            result["file"] = file_path
        else:
            frames = animation.get("frames")
            if not isinstance(frames, list) or not frames:
                return None
            frame_paths = []
            for frame in frames:
                if not isinstance(frame, str) or not frame:
                    return None
                if not os.path.isabs(frame) or not os.path.isfile(frame):
                    return None
                frame_paths.append(frame)
            result["frames"] = frame_paths

        animation_extras.attach_extras(result, animation)

        return result

    def check_user_animation(self, name):
        """返回用户动画的问题列表；空列表表示这个动画可用。"""
        animation = self.user_animations.get(name)

        if animation is None:
            return [f"用户动画 {name!r} 不存在。"]

        if not isinstance(animation, dict):
            return [f"用户动画 {name!r} 必须是对象。"]

        problems = []

        animation_type = animation.get("type")

        if animation_type not in ("gif", "sequence"):
            return [
                f"用户动画 {name!r} 的 type 必须是 gif 或 sequence，"
                f"当前值：{animation_type!r}"
            ]

        interval = animation.get("interval", 300)

        if (
            not self._is_non_negative_number(interval)
            or interval <= 0
        ):
            problems.append(
                f"用户动画 {name!r} 的 interval 必须是大于 0 的数字，"
                f"当前值：{interval!r}"
            )

        loop = animation.get("loop", True)

        if not isinstance(loop, bool):
            problems.append(
                f"用户动画 {name!r} 的 loop 必须是 true 或 false，"
                f"当前值：{loop!r}"
            )

        if animation_type == "gif":
            file_path = animation.get("file")

            if not isinstance(file_path, str) or not file_path:
                problems.append(f"用户动画 {name!r} 缺少 file。")
            elif not os.path.isfile(file_path):
                problems.append(
                    f"用户动画 {name!r} 的 GIF 文件不存在：{file_path}"
                )
        else:
            frames = animation.get("frames")

            if not isinstance(frames, list) or not frames:
                problems.append(
                    f"用户动画 {name!r} 的 frames 必须是非空数组。"
                )
            else:
                missing = [
                    frame
                    for frame in frames
                    if not isinstance(frame, str)
                    or not os.path.isfile(frame)
                ]

                if missing:
                    problems.append(
                        f"用户动画 {name!r} 缺少 {len(missing)} 个帧文件，"
                        f"例如：{missing[0]!r}"
                    )

        return problems

    # ==================================================
    # 动画
    # ==================================================

    def get_animation(self, name):
        """

        获取动画配置并转换资源路径。

        GIF:

            返回 type、interval、loop、file。

        Sequence:

            返回 type、interval、loop、frames。

        动画不存在或配置不合法时返回 None。

        """
        if name in self.user_animations:
            return self._normalize_user_animation(
                self.user_animations[name]
            )

        animations = self.data.get("animations", {})
        if not isinstance(animations, dict):
            return None
        anim = animations.get(name)
        if not isinstance(anim, dict):
            return None
        animation_type = anim.get("type")
        if animation_type not in ("gif", "sequence"):
            return None
        interval = anim.get("interval", 300)
        if (
            not self._is_non_negative_number(interval)
            or interval <= 0
        ):
            return None
        loop = anim.get("loop", True)
        if not isinstance(loop, bool):
            return None
        result = {
            "type": animation_type,
            "interval": interval,
            "loop": loop,
        }
        if animation_type == "gif":
            file_name = anim.get("file")
            if not isinstance(file_name, str) or not file_name:
                return None
            file_path = os.path.join(self.path, file_name)
            if not os.path.isfile(file_path):
                return None
            result["file"] = file_path
        else:
            frames = anim.get("frames")
            if (
                not isinstance(frames, list)
                or not frames
            ):
                return None
            frame_paths = []
            for frame in frames:
                if not isinstance(frame, str) or not frame:
                    return None
                frame_path = os.path.join(self.path, frame)
                if not os.path.isfile(frame_path):
                    return None
                frame_paths.append(frame_path)
            result["frames"] = frame_paths

        extras = animation_extras.extras_of(anim)

        if extras["effects"]:
            result["effects"] = extras["effects"]

        sounds = []

        for item in extras["sounds"]:
            file_path = item.get("file")

            if not isinstance(file_path, str) or not file_path:
                continue

            if not os.path.isabs(file_path):
                file_path = os.path.join(self.path, file_path)

            if not os.path.isfile(file_path):
                continue

            entry = dict(item)
            entry["file"] = file_path
            sounds.append(entry)

        if sounds:
            result["sounds"] = sounds

        return result
