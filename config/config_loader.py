import json

from core.paths import CONFIG_DIR

STATUS_CONFIG_PATH = str(CONFIG_DIR / "status.json")


class ConfigLoader:

    @staticmethod
    def load_status_config(path=None):
        path = path or STATUS_CONFIG_PATH

        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)

            if not isinstance(data, dict):
                raise ValueError("status.json 的最外层必须是 JSON 对象")

            return data

        except Exception:
            return {
                "show": {
                    "name": True,
                    "level": True,
                    "favor": True,
                    "hunger": True,
                    "energy": True,
                    "behavior": True,
                    "last_behavior": True,
                    "behavior_time": True,
                }
            }
