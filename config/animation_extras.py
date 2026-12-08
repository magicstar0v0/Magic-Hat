"""动画的帧特效 / 帧音效配置。

存在动画配置里的两个可选数组：

    "effects": [{"frame": 3, "type": "sparkle"}]
    "sounds":  [{"frame": 3, "file": "user_assets/Cat/dead/meow.wav", "volume": 0.8}]

frame 从 0 开始（第 0 帧就是第一张图）。
"""

MAX_FRAME = 20000

# 用户自定义形状的编号前缀（见 config/user_shapes.py）。
CUSTOM_SHAPE_PREFIX = "custom_"

# 旧版特效类型 -> (新的发射方式, 粒子形状)
LEGACY_EFFECTS = {
    "sparkle": ("burst", "star"),
    "hearts": ("rise", "heart"),
    "ring": ("aura", "circle"),
}

EFFECT_TYPES = ("burst", "rise", "fall", "orbit", "spiral", "aura")

EFFECT_SHAPES = (
    "star",
    "circle",
    "heart",
    "note",
    "square",
    "diamond",
)


def normalize_frame(value):
    if isinstance(value, bool):
        return None

    try:
        frame = int(value)
    except (TypeError, ValueError):
        return None

    if frame < 0 or frame > MAX_FRAME:
        return None

    return frame


def _number(value, minimum, maximum, default):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default

    try:
        value = float(value)
    except (TypeError, ValueError):
        return default

    if value < minimum:
        return minimum

    if value > maximum:
        return maximum

    return value


def _is_valid_shape(value):
    """内置形状，或 custom_ 前缀的用户自定义形状。"""
    if not isinstance(value, str):
        return False

    if value in EFFECT_SHAPES:
        return True

    if not value.startswith(CUSTOM_SHAPE_PREFIX):
        return False

    suffix = value[len(CUSTOM_SHAPE_PREFIX):]

    if not suffix or len(suffix) > 40:
        return False

    return all(
        character.isdigit()
        or ("a" <= character <= "z")
        or character == "_"
        for character in suffix
    )


def normalize_color(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None

    result = []

    for channel in value:
        if isinstance(channel, bool):
            return None

        try:
            channel = int(round(float(channel)))
        except (TypeError, ValueError):
            return None

        result.append(max(0, min(255, channel)))

    return result


def normalize_effect_entry(item):
    """清洗单个帧特效；返回值缺 type 时视为无效。"""
    if not isinstance(item, dict):
        return None

    frame = normalize_frame(item.get("frame"))

    if frame is None:
        return None

    effect_type = item.get("type")

    if not isinstance(effect_type, str) or not effect_type.strip():
        return None

    effect_type = effect_type.strip()
    shape = item.get("shape")

    if effect_type in LEGACY_EFFECTS:
        effect_type, legacy_shape = LEGACY_EFFECTS[effect_type]

        if not isinstance(shape, str) or not shape.strip():
            shape = legacy_shape

    if effect_type not in EFFECT_TYPES:
        return None

    if not _is_valid_shape(shape):
        shape = "star"

    entry = {
        "frame": frame,
        "type": effect_type,
        "shape": shape,
        "x": _number(item.get("x"), 0.0, 1.0, 0.5),
        "y": _number(item.get("y"), 0.0, 1.0, 0.5),
        "count": int(_number(item.get("count"), 1, 64, 12)),
        "scale": _number(item.get("scale"), 0.2, 3.0, 1.0),
        "spread": _number(item.get("spread"), 0.1, 4.0, 1.0),
        "lifetime": _number(item.get("lifetime"), 0.15, 5.0, 0.8),
        "gravity": _number(item.get("gravity"), -4.0, 4.0, 0.0),
        "spin": _number(item.get("spin"), -720.0, 720.0, 0.0),
    }

    color = normalize_color(item.get("color"))

    if color is not None:
        entry["color"] = color

    return entry


def normalize_effects(value):
    """清洗帧特效列表，按帧排序；不合法条目直接丢掉。"""
    result = []

    if not isinstance(value, list):
        return result

    for item in value:
        entry = normalize_effect_entry(item)

        if entry is not None:
            result.append(entry)

    result.sort(key=lambda entry: entry["frame"])
    return result


def normalize_sounds(value):
    """清洗帧音效列表，按帧排序。"""
    result = []

    if not isinstance(value, list):
        return result

    for item in value:
        if not isinstance(item, dict):
            continue

        frame = normalize_frame(item.get("frame"))

        if frame is None:
            continue

        file_path = item.get("file")

        if not isinstance(file_path, str) or not file_path.strip():
            continue

        entry = {
            "frame": frame,
            "file": file_path.strip(),
        }

        volume = item.get("volume")

        if isinstance(volume, (int, float)) and not isinstance(volume, bool):
            entry["volume"] = max(0.0, min(1.0, float(volume)))

        result.append(entry)

    result.sort(key=lambda entry: entry["frame"])
    return result


def extras_of(animation):
    """从动画配置里取出清洗后的特效/音效。"""
    if not isinstance(animation, dict):
        return {"effects": [], "sounds": []}

    return {
        "effects": normalize_effects(animation.get("effects")),
        "sounds": normalize_sounds(animation.get("sounds")),
    }


def attach_extras(target, animation):
    """把 effects/sounds 合并进已构建好的动画 dict（空列表不写）。"""
    extras = extras_of(animation)

    if extras["effects"]:
        target["effects"] = extras["effects"]

    if extras["sounds"]:
        target["sounds"] = extras["sounds"]

    return target


def frame_count_hint(animation):
    """粗略帧数，供编辑器提示；GIF 返回 None。"""
    if not isinstance(animation, dict):
        return None

    if animation.get("type") != "sequence":
        return None

    frames = animation.get("frames")

    if isinstance(frames, list):
        return len(frames)

    return None
