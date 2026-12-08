"""用户素材目录与路径解析。"""

import os
import shutil

from core.paths import CONFIG_DIR


USER_ASSETS_ROOT = os.path.join(str(CONFIG_DIR), "user_assets")


def safe_component(name):
    text = str(name or "").strip().strip(".")

    for character in '<>:"/\\|?*':
        text = text.replace(character, "_")

    text = "".join(
        character for character in text if ord(character) >= 32
    )
    text = text.rstrip(" .")

    return text or "unnamed"


def model_root(model_id):
    return os.path.join(USER_ASSETS_ROOT, safe_component(model_id))


def ensure_animation_dir(model_id, animation_id):
    path = os.path.join(
        model_root(model_id),
        safe_component(animation_id),
    )
    os.makedirs(path, exist_ok=True)
    return path


def to_relative(path):
    if not isinstance(path, str) or not path:
        return path
    try:
        relative = os.path.relpath(
            os.path.abspath(path),
            str(CONFIG_DIR),
        )
    except (TypeError, ValueError):
        return path
    return relative.replace(os.sep, "/")


def resolve(path):
    if not isinstance(path, str) or not path:
        return path
    if os.path.isabs(path):
        return path
    return os.path.join(
        str(CONFIG_DIR),
        path.replace("/", os.sep),
    )


def resolve_animation(animation):
    """把 overlay 里的相对路径转成 ModelLoader 可用的绝对路径。"""
    if not isinstance(animation, dict):
        return None

    result = dict(animation)

    if result.get("type") == "gif":
        result["file"] = resolve(result.get("file"))
    else:
        frames = result.get("frames")
        if isinstance(frames, list):
            result["frames"] = [resolve(frame) for frame in frames]

    sounds = result.get("sounds")

    if isinstance(sounds, list):
        cleaned = []

        for item in sounds:
            if not isinstance(item, dict):
                continue

            copied = dict(item)
            copied["file"] = resolve(item.get("file"))
            cleaned.append(copied)

        result["sounds"] = cleaned

    return result


def scan_frames(folder):
    if not os.path.isdir(folder):
        return []

    files = [
        os.path.join(folder, name)
        for name in os.listdir(folder)
        if name.lower().endswith(".png")
        and os.path.isfile(os.path.join(folder, name))
    ]
    files.sort()
    return files


def copy_file(source, folder, target_name=None):
    os.makedirs(folder, exist_ok=True)
    name = target_name or os.path.basename(source)
    target = os.path.join(folder, name)
    shutil.copy2(source, target)
    return target
