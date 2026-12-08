"""JSON 读写辅助：兼容 UTF-8 BOM，并提供原子写入与损坏文件备份。"""

import json
import os
import shutil
import time


def read_json(path, default=None):
    """读取 JSON；文件不存在时返回 default。

    使用 utf-8-sig 解码，兼容 Windows 记事本常写出的 BOM。
    """
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(path, data):
    """先写临时文件，再原子替换，避免写到一半崩溃把存档弄坏。"""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    temp_path = f"{path}.tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())

    os.replace(temp_path, path)


def backup_file(path):
    """把损坏的文件复制成 .corrupt-时间戳.bak，返回备份路径。"""
    if not os.path.exists(path):
        return None

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup_path = f"{path}.corrupt-{stamp}.bak"
    try:
        shutil.copy2(path, backup_path)
        return backup_path
    except OSError as exc:
        print(f"备份损坏文件失败：{path}：{exc}")
        return None
