"""每个模型的鼠标动作绑定与右键菜单配置（用户侧，不写进 model.json）。"""

import copy
import os

from config import animation_extras
from core.json_store import backup_file, read_json, write_json
from core.paths import CONFIG_DIR


class ActionConfig:
    FILE = str(CONFIG_DIR / "actions.json")

    def __init__(self, path=None):
        self.path = os.path.abspath(path) if path else self.FILE
        self.data = {"models": {}}
        self.load()

    # ==================================
    # 加载 / 保存
    # ==================================

    def load(self):
        if not os.path.exists(self.path):
            return

        try:
            loaded = read_json(self.path)
            if not isinstance(loaded, dict):
                raise ValueError("actions.json 的最外层必须是 JSON 对象")

            models = loaded.get("models")
            if models is None:
                models = {}
            if not isinstance(models, dict):
                raise ValueError("actions.json 的 models 必须是对象")

            self.data = {"models": models}
        except Exception as exc:
            backup = backup_file(self.path)
            print(
                "读取动作配置失败，已使用默认值："
                f"{type(exc).__name__}: {exc}"
            )
            if backup:
                print("原动作配置已备份到：", backup)
            self.data = {"models": {}}
            self.save()

    def save(self):
        try:
            write_json(self.path, self.data)
        except Exception as exc:
            print(f"保存动作配置失败：{self.path}：{exc}")

    # ==================================
    # 数据
    # ==================================

    @staticmethod
    def _key(model_id):
        return str(model_id or "").casefold()

    def _models(self):
        models = self.data.get("models")
        if not isinstance(models, dict):
            models = {}
            self.data["models"] = models
        return models

    def _entry(self, model_id):
        models = self._models()
        key = self._key(model_id)
        entry = models.get(key)
        if not isinstance(entry, dict):
            entry = {}
            models[key] = entry
        return entry

    def get_model(self, model_id):
        """返回该模型已保存的配置；没有记录时返回空对象。"""
        entry = self._models().get(self._key(model_id))
        return copy.deepcopy(entry) if isinstance(entry, dict) else {}

    def get_user_actions(self, model_id):
        entry = self.get_model(model_id)
        actions = entry.get("actions")
        return copy.deepcopy(actions) if isinstance(actions, dict) else {}

    def get_user_animations(self, model_id):
        entry = self.get_model(model_id)
        animations = entry.get("animations")
        return (
            copy.deepcopy(animations)
            if isinstance(animations, dict)
            else {}
        )

    @staticmethod
    def normalize_animation(animation_id, animation):
        if not isinstance(animation, dict):
            return None

        animation_type = animation.get("type")
        if animation_type not in ("gif", "sequence"):
            return None

        interval = animation.get("interval", 120)
        if (
            isinstance(interval, bool)
            or not isinstance(interval, (int, float))
            or interval <= 0
        ):
            interval = 120

        loop = animation.get("loop", True)
        if not isinstance(loop, bool):
            loop = True

        result = {
            "type": animation_type,
            "interval": interval,
            "loop": loop,
        }

        if animation_type == "gif":
            file_name = animation.get("file")
            if not isinstance(file_name, str) or not file_name:
                return None
            result["file"] = file_name
        else:
            frames = animation.get("frames")
            if not isinstance(frames, list):
                return None
            cleaned_frames = []
            for frame in frames:
                if isinstance(frame, str) and frame:
                    cleaned_frames.append(frame)
            result["frames"] = cleaned_frames

        extras = animation_extras.extras_of(animation)

        if extras["effects"]:
            result["effects"] = extras["effects"]

        if extras["sounds"]:
            result["sounds"] = extras["sounds"]

        return result

    def set_user_animations(self, model_id, animations):
        if not isinstance(animations, dict):
            return False

        cleaned = {}
        for animation_id, animation in animations.items():
            if not isinstance(animation_id, str) or not animation_id.strip():
                continue
            normalized = self.normalize_animation(
                animation_id,
                animation,
            )
            if normalized is not None:
                cleaned[animation_id.strip()] = normalized

        entry = self._entry(model_id)
        entry["animations"] = cleaned
        self.save()
        return True

    # ==================================
    # 用户动作
    # ==================================

    def set_user_actions(self, model_id, actions):
        if not isinstance(actions, dict):
            return False

        cleaned = {}

        for action_id, action in actions.items():
            if not isinstance(action_id, str) or not action_id.strip():
                continue

            action_id = action_id.strip()
            if action_id == "click" or not isinstance(action, dict):
                continue

            label = action.get("label")
            animation = action.get("animation")
            effects = action.get("status_effects")
            kind = action.get("kind", "click")
            trigger = action.get("trigger")

            if kind not in ("click", "proactive"):
                kind = "click"

            cleaned[action_id] = {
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

        entry = self._entry(model_id)
        entry["actions"] = cleaned
        self.save()
        return True

    def prune(self, model_id, valid_actions, visible_actions=None):
        """删除已不存在的动作在菜单/绑定中的引用。

        visible_actions 用于再过滤一次“是否允许出现在菜单/绑定里”
        （例如 proactive 动作只有 click 动作才能出现）。
        """
        valid = {
            action_id
            for action_id in (valid_actions or [])
            if isinstance(action_id, str) and action_id
        }
        valid.add("click")

        if visible_actions is None:
            visible = set(valid)
        else:
            visible = {
                action_id
                for action_id in visible_actions
                if isinstance(action_id, str) and action_id
            }
            visible.add("click")

        entry = self._models().get(self._key(model_id))
        if not isinstance(entry, dict):
            return False

        changed = False

        bindings = entry.get("bindings")
        if isinstance(bindings, dict):
            for button in ("left", "right"):
                if bindings.get(button) not in visible:
                    bindings[button] = "click"
                    changed = True

        menu = entry.get("menu")
        if isinstance(menu, list):
            cleaned = []
            for action_id in menu:
                if (
                    isinstance(action_id, str)
                    and action_id in visible
                    and action_id not in cleaned
                ):
                    cleaned.append(action_id)
            cleaned = ["click"] + [
                action_id
                for action_id in cleaned
                if action_id != "click"
            ]
            if cleaned != menu:
                entry["menu"] = cleaned
                changed = True

        if changed:
            self.save()

        return changed

    # ==================================
    # 模型条目
    # ==================================

    def remove_model(self, model_id):
        """删除某个模型的用户层配置；返回是否真的删掉了。"""
        models = self._models()
        key = self._key(model_id)

        if key not in models:
            return False

        models.pop(key, None)
        self.save()
        return True

    # ==================================
    # 鼠标绑定
    # ==================================

    def set_binding(self, model_id, button, action_name):

        if button not in ("left", "right"):
            return False
        if not isinstance(action_name, str) or not action_name:
            return False

        entry = self._entry(model_id)
        bindings = entry.get("bindings")
        if not isinstance(bindings, dict):
            bindings = {}

        bindings[button] = action_name
        entry["bindings"] = bindings
        self.save()
        return True

    # ==================================
    # 菜单动作
    # ==================================

    def set_menu(self, model_id, actions):
        if not isinstance(actions, (list, tuple)):
            return False

        cleaned = []
        for action_name in actions:
            if not isinstance(action_name, str) or not action_name:
                continue
            if action_name in cleaned:
                continue
            cleaned.append(action_name)

        # click 永远在菜单里，且固定第一位。
        cleaned = ["click"] + [
            name for name in cleaned if name != "click"
        ]

        entry = self._entry(model_id)
        entry["menu"] = cleaned
        self.save()
        return True
