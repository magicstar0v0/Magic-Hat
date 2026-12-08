"""把用户层动作/动画合并进 model.json（带备份与回滚）。"""

import os
import shutil
import time

from config import animation_extras, user_assets
from core.json_store import read_json, write_json
from model.model_loader import ModelLoader


def _used_user_animations(actions, user_animations):
    used = []

    if not isinstance(actions, dict) or not isinstance(
        user_animations, dict
    ):
        return used

    for action in actions.values():
        if not isinstance(action, dict):
            continue
        animation = action.get("animation")
        if (
            isinstance(animation, str)
            and animation in user_animations
            and animation not in used
        ):
            used.append(animation)

    return used


def _copy_animation_assets(model_info, animation_id, animation):
    """把用户动画文件复制到模型目录，返回模型内可用的动画配置。"""
    resolved = user_assets.resolve_animation(animation)

    if not isinstance(resolved, dict):
        raise ValueError(f"动画 {animation_id!r} 配置无效。")

    animation_type = resolved.get("type")
    target_folder = os.path.join(
        model_info.path,
        "animations",
        animation_id,
    )

    if animation_type == "gif":
        source = resolved.get("file")
        if not isinstance(source, str) or not os.path.isfile(source):
            raise ValueError(f"动画 {animation_id!r} 的 GIF 不存在。")

        os.makedirs(target_folder, exist_ok=True)
        target_name = os.path.basename(source)
        target = os.path.join(target_folder, target_name)
        shutil.copy2(source, target)

        result = {
            "type": "gif",
            "file": f"animations/{animation_id}/{target_name}",
            "interval": resolved.get("interval", 120),
            "loop": resolved.get("loop", True),
        }

        return _attach_export_extras(
            result,
            animation_id,
            target_folder,
            resolved,
        )

    frames = resolved.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError(f"动画 {animation_id!r} 还没有帧。")

    os.makedirs(target_folder, exist_ok=True)
    target_frames = []

    for index, frame in enumerate(frames):
        if not isinstance(frame, str) or not os.path.isfile(frame):
            raise ValueError(
                f"动画 {animation_id!r} 的第 {index + 1} 帧不存在。"
            )

        target_name = os.path.basename(frame)
        target = os.path.join(target_folder, target_name)
        shutil.copy2(frame, target)
        target_frames.append(
            f"animations/{animation_id}/{target_name}"
        )

    result = {
        "type": "sequence",
        "frames": target_frames,
        "interval": resolved.get("interval", 120),
        "loop": resolved.get("loop", True),
    }

    return _attach_export_extras(
        result,
        animation_id,
        target_folder,
        resolved,
    )


def _attach_export_extras(result, animation_id, target_folder, resolved):
    """把帧特效/帧音效一起导出，音效文件复制进模型目录。"""
    extras = animation_extras.extras_of(resolved)

    if extras["effects"]:
        result["effects"] = extras["effects"]

    sounds = []
    sound_folder = os.path.join(target_folder, "sounds")

    for index, entry in enumerate(extras["sounds"]):
        source = entry.get("file")

        if not isinstance(source, str) or not os.path.isfile(source):
            raise ValueError(
                f"动画 {animation_id!r} 的帧音效文件不存在：{source!r}"
            )

        os.makedirs(sound_folder, exist_ok=True)
        target_name = f"{index:02d}_{os.path.basename(source)}"
        target = os.path.join(sound_folder, target_name)
        shutil.copy2(source, target)

        copied = dict(entry)
        copied["file"] = (
            f"animations/{animation_id}/sounds/{target_name}"
        )
        sounds.append(copied)

    if sounds:
        result["sounds"] = sounds

    return result


def export_user_actions_to_model(
    model_info,
    actions,
    user_animations=None,
):
    """返回 (ok, message)。

    actions 结构：
        {
            "wave": {
                "label": "Wave",
                "animation": "pat",
                "kind": "click" | "proactive",
                "trigger": {...},
                "status_effects": {"favor": 2}
            }
        }

    user_animations 结构同 config/actions.json 的 models.<id>.animations。
    被动作引用的用户动画会被复制到模型目录并写入 model.json。
    """
    if not isinstance(actions, dict) or not actions:
        return False, "没有可导出的动作。"

    if model_info is None or not getattr(model_info, "path", None):
        return False, "模型信息缺失。"

    model_path = os.path.join(model_info.path, "model.json")

    if not os.path.isfile(model_path):
        return False, f"找不到模型配置：{model_path}"

    try:
        data = read_json(model_path)
    except Exception as exc:
        return False, f"读取 model.json 失败：{exc}"

    if not isinstance(data, dict):
        return False, "model.json 的最外层必须是 JSON 对象。"

    action_effects = data.get("action_effects", {})
    if not isinstance(action_effects, dict):
        return False, "model.json 的 action_effects 必须是对象。"

    action_labels = data.get("action_labels", {})
    if not isinstance(action_labels, dict):
        return False, "model.json 的 action_labels 必须是对象。"

    action_animations = data.get("action_animations", {})
    if not isinstance(action_animations, dict):
        return False, "model.json 的 action_animations 必须是对象。"

    animations = data.get("animations", {})
    if not isinstance(animations, dict):
        return False, "model.json 的 animations 必须是对象。"

    if user_animations is None:
        user_animations = {}

    used_animations = _used_user_animations(actions, user_animations)

    copied_animations = {}

    for animation_id in used_animations:
        if animation_id in animations:
            return False, (
                f"动画 {animation_id!r} 已经存在于模型 animations 中，"
                "不能覆盖。"
            )

        try:
            copied_animations[animation_id] = _copy_animation_assets(
                model_info,
                animation_id,
                user_animations[animation_id],
            )
        except (OSError, ValueError) as exc:
            return False, str(exc)

    for action_id, action in actions.items():
        if not isinstance(action_id, str) or not action_id:
            return False, "存在无效的动作 id。"

        if action_id == "click":
            return False, "click 是内置动作，不能导出为模型动作。"

        if action_id in action_effects:
            return False, f"动作 {action_id!r} 已经存在于动作效果里。"

        if not isinstance(action, dict):
            return False, f"动作 {action_id!r} 的配置不是对象。"

        animation_name = action.get("animation")

        if animation_name is None:
            continue

        if not isinstance(animation_name, str) or not animation_name:
            return False, f"动作 {action_id!r} 的动画名无效。"

        if (
            animation_name not in animations
            and animation_name not in copied_animations
        ):
            return False, (
                f"动作 {action_id!r} 引用的动画 "
                f"{animation_name!r} 不存在。"
            )

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_path = f"{model_path}.bak-{stamp}"

    try:
        shutil.copy2(model_path, backup_path)
    except OSError as exc:
        return False, f"备份 model.json 失败：{exc}"

    animations.update(copied_animations)

    for action_id, action in actions.items():
        effects = action.get("status_effects")

        entry = {
            "status_effects": (
                dict(effects) if isinstance(effects, dict) else {}
            )
        }

        kind = action.get("kind", "click")
        if kind == "proactive":
            entry["kind"] = "proactive"
            trigger = action.get("trigger")
            entry["trigger"] = (
                dict(trigger) if isinstance(trigger, dict) else {}
            )

        action_effects[action_id] = entry

        label = action.get("label")
        if (
            isinstance(label, str)
            and label.strip()
            and label.strip() != action_id
        ):
            action_labels[action_id] = label.strip()
        else:
            action_labels.pop(action_id, None)

        animation_name = action.get("animation")

        if animation_name is None:
            # 显式表示“这个动作不播放动画”，避免回退到同名动画。
            action_animations[action_id] = None
        elif (
            isinstance(animation_name, str)
            and animation_name.strip()
            and animation_name.strip() != action_id
        ):
            action_animations[action_id] = animation_name.strip()
        else:
            action_animations.pop(action_id, None)

    data["action_effects"] = action_effects
    data["animations"] = animations

    if action_labels:
        data["action_labels"] = action_labels
    else:
        data.pop("action_labels", None)

    if action_animations:
        data["action_animations"] = action_animations
    else:
        data.pop("action_animations", None)

    try:
        write_json(model_path, data)
        loader = ModelLoader(model_info.path)
    except Exception as exc:
        try:
            shutil.copy2(backup_path, model_path)
        except OSError:
            pass
        return False, f"导出后校验失败，已回滚：{exc}"

    warnings_count = len(loader.validation_warnings)

    message = f"已导出 {len(actions)} 个动作到 model.json。"
    if copied_animations:
        message += (
            f"\n同时复制了 {len(copied_animations)} 个用户动画。"
        )
    message += f"\n备份：{backup_path}"

    if warnings_count:
        message += f"\n校验警告：{warnings_count} 条（控制台可见）。"

    return True, message
