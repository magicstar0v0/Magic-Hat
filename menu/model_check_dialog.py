"""模型校验结果窗口：把 model.json 与用户层的校验问题显示出来。"""

import html

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from menu import model_report
from config.i18n import tr
from ui import theme
from ui.stripes import StripeDialog


GROUPS = (
    (model_report.SOURCE_MODEL, "model_check.group_model"),
    (model_report.SOURCE_ANIMATION, "model_check.group_animation"),
    (model_report.SOURCE_ACTION, "model_check.group_action"),
    (model_report.SOURCE_BINDING, "model_check.group_binding"),
)

COLOR_ERROR = "#e57373"
COLOR_WARNING = "#ffb74d"


class ModelCheckDialog(StripeDialog):
    """列出当前模型的校验问题；没有问题时显示“全部通过”。"""

    def __init__(self, parent, model_name, issues):
        super().__init__(parent)

        self.model_name = str(model_name or "")
        self.issues = list(issues or [])

        self.setWindowTitle(tr("model_check.title"))
        self.resize(720, 520)

        outer = QVBoxLayout(self)

        title = QLabel(
            self.model_name or tr("model_check.current_model")
        )
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        outer.addWidget(title)

        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        outer.addWidget(self.summary_label)

        self.body = QTextBrowser()
        self.body.setOpenExternalLinks(False)
        outer.addWidget(self.body, 1)

        hint = QLabel(tr("model_check.hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )
        outer.addWidget(hint)

        buttons = QHBoxLayout()

        self.copy_button = QPushButton(tr("model_check.copy"))
        self.copy_button.clicked.connect(self.copy_report)
        buttons.addWidget(self.copy_button)

        buttons.addStretch(1)

        dialog_buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close
        )
        dialog_buttons.rejected.connect(self.reject)
        dialog_buttons.accepted.connect(self.accept)

        close_button = dialog_buttons.button(
            QDialogButtonBox.StandardButton.Close
        )
        if close_button is not None:
            close_button.setText(tr("model_check.close"))

        buttons.addWidget(dialog_buttons)

        outer.addLayout(buttons)

        self._fill()

    # ==================================================
    # 内容
    # ==================================================

    def _fill(self):
        errors, warnings = model_report.summarize(self.issues)
        total = errors + warnings

        if total == 0:
            self.summary_label.setText(tr("model_check.all_ok"))
            self.summary_label.setStyleSheet("color: #2e7d32;")
            self.body.setHtml(
                '<p style="color:#2e7d32;">'
                + html.escape(tr("model_check.no_issues"))
                + "</p>"
            )
            self.copy_button.setEnabled(False)
            return

        parts = []

        if errors:
            parts.append(tr("model_check.errors", count=errors))
        if warnings:
            parts.append(tr("model_check.warnings", count=warnings))

        self.summary_label.setText(
            tr("model_check.summary", parts=", ".join(parts))
        )
        self.summary_label.setStyleSheet(
            f"color: {COLOR_ERROR};" if errors else f"color: {COLOR_WARNING};"
        )

        blocks = []

        for source, title_key in GROUPS:
            group_issues = [
                issue
                for issue in self.issues
                if issue.get("source") == source
            ]

            if not group_issues:
                continue

            title = tr(title_key)

            lines = [f"<p><b>{html.escape(title)} "
                     f"({len(group_issues)})</b></p>", "<ul>"]

            for issue in group_issues:
                is_error = (
                    issue.get("level") == model_report.ISSUE_ERROR
                )
                color = COLOR_ERROR if is_error else COLOR_WARNING
                message = html.escape(str(issue.get("message", "")))
                lines.append(
                    f'<li><span style="color:{color};">●</span> '
                    f"{message}</li>"
                )

            lines.append("</ul>")
            blocks.append("".join(lines))

        self.body.setHtml("".join(blocks))

    # ==================================================
    # 复制
    # ==================================================

    def report_text(self):
        return model_report.format_report(
            self.model_name,
            self.issues,
        )

    def copy_report(self):
        clipboard = QApplication.clipboard()

        if clipboard is not None:
            clipboard.setText(self.report_text())


def open_model_check(pet, action_config=None, parent=None):
    """收集问题并打开窗口；返回窗口实例，方便测试和复用。"""
    issues = model_report.collect_issues(pet, action_config)

    model_info = getattr(pet, "model_info", None)
    model_name = ""

    if model_info is not None:
        model_name = f"{model_info.name} ({model_info.id})"

    dialog = ModelCheckDialog(parent or pet, model_name, issues)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    dialog.show()
    return dialog
