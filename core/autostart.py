"""Windows 开机自启（HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run）。"""

import sys
from pathlib import Path


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MagicHat"
LEGACY_VALUE_NAMES = ("Chaos", "DesktopPet")


def available():
    return sys.platform.startswith("win")


def _winreg():
    try:
        import winreg
    except Exception:
        return None

    return winreg


def launch_command():
    """当前程序的自启命令行（打包后就是 exe 本身）。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'

    script = Path(sys.argv[0])

    if script.suffix.lower() != ".py" or not script.is_file():
        script = Path(__file__).resolve().parent.parent / "main.py"

    executable = Path(sys.executable)
    pythonw = executable.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else executable

    return f'"{runner}" "{script}"'


def is_enabled(name=VALUE_NAME):
    winreg = _winreg()

    if winreg is None:
        return False

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_READ,
        ) as key:
            value, _kind = winreg.QueryValueEx(key, name)

        return bool(str(value or "").strip())

    except (OSError, ValueError):
        return False


def enable(name=VALUE_NAME):
    winreg = _winreg()

    if winreg is None:
        return False

    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(
                key,
                name,
                0,
                winreg.REG_SZ,
                launch_command(),
            )

        return True

    except OSError as exc:
        print("Failed to enable autostart:", exc)
        return False


def disable(name=VALUE_NAME):
    winreg = _winreg()

    if winreg is None:
        return False

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, name)

        return True

    except FileNotFoundError:
        return True

    except OSError as exc:
        print("Failed to disable autostart:", exc)
        return False


def apply(enabled):
    result = enable() if enabled else disable()

    # 清掉旧名字（DesktopPet）留下的自启项。
    for legacy in LEGACY_VALUE_NAMES:
        if is_enabled(legacy):
            disable(legacy)

    return result


def ensure_current():
    """已经启用时，把注册表里的路径更新成当前程序位置。"""
    legacy_enabled = any(
        is_enabled(name) for name in LEGACY_VALUE_NAMES
    )

    if is_enabled():
        return enable()

    if legacy_enabled:
        # 旧版启用了自启：改成新的值名，避免两套并存。
        for legacy in LEGACY_VALUE_NAMES:
            if is_enabled(legacy):
                disable(legacy)

        return enable()

    return False
