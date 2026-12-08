"""帧特效：可自定义的 2D 粒子效果。

仿照 Minecraft 基岩版 particle_effect 的思路，把效果拆成：
- 发射方式（emitter）：burst 炸开 / rise 上浮 / fall 飘落 / orbit 环绕 /
  spiral 螺旋 / aura 扩散环
- 粒子形状（appearance）：star、circle、heart、note、square、diamond
- 参数：数量、大小、扩散、寿命、重力、旋转、颜色、相对帧图的位置 (x, y)

配置只存数据，绘制集中在 draw_effect()，所以新增发射方式/形状只要加一个
分支或一个形状函数。
"""

import math
import random

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from ui import theme


FRAME_MS = 24

ARCHETYPES = (
    ("burst", "effect.burst"),
    ("rise", "effect.rise"),
    ("fall", "effect.fall"),
    ("orbit", "effect.orbit"),
    ("spiral", "effect.spiral"),
    ("aura", "effect.aura"),
)

SHAPES = (
    ("star", "effect.shape_star"),
    ("circle", "effect.shape_circle"),
    ("heart", "effect.shape_heart"),
    ("note", "effect.shape_note"),
    ("square", "effect.shape_square"),
    ("diamond", "effect.shape_diamond"),
)

DEFAULT_SPEC = {
    "type": "burst",
    "shape": "star",
    "x": 0.5,
    "y": 0.5,
    "count": 12,
    "scale": 1.0,
    "spread": 1.0,
    "lifetime": 0.8,
    "gravity": 0.0,
    "spin": 0.0,
}

# 用户自定义形状：id -> {"label": 显示名, "painter": 绘制函数}
_CUSTOM_SHAPES = {}
_FAILED_SHAPES = set()


def effect_ids():
    return [effect_id for effect_id, _key in ARCHETYPES]


def label_key(effect_id):
    for item_id, key in ARCHETYPES:
        if item_id == effect_id:
            return key

    return ""


def shape_label_key(shape):
    for item_id, key in SHAPES:
        if item_id == shape:
            return key

    return ""


def custom_shape_ids():
    return list(_CUSTOM_SHAPES)


def register_custom_shape(shape_id, label, painter):
    """注册一个用户自定义形状；同 id 会覆盖。"""
    shape_id = str(shape_id or "").strip()

    if not shape_id or not callable(painter):
        return False

    _CUSTOM_SHAPES[shape_id] = {
        "label": str(label or shape_id),
        "painter": painter,
    }
    _FAILED_SHAPES.discard(shape_id)

    return True


def unregister_custom_shape(shape_id):
    _CUSTOM_SHAPES.pop(str(shape_id or ""), None)
    _FAILED_SHAPES.discard(str(shape_id or ""))


def clear_custom_shapes():
    _CUSTOM_SHAPES.clear()
    _FAILED_SHAPES.clear()


def shape_ids():
    """内置形状在前，自定义形状随后。"""
    return [item[0] for item in SHAPES] + list(_CUSTOM_SHAPES)


def shape_painter_of(shape):
    painter = SHAPE_PAINTERS.get(shape)

    if painter is not None:
        return painter

    entry = _CUSTOM_SHAPES.get(shape)

    if entry is not None:
        return entry["painter"]

    return draw_star


def shape_label(shape):
    """形状的显示名：自定义形状用用户起的名字。"""
    entry = _CUSTOM_SHAPES.get(shape)

    if entry is not None:
        return entry["label"]

    key = shape_label_key(shape)

    if not key:
        return str(shape)

    from config.i18n import tr

    return tr(key)


def resolve_spec(effect):
    """把配置/字符串归一成绘制用的 spec。"""
    if isinstance(effect, str):
        effect = {"type": effect}

    spec = dict(DEFAULT_SPEC)

    if isinstance(effect, dict):
        for key in (
            "type",
            "shape",
            "x",
            "y",
            "count",
            "scale",
            "spread",
            "lifetime",
            "gravity",
            "spin",
            "color",
        ):
            if key in effect and effect[key] is not None:
                spec[key] = effect[key]

    if spec.get("type") not in effect_ids():
        spec["type"] = "burst"

    shape = spec.get("shape")

    if not isinstance(shape, str) or not shape.strip():
        spec["shape"] = "star"

    color = spec.get("color")

    if isinstance(color, (list, tuple)) and len(color) == 3:
        spec["color"] = tuple(
            max(0, min(255, int(channel))) for channel in color
        )
    else:
        spec["color"] = None

    return spec


def _base_color(spec):
    color = spec.get("color")

    if color:
        return QColor(color[0], color[1], color[2])

    return QColor(theme.colors()["accent"])


def _tinted(color, alpha):
    color = QColor(color)
    color.setAlpha(max(0, min(255, int(alpha))))
    return color


# ==================================================
# 粒子形状
# ==================================================

def draw_star(painter, center, size, angle, color):
    points = []

    for index in range(8):
        radius = size if index % 2 == 0 else size * 0.34
        theta = angle + index * (math.pi / 4)
        points.append(
            QPointF(
                center.x() + math.cos(theta) * radius,
                center.y() + math.sin(theta) * radius,
            )
        )

    painter.setBrush(color)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(QPolygonF(points))


def draw_circle(painter, center, size, angle, color):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(center, size, size)


def draw_heart(painter, center, size, angle, color):
    path = QPainterPath()
    path.moveTo(center.x(), center.y() + size * 0.9)
    path.cubicTo(
        center.x() - size * 1.5, center.y() - size * 0.2,
        center.x() - size * 0.5, center.y() - size * 1.3,
        center.x(), center.y() - size * 0.4,
    )
    path.cubicTo(
        center.x() + size * 0.5, center.y() - size * 1.3,
        center.x() + size * 1.5, center.y() - size * 0.2,
        center.x(), center.y() + size * 0.9,
    )

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(path)


def draw_note(painter, center, size, angle, color):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)

    painter.save()
    painter.translate(center)
    painter.rotate(math.degrees(angle) * 0.2)

    painter.drawEllipse(
        QPointF(-size * 0.35, size * 0.55),
        size * 0.5,
        size * 0.38,
    )
    painter.drawRect(
        QRectF(-size * 0.02, -size * 0.9, size * 0.16, size * 1.3)
    )
    painter.drawRect(
        QRectF(-size * 0.02, -size * 0.95, size * 0.6, size * 0.2)
    )

    painter.restore()


def draw_square(painter, center, size, angle, color):
    painter.save()
    painter.translate(center)
    painter.rotate(math.degrees(angle))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(
        QRectF(-size * 0.7, -size * 0.7, size * 1.4, size * 1.4)
    )
    painter.restore()


def draw_diamond(painter, center, size, angle, color):
    painter.save()
    painter.translate(center)
    painter.rotate(math.degrees(angle))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(
        QPolygonF(
            [
                QPointF(0, -size),
                QPointF(size * 0.7, 0),
                QPointF(0, size),
                QPointF(-size * 0.7, 0),
            ]
        )
    )

    painter.restore()


SHAPE_PAINTERS = {
    "star": draw_star,
    "circle": draw_circle,
    "heart": draw_heart,
    "note": draw_note,
    "square": draw_square,
    "diamond": draw_diamond,
}


# ==================================================
# 发射方式
# ==================================================

def _particles(spec, count):
    """按 spec 生成确定性的粒子参数（同一配置每次看起来一致）。"""
    seed = (
        spec.get("type"),
        spec.get("shape"),
        int(spec.get("count", 12)),
        round(float(spec.get("spread", 1.0)), 2),
    )
    rng = random.Random(seed)
    particles = []

    for index in range(count):
        particles.append(
            {
                "angle": rng.uniform(0, math.tau),
                "jitter": rng.uniform(-1.0, 1.0),
                "speed": rng.uniform(0.6, 1.2),
                "size": rng.uniform(0.7, 1.25),
                "phase": rng.uniform(0, math.tau),
            }
        )

    return particles


def draw_effect(painter, rect, spec, progress, radius=None):
    """在 rect 里画一帧特效。

    radius 是粒子的飞行半径；桌宠播放时会按“帧图尺寸”传进来，这样特效
    不会随特效窗口大小变化，模型换尺寸/挪位置都能对得上。编辑器预览不传
    时仍然按 rect 推算。
    """
    spec = resolve_spec(spec)
    count = max(1, min(64, int(spec.get("count", 12))))
    base_color = _base_color(spec)
    size = 5.0 * float(spec.get("scale", 1.0))
    spread = float(spec.get("spread", 1.0))
    gravity = float(spec.get("gravity", 0.0))
    spin = math.radians(float(spec.get("spin", 0.0)))

    # 粒子出生点相对帧图的位置
    origin = QPointF(
        rect.left() + rect.width() * float(spec.get("x", 0.5)),
        rect.top() + rect.height() * float(spec.get("y", 0.5)),
    )

    center = rect.center()
    origin = QPointF(
        center.x() + (origin.x() - center.x()),
        center.y() + (origin.y() - center.y()),
    )

    particles = _particles(spec, count)
    progress = max(0.0, min(1.0, progress))
    effect_type = spec.get("type")
    shape = spec.get("shape")
    shape_painter = shape_painter_of(shape)
    shape_id = str(shape)

    radius = (
        float(radius)
        if radius is not None
        else min(rect.width(), rect.height()) * 0.44 * spread
    )

    if effect_type == "aura":
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for ring in range(3):
            local = progress - ring * 0.13

            if local <= 0 or local >= 1:
                continue

            pen = QPen(
                _tinted(base_color, 220 * (1.0 - local))
            )
            pen.setWidthF(2.8 * (1.0 - local) + 0.8)
            painter.setPen(pen)
            painter.drawEllipse(
                origin,
                radius * local,
                radius * local,
            )

        return

    painter.setPen(Qt.PenStyle.NoPen)

    for index, particle in enumerate(particles):
        angle = particle["angle"]
        alpha = 255

        if effect_type == "burst":
            distance = radius * progress * particle["speed"]
            x = origin.x() + math.cos(angle) * distance
            y = origin.y() + math.sin(angle) * distance
            y += gravity * 40 * progress * progress
            alpha = 230 * (1.0 - progress)

        elif effect_type == "rise":
            wobble = math.sin(particle["phase"] + progress * 7) * 6
            x = origin.x() + particle["jitter"] * radius * 0.35 + wobble
            y = origin.y() - progress * radius * 1.3 * particle["speed"]
            y += gravity * 30 * progress * progress
            alpha = 230 * (1.0 - progress * 0.85)

        elif effect_type == "fall":
            wobble = math.sin(particle["phase"] + progress * 5) * 5
            x = origin.x() + particle["jitter"] * radius * 0.5 + wobble
            y = (
                origin.y()
                - radius * 0.6
                + progress * radius * 1.8 * particle["speed"]
                + gravity * 40 * progress * progress
            )
            alpha = 220 * (1.0 - progress * 0.8)

        elif effect_type == "orbit":
            angle = (
                progress * math.tau * 1.6
                + index * (math.tau / count)
            )
            ring = 0.55 + 0.45 * math.sin(index)
            x = origin.x() + math.cos(angle) * radius * ring
            y = origin.y() + math.sin(angle) * radius * ring * 0.6
            alpha = 220 * (1.0 - progress * 0.5)

        elif effect_type == "spiral":
            angle = progress * math.tau * 2.4 + index * 0.7
            distance = radius * progress * (0.4 + particle["speed"] * 0.6)
            x = origin.x() + math.cos(angle) * distance
            y = origin.y() + math.sin(angle) * distance * 0.9
            alpha = 240 * (1.0 - progress)

        else:
            x = origin.x()
            y = origin.y()

        draw_size = size * particle["size"] * (
            1.0 if effect_type != "burst" else 1.0 - progress * 0.4
        )
        draw_angle = (
            particle["phase"] + spin * progress
        )

        # 自定义形状的代码可能抛异常，坏一次就退回星星并记住，别拖垮绘制。
        try:
            painter.save()
            shape_painter(
                painter,
                QPointF(x, y),
                draw_size,
                draw_angle,
                _tinted(base_color, alpha),
            )
            painter.restore()
        except Exception:
            try:
                painter.restore()
            except Exception:
                pass

            shape_painter = draw_star

            if shape_id not in _FAILED_SHAPES:
                _FAILED_SHAPES.add(shape_id)
                print(
                    "Failed to draw particle shape:",
                    shape_id,
                )


# ==================================================
# 播放窗口
# ==================================================

_active = []


class EffectOverlay(QWidget):
    """透明小窗口，在桌宠的某个位置播放特效。"""

    def __init__(
        self,
        spec,
        frame_size=None,
        canvas=220,
    ):
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )

        self.spec = resolve_spec(spec)

        frame_w, frame_h = frame_size or (64, 64)
        frame_w = max(1.0, float(frame_w))
        frame_h = max(1.0, float(frame_h))

        self._offset = QPointF(
            (float(self.spec.get("x", 0.5)) - 0.5) * frame_w,
            (float(self.spec.get("y", 0.5)) - 0.5) * frame_h,
        )

        # 粒子飞行半径按帧图（角色本体）尺寸算，而不是按特效窗口算：
        # 窗口只是画布，放大窗口不应该把粒子也放大。
        self._radius = min(frame_w, frame_h) * 0.44 * float(
            self.spec.get("spread", 1.0)
        )

        self.progress = 0.0
        self._elapsed = 0

        size = int(max(canvas, min(frame_w, frame_h) * 2.4))

        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._duration = int(
            max(0.2, min(5.0, float(self.spec.get("lifetime", 0.8))))
            * 1000
        )

        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

    def show_near(self, anchor):
        center = None

        if anchor is not None:
            try:
                center = anchor.mapToGlobal(anchor.rect().center())
            except Exception:
                center = None

            if center is None:
                try:
                    center = anchor.geometry().center()
                except Exception:
                    center = None

        if center is None:
            center = QPointF(0, 0)

        position = QPointF(
            center.x() + self._offset.x() - self.width() / 2,
            center.y() + self._offset.y() - self.height() / 2,
        )

        # 不要把窗口夹回屏幕内：夹一次，特效中心就偏一次。
        # 窗口超出屏幕的部分交给系统裁剪，粒子也就能一直对准角色。
        self.move(
            int(round(position.x())),
            int(round(position.y())),
        )

        self.show()
        self.raise_()
        self._timer.start(FRAME_MS)

        return self

    def _tick(self):
        self._elapsed += FRAME_MS
        self.progress = min(
            1.0,
            self._elapsed / max(1, self._duration),
        )
        self.update()

        if self.progress >= 1.0:
            self.close()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        draw_effect(
            painter,
            QRectF(self.rect()),
            self.spec,
            self.progress,
            self._radius,
        )

        painter.end()

    def closeEvent(self, event):
        self._timer.stop()

        if self in _active:
            _active.remove(self)

        super().closeEvent(event)


def play_effect(anchor, effect, frame_size=None, canvas=220):
    """在桌宠的指定位置播放特效；effect 可以是 spec dict 或类型字符串。"""
    spec = resolve_spec(effect)

    if spec.get("type") not in effect_ids():
        return None

    overlay = EffectOverlay(spec, frame_size, canvas)
    overlay.show_near(anchor)
    _active.append(overlay)

    return overlay


def close_all():
    for overlay in list(_active):
        overlay.close()

    _active.clear()
