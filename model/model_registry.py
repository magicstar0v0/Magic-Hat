import json
import os

from config.model_state import ModelState
from model.model_info import ModelInfo


class ModelRegistry:
    """扫描模型目录并维护 id -> ModelInfo 的映射。"""

    def __init__(self, model_root="models", state=None):
        self.model_root = model_root
        self.state = state or ModelState()
        self.models = {}
        self.all_models = {}

    # ==================================
    # 扫描模型
    # ==================================

    def scan(self):
        # 管理窗口会改 model_state.json；扫描前重新读一次，避免用旧状态。
        try:
            self.state.load()
        except Exception as exc:
            print("Failed to reload model state:", exc)

        self.models.clear()
        self.all_models.clear()

        if not os.path.isdir(self.model_root):
            print("Models directory not found:", self.model_root)
            return

        for folder in sorted(os.listdir(self.model_root)):
            path = os.path.join(self.model_root, folder)

            if not os.path.isdir(path):
                continue

            config_path = os.path.join(path, "model.json")

            if not os.path.isfile(config_path):
                continue

            try:
                with open(config_path, "r", encoding="utf-8-sig") as f:
                    config = json.load(f)

                if not isinstance(config, dict):
                    raise ValueError("model.json 的最外层必须是 JSON 对象")

                model_id = config.get("id")

                if not isinstance(model_id, str) or not model_id.strip():
                    print(
                        "Model has missing or invalid id, skipped:",
                        folder,
                    )
                    continue

                model_id = model_id.strip()

                # name / preview 必须是字符串；用户手改 JSON 时很容易写成数字。
                name = config.get("name", model_id)
                if not isinstance(name, str) or not name.strip():
                    print(
                        "Model has invalid name, fallback to id:",
                        folder,
                    )
                    name = model_id

                preview = config.get("preview", "preview.png")
                if not isinstance(preview, str) or not preview.strip():
                    print(
                        "Model has invalid preview, fallback to preview.png:",
                        folder,
                    )
                    preview = "preview.png"

                normalized = dict(config)
                normalized["id"] = model_id
                normalized["name"] = name
                normalized["preview"] = preview

                key = model_id.casefold()

                if key in self.all_models:
                    print(
                        "Duplicate model id, later folder wins:",
                        model_id,
                        "folder:",
                        folder,
                    )

                info = ModelInfo(
                    model_id,
                    name,
                    path,
                    normalized,
                )

                # 已删除的模型不进入列表；禁用的模型只在管理窗口里出现。
                if self.state.is_deleted(model_id):
                    continue

                self.all_models[key] = info

                if self.state.is_disabled(model_id):
                    continue

                self.models[key] = info

            except Exception as e:
                print(
                    "Load model failed:",
                    folder,
                    type(e).__name__,
                    e,
                )

    # ==================================
    # 获取模型
    # ==================================

    def get_model(self, model_id):
        if not isinstance(model_id, str):
            return None
        return self.models.get(model_id.strip().casefold())

    # ==================================
    # 所有模型
    # ==================================

    def get_all(self):
        return list(self.models.values())

    def get_all_including_disabled(self):
        return list(self.all_models.values())
