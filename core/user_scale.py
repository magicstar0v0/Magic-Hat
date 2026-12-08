"""界面缩放：在创建 QApplication 之前读配置，设置 QT_SCALE_FACTOR。

Qt 必须在前创建应用前拿到缩放比例，所以这里直接读 user_config.json，
不依赖 QApplication 或 UserConfig 的写入逻辑。
"""

import json
import os

from core.paths import CONFIG_DIR


ALLOWED = (0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0)
DEFAULT = 1.0

CONFIG_FILE = CONFIG_DIR / "user_config.json"


def load_scale():
    """返回合法的缩放比例；配置缺失或非法时返回 1.0。"""
    try:
        data = json.loads(
            CONFIG_FILE.read_text(encoding="utf-8-sig")
        )
    except (OSError, ValueError):
        return DEFAULT

    if not isinstance(data, dict):
        return DEFAULT

    try:
        value = float(data.get("ui_scale", DEFAULT))
    except (TypeError, ValueError):
        return DEFAULT

    for allowed in ALLOWED:
        if abs(value - allowed) < 1e-6:
            return allowed

    return DEFAULT


def apply():
    """设置环境变量；返回实际生效的比例。"""
    scale = load_scale()

    if abs(scale - 1.0) > 1e-6:
        os.environ["QT_SCALE_FACTOR"] = f"{scale:g}"

    return scale
