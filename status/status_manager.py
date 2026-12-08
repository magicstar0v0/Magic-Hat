import os

from core.json_store import backup_file, read_json, write_json


class StatusManager:
    """负责单个模型存档的加载、补齐默认字段与保存。"""

    def __init__(self, data_path, default_data):
        self.data_path = data_path
        self.default_data = (
            default_data if isinstance(default_data, dict) else {}
        )

    # ==================================
    # 加载
    # ==================================

    def load(self):
        if not os.path.exists(self.data_path):
            self.create()

        try:
            data = read_json(self.data_path)

            if not isinstance(data, dict):
                raise ValueError("pet_data.json 的最外层必须是 JSON 对象")

            # 补充新增字段
            changed = False
            for key, value in self.default_data.items():
                if key not in data:
                    data[key] = value
                    changed = True

            if changed:
                self.save(data)

            return data

        except Exception as exc:
            # 存档损坏时先留一份现场，再回退到默认值，
            # 避免下一次保存把玩家的进度彻底覆盖掉。
            backup = backup_file(self.data_path)
            print(
                "读取存档失败，已使用默认值："
                f"{type(exc).__name__}: {exc}"
            )
            if backup:
                print("损坏的存档已备份到：", backup)
            return dict(self.default_data)

    # ==================================
    # 创建
    # ==================================

    def create(self):
        self.save(dict(self.default_data))

    # ==================================
    # 保存
    # ==================================

    def save(self, data):
        try:
            write_json(self.data_path, data)
        except Exception as exc:
            print(f"保存存档失败：{self.data_path}：{exc}")
