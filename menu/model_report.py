"""汇总当前模型与用户层的校验问题，供 GUI 展示。

这里只做“收集 + 整理”，不弹窗、不改配置，方便被菜单、对话框和测试复用。
"""

from config import conditions as condition_rules
from config.i18n import tr

ISSUE_ERROR = "error"
ISSUE_WARNING = "warning"

SOURCE_MODEL = "model"
SOURCE_ANIMATION = "user animation"
SOURCE_ACTION = "user action"
SOURCE_BINDING = "binding"


def _issue(level, source, message):
    return {
        "level": level,
        "source": source,
        "message": str(message),
    }


def _user_action_items(model):
    actions = getattr(model, "user_actions", None)
    if not isinstance(actions, dict):
        return []
    return [
        (name, action)
        for name, action in actions.items()
        if isinstance(name, str) and isinstance(action, dict)
    ]


def _status_effect_problems(model, owner, effects):
    problems = []

    if not isinstance(effects, dict):
        return problems

    data = getattr(model, "data", None)
    default_status = (
        data.get("default_status")
        if isinstance(data, dict)
        else None
    )
    if not isinstance(default_status, dict):
        default_status = {}

    for key in effects:
        if key not in default_status:
            problems.append(
                f"{owner} 的状态效果 {key!r} 不在 default_status 中，"
                "执行时会被忽略。"
            )

    return problems


def _binding_problems(action_config, model_id, actions):
    problems = []

    if action_config is None:
        return problems

    try:
        saved = action_config.get_model(model_id)
    except Exception:
        return problems

    if not isinstance(saved, dict):
        return problems

    bindings = saved.get("bindings")
    if isinstance(bindings, dict):
        for button in ("left", "right"):
            action_id = bindings.get(button)
            if (
                isinstance(action_id, str)
                and action_id
                and action_id not in actions
            ):
                problems.append(
                    f"{button.title()} click 绑定的动作 {action_id!r} "
                    "已不存在，会回退到 Click。"
                )

    menu = saved.get("menu")
    if isinstance(menu, list):
        for action_id in menu:
            if isinstance(action_id, str) and action_id not in actions:
                problems.append(
                    f"菜单里的动作 {action_id!r} 已不存在，会从菜单移除。"
                )

    return problems


def collect_issues(pet, action_config=None):
    """收集当前模型的问题；没有问题时返回空列表。"""
    issues = []

    model = getattr(pet, "model", None)
    model_info = getattr(pet, "model_info", None)

    if model is None or model_info is None:
        issues.append(
            _issue(ISSUE_ERROR, SOURCE_MODEL, "当前没有加载的模型。")
        )
        return issues

    # -----------------------------
    # model.json 的校验结果
    # -----------------------------

    warnings = getattr(model, "validation_warnings", None)
    if isinstance(warnings, list):
        for message in warnings:
            issues.append(_issue(ISSUE_WARNING, SOURCE_MODEL, message))

    # -----------------------------
    # 用户动画
    # -----------------------------

    user_animations = getattr(model, "user_animations", None)
    checker = getattr(model, "check_user_animation", None)

    if isinstance(user_animations, dict):
        for name in user_animations:
            problems = []

            if callable(checker):
                try:
                    problems = checker(name) or []
                except Exception as exc:
                    problems = [
                        f"无法检查用户动画 {name!r}："
                        f"{type(exc).__name__}: {exc}"
                    ]

            for problem in problems:
                issues.append(
                    _issue(ISSUE_ERROR, SOURCE_ANIMATION, problem)
                )

    # -----------------------------
    # 用户动作
    # -----------------------------

    for name, action in _user_action_items(model):
        animation = None
        animation_getter = getattr(model, "get_action_animation", None)

        if callable(animation_getter):
            try:
                animation = animation_getter(name)
            except Exception:
                animation = None

        if isinstance(animation, str) and animation:
            lookup = getattr(model, "get_animation", None)
            resolved = lookup(animation) if callable(lookup) else True

            if resolved is None:
                issues.append(
                    _issue(
                        ISSUE_ERROR,
                        SOURCE_ACTION,
                        f"动作 {name!r} 引用的动画 {animation!r} "
                        "不存在或配置无效。",
                    )
                )

        for problem in _status_effect_problems(
            model,
            f"动作 {name!r}",
            action.get("status_effects"),
        ):
            issues.append(_issue(ISSUE_WARNING, SOURCE_ACTION, problem))

        kind = action.get("kind", "click")

        if kind not in ("click", "proactive"):
            issues.append(
                _issue(
                    ISSUE_WARNING,
                    SOURCE_ACTION,
                    f"动作 {name!r} 的 kind 必须是 click 或 proactive，"
                    f"当前值：{kind!r}",
                )
            )

        trigger = action.get("trigger")

        if isinstance(trigger, dict):
            for error in condition_rules.validate_conditions(
                trigger.get("conditions", [])
            ):
                issues.append(
                    _issue(
                        ISSUE_ERROR,
                        SOURCE_ACTION,
                        f"动作 {name!r} 的触发条件无效：{error}",
                    )
                )

    # -----------------------------
    # 绑定 / 菜单
    # -----------------------------

    if action_config is None:
        action_config = getattr(pet, "action_config", None)

    if action_config is not None:
        # overlay 里被 loader 静默丢掉的条目（比如名字非法）也要报出来。
        try:
            saved_animations = action_config.get_user_animations(
                model_info.id
            )
        except Exception:
            saved_animations = {}

        if isinstance(saved_animations, dict):
            for name, animation in saved_animations.items():
                if not isinstance(name, str) or not name.strip():
                    issues.append(
                        _issue(
                            ISSUE_ERROR,
                            SOURCE_ANIMATION,
                            f"用户动画 id {name!r} 无效，必须是字符串。",
                        )
                    )
                elif not isinstance(animation, dict):
                    issues.append(
                        _issue(
                            ISSUE_ERROR,
                            SOURCE_ANIMATION,
                            f"用户动画 {name!r} 必须是对象。",
                        )
                    )

    actions = {}
    action_getter = getattr(model, "get_actions", None)

    if callable(action_getter):
        try:
            actions = action_getter() or {}
        except Exception:
            actions = {}

    for problem in _binding_problems(
        action_config,
        model_info.id,
        actions,
    ):
        issues.append(_issue(ISSUE_WARNING, SOURCE_BINDING, problem))

    return issues


def summarize(issues):
    """返回 (错误数, 警告数)。"""
    errors = 0
    warnings = 0

    for issue in issues or []:
        if issue.get("level") == ISSUE_ERROR:
            errors += 1
        else:
            warnings += 1

    return errors, warnings


def menu_text(issues):
    """右键菜单里的入口文字；有问题时带上数量。"""
    errors, warnings = summarize(issues)
    total = errors + warnings

    if total <= 0:
        return tr("menu.model_check")

    return tr("menu.model_check_count", count=total)


def format_report(model_name, issues):
    """纯文本报告，供剪贴板/日志使用。"""
    errors, warnings = summarize(issues)

    lines = [
        tr("model_check.model_line", name=model_name),
        tr(
            "model_check.counts",
            errors=errors,
            warnings=warnings,
        ),
    ]

    if not issues:
        lines.append("")
        lines.append(tr("model_check.all_ok"))
        return "\n".join(lines)

    for issue in issues:
        lines.append(
            f"[{issue.get('level')}] "
            f"[{issue.get('source')}] "
            f"{issue.get('message')}"
        )

    return "\n".join(lines)
