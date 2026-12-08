"""把当前模型打包成可以分享的 zip。"""

import os
import shutil
import tempfile
import time

from config import user_assets
from config.i18n import tr
from core import version
from core.json_store import read_json, write_json
from core.paths import APP_DIR
from menu.action_export import export_user_actions_to_model
from model.model_info import ModelInfo


EXPORT_DIR_NAME = "exports"

IGNORE_PATTERNS = (
    "data",
    "__pycache__",
    "*.bak-*",
    "*.tmp",
)

MANIFEST_NAME = "manifest.json"


def exports_root():
    return os.path.join(str(APP_DIR), EXPORT_DIR_NAME)


def _count_user_animations(actions, animations):
    used = set()

    if not isinstance(actions, dict) or not isinstance(animations, dict):
        return 0

    for action in actions.values():
        if not isinstance(action, dict):
            continue

        name = action.get("animation")

        if isinstance(name, str) and name in animations:
            used.add(name)

    return len(used)


def export_model_package(model_info, action_config=None, target_dir=None):
    """返回 (zip_path, message)。zip_path 为 None 表示失败。"""
    if model_info is None or not getattr(model_info, "path", None):
        return None, tr("export.no_model")

    source_dir = str(model_info.path)

    if not os.path.isdir(source_dir):
        return None, tr("export.no_model")

    root = target_dir or exports_root()

    try:
        os.makedirs(root, exist_ok=True)
    except OSError as exc:
        return None, tr("export.failed", error=exc)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder_name = f"{user_assets.safe_component(model_info.id)}_{stamp}"
    work_root = tempfile.mkdtemp(prefix="_export_", dir=root)
    package_dir = os.path.join(work_root, folder_name)

    actions = {}
    animations = {}

    if action_config is not None:
        try:
            actions = action_config.get_user_actions(model_info.id)
        except Exception:
            actions = {}

        try:
            animations = action_config.get_user_animations(model_info.id)
        except Exception:
            animations = {}

    if not isinstance(actions, dict):
        actions = {}

    if not isinstance(animations, dict):
        animations = {}

    try:
        shutil.copytree(
            source_dir,
            package_dir,
            ignore=shutil.ignore_patterns(*IGNORE_PATTERNS),
        )

        actions_merged = False

        if actions:
            try:
                data = read_json(
                    os.path.join(package_dir, "model.json")
                )
            except Exception as exc:
                return None, tr("export.failed", error=exc)

            if not isinstance(data, dict):
                return None, tr("export.failed", error="model.json")

            package_info = ModelInfo(
                model_info.id,
                model_info.name,
                package_dir,
                data,
            )

            ok, message = export_user_actions_to_model(
                package_info,
                actions,
                animations,
            )

            if not ok:
                return None, message

            actions_merged = True

        # 导出过程可能在包里留下备份文件，别带进 zip。
        for name in os.listdir(package_dir):
            if ".bak-" in name or name.endswith(".tmp"):
                try:
                    os.remove(os.path.join(package_dir, name))
                except OSError:
                    pass

        animation_count = _count_user_animations(actions, animations)

        manifest = {
            "format": 1,
            "app": version.APP_NAME,
            "model_id": str(model_info.id),
            "name": str(model_info.name),
            "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "actions_merged": actions_merged,
            "user_animations": animation_count,
        }

        write_json(
            os.path.join(package_dir, MANIFEST_NAME),
            manifest,
        )

        archive_base = os.path.join(work_root, folder_name)
        archive_path = shutil.make_archive(
            archive_base,
            "zip",
            root_dir=work_root,
            base_dir=folder_name,
        )

        zip_path = os.path.join(root, f"{folder_name}.zip")
        shutil.move(archive_path, zip_path)

    except Exception as exc:
        return None, tr("export.failed", error=exc)

    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    message = tr("export.done", path=zip_path)

    if actions_merged:
        message += "\n" + tr(
            "export.summary",
            actions=len(actions),
            animations=animation_count,
        )
    else:
        message += "\n" + tr("export.no_actions")

    return zip_path, message
