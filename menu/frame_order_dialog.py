from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QAbstractItemView,
)

from menu.frame_preview import FramePreviewPlayer
from config.i18n import tr
from ui import theme
from ui.stripes import StripeDialog


class FrameOrderDialog(StripeDialog):
    """在写入 PNG 之前，对每个输出动画的帧顺序做自定义排序。"""

    def __init__(self, parent, plans, crop_cell):
        super().__init__(parent)

        self.plans = plans
        self.crop_cell = crop_cell
        self.orders = {
            plan["name"]: list(plan["cells"])
            for plan in plans
        }
        self.current_name = None

        self.setWindowTitle(tr("order.title"))
        self.resize(760, 620)

        outer = QVBoxLayout(self)

        hint = QLabel(tr("order.hint"))
        hint.setWordWrap(True)
        outer.addWidget(hint)

        self.output_combo = QComboBox()
        for plan in plans:
            self.output_combo.addItem(plan["name"], plan["name"])
        self.output_combo.currentIndexChanged.connect(
            self._on_output_changed
        )
        outer.addWidget(self.output_combo)

        self.list = QListWidget()
        self.list.setIconSize(QPixmap(64, 64).size())
        self.list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
        )
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.list.model().rowsMoved.connect(
            lambda *args: self._refresh_preview()
        )

        body = QHBoxLayout()
        body.addWidget(self.list, 1)

        preview_box = QVBoxLayout()
        preview_box.addWidget(QLabel(tr("order.live_preview")))

        self.preview_label = QLabel()
        self.preview_label.setFixedSize(190, 190)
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

        body.addLayout(preview_box)

        outer.addLayout(body, 1)

        self.preview_player = FramePreviewPlayer(
            self.preview_label,
            interval=140,
            parent=self,
        )

        buttons = QHBoxLayout()
        self.up_button = QPushButton(tr("order.move_up"))
        self.up_button.clicked.connect(lambda: self.move_selected(-1))
        self.down_button = QPushButton(tr("order.move_down"))
        self.down_button.clicked.connect(lambda: self.move_selected(1))
        buttons.addWidget(self.up_button)
        buttons.addWidget(self.down_button)
        buttons.addStretch(1)
        outer.addLayout(buttons)

        dialog_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        dialog_buttons.accepted.connect(self.accept)
        dialog_buttons.rejected.connect(self.reject)

        ok_button = dialog_buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )
        if ok_button is not None:
            ok_button.setText(tr("common.ok"))

        cancel_button = dialog_buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if cancel_button is not None:
            cancel_button.setText(tr("common.cancel"))

        outer.addWidget(dialog_buttons)

        self._load_output(0)

    # ==================================================
    # 输出切换
    # ==================================================

    def _on_output_changed(self, index):
        self._save_current()
        self._load_output(index)

    def _load_output(self, index):
        if index < 0 or index >= len(self.plans):
            return

        self.current_name = self.plans[index]["name"]
        cells = self.orders.get(self.current_name, [])

        self.list.clear()

        for cell in cells:
            row, column = cell
            item = QListWidgetItem(
                tr("order.cell", row=row, column=column)
            )
            item.setData(Qt.ItemDataRole.UserRole, (row, column))

            try:
                pixmap = self.crop_cell((row, column))
            except Exception:
                pixmap = None

            if pixmap is not None and not pixmap.isNull():
                item.setIcon(
                    QIcon(
                        pixmap.scaled(
                            64,
                            64,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
                )

            self.list.addItem(item)

        self._refresh_preview()

    def _save_current(self):
        if self.current_name is None:
            return

        cells = []

        for index in range(self.list.count()):
            item = self.list.item(index)
            cell = item.data(Qt.ItemDataRole.UserRole)
            if cell is not None:
                cells.append(tuple(cell))

        self.orders[self.current_name] = cells

    # ==================================================
    # 排序
    # ==================================================

    def move_selected(self, offset):
        row = self.list.currentRow()
        if row < 0:
            return

        target = row + offset
        if target < 0 or target >= self.list.count():
            return

        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._refresh_preview()

    # ==================================================
    # 预览
    # ==================================================

    def _preview_pixmap(self, index):
        if index < 0 or index >= self.list.count():
            return None

        cell = self.list.item(index).data(
            Qt.ItemDataRole.UserRole
        )

        if cell is None:
            return None

        try:
            return self.crop_cell(tuple(cell))
        except Exception:
            return None

    def _refresh_preview(self):
        count = self.list.count()

        if count <= 0:
            self.preview_player.stop()
            self.preview_info.setText("")
            return

        self.preview_info.setText(tr("order.frames", count=count))
        self.preview_player.play(self._preview_pixmap, count)

    def hideEvent(self, event):
        self.preview_player.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.preview_player.stop()
        super().closeEvent(event)

    # ==================================================
    # 结果
    # ==================================================

    def ordered_plans(self):
        self._save_current()

        result = []

        for plan in self.plans:
            copied = dict(plan)
            copied["cells"] = list(
                self.orders.get(plan["name"], plan["cells"])
            )
            result.append(copied)

        return result

    def accept(self):
        self._save_current()
        super().accept()
