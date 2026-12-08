"""应用目录与固定路径。

- PROGRAM_DIR：代码和随程序发布的资源所在目录（main.py 同级）。
- APP_DIR：用户数据目录，config/ 与 models/ 都在这里。
  Windows 默认 ``%APPDATA%\\MagicHat``，其它系统 ``~/.local/share/MagicHat``。
- 设置环境变量 ``MAGICHAT_HOME`` 可以覆盖用户数据目录（测试 / 便携模式），
  旧的 ``CHAOS_HOME`` / ``DESKTOP_PET_HOME`` 仍然兼容。
- 改名前的数据目录（Chaos / DesktopPet）会在首次启动时自动搬过来。
"""

import os
import sys
from pathlib import Path


PROGRAM_DIR = Path(__file__).resolve().parent.parent

PROGRAM_CONFIG_DIR = PROGRAM_DIR / "config"
PROGRAM_MODELS_DIR = PROGRAM_DIR / "models"

APP_DIR_NAME = "MagicHat"
LEGACY_APP_DIR_NAMES = ("Chaos", "DesktopPet")
ENV_OVERRIDES = ("MAGICHAT_HOME", "CHAOS_HOME", "DESKTOP_PET_HOME")


def _env_override():
    for name in ENV_OVERRIDES:
        value = os.environ.get(name)

        if value:
            return value

    return None


def _windows_appdata():
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")

    if base:
        return Path(base) / APP_DIR_NAME

    return None


def get_app_dir():
    """用户数据目录。"""
    override = _env_override()

    if override:
        return Path(override).expanduser().resolve()

    if sys.platform.startswith("win"):
        appdata = _windows_appdata()

        if appdata is not None:
            return appdata

    return Path.home() / ".local" / "share" / APP_DIR_NAME


def legacy_app_dirs():
    """旧版本可能用过的数据目录（只在没有覆盖变量时有效）。"""
    if _env_override():
        return []

    base = APP_DIR.parent

    return [
        base / name
        for name in LEGACY_APP_DIR_NAMES
        if (base / name).is_dir() and (base / name) != APP_DIR
    ]


APP_DIR = get_app_dir()
CONFIG_DIR = APP_DIR / "config"
MODELS_DIR = APP_DIR / "models"
