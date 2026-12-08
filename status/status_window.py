from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from config.config_loader import ConfigLoader
from config.i18n import tr
from ui import theme
from ui.stripes import StripeDialog


STAT_ROWS = (
    ("level", "status.level"),
    ("favor", "status.favor"),
    ("hunger", "status.hunger"),
    ("energy", "status.energy"),
)

BEHAVIOR_ROWS = (
    ("behavior", "status.behavior"),
    ("last_behavior", "status.last"),
    ("behavior_time", "status.time"),
)


class StatusWindow(StripeDialog):
    """桌宠状态窗：数值卡片式布局，不带图标。"""

    def __init__(self, status):
        super().__init__()

        self.status = status
        self.config = ConfigLoader.load_status_config()

        self.value_labels = {}
        self.value_rows = {}
        self.value_names = {}
        self.behavior_labels = {}
        self.behavior_rows = {}
        self.behavior_names = {}

        self.setWindowTitle(tr("status.title"))
        self.setMinimumWidth(300)
        self.setFixedWidth(320)

        outer = QVBoxLayout(self)
        outer.setSpacing(12)

        self.title_label = QLabel(tr("status.title"))
        self.title_label.setStyleSheet(
            "font-size: 18px; font-weight: 600;"
        )

        self.model_label = QLabel("")
        self.model_label.setStyleSheet(
            f"color: {theme.colors()['muted']};"
        )

        outer.addWidget(self.title_label)
        outer.addWidget(self.model_label)

        outer.addWidget(self._build_stats_card())
        outer.addWidget(self._build_behavior_card())
        outer.addStretch(1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    # ==================================
    # 卡片
    # ==================================

    def _row(self, name_label, value_label):
        inner = QHBoxLayout()
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(name_label)
        inner.addStretch(1)
        inner.addWidget(value_label)

        widget = QWidget()
        widget.setLayout(inner)

        return widget

    def _build_stats_card(self):
        card = QFrame()
        card.setObjectName("card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        for key, label_key in STAT_ROWS:
            name_label = QLabel(tr(label_key))
            name_label.setStyleSheet(
                f"color: {theme.colors()['muted']};"
            )

            value_label = QLabel("0")
            value_label.setStyleSheet("font-weight: 600;")
            value_label.setAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            row_widget = self._row(name_label, value_label)
            layout.addWidget(row_widget)

            self.value_labels[key] = value_label
            self.value_rows[key] = row_widget
            self.value_names[key] = name_label

        return card

    def _build_behavior_card(self):
        card = QFrame()
        card.setObjectName("card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        for key, label_key in BEHAVIOR_ROWS:
            name_label = QLabel(tr(label_key))
            name_label.setStyleSheet(
                f"color: {theme.colors()['muted']};"
            )

            value_label = QLabel("")
            value_label.setStyleSheet("font-weight: 600;")
            value_label.setAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            row_widget = self._row(name_label, value_label)
            layout.addWidget(row_widget)

            self.behavior_labels[key] = value_label
            self.behavior_rows[key] = row_widget
            self.behavior_names[key] = name_label

        return card

    # ==================================
    # 显示/隐藏时启停定时器
    # ==================================

    def showEvent(self, event):
        super().showEvent(event)

        if not self.timer.isActive():
            self.timer.start(500)

        self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event):
        self.timer.stop()
        super().closeEvent(event)

    # ==================================
    # 刷新
    # ==================================

    def _apply_labels(self):
        """语言切换后重新取词条。"""
        self.title_label.setText(tr("status.title"))
        self.setWindowTitle(tr("status.title"))

        for key, label_key in STAT_ROWS:
            name_label = self.value_names.get(key)

            if name_label is not None:
                name_label.setText(tr(label_key))

        for key, label_key in BEHAVIOR_ROWS:
            name_label = self.behavior_names.get(key)

            if name_label is not None:
                name_label.setText(tr(label_key))

    def refresh(self):
        self.status.update()

        data = self.status.get_all()
        show = self.config.get("show", {})

        self._apply_labels()

        model_info = getattr(self.status, "model_info", None)
        model_name = (
            str(getattr(model_info, "name", "") or "")
            if model_info is not None
            else ""
        )

        self.model_label.setText(model_name)
        self.model_label.setVisible(show.get("name", True))

        for key, _label_key in STAT_ROWS:
            value = data.get(key, 0)

            try:
                text = (
                    f"{value:.2f}".rstrip("0").rstrip(".")
                    if isinstance(value, float)
                    else str(value)
                )
            except (TypeError, ValueError):
                text = str(value)

            self.value_labels[key].setText(text)
            self.value_rows[key].setVisible(show.get(key, True))

        getters = {
            "behavior": self.status.get_current_behavior,
            "last_behavior": self.status.get_last_behavior,
            "behavior_time": self.status.get_behavior_time,
        }

        for key, _label_key in BEHAVIOR_ROWS:
            getter = getters.get(key)

            try:
                value = getter() if callable(getter) else ""
            except Exception:
                value = ""

            text = str(value)

            if key == "behavior_time":
                text = f"{value}s"

            self.behavior_labels[key].setText(text)
            self.behavior_rows[key].setVisible(
                show.get(key, True)
            )

        self.adjustSize()

    def all_text(self):
        """把可见文字拼起来，方便测试/复制。"""
        parts = [self.title_label.text(), self.model_label.text()]

        for key, _label_key in STAT_ROWS:
            row = self.value_rows.get(key)
            name = self.value_names.get(key)
            value = self.value_labels.get(key)

            if row is not None and row.isVisible() and value is not None:
                parts.append(
                    f"{name.text()}: {value.text()}"
                    if name is not None
                    else value.text()
                )

        for key, _label_key in BEHAVIOR_ROWS:
            row = self.behavior_rows.get(key)
            name = self.behavior_names.get(key)
            value = self.behavior_labels.get(key)

            if row is not None and row.isVisible() and value is not None:
                parts.append(
                    f"{name.text()}: {value.text()}"
                    if name is not None
                    else value.text()
                )

        return "\n".join(part for part in parts if part)
