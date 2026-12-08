import os

from core.json_store import backup_file, read_json, write_json
from core.paths import CONFIG_DIR


class UserConfig:
    """用户配置：模型选择、首次启动等，与启动目录无关。"""

    FILE = str(CONFIG_DIR / "user_config.json")

    def __init__(self, path=None):
        self.path = os.path.abspath(path) if path else self.FILE

        self.data = {
            "first_start": True,
            "current_model": None,
        }

        self.load()

    # ==================================
    # 加载
    # ==================================

    def load(self):
        if not os.path.exists(self.path):
            self.save()
            return

        try:
            loaded = read_json(self.path)
            if not isinstance(loaded, dict):
                raise ValueError("user_config.json 的最外层必须是 JSON 对象")
            self.data.update(loaded)
        except Exception as exc:
            # 配置损坏不能让程序起不来；备份原文件后用默认值继续。
            backup = backup_file(self.path)
            print(
                "读取用户配置失败，已使用默认值："
                f"{type(exc).__name__}: {exc}"
            )
            if backup:
                print("原配置已备份到：", backup)
            self.save()

    # ==================================
    # 保存
    # ==================================

    def save(self):
        try:
            write_json(self.path, self.data)
        except Exception as exc:
            print(f"保存用户配置失败：{self.path}：{exc}")

    # ==================================
    # 获取
    # ==================================

    def get(self, key, default=None):
        return self.data.get(key, default)

    # ==================================
    # 设置
    # ==================================

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def set_many(self, values):
        """一次写多个键，只落盘一次。"""
        if not isinstance(values, dict):
            return

        self.data.update(values)
        self.save()

    def remove(self, key):
        if key in self.data:
            self.data.pop(key, None)
            self.save()
            return True

        return False
