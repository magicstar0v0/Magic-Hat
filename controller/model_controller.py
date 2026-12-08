from core.paths import MODELS_DIR
from model.model_registry import ModelRegistry
from model.model_loader import ModelLoader


class ModelController:
    """负责模型注册、查询和资源加载。"""

    def __init__(self, model_root=None):
        # 始终使用绝对路径，避免从别的目录启动时找不到 models/。
        self.registry = ModelRegistry(
            model_root or str(MODELS_DIR)
        )
        self.registry.scan()

        self.current_info = None
        self.model = None

    def get_info_by_id(self, model_id):
        """根据模型 ID 获取模型信息。"""
        if not isinstance(model_id, str) or not model_id.strip():
            return None

        target_id = model_id.strip().casefold()

        for info in self.registry.get_all():
            if str(info.id).casefold() == target_id:
                return info

        return None

    def load_model(self, model_id):
        """加载模型资源；失败时保留原有模型引用。"""
        info = self.get_info_by_id(model_id)

        if info is None:
            print("Model not found:", model_id)
            return None

        try:
            model = ModelLoader(info.path)
        except Exception as exc:
            print(
                f"Failed to load model '{info.id}': "
                f"{type(exc).__name__}: {exc}"
            )
            return None

        # 只有加载成功后才更新当前模型记录。
        self.current_info = info
        self.model = model

        print("Current model:", model.get_name())
        return model

    def get_model_info(self, model_id=None):
        if model_id is None:
            return self.current_info
        return self.get_info_by_id(model_id)

    def get_model(self):
        return self.model

    def get_info(self):
        return self.current_info

    def get_models(self):
        return self.registry.get_all()

    def get_all_model_infos(self):
        """包含被禁用模型；管理窗口用。"""
        return self.registry.get_all_including_disabled()

    def rescan(self):
        """重新扫描模型目录（启用/禁用/删除之后调用）。"""
        self.registry.scan()
        return self.get_models()