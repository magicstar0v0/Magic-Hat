"""proactive 触发条件：注册表、校验、判定与描述。

条件只依赖 ctx 字典（不导入 Qt），方便控制器、菜单和测试共用同一套规则。

ctx 约定（缺字段一律当作“不满足”，不抛异常）：
    now             float，当前时间戳
    local           datetime，本地时间
    today           str，YYYY-MM-DD
    hour_bucket     int，当前小时桶（int(now // 3600)）
    status          dict，状态快照
    history         list[(timestamp, status_dict)]，状态历史
    counters        dict，交互与触发计数
    cooldowns       dict，action -> 上次触发时间戳
    action          str，当前评估的动作 id
    behavior        str，当前行为名
    behavior_running bool
    started_at      float，本次启动时间戳
    resumed_at      float | None，最近一次“从睡眠恢复”的时间
    system          dict：user_idle_seconds / foreground_process /
                    fullscreen / on_battery / battery_percent
"""

import math
from datetime import datetime

from config import i18n


class ConditionType:
    """一种条件的定义：默认值、校验、判定、人话描述。"""

    def __init__(
        self,
        type_id,
        label,
        description,
        defaults,
        validate,
        check,
        describe,
    ):
        self.id = type_id
        self.label_en = label
        self.description_en = description
        self.defaults = dict(defaults)
        self.validate = validate
        self.check = check
        self.describe = describe

    @property
    def label(self):
        return i18n.tr(
            f"condition.{self.id}.label",
            default=self.label_en,
        )

    @property
    def description(self):
        return i18n.tr(
            f"condition.{self.id}.description",
            default=self.description_en,
        )

    def new(self):
        condition = {"type": self.id}
        condition.update(self.defaults)
        return condition


CONDITION_TYPES = []


def register(condition_type):
    CONDITION_TYPES.append(condition_type)
    return condition_type


def get_type(type_id):
    for condition_type in CONDITION_TYPES:
        if condition_type.id == type_id:
            return condition_type
    return None


def type_ids():
    return [condition_type.id for condition_type in CONDITION_TYPES]


# ==================================================
# 小工具
# ==================================================

def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _number_or_none(value):
    return value if _is_number(value) else None


def _parse_minutes(text):
    if not isinstance(text, str):
        return None

    parts = text.strip().split(":")

    if len(parts) != 2:
        return None

    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except (TypeError, ValueError):
        return None

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None

    return hour * 60 + minute


def _format_minutes(total):
    total = int(total) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _ctx_counters(ctx):
    counters = ctx.get("counters")
    return counters if isinstance(counters, dict) else {}


def _action_of(ctx):
    action = ctx.get("action")
    return action if isinstance(action, str) else ""


def _trigger_counts(ctx):
    """返回 (今天触发次数, 本小时触发次数)。"""
    counters = _ctx_counters(ctx)
    action = _action_of(ctx)
    today = ctx.get("today")
    hour = ctx.get("hour_bucket")

    day_counts = counters.get("trigger_counts")
    hour_counts = counters.get("trigger_hour_counts")

    day_count = 0
    hour_count = 0

    if (
        isinstance(day_counts, dict)
        and counters.get("trigger_day") == today
    ):
        value = day_counts.get(action, 0)
        if _is_number(value):
            day_count = value

    if (
        isinstance(hour_counts, dict)
        and counters.get("trigger_hour") == hour
    ):
        value = hour_counts.get(action, 0)
        if _is_number(value):
            hour_count = value

    return day_count, hour_count


def _require_number(params, key, minimum, message):
    value = params.get(key)

    if not _is_number(value) or value < minimum:
        return message

    return None


# ==================================================
# 时间与节奏
# ==================================================

def validate_time_window(params):
    start = _parse_minutes(params.get("start"))
    end = _parse_minutes(params.get("end"))

    if start is None:
        return "time_window.start must be HH:MM."

    if end is None:
        return "time_window.end must be HH:MM."

    if start == end:
        return "time_window start and end cannot be the same."

    return None


def check_time_window(ctx, params):
    start = _parse_minutes(params.get("start"))
    end = _parse_minutes(params.get("end"))
    local = ctx.get("local")

    if start is None or end is None or not isinstance(local, datetime):
        return False

    current = local.hour * 60 + local.minute

    if start < end:
        return start <= current < end

    # 跨午夜
    return current >= start or current < end


def describe_time_window(params):
    return i18n.tr(
        "condition.time_window.describe",
        default="time {start}–{end}",
        start=params.get("start"),
        end=params.get("end"),
    )


register(
    ConditionType(
        "time_window",
        "Time window",
        "Only when the local clock is inside this window; wraps over midnight.",
        {"start": "22:00", "end": "01:00"},
        validate_time_window,
        check_time_window,
        describe_time_window,
    )
)


def validate_since_interaction(params):
    return _require_number(
        params,
        "minutes",
        0,
        "since_interaction.minutes must be >= 0.",
    )


def check_since_interaction(ctx, params):
    minutes = _number_or_none(params.get("minutes"))
    now = _number_or_none(ctx.get("now"))

    if minutes is None or now is None:
        return False

    last = _number_or_none(
        _ctx_counters(ctx).get("last_interaction")
    )
    started = _number_or_none(ctx.get("started_at"))

    if last is None or last <= 0:
        last = started

    if last is None:
        return False

    return now - last >= minutes * 60


def describe_since_interaction(params):
    return i18n.tr(
        "condition.since_interaction.describe",
        default="{minutes}m since last interaction",
        minutes=params.get("minutes"),
    )


register(
    ConditionType(
        "since_interaction",
        "Since last interaction",
        "Only after the user has not touched the pet for N minutes.",
        {"minutes": 30},
        validate_since_interaction,
        check_since_interaction,
        describe_since_interaction,
    )
)


def validate_user_idle(params):
    return _require_number(
        params,
        "minutes",
        0,
        "user_idle.minutes must be >= 0.",
    )


def check_user_idle(ctx, params):
    minutes = _number_or_none(params.get("minutes"))
    system = ctx.get("system")

    if minutes is None or not isinstance(system, dict):
        return False

    idle = _number_or_none(system.get("user_idle_seconds"))

    if idle is None:
        return False

    return idle >= minutes * 60


def describe_user_idle(params):
    return i18n.tr(
        "condition.user_idle.describe",
        default="system idle ≥ {minutes}m",
        minutes=params.get("minutes"),
    )


register(
    ConditionType(
        "user_idle",
        "User away",
        "Only while the whole machine has no keyboard/mouse input for N minutes.",
        {"minutes": 10},
        validate_user_idle,
        check_user_idle,
        describe_user_idle,
    )
)


def validate_once_per_day(params):
    return None


def check_once_per_day(ctx, params):
    day_count, _hour_count = _trigger_counts(ctx)
    return day_count <= 0


def describe_once_per_day(params):
    return i18n.tr(
        "condition.once_per_day.describe",
        default="once per day",
    )


register(
    ConditionType(
        "once_per_day",
        "Once per day",
        "At most one trigger per calendar day.",
        {},
        validate_once_per_day,
        check_once_per_day,
        describe_once_per_day,
    )
)


def validate_max_per_hour(params):
    return _require_number(
        params,
        "count",
        1,
        "max_per_hour.count must be >= 1.",
    )


def check_max_per_hour(ctx, params):
    count = _number_or_none(params.get("count"))

    if count is None:
        return False

    _day_count, hour_count = _trigger_counts(ctx)
    return hour_count < count


def describe_max_per_hour(params):
    return i18n.tr(
        "condition.max_per_hour.describe",
        default="≤ {count} per hour",
        count=params.get("count"),
    )


register(
    ConditionType(
        "max_per_hour",
        "Max per hour",
        "Skip the action once it already triggered N times this hour.",
        {"count": 2},
        validate_max_per_hour,
        check_max_per_hour,
        describe_max_per_hour,
    )
)


def validate_max_per_day(params):
    return _require_number(
        params,
        "count",
        1,
        "max_per_day.count must be >= 1.",
    )


def check_max_per_day(ctx, params):
    count = _number_or_none(params.get("count"))

    if count is None:
        return False

    day_count, _hour_count = _trigger_counts(ctx)
    return day_count < count


def describe_max_per_day(params):
    return i18n.tr(
        "condition.max_per_day.describe",
        default="≤ {count} per day",
        count=params.get("count"),
    )


register(
    ConditionType(
        "max_per_day",
        "Max per day",
        "Skip the action once it already triggered N times today.",
        {"count": 8},
        validate_max_per_day,
        check_max_per_day,
        describe_max_per_day,
    )
)


def validate_not_within(params):
    action = params.get("action")

    if not isinstance(action, str) or not action:
        return "not_within.action must be an action id."

    return _require_number(
        params,
        "minutes",
        0,
        "not_within.minutes must be >= 0.",
    )


def check_not_within(ctx, params):
    minutes = _number_or_none(params.get("minutes"))
    now = _number_or_none(ctx.get("now"))
    cooldowns = ctx.get("cooldowns")

    if minutes is None or now is None or not isinstance(cooldowns, dict):
        return False

    last = _number_or_none(cooldowns.get(params.get("action")))

    if last is None or last <= 0:
        return True

    return now - last >= minutes * 60


def describe_not_within(params):
    return i18n.tr(
        "condition.not_within.describe",
        default="not within {minutes}m of {action}",
        minutes=params.get("minutes"),
        action=params.get("action"),
    )


register(
    ConditionType(
        "not_within",
        "Not right after another action",
        "Skip when another action triggered recently (e.g. don't comfort twice).",
        {"action": "", "minutes": 30},
        validate_not_within,
        check_not_within,
        describe_not_within,
    )
)


# ==================================================
# 交互
# ==================================================

def validate_click_streak(params):
    error = _require_number(
        params,
        "count",
        1,
        "click_streak.count must be >= 1.",
    )

    if error:
        return error

    return _require_number(
        params,
        "within",
        1,
        "click_streak.within must be >= 1 second.",
    )


def check_click_streak(ctx, params):
    count = _number_or_none(params.get("count"))
    within = _number_or_none(params.get("within"))
    now = _number_or_none(ctx.get("now"))

    if count is None or within is None or now is None:
        return False

    clicks = _ctx_counters(ctx).get("clicks")

    if not isinstance(clicks, list):
        return False

    recent = [
        stamp
        for stamp in clicks
        if _is_number(stamp) and now - stamp <= within
    ]

    return len(recent) >= count


def describe_click_streak(params):
    return i18n.tr(
        "condition.click_streak.describe",
        default="{count} clicks in {within}s",
        count=params.get("count"),
        within=params.get("within"),
    )


register(
    ConditionType(
        "click_streak",
        "Rapid clicking",
        "Only after N clicks within a few seconds (pet is being poked).",
        {"count": 5, "within": 3},
        validate_click_streak,
        check_click_streak,
        describe_click_streak,
    )
)


# ==================================================
# 状态
# ==================================================

def validate_status_trend(params):
    status = params.get("status")
    direction = params.get("direction")

    if not isinstance(status, str) or not status:
        return "status_trend.status must be a status name."

    if direction not in ("up", "down"):
        return "status_trend.direction must be up or down."

    error = _require_number(
        params,
        "window_minutes",
        1,
        "status_trend.window_minutes must be >= 1.",
    )

    if error:
        return error

    return _require_number(
        params,
        "delta",
        0,
        "status_trend.delta must be >= 0.",
    )


def check_status_trend(ctx, params):
    status = params.get("status")
    direction = params.get("direction")
    window = _number_or_none(params.get("window_minutes"))
    delta = _number_or_none(params.get("delta"))
    now = _number_or_none(ctx.get("now"))
    history = ctx.get("history")
    current_status = ctx.get("status")

    if (
        window is None
        or delta is None
        or now is None
        or not isinstance(history, list)
        or not isinstance(current_status, dict)
    ):
        return False

    current = _number_or_none(current_status.get(status))

    if current is None:
        return False

    window_seconds = window * 60
    samples = [
        (stamp, values)
        for stamp, values in history
        if _is_number(stamp)
        and now - stamp <= window_seconds
        and isinstance(values, dict)
    ]

    if len(samples) < 2:
        return False

    samples.sort(key=lambda item: item[0])
    oldest = _number_or_none(samples[0][1].get(status))

    if oldest is None:
        return False

    if direction == "up":
        return current >= oldest + delta

    return current <= oldest - delta


def describe_status_trend(params):
    direction = i18n.tr(
        "conditions.rising"
        if params.get("direction") == "up"
        else "conditions.falling",
        default="rising"
        if params.get("direction") == "up"
        else "falling",
    )

    return i18n.tr(
        "condition.status_trend.describe",
        default="{status} {direction} ≥ {delta} in {window}m",
        status=params.get("status"),
        direction=direction,
        delta=params.get("delta"),
        window=params.get("window_minutes"),
    )


register(
    ConditionType(
        "status_trend",
        "Status trend",
        "Only when a status rose/fell by N within the window.",
        {"status": "favor", "direction": "down", "window_minutes": 30, "delta": 10},
        validate_status_trend,
        check_status_trend,
        describe_status_trend,
    )
)


def validate_status_range(params):
    status = params.get("status")

    if not isinstance(status, str) or not status:
        return "status_range.status must be a status name."

    minimum = params.get("min")
    maximum = params.get("max")

    if minimum is not None and not _is_number(minimum):
        return "status_range.min must be a number."

    if maximum is not None and not _is_number(maximum):
        return "status_range.max must be a number."

    if (
        minimum is not None
        and maximum is not None
        and minimum > maximum
    ):
        return "status_range.min is greater than max."

    return None


def check_status_range(ctx, params):
    status = params.get("status")
    values = ctx.get("status")

    if not isinstance(values, dict):
        return False

    value = _number_or_none(values.get(status))

    if value is None:
        return False

    minimum = params.get("min")
    maximum = params.get("max")

    if minimum is not None and value < minimum:
        return False

    if maximum is not None and value > maximum:
        return False

    return True


def describe_status_range(params):
    limits = []

    if params.get("min") is not None:
        limits.append(f"≥ {params.get('min')}")

    if params.get("max") is not None:
        limits.append(f"≤ {params.get('max')}")

    return i18n.tr(
        "condition.status_range.describe",
        default="{status} {limits}",
        status=params.get("status"),
        limits=" ".join(limits),
    )


register(
    ConditionType(
        "status_range",
        "Status range",
        "Only when a status is inside the min/max range.",
        {"status": "favor", "min": 0, "max": 100},
        validate_status_range,
        check_status_range,
        describe_status_range,
    )
)


def validate_behavior_is(params):
    name = params.get("name")

    if not isinstance(name, str) or not name:
        return "behavior_is.name must be a behavior name."

    if not isinstance(params.get("exclude", False), bool):
        return "behavior_is.exclude must be true or false."

    return None


def check_behavior_is(ctx, params):
    name = params.get("name")
    exclude = bool(params.get("exclude", False))
    behavior = ctx.get("behavior")

    if not isinstance(behavior, str):
        return False

    return behavior == name if not exclude else behavior != name


def describe_behavior_is(params):
    name = params.get("name")

    if params.get("exclude"):
        return i18n.tr(
            "condition.behavior_is.describe_not",
            default="behavior ≠ {name}",
            name=name,
        )

    return i18n.tr(
        "condition.behavior_is.describe",
        default="behavior = {name}",
        name=name,
    )


register(
    ConditionType(
        "behavior_is",
        "Current behavior",
        "Only when the pet is doing a specific behavior (or is not).",
        {"name": "idle", "exclude": False},
        validate_behavior_is,
        check_behavior_is,
        describe_behavior_is,
    )
)


# ==================================================
# 系统环境
# ==================================================

def validate_foreground_app(params):
    tokens = params.get("any_of")

    if not isinstance(tokens, list) or not tokens:
        return "foreground_app.any_of must list at least one app name."

    for token in tokens:
        if not isinstance(token, str) or not token.strip():
            return "foreground_app names must be non-empty strings."

    return None


def check_foreground_app(ctx, params):
    system = ctx.get("system")

    if not isinstance(system, dict):
        return False

    process = system.get("foreground_process")

    if not isinstance(process, str) or not process:
        return False

    process = process.lower()

    for token in params.get("any_of", []):
        if isinstance(token, str) and token.strip():
            if token.strip().lower() in process:
                return True

    return False


def describe_foreground_app(params):
    names = ", ".join(
        str(token) for token in params.get("any_of", [])
    )

    return i18n.tr(
        "condition.foreground_app.describe",
        default="app: {names}",
        names=names,
    )


register(
    ConditionType(
        "foreground_app",
        "Foreground app",
        "Only when the focused window belongs to one of these apps.",
        {"any_of": ["chrome", "code"]},
        validate_foreground_app,
        check_foreground_app,
        describe_foreground_app,
    )
)


def validate_fullscreen(params):
    if not isinstance(params.get("active"), bool):
        return "fullscreen.active must be true or false."

    return None


def check_fullscreen(ctx, params):
    system = ctx.get("system")

    if not isinstance(system, dict):
        return False

    value = system.get("fullscreen")

    if value is None:
        return False

    return bool(value) == bool(params.get("active"))


def describe_fullscreen(params):
    if params.get("active"):
        return i18n.tr(
            "condition.fullscreen.describe",
            default="fullscreen",
        )

    return i18n.tr(
        "condition.fullscreen.describe_off",
        default="not fullscreen",
    )


register(
    ConditionType(
        "fullscreen",
        "Fullscreen",
        "Only when a fullscreen window is (or is not) open.",
        {"active": True},
        validate_fullscreen,
        check_fullscreen,
        describe_fullscreen,
    )
)


def validate_after_resume(params):
    return _require_number(
        params,
        "minutes",
        0,
        "after_resume.minutes must be >= 0.",
    )


def check_after_resume(ctx, params):
    minutes = _number_or_none(params.get("minutes"))
    now = _number_or_none(ctx.get("now"))
    resumed = _number_or_none(ctx.get("resumed_at"))

    if minutes is None or now is None or resumed is None:
        return False

    return 0 <= now - resumed <= minutes * 60


def describe_after_resume(params):
    return i18n.tr(
        "condition.after_resume.describe",
        default="within {minutes}m after wake",
        minutes=params.get("minutes"),
    )


register(
    ConditionType(
        "after_resume",
        "After wake",
        "Only shortly after the machine woke up from sleep.",
        {"minutes": 10},
        validate_after_resume,
        check_after_resume,
        describe_after_resume,
    )
)


def validate_battery(params):
    error = _require_number(
        params,
        "max_percent",
        0,
        "battery.max_percent must be >= 0.",
    )

    if error:
        return error

    on_battery = params.get("on_battery")

    if on_battery is not None and not isinstance(on_battery, bool):
        return "battery.on_battery must be true, false or null."

    return None


def check_battery(ctx, params):
    system = ctx.get("system")

    if not isinstance(system, dict):
        return False

    percent = _number_or_none(system.get("battery_percent"))

    if percent is None:
        return False

    expected = params.get("on_battery")

    if expected is not None and system.get("on_battery") != expected:
        return False

    return percent <= params.get("max_percent", 20)


def describe_battery(params):
    text = i18n.tr(
        "condition.battery.describe",
        default="battery ≤ {percent}%",
        percent=params.get("max_percent"),
    )

    if params.get("on_battery") is True:
        text += i18n.tr(
            "condition.battery.on_battery",
            default=" (on battery)",
        )

    return text


register(
    ConditionType(
        "battery",
        "Low battery",
        "Only when the battery is low (desktops without battery never match).",
        {"max_percent": 20, "on_battery": True},
        validate_battery,
        check_battery,
        describe_battery,
    )
)


# ==================================================
# 校验 / 描述 / 判定
# ==================================================

def validate_condition(condition):
    """返回错误文字，None 表示合法。"""
    if not isinstance(condition, dict):
        return "condition must be an object."

    type_id = condition.get("type")

    if not isinstance(type_id, str) or not type_id:
        return "condition.type is required."

    condition_type = get_type(type_id)

    if condition_type is None:
        return f"unknown condition type {type_id!r}."

    return condition_type.validate(condition)


def validate_conditions(conditions):
    """返回错误列表；空列表表示全部合法。"""
    errors = []

    if not isinstance(conditions, list):
        return ["conditions must be a list."]

    for index, condition in enumerate(conditions):
        error = validate_condition(condition)

        if error:
            errors.append(f"condition #{index + 1}: {error}")

    return errors


def describe_condition(condition):
    if not isinstance(condition, dict):
        return i18n.tr(
            "conditions.invalid",
            default="invalid condition",
        )

    type_id = condition.get("type")
    condition_type = get_type(type_id)

    if condition_type is None:
        return i18n.tr(
            "conditions.unknown_type",
            default="Unknown condition: {type}",
            type=type_id,
        )

    try:
        return condition_type.describe(condition)
    except Exception:
        return str(type_id)


def describe_conditions(conditions):
    return [describe_condition(condition) for condition in conditions or []]


def check_condition(condition, ctx):
    """判定单个条件；任何异常都当作不满足。"""
    if not isinstance(condition, dict):
        return False

    type_id = condition.get("type")
    condition_type = get_type(type_id)

    if condition_type is None:
        return False

    try:
        return bool(condition_type.check(ctx, condition))
    except Exception:
        return False


def evaluate_conditions(conditions, ctx):
    """返回 [{type, ok, label}]，供菜单和编辑器展示“为什么还没触发”。"""
    results = []

    for condition in conditions or []:
        if not isinstance(condition, dict):
            continue

        label = describe_condition(condition)
        results.append(
            {
                "type": condition.get("type"),
                "label": label,
                "ok": check_condition(condition, ctx),
            }
        )

    return results


def blockers(conditions, ctx):
    """只返回没满足的条件描述。"""
    return [
        result["label"]
        for result in evaluate_conditions(conditions, ctx)
        if not result["ok"]
    ]


def conditions_from_trigger(trigger):
    """把 trigger 展开成条件列表，兼容旧的 day_only/night_only/status_requirements。"""
    if not isinstance(trigger, dict):
        return []

    conditions = []

    raw = trigger.get("conditions")
    if isinstance(raw, list):
        for condition in raw:
            if isinstance(condition, dict):
                conditions.append(dict(condition))

    day_only = trigger.get("day_only") is True
    night_only = trigger.get("night_only") is True

    if day_only and night_only:
        # 冲突配置：给一个永远不满足的窗口，而不是悄悄忽略。
        conditions.append(
            {"type": "time_window", "start": "00:00", "end": "00:00"}
        )
    elif day_only:
        conditions.append(
            {"type": "time_window", "start": "06:00", "end": "18:00"}
        )
    elif night_only:
        conditions.append(
            {"type": "time_window", "start": "18:00", "end": "06:00"}
        )

    requirements = trigger.get("status_requirements")

    if isinstance(requirements, dict):
        for status, limits in requirements.items():
            if not isinstance(status, str) or not status:
                continue

            if not isinstance(limits, dict):
                continue

            condition = {"type": "status_range", "status": status}

            if limits.get("min") is not None:
                condition["min"] = limits.get("min")

            if limits.get("max") is not None:
                condition["max"] = limits.get("max")

            conditions.append(condition)

    return conditions
