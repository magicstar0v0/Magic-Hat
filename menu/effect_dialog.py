"""帧特效编辑：选类型/形状/参数，并在预览图上点选发生位置。"""

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config import animation_extras
from ui import effects, theme
from ui.stripes import StripeDialog


TICK_MS = 24


class EffectPreview(QWidget):
    """画帧图 + 特效循环 + 可拖动的位置标记。"""

    positionChanged = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumSize(300, 300)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._pixmap = None
        self._spec = dict(effects.DEFAULT_SPEC)
        self._x = 0.5
        self._y = 0.5
        self._progress = 0.0
        self._dragging = False

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ==================================
    # 数据
    # ==================================

    def set_frame(self, pixmap):
        self._pixmap = pixmap
        self.update()

    def set_spec(self, spec):
        self._spec = effects.resolve_spec(spec)
        self._x = float(self._spec.get("x", 0.5))
        self._y = float(self._spec.get("y", 0.5))
        self._progress = 0.0
        self.update()

    def set_position(self, x, y):
        self._x = max(0.0, min(1.0, float(x)))
        self._y = max(0.0, min(1.0, float(y)))
        self.update()

    def replay(self):
        self._progress = 0.0
        self.update()

    def stop(self):
        self._timer.stop()

    # ==================================
    # 播放
    # ==================================

    def _tick(self):
        lifetime = max(
            0.2,
            float(self._spec.get("lifetime", 0.8)),
        )
        self._progress += (TICK_MS / 1000.0) / lifetime

        if self._progress >= 1.0:
            self._progress = 0.0

        self.update()

    # ==================================
    # 绘制
    # ==================================

    def _image_rect(self):
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -10)

        if self._pixmap is None or self._pixmap.isNull():
            return rect

        scaled = self._pixmap.size()
        scaled.scale(
            int(rect.width()),
            int(rect.height()),
            Qt.AspectRatioMode.KeepAspectRatio,
        )

        width = max(1, scaled.width())
        height = max(1, scaled.height())

        return QRectF(
            rect.center().x() - width / 2,
            rect.center().y() - height / 2,
            width,
            height,
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        tokens = theme.colors()
        back = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        painter.setPen(QPen(QColor(tokens["border"]), 1))
        painter.setBrush(QColor(tokens["surface"]))
        painter.drawRoundedRect(back, 10, 10)

        image_rect = self._image_rect()

        if self._pixmap is not None and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                int(image_rect.width()),
                int(image_rect.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(
                int(image_rect.left()),
                int(image_rect.top()),
                scaled,
            )

        origin_x = image_rect.left() + image_rect.width() * self._x
        origin_y = image_rect.top() + image_rect.height() * self._y

        spec = dict(self._spec)
        spec["x"] = self._x
        spec["y"] = self._y

        effects.draw_effect(painter, image_rect, spec, self._progress)

        # 定位标记：十字线 + 圆圈，方便精确对齐帧图。
        marker = QColor(tokens["accent"])
        marker.setAlpha(150)
        pen = QPen(marker, 1)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(
            QPointF(origin_x, image_rect.top()),
            QPointF(origin_x, image_rect.bottom()),
        )
        painter.drawLine(
            QPointF(image_rect.left(), origin_y),
            QPointF(image_rect.right(), origin_y),
        )

        pen.setStyle(Qt.PenStyle.SolidLine)
        pen.setWidthF(1.6)
        painter.setPen(pen)
        painter.drawEllipse(
            QRectF(origin_x - 9, origin_y - 9, 18, 18)
        )
        painter.drawEllipse(
            QRectF(origin_x - 2.5, origin_y - 2.5, 5, 5)
        )

        painter.end()

    # ==================================
    # 点击 / 拖动定位
    # ==================================

    def _apply_mouse(self, position):
        image_rect = self._image_rect()

        if image_rect.width() <= 0 or image_rect.height() <= 0:
            return

        x = (position.x() - image_rect.left()) / image_rect.width()
        y = (position.y() - image_rect.top()) / image_rect.height()

        self.set_position(x, y)
        self.positionChanged.emit(self._x, self._y)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._apply_mouse(event.position().toPoint())
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            self._apply_mouse(event.position().toPoint())
            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False

        super().mouseReleaseEvent(event)


class EffectDialog(StripeDialog):
    """一个帧特效的完整编辑器；点击预览或者调 X/Y 都能定位。"""

    def __init__(
        self,
        parent=None,
        entry=None,
        frame=None,
        pixmap=None,
        frames=None,
    ):
        super().__init__(parent)

        self.pixmap = pixmap
        self.frames = [
            item
            for item in (frames or [])
            if item is not None and not item.isNull()
        ]

        if not self.frames and pixmap is not None and not pixmap.isNull():
            self.frames = [pixmap]

        self._theme_color = True
        self._color = None
        self._ready = False

        self.setWindowTitle(tr_text("fxdialog.title"))
        self.resize(660, 560)

        self._build_ui()
        self._configure_frame_range()
        self.load_entry(entry, frame)

        if self.frames:
            self.preview.set_frame(self._frame_pixmap(self.frame_spin.value()))

    # ==================================
    # 帧范围 / 帧图
    # ==================================

    def _frame_count(self):
        return len(self.frames)

    def _configure_frame_range(self):
        """帧号不能超过动画实际帧数；没有帧信息时退回宽范围。"""
        count = self._frame_count()

        if count > 0:
            self.frame_spin.setRange(0, count - 1)
            self.frame_range_label.setText(
                tr_text("fxdialog.frame_of", count=count)
            )
        else:
            self.frame_spin.setRange(
                0,
                animation_extras.MAX_FRAME,
            )
            self.frame_range_label.setText("")

    def _frame_pixmap(self, frame):
        if not self.frames:
            return None

        return self.frames[
            max(0, min(int(frame), len(self.frames) - 1))
        ]

    def _on_frame_changed(self, value):
        pixmap = self._frame_pixmap(value)

        if pixmap is not None:
            self.preview.set_frame(pixmap)

        self._refresh()

    # ==================================
    # UI
    # ==================================

    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(14)

        self.preview = EffectPreview()
        self.preview.positionChanged.connect(self._on_preview_position)
        outer.addWidget(self.preview, 1)

        right = QVBoxLayout()
        right.setSpacing(10)

        self.hint = QLabel(tr_text("fxdialog.hint"))
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )
        right.addWidget(self.hint)

        form = QFormLayout()
        form.setSpacing(9)

        self.frame_spin = QSpinBox()
        self.frame_spin.setRange(0, animation_extras.MAX_FRAME)
        self.frame_spin.valueChanged.connect(self._on_frame_changed)

        self.frame_range_label = QLabel("")
        self.frame_range_label.setStyleSheet(
            f"color: {theme.colors()['muted']}; background: transparent;"
        )

        frame_row = QHBoxLayout()
        frame_row.setSpacing(8)
        frame_row.addWidget(self.frame_spin, 1)
        frame_row.addWidget(self.frame_range_label)
        form.addRow(tr_text("anim.frame"), frame_row)

        self.type_combo = QComboBox()

        for effect_id in effects.effect_ids():
            self.type_combo.addItem(
                tr_text(effects.label_key(effect_id)),
                effect_id,
            )

        self.type_combo.currentIndexChanged.connect(
            self._on_type_changed
        )
        form.addRow(tr_text("fxdialog.type"), self.type_combo)

        self.shape_combo = QComboBox()
        self.shape_combo.currentIndexChanged.connect(self._refresh)

        self.custom_shape_button = QPushButton(
            tr_text("fxdialog.custom_shape")
        )
        self.custom_shape_button.clicked.connect(self.open_shape_editor)

        shape_row = QHBoxLayout()
        shape_row.setSpacing(6)
        shape_row.addWidget(self.shape_combo, 1)
        shape_row.addWidget(self.custom_shape_button)

        form.addRow(tr_text("fxdialog.shape"), shape_row)

        self._populate_shapes()

        right.addLayout(form)

        color_row = QHBoxLayout()

        self.color_button = QPushButton(tr_text("fxdialog.color"))
        self.color_button.clicked.connect(self.pick_color)
        color_row.addWidget(self.color_button)

        self.follow_check = QCheckBox(tr_text("fxdialog.follow_theme"))
        self.follow_check.toggled.connect(self._on_follow_toggled)
        color_row.addWidget(self.follow_check)
        color_row.addStretch(1)

        right.addLayout(color_row)

        values = QFormLayout()
        values.setSpacing(9)

        self.count_spin = self._spin(1, 64, 1, 0, "fxdialog.count")
        values.addRow(tr_text("fxdialog.count"), self.count_spin)

        self.scale_spin = self._spin(0.2, 3.0, 0.1, 1, "fxdialog.scale")
        values.addRow(tr_text("fxdialog.scale"), self.scale_spin)

        self.spread_spin = self._spin(0.1, 4.0, 0.1, 1, "fxdialog.spread")
        values.addRow(tr_text("fxdialog.spread"), self.spread_spin)

        self.lifetime_spin = self._spin(
            0.15,
            5.0,
            0.05,
            2,
            "fxdialog.lifetime",
        )
        values.addRow(tr_text("fxdialog.lifetime"), self.lifetime_spin)

        self.gravity_spin = self._spin(
            -4.0,
            4.0,
            0.1,
            1,
            "fxdialog.gravity",
        )
        values.addRow(tr_text("fxdialog.gravity"), self.gravity_spin)

        self.spin_spin = self._spin(
            -720.0,
            720.0,
            15.0,
            0,
            "fxdialog.spin",
        )
        values.addRow(tr_text("fxdialog.spin"), self.spin_spin)

        right.addLayout(values)

        position_row = QHBoxLayout()

        self.x_spin = self._spin(0.0, 1.0, 0.01, 2, "fxdialog.x")
        self.y_spin = self._spin(0.0, 1.0, 0.01, 2, "fxdialog.y")
        self.x_spin.valueChanged.connect(self._on_spin_position)
        self.y_spin.valueChanged.connect(self._on_spin_position)

        position_row.addWidget(QLabel(tr_text("fxdialog.x")))
        position_row.addWidget(self.x_spin)
        position_row.addWidget(QLabel(tr_text("fxdialog.y")))
        position_row.addWidget(self.y_spin)
        position_row.addStretch(1)

        right.addLayout(position_row)

        replay_row = QHBoxLayout()

        self.replay_button = QPushButton(tr_text("fxdialog.replay"))
        self.replay_button.clicked.connect(self.replay)
        replay_row.addWidget(self.replay_button)
        replay_row.addStretch(1)
        right.addLayout(replay_row)

        right.addStretch(1)

        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)

        ok_button = box.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText(tr_text("common.ok"))
            ok_button.setProperty("role", "primary")

        cancel_button = box.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_button is not None:
            cancel_button.setText(tr_text("common.cancel"))

        right.addWidget(box)

        outer.addLayout(right, 1)

    def _spin(self, minimum, maximum, step, decimals, _key):
        if decimals:
            spin = QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setSingleStep(step)
        else:
            spin = QSpinBox()
            spin.setSingleStep(max(1, int(step)))

        spin.setRange(minimum, maximum)
        spin.valueChanged.connect(self._refresh)

        return spin

    # ==================================
    # 数据
    # ==================================

    def load_entry(self, entry, frame=None):
        spec = effects.resolve_spec(entry or {})
        count = self._frame_count()

        start = frame if frame is not None else 0

        if count > 0:
            start = max(0, min(int(start), count - 1))

        self.frame_spin.setValue(int(start))

        index = self.type_combo.findData(spec.get("type"))

        if index >= 0:
            self.type_combo.setCurrentIndex(index)

        self._populate_shapes(select=spec.get("shape"))

        self.count_spin.setValue(int(spec.get("count", 12)))
        self.scale_spin.setValue(float(spec.get("scale", 1.0)))
        self.spread_spin.setValue(float(spec.get("spread", 1.0)))
        self.lifetime_spin.setValue(float(spec.get("lifetime", 0.8)))
        self.gravity_spin.setValue(float(spec.get("gravity", 0.0)))
        self.spin_spin.setValue(float(spec.get("spin", 0.0)))

        self._theme_color = spec.get("color") is None
        self.follow_check.setChecked(self._theme_color)

        self.x_spin.setValue(float(spec.get("x", 0.5)))
        self.y_spin.setValue(float(spec.get("y", 0.5)))

        self._update_color_button()
        self._ready = True
        self._refresh()

    def collect(self):
        effect_id = self.type_combo.currentData() or "burst"
        shape = self.shape_combo.currentData() or "star"

        entry = {
            "frame": int(self.frame_spin.value()),
            "type": effect_id,
            "shape": shape,
            "x": round(float(self.x_spin.value()), 3),
            "y": round(float(self.y_spin.value()), 3),
            "count": int(self.count_spin.value()),
            "scale": round(float(self.scale_spin.value()), 2),
            "spread": round(float(self.spread_spin.value()), 2),
            "lifetime": round(float(self.lifetime_spin.value()), 2),
            "gravity": round(float(self.gravity_spin.value()), 2),
            "spin": round(float(self.spin_spin.value()), 1),
        }

        if not self._theme_color:
            color = self._color or theme.current_accent()
            entry["color"] = [
                int(color[0]),
                int(color[1]),
                int(color[2]),
            ]

        return entry

    # ==================================
    # 交互
    # ==================================

    def _refresh(self, *_args):
        if not getattr(self, "_ready", False):
            return

        spec = self.collect()
        self.preview.set_spec(spec)

    def _on_type_changed(self, *_args):
        self._refresh()

    def _populate_shapes(self, select=None):
        current = select or self.shape_combo.currentData()

        self.shape_combo.blockSignals(True)
        self.shape_combo.clear()

        for shape in effects.shape_ids():
            self.shape_combo.addItem(
                effects.shape_label(shape),
                shape,
            )

        if current:
            index = self.shape_combo.findData(current)

            if index < 0:
                self.shape_combo.addItem(
                    tr_text(
                        "fxdialog.shape_missing",
                        id=current,
                    ),
                    current,
                )
                index = self.shape_combo.count() - 1

            self.shape_combo.setCurrentIndex(index)

        self.shape_combo.blockSignals(False)

    def open_shape_editor(self):
        """打开自定义形状窗口；关掉后刷新下拉框。"""
        from menu.shape_editor import ShapeEditorDialog

        dialog = ShapeEditorDialog(self)
        dialog.exec()
        dialog.deleteLater()

        self._populate_shapes(select=self.shape_combo.currentData())
        self._refresh()

    def _on_preview_position(self, x, y):
        self.x_spin.blockSignals(True)
        self.y_spin.blockSignals(True)
        self.x_spin.setValue(round(float(x), 2))
        self.y_spin.setValue(round(float(y), 2))
        self.x_spin.blockSignals(False)
        self.y_spin.blockSignals(False)
        self._refresh()

    def _on_spin_position(self, *_args):
        self.preview.set_position(
            self.x_spin.value(),
            self.y_spin.value(),
        )
        self._refresh()

    def _on_follow_toggled(self, checked):
        self._theme_color = bool(checked)
        self._update_color_button()
        self._refresh()

    def _update_color_button(self):
        if self._theme_color:
            self.color_button.setText(tr_text("fxdialog.color_theme"))
            self.color_button.setStyleSheet("")
            return

        color = self._color or theme.current_accent()
        self.color_button.setText(
            tr_text(
                "fxdialog.color_value",
                rgb=f"{color[0]}, {color[1]}, {color[2]}",
            )
        )
        self.color_button.setStyleSheet(
            "QPushButton {"
            f" border: 1px solid rgb({color[0]}, {color[1]}, {color[2]});"
            "}"
        )

    def pick_color(self):
        start = self._color or theme.current_accent()
        color = QColorDialog.getColor(
            QColor(int(start[0]), int(start[1]), int(start[2])),
            self,
            tr_text("fxdialog.color"),
        )

        if not color.isValid():
            return

        self._color = (color.red(), color.green(), color.blue())
        self.follow_check.setChecked(False)
        self._theme_color = False
        self._update_color_button()
        self._refresh()

    def replay(self):
        pixmap = self._frame_pixmap(self.frame_spin.value())

        if pixmap is not None:
            self.preview.set_frame(pixmap)

        self._refresh()
        self.preview.replay()

    # ==================================
    # 关闭
    # ==================================

    def accept(self):
        self.preview.stop()
        super().accept()

    def reject(self):
        self.preview.stop()
        super().reject()

    def closeEvent(self, event):
        self.preview.stop()
        super().closeEvent(event)


def tr_text(key, **kwargs):
    from config.i18n import tr

    return tr(key, **kwargs)


def edit_effect(
    parent,
    entry=None,
    frame=None,
    pixmap=None,
    frames=None,
):
    """打开编辑器；确定返回清洗后的条目，取消返回 None。"""
    dialog = EffectDialog(parent, entry, frame, pixmap, frames)
    result = None

    if dialog.exec() == EffectDialog.DialogCode.Accepted:
        result = animation_extras.normalize_effect_entry(
            dialog.collect()
        )

    dialog.deleteLater()
    return result
