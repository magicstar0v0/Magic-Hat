"""设置备份：导出 / 导入 / 恢复默认。

只打包用户数据（设置、动作绑定、模型状态、自定义形状、用户素材、.lang），
不包含模型本身（模型走模型包导出导入）。
"""

import datetime
import json
import shutil
import zipfile
from pathlib import Path

from core import version
from core.json_store import read_json, write_json
from core.paths import APP_DIR, CONFIG_DIR, PROGRAM_CONFIG_DIR


DATA_FILES = (
    "user_config.json",
    "actions.json",
    "status.json",
    "model_state.json",
    "user_shapes.json",
)

EXPORT_DIR = APP_DIR / "exports"
BACKUP_DIR = APP_DIR / "backups"

MAX_UNPACKED = 300 * 1024 * 1024
MAX_ENTRIES = 5000

_KEEP_ON_RESET = ("current_model", "language")


def _timestamp():
    now = datetime.datetime.now()
    return (
        now.strftime("%Y%m%d-%H%M%S")
        + f"-{now.microsecond // 1000:03d}"
    )


def _unique_path(directory, stem, suffix=""):
    """同一毫秒内连续操作也不会撞名。"""
    candidate = directory / f"{stem}{suffix}"
    index = 2

    while candidate.exists():
        candidate = directory / f"{stem}-{index}{suffix}"
        index += 1

    return candidate


def backup_config():
    """把 config 目录整体复制到 backups/，返回目标路径。"""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    target = _unique_path(BACKUP_DIR, f"config_{_timestamp()}")

    shutil.copytree(
        CONFIG_DIR,
        target,
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "cache",
            "*.tmp",
            "*.bak-*",
        ),
    )

    return target


# ==================================================
# 导出
# ==================================================

def export_settings(target_dir=None):
    """导出设置 zip，返回路径。"""
    target = Path(target_dir) if target_dir else EXPORT_DIR
    target.mkdir(parents=True, exist_ok=True)

    zip_path = _unique_path(
        target,
        f"settings_{_timestamp()}",
        ".zip",
    )
    written = []

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in DATA_FILES:
            path = CONFIG_DIR / name

            if path.is_file():
                archive.write(path, f"config/{name}")
                written.append(f"config/{name}")

        assets = CONFIG_DIR / "user_assets"

        if assets.is_dir():
            for file in sorted(assets.rglob("*")):
                if not file.is_file():
                    continue

                if "__pycache__" in file.parts:
                    continue

                relative = file.relative_to(assets).as_posix()
                archive.write(file, f"config/user_assets/{relative}")
                written.append(f"config/user_assets/{relative}")

        # 用户自带的语言包可能在程序目录，也可能在数据目录根下。
        for base in (APP_DIR, CONFIG_DIR):
            if not base.is_dir():
                continue

            for file in sorted(base.glob("*.lang")):
                if file.is_file():
                    archive.write(file, f"app/{file.name}")
                    written.append(f"app/{file.name}")

        manifest = {
            "version": 1,
            "app_version": version.VERSION,
            "app_name": version.APP_NAME,
            "created_at": datetime.datetime.now().isoformat(
                timespec="seconds"
            ),
            "files": written,
        }
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2),
        )

    return str(zip_path)


# ==================================================
# 导入
# ==================================================

def _safe_members(archive):
    members = []

    for info in archive.infolist():
        name = info.filename.replace("\\", "/")

        if name.startswith("/") or ".." in name.split("/"):
            raise ValueError(f"压缩包里路径不安全：{info.filename}")

        if info.is_dir():
            continue

        members.append(info)

    return members


def _target_for(name):
    if name == "manifest.json":
        return None

    if name.startswith("config/"):
        return CONFIG_DIR / name[len("config/"):]

    if name.startswith("app/"):
        return APP_DIR / name[len("app/"):]

    return None


def import_settings(path):
    """导入设置 zip；成功返回 (ok, 说明)，会先备份当前配置。"""
    path = Path(path)

    if not path.is_file():
        return "failed", "找不到这个文件。"

    if path.stat().st_size > MAX_UNPACKED:
        return "failed", "设置包太大了。"

    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        return "failed", f"无法读取设置包：{exc}"

    with archive:
        try:
            members = _safe_members(archive)
        except ValueError as exc:
            return "failed", str(exc)

        total = sum(info.file_size for info in members)

        if len(members) > MAX_ENTRIES or total > MAX_UNPACKED:
            return "failed", "设置包内容过多，已拒绝导入。"

        backup = None

        try:
            backup = backup_config()
        except OSError as exc:
            return "failed", f"备份当前设置失败：{exc}"

        try:
            for info in members:
                name = info.filename.replace("\\", "/")
                target = _target_for(name)

                if target is None:
                    continue

                target.parent.mkdir(parents=True, exist_ok=True)

                with archive.open(info) as source:
                    with open(target, "wb") as handle:
                        shutil.copyfileobj(source, handle)
        except (OSError, ValueError) as exc:
            _restore_backup(backup)
            return "failed", f"导入失败，已恢复原设置：{exc}"

    return (
        "ok",
        f"设置已导入。原设置备份在：\n{backup}",
    )


def _restore_backup(backup):
    if backup is None or not Path(backup).is_dir():
        return False

    try:
        shutil.rmtree(CONFIG_DIR)
        shutil.copytree(backup, CONFIG_DIR)
        return True
    except OSError as exc:
        print("Failed to restore config backup:", exc)
        return False


def restart_app():
    """重启当前程序（设置导入/恢复后使用）。"""
    import sys

    from PyQt6.QtCore import QProcess

    try:
        if getattr(sys, "frozen", False):
            program = sys.executable
            arguments = sys.argv[1:]
            working = None
        else:
            from core.paths import PROGRAM_DIR

            program = sys.executable
            arguments = [str(PROGRAM_DIR / "main.py")] + sys.argv[1:]
            working = str(PROGRAM_DIR)

        started, _pid = QProcess.startDetached(
            program,
            arguments,
            working or "",
        )

        return bool(started)

    except Exception as exc:
        print("Failed to restart app:", exc)
        return False


# ==================================================
# 恢复默认
# ==================================================

def reset_settings():
    """恢复默认设置（保留当前模型、语言和用户素材），返回 (ok, 说明)。"""
    backup = backup_config()

    current = {}

    try:
        loaded = read_json(CONFIG_DIR / "user_config.json")

        if isinstance(loaded, dict):
            current = loaded
    except Exception:
        current = {}

    defaults = {}

    try:
        loaded = read_json(PROGRAM_CONFIG_DIR / "user_config.json")

        if isinstance(loaded, dict):
            defaults = loaded
    except Exception:
        defaults = {}

    defaults = dict(defaults)
    defaults["first_start"] = False

    for key in _KEEP_ON_RESET:
        if key in current:
            defaults[key] = current[key]

    for name in ("actions.json", "model_state.json", "user_config.json"):
        target = CONFIG_DIR / name

        if target.exists():
            try:
                target.unlink()
            except OSError as exc:
                return "failed", f"删除 {name} 失败：{exc}"

    for name in ("actions.json", "status.json"):
        source = PROGRAM_CONFIG_DIR / name

        if source.is_file():
            try:
                shutil.copy2(source, CONFIG_DIR / name)
            except OSError as exc:
                return "failed", f"复制默认 {name} 失败：{exc}"

    try:
        write_json(CONFIG_DIR / "user_config.json", defaults)
    except OSError as exc:
        return "failed", f"写入默认设置失败：{exc}"

    return (
        "ok",
        f"已恢复默认设置。原设置备份在：\n{backup}",
    )
