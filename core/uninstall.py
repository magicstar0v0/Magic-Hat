"""卸载 Magic hat 的全部产品数据（不删除程序本身）。"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from core import autostart, paths


def data_targets():
    """要删除的数据目录：当前数据目录 + 旧版本数据目录。"""
    targets = []

    if paths.APP_DIR.exists():
        targets.append(Path(paths.APP_DIR))

    for legacy in paths.legacy_app_dirs():
        legacy = Path(legacy)

        if legacy.exists() and legacy not in targets:
            targets.append(legacy)

    return targets


def remove_autostart():
    try:
        return bool(autostart.apply(False))
    except Exception as exc:
        print("Failed to remove autostart:", exc)
        return False


def _schedule_remove(target):
    """程序退出后再删（Windows 上被占用的文件用这个兜底）。"""
    target = str(target)

    try:
        if sys.platform.startswith("win"):
            command = (
                'timeout /t 2 /nobreak >nul & '
                f'rmdir /s /q "{target}"'
            )
            subprocess.Popen(
                ["cmd", "/c", command],
                creationflags=0x00000008 | 0x00000200,
                close_fds=True,
            )
        else:
            subprocess.Popen(
                ["sh", "-c", f'sleep 2; rm -rf "{target}"'],
                close_fds=True,
            )

        return True

    except Exception as exc:
        print("Failed to schedule data removal:", exc)
        return False


def remove_all_data():
    """删除所有数据目录与自启项。

    返回 (removed, failed, scheduled)；failed 是 (路径, 错误) 列表。
    """
    targets = data_targets()
    removed = []
    failed = []
    scheduled = []

    for target in targets:
        try:
            shutil.rmtree(str(target))
            removed.append(str(target))
        except OSError as exc:
            failed.append((str(target), str(exc)))

            if _schedule_remove(target):
                scheduled.append(str(target))

    remove_autostart()

    return removed, failed, scheduled


def summary(removed, failed, scheduled):
    lines = []

    if removed:
        lines.append("已删除：")
        lines.extend(f"  {path}" for path in removed)

    if failed:
        lines.append("未完全删除：")
        lines.extend(f"  {path}（{error}）" for path, error in failed)

    if scheduled:
        lines.append("程序退出后会继续删除：")
        lines.extend(f"  {path}" for path in scheduled)

    if not lines:
        lines.append("没有找到可删除的数据。")

    return "\n".join(lines)
