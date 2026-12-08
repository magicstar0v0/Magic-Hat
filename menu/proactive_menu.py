"""把 proactive 动作的触发状态格式化成菜单文字。"""

from config.i18n import tr


def format_remaining(seconds):
    """把剩余秒数写成 20s / 1m / 1m 5s。"""
    try:
        seconds = int(round(float(seconds)))
    except (TypeError, ValueError):
        seconds = 0

    if seconds <= 0:
        return "0s"

    if seconds < 60:
        return f"{seconds}s"

    minutes, rest = divmod(seconds, 60)

    if rest:
        return f"{minutes}m {rest}s"

    return f"{minutes}m"


def format_entry(entry):
    """例如 Drink — CD: 20s / Drink — Ready / Drink — Disabled。"""
    if not isinstance(entry, dict):
        return ""

    label = str(entry.get("label") or entry.get("action") or "")

    if not entry.get("enabled", True):
        state = tr("proactive.disabled")
    elif entry.get("waiting"):
        state = tr("proactive.waiting")
    else:
        remaining = entry.get("remaining", 0)

        try:
            remaining = float(remaining)
        except (TypeError, ValueError):
            remaining = 0.0

        if remaining > 0:
            state = tr(
                "proactive.cd",
                time=format_remaining(remaining),
            )
        else:
            state = tr("proactive.ready")

    return tr("proactive.entry", label=label, state=state)


def blocker_text(entry, limit=3):
    """把未满足的条件拼成一行提示。"""
    if not isinstance(entry, dict):
        return ""

    blockers = entry.get("blockers")

    if not isinstance(blockers, list) or not blockers:
        return ""

    shown = [str(item) for item in blockers if item][:limit]

    if not shown:
        return ""

    text = tr("proactive.waiting_for", items="; ".join(shown))

    if len(blockers) > limit:
        text += tr(
            "proactive.more",
            count=len(blockers) - limit,
        )

    return text


def format_entries(entries):
    """批量格式化，测试和日志用。"""
    return [
        format_entry(entry)
        for entry in entries or []
        if isinstance(entry, dict)
    ]
