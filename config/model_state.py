"""模型的启用/禁用与删除记录。

写在用户数据目录的 config/model_state.json：

    {
        "disabled": ["Hunter"],
        "deleted": ["OldPet"]
    }

- disabled：模型还在，但不出现在「切换模型」和选择窗口里。
- deleted：模型目录已经被删掉；内置模型也不会再被自动补回来。
"""

import os

from core.json_store import read_json, write_json
from core.paths import CONFIG_DIR


STATE_FILE = os.path.join(str(CONFIG_DIR), "model_state.json")


def _clean_ids(values):
    result = []

    if not isinstance(values, list):
        return result

    for value in values:
        if not isinstance(value, str):
            continue

        name = value.strip()

        if not name:
            continue

        if any(existing.casefold() == name.casefold() for existing in result):
            continue

        result.append(name)

    return result


class ModelState:
    """模型状态文件；读写都容错，坏文件按空状态处理。"""

    def __init__(self, path=None):
        self.path = path or STATE_FILE
        self.data = {"disabled": [], "deleted": []}
        self.load()

    # ==================================
    # 读写
    # ==================================

    def load(self):
        try:
            data = read_json(self.path, default=None)
        except Exception as exc:
            print("Failed to read model_state.json:", exc)
            data = None

        if not isinstance(data, dict):
            data = {}

        self.data = {
            "disabled": _clean_ids(data.get("disabled")),
            "deleted": _clean_ids(data.get("deleted")),
        }

        return self.data

    def save(self):
        try:
            write_json(self.path, self.data)
            return True
        except Exception as exc:
            print("Failed to save model_state.json:", exc)
            return False

    # ==================================
    # 查询
    # ==================================

    @staticmethod
    def _matches(values, model_id):
        if not isinstance(model_id, str) or not model_id.strip():
            return False

        key = model_id.strip().casefold()

        return any(value.casefold() == key for value in values)

    @staticmethod
    def _remove(values, model_id):
        key = str(model_id).strip().casefold()
        values[:] = [
            value for value in values if value.casefold() != key
        ]

    def disabled_ids(self):
        return list(self.data.get("disabled", []))

    def deleted_ids(self):
        return list(self.data.get("deleted", []))

    def is_disabled(self, model_id):
        return self._matches(self.data.get("disabled", []), model_id)

    def is_deleted(self, model_id):
        return self._matches(self.data.get("deleted", []), model_id)

    # ==================================
    # 修改
    # ==================================

    def set_disabled(self, model_id, disabled=True):
        if not isinstance(model_id, str) or not model_id.strip():
            return False

        disabled_ids = self.data.setdefault("disabled", [])
        self._remove(disabled_ids, model_id)

        if disabled:
            disabled_ids.append(model_id.strip())

        return self.save()

    def mark_deleted(self, model_id):
        if not isinstance(model_id, str) or not model_id.strip():
            return False

        self._remove(self.data.setdefault("disabled", []), model_id)
        deleted_ids = self.data.setdefault("deleted", [])
        self._remove(deleted_ids, model_id)
        deleted_ids.append(model_id.strip())

        return self.save()

    def restore_builtins(self):
        """清空禁用/删除记录，让内置模型重新出现。"""
        self.data = {"disabled": [], "deleted": []}
        return self.save()

    def restore(self, model_id):
        """把单个模型从禁用/删除记录里清掉（导入模型包时用）。"""
        if not isinstance(model_id, str) or not model_id.strip():
            return False

        self._remove(self.data.setdefault("disabled", []), model_id)
        self._remove(self.data.setdefault("deleted", []), model_id)
        return self.save()
