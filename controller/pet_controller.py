from datetime import datetime
import math
import random
import time

from PyQt6.QtCore import QTimer
from core.pet_state import PetState
from core.direction import Direction
from core import system_info
from config import conditions as condition_rules
from behavior.behavior_scheduler import BehaviorScheduler
from behavior.behavior_context import BehaviorContext

class PetController:
    """管理桌宠自主行为和状态切换。移动类别由行为 path.type 决定。"""
    POINT_DIRECTIONS = (
        "up", "down", "left", "right",
        "up_left", "up_right", "down_left", "down_right",
    )

    def __init__(self, pet, animation_channel, movement_controller, status=None):
        self.pet = pet
        self.animation = animation_channel
        self.movement = movement_controller
        self.status = status
        self.state = None
        self.remaining_time = 0
        self.context = BehaviorContext(status=self.status)
        self.scheduler = BehaviorScheduler(self.pet.model, status=self.status)
        self._restore_behavior_memory()
        self.behavior_running = False
        self.current_behavior = "idle"
        self.current_animation_name = None
        self.behavior_start_time = None
        self.action_lock = 0
        self.stopped = False
        self._no_behavior_warned = False
        self._proactive_elapsed = 0
        self._proactive_cooldowns = {}
        self._started_at = time.time()
        self._last_tick = self._started_at
        self._resumed_at = None
        self._status_history = []
        self._last_history_at = 0.0
        self._system_cache = {}
        self._system_cache_at = 0.0
        self._counters = self._default_counters()
        self._last_memory_save = 0.0
        self._restore_action_memory()
        self.timer = QTimer()
        self.timer.timeout.connect(self.update)
        self.animation.add_finished_callback(self.on_animation_finished)
        self.animation.add_cycle_callback(self.on_animation_cycle)
        self.change_state(PetState.IDLE)
        self.timer.start(1000)
    # =================================
    # 工具
    # =================================

    def calculate_direction(self, target_x):
        return Direction.RIGHT if target_x > self.pet.x() else Direction.LEFT

    def _get_behavior_config(self, name=None):
        """取得当前模型中行为的原始配置。"""
        name = name or self.current_behavior
        getter = getattr(self.pet.model, "get_behavior", None)
        if not callable(getter):
            return None
        behavior = getter(name)
        return behavior if isinstance(behavior, dict) else None

    @staticmethod

    def _movement_kind(behavior):
        """返回 horizontal / point；非移动或未知 path.type 返回 None。"""
        if not isinstance(behavior, dict) or behavior.get("type") != "movement":
            return None
        path = behavior.get("path")
        if not isinstance(path, dict):
            return None
        path_type = path.get("type")
        if path_type == "horizontal":
            return "horizontal"
        if path_type in ("random_xy", "random_point"):
            return "point"
        return None

    def _movement_enabled(self, kind):
        """缺少旧版接口时兼容运行；正式 ModelLoader 提供该方法。"""
        checker = getattr(self.pet.model, "is_movement_enabled", None)
        if callable(checker):
            return bool(checker(kind))
        features_getter = getattr(self.pet.model, "get_movement_features", None)
        if callable(features_getter):
            features = features_getter()
            if isinstance(features, dict) and isinstance(features.get(kind), bool):
                return features[kind]
        return True

    def _resolve_behavior_animation(self, behavior_name, behavior):
        """统一解析显式 animation 或行为同名动画。"""
        resolver = getattr(self.pet.model, "resolve_behavior_animation", None)
        if callable(resolver):
            return resolver(behavior_name, behavior)
        animation_name = behavior.get("animation") if "animation" in behavior else behavior_name
        if not isinstance(animation_name, str) or not animation_name:
            return None
        return animation_name if self.pet.model.get_animation(animation_name) is not None else None

    def _is_valid_movement_behavior(self, behavior, check_feature=True):
        validator = getattr(self.pet.model, "is_behavior_valid", None)
        if callable(validator) and isinstance(behavior, dict):
            behavior_name = behavior.get("name") or self.current_behavior
            return bool(validator(behavior_name, behavior, check_feature=check_feature))
        kind = self._movement_kind(behavior)
        if kind is None:
            return False
        if check_feature and not self._movement_enabled(kind):
            return False
        model = self.pet.model
        if kind == "horizontal":
            name = behavior.get("name") or self.current_behavior
            return self._resolve_behavior_animation(name, behavior) is not None
        mapping = behavior.get("direction_animations")
        if not isinstance(mapping, dict):
            return False
        for direction in self.POINT_DIRECTIONS:
            animation_name = mapping.get(direction)
            if not isinstance(animation_name, str) or not animation_name:
                return False
            if model.get_animation(animation_name) is None:
                return False
        return True
    # =================================
    # 状态机
    # =================================

    def change_state(self, new_state):
        if self.stopped or self.state == new_state:
            return
        if self.state is not None:
            self.exit_state(self.state)
        self.state = new_state
        self.enter_state(new_state)

    def enter_state(self, state):
        if state == PetState.IDLE:
            self.enter_idle()
        elif state == PetState.WALK:
            self.enter_horizontal_movement()
        elif state == PetState.FLY:
            self.enter_point_movement()

    def exit_state(self, state):
        if state in (PetState.WALK, PetState.FLY):
            self.exit_movement()
    # =================================
    # Idle
    # =================================

    def enter_idle(self):
        if self.stopped:
            return
        self.animation.play("idle", owner="ai")
        if self.remaining_time <= 0:
            self.remaining_time = 10

    def update_idle(self):
        if self.behavior_running:
            return
        self.remaining_time -= 1
        if self.remaining_time > 0:
            return
        behavior = self.scheduler.choose_behavior(self.context)
        if behavior is None:
            # 所有行为都被状态/冷却挡住时，桌宠会一直发呆；
            # 只提示一次，方便定位“模型调参/饿到不能动”的问题。
            if not self._no_behavior_warned:
                print(
                    "No eligible behavior: check status requirements, "
                    "cooldowns or status_weight_modifiers."
                )
                self._no_behavior_warned = True
            self.remaining_time = 10
            return
        self._no_behavior_warned = False
        self.execute_behavior(behavior)
    # =================================
    # 移动行为
    # =================================

    def enter_horizontal_movement(self):
        behavior = self._get_behavior_config()
        if not self._is_valid_movement_behavior(behavior):
            self.finish_behavior(completed=False)
            return
        target_x = self.movement.generate_target(behavior)
        if target_x is None:
            self.finish_behavior(completed=False)
            return
        animation_name = self._resolve_behavior_animation(self.current_behavior, behavior)
        if animation_name is None:
            self.finish_behavior(completed=False)
            return
        self.current_animation_name = animation_name
        self.animation.set_direction(self.calculate_direction(target_x))
        if not self.animation.play(animation_name, owner="ai"):
            self.finish_behavior(completed=False)
            return
        self.movement.start_move(target_x, speed=behavior.get("speed", 3))

    def enter_point_movement(self):
        behavior = self._get_behavior_config()
        if not self._is_valid_movement_behavior(behavior):
            self.finish_behavior(completed=False)
            return
        target = self.movement.generate_point_target(behavior)
        if target is None:
            self.finish_behavior(completed=False)
            return
        target_x, target_y = target
        dx = target_x - self.pet.x()
        dy = target_y - self.pet.y()
        direction = self.movement.get_point_animation_name(dx, dy)
        mapping = behavior.get("direction_animations", {})
        animation_name = mapping.get(direction)
        if direction not in self.POINT_DIRECTIONS or not animation_name:
            self.finish_behavior(completed=False)
            return
        # 八方向素材按独立图片配置，不让旧的水平镜像机制再次翻转。
        self.animation.set_direction(Direction.RIGHT)
        if not self.animation.play(animation_name, owner="ai"):
            self.finish_behavior(completed=False)
            return
        self.movement.start_move(
            target_x, target_y, speed=behavior.get("speed", 3)
        )

    def exit_movement(self):
        self.movement.stop_move()

    def update_movement(self):
        if self.movement.is_finished():
            self.finish_behavior(completed=True)
    # =================================
    # 执行行为
    # =================================

    def execute_behavior(self, behavior):
        if self.stopped:
            return
        if behavior is None:
            self.change_state(PetState.IDLE)
            self.remaining_time = 3
            return
        name = behavior.get("name")
        if not isinstance(name, str) or not name:
            self.remaining_time = 3
            return
        behavior_type = behavior.get("type", "animation")
        movement_kind = self._movement_kind(behavior) if behavior_type == "movement" else None
        # 开关与行为配置必须同时满足；不合法的移动行为不记录冷却，避免误消耗机会。
        if behavior_type == "movement":
            if movement_kind is None or not self._is_valid_movement_behavior(behavior):
                print(f"Invalid or disabled movement behavior: {name}")
                self.remaining_time = 3
                self.change_state(PetState.IDLE)
                return
        resolved_animation = None
        if behavior_type == "animation":
            resolved_animation = self._resolve_behavior_animation(name, behavior)
            if resolved_animation is None:
                print(f"Invalid animation behavior: {name}")
                self.remaining_time = 3
                self.change_state(PetState.IDLE)
                return
        elif behavior_type != "movement":
            self.remaining_time = 3
            self.change_state(PetState.IDLE)
            return
        if self.status is not None:
            self.status.current_behavior = name
        self.behavior_running = True
        self.current_behavior = name
        self.current_animation_name = resolved_animation
        self.behavior_start_time = datetime.now()
        self.context.start_behavior(name)
        self.record_behavior(behavior)
        if behavior_type == "movement":
            if movement_kind == "horizontal":
                self.change_state(PetState.WALK)
            elif movement_kind == "point":
                self.change_state(PetState.FLY)
            else:
                self.finish_behavior(completed=False)
        elif behavior_type == "animation":
            success = self.animation.play(resolved_animation, owner="ai")
            if not success:
                self.finish_behavior(completed=False)
        else:
            self.finish_behavior(completed=False)
    # =================================
    # 行为记录
    # =================================

    def record_behavior(self, behavior):
        name = behavior["name"]
        if "cooldown" in behavior:
            self.context.record_cooldown(name)
        if behavior.get("once_per_day", False):
            self.context.record_daily(name)
        print("Execute:", name, datetime.now())
        self._save_behavior_memory()

    # =================================
    # 行为记忆持久化
    # =================================

    def _restore_behavior_memory(self):
        getter = getattr(self.status, "get_behavior_memory", None)

        if not callable(getter):
            return

        try:
            self.context.import_state(getter())
        except Exception as exc:
            print("Failed to restore behavior memory:", exc)

    def _save_behavior_memory(self):
        setter = getattr(self.status, "set_behavior_memory", None)

        if not callable(setter):
            return

        try:
            setter(self.context.export_state())
        except Exception as exc:
            print("Failed to save behavior memory:", exc)
    # =================================
    # 持续时间
    # =================================

    def check_duration(self):
        if not self.behavior_running:
            return
        current = self.context.current_behavior
        if current is None:
            return
        behavior = self.pet.model.get_behavior(current)
        if not isinstance(behavior, dict):
            return
        duration = behavior.get("duration")
        if duration is None or self.context.behavior_start_time is None:
            return

        # 用户手改 JSON 时 duration 可能是字符串/布尔/NaN；
        # 不能让比较异常把整个 QTimer 槽打崩。非法值直接结束该行为。
        if (
            isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration < 0
        ):
            print(
                f"Invalid duration for behavior '{current}': {duration!r}"
            )
            self.finish_behavior(completed=False)
            return

        elapsed = (datetime.now() - self.context.behavior_start_time).total_seconds()
        if elapsed >= duration:
            self.finish_behavior(completed=True)
    # =================================
    # 状态效果
    # =================================

    def apply_behavior_effect(self, behavior_name):
        if self.status is None:
            return
        getter = getattr(self.pet.model, "get_status_effects", None)
        if not callable(getter):
            return
        effects = getter(behavior_name, category="behaviors")
        if effects:
            self.status.apply_effects(effects)
    # =================================
    # 行为结束
    # =================================

    def finish_behavior(self, completed=True):
        if self.stopped or not self.behavior_running:
            return
        finished_name = self.current_behavior
        self.behavior_running = False
        if completed:
            self.apply_behavior_effect(finished_name)
        self.current_behavior = "idle"
        self.current_animation_name = None
        self.behavior_start_time = None
        self.context.finish_behavior()
        self.change_state(PetState.IDLE)

        # 动画类行为结束时状态本来就是 IDLE，change_state() 不会进入
        # enter_idle()，所以必须在这里重置等待时间，否则下一秒会立刻
        # 再抽一个行为，宠物会像卡住一样连续执行。
        if self.remaining_time <= 0:
            self.remaining_time = 10

        if not self.stopped and self.state == PetState.IDLE:
            self.animation.play("idle", owner="ai")

        self._save_behavior_memory()
    # =================================
    # 玩家动作打断
    # =================================

    def interrupt_behavior(self):
        if self.stopped:
            return
        if self.behavior_running:
            print("Interrupt behavior:", self.current_behavior)
        interrupted_name = self.current_behavior if self.behavior_running else None
        self.behavior_running = False
        self.current_behavior = "idle"
        self.current_animation_name = None
        self.behavior_start_time = None
        if interrupted_name is not None:
            self.context.finish_behavior()
            self._save_behavior_memory()
        else:
            self.context.current_behavior = None
            self.context.behavior_start_time = None
        self.movement.stop_move()
        self.action_lock = 3
        self.remaining_time = 3
        self.change_state(PetState.IDLE)
    # =================================
    # 更新
    # =================================

    def update(self):
        if self.stopped:
            return

        now = time.time()

        # 系统睡眠时定时器会跳一大步，用它来推断“刚从睡眠里醒来”。
        if now - self._last_tick > 120:
            self._resumed_at = now

        self._last_tick = now

        self._ensure_day_counters(now)
        self._sample_status_history(now)

        if self.status is not None:
            self.status.update()

        # 玩家按住或拖动桌宠时暂停自主行为，避免一边拖一边走。
        if (
            getattr(self.pet, "press_pos", None) is not None
            or getattr(self.pet, "_right_pressed", False)
        ):
            return

        if self.action_lock > 0:
            self.action_lock -= 1
            return
        self.check_duration()

        if self.state == PetState.IDLE and not self.behavior_running:

            self._proactive_elapsed += 1

            if self._proactive_elapsed >= 3:

                self._proactive_elapsed = 0

                if self._trigger_proactive_action():

                    return

        if self.state == PetState.IDLE:
            self.update_idle()
        elif self.state in (PetState.WALK, PetState.FLY):
            self.update_movement()

    # =================================
    # 主动触发动作
    # =================================

    def _unmet_conditions(self, trigger, action_id, context=None):
        """返回还没满足的条件描述；空列表表示全部通过。"""
        conditions = condition_rules.conditions_from_trigger(trigger)

        if not conditions:
            return []

        if context is None:
            context = self._condition_context()

        context = dict(context)
        context["action"] = action_id

        return condition_rules.blockers(conditions, context)

    # =================================
    # 条件判定上下文
    # =================================

    @staticmethod
    def _default_counters():
        return {
            "day": "",
            "interactions_today": 0,
            "last_interaction": 0.0,
            "clicks": [],
            "trigger_day": "",
            "trigger_counts": {},
            "trigger_hour": 0,
            "trigger_hour_counts": {},
        }

    def _local_now(self, now):
        try:
            return datetime.fromtimestamp(now)
        except (TypeError, ValueError, OSError):
            return datetime.now()

    def _ensure_day_counters(self, now=None):
        """跨天/跨小时时重置计数，并按天丢掉过期的点击记录。"""
        if now is None:
            now = time.time()

        local = self._local_now(now)
        today = local.strftime("%Y-%m-%d")
        hour = int(now // 3600)

        counters = self._counters

        if counters.get("day") != today:
            counters["day"] = today
            counters["interactions_today"] = 0

        if counters.get("trigger_day") != today:
            counters["trigger_day"] = today
            counters["trigger_counts"] = {}

        if counters.get("trigger_hour") != hour:
            counters["trigger_hour"] = hour
            counters["trigger_hour_counts"] = {}

        clicks = counters.get("clicks")

        if isinstance(clicks, list):
            counters["clicks"] = [
                stamp
                for stamp in clicks
                if isinstance(stamp, (int, float))
                and not isinstance(stamp, bool)
                and now - stamp <= 120
            ]

        return counters

    def _sample_status_history(self, now):
        """每 60 秒记一次状态快照，最多保留 2 小时。"""
        if now - self._last_history_at < 60:
            return

        self._last_history_at = now

        if self.status is None:
            return

        try:
            values = dict(self.status.get_all() or {})
        except Exception:
            return

        self._status_history.append((now, values))
        self._status_history = [
            (stamp, data)
            for stamp, data in self._status_history
            if now - stamp <= 7200
        ][-120:]

    def _system_snapshot(self, now):
        """系统信息缓存 5 秒，避免每次判定都打一圈 Win32。"""
        if (
            self._system_cache
            and now - self._system_cache_at < 5
        ):
            return self._system_cache

        try:
            snapshot = system_info.snapshot()
        except Exception:
            snapshot = {}

        if not isinstance(snapshot, dict):
            snapshot = {}

        self._system_cache = snapshot
        self._system_cache_at = now
        return snapshot

    def _condition_context(self, now=None):
        if now is None:
            now = time.time()

        try:
            now = float(now)
        except (TypeError, ValueError):
            now = time.time()

        local = self._local_now(now)

        status = {}

        if self.status is not None:
            try:
                status = dict(self.status.get_all() or {})
            except Exception:
                status = {}

        self._ensure_day_counters(now)

        return {
            "now": now,
            "local": local,
            "today": local.strftime("%Y-%m-%d"),
            "hour_bucket": int(now // 3600),
            "status": status,
            "history": list(self._status_history),
            "counters": self._counters,
            "cooldowns": self._proactive_cooldowns,
            "behavior": (
                self.current_behavior
                if self.behavior_running
                else "idle"
            ),
            "behavior_running": bool(self.behavior_running),
            "started_at": self._started_at,
            "resumed_at": self._resumed_at,
            "system": self._system_snapshot(now),
        }

    def record_interaction(self, kind="click"):
        """记录一次用户互动，供 since_interaction / click_streak 使用。"""
        now = time.time()

        self._ensure_day_counters(now)

        counters = self._counters
        counters["last_interaction"] = now
        counters["interactions_today"] = (
            int(counters.get("interactions_today", 0)) + 1
        )

        if kind == "click":
            clicks = counters.get("clicks")

            if not isinstance(clicks, list):
                clicks = []

            clicks.append(now)
            counters["clicks"] = clicks

        # 存档别写太勤，最多每 15 秒落一次盘。
        if now - self._last_memory_save >= 15:
            self._save_action_memory()

        return counters

    def _record_trigger(self, action_id, now):
        self._ensure_day_counters(now)

        counters = self._counters
        counts = counters.get("trigger_counts")

        if not isinstance(counts, dict):
            counts = {}

        counts[action_id] = int(counts.get(action_id, 0)) + 1
        counters["trigger_counts"] = counts

        hour_counts = counters.get("trigger_hour_counts")

        if not isinstance(hour_counts, dict):
            hour_counts = {}

        hour_counts[action_id] = int(hour_counts.get(action_id, 0)) + 1
        counters["trigger_hour_counts"] = hour_counts

    

    def _trigger_proactive_action(self):

        if (
            getattr(self.pet, "press_pos", None) is not None
            or getattr(self.pet, "_right_pressed", False)
            or getattr(self.pet, "dragging", False)
        ):

            return False

        action_controller = getattr(
            self.pet,
            "action_controller",
            None,
        )

        if (
            action_controller is None
            or getattr(action_controller, "current_action", None)
        ):

            return False

        model = getattr(self.pet, "model", None)

        if model is None:

            return False

        getter = getattr(model, "get_actions", None)

        if not callable(getter):

            return False

        try:

            actions = getter()

        except Exception:

            return False

        if not isinstance(actions, dict):

            return False

        now = time.time()
        context = self._condition_context(now)
        candidates = []

        for action_id in actions:

            try:

                if model.get_action_kind(action_id) != "proactive":

                    continue

                trigger = model.get_action_trigger(action_id)

            except Exception:

                continue

            if not isinstance(trigger, dict):

                continue

            if not trigger.get("enabled", True):

                continue

            if self._unmet_conditions(trigger, action_id, context):

                continue

            cooldown = self._cooldown_seconds(trigger)

            last = self._proactive_cooldowns.get(action_id, 0)

            elapsed = now - last

            # 系统时间往回调时不要永久卡死冷却。
            if elapsed < 0:

                elapsed = 0

            if elapsed < cooldown:

                continue

            chance = trigger.get("chance", 0.1)

            if (
                isinstance(chance, bool)
                or not isinstance(chance, (int, float))
                or not math.isfinite(chance)
                or not 0 <= chance <= 1
            ):

                chance = 0.1

            if chance <= 0 or random.random() >= chance:

                continue

            candidates.append(action_id)

        if not candidates:

            return False

        action_id = random.choice(candidates)

        try:

            started = action_controller.execute(action_id)

        except Exception as exc:

            print("Proactive action failed:", action_id, exc)

            return False

        if started:

            self._proactive_cooldowns[action_id] = now
            self._record_trigger(action_id, now)
            self._save_action_memory()
            print("Proactive action:", action_id)
            return True

        return False

    # =================================
    # 主动动作冷却记忆
    # =================================

    def _restore_action_memory(self):

        getter = getattr(self.status, "get_action_memory", None)

        if not callable(getter):

            return

        try:

            memory = getter()

        except Exception:

            memory = {}

        cooldowns = (
            memory.get("cooldowns")
            if isinstance(memory, dict)
            else None
        )

        if isinstance(cooldowns, dict):

            for action_id, timestamp in cooldowns.items():

                if not isinstance(action_id, str) or not action_id:

                    continue

                if (
                    isinstance(timestamp, bool)
                    or not isinstance(timestamp, (int, float))
                    or not math.isfinite(timestamp)
                    or timestamp <= 0
                ):

                    continue

                self._proactive_cooldowns[action_id] = float(timestamp)

        counters = (
            memory.get("counters")
            if isinstance(memory, dict)
            else None
        )

        if isinstance(counters, dict):
            self._restore_counters(counters)

        self._prune_action_cooldowns()

    def _restore_counters(self, data):
        counters = self._default_counters()

        def number(value):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                return 0.0
            return float(value)

        day = data.get("day")
        if isinstance(day, str):
            counters["day"] = day

        interactions = data.get("interactions_today")
        if (
            isinstance(interactions, (int, float))
            and not isinstance(interactions, bool)
            and math.isfinite(interactions)
            and interactions >= 0
        ):
            counters["interactions_today"] = int(interactions)

        counters["last_interaction"] = number(
            data.get("last_interaction")
        )

        clicks = data.get("clicks")
        if isinstance(clicks, list):
            now = time.time()
            counters["clicks"] = [
                float(stamp)
                for stamp in clicks
                if isinstance(stamp, (int, float))
                and not isinstance(stamp, bool)
                and math.isfinite(stamp)
                and now - stamp <= 120
            ]

        trigger_day = data.get("trigger_day")
        if isinstance(trigger_day, str):
            counters["trigger_day"] = trigger_day

        trigger_counts = data.get("trigger_counts")
        if isinstance(trigger_counts, dict):
            counters["trigger_counts"] = {
                name: int(value)
                for name, value in trigger_counts.items()
                if isinstance(name, str)
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
                and value >= 0
            }

        trigger_hour = data.get("trigger_hour")
        if (
            isinstance(trigger_hour, int)
            and not isinstance(trigger_hour, bool)
            and trigger_hour >= 0
        ):
            counters["trigger_hour"] = trigger_hour

        hour_counts = data.get("trigger_hour_counts")
        if isinstance(hour_counts, dict):
            counters["trigger_hour_counts"] = {
                name: int(value)
                for name, value in hour_counts.items()
                if isinstance(name, str)
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
                and value >= 0
            }

        self._counters = counters

    def _prune_action_cooldowns(self):

        model = getattr(self.pet, "model", None)

        if model is None:

            return

        for action_id in list(self._proactive_cooldowns):

            try:

                if (
                    not model.has_action(action_id)
                    or model.get_action_kind(action_id) != "proactive"
                ):

                    self._proactive_cooldowns.pop(action_id, None)

            except Exception:

                self._proactive_cooldowns.pop(action_id, None)

    def _save_action_memory(self):

        setter = getattr(self.status, "set_action_memory", None)

        if not callable(setter):

            return

        self._prune_action_cooldowns()
        self._ensure_day_counters()

        try:

            setter(
                {
                    "cooldowns": dict(
                        self._proactive_cooldowns
                    ),
                    "counters": dict(self._counters),
                }
            )
            self._last_memory_save = time.time()

        except Exception as exc:

            print("Failed to save action memory:", exc)

    def reset_proactive_cooldown(self, action_id):

        if not isinstance(action_id, str) or not action_id:

            return False

        if action_id not in self._proactive_cooldowns:

            return False

        self._proactive_cooldowns.pop(action_id, None)
        self._save_action_memory()
        return True

    @staticmethod
    def _cooldown_seconds(trigger):

        cooldown = trigger.get("cooldown", 60)

        if (
            isinstance(cooldown, bool)
            or not isinstance(cooldown, (int, float))
            or not math.isfinite(cooldown)
            or cooldown < 0
        ):

            cooldown = 60

        return cooldown

    def proactive_status(self, now=None):
        """返回所有 proactive 动作的触发状态，供菜单/界面展示。"""

        model = getattr(self.pet, "model", None)

        if model is None:

            return []

        try:

            actions = model.get_actions()

        except Exception:

            return []

        if not isinstance(actions, dict):

            return []

        if now is None:

            now = time.time()

        try:

            now = float(now)

        except (TypeError, ValueError):

            now = time.time()

        entries = []

        context = self._condition_context(now)

        for action_id in actions:

            try:

                if model.get_action_kind(action_id) != "proactive":

                    continue

                trigger = model.get_action_trigger(action_id) or {}
                label = model.get_action_label(action_id)

            except Exception:

                continue

            try:
                blockers = self._unmet_conditions(
                    trigger,
                    action_id,
                    context,
                )
            except Exception:
                blockers = []

            cooldown = self._cooldown_seconds(trigger)
            last = self._proactive_cooldowns.get(action_id, 0)

            if (
                isinstance(last, bool)
                or not isinstance(last, (int, float))
                or not math.isfinite(last)
                or last <= 0
            ):

                last = 0

            elapsed = max(0.0, now - last) if last else 0.0
            remaining = (
                max(0.0, cooldown - elapsed)
                if last
                else 0.0
            )

            entries.append(
                {
                    "action": action_id,
                    "label": str(label or action_id),
                    "enabled": bool(trigger.get("enabled", True)),
                    "cooldown": cooldown,
                    "remaining": remaining,
                    "last_triggered": float(last) if last else None,
                    "blockers": blockers,
                    "waiting": bool(blockers),
                }
            )

        return entries

    # =================================
    # AI 动画结束
    # =================================

    def on_animation_finished(self, animation, owner):
        if self.stopped or owner != "ai" or not self.behavior_running:
            return
        behavior = self._get_behavior_config()
        if self._movement_kind(behavior) is not None:
            return
        if animation != self.current_animation_name:
            return
        self.finish_behavior(completed=True)

    # =================================
    # AI 循环动画播完一轮
    # =================================

    def on_animation_cycle(self, animation, owner):
        """循环动画没有配置 duration 时，播完一轮就结束行为。

        否则 behavior_running 会一直为 True，桌宠会永久卡在该行为里。
        """
        if self.stopped or owner != "ai" or not self.behavior_running:
            return

        behavior = self._get_behavior_config()
        if not isinstance(behavior, dict):
            return

        if behavior.get("type", "animation") != "animation":
            return

        # 配了 duration 就由 duration 控制。
        if behavior.get("duration") is not None:
            return

        if animation != self.current_animation_name:
            return

        self.finish_behavior(completed=True)

    # =================================
    # 行为时间
    # =================================

    def get_behavior_elapsed(self):
        if self.behavior_start_time is None:
            return 0
        return int((datetime.now() - self.behavior_start_time).total_seconds())
    # =================================
    # 关闭
    # =================================

    def stop(self):
        if self.stopped:
            return
        print("Stop PetController")
        self.stopped = True
        self.timer.stop()
        self.animation.remove_finished_callback(self.on_animation_finished)
        self.animation.remove_cycle_callback(self.on_animation_cycle)
        self.movement.stop_move()

        # 退出前把互动/触发计数落盘，下次启动还能接着用。
        try:
            self._save_action_memory()
        except Exception as exc:
            print("Failed to save action memory on stop:", exc)

        self.behavior_running = False
        self.current_behavior = "idle"
        self.current_animation_name = None
        self.behavior_start_time = None
        self.context.current_behavior = None
        self.context.behavior_start_time = None
