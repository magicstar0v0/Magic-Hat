"""把程序目录里的数据准备到用户数据目录。

规则：
- 用户数据目录（APP_DIR）固定放 config/ 和 models/。
- 第一次运行（config 为空）时，把程序目录里的 config/ 和 models/ 复制过去，
  这样从旧版本升级、或者从开发目录直接运行的人不会丢配置。
- 之后每次启动只补“程序目录里有、用户目录里没有”的内置模型，
  已存在的模型和配置一律不覆盖，避免把用户的改动冲掉。
"""

import json
import os
import shutil
import time

from core import paths


SKIP_NAMES = {"__pycache__"}
MARKER_NAME = "migration.json"


def _copy_missing_tree(source, target):
    """递归复制 target 里缺失的文件，返回复制的文件数。"""
    copied = 0

    try:
        entries = sorted(os.listdir(source))
    except OSError:
        return 0

    for name in entries:
        if name in SKIP_NAMES:
            continue

        source_path = source / name
        target_path = target / name

        if source_path.is_dir():
            target_path.mkdir(parents=True, exist_ok=True)
            copied += _copy_missing_tree(source_path, target_path)
        elif source_path.is_file() and not target_path.exists():
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            copied += 1

    return copied


def _is_empty(directory):
    try:
        return not any(os.listdir(directory))
    except OSError:
        return True


def _deleted_model_ids():
    """读取被用户删除的模型 id（含内置模型），避免启动时又补回来。"""
    path = paths.CONFIG_DIR / "model_state.json"

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return set()

    values = data.get("deleted") if isinstance(data, dict) else None

    if not isinstance(values, list):
        return set()

    return {
        value.strip().casefold()
        for value in values
        if isinstance(value, str) and value.strip()
    }


def _model_id_of(folder):
    try:
        data = json.loads(
            (folder / "model.json").read_text(encoding="utf-8-sig")
        )
    except (OSError, ValueError):
        return ""

    model_id = data.get("id") if isinstance(data, dict) else None

    return model_id.strip() if isinstance(model_id, str) else ""


def _adopt_legacy_data():
    """旧版本数据目录（DesktopPet）存在、新目录还没有东西时搬过来。"""
    if any(
        os.environ.get(name) for name in paths.ENV_OVERRIDES
    ):
        return ""

    if paths.APP_DIR.exists() and not _is_empty(paths.APP_DIR):
        return ""

    for legacy in paths.legacy_app_dirs():
        if _is_empty(legacy):
            continue

        try:
            shutil.copytree(
                legacy,
                paths.APP_DIR,
                dirs_exist_ok=True,
            )
            print("Adopted legacy data:", legacy, "->", paths.APP_DIR)
            return str(legacy)
        except OSError as exc:
            print(
                "Failed to adopt legacy data:",
                type(exc).__name__,
                exc,
            )

    return ""


def ensure_user_data():
    """确保用户数据目录可用；返回一份简单报告，方便测试和启动日志。"""
    report = {
        "app_dir": str(paths.APP_DIR),
        "program_dir": str(paths.PROGRAM_DIR),
        "config_files": 0,
        "models": [],
        "migrated": False,
        "legacy": "",
    }

    legacy = _adopt_legacy_data()

    if legacy:
        report["legacy"] = legacy
        report["migrated"] = True

    paths.APP_DIR.mkdir(parents=True, exist_ok=True)
    paths.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    paths.MODELS_DIR.mkdir(parents=True, exist_ok=True)

    program_config = paths.PROGRAM_CONFIG_DIR
    program_models = paths.PROGRAM_MODELS_DIR

    # config：只在用户目录还是空的时候整体搬一次。
    if program_config != paths.CONFIG_DIR and _is_empty(paths.CONFIG_DIR):
        copied = _copy_missing_tree(program_config, paths.CONFIG_DIR)

        if copied:
            report["config_files"] = copied
            report["migrated"] = True

    # models：补缺失的内置模型，不改已存在的；用户删掉的模型不再补回。
    if program_models != paths.MODELS_DIR and os.path.isdir(program_models):
        deleted_ids = _deleted_model_ids()

        try:
            names = sorted(os.listdir(program_models))
        except OSError:
            names = []

        for name in names:
            if name in SKIP_NAMES:
                continue

            source = program_models / name
            target = paths.MODELS_DIR / name

            if not source.is_dir():
                continue

            if target.exists():
                continue

            model_id = _model_id_of(source)

            if model_id and model_id.casefold() in deleted_ids:
                continue

            try:
                shutil.copytree(source, target)
            except OSError as exc:
                print(
                    "Failed to copy built-in model:",
                    name,
                    type(exc).__name__,
                    exc,
                )
                continue

            report["models"].append(name)
            report["migrated"] = True

    marker = paths.APP_DIR / MARKER_NAME

    if not marker.exists():
        try:
            marker.write_text(
                json.dumps(
                    {
                        "app_dir": str(paths.APP_DIR),
                        "program_dir": str(paths.PROGRAM_DIR),
                        "migrated_at": time.time(),
                    },
                    ensure_ascii=False,
                    indent=4,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            print("Failed to write migration marker:", exc)

    return report
