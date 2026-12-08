"""卸载数据确认窗口。"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from config.i18n import tr
from core import uninstall
from ui import theme
from ui.stripes import StripeDialog


class UninstallDialog(StripeDialog):
    """列出要删除的路径，确认后返回 Accepted。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle(tr("uninstall.title"))
        self.resize(620, 430)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(10)

        title = QLabel(tr("uninstall.title"))
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        outer.addWidget(title)

        warning = QLabel(tr("uninstall.warning"))
        warning.setWordWrap(True)
        warning.setStyleSheet(
            f"color: {theme.colors()['danger']};"
            " background: transparent;"
        )
        outer.addWidget(warning)

        outer.addWidget(QLabel(tr("uninstall.list_title")))

        self.paths = uninstall.data_targets()

        paths_label = QLabel(
            "\n".join(f"• {path}" for path in self.paths)
            or tr("uninstall.nothing")
        )
        paths_label.setWordWrap(True)
        paths_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        paths_label.setStyleSheet(
            f"color: {theme.colors()['muted']};"
            " background: transparent;"
        )
        outer.addWidget(paths_label)

        autostart_label = QLabel(tr("uninstall.autostart_note"))
        autostart_label.setWordWrap(True)
        autostart_label.setStyleSheet(
            f"color: {theme.colors()['muted']};"
            " background: transparent;"
        )
        outer.addWidget(autostart_label)

        outer.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)

        self.cancel_button = QPushButton(tr("common.cancel"))
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)

        self.delete_button = QPushButton(tr("uninstall.confirm"))
        self.delete_button.setProperty("role", "danger")
        self.delete_button.setEnabled(bool(self.paths))
        self.delete_button.clicked.connect(self.accept)
        buttons.addWidget(self.delete_button)

        outer.addLayout(buttons)

    def accept(self):
        if not self.paths:
            self.reject()
            return

        super().accept()
