from io import BytesIO

from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
)

from config import sprite_sheet
from config.i18n import tr
from menu.frame_order_dialog import FrameOrderDialog
from menu.frame_preview import FramePreviewPlayer
from menu.sprite_sheet_modes import MODES, SheetContext
from ui import theme
from ui.stripes import StripeDialog


class SpriteSheetDialog(StripeDialog):
    """选择切帧模式、配置参数，并可自定义每个输出动画的帧顺序。"""

    def __init__(
        self,
        parent,
        source,
        current_animation_id="",
        existing_names=None,
    ):
        super().__init__(parent)

        self.source = source

        try:
            with Image.open(source) as image:
                self.image = image.convert("RGBA")
                self.sheet_width, self.sheet_height = self.image.size
        except Exception:
            raise ValueError(tr("sprite.read_failed", path=source))

        self.context = SheetContext(
            sheet_width=self.sheet_width,
            sheet_height=self.sheet_height,
            current_animation_id=str(current_animation_id or ""),
            existing_names=set(existing_names or set()),
        )

        self.mode_widgets = []
        self._plans = None

        self.setWindowTitle(tr("sprite.title"))
        self.resize(820, 680)

        outer = QVBoxLayout(self)

        path_label = QLabel(source)
        path_label.setWordWrap(True)
        outer.addWidget(path_label)

        size_label = QLabel(
            tr(
                "sprite.size",
                width=self.sheet_width,
                height=self.sheet_height,
            )
        )
        outer.addWidget(size_label)

        self.mode_combo = QComboBox()
        for mode in MODES:
            self.mode_combo.addItem(mode.label, mode.id)
        self.mode_combo.currentIndexChanged.connect(
            self._on_mode_changed
        )
        outer.addWidget(self.mode_combo)

        self.mode_description = QLabel("")
        self.mode_description.setWordWrap(True)
        outer.addWidget(self.mode_description)

        body = QHBoxLayout()

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)

        preview_box = QVBoxLayout()
        preview_box.addWidget(QLabel(tr("sprite.live_preview")))
        self.preview_label = QLabel()
        self.preview_label.setFixedSize(280, 280)
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet(
            "border: 1px solid "
            f"{theme.colors()['border']};"
            " border-radius: 10px;"
            f" background: {theme.colors()['surface_alt']};"
        )
        preview_box.addWidget(self.preview_label)

        self.preview_info = QLabel("")
        self.preview_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_info.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )
        preview_box.addWidget(self.preview_info)

        preview_box.addStretch(1)
        body.addLayout(preview_box, 1)

        self.preview_player = FramePreviewPlayer(
            self.preview_label,
            interval=120,
            parent=self,
        )

        outer.addLayout(body, 1)

        self.custom_order_check = QCheckBox(
            tr("sprite.custom_order")
        )
        outer.addWidget(self.custom_order_check)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(
            f"color: {theme.colors()['danger']};"
        )
        outer.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        ok_button = buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )
        if ok_button is not None:
            ok_button.setText(tr("common.ok"))

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if cancel_button is not None:
            cancel_button.setText(tr("common.cancel"))

        outer.addWidget(buttons)

        for mode in MODES:
            widget = mode.create_widget(
                self.context,
                self.update_preview,
            )
            self.mode_widgets.append(widget)
            self.stack.addWidget(widget)

        for widget in self.mode_widgets:
            widget.auto_button.click()

        self._on_mode_changed(0)

    # ==================================================
    # 当前模式
    # ==================================================

    def current_mode(self):
        index = self.mode_combo.currentIndex()
        if index < 0 or index >= len(MODES):
            return MODES[0]
        return MODES[index]

    def current_widget(self):
        return self.stack.currentWidget()

    def _on_mode_changed(self, index):
        if index < 0:
            return

        self.stack.setCurrentIndex(index)
        mode = MODES[index]
        self.mode_description.setText(mode.description)
        self.update_preview()

    # ==================================================
    # 校验与计划
    # ==================================================

    def validate(self):
        mode = self.current_mode()
        widget = self.current_widget()

        error = mode.validate(widget, self.context)

        if error:
            return error

        outputs = mode.outputs(widget, self.context)

        if not outputs:
            return "This mode produced no output animations."

        for output in outputs:
            if not output.cells:
                return f"Animation {output.name!r} has no frames."

        return None

    def build_plans(self):
        mode = self.current_mode()
        widget = self.current_widget()

        frame_params = {
            "frame_width": widget.frame_width_spin.value(),
            "frame_height": widget.frame_height_spin.value(),
            "margin": widget.margin_spin.value(),
            "spacing": widget.spacing_spin.value(),
        }

        outputs = mode.outputs(widget, self.context)

        return {
            "mode": mode.id,
            "frame_width": frame_params["frame_width"],
            "frame_height": frame_params["frame_height"],
            "margin": frame_params["margin"],
            "spacing": frame_params["spacing"],
            "outputs": [
                {
                    "name": output.name,
                    "cells": list(output.cells),
                    "direction": output.direction,
                }
                for output in outputs
            ],
        }

    # ==================================================
    # 预览
    # ==================================================

    def _crop_pixmap(self, cell, plans=None):
        if plans is None:
            plans = self.build_plans()

        row, column = cell

        frame = sprite_sheet.crop_cell(
            self.image,
            row,
            column,
            plans["frame_width"],
            plans["frame_height"],
            margin=plans["margin"],
            spacing=plans["spacing"],
        )

        buffer = BytesIO()
        frame.save(buffer, "PNG")
        qimage = QImage.fromData(buffer.getvalue())

        return QPixmap.fromImage(qimage)

    def update_preview(self, *_args):
        error = self.validate()

        if error:
            self.preview_player.stop()
            self.preview_info.setText("")
            self.error_label.setText(error)
            self.preview_label.setText(tr("sprite.invalid_grid"))
            return

        self.error_label.setText("")

        plans = self.build_plans()
        first_output = plans["outputs"][0]
        cells = list(first_output["cells"])

        if not cells:
            self.preview_player.stop()
            self.preview_info.setText("")
            self.preview_label.setText(tr("sprite.no_frames"))
            return

        try:
            self._crop_pixmap(cells[0], plans)
        except Exception:
            self.preview_player.stop()
            self.preview_info.setText("")
            self.preview_label.setText(tr("sprite.preview_failed"))
            return

        self.preview_info.setText(
            tr(
                "sprite.preview_info",
                count=len(cells),
                name=first_output["name"],
                interval=self.preview_player.interval,
            )
        )

        self.preview_player.play(
            lambda index: self._crop_pixmap(cells[index], plans),
            len(cells),
        )

    # ==================================================
    # 停止预览
    # ==================================================

    def hideEvent(self, event):
        self.preview_player.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.preview_player.stop()
        super().closeEvent(event)

    # ==================================================
    # 确认
    # ==================================================

    def accept(self):
        error = self.validate()

        if error:
            QMessageBox.warning(
                self,
                tr("sprite.warning_title"),
                error,
            )
            return

        plans = self.build_plans()

        if self.custom_order_check.isChecked():
            dialog = FrameOrderDialog(
                self,
                plans["outputs"],
                lambda cell: self._crop_pixmap(cell, plans),
            )

            if dialog.exec() != QDialog.DialogCode.Accepted:
                return

            plans["outputs"] = dialog.ordered_plans()

        self._plans = plans
        super().accept()

    def slicing_plans(self):
        return self._plans

    # ==================================================
    # 兼容旧测试/调用
    # ==================================================

    def parameters(self):
        plans = self.build_plans()
        first = plans["outputs"][0] if plans["outputs"] else {}
        return {
            "mode": plans["mode"],
            "frame_width": plans["frame_width"],
            "frame_height": plans["frame_height"],
            "count": len(first.get("cells", [])),
            "columns": self.current_widget().columns_spin.value()
            if hasattr(self.current_widget(), "columns_spin")
            else 0,
            "rows": self.current_widget().rows_spin.value()
            if hasattr(self.current_widget(), "rows_spin")
            else 0,
        }
