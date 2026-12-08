import os


class ModelInfo:
    """单个模型的元信息。"""

    def __init__(self, model_id, name, path, config):
        self.id = model_id
        self.name = name
        self.path = path
        self.config = config

    # ==============================
    # 缩略图
    # ==============================

    def get_preview_path(self):
        preview = self.config.get("preview", "preview.png")

        # 用户手改 model.json 时 preview 可能不是字符串，不能让它把菜单带崩。
        if not isinstance(preview, str) or not preview.strip():
            return None

        try:
            path = os.path.join(self.path, preview)
        except (TypeError, ValueError):
            return None

        return path if os.path.isfile(path) else None

    # ==============================
    # 数据
    # ==============================

    def get_data_dir(self):
        return os.path.join(self.path, "data")

    def get_data_path(self):
        return os.path.join(self.get_data_dir(), "pet_data.json")
