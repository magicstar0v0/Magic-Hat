"""用户自定义粒子形状（专业模式：写一段 Python 绘制函数）。

配置存在 ``<APP_DIR>/config/user_shapes.json``：

    {
      "version": 1,
      "shapes": [
        {"id": "custom_spark", "name": "小火花", "code": "def draw(...): ..."}
      ]
    }

代码在本机执行，只给一个受限的命名空间（没有 open / import / eval）。
这不是真正的安全沙箱，所以界面上要提醒用户只运行自己信任的代码。
"""

import json
import math
import os
import re

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from core.paths import CONFIG_DIR


SHAPES_FILE = os.path.join(str(CONFIG_DIR), "user_shapes.json")
CUSTOM_PREFIX = "custom_"
MAX_SHAPES = 60
MAX_CODE = 20000

ID_PATTERN = re.compile(r"^custom_[a-z0-9_]{1,40}$")

SAFE_BUILTINS = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "divmod": divmod,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "reversed": reversed,
    "round": round,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
}

TEMPLATE = '''# 粒子形状：在 center 处画一个大小约 size 的图形
# painter: QPainter，center: QPointF，size: float，
# angle: 弧度（已含自转），color: QColor
def draw(painter, center, size, angle, color):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)

    points = []

    for index in range(6):
        radius = size if index % 2 == 0 else size * 0.42
        theta = angle + index * (math.pi / 3)

        points.append(
            QPointF(
                center.x() + math.cos(theta) * radius,
                center.y() + math.sin(theta) * radius,
            )
        )

    painter.drawPolygon(QPolygonF(points))
'''


class ShapeCodeError(ValueError):
    """用户代码编译 / 试画失败。"""


# ==================================================
# 读写
# ==================================================

def _clean_id(value):
    if not isinstance(value, str):
        return None

    value = value.strip()

    return value if ID_PATTERN.match(value) else None


def _clean_code(value):
    if not isinstance(value, str):
        return None

    value = value.replace("\r\n", "\n").replace("\r", "\n")

    if not value.strip() or len(value) > MAX_CODE:
        return None

    return value


def _clean_name(value, fallback):
    if not isinstance(value, str):
        return fallback

    value = value.strip()

    return value[:40] or fallback


def load_definitions():
    """读 user_shapes.json；坏文件当空列表处理。"""
    try:
        with open(SHAPES_FILE, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []

    items = data.get("shapes") if isinstance(data, dict) else None

    if not isinstance(items, list):
        return []

    result = []
    used = set()

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue

        shape_id = _clean_id(item.get("id"))
        code = _clean_code(item.get("code"))

        if shape_id is None or code is None or shape_id in used:
            continue

        used.add(shape_id)
        result.append(
            {
                "id": shape_id,
                "name": _clean_name(item.get("name"), shape_id),
                "code": code,
            }
        )

        if len(result) >= MAX_SHAPES:
            break

    return result


def save_definitions(definitions):
    """把定义写回 user_shapes.json，返回实际写出的列表。"""
    cleaned = []
    used = set()

    for item in definitions or []:
        if not isinstance(item, dict):
            continue

        shape_id = _clean_id(item.get("id"))
        code = _clean_code(item.get("code"))

        if shape_id is None or code is None or shape_id in used:
            continue

        used.add(shape_id)
        cleaned.append(
            {
                "id": shape_id,
                "name": _clean_name(item.get("name"), shape_id),
                "code": code,
            }
        )

        if len(cleaned) >= MAX_SHAPES:
            break

    directory = os.path.dirname(SHAPES_FILE)

    if directory:
        os.makedirs(directory, exist_ok=True)

    payload = {"version": 1, "shapes": cleaned}

    try:
        with open(SHAPES_FILE, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)

    except OSError as exc:
        print("Failed to save custom shapes:", exc)

    return cleaned


def make_id(name, existing):
    """根据名字生成 custom_ 开头的编号，重复就加序号。"""
    slug = re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")
    slug = slug[:32] or "shape"
    base = CUSTOM_PREFIX + slug
    used = set(existing or [])

    candidate = base
    index = 2

    while candidate in used:
        candidate = f"{base}_{index}"
        index += 1

    return candidate


# ==================================================
# 执行
# ==================================================

def _namespace():
    return {
        "__builtins__": SAFE_BUILTINS,
        "math": math,
        "Qt": Qt,
        "QPointF": QPointF,
        "QRectF": QRectF,
        "QColor": QColor,
        "QPen": QPen,
        "QPainterPath": QPainterPath,
        "QPolygonF": QPolygonF,
    }


def compile_shape(code):
    """编译用户代码并试画一次；失败抛 ShapeCodeError。"""
    code = _clean_code(code)

    if code is None:
        raise ShapeCodeError("代码为空或过长。")

    namespace = _namespace()

    try:
        exec(compile(code, "<custom shape>", "exec"), namespace)
    except Exception as exc:
        raise ShapeCodeError(f"{type(exc).__name__}: {exc}") from exc

    draw = namespace.get("draw")

    if not callable(draw):
        raise ShapeCodeError("代码里没有 def draw(...) 函数。")

    from PyQt6.QtWidgets import QApplication

    if QApplication.instance() is None:
        return draw

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)

    try:
        draw(
            painter,
            QPointF(32, 32),
            8.0,
            0.6,
            QColor(120, 200, 255),
        )
    except Exception as exc:
        raise ShapeCodeError(f"试画失败：{type(exc).__name__}: {exc}") from exc
    finally:
        painter.end()

    return draw


def install():
    """把 user_shapes.json 里的形状注册到 ui.effects；返回成功的 id。"""
    from ui import effects

    for shape_id in list(effects.custom_shape_ids()):
        effects.unregister_custom_shape(shape_id)

    registered = []

    for item in load_definitions():
        try:
            painter = compile_shape(item["code"])
        except ShapeCodeError as exc:
            print(
                f"Skip custom shape {item['id']!r}: {exc}"
            )
            continue

        effects.register_custom_shape(
            item["id"],
            item["name"],
            painter,
        )
        registered.append(item["id"])

    return registered
