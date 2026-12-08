"""系统环境信息：用户空闲时长、前台进程、全屏、电源。

只在 Windows 上真正读取；其它平台/调用失败时返回 None 或 ""，
调用方应当把 None 当成“这个条件无法满足”。
"""

import ctypes
import os
import sys

_IS_WINDOWS = sys.platform.startswith("win")

if _IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("dwTime", wintypes.DWORD),
        ]

    class _SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [
            ("ACLineStatus", wintypes.BYTE),
            ("BatteryFlag", wintypes.BYTE),
            ("BatteryLifePercent", wintypes.BYTE),
            ("SystemStatusFlag", wintypes.BYTE),
            ("BatteryLifeTime", wintypes.DWORD),
            ("BatteryFullLifeTime", wintypes.DWORD),
        ]

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", _RECT),
            ("rcWork", _RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    MONITOR_DEFAULTTONEAREST = 2


def user_idle_seconds():
    """距离最后一次键盘/鼠标输入过了多少秒；无法读取时返回 None。"""
    if not _IS_WINDOWS:
        return None

    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(_LASTINPUTINFO)

        if not _user32.GetLastInputInfo(ctypes.byref(info)):
            return None

        tick = _kernel32.GetTickCount64()
        elapsed = (tick - info.dwTime) / 1000.0

        return max(0.0, elapsed)

    except Exception:
        return None


def foreground_process_name():
    """前台窗口所属进程的可执行文件名（小写）；读不到返回 ""。"""
    if not _IS_WINDOWS:
        return ""

    handle = None

    try:
        window = _user32.GetForegroundWindow()

        if not window:
            return ""

        process_id = wintypes.DWORD()

        if not _user32.GetWindowThreadProcessId(
            window,
            ctypes.byref(process_id),
        ):
            return ""

        handle = _kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION,
            False,
            process_id.value,
        )

        if not handle:
            return ""

        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)

        if not _kernel32.QueryFullProcessImageNameW(
            handle,
            0,
            buffer,
            ctypes.byref(size),
        ):
            return ""

        return os.path.basename(buffer.value).lower()

    except Exception:
        return ""

    finally:
        if handle:
            try:
                _kernel32.CloseHandle(handle)
            except Exception:
                pass


def is_fullscreen():
    """前台窗口是否铺满所在显示器；读不到返回 None。"""
    if not _IS_WINDOWS:
        return None

    try:
        window = _user32.GetForegroundWindow()

        if not window:
            return False

        if window in (
            _user32.GetShellWindow(),
            _user32.GetDesktopWindow(),
        ):
            return False

        monitor = _user32.MonitorFromWindow(
            window,
            MONITOR_DEFAULTTONEAREST,
        )

        if not monitor:
            return False

        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)

        if not _user32.GetMonitorInfoW(
            monitor,
            ctypes.byref(info),
        ):
            return False

        rect = _RECT()

        if not _user32.GetWindowRect(window, ctypes.byref(rect)):
            return False

        screen = info.rcMonitor

        return (
            rect.left <= screen.left
            and rect.top <= screen.top
            and rect.right >= screen.right
            and rect.bottom >= screen.bottom
        )

    except Exception:
        return None


def power_status():
    """返回 (on_battery, battery_percent)，未知项为 None。"""
    if not _IS_WINDOWS:
        return None, None

    try:
        status = _SYSTEM_POWER_STATUS()

        if not _kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None, None

        on_battery = None

        if status.ACLineStatus == 0:
            on_battery = True
        elif status.ACLineStatus == 1:
            on_battery = False

        percent = None

        if status.BatteryLifePercent != 255:
            percent = int(status.BatteryLifePercent)

        return on_battery, percent

    except Exception:
        return None, None


def snapshot():
    """一次性读取，供条件判定使用。"""
    on_battery, percent = power_status()

    return {
        "user_idle_seconds": user_idle_seconds(),
        "foreground_process": foreground_process_name(),
        "fullscreen": is_fullscreen(),
        "on_battery": on_battery,
        "battery_percent": percent,
    }
