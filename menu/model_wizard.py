"""新建模型向导：生成一个带占位帧图、可以直接跑起来的最小模型。"""

import json
import os
import re

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QColorDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from config.i18n import tr
from core import paths
from core.json_store import write_json
from ui import theme
from ui.stripes import StripeDialog


ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,40}$")

DEFAULT_COLOR = (120, 170, 255)
DEFAULT_SIZE = 200


def _rgb(value):
    try:
        return tuple(max(0, min(255, int(v))) for v in value[:3])
    except Exception:
        return DEFAULT_COLOR


def _draw_frame(size, rgb, squash=1.0, closed=False, happy=False):
    """画一帧占位宠物：软糖一样的圆身子 + 眼睛 + 腮红。"""
    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    base = QColor(*_rgb(rgb))
    dark = QColor(*_rgb(rgb)).darker(135)
    ink = QColor(38, 44, 58)
    blush = QColor(255, 150, 170)

    width = size * 0.58
    height = size * 0.52 * squash
    center = QPointF(size / 2, size * 0.56)

    body = QRectF(
        center.x() - width / 2,
        center.y() - height / 2,
        width,
        height,
    )

    # 小耳朵
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(base)

    for direction in (-1, 1):
        painter.drawEllipse(
            QPointF(
                center.x() + direction * width * 0.34,
                center.y() - height * 0.62,
            ),
            size * 0.085,
            size * 0.12,
        )

    painter.setBrush(base)
    painter.drawEllipse(body)

    # 高光
    painter.setBrush(QColor(255, 255, 255, 90))
    painter.drawEllipse(
        QRectF(
            body.left() + width * 0.14,
            body.top() + height * 0.14,
            width * 0.28,
            height * 0.22,
        )
    )

    # 眼睛
    eye_y = center.y() - height * 0.08
    eye_size = max(2.0, size * 0.045)

    if closed:
        pen = QPen(ink)
        pen.setWidthF(max(1.5, size * 0.012))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for direction in (-1, 1):
            x = center.x() + direction * width * 0.2
            painter.drawLine(
                QPointF(x - eye_size, eye_y),
                QPointF(x + eye_size, eye_y),
            )
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)

        for direction in (-1, 1):
            painter.drawEllipse(
                QPointF(
                    center.x() + direction * width * 0.2,
                    eye_y,
                ),
                eye_size,
                eye_size * 1.15,
            )

    # 腮红
    painter.setBrush(blush)

    for direction in (-1, 1):
        painter.drawEllipse(
            QPointF(
                center.x() + direction * width * 0.34,
                center.y() + height * 0.12,
            ),
            size * 0.06,
            size * 0.035,
        )

    # 嘴
    pen = QPen(ink)
    pen.setWidthF(max(1.5, size * 0.012))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    mouth = QRectF(
        center.x() - size * 0.055,
        center.y() + height * 0.1,
        size * 0.11,
        size * (0.075 if happy else 0.05),
    )
    painter.drawArc(mouth, 200 * 16, 140 * 16)

    # 小星
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 220))
    star = QPointF(size * 0.78, size * 0.24)
    radius = size * 0.035

    painter.drawPolygon(
        [
            QPointF(star.x(), star.y() - radius),
            QPointF(star.x() + radius * 0.32, star.y() - radius * 0.3),
            QPointF(star.x() + radius, star.y()),
            QPointF(star.x() + radius * 0.32, star.y() + radius * 0.3),
            QPointF(star.x(), star.y() + radius),
            QPointF(star.x() - radius * 0.32, star.y() + radius * 0.3),
            QPointF(star.x() - radius, star.y()),
            QPointF(star.x() - radius * 0.32, star.y() - radius * 0.3),
        ]
    )

    painter.end()
    return canvas


def suggested_id(name, existing):
    slug = re.sub(r"[^A-Za-z0-9_-]+", "", str(name or ""))
    slug = slug[:32] or "MyPet"
    used = {str(item).casefold() for item in existing or []}

    candidate = slug
    index = 2

    while candidate.casefold() in used:
        candidate = f"{slug}{index}"
        index += 1

    return candidate


def existing_ids(models_dir=None):
    models_dir = models_dir or paths.MODELS_DIR
    found = []

    try:
        names = sorted(os.listdir(models_dir))
    except OSError:
        return found

    for name in names:
        folder = os.path.join(models_dir, name)

        if not os.path.isdir(folder):
            continue

        try:
            with open(
                os.path.join(folder, "model.json"),
                "r",
                encoding="utf-8-sig",
            ) as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue

        if isinstance(data, dict) and isinstance(data.get("id"), str):
            found.append(data["id"])

    return found


def create_model(
    model_id,
    name,
    author="",
    description="",
    rgb=DEFAULT_COLOR,
    size=DEFAULT_SIZE,
    models_dir=None,
):
    """创建模型目录；返回 (ok, 说明, 目录)。"""
    model_id = str(model_id or "").strip()
    name = str(name or "").strip() or model_id

    if not ID_PATTERN.match(model_id):
        return False, tr("wizard.bad_id"), None

    models_dir = models_dir or paths.MODELS_DIR
    folder = os.path.join(str(models_dir), model_id)

    if os.path.exists(folder):
        return False, tr("wizard.exists"), None

    if model_id.casefold() in {
        item.casefold() for item in existing_ids(models_dir)
    }:
        return False, tr("wizard.exists"), None

    try:
        size = max(64, min(512, int(size)))
    except (TypeError, ValueError):
        size = DEFAULT_SIZE

    try:
        os.makedirs(folder)
    except OSError as exc:
        return False, tr("wizard.create_failed", error=exc), None

    animations = {}

    try:
        for animation, frames_count, interval, loop in (
            ("idle", 4, 220, True),
            ("click", 4, 100, False),
        ):
            directory = os.path.join(folder, "animations", animation)
            os.makedirs(directory, exist_ok=True)

            frames = []

            for index in range(frames_count):
                if animation == "idle":
                    squash = (1.0, 0.97, 1.0, 1.03)[index]
                    closed = index == 2
                    happy = False
                else:
                    squash = (1.05, 0.9, 1.02, 1.0)[index]
                    closed = index == 1
                    happy = True

                pixmap = _draw_frame(
                    size,
                    rgb,
                    squash=squash,
                    closed=closed,
                    happy=happy,
                )
                relative = f"animations/{animation}/{animation}_{index}.png"
                pixmap.save(
                    os.path.join(folder, relative),
                    "PNG",
                )
                frames.append(relative)

            animations[animation] = {
                "type": "sequence",
                "frames": frames,
                "interval": interval,
                "loop": loop,
            }

        preview = _draw_frame(size, rgb)
        preview.scaled(
            160,
            160,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ).save(os.path.join(folder, "preview.png"), "PNG")

        data = {
            "id": model_id,
            "version": "1.0",
            "name": name,
            "author": str(author or ""),
            "scale": 1.0,
            "description": str(description or ""),
            "preview": "preview.png",
            "default_status": {
                "level": 1,
                "favor": 0,
                "hunger": 100,
                "energy": 100,
            },
            "natural_status": {
                "max_offline_hours": 168,
                "changes": {
                    "hunger": {"per_minute": -0.15},
                    "energy": {"per_minute": -0.04},
                },
            },
            "animations": animations,
            "movement_features": {
                "horizontal": False,
                "point": False,
            },
            "behaviors": {
                "look_around": {
                    "type": "animation",
                    "animation": "idle",
                    "weight": 20,
                    "min_wait": 8,
                    "cooldown": 8,
                    "duration": 4,
                }
            },
            "action_labels": {},
            "action_effects": {
                "click": {"status_effects": {"favor": 1}}
            },
        }

        write_json(os.path.join(folder, "model.json"), data)

    except OSError as exc:
        return False, tr("wizard.create_failed", error=exc), None

    return True, tr("wizard.created", path=folder), folder


class ModelWizardDialog(StripeDialog):
    """填几个字段，生成占位模型。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.model_id = None
        self.folder = None
        self._color = DEFAULT_COLOR

        self.setWindowTitle(tr("wizard.title"))
        self.resize(560, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)

        hint = QLabel(tr("wizard.hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        outer.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("wizard.name_hint"))
        self.name_edit.textChanged.connect(self._on_name_changed)
        form.addRow(tr("wizard.name"), self.name_edit)

        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("MyPet")
        form.addRow(tr("wizard.id"), self.id_edit)

        self.author_edit = QLineEdit()
        form.addRow(tr("wizard.author"), self.author_edit)

        self.description_edit = QLineEdit()
        form.addRow(tr("wizard.description"), self.description_edit)

        color_row = QHBoxLayout()
        self.color_button = QPushButton("")
        self.color_button.clicked.connect(self.pick_color)
        color_row.addWidget(self.color_button)
        self.rgb_label = QLabel("")
        self.rgb_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        color_row.addWidget(self.rgb_label, 1)
        form.addRow(tr("wizard.color"), color_row)

        self.size_spin = QSpinBox()
        self.size_spin.setRange(64, 512)
        self.size_spin.setSingleStep(16)
        self.size_spin.setValue(DEFAULT_SIZE)
        form.addRow(tr("wizard.size"), self.size_spin)

        outer.addLayout(form)
        outer.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.create)
        buttons.rejected.connect(self.reject)

        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText(tr("wizard.create"))
            ok_button.setProperty("role", "primary")

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if cancel_button is not None:
            cancel_button.setText(tr("common.cancel"))

        outer.addWidget(buttons)

        self._apply_color()

    # ==================================
    # 交互
    # ==================================

    def _on_name_changed(self, text):
        if not self.id_edit.text().strip():
            self.id_edit.setText(
                suggested_id(text, existing_ids())
                if str(text).strip()
                else ""
            )

    def pick_color(self):
        color = QColorDialog.getColor(
            QColor(*self._color),
            self,
            tr("wizard.color"),
        )

        if not color.isValid():
            return

        self._color = (color.red(), color.green(), color.blue())
        self._apply_color()

    def _apply_color(self):
        red, green, blue = self._color
        self.color_button.setText(tr("wizard.color_pick"))
        self.color_button.setStyleSheet(
            "QPushButton {"
            f" background: rgba({red}, {green}, {blue}, 0.22);"
            f" border: 1px solid rgb({red}, {green}, {blue});"
            "}"
        )
        self.rgb_label.setText(f"RGB({red}, {green}, {blue})")

    def create(self):
        model_id = self.id_edit.text().strip()
        name = self.name_edit.text().strip()

        if not name:
            QMessageBox.warning(
                self,
                tr("wizard.title"),
                tr("wizard.name_required"),
            )
            return

        ok, message, folder = create_model(
            model_id,
            name,
            self.author_edit.text().strip(),
            self.description_edit.text().strip(),
            self._color,
            self.size_spin.value(),
        )

        if not ok:
            QMessageBox.warning(self, tr("wizard.title"), message)
            return

        self.model_id = model_id
        self.folder = folder
        self.accept()
