from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from config.i18n import tr
from ui.stripes import StripeDialog


class ActionDialog(StripeDialog):
    """搜索、添加或移除右键菜单里的动作。"""

    def __init__(
        self,
        parent,
        actions,
        current_menu,
        on_accept,
    ):
        super().__init__(parent)

        self.actions = dict(actions)
        self.current_menu = list(current_menu)
        self.on_accept = on_accept
        self.items = {}

        self.setWindowTitle(tr("actions.title"))
        self.resize(420, 520)

        layout = QVBoxLayout(self)

        hint = QLabel(tr("actions.hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("actions.search"))
        self.search.textChanged.connect(self.filter_items)
        layout.addWidget(self.search)

        self.list = QListWidget()
        layout.addWidget(self.list)

        for action_id, label in self.actions.items():
            text = label if label == action_id else f"{label}  ({action_id})"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, action_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)

            if action_id == "click":
                item.setFlags(
                    item.flags() & ~Qt.ItemFlag.ItemIsEnabled
                )
                item.setCheckState(Qt.CheckState.Checked)
            else:
                checked = action_id in self.current_menu
                item.setCheckState(
                    Qt.CheckState.Checked
                    if checked
                    else Qt.CheckState.Unchecked
                )

            self.list.addItem(item)
            self.items[action_id] = item

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText(tr("common.ok"))

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        if cancel_button is not None:
            cancel_button.setText(tr("common.cancel"))

        layout.addWidget(buttons)

    # ==================================
    # 搜索过滤
    # ==================================

    def filter_items(self, text):
        query = str(text or "").strip().casefold()

        for item in self.items.values():
            haystack = item.text().casefold()
            item.setHidden(bool(query) and query not in haystack)

    # ==================================
    # 结果
    # ==================================

    def selected_actions(self):
        checked = {
            action_id
            for action_id, item in self.items.items()
            if item.checkState() == Qt.CheckState.Checked
        }

        result = [
            action_id
            for action_id in self.current_menu
            if action_id in checked
        ]

        for action_id in self.actions:
            if action_id in checked and action_id not in result:
                result.append(action_id)

        return ["click"] + [
            action_id for action_id in result if action_id != "click"
        ]

    def accept(self):
        if callable(self.on_accept):
            try:
                self.on_accept(self.selected_actions())
            except Exception as exc:
                print(
                    "Failed to save action menu:",
                    type(exc).__name__,
                    exc,
                )

        super().accept()
