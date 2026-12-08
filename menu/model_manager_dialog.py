"""模型管理窗口：启用/禁用、删除、恢复内置模型。"""

import os
import shutil

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from config.i18n import tr
from config.model_state import ModelState
from core import migration, paths
from ui import icons, theme
from ui.stripes import StripeDialog


class ModelManagerDialog(StripeDialog):
    """列出所有模型（含被禁用的），可以禁用、删除或恢复内置模型。"""

    def __init__(self, pet, action_config):
        super().__init__(pet)

        self.pet = pet
        self.action_config = action_config
        self.model_controller = getattr(pet, "model_controller", None)
        self.state = ModelState()

        self.rows = []

        self.setWindowTitle(tr("models.title"))
        self.resize(760, 500)

        outer = QVBoxLayout(self)

        hint = QLabel(tr("models.hint"))
        hint.setWordWrap(True)
        outer.addWidget(hint)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            [
                tr("models.name"),
                tr("models.id"),
                tr("models.source"),
                tr("models.status"),
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        outer.addWidget(self.table, 1)

        buttons = QHBoxLayout()

        self.toggle_button = QPushButton(tr("models.disable"))
        self.toggle_button.setIcon(icons.icon("play"))
        self.toggle_button.clicked.connect(self.toggle_selected)

        self.delete_button = QPushButton(tr("models.delete"))
        self.delete_button.setIcon(
            icons.icon("trash", theme.colors()["danger"])
        )
        self.delete_button.setProperty("role", "danger")
        self.delete_button.clicked.connect(self.delete_selected)

        self.restore_button = QPushButton(tr("models.restore"))
        self.restore_button.setIcon(icons.icon("refresh"))
        self.restore_button.clicked.connect(self.restore_builtins)

        buttons.addWidget(self.toggle_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.restore_button)
        buttons.addStretch(1) 

        self.new_button = QPushButton(tr("models.new"))
        self.new_button.setIcon(icons.icon("plus"))
        self.new_button.clicked.connect(self.new_model)
        buttons.addWidget(self.new_button)

        outer.addLayout(buttons)

        # 导出 / 导入放在同一个窗口里，主菜单就不用重复放两条。
        package_buttons = QHBoxLayout()

        self.export_button = QPushButton(tr("models.export"))
        self.export_button.setIcon(icons.icon("upload"))
        self.export_button.clicked.connect(self.export_selected)

        self.import_button = QPushButton(tr("models.import"))
        self.import_button.setIcon(icons.icon("download"))
        self.import_button.clicked.connect(self.import_package)

        package_buttons.addWidget(self.export_button)
        package_buttons.addWidget(self.import_button)
        package_buttons.addStretch(1)

        close_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )
        close_buttons.rejected.connect(self.reject)
        close_buttons.accepted.connect(self.accept)

        close_button = close_buttons.button(
            QDialogButtonBox.StandardButton.Close
        )
        if close_button is not None:
            close_button.setText(tr("common.close"))

        package_buttons.addWidget(close_buttons)

        outer.addLayout(package_buttons)

        self.refresh()

    # ==================================
    # 列表
    # ==================================

    def _current_id(self):
        info = getattr(self.pet, "model_info", None)
        return str(info.id) if info is not None else ""

    def refresh(self):
        # 记住当前选中的模型，重建表格后恢复选择。
        previous = self.selected_row()
        previous_id = str(previous["info"].id) if previous else ""

        infos = []

        if self.model_controller is not None:
            try:
                infos = self.model_controller.get_all_model_infos()
            except Exception:
                infos = []

        infos = sorted(
            infos,
            key=lambda info: str(getattr(info, "name", "")).casefold(),
        )

        current_id = self._current_id().casefold()

        self.rows = []
        self.table.setRowCount(0)

        restore_row = -1

        for info in infos:
            folder = os.path.basename(str(getattr(info, "path", "")))
            builtin = os.path.isdir(
                os.path.join(str(paths.PROGRAM_MODELS_DIR), folder)
            )
            disabled = self.state.is_disabled(info.id)
            is_current = (
                bool(current_id)
                and str(info.id).casefold() == current_id
            )

            if is_current:
                status = tr("models.status_current")
            elif disabled:
                status = tr("models.status_disabled")
            else:
                status = tr("models.status_enabled")

            row = self.table.rowCount()
            self.table.insertRow(row)

            values = (
                str(getattr(info, "name", info.id)),
                str(info.id),
                tr(
                    "models.source_builtin"
                    if builtin
                    else "models.source_custom"
                ),
                status,
            )

            for column, value in enumerate(values):
                item = QTableWidgetItem(value)

                if column == 1:
                    item.setData(
                        Qt.ItemDataRole.UserRole,
                        str(info.id),
                    )

                self.table.setItem(row, column, item)

            self.rows.append(
                {
                    "info": info,
                    "builtin": builtin,
                    "disabled": disabled,
                    "current": is_current,
                }
            )

            if (
                previous_id
                and str(info.id).casefold() == previous_id.casefold()
            ):
                restore_row = row

        if restore_row >= 0:
            self.table.setCurrentCell(restore_row, 0)
        elif self.table.rowCount():
            self.table.clearSelection()

        self._update_buttons()

    def selected_row(self):
        row = self.table.currentRow()

        if row < 0 or row >= len(self.rows):
            return None

        return self.rows[row]

    def _update_buttons(self):
        entry = self.selected_row()

        if entry is None:
            self.toggle_button.setEnabled(False)
            self.delete_button.setEnabled(False)
            self.toggle_button.setText(tr("models.disable"))
            self.export_button.setEnabled(False)
            return

        self.toggle_button.setEnabled(True)
        self.delete_button.setEnabled(True)
        self.export_button.setEnabled(True)

        self.toggle_button.setText(
            tr("models.enable")
            if entry["disabled"]
            else tr("models.disable")
        )

    # ==================================
    # 操作
    # ==================================

    def _rescan(self):
        if self.model_controller is None:
            return

        try:
            self.model_controller.rescan()
        except Exception as exc:
            print("Failed to rescan models:", type(exc).__name__, exc)

    def toggle_selected(self):
        entry = self.selected_row()

        if entry is None:
            return

        info = entry["info"]

        if entry["current"]:
            QMessageBox.information(
                self,
                tr("models.title"),
                tr("models.current_blocked"),
            )
            return

        if not entry["disabled"] and self._enabled_count() <= 1:
            QMessageBox.information(
                self,
                tr("models.title"),
                tr("models.last_blocked"),
            )
            return

        if not self.state.set_disabled(
            info.id,
            not entry["disabled"],
        ):
            QMessageBox.warning(
                self,
                tr("models.title"),
                tr("models.save_failed"),
            )
            return

        self._rescan()
        self.refresh()

    def delete_selected(self):
        entry = self.selected_row()

        if entry is None:
            return

        info = entry["info"]

        if entry["current"]:
            QMessageBox.information(
                self,
                tr("models.title"),
                tr("models.current_blocked"),
            )
            return

        if self._enabled_count(ignore=info.id) <= 0:
            QMessageBox.information(
                self,
                tr("models.title"),
                tr("models.last_blocked"),
            )
            return

        answer = QMessageBox.question(
            self,
            tr("models.title"),
            tr(
                "models.delete_confirm",
                name=str(getattr(info, "name", info.id)),
                path=str(getattr(info, "path", "")),
            ),
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            shutil.rmtree(str(info.path))
        except OSError as exc:
            QMessageBox.warning(
                self,
                tr("models.title"),
                tr("models.delete_failed", error=exc),
            )
            return

        self.state.mark_deleted(info.id)

        if self.action_config is not None:
            try:
                self.action_config.remove_model(info.id)
            except Exception as exc:
                print("Failed to remove model config:", exc)

        self._rescan()
        self.refresh()

    def restore_builtins(self):
        answer = QMessageBox.question(
            self,
            tr("models.title"),
            tr("models.restore_confirm"),
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self.state.restore_builtins()

        try:
            migration.ensure_user_data()
        except Exception as exc:
            print("Failed to restore built-in models:", exc)

        self._rescan()
        self.refresh()

    def _enabled_count(self, ignore=None):
        count = 0
        ignored = str(ignore or "").casefold()

        for entry in self.rows:
            info = entry["info"]

            if ignored and str(info.id).casefold() == ignored:
                continue

            if not entry["disabled"]:
                count += 1

        return count

    # ==================================
    # 导入 / 导出
    # ==================================

    def export_selected(self):
        entry = self.selected_row()

        if entry is None:
            QMessageBox.information(
                self,
                tr("models.title"),
                tr("models.no_selection"),
            )
            return None

        controller = getattr(self.pet, "menu_controller", None)

        if controller is None:
            return None

        return controller.export_model(entry["info"])

    def import_package(self):
        controller = getattr(self.pet, "menu_controller", None)

        if controller is None:
            return None

        model_id = controller.import_model_package()

        if model_id:
            self._rescan()
            self.refresh()

        return model_id

    # ==================================
    # 新建模型
    # ==================================

    def new_model(self):
        from menu.model_wizard import ModelWizardDialog

        dialog = ModelWizardDialog(self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        model_id = dialog.model_id
        dialog.deleteLater()

        if not accepted or not model_id:
            return None

        self.state.restore(model_id)
        self._rescan()
        self.refresh()

        for row, entry in enumerate(self.rows):
            if str(entry["info"].id).casefold() == model_id.casefold():
                self.table.setCurrentCell(row, 0)
                break

        controller = getattr(self.pet, "menu_controller", None)

        if controller is not None:
            answer = QMessageBox.question(
                self,
                tr("models.title"),
                tr("models.switch_new", id=model_id),
            )

            if answer == QMessageBox.StandardButton.Yes:
                controller.switch_model(model_id)

        return model_id
