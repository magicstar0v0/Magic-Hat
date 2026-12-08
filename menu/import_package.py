"""导入模型包（zip / 7z）。

导入流程：
1. 解压到数据目录下的临时目录（校验路径，防止 zip-slip）；
2. 找到包含 model.json 的目录，用 ModelLoader 校验；
3. 检查是否已有同 id 的模型：有就返回 "exists"，由界面询问是否覆盖；
4. 复制进数据目录的 models/，并清掉这个模型的禁用/删除记录。
"""

import json
import os
import shutil
import tempfile
import time
import zipfile

from config import user_assets
from config.i18n import tr
from config.model_state import ModelState
from core import paths
from model.model_loader import ModelLoader


SUPPORTED_EXTENSIONS = (".zip", ".7z")

# 解压后总大小上限，防止压缩炸弹。
MAX_UNCOMPRESSED = 1 * 1024 * 1024 * 1024


def _safe_member_path(destination, name):
    """把压缩包内路径解析到 destination 内；不安全时返回 None。"""
    if not isinstance(name, str) or not name:
        return None

    normalized = name.replace("\\", "/")

    if normalized.startswith("/"):
        return None

    if len(normalized) > 1 and normalized[1] == ":":
        return None

    parts = [
        part for part in normalized.split("/")
        if part not in ("", ".")
    ]

    if any(part == ".." for part in parts):
        return None

    return os.path.join(destination, *parts)


def _extract_zip(archive_path, destination):
    with zipfile.ZipFile(archive_path) as archive:
        members = archive.infolist()

        total = sum(max(0, info.file_size) for info in members)

        if total > MAX_UNCOMPRESSED:
            raise ValueError(tr("import.too_large"))

        for info in members:
            target = _safe_member_path(destination, info.filename)

            if target is None:
                raise ValueError(
                    tr("import.unsafe_path", name=info.filename)
                )

            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue

            os.makedirs(os.path.dirname(target), exist_ok=True)

            with archive.open(info) as source:
                with open(target, "wb") as output:
                    shutil.copyfileobj(source, output)


def _extract_7z(archive_path, destination):
    try:
        import py7zr
    except ImportError:
        raise RuntimeError(tr("import.no_7z"))

    try:
        is_archive = py7zr.is_7zfile(archive_path)
    except Exception:
        is_archive = False

    if not is_archive:
        raise ValueError(tr("import.bad_archive"))

    with py7zr.SevenZipFile(archive_path) as archive:
        for name in archive.getnames():
            if _safe_member_path(destination, name) is None:
                raise ValueError(
                    tr("import.unsafe_path", name=name)
                )

        archive.extractall(path=destination)


def find_model_dir(root):
    """在解压结果里找模型目录。"""
    candidates = []

    for current, _dirs, files in os.walk(root):
        if "model.json" in files:
            candidates.append(current)

    if not candidates:
        return None

    with_manifest = [
        candidate for candidate in candidates
        if os.path.isfile(os.path.join(candidate, "manifest.json"))
    ]

    if len(with_manifest) == 1:
        return with_manifest[0]

    pool = with_manifest or candidates
    pool.sort(key=lambda path: path.count(os.sep))

    return pool[0]


def find_existing_folder(models_dir, model_id):
    """在 models 目录里找 id 相同的现有模型文件夹。"""
    target_id = str(model_id).strip().casefold()

    if not target_id or not os.path.isdir(models_dir):
        return None

    try:
        names = sorted(os.listdir(models_dir))
    except OSError:
        return None

    for name in names:
        folder = os.path.join(models_dir, name)

        if not os.path.isdir(folder):
            continue

        try:
            with open(
                os.path.join(folder, "model.json"),
                "r",
                encoding="utf-8-sig",
            ) as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue

        if not isinstance(data, dict):
            continue

        existing_id = data.get("id")

        if (
            isinstance(existing_id, str)
            and existing_id.strip().casefold() == target_id
        ):
            return folder

    return None


def import_model_package(
    archive_path,
    models_dir=None,
    state=None,
    replace=False,
):
    """导入模型包。

    返回 (status, model_id, message)，status 为
    "ok" / "exists" / "error"。
    """
    path = str(archive_path or "")

    if not path or not os.path.isfile(path):
        return "error", "", tr("import.not_found")

    extension = os.path.splitext(path)[1].lower()

    if extension not in SUPPORTED_EXTENSIONS:
        return "error", "", tr("import.unsupported")

    models_dir = models_dir or str(paths.MODELS_DIR)
    state = state or ModelState()

    try:
        os.makedirs(models_dir, exist_ok=True)
        work_root = tempfile.mkdtemp(
            prefix="_import_",
            dir=str(paths.APP_DIR),
        )
    except OSError as exc:
        return "error", "", tr("import.failed", error=exc)

    try:
        try:
            if extension == ".zip":
                _extract_zip(path, work_root)
            else:
                _extract_7z(path, work_root)
        except RuntimeError as exc:
            return "error", "", str(exc)
        except (
            ValueError,
            OSError,
            zipfile.BadZipFile,
        ) as exc:
            return "error", "", tr("import.failed", error=exc)

        model_dir = find_model_dir(work_root)

        if model_dir is None:
            return "error", "", tr("import.no_model")

        try:
            loader = ModelLoader(model_dir)
        except Exception as exc:
            return "error", "", tr("import.invalid_model", error=exc)

        data = getattr(loader, "data", None)

        if not isinstance(data, dict):
            return "error", "", tr("import.no_model")

        model_id = data.get("id")
        model_id = model_id.strip() if isinstance(model_id, str) else ""

        if not model_id:
            return "error", "", tr("import.invalid_model", error="id")

        model_name = str(getattr(loader, "get_name", lambda: model_id)())

        existing = find_existing_folder(models_dir, model_id)

        if existing is not None and not replace:
            return (
                "exists",
                model_id,
                tr(
                    "import.exists",
                    name=model_name,
                    path=existing,
                ),
            )

        if existing is not None:
            folder_name = os.path.basename(existing)
        else:
            folder_name = user_assets.safe_component(model_id)

        target = os.path.join(models_dir, folder_name)
        backup = None

        if existing is not None:
            backup = f"{target}.backup-{time.strftime('%Y%m%d-%H%M%S')}"

            try:
                os.replace(target, backup)
            except OSError as exc:
                return "error", "", tr("import.failed", error=exc)

        try:
            shutil.copytree(
                model_dir,
                target,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        except (OSError, shutil.Error) as exc:
            if backup is not None:
                try:
                    shutil.rmtree(target, ignore_errors=True)
                    os.replace(backup, target)
                except OSError:
                    pass

            return "error", "", tr("import.failed", error=exc)

        try:
            ModelLoader(target)
        except Exception as exc:
            shutil.rmtree(target, ignore_errors=True)

            if backup is not None:
                try:
                    os.replace(backup, target)
                except OSError:
                    pass

            return "error", "", tr("import.invalid_model", error=exc)

        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)

        try:
            state.restore(model_id)
        except Exception as exc:
            print("Failed to clear model state:", exc)

        return (
            "ok",
            model_id,
            tr(
                "import.ok",
                name=model_name,
                folder=target,
            ),
        )

    finally:
        shutil.rmtree(work_root, ignore_errors=True)
